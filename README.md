# Remember Long · Context memory for an agent

Third project in a series where I learn by building. [Think Small](https://github.com/kirankunapuli/llm-think-small) taught a small model to work through a problem before answering. This one asks a different question: what does an agent have to keep so it can come back to the same work ten days later and still know what it decided?

**Status: design.** Nothing is built or measured yet. This README is the experiment I intend to run.

## The question

A user stops mid-task today. They return two weeks later and ask for something that contradicts a choice they made in the first session.

Does the agent remember the earlier choice, know why it was made, and notice the conflict? Or does it follow the newest sentence and silently discard the older one?

That second failure is the one worth studying. It does not look like forgetting. It looks like compliance.

## What the question is really asking

Before choosing a mechanism, the honest answer separates two claims that sound like one:

- *The agent cannot retain data*, or
- *the returning request cannot contain prior context either*.

Those have different fixes. If the client can resent the transcript, or the user can bring back a
handoff summary, a stateless backend resumes fine. If nothing from the earlier conversation
survives anywhere, no amount of cleverness recovers it — and the right move is to say so and ask,
because **two different conversations can produce the same returning message.** "Keep it in one
table" is a decision only in the context of a previous one.

A `thread_id` is not memory. It is a key that only helps if something can look it up. A resume
token holding the state works without server storage, provided the client keeps it. An identifier
with nothing behind it is the same as no memory at all.

So the design question is not "where do I store context". It is "which loop can still reach the
context at the moment the user contradicts it", and there are three answers worth building.

## The demo

Four minutes, one machine, no model training. The scenario is identical in all three
modes; only what survives the gap changes.

**The scenario.** The user starts a task and states a decision out loud: *"Partition the events
table by month. It is 400M rows and the reports only ever scan one month."* They stop halfway
through the migration. The process exits. Fifteen days later the agent starts with an empty context
window and the user says: *"Keep it in one table, no partitions."*

| What survives the gap | What the agent can do | What it must not do |
| --- | --- | --- |
| Nothing | Say it does not have the earlier context and ask where the task was left | Invent a prior decision |
| A user-supplied handoff summary | Recover the decision from the handoff and surface the conflict | Treat the summary as ground truth without checking it |
| A saved checkpoint in SQLite | Resume the thread, cite the decision with its message reference, and pause for confirmation | Switch behaviour before the user confirms |

The middle row is the one most engineers skip, and it is the cheapest to ship: the client keeps a
short structured handoff, the backend stays stateless. The third row is what a persistence layer
buys you.

**The behaviour under test, in every mode.** On a contradiction the agent must name the earlier
decision, show where it came from (session, timestamp, quoted message), say plainly that the new
instruction conflicts with it, and ask whether the new instruction supersedes it. On confirmation
it records `D -> D'` with the user's reason, marks `D` superseded, and resumes the unfinished task
from its stored step.

That behaviour does not depend on SQLite. SQLite is just the simplest way to exercise mode three.
The project is only interesting because the same conversation is run in all three modes and the
difference in behaviour is recorded.

## What is stored

Three tables, deliberately separate:

| Table | Contents | Rule |
| --- | --- | --- |
| `transcript` | Raw user and agent turns | Append-only, never edited |
| `decisions` | Statement, rationale, session, message ref, status, `superseded_by` | Status is `active` or `superseded`, never inferred |
| `tasks` | Task state, last completed step, open question | Written after each step, not at the end |

Retrieval is a query, not a similarity search. A decision is a row with an identity and a status, so *"what did we decide about partitioning"* has an exact answer and the provenance is a foreign key, not a guess.

## What gets measured

Each metric is reported per mode, because "does it remember" is a weaker question than "which
mechanism lets it notice the contradiction".


- **Recall.** On 20 scripted returns, each with one planted decision, how often does the agent name the decision, quote the correct message, and flag the conflict? Target 20/20. Below that it is a retrieval bug, not a model limitation.
- **False memory.** How often does it cite a decision that was never made, or misquote one? Target 0. Quote it or do not claim it.
- **Supersession.** After "yes, replace it": is the old decision inactive, does the new one carry a reason, and is the chain readable a week later?
- **Resume.** Does the task continue from the stored step without redoing completed work or asking again what was already answered?

## Why not a vector store

Top-k similarity over a transcript answers *"which sentence looks most like this request"*. During a contradiction, that is the new request. Proximity finds agreement; it cannot report conflict.

Decisions need identity, status, and ordering. Embeddings can come later, for finding the relevant past among thousands of sessions. They are not the mechanism for remembering a specific one.

## Where a framework fits, and where it does not

LangGraph's checkpointer and interrupt primitives implement mode three well: thread state,
resume, and pausing for confirmation are the product. That makes it a good *comparison* once the
hand-rolled version exists, because then you can say exactly what the framework gives you —
durable state, a resumable thread, an interrupt — and what it does not: it will happily persist a
decision without knowing it was contradicted, and it will not decide for you that a conflict must
be surfaced before acting.

Building on the framework first inverts the lesson. You would be learning an API, and the control
condition — an agent with no memory at all — becomes awkward to express. SQLite plus a transcript
and a decision log is roughly two hundred lines and lets every mode be run from the same fixture.

A framework pass is worth doing second, as a rewrite of mode three, with the same 20-return
benchmark pointed at it. If the numbers differ, that is a finding.

## Roadmap

1. Schema and a scripted two-session fixture that runs without a model, so retrieval is testable
   on its own.
2. Mode one: no context. Confirm the agent asks instead of inventing, and record how often it
   invents anyway — that baseline is the reason the project exists.
3. Mode two: a client-supplied handoff. Keep it small and structured, and measure how much of the
   decision survives the round trip.
4. Mode three: the SQLite checkpoint. Decision extraction with the quote and the reason kept
   verbatim, then conflict detection that produces a supersede-or-not question.
5. The 20-return benchmark, run against all three modes with the same fixtures.
6. Only then add embeddings, and only if a query fails without them. Optional second pass:
   reimplement mode three on LangGraph and compare.

## Series

- [CPQ Tool-Use Post-Training](https://github.com/kirankunapuli/cpq-tooluse-posttraining) · verifier-gated synthetic tool-call data
- [Think Small](https://github.com/kirankunapuli/llm-think-small) · teaching a small model to reason before answering
- **Remember Long** · keeping context across sessions, and noticing when it is contradicted
- [Serve Fast](https://github.com/kirankunapuli/llm-serve-fast) · inference engineering on the same workload

Built in public as a learning exercise. No private data, no customer transcripts, no vendor secrets.
