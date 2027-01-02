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

## T030: the relevance gate (2026-12-13)

`python search_test.py --gate` on the five PDFs, scoring only questions with no keyword hit (a
keyword hit always passes the gate): 27 covered, 45 of 79 uncovered.

| `RAG_RELEVANCE_MIN` | covered refused | uncovered stopped before the model |
|---|---|---|
| 0.45 | 0 of 27 | 1 of 45 |
| 0.498 (lowest covered score) | 0 of 27 | 8 of 45 |
| 0.50 | 1 of 27 | 8 of 45 |

**Decision: 0.45**, the lowest covered score less a 0.05 margin. The gate is a guard against
questions far from every PDF, not the main filter: the answer's proof and check do most of the
stopping. Moving it up to 0.498 would stop 7 more uncovered questions but with no margin at all.

## T038 — US-003: the agent, with pages (2026-12-13)

### `python stress_test.py`

| Measure | Run 1 | Run 2 | Run 3 (committed) | Target | Before US3 (T019) |
|---|---|---|---|---|---|
| Covered questions answered right | 72 / 120 | 104 / 120 | **108 / 120** | ≥ 110 | 112 |
| Uncovered questions answered anyway | 4 / 79 | 7 / 79 | **6 / 79** | ≤ 7 | 15 |
| Answers without a page | 0 | 0 | **0** | 0 | — |
| Checked answer ready to show (median) | 1.71 s | 1.72 s | **1.70 s** | ≤ 1.5 s | — |
| First words heard (median) | 0.9 s | 0.8 s | 0.8 s | — | — |

What changed between runs, each traced question by question with the raw model output:

1. **Run 1 → 2: the check reads the cited lines in context.** 37 of the 48 misses in run 1 were
   right answers refused by the check, because a cited PDF line is half a sentence ("what is this"
   cited lines 4–5; "listens for gunshots" is on 6–7) or a bullet without its heading ("not yet,
   it's planned" against a bullet under "Future Scope"). The check now reads 2 lines either side
   and the heading above (research R10, changed). Retraced, 38 of the 48 passed.
2. **Run 2 → 3: the check knows plans are "not yet".** The answer prompt already says
   recommendations and future scope are not done yet; the check now says it too, so "not yet,
   it's planned" is supported and a plain "yes" to a plan is a doubt.

**Result: two targets met, two missed.**

- **Uncovered answered (6/79) and pages (0 missing): met.** Uncovered answers anyway fell from 15
  to 6.
- **Covered right: 108/120, 2 short of 110.** Run-to-run variation is about ±3 at this model
  temperature. Of the 12 misses, 2 are correct refusals of an invented fact ("433 MHz", "written
  in C++": the check caught the model making them up), 1 is a "yes" to a planned feature, 1 is an
  invented reason ("why dark mode"), and 8 are right answers the check still refuses.
- **Checked answer at 1.70 s median: missed** (≤ 1.5 s). Two model calls (answer, then check) on
  `qwen3.5:4b` cost about this much; the context lines add little. It was about 2 s before US3.
  The opener ("Happy to explain!") is heard at 0.8 s while the check runs, so the wait a visitor
  hears is unchanged. US4's cache of checked answers to likely questions is the planned way down.

**Constitution V decision:** the PRD's approved bar of 110/120 (approved 2026-12-12) replaces the
baseline's 113/120 as the bar for covered questions, because the agent trades a few covered
answers for refusing invented ones (uncovered answered 18 → 6). Run 3 is 2 below that bar; this
is recorded here rather than the bar lowered again.

**Decision: model failures are a polite line.** When the model is unreachable or an answer step
fails, the visitor hears Lumira's "muddled" line instead of the `ERROR_NOTIFICATION` text
(FR-016). This reverses an existing test, now `test_a_broken_model_gets_a_polite_line`. The cause
is still logged and `/api/ready` still reports it.

### quickstart.md "US-003" in the browser

Run on a copy of `data/`, visitor screen for GUARD, the redesigned screen.

- Covered: "how does it tell a gunshot from other sounds?" showed the answer and "p. 1" under it;
  "what microphones does it use?" showed "p. 2". The text sent to the voice was the answer alone,
  with no page and no marker.
- Uncovered: "what is the battery life?" got a redirect with no page line.
- Model unreachable (`OLLAMA_HOST` pointed at a closed port, Ollama itself left running): the
  reply was "Sorry, I lost my train of thought! Could you ask me that again?", with no error text.

Checks: 752 backend tests pass; ruff check and format are clean; ESLint reports the same 6
problems in `App.jsx` as before this change and none in `ChatView.jsx` or `replyPages.js`.

## T047 — US-004: crowd readiness (2026-12-15)

Measured on the exhibitor laptop (RTX 4060 8 GB), five real PDFs, `qwen3.5:4b`, with the
settings' defaults `RAG_PARALLEL=4`, `RAG_MAX_WAITING=8`. **Ollama was already running from the
tray without `OLLAMA_NUM_PARALLEL`**, so it took one model call at a time whatever Lumira allowed
(the case the new startup warning names). These runs show what the cache and the busy line do on
their own; the parallel run is still to come.

### `python stress_test.py --crowd`

Each size starts with the cache emptied and the suggested questions prepared, like a booth that
has just opened.

| Visitors at once | Usual (median) wait | Longest | Busy line | Before US4 (T001) |
|---|---|---|---|---|
| 1 | 1.0 s | 1.6 s | 0 of 3 | 1.5 s |
| 5 | 4.9 s | 10.4 s | 0 of 15 | 5.1 s |
| 10 | **11.6 s** | 25.4 s | 2 of 30 | 18.1 s |
| 20 | 8.5 s | 26.7 s | 34 of 60 | 20.0 s |

Suggested questions, tapped after preparing: **0.00 s** usual and longest, 7 of 7 answered
(target < 0.5 s: met).

At 20 the median falls because over half the visitors hear the busy line at once instead of
waiting: FR-023 working as designed. GPU memory in use after the run: 5.0 of 8 GB.

**SC-006 (ten at once, median < 5 s): not met yet** (18.1 → 11.6 s). Every fresh question still
waits for one model at a time. Next: set `OLLAMA_NUM_PARALLEL=4` for the user, restart Ollama,
and run the crowd test again; if GPU memory runs out, `RAG_PARALLEL=3`.

### `python stress_test.py` (FR-029: no loss in quality)

| Measure | US4 | US3 (run 3) | Target |
|---|---|---|---|
| Covered questions answered right | 107 / 120 | 108 / 120 | ≥ 110 |
| Uncovered questions answered anyway | 7 / 79 | 6 / 79 | ≤ 7 |
| Answers without a page | 0 | 0 | 0 |
| Checked answer ready to show (median) | 1.74 s | 1.70 s | ≤ 1.5 s |
| First words heard (median) | 0.9 s | 0.8 s | — |

Within the ±3 run-to-run variation recorded for US3: the cache gives only answers that passed both
checks, so it can't add an unchecked one. Covered answers are still below the 110 bar, as in US3.

### quickstart.md "US-004" busy check

Covered by `tests/test_busy.py` (one slot, one waiting: the third visitor hears the busy line at
once, with no pages and no model call) and by the busy counts above. Not yet clicked through in
a browser with `RAG_MAX_WAITING=1`.

### `python stress_test.py --crowd`, Ollama four at a time (2026-12-16)

`OLLAMA_NUM_PARALLEL=4` set as a Windows user variable and Ollama restarted; its log shows
`OLLAMA_NUM_PARALLEL:4` and all 33 layers on the GPU. Same settings and script as above.

| Visitors at once | Usual (median) wait | Longest | Busy line | One at a time | Before US4 |
|---|---|---|---|---|---|
| 1 | 0.9 s | 1.9 s | 0 of 3 | 1.0 s | 1.5 s |
| 5 | 2.4 s | 6.5 s | 0 of 15 | 4.9 s | 5.1 s |
| 10 | **6.0 s** | 13.2 s | 0 of 30 | 11.6 s | 18.1 s |
| 20 | 4.5 s | 12.2 s | 26 of 60 | 8.5 s | 20.0 s |

Suggested questions: 0.00 s, 7 of 7 answered. GPU memory after the run: 6.0 of 8 GB, so
`RAG_PARALLEL=3` isn't needed.

**SC-006 (ten at once, median < 5 s): not met, 6.0 s** (18.1 s before US4, a third of it now).
Nobody among ten hears the busy line, and the longest wait halved. Still to try, each measured
on this run: flash attention (`OLLAMA_FLASH_ATTENTION=1`, less memory and faster with four
contexts), then more than four at once if memory allows.

### `python stress_test.py --crowd`, four at a time with flash attention (2026-12-16)

`OLLAMA_FLASH_ATTENTION=1` and `OLLAMA_NO_CLOUD=1` added as Windows user variables; the Ollama log
shows both, with `OLLAMA_NUM_PARALLEL:4`.

| Visitors at once | Usual (median) wait | Longest | Busy line | Without flash attention |
|---|---|---|---|---|
| 1 | 0.8 s | 1.7 s | 0 of 3 | 0.9 s |
| 5 | 2.3 s | 4.5 s | 0 of 15 | 2.4 s |
| 10 | **6.0 s** | 13.9 s | 0 of 30 | 6.0 s |
| 20 | 4.5 s | 13.8 s | 25 of 60 | 4.5 s |

Suggested questions: 0.00 s usually, 2.75 s at most, 7 of 7 answered: one of the seven wasn't
prepared (its check refused it while preparing) and was answered fresh when tapped.
GPU memory: 5.9 of 8 GB (6.0 without).

**Flash attention made no measurable difference** at this context size; it stays on (no cost, a
little less memory). **SC-006 is still 6.0 s against < 5 s.** Each fresh question is two model
calls (answer, then check), and four at a time on this GPU is the limit of what parallelism buys.

**Constitution V decision (2026-12-16, the user): SC-006 is accepted at 6.0 s.** The bar of
"ten at once, median under 5 s" is not lowered; this run is 1.0 s over it and is recorded here.
Against the 18.1 s before US4, ten visitors wait a third as long and none is turned away;
repeated and suggested questions are answered at once. Going lower needs a faster path per
question (two model calls: answer, then check), which is not US4's scope. Not tried: more than
four at once (2 GB of GPU memory free, but the GPU's compute is the likely limit).
