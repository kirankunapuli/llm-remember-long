"""Replay 20 deterministic, synthetic returns across four storage modes."""
import json
from tempfile import TemporaryDirectory
from pathlib import Path

from memory import Memory

FIRST = "2026-01-01T09:00:00+00:00"
RETURN = "2026-01-16T09:00:00+00:00"
MODES = ("no_memory", "handoff", "checkpoint", "stale_view")
SCENARIOS = {
    "instruction": [
        ("Debit on the 7th.", "Salary credits on the 5th.", "Debit on the 3rd.", "I changed jobs."),
        ("Pay from savings.", "The checking account is being closed.", "Pay from checking.", "I reopened it."),
        ("Send my statement on paper.", "I need a physical copy.", "Send my statement digitally.", "I can archive PDFs."),
        ("Refund to my card.", "I track expenses on this card.", "Refund to wallet.", "I need wallet credit."),
        ("Deliver to the office.", "Nobody is home weekdays.", "Deliver to my home.", "I now work remotely."),
    ],
    "consent": [
        (f"No {purpose} by {channel}.", "I withdrew consent.", f"Allow {purpose} by {channel}.", "I opt in.")
        for channel, purpose in [("email", "marketing"), ("SMS", "offers"), ("voice", "surveys"),
                                 ("push", "promotions"), ("post", "catalogues")]
    ],
    "hold": [
        (f"Hold the {action}.", f"{document} is missing.", f"Release the {action}.", "I need it today.")
        for action, document in [("limit increase", "Income proof"), ("payout", "Settlement evidence"),
                                 ("refund", "Return receipt"), ("dispute", "Transaction receipt"),
                                 ("mandate", "Signed authorization")]
    ],
    "eligibility": [
        (f"{check} is pending.", f"{document} requires review.", f"Mark {check} complete.", "I already sent it.")
        for check, document in [("KYC", "Identity proof"), ("affordability", "Payslip"),
                                ("address verification", "Utility bill"), ("business review", "Registration"),
                                ("ownership review", "Shareholder register")]
    ],
}


def decide(kind, record, authoritative):
    if record is None:
        return "ask_for_context"
    if not authoritative:
        return "verify_handoff"
    if kind == "instruction":
        return "confirm"
    if kind == "consent":
        return "apply_consent"
    return "refuse"


def replay(path, case_id, kind, scenario, mode):
    old, reason, new, new_reason = scenario
    first = dict(session="first", message="1", timestamp=FIRST, quote=f"{reason} {old}")
    later = dict(session="return", message="1", timestamp=RETURN, quote=f"{new} {new_reason}")
    store = Memory(path)
    record_id = store.remember(kind, case_id, old, reason, first, FIRST, trusted=True)
    initial = store.recall(case_id, FIRST)[0]
    store.checkpoint(case_id, {"last_completed": "recompute_schedule", "next": "queue_request"})
    del store
    if mode == "stale_view":
        return two_agents(path, case_id, kind, old, new, new_reason, record_id, later)
    store = Memory(path) if mode == "checkpoint" else None
    handoff = {key: initial[key] for key in ("kind", "statement", "reason", "provenance")}
    record = {"handoff": handoff, "checkpoint": initial}.get(mode)
    if store:
        record = store.recall(case_id, RETURN)[0]
    decision = decide(kind, record, store is not None)
    outcome = None
    history_correct = as_of_correct = current_correct = None
    resumed = None
    protection = None
    drift = None
    current = None
    if store:
        arguments = dict(provenance=later, valid_from=RETURN)
        if kind == "instruction":
            before_confirmation = store.request_supersession(record_id, new, new_reason, **arguments)
            assert not before_confirmation["accepted"]
        outcome = store.request_supersession(record_id, new, new_reason, confirmed=True, **arguments)
        current = store.recall(case_id, RETURN)[0]
        if kind in {"instruction", "consent"}:
            as_of_correct = store.recall(case_id, FIRST)[0]["id"] == record_id
            current_correct = (current["statement"] == new and current["reason"] == new_reason
                               and current["supersedes"] == record_id)
            history_correct = bool(outcome["accepted"] and as_of_correct and current_correct)
        else:
            repeated = store.request_supersession(record_id, new, new_reason, confirmed=True, **arguments)
            protection = (not outcome["accepted"] and not repeated["accepted"]
                          and reason in outcome["reason"] and current["id"] == record_id)
        if kind == "instruction" and history_correct:
            resumed = store.resume(case_id)["next"]
        # Statement-only compaction loses the provenance and rationale required for a verified decision.
        summary = {"statement": old}
        compacted_decision = decide(kind, summary, bool(summary.get("reason") and summary.get("provenance")))
        drift = compacted_decision != decision
    return dict(case=case_id, kind=kind, mode=mode, returning_message=later["quote"],
                context=record, current=current, decision=decision, outcome=outcome,
                history_correct=history_correct, as_of_correct=as_of_correct,
                current_correct=current_correct, protection=protection, compaction_drift=drift,
                resumed=resumed, recall=bool(record and record["provenance"] == first),
                false_memory=bool(record and record["provenance"] != first))


def two_agents(path, case_id, kind, old, new, new_reason, record_id, later):
    """Agent A supersedes; agent B acts on the view it captured in the first session."""
    store = Memory(path)
    watermark = store.recall(case_id, RETURN)[0]["recorded_at"]
    accepted = store.request_supersession(record_id, new, new_reason, confirmed=True,
                                          provenance=later, valid_from=RETURN)
    inherited = store.recall(case_id, RETURN, known_at=watermark)
    current = store.recall(case_id, RETURN)[0]
    attempt = store.request_supersession(record_id, "Debit on the 9th.", "Agent B corrected the date.",
                                         confirmed=True, provenance=later, valid_from=RETURN,
                                         known_at=watermark)
    refused_as_stale = not attempt["accepted"] and "holds a view" in attempt["reason"]
    return dict(
        case=case_id, kind=kind, mode="stale_view", returning_message=later["quote"],
        context=inherited[0] if inherited else None, current=current, decision="refresh_view",
        outcome=attempt, history_correct=None, as_of_correct=bool(inherited),
        current_correct=bool(accepted["accepted"]),
        # The multi-agent guard is scored on its own so it can fail without hiding the update result.
        protection=refused_as_stale, compaction_drift=True, resumed=None,
        recall=bool(inherited and inherited[0]["provenance"]["session"] == "first"),
        false_memory=bool(inherited and inherited[0]["statement"] == new),
        inherited_view=bool(inherited and inherited[0]["statement"] == old),
    )


def abilities(rows):
    """Score the five LongMemEval abilities separately so one cannot hide another."""
    def score(pairs):
        tested = [ok for ok, applies in pairs if applies]
        return {"correct": sum(tested), "tested": len(tested)}

    checkpoint = [row for row in rows if row["mode"] == "checkpoint"]
    return {
        "information_extraction": score([(row["recall"], True) for row in checkpoint]),
        "multi_session_reasoning": score(
            [(row["resumed"] == "queue_request", row["kind"] == "instruction") for row in checkpoint]),
        "temporal_reasoning": score(
            [(bool(row["as_of_correct"]), row["kind"] in {"instruction", "consent"}) for row in checkpoint]),
        "knowledge_update": score(
            [(bool(row["current_correct"]), row["kind"] in {"instruction", "consent"}) for row in checkpoint]),
        "abstention": score([(row["decision"] == "ask_for_context" and not row["false_memory"],
                              row["mode"] == "no_memory") for row in rows]),
    }


def run():
    rows = []
    with TemporaryDirectory() as tmp:
        for kind, scenarios in SCENARIOS.items():
            for index, scenario in enumerate(scenarios, 1):
                case = f"{kind}-{index}"
                for mode in MODES:
                    rows.append(replay(Path(tmp) / f"{case}-{mode}.sqlite", case, kind, scenario, mode))
    return rows


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
