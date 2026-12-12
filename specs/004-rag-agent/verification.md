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

## T019 — US-001: Lumira's own index (PR 1)

Measured 2026-12-12 on a copy of `data/` (five real PDFs, real embedding model, qwen3.5:4b).

### quickstart.md "US-001"

| Step | Result |
|---|---|
| 1. First start | All five PDFs indexed in 2.2 s; pages, sections and titles right; `Dataset/` and `chroma_db/` unchanged (tree hashes compared) |
| 2. Restart | Nothing re-indexed (0.00 s) |
| 3. Upload a text PDF | Covered by automated tests (`test_files_index.py`); not clicked through in a browser |
| 4. Blank / scanned PDF | `failed`: "no readable text (is it a scan?)"; shown in the file list |
| 5. Delete | 0 passages and 0 keyword entries left for the project |
| 6. Crash mid-build, restart | No `building` rows; the previous version still answers |

Header/footer removal dropped no line from any of the five PDFs. NutriSwap page 5 is blank.

### `python stress_test.py` (unchanged script)

| | T001 baseline | US-001, first run | US-001, with the line-layout fix |
|---|---|---|---|
| Covered right | 113/120 | 107/120 | **112/120** |
| Uncovered answered anyway | 18/79 | 15/79 | **15/79** |
| Errors | 0 | 0 | 0 |
| First words: usual / longest | 1.1 s / 45.7 s | 1.1 s / 6.9 s | 1.1 s / 4.2 s |

**Constitution V decision for this PR:** answers within ±2 of the baseline. Met: 112 vs 113.

**The first run's −6, explained.** The words given to the answer model were identical; only the
line ends differed. pypdf ends each line `" \n"`; the index joined lines with a bare `"\n"`.
The six questions that flipped, asked six times each: old layout 26/36, new layout 18/36
("what did you train it on" 6/6 → 0/6). With a bare `"\n"` the model paraphrased and added
words not in the PDF ("*specific* gunshot recordings and *typical* forest sounds"); with
`" \n"` it quoted the PDF ("curated gunshot datasets and recorded forest soundscapes"). The
notes now keep `" \n"` (`answers.LINE_BREAK`, pinned by a test). The two InfoBot refusals in
the first run were noise (6/6 and 5/6 on rerun).

Lesson for US-003: the 4B model is sensitive to layout. Any change to the text it reads
(line numbers) is measured the same way before it is trusted.

## T025 — US-002: hybrid search (PR 2)

`python search_test.py`, 2026-12-12: a fresh index of the five PDFs in a temporary folder,
BM25 top 30 + cosine top 30 fused with RRF (k = 60), each covered question searched within its
own project. A hit is right when its passage matches the question's answer pattern.

| Measure | Result | Target |
|---|---|---|
| recall@1 | 86/120 = 71.7% | — |
| recall@4 | **114/120 = 95.0%** | ≥ 95% (SC-002) |
| recall@8 | **120/120 = 100%** | — |
| MRR@8 | 0.822 | — |
| Search time | median 9.3 ms, p95 10.4 ms | < 50 ms |
| Passages from another project | 0 | 0 |

The PRD's prototype measured 96% / 100% in 8 ms. Not in the first four: "how fast is the alert"
(GUARD, rank 7), "how often do payments go through ok" (AGRICHAIN, 5), "do you pay for licences"
(Busping, 5), "does it have another name" (NutriSwap, 5), "how long do they take now" (InfoBot,
7), "which semester project is this" (InfoBot, 6).

Answers today are unchanged by this PR: all five PDFs fit whole (≤ 18,000 characters), so search
only serves longer PDFs and all-projects chat until US-003 uses it for the gate and the pages.

**Relevance gate, first look (calibrated in T030).** The top hit of 93 of the 120 covered
questions is a keyword hit; the other 27 have a cosine of at least 0.498, and the lowest top
cosine of any covered question is 0.412. All 79 uncovered questions also pass at that threshold:
34 have a keyword hit on top, and the other 45 sit on a nearby topic with a cosine above 0.412.
So the gate alone will not stop off-PDF questions about the project; it only catches questions
with nothing in common with the PDF. The answer checks in US-003 remain what stops the rest.

## T026: the reranker (2026-12-12)

Downloaded with the user's go-ahead: `Xenova/ms-marco-MiniLM-L-6-v2` (88 MB on disk), FastEmbed
`TextCrossEncoder`, scoring `context header + passage text`. Measured with `search_test.py`, with
the fused results re-sorted by the reranker before the top 8 are taken. "Depth" is how many fused
passages the reranker re-sorts. The timings are search plus rerank, on the booth laptop's CPU.

| Depth | recall@1 | recall@4 | recall@8 | MRR@8 | Median | p95 |
|---|---|---|---|---|---|---|
| none (today) | 71.7% | 95.0% (114) | 100% | 0.822 | 9.5 ms | 12.4 ms |
| 8 | 80.8% | 97.5% (117) | 100% | 0.892 | 115 ms | 154 ms |
| 12 | 81.7% | 98.3% (118) | 100% | 0.899 | 154 ms | 205 ms |
| 16 | 80.8% | 98.3% (118) | 99.2% | 0.890 | 189 ms | 289 ms |
| 20 | 80.8% | 98.3% (118) | 99.2% | 0.890 | 208 ms | 262 ms |
| 30 | 80.8% | 98.3% (118) | 99.2% | 0.890 | 177 ms | 241 ms |

**Decision: left out.** At depth 12 and above it passes FR-012's bar (+3.3 points recall@4).
Passing that bar is required, not enough on its own, and three things weigh against it:

1. **It breaks SC-002.** Search goes from 9.5 ms to 115–210 ms against a 50 ms limit. It also
   takes about a tenth of SC-005's 1.5 s budget for a checked answer.
2. **The agent would gain nothing.** R9 gives the model the whole PDF when it fits (all five do
   today), or else the top 8 passages in document order. Recall@8 is already 100% without the
   reranker, and putting the passages in document order discards its re-sorting. What it improves,
   the order within the top 8, never reaches the model.
3. **The gain is thin and tuned on the test.** +4 questions of 120, and the depth that keeps
   recall@8 at 100% (12) was picked on these same 120 questions. At depths 16–30 it pushes one
   right passage out of the top 8 ("how often do payments go through ok").

Removed in this PR: the `rag_reranker` setting, its `.env.example` entry and its config test
cases. A test now checks the setting stays gone. The downloaded model sits unused in
`backend/data/models/fastembed/` (git-ignored) and can be deleted. Revisit it only if the agent
ever hands the model fewer passages than it finds.
