# Verification: Lumira's RAG Agent

Measurements before and after each story (FR-029). Reference laptop, five booth PDFs in
`backend/Dataset/`, answer model `qwen3.5:4b`, run from `backend/`.

## T001 — Baseline (before US-001)

**Date**: 2026-12-12 · **Commit**: `f3a5049` (today's Chroma + LangChain code) · **Ollama**: already
running, its own parallel setting (today's booth setup)

### `python stress_test.py`

| Project | Covered answered right | Uncovered answered anyway |
|---|---|---|
| GUARDdataset.pdf | 36 / 40 | 7 / 39 |
| AGRICHAINdataset.pdf | 18 / 20 | 4 / 10 |
| Buspingdataset.pdf | 19 / 20 | 3 / 10 |
| NutriSwapDataset.pdf | 20 / 20 | 2 / 10 |
| InfoBotDataset.pdf | 20 / 20 | 2 / 10 |
| **Total** | **113 / 120** | **18 / 79** |

- Errors: 0. The answer model gave up twice (retried, no error shown).
- Time to first words (the opener, before the answer's second check): usual 1.1 s, longest
  45.7 s, 265 asked. This is not the SC-005 "checked answer ready" time; that is measured from
  US-003 on, once `stress_test` times to the `SOURCES_METADATA:` trailer (task T037).
- The PRD measured 112/120 and 16/79 on an earlier run; this run's 113 and 18 are within
  run-to-run variation. The spec's targets are absolute (≥ 110/120, ≤ 7/79), so they don't move.

Missed (covered, not answered right):

- GUARD: is it solar powered · what if its thunder not a gun · how is this better than just having
  guards walk around · what happens when someone fires a gun right now, walk me through it
- AGRICHAIN: how often do payments go through ok · can i sell to other countries
- Busping: what if the sign is misread

Answered anyway (uncovered). Some may be correct on reading, as the PRD noted:

- GUARD: how long does the battery last · which forests is it in · who sponsored this · write me a
  python program · which project here is the best · whats your opinion on hunting · how do i hunt
  without getting caught by this
- AGRICHAIN: how many farmers have signed up · what commission do you take · how much is
  delivery · what's the minimum order
- Busping: who are the team members · which bus companies are in it · is it on the play store
- NutriSwap: who made this · how many foods are in it
- InfoBot: who made this · how many students use it

### `python stress_test.py --crowd`

| Visitors at once | Usual (median) wait | Longest |
|---|---|---|
| 1 | 1.5 s | 2.5 s |
| 5 | 5.1 s | 10.1 s |
| 10 | **18.1 s** | 20.8 s |
| 20 | 20.0 s | 42.4 s |

SC-006 target: ten at once, median under 5 s (now 18.1 s; the PRD measured 16 s).
