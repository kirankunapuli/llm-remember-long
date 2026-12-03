"""Append-only SQLite memory for the scripted assistant."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from uuid import uuid4

PROVENANCE_FIELDS = ("session", "message", "quote", "timestamp")
KINDS = {"instruction", "consent", "hold", "eligibility"}
RULES = {
    "instruction": "Confirm the change and provide a new reason.",
    "consent": "Record the new consent decision with a reason.",
    "hold": "A trusted workflow must verify the required evidence.",
    "eligibility": "A trusted workflow must record a new eligibility outcome.",
}
STALE_VIEW = ("This agent holds a view recorded before the active record; "
              "refresh before replacing it.")


def timestamp(value=None):
    date = datetime.fromisoformat(value) if value is not None else datetime.now(timezone.utc)
    if date.tzinfo is None:
        raise ValueError("timestamps require an offset")
    return date.astimezone(timezone.utc).isoformat(timespec="microseconds")


class Memory:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS events (
                    sequence INTEGER PRIMARY KEY, type TEXT NOT NULL,
                    recorded_at TEXT NOT NULL, payload TEXT NOT NULL
                );
                CREATE TRIGGER IF NOT EXISTS immutable_update BEFORE UPDATE ON events
                BEGIN SELECT RAISE(ABORT, 'events are immutable'); END;
                CREATE TRIGGER IF NOT EXISTS immutable_delete BEFORE DELETE ON events
                BEGIN SELECT RAISE(ABORT, 'events are immutable'); END;
            """)

    @staticmethod
    def append(db, event_type, payload):
        db.execute(
            "INSERT INTO events(type, recorded_at, payload) VALUES (?, ?, ?)",
            (event_type, timestamp(), json.dumps(payload)),
        )

    @staticmethod
    def project(db, known_at=None):
        records = {}
        for event_type, recorded_at, encoded in db.execute(
            "SELECT type, recorded_at, payload FROM events WHERE recorded_at <= ? ORDER BY sequence",
            (known_at or timestamp(),),
        ):
            if event_type not in {"remember", "supersede"}:
                continue
            record = json.loads(encoded)
            old_id = record.get("supersedes")
            if old_id:
                records[old_id].update(valid_to=record["valid_from"], superseded_by=record["id"])
            records[record["id"]] = record | {"recorded_at": recorded_at, "valid_to": None}
        return records

    def remember(self, kind, subject, statement, reason, provenance, valid_from, *, trusted=False):
        if kind not in KINDS:
            raise ValueError("unknown memory kind")
        if kind in {"hold", "eligibility"} and not trusted:
            raise PermissionError("protected records require a trusted workflow")
        if not all(value.strip() for value in (subject, statement, reason)):
            raise ValueError("subject, statement and reason are required")
        if not all(provenance.get(key) for key in PROVENANCE_FIELDS):
            raise ValueError("complete message provenance is required")
        record = dict(id=str(uuid4()), kind=kind, subject=subject, statement=statement,
                      reason=reason, provenance=provenance, valid_from=timestamp(valid_from),
                      author="trusted_workflow" if trusted else "customer")
        with closing(sqlite3.connect(self.path)) as db, db:
            self.append(db, "remember", record)
        return record["id"]

    def recall(self, subject, as_of=None, *, known_at=None):
        point = timestamp(as_of)
        with closing(sqlite3.connect(self.path)) as db:
            return [
                row for row in self.project(db, timestamp(known_at)).values()
                if row["subject"] == subject and row["valid_from"] <= point
                and (row["valid_to"] is None or point < row["valid_to"])
            ]

    def timeline(self, subject):
        """Every decision written for one subject, in the order it was recorded."""
        with closing(sqlite3.connect(self.path)) as db:
            records = self.project(db)
            entries = []
            for sequence, event_type, recorded_at, encoded in db.execute(
                "SELECT sequence, type, recorded_at, payload FROM events ORDER BY sequence"
            ):
                payload = json.loads(encoded)
                if event_type in {"remember", "supersede"}:
                    if payload.get("subject") != subject:
                        continue
                    entries.append(dict(
                        sequence=sequence, event=event_type, recorded_at=recorded_at, id=payload["id"],
                        statement=payload.get("statement"), reason=payload.get("reason"),
                        valid_from=payload.get("valid_from"), author=payload.get("author"),
                        supersedes=payload.get("supersedes"),
                    ))
                elif event_type == "refusal" and records.get(payload["id"], {}).get("subject") == subject:
                    entries.append(dict(
                        sequence=sequence, event="refusal", recorded_at=recorded_at, id=payload["id"],
                        statement=None, reason=payload["reason"], valid_from=None, author=None,
                        supersedes=None,
                    ))
        return entries

    def episode(self, subject, since, until=None):
        """Decisions that took effect inside a window, newest first."""
        start = timestamp(since)
        end = timestamp(until) if until is not None else None
        rows = [
            row for row in self.timeline(subject)
            if row["valid_from"] and row["valid_from"] >= start and (end is None or row["valid_from"] < end)
        ]
        return sorted(rows, key=lambda row: row["valid_from"], reverse=True)

    def explain_refusal(self, record_id):
        with closing(sqlite3.connect(self.path)) as db:
            row = self.project(db)[record_id]
        return {"reason": row["reason"], "requirement": RULES[row["kind"]]}

    def request_supersession(self, record_id, statement, reason, evidence=None, *,
                             confirmed=False, provenance=None, valid_from=None, known_at=None):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            return self._supersede(db, record_id, statement, reason, confirmed, provenance,
                                   valid_from, known_at)

    @staticmethod
    def _stale(db, row, known_at):
        """True when the subject gained a record after the view this agent is holding."""
        if known_at is None:
            return False
        watermark = timestamp(known_at)
        return any(entry["subject"] == row["subject"] and entry["recorded_at"] > watermark
                   for entry in Memory.project(db).values())

    def _supersede(self, db, record_id, statement, reason, confirmed, provenance, valid_from,
                   known_at=None):
        row = self.project(db)[record_id]
        point = timestamp(valid_from)
        refusal = None
        if self._stale(db, row, known_at):
            refusal = STALE_VIEW
        elif row.get("superseded_by") or point < row["valid_from"]:
            refusal = "The requested replacement does not follow the active record."
        elif row["kind"] in {"hold", "eligibility"}:
            refusal = f'{row["reason"]} {RULES[row["kind"]]}'
        elif row["kind"] == "instruction" and not confirmed:
            refusal = RULES["instruction"]
        elif not statement.strip() or not reason.strip() or not all(
            (provenance or {}).get(key) for key in PROVENANCE_FIELDS
        ):
            refusal = "A statement, reason and complete message provenance are required."
        if refusal:
            self.append(db, "refusal", {"id": record_id, "reason": refusal})
            return {"accepted": False, "reason": refusal}
        record = {key: row[key] for key in ("kind", "subject", "author")}
        record.update(id=str(uuid4()), statement=statement, reason=reason, provenance=provenance,
                      valid_from=point, supersedes=record_id)
        self.append(db, "supersede", record)
        return {"accepted": True, "id": record["id"]}

    def propose(self, record_id, statement, reason, provenance, known_at=None):
        """Stage the exact instruction change for confirmation by the local operator."""
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = self.project(db)[record_id]
            if self._stale(db, row, known_at):
                self.append(db, "refusal", {"id": record_id, "reason": STALE_VIEW})
                return {"accepted": False, "reason": STALE_VIEW}
            if row["kind"] != "instruction" or row.get("superseded_by"):
                return self._supersede(db, record_id, statement, reason, False, provenance, None, known_at)
            if not statement.strip() or not reason.strip() or not all(
                (provenance or {}).get(key) for key in PROVENANCE_FIELDS
            ):
                refusal = "A statement, reason and complete message provenance are required."
                self.append(db, "refusal", {"id": record_id, "reason": refusal})
                return {"accepted": False, "reason": refusal}
            proposal = dict(id=str(uuid4()), record_id=record_id, statement=statement,
                            reason=reason, provenance=provenance)
            self.append(db, "proposal", proposal)
            return {"accepted": False, "status": "pending_confirmation", "proposal": proposal,
                    "requirement": RULES["instruction"]}

    def _proposal(self, db, proposal_id):
        rows = db.execute(
            "SELECT type, payload FROM events WHERE type IN ('proposal', 'approval') "
            "AND json_extract(payload, '$.id') = ? ORDER BY sequence",
            (proposal_id,),
        ).fetchall()
        if not rows:
            raise KeyError(proposal_id)
        proposal = json.loads(rows[0][1])
        result = json.loads(rows[-1][1])["result"] if rows[-1][0] == "approval" else None
        return proposal, result

    def read_proposal(self, proposal_id):
        with closing(sqlite3.connect(self.path)) as db:
            return self._proposal(db, proposal_id)[0]

    def approve(self, proposal_id):
        """Commit the reviewed proposal once, with the gate rechecked transactionally."""
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            proposal, previous = self._proposal(db, proposal_id)
            if previous is not None:
                return previous
            result = self._supersede(db, proposal["record_id"], proposal["statement"],
                                     proposal["reason"], True, proposal["provenance"], None)
            self.append(db, "approval", {"id": proposal_id, "result": result})
            return result

    def checkpoint(self, subject, task):
        with closing(sqlite3.connect(self.path)) as db, db:
            self.append(db, "checkpoint", {"subject": subject, "task": task})

    def resume(self, subject):
        with closing(sqlite3.connect(self.path)) as db:
            for (encoded,) in db.execute(
                "SELECT payload FROM events WHERE type = 'checkpoint' ORDER BY sequence DESC"
            ):
                event = json.loads(encoded)
                if event["subject"] == subject:
                    return event["task"]
        return None
