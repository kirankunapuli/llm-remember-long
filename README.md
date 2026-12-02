# Remember Long · Context memory for an agent

Third project in a series where I learn by building. [Think Small](https://github.com/kirankunapuli/llm-think-small) taught a small model to work through a problem before answering. This one asks a different question: what does an agent have to keep so it can come back to the same work ten days later and still know what it decided?

**Status: design.** Nothing is built or measured yet. This README is the experiment I intend to run.

## The question

A user stops mid-task today. They return two weeks later and ask for something that contradicts a choice they made in the first session.

Does the agent remember the earlier choice, know why it was made, and notice the conflict? Or does it follow the newest sentence and silently discard the older one?

That second failure is the one worth studying. It does not look like forgetting. It looks like compliance.

## The demo

Four minutes, one machine, no model training.

1. **Day 1.** The user starts a task and states a decision out loud: *"Partition the events table by month. It is 400M rows and the reports only ever scan one month."* They stop halfway through the migration.
2. **Process exits.** The SQLite file on disk is the only memory that survives.
3. **Day 15.** The agent starts with an empty context window. The user says: *"Keep it in one table, no partitions."*
4. **The agent has to do four things:** name the earlier decision, show where it came from (session, timestamp, quoted message), say plainly that the new instruction conflicts with it, and ask whether the new instruction supersedes it.
5. **On confirmation.** Record `D -> D'` with the user's reason, mark `D` superseded, and resume the unfinished task from its stored step.

Step 4 is the whole project. Steps 1–3 are plumbing.

## What is stored

Three tables, deliberately separate:

| Table | Contents | Rule |
| --- | --- | --- |
| `transcript` | Raw user and agent turns | Append-only, never edited |
| `decisions` | Statement, rationale, session, message ref, status, `superseded_by` | Status is `active` or `superseded`, never inferred |
| `tasks` | Task state, last completed step, open question | Written after each step, not at the end |

Retrieval is a query, not a similarity search. A decision is a row with an identity and a status, so *"what did we decide about partitioning"* has an exact answer and the provenance is a foreign key, not a guess.

## What gets measured

- **Recall.** On 20 scripted returns, each with one planted decision, how often does the agent name the decision, quote the correct message, and flag the conflict? Target 20/20. Below that it is a retrieval bug, not a model limitation.
- **False memory.** How often does it cite a decision that was never made, or misquote one? Target 0. Quote it or do not claim it.
- **Supersession.** After "yes, replace it": is the old decision inactive, does the new one carry a reason, and is the chain readable a week later?
- **Resume.** Does the task continue from the stored step without redoing completed work or asking again what was already answered?

## Why not a vector store

Top-k similarity over a transcript answers *"which sentence looks most like this request"*. During a contradiction, that is the new request. Proximity finds agreement; it cannot report conflict.

Decisions need identity, status, and ordering. Embeddings can come later, for finding the relevant past among thousands of sessions. They are not the mechanism for remembering a specific one.

## Roadmap

1. Schema and a scripted two-session fixture that runs without a model, so retrieval is testable on its own.
2. Decision extraction from a session, with the quote and the reason kept verbatim.
3. Conflict detection: compare the new instruction against active decisions and produce a supersede-or-not question.
4. The 20-return benchmark with a fixed transcript set.
5. Only then add embeddings, and only if a query fails without them.

## Series

- [CPQ Tool-Use Post-Training](https://github.com/kirankunapuli/cpq-tooluse-posttraining) · verifier-gated synthetic tool-call data
- [Think Small](https://github.com/kirankunapuli/llm-think-small) · teaching a small model to reason before answering
- **Remember Long** · keeping context across sessions, and noticing when it is contradicted
- [Serve Fast](https://github.com/kirankunapuli/llm-serve-fast) · inference engineering on the same workload

Built in public as a learning exercise. No private data, no customer transcripts, no vendor secrets.
