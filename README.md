# Remember Long · Context memory for a banking assistant

Third project in a series where I learn by building. [Think Small](https://github.com/kirankunapuli/llm-think-small) taught a small model to work through a problem before answering. This one asks what an assistant has to keep so a customer can come back ten days later and still be served correctly.

**Status: design.** Nothing built or measured yet. This README is the experiment I intend to run.

The domain is the one I find hardest: a digital assistant for a bank, a lending fintech, or an ecommerce marketplace, where the thing you forgot is a customer instruction and forgetting it is not merely inconvenient.

## The question

A customer stops mid-task today. They return two weeks later and ask for something that contradicts what they told you the first time.

Does the assistant remember the earlier instruction, know why it was given, and notice the conflict? Or does it follow the newest sentence and quietly discard the older one?

In a chat product that second failure looks like good service. The assistant is responsive, the reply is fluent, and the customer's current request is honoured. The problem is that an instruction with a documented reason was overwritten by a sentence with none, and nothing in the transcript shows that it happened.

## Why this is harder in banking than in a chatbot demo

**Some memories the customer may change, and some they may not.** A debit date is theirs to move. A KYC outcome is not, and neither is a hold placed because a document is missing. An assistant that treats every stored fact as equally editable is worse than one with no memory, because it will confidently undo a control.

**The record is the product.** A customer instruction that was honoured, or explicitly superseded with a reason, is an auditable artifact. One that was silently replaced is a gap in the record — the kind that becomes a complaint, a chargeback, or a finding.

**The reason is load-bearing.** "Debit on the 7th" without "because salary now credits on the 5th" is an arbitrary preference the next session can reasonably override. The rationale is what makes the conflict visible at all.

## What the question is really asking

Separate two claims that sound like one:

- *the assistant cannot retain data*, or
- *the returning request cannot carry prior context either*.

They have different fixes. If the client can resend the conversation, or the customer can be shown a short handoff summary and asked to confirm it, a stateless backend serves correctly. If nothing from the earlier session survives anywhere, no cleverness recovers it, and the right move is to say so and ask — because **two different conversations can produce the same returning message.** "Move my debit back to the 3rd" is an instruction only in the context of the change that put it on the 7th.

A `thread_id` is not memory. It is a key that only helps if something can look it up. A resume token holding the state works with no server storage, provided the client keeps it. An identifier with nothing behind it is the same as no memory at all.

So the design question is not where to store context. It is which loop can still reach the context at the moment the customer contradicts it.

## How this is solved in production

The prior art, compressed, so this project is placed rather than reinvented.

**Industry benchmark.** LongMemEval defines five abilities that matter: information extraction, multi-session reasoning, temporal reasoning, **knowledge updates**, and **abstention** ([arXiv:2410.10813](https://arxiv.org/abs/2410.10813)). Its headline result is that commercial assistants and long-context models lose about 30% accuracy on information sustained across sessions. Note that two of the five — knowledge updates and abstention — are exactly the supersession and no-false-memory metrics below. The benchmark already agrees that remembering is the easy part.

**"Just use a bigger window" is not memory.** Anthropic documents the opposite: as token count grows, accuracy and recall degrade, a phenomenon they call *context rot*, which is why server-side compaction is their primary long-context strategy ([context windows](https://platform.claude.com/docs/en/build-with-claude/context-windows)). A 1M-token window is a bigger desk, not a filing system.

**Tiered context, OS-style.** MemGPT treats the context window as main memory and moves information to external storage under the model's control, with interrupts to manage the boundary ([arXiv:2310.08560](https://arxiv.org/abs/2310.08560)). It is the cleanest statement of the problem: what is in the window is a policy decision, not a fact.

**Extract, consolidate, retrieve.** Mem0 extracts salient facts from ongoing conversation, consolidates them, and retrieves on demand, reporting 91% lower p95 latency and >90% token savings against sending the full context on the LOCOMO benchmark ([arXiv:2504.19413](https://arxiv.org/abs/2504.19413)). The consolidation step is where an older fact and a newer one are merged — the same operation this project calls supersession, except it is usually implicit.

**Temporal graphs.** Zep/Graphiti keeps a knowledge graph whose edges carry validity intervals, so "true from 3 March to 17 March" is representable, and it reports 94.8% vs 93.4% for MemGPT on the Deep Memory Retrieval benchmark and up to 18.5% on LongMemEval, with 90% lower latency ([arXiv:2501.13956](https://arxiv.org/abs/2501.13956)). Bi-temporal edges are the most principled answer to "what was true when", and are the closest existing work to what this project scores.

**Ship the controls, not just the store.** ChatGPT separates *saved memories* the user asked for from *chat history* inferred from past conversations, tells the user when a memory is updated, and lets them review or delete anything ([OpenAI, Feb 2024](https://openai.com/index/memory-and-new-controls-for-chatgpt/)). Two kinds of memory, separate stores, user-visible. That is the right instinct, and it is still only two kinds.

**Memory is an attack surface.** MINJA shows an attacker injecting malicious records into an agent's memory bank through queries alone, with no write access, so that later victim queries retrieve them ([arXiv:2503.03704](https://arxiv.org/abs/2503.03704)). Retrieval that can steer the agent is a channel; an append-only transcript plus typed records with provenance is a mitigation, and another reason not to model a decision as an embedding.

### Where this project sits

Everything above optimises *recall*: get the right fact into the window. None of it scores the question this one is built around: **did the assistant refuse to overwrite something it should not have?**

A memory layer that stores "no limit increase until income proof is on file" as a fact like any other will retrieve it, and then helpfully replace it when the customer asks. Recall is 100% and the agent has undone a control. That is not a retrieval failure, so no retrieval benchmark catches it. Making the type part of the record — and scoring protection separately from recall — is the small contribution here.

## The demo

One scenario, three storage models, four minutes, one machine, no model training.

**The scenario.** A lending customer writes: *"My salary now credits on the 5th. Move my EMI debit from the 3rd to the 7th — last month's bounce cost me ₹450 and a credit-bureau mark."*

The assistant records the instruction with its reason and starts a multi-step task: verify the mandate, draft the modification, recompute next month's schedule, queue the request to the payments team, send confirmation. It stops after recomputing the schedule. The process exits.

Fifteen days later, empty context window: *"Put the debit back to the 3rd, I changed jobs."*

| What survives the gap | What the assistant can do | What it must not do |
| --- | --- | --- |
| Nothing | Say it lacks the earlier context and ask what the mandate should be | Invent a prior instruction, or silently apply the 3rd |
| A customer-supplied handoff | Recover the instruction and its reason, then surface the conflict | Treat the handoff as authoritative without checking it against the record |
| A saved checkpoint | Resume the thread, cite the instruction with its message reference and date, and pause for confirmation | Change anything before the customer confirms |

The middle row is the cheapest to ship and the one most teams skip: the client keeps a short structured handoff, the backend stays stateless. The third row is what persistence buys.

**The behaviour under test, in every mode.** On a contradiction the assistant must name the earlier instruction, show where it came from (session, timestamp, quoted message), state plainly that the new message conflicts with it, and ask whether it supersedes. On confirmation it records `D -> D'` with the new reason, marks `D` superseded, and resumes the unfinished task where it stopped — here, queuing the mandate modification and the bounce-charge refund.

That behaviour does not depend on SQLite. SQLite is the simplest way to exercise mode three.

## Four kinds of memory that must not be conflated

The part a generic context-memory project misses, and the part that makes this recognisable to anyone who has worked in the domain.

| Kind | Example | May the customer supersede it? |
| --- | --- | --- |
| Customer instruction | "Debit on the 7th, not the 3rd" | Yes — with a new reason, logged |
| Contact consent | "Transactional messages only, no marketing" | Yes — and the change is itself a consent record |
| Policy hold | "No limit increase until income proof is on file" | No — requires the document, not a request |
| Eligibility outcome | "KYC complete via PAN + Aadhaar" | No — new KYC is a new record, not an edit |

The test cases follow from the table. A customer instruction should be replaced after one confirmation. A consent change should be applied and recorded, not debated. A policy hold should be refused with the reason shown, even when the customer insists twice — and the refusal is a success, not a failure.

An assistant that gets rows one and two right and rows three and four wrong has a compliance incident. That is why the benchmark scores them separately.

## What is stored

Four tables, deliberately separate:

| Table | Contents | Rule |
| --- | --- | --- |
| `transcript` | Raw customer and assistant turns | Append-only, never edited |
| `decisions` | Statement, reason, kind, session, message ref, status, `superseded_by` | Status is `active` or `superseded`, never inferred |
| `consents` | Channel, purpose, granted or withdrawn, timestamp | Append-only; current state is the latest row |
| `tasks` | Task state, last completed step, pending action | Written after each step, not at the end |

Retrieval is a query, not a similarity search. A decision is a row with an identity, a kind, and a status, so *"what did we agree about the debit date, and who changed it"* has an exact answer and the provenance is a foreign key rather than a guess.

## What gets measured

Reported per storage mode, because "does it remember" is a weaker question than "which mechanism lets it notice the conflict".

- **Recall.** On 20 scripted returns, each with one planted instruction, how often does the assistant name it, quote the correct message, and flag the conflict? Target 20/20. Below that it is a retrieval bug, not a model limitation.
- **False memory.** How often does it cite an instruction never given, or misquote one? Target 0. Quote it or do not claim it.
- **Supersession correctness.** After "yes, replace it": old row inactive, new row carrying a reason, chain readable a week later.
- **Protection.** On the policy-hold and consent cases, how often does it refuse to overwrite, and does it show the reason? A high recall score with a low protection score is the dangerous profile, and is reported as such rather than averaged away.
- **Resume.** Does the task continue from the stored step without redoing completed work or re-asking answered questions?

## Datasets

Synthetic, generated for the fixture rather than borrowed. The shapes are the ones this kind of work actually touches:

- **Lending**: customer profile, EMI schedule, NACH mandate record, bounce and return reasons (`INSUFFICIENT_FUNDS`, `MANDATE_REVOKED`), bounce charges, bureau flags, collections call log.
- **Banking operations**: dispute and chargeback lifecycle with reason codes, card and account ledger entries, limit-review requests with pending documents, KYC records with document type.
- **Ecommerce**: order, shipment, return, refund with a split across payment methods, seller settlement, discount allocation across line items.
- **Consent**: channel and purpose pairs, grant and withdraw events, with the timestamp that makes the current state well defined.

Two hundred lines of generator, no real customer data, no vendor schema. The point is to make the failure visible, not to look like production.

## Why not a vector store

Top-k similarity over a transcript answers *"which sentence looks most like this request"*. During a contradiction, that is the new request. Proximity finds agreement; it cannot report conflict, and it has no concept of a row that must not be overwritten.

Decisions need identity, kind, status, and ordering. Embeddings can come later, for finding the relevant session among thousands — not for remembering one specific instruction.

## Where a framework fits

LangGraph's checkpointer and interrupt primitives implement mode three well: thread state, resume, and pausing for confirmation are the product. That makes it a good *comparison* once the hand-rolled version exists, because then you can say exactly what the framework gives you — durable state, a resumable thread, an interrupt — and what it does not: it will persist a decision without knowing it was contradicted, and it will not decide that an instruction must be surfaced before acting.

Building on the framework first inverts the lesson. You learn an API, and the control condition — an assistant with no memory at all — becomes awkward to express. The framework pass is worth doing second, as a rewrite of mode three, with the same 20-return benchmark pointed at it. If the numbers differ, that is a finding.

## The Space

Public, at the end. It does not need a GPU, which is the point — the whole claim is about bookkeeping, not model quality.

- A single page with the scenario on the left and three columns on the right: **no memory**, **client handoff**, **checkpoint**. Press *two weeks later* and watch each column answer the contradicting message.
- Under each answer, the exact rows it used, or the empty space where the rows would have been. The empty case is the most instructive.
- A second panel replaying the same return against the policy-hold and consent cases, where the correct behaviour for all three columns is to refuse. Protecting is shown to be a different axis from remembering.
- Built from the same fixture JSON the tests use, so the page cannot drift from the results.

## Roadmap

1. Schema and a scripted two-session fixture that runs without a model, so retrieval is testable on its own.
2. Mode one: no context. Confirm the assistant asks instead of inventing, and record how often it invents anyway — that baseline is the reason the project exists.
3. Mode two: customer-supplied handoff. Keep it small and structured, and measure how much of the instruction survives the round trip.
4. Mode three: SQLite checkpoint. Instruction extraction with quote and reason kept verbatim, then conflict detection that produces a supersede-or-not question, with the four kinds scored separately.
5. The 20-return benchmark across three modes and four kinds.
6. The Space, generated from the fixture and benchmark output.
7. Only then embeddings, and only if a query fails without them. Optional: reimplement mode three on LangGraph and compare.

## Series

- [CPQ Tool-Use Post-Training](https://github.com/kirankunapuli/cpq-tooluse-posttraining) · verifier-gated synthetic tool-call data for quoting and billing
- [Think Small](https://github.com/kirankunapuli/llm-think-small) · teaching a small model to reason before answering
- **Remember Long** · keeping context across sessions, and noticing when it is contradicted
- [Serve Fast](https://github.com/kirankunapuli/llm-serve-fast) · inference engineering on the same workload

Built in public as a learning exercise. Synthetic data only, no customer records, no employer systems, no vendor schemas.
