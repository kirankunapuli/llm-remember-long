---
title: Remember Long · Agent Memory
colorFrom: indigo
colorTo: blue
sdk: static
app_file: index.html
short_description: An append-only memory log with a deterministic supersession gate
---

# Remember Long : Memory You Can Audit

**10/10 protected changes blocked, 40/40 cases of compaction drift detected, zero fabricated citations across 80 scripted replays.** A customer returns fifteen days later and asks to change a decision. The log decides whether that is allowed, not the model.

**The mechanism is boring on purpose.** Append-only records are the truth and every view is a projection of them, so a summary may be rewritten as often as you like without moving the answer. Supersession is decided by a deterministic gate that reads the log — stale views are refused first, then replaced records, then protected kinds, then unconfirmed instructions, then incomplete provenance.

The middle of the page is live: replay one case through four storage modes, slide a point-in-time query across the supersession, and fire the gate yourself to see which rule answers and in what order.

[Source](https://github.com/kirankunapuli/llm-remember-long) · [Sibling lab: inference](https://huggingface.co/spaces/kirankunapuli/serve-fast) · [Post-training lab](https://huggingface.co/spaces/kirankunapuli/post-training-lab) · [Reasoning lab](https://huggingface.co/spaces/kirankunapuli/reasoning-slm-lab)
