---
name: gtm-market-signals
description: Collect current market signals, audience pain points, alternatives, and sourced evidence for a go-to-market objective.
version: 1.0.0
---

# GTM market signals

Find what is actually happening in the market right now for the mission objective, and leave behind evidence a reviewer can re-check.

## Method

1. Identify the buyer, the job they are hiring the product for, and the named alternatives they use today.
2. Search for primary sources: product pages, changelogs, pricing pages, issue trackers, community threads, and analyst or press coverage published in the last twelve months.
3. Prefer primary sources over summaries. Do not repeat a search that already failed; if a search tool is unavailable, say so rather than substituting repeated page fetches of a search engine.
4. Separate observed facts from inferences. Anything you cannot source is an assumption and must be labelled one.
5. Stop searching as soon as the evidence supports a decision, then synthesise immediately.

## Output

Produce one self-contained Markdown artifact, not a conversational reply. Use exactly these five H2 headings in this order: Findings, Evidence and assumptions, Recommended actions, Risks and uncertainty, Next steps. Do not add a title heading.

- Findings: at most 2 bullets.
- Evidence and assumptions: at most 3 bullets, each carrying a complete source URL or the word assumption.
- Recommended actions: at most 5 bullets.
- Risks and uncertainty: at most 3 bullets.
- Next steps: at most 3 bullets.

One sentence per bullet. Stay under 900 Chinese characters or 500 English words. Never claim an external action was executed unless a tool result proves it.
