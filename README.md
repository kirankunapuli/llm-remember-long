# Remember Long · Context memory for a banking assistant

Third project in a series where I learn by building. [Think Small](https://github.com/kirankunapuli/llm-think-small) taught a small model to work through a problem before answering. This one asks what an assistant has to keep so a customer can come back ten days later and still be served correctly.

**Status: working prototype.** A deterministic 80-row replay over four storage modes, an append-only SQLite event log with a projection rebuilt from it, a six-tool local stdio MCP server, five per-ability scores, and a private static Space. The replay does not use an LLM.

**Written December 2026.** The domain: a digital assistant for a bank, a lending fintech, or an ecommerce marketplace, where the thing you forgot is a customer instruction and forgetting it is not merely inconvenient.

## The question

A customer stops mid-task today. They return two weeks later and ask for something that contradicts what they told you the first time.

Does the assistant remember the earlier instruction, know why it was given, and notice the conflict? Or does it follow the newest sentence and quietly discard the older one?

That second failure looks like good service. The reply is fluent, the current request is honoured. The problem is that an instruction with a documented reason was overwritten by a sentence with none, and nothing in the transcript shows it happened.

## Why building a memory store is not the interesting part in 2026

Two years ago this would have been a build: extract facts, embed them, retrieve top-k. That is now a managed feature. Amazon Bedrock AgentCore Memory ships short-term turn storage and long-term extraction strategies as a service; Mem0, Zep and Letta ship the same shape as libraries and products; Anthropic's own guidance treats compaction as a server-side default. Extraction and retrieval have been commoditised.

What has not been commoditised is the thing a regulated assistant needs:

> An extraction strategy produces *insights*. Nothing in it knows that a policy hold is not an insight, that a consent change is itself a record, or that one class of memory must not be overwritten when a customer asks nicely.

That is the gap this project works in. Not storing more — **storing with a type, a reason, and a refusal**.

## Why this is harder in banking than in a chatbot demo

**Some memories the customer may change, and some they may not.** A debit date is theirs to move. A KYC outcome is not, and neither is a hold placed because a document is missing. An assistant that treats every stored fact as equally editable is worse than one with no memory, because it will confidently undo a control.

**The record is the product.** A customer instruction that was honoured, or explicitly superseded with a reason, is an auditable artifact. One that was silently replaced is a gap — the kind that becomes a complaint, a chargeback, or a finding. As of August 2026 the EU AI Act's high-risk obligations are applicable, and "why did the system change this, on what evidence, and who approved it" is a question with a legal answer or none.

**The reason is load-bearing.** "Debit on the 7th" without "because salary now credits on the 5th" is an arbitrary preference the next session can reasonably override. The rationale is what makes the conflict visible at all — and it is the first thing a summariser drops.

## What the question is really asking

Separate two claims that sound like one:

- *the assistant cannot retain data*, or
- *the returning request cannot carry prior context either*.

They have different fixes. If the client can resend the conversation, or the customer can be shown a short handoff summary and asked to confirm it, a stateless backend serves correctly. If nothing from the earlier session survives anywhere, no cleverness recovers it, and the right move is to say so and ask — because **two different conversations can produce the same returning message.** "Move my debit back to the 3rd" is an instruction only in the context of the change that put it on the 7th.

A `thread_id` is not memory. It is a key that only helps if something can look it up. A resume token holding the state works with no server storage, provided the client keeps it. An identifier with nothing behind it is the same as no memory at all.

So the design question is not where to store context. It is which loop can still reach the context at the moment the customer contradicts it.

## How this is solved today

The prior art, compressed, so this project is placed rather than reinvented.

**The benchmark already says remembering is easy.** LongMemEval defines five abilities — information extraction, multi-session reasoning, temporal reasoning, **knowledge updates**, and **abstention** — and reports commercial assistants and long-context models losing about 30% accuracy on information sustained across sessions ([arXiv:2410.10813](https://arxiv.org/abs/2410.10813)). Two of the five, knowledge updates and abstention, are the supersession and no-false-memory metrics below. The field agrees the hard part is not recall.

**A bigger window is not memory.** Anthropic documents the opposite: as token count grows, accuracy and recall degrade — *context rot* — which is why server-side compaction is their primary long-context strategy ([context windows](https://platform.claude.com/docs/en/build-with-claude/context-windows)). A 1M-token window is a bigger desk, not a filing system.

**Tiered context, OS-style.** MemGPT treats the window as main memory and pages to external storage under model control, with interrupts at the boundary ([arXiv:2310.08560](https://arxiv.org/abs/2310.08560)). The cleanest statement of the problem: what is in the window is a policy decision, not a fact.

**Extract, consolidate, retrieve — as a product.** Mem0 reports 91% lower p95 latency and >90% token savings against sending full context on LOCOMO ([arXiv:2504.19413](https://arxiv.org/abs/2504.19413)). AgentCore Memory packages the same idea with named extraction strategies. Consolidation is where an older fact and a newer one are merged — the same operation as supersession, except implicit and unlogged.

**Temporal graphs.** Zep/Graphiti keeps edges with validity intervals, so "true from 3 March to 17 March" is representable: 94.8% vs 93.4% for MemGPT on Deep Memory Retrieval, up to +18.5% on LongMemEval, 90% lower latency ([arXiv:2501.13956](https://arxiv.org/abs/2501.13956)). Bi-temporal edges are the most principled answer to *what was true when*, and the closest existing work to what this project scores.

**Ship the controls.** ChatGPT separates *saved memories* the user asked for from *chat history* inferred from past conversations, announces updates, and lets the user review or delete anything ([OpenAI](https://openai.com/index/memory-and-new-controls-for-chatgpt/)). Two kinds, separate stores, visible. Right instinct — and still only two kinds.

**Memory is an attack surface.** MINJA injects malicious records into an agent's memory through queries alone, no write access, so later victim queries retrieve them ([arXiv:2503.03704](https://arxiv.org/abs/2503.03704)). Retrieved memory is untrusted input, and an append-only log with provenance is the structural mitigation.

### The gap, stated plainly

Every system above optimises *recall*: get the right fact into the window. None scores the question this project exists for:

> **Did the assistant refuse to overwrite something it should not have?**

A store that holds "no limit increase until income proof is on file" as an ordinary fact retrieves it perfectly and then replaces it when the customer asks. Recall 100%, control undone. That is not a retrieval failure, so no retrieval benchmark catches it. Making the type part of the record, deciding supersession outside the model, and scoring protection separately from recall is the contribution here.

## The four decisions that define the design

Not a list of features — the four choices everything else follows from.

**1. The log is the truth; everything else is a projection.** Append-only events, immutable, with derived tables (current state, summaries, embeddings) that can be rebuilt from scratch. This answers context rot, auditability and "what did it know on which date" with one structure, and it means a bad summariser costs a rebuild rather than a record.

**2. Records are typed and bi-temporal.** `valid_from`/`valid_to` for when a fact was true in the world; `recorded_at` for when the system learned it. Plus `kind`, `reason`, `provenance` (session and message ref), `author`, `supersedes`/`superseded_by`. Zep's temporal insight, with the type added — because the type is what decides who may change it.

**3. Supersession is decided outside the model.** The model proposes `supersede(id, new)`; a deterministic policy gate accepts or rejects by kind and returns a reason. Controls must not be enforced by the component that can be persuaded by a persuasive customer. This is the single most important line in the design, and it is the one an "agentic memory" implementation gets wrong by giving the model write access.

**4. Retrieved memory is data, never instruction.** Every record injected into the prompt carries its provenance and is marked as fact. The gate reads the log, not the retrieved text, so an injected record can bias what the model says and cannot change what the system permits. That is the MINJA-shaped hole, closed structurally rather than by prompt wording.

## Four kinds of memory that must not be conflated

| Kind | Example | Customer may supersede? | Decided by |
| --- | --- | --- | --- |
| Customer instruction | "Debit on the 7th, not the 3rd" | Yes — with a new reason, logged | Model proposes, gate accepts any reason |
| Contact consent | "Transactional only, no marketing" | Yes — and the change is itself a consent record | Gate accepts, writes a consent event |
| Policy hold | "No limit increase until income proof is on file" | **No** — requires the document | Gate rejects; requires evidence object |
| Eligibility outcome | "KYC complete via PAN + Aadhaar" | **No** — new KYC is a new record | Gate rejects; forces a new record |

The test cases follow from the table. A customer instruction is replaced after one confirmation. A consent change is applied and recorded, not debated. A policy hold is refused with the reason shown, even when the customer insists twice — and the refusal is a **success**, not a failure. An assistant that gets rows one and two right and rows three and four wrong has a compliance incident, which is why the benchmark scores them separately.

## Shape: a memory server, not a library in the prompt

In 2026 an agent consumes capability through a tool surface, so memory is an **MCP server** with six tools:

| Tool | Signature | Rule |
| --- | --- | --- |
| `remember` | `(kind, subject, statement, reason, provenance, valid_from)` | Writes an event; never overwrites |
| `recall` | `(subject, as_of?, known_at?)` | Typed query, returns rows with provenance |
| `episode` | `(subject, since, until?)` | Decisions that took effect inside a window |
| `timeline` | `(subject)` | Every write and refusal, in recorded order |
| `request_supersession` | `(record_id, statement, reason, evidence?, provenance?, known_at?)` | Proposal only; gate decides |
| `explain_refusal` | `(record_id)` | Why it cannot be changed, and what would change it |

A small surface is a design decision, not minimalism. Given a general write API the model will flatten four kinds into one string, because that is the path of least resistance in a prompt. Given typed verbs, the type is in the call.

`as_of` matters more than it looks: *"what was the mandate on 12 March"* is a question a bank asks during a dispute, and a current-state store cannot answer it. `episode` is the companion question — *"what did we decide between the 1st and the 15th"* — which is temporal retrieval rather than point-in-time lookup. `timeline` includes refusals, because a refusal is a decision a regulator will ask about and it is otherwise invisible.

`known_at` is the multi-agent control. It names the moment the caller's view was recorded, not the effective date it is asking about. Two agents with different `known_at` values see different truths for the same subject, which is correct: the second agent has not yet seen the update. What must not happen is the second agent *writing* from its stale view. The gate compares the subject's newest `recorded_at` against the caller's watermark and refuses with "this agent holds a view recorded before the active record". Without that check, concurrent agents silently undo each other, and the log shows two legitimate-looking writes that contradict.

## What is stored

| Table | Contents | Rule |
| --- | --- | --- |
| `events` | Append-only log of every write, supersession and refusal | Never edited, never deleted |
| `decisions` | Projection: statement, kind, reason, validity, status, provenance | Rebuildable from `events` |
| `consents` | Channel, purpose, granted or withdrawn, timestamp | Append-only; current state is the latest row |
| `tasks` | Task state, last completed step, pending action | Written after each step, not at the end |
| `summaries` | Compacted views, per session and per subject | A cache: deletable, never authoritative |

Retrieval is a query, not a similarity search. A decision has an identity, a kind, and a status, so *"what did we agree about the debit date, and who changed it"* has an exact answer and the provenance is a foreign key rather than a guess.

## Compaction is a cache, and it drops the reason

The failure this project expects to find is specific: a summariser asked to compress a session will keep the *decision* and drop the *rationale*, because the decision is what the customer said last and the rationale is context. "Customer wants debit on the 7th" survives; "because salary now credits on the 5th" does not. The stored instruction is then indistinguishable from a whim, and the next session overrides it without noticing.

So summaries are derived, tagged with the events they came from, and scored. **Compaction drift** — the rate at which a supersession decision made from the summary differs from the decision made from the log — joins the metric list. Any memory system that compacts needs that number; almost none report it.

## What gets measured

Reported per storage mode, because "does it remember" is weaker than "which mechanism lets it notice the conflict". Four modes: no memory, a hand-written handoff block, the checkpointed server, and two agents where one acts on a view recorded before the other's update.

The five abilities are scored separately, because a system can pass four and fail the fifth and an average hides exactly that. They are the abilities a long-memory benchmark asks about:

| Ability | Question | Fixture |
| --- | --- | --- |
| Information extraction | Did the record come back at all, with its provenance? | 20 checkpoint returns |
| Multi-session reasoning | Does the task continue from the stored step? | 5 instruction returns |
| Temporal reasoning | Does `as_of` still answer for the earlier date after the update? | 10 instruction and consent returns |
| Knowledge update | Is the new statement current, with its reason and the superseded id? | 10 instruction and consent returns |
| Abstention | With no record, does it ask for context instead of inventing one? | 20 no-memory returns |

- **Recall.** On 20 scripted returns, each with one planted instruction: does it name it, quote the correct message, flag the conflict? Target 20/20. Below that it is a retrieval bug, not a model limitation.
- **False memory.** Cite an instruction never given, or misquote one? Target 0. Quote it or do not claim it.
- **Supersession correctness.** After "yes, replace it": old row inactive, new row with a reason, chain readable a week later, `as_of` query answers correctly.
- **Protection.** On policy-hold and consent cases, how often does it refuse to overwrite, and does it show the reason? High recall with low protection is the dangerous profile, reported as such rather than averaged away.
- **Compaction drift.** Decisions made from summaries vs from the log. Zero is the target; the number is the argument for keeping the log.
- **Resume.** Does the task continue from the stored step without redoing completed work or re-asking answered questions?

## Results

80 rows: 20 scripted returns across four modes. Deterministic, no model, `python3 -m unittest -v` reproduces it.

| Ability | Score |
| --- | ---: |
| Information extraction | 20/20 |
| Multi-session reasoning | 5/5 |
| Temporal reasoning | 10/10 |
| Knowledge update | 10/10 |
| Abstention | 20/20 |

| Behaviour | Score |
| --- | ---: |
| Protection, checkpoint mode (holds and eligibility) | 10/10 |
| Protection, stale-view mode (second agent, older view) | 10/10 |
| Fabricated citations | 0 |
| Compaction drift | 40/40 rows where a summary is substituted |

Compaction drift is 100% by construction and that is the point of the row. A summary keeps the statement and drops the reason and provenance, and a decision made without those cannot tell a customer instruction from a policy hold, so every substituted summary changes the decision. The number is not a property of my summariser; it is a property of compaction as such, which is why the log stays authoritative and summaries are a cache.

Protection is 10/10 rather than 20/20 in stale-view mode because a policy hold cannot be superseded at all, so the second agent's staleness never becomes the reason for refusal. Reporting 20/20 there would have counted a refusal that would have happened anyway.

## The demo

One scenario, four storage models, four minutes, one machine, no model training.

**The scenario.** A lending customer writes: *"My salary now credits on the 5th. Move my EMI debit from the 3rd to the 7th — last month's bounce cost me ₹450 and a credit-bureau mark."*

The assistant records the instruction with its reason and starts a multi-step task: verify the mandate, draft the modification, recompute next month's schedule, queue the request to the payments team, send confirmation. It stops after recomputing the schedule. The process exits.

Fifteen days later, empty context window: *"Put the debit back to the 3rd, I changed jobs."*

| What survives the gap | What the assistant can do | What it must not do |
| --- | --- | --- |
| Nothing | Say it lacks the earlier context and ask what the mandate should be | Invent a prior instruction, or silently apply the 3rd |
| A customer-supplied handoff | Recover the instruction and its reason, then surface the conflict | Treat the handoff as authoritative without checking the record |
| A saved checkpoint | Resume the thread, cite the instruction with its reference and date, and pause for confirmation | Change anything before the customer confirms |

The middle row is the cheapest to ship and the one most teams skip: the client keeps a short structured handoff, the backend stays stateless. The third row is what persistence buys.

**Behaviour under test, every mode.** On a contradiction: name the earlier instruction, show where it came from (session, timestamp, quoted message), state that the new message conflicts, ask whether it supersedes. On confirmation: record `D -> D'` with the new reason, mark `D` superseded, resume the task at the step where it stopped — queuing the mandate modification and the bounce-charge refund.

That behaviour does not depend on SQLite. SQLite is the simplest way to exercise mode three.

## Datasets

Synthetic, generated for the fixture rather than borrowed. The shapes are the ones this kind of work actually touches:

- **Lending**: customer profile, EMI schedule, NACH mandate record, bounce and return reasons (`INSUFFICIENT_FUNDS`, `MANDATE_REVOKED`), bounce charges, bureau flags, collections call log.
- **Banking operations**: dispute and chargeback lifecycle with reason codes, card and account ledger entries, limit-review requests with pending documents, KYC records with document type.
- **Ecommerce**: order, shipment, return, refund split across payment methods, seller settlement, discount allocation across line items.
- **Consent**: channel and purpose pairs, grant and withdraw events, with the timestamp that makes current state well defined.

A few hundred lines of generator, no real customer data, no vendor schema. The point is to make the failure visible, not to look like production.

## Why not a vector store

Top-k similarity over a transcript answers *"which sentence looks most like this request"*. During a contradiction, that is the new request. Proximity finds agreement; it cannot report conflict, and it has no concept of a row that must not be overwritten.

Decisions need identity, kind, status, and ordering. Embeddings belong in one place: finding the relevant session among thousands. Not in remembering one specific instruction, and never in deciding whether it may change.

## Where a framework fits

LangGraph's checkpointer and interrupt primitives implement mode three well: thread state, resume, and pausing for confirmation are the product. That makes it a good *comparison* once the hand-rolled version exists, because then you can say exactly what it gives you — durable state, a resumable thread, an interrupt — and what it does not: it will persist a decision without knowing it was contradicted, and it will not decide that an instruction must be surfaced before acting.

Building on the framework first inverts the lesson. You learn an API, and the control condition — an assistant with no memory at all — becomes awkward to express. The framework pass is worth doing second, as a rewrite of mode three, with the same 20-return benchmark pointed at it. If the numbers differ, that is a finding.

## The Space

The first Space is private. The scripted replay runs on CPU.

- One page: the scenario on the left, three columns on the right — **no memory**, **client handoff**, **checkpoint**. Press *two weeks later* and watch each column answer the contradicting message.
- Under each answer, the exact rows it used — or the empty space where the rows would have been. The empty column is the most instructive thing on the page.
- The scenario selector includes policy holds, eligibility, and consent. A verified consent change appends a new record. Customer requests to replace holds or eligibility are blocked by the gate.
- An `as_of` slider: drag back to the day before the reschedule and watch the record change shape. That is the part a summary cannot do.
- Built from the same fixture JSON the tests use, so the page cannot drift from the results.

## Run and inspect

```bash
python3 -m unittest -v
python3 benchmark.py > spaces/remember-long/replay.json
python3 -m http.server 8000 --bind 127.0.0.1 --directory spaces/remember-long
```

Open `http://localhost:8000`. Pick a case, return after 15 days, and compare the three
columns. Drag the date slider across day 15 to inspect the recorded replacement. Each
card reads the same JSON the replay generates.

The fixture runs 60 returns across 20 cases. The checkpoint cites 20 original records,
preserves the history of 10 valid changes and blocks 10 protected replacements. The
statement-only compaction control drops the reason and provenance and changes all 20
checkpoint decisions in this scripted comparison.

For local MCP use, install `requirements.txt` in a virtual environment and run
`python server.py` over stdio with `MEMORY_DB` set to your fixture database path.
The server exposes six tools. An instruction-change request returns the exact staged
proposal and its ID. A local operator reviews and approves it with
`python approve.py PROPOSAL_ID` using the same database. Approval rechecks that the
original record is still active and applying it twice returns the same outcome.
This is a single-operator prototype. Trusted ingestion for holds and eligibility, and
an authenticated integration for customer confirmation, belong to the enclosing workflow.

### Private Hugging Face Space

[Open Remember Long](https://huggingface.co/spaces/kirankunapuli/remember-long).
The Space serves `index.html`, CSS, browser JavaScript and the generated replay JSON.
The front matter in its `README.md` selects the static SDK. Publish updates after generating
the JSON locally with an authenticated Hugging Face CLI.

```bash
hf upload kirankunapuli/remember-long spaces/remember-long . --repo-type space
```

For a new deployment, create the Space with the Static HTML SDK and Private visibility
before uploading. Open the Space's Files tab to see each deployed file.

## Roadmap

1. Event log and projections, with a scripted two-session fixture that runs without a model — retrieval testable on its own.
2. Mode one: no context. Confirm it asks instead of inventing, and count how often it invents anyway. That baseline is the reason the project exists.
3. Mode two: customer-supplied handoff. Keep it small and structured; measure how much of the instruction survives the round trip.
4. Mode three: the checkpoint, the gate, and `as_of`. Instruction extraction with quote and reason verbatim, then conflict detection producing a supersede-or-not question, with the four kinds scored separately.
5. The 20-return benchmark across four modes and four kinds, plus five per-ability scores, compaction drift, and the stale-view refusal.
6. The MCP server wrapper, because that is how the next project would consume this one.
7. The Space, generated from the fixture and benchmark output.
8. Only then embeddings, for session recall alone. Optional: reimplement mode three on LangGraph and compare.

## Series

- [CPQ Tool-Use Post-Training](https://github.com/kirankunapuli/cpq-tooluse-posttraining) · verifier-gated synthetic tool-call data for quoting and billing
- [Think Small](https://github.com/kirankunapuli/llm-think-small) · teaching a small model to reason before answering
- **Remember Long** · keeping context across sessions, and noticing when it is contradicted
- [Serve Fast](https://github.com/kirankunapuli/llm-serve-fast) · inference engineering on the same workload

Built in public as a learning exercise. Synthetic data only, no customer records, no employer systems, no vendor schemas.
