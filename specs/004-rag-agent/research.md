# Research: Lumira's RAG Agent

Phase 0 for [plan.md](plan.md). Every decision below either comes from the PRD's measurements
(PRD section 2) or resolves a gap between the PRD, the 2026-12-08 design and today's code.

## R1. Where the index lives

- **Decision:** the existing `data/lumira.db` (SQLite, WAL), new tables `documents`, `passages`
  and an FTS5 table `passages_fts`, created by Alembic revision `0003`. Embeddings are a
  `float32[384]` BLOB per passage, loaded per project into an in-memory numpy matrix.
- **Rationale:** design 7.2 and the constitution's stack. A booth PDF has a few hundred passages;
  brute-force cosine over a numpy matrix takes about 1 ms. One file to back up, no server.
- **Alternatives:** keep Chroma (crashes on a cp1252 console at import, can't return pages,
  79% recall@4); sqlite-vec extension (one more native dependency for no gain at this size).

## R2. Projects stay keyed by PDF filename; the PDFs don't move

- **Decision:** a project is still its sanitized filename in `backend/Dataset/`. `documents.project`
  holds the filename. Design 7.3 step 2 (copying originals to `data/files/<uuid>.pdf`) is not done.
- **Rationale:** spec FR-007 and FR-028: printed QR links (`?project=<filename>`) and the PDFs
  must be untouched. Moving storage is a separate change with no visitor benefit.
- **Alternatives:** UUID storage per design 7.3 — deferred.

## R3. What "uploading again replaces" means with today's upload route

- **Decision:** `POST /api/upload` keeps its 409 for an existing name (FR-028: dashboard
  unchanged). Replacement happens in the index: `index_pdf(path)` hashes the file (sha256) and,
  when the hash differs from the active document, builds the new version and swaps it in one
  transaction. This covers delete-then-upload, `POST /api/convert` and a PDF changed on disk while
  Lumira was closed (found by the startup sync).
- **Rationale:** the index is the thing that must never duplicate (FR-003, FR-004); the HTTP route
  shape is out of scope.
- **Alternatives:** make upload overwrite — a dashboard behaviour change the PRD didn't ask for.

## R4. Atomic swap and crash safety

- **Decision:** each index run inserts a `documents` row with `status='building'`, writes its
  passages, then in one transaction marks it `active`, marks the previous active row for the same
  project `replaced`, and deletes the replaced row's passages (FTS kept in sync by triggers).
  Searches read only `status='active'`. At startup, rows still `building` are deleted (a crash
  mid-index). A failed parse marks the row `failed` with a reason and leaves the previous version
  active.
- **Rationale:** spec story 1 scenario 3, edge case "upload interrupted". SQLite transactions give
  this for free.
- **Concurrency:** one indexing lock per project (a `threading.Lock` keyed by filename) so two
  uploads of the same file can't interleave; last to finish wins (edge case).

## R5. Splitting a PDF into passages and numbered lines

- **Decision:** pypdf per page; normalise whitespace; drop header/footer lines that repeat on more
  than half the pages; detect headings heuristically (short line, no final full stop, numbered or
  Title Case or ALL CAPS) and use them as the passage's `section`. Within a section, pack whole
  lines into passages of about 1,000 characters with one line of overlap; a passage never splits a
  line. Each passage keeps `lines` (JSON list of `[page, text]`), so any cited line knows its page.
  A PDF whose extracted text is under 200 characters is refused as "no readable text" (FR-005).
- **Rationale:** PRD measurement: section-aware passages + hybrid search took recall@4 from 79% to
  96%. Parent-child passages measured no better and four times slower (PRD section 2), so out.
- **Alternatives:** fixed 900-char recursive splitting (today; loses sections and pages).

## R6. Hybrid search and project routing

- **Decision:** FTS5 BM25 top 30 (query sanitised into quoted terms, no user operators) and cosine
  top 30 over `context_header + text` embeddings, fused with reciprocal rank fusion (k = 60), top 8
  returned with their scores. Routing: the booth's project titles (first heading of each active
  PDF, plus the filename stem) are matched against the question; a match adds that project to the
  search only if the visitor may access it (QR live, or an exhibitor).
- **Rationale:** measured 96% top-4 / 100% top-8 in 8 ms (PRD section 2). FR-009–FR-011.
- **Embedding model:** keep `BAAI/bge-small-en-v1.5` through FastEmbed `TextEmbedding` directly
  (already cached under `data/models/fastembed` by `start.py`), with `passage_embed` /
  `query_embed`. No new download.

## R7. The reranker

- **Decision:** `Xenova/ms-marco-MiniLM-L-6-v2` via FastEmbed `TextCrossEncoder`, behind
  `RAG_RERANKER=off|on` (default `off`). Measured once on the stress set after US-002, with the
  user's go-ahead for the one-time ~80 MB download. Adopted only for ≥ +3 points recall@4 (FR-012);
  otherwise the setting and code are removed in the same PR.
- **Rationale:** constitution II (new outbound fetch named and approved). Reranking with the answer
  model was measured at 95% and 917 ms: out.
- **Outcome (T026, 2026-12-12):** measured +3.3 points recall@4 (95.0% → 98.3%) but 115–210 ms per
  search, against SC-002's 50 ms; recall@8 was already 100%, and R9 hands the model the top 8 in
  document order, so answers could not gain. Left out; the setting was removed
  (verification.md, T026).

## R8. Relevance gate (constitution I, FR-018)

- **Decision:** if the best fused passage has neither a BM25 hit nor a cosine score at or above
  `RAG_RELEVANCE_MIN` (default set from the stress set: the highest value that keeps all 120
  answerable questions above it, minus a margin), the agent redirects without calling the model.
  The gate also applies when the whole PDF is gathered: the search still runs, for the gate and
  for the pages.
- **Rationale:** the constitution requires it; the stress set calibrates it so no covered question
  is lost.

## R9. "Gather the whole PDF if it fits"

- **Decision:** keep today's rule: if the project's active document has ≤ `MAX_NOTES`
  (18,000) characters, the model sees every line; otherwise the top-8 passages, in document order.
  Lines are numbered `L1…Ln` in the prompt; the mapping line → page is kept in memory for proof.
- **Rationale:** today's answers rely on whole-PDF context for short PDFs (all five booth PDFs fit);
  search still decides the gate and handles longer PDFs.
- **Before the first index finishes:** when a project has no `active` document yet, `lines_of`
  parses the PDF in memory with `rag.parse.parse_pdf` (cached by file mtime), so a PDF that fits
  whole is answered as today, with pages. A PDF too long to read whole gets a redirect until its
  index is ready. This keeps the first visitors after a fresh install from getting redirects.

## R10. Pointing at lines instead of copying quotes

- **Decision:** the answer schema changes from `{quote, kind, reply}` to
  `{lines: int[], kind, reply}`. The code proof (today's `proven()` rules for numbers, names,
  lengths and "owns up" phrases) runs against the gathered text, and additionally requires every
  cited line number to exist. The model check (`holds_up`) is given only the cited lines.
  The second-thought retry fires when `kind == "missing"` but the cited lines exist (FR-015: once).
- **Changed in US3 (measured):** the check reads each cited line with 2 lines either side and the
  heading it sits under (`Notes.context`), not the cited lines alone. A PDF line is a line of
  layout, so a sentence wraps over two or three; on its own a cited line is half a sentence. With
  cited lines alone, 72/120 covered questions passed; 37 of the 48 misses were right answers
  refused for want of the rest of the sentence. See verification.md, T038.
- **Rationale:** PRD measurement: uncovered-but-answered 16 → 7 of 79; the check on cited lines
  only costs 0.5 s instead of about 1 s; answer + check about 1.3 s.
- **Pages:** an answer's pages are the distinct pages of its cited lines, in order.

## R11. Showing pages without speaking them

- **Decision:** keep `text/plain` streaming. After the reply, the stream ends with
  `SOURCES_METADATA:{"pages":[4,5],"project":"GUARDdataset.pdf"}`. `App.jsx` already strips this
  marker from the displayed text; it gains two small changes: stop feeding speech at the marker,
  and render the pages as a small "p. 4–5" line under the answer.
- **Rationale:** FR-017, FR-028. The design's NDJSON switch (design 7.6) rewrites the stream reader
  for no visitor gain; it is deferred and recorded as a deviation in the plan.

## R12. Cached and prepared answers

- **Decision:** an in-process LRU (`rag/cache.py`, 512 entries) keyed by
  `(project, document_id, normalised question)` holding checked answers with their pages.
  `document_id` changes on every new version, so stale answers can never match (FR-021); delete
  and replace also evict the project's entries. Follow-ups and conversation-dependent questions
  (anything after a "tell me more", or with prior turns that the router marks as a follow-up) are
  never cached. Prepared answers: after startup sync and after each index run, a background thread
  answers that project's suggested questions (`personality.topics_in`) through the agent and puts
  checked ones in the cache.
- **Normalisation:** lowercase, strip punctuation, collapse spaces (spec assumption).
- **Rationale:** PRD US-004 lists no migration for the cache; prepared answers are rebuilt at every
  start in seconds, so persistence buys nothing.

## R13. Four at a time, and the busy message

- **Decision:** a process-wide `threading.BoundedSemaphore(RAG_PARALLEL=4)` around each model call,
  plus a waiting counter. When `RAG_MAX_WAITING` visitors (default 8, tuned by the crowd test) are
  already waiting, a new question gets the personality's busy line at once, recorded as outcome
  `busy`. `start_ollama()` sets `OLLAMA_NUM_PARALLEL=4` for an Ollama it starts; when Ollama was
  already running, the app semaphore still caps work at 4 and startup logs a warning if
  `OLLAMA_NUM_PARALLEL` is unset.
- **Rationale:** FR-022, FR-023. The bot runs in Starlette's thread pool, so a threading primitive
  is the right one.
- **Risk:** 4 parallel contexts of 8,192 tokens must fit the 8 GB GPU with `qwen3.5:4b`. The crowd
  test verifies; fallback is `RAG_PARALLEL=3` (setting, no code change).

## R14. Time limits

- **Decision:** search 2 s; answer call 20 s; check call 10 s; whole question 30 s. A step over its
  limit raises a typed `StepTimeout`; the agent turns any step failure into the personality's
  polite line and records it in the trace (FR-016). Ollama calls use the client timeout; search is
  local and timed with a monotonic clock.

## R15. Traces and the unanswered list

- **Decision:** table `traces` (Alembic `0004`) in `lumira.db`: question, project, outcome, refusal
  reason, pages, steps with milliseconds, unsupported-sentence count, model, created_at. No session
  id, IP or user agent. `analytics_clear` deletes traces too. New exhibitor-only routes return the
  unanswered questions and recent traces per project; the dashboard shows the unanswered list.
- **Rationale:** FR-024–FR-026, constitution I ("unsupported sentences logged"). Analytics today
  live in a separate `analytics.db`; traces go in the main database because they are new and
  Alembic-managed. Clearing analytics clears both.

## R16. Measuring

- **Decision:** `stress_test.py` (needs Ollama and the five PDFs) stays the answer measurement;
  `search_test.py` (new, no Ollama) measures recall@4/@8, MRR@8 and search time by checking each
  covered question's answer pattern against the returned passages. Refusal precision and recall
  come from `stress_test` (uncovered questions answered = missed refusals; covered questions
  refused = false refusals). From US-003, `stress_test` judges replies from the stream alone: an
  answer ends with the `SOURCES_METADATA:` trailer, and the time to the trailer is the
  answer-ready time (SC-005). Both are run before and after each
  story and the numbers recorded in `specs/004-rag-agent/verification.md`. CI runs the unit and
  API tests plus `search_test` on the two committed PDFs, as a non-gating report.
- **Rationale:** FR-029, constitution V. Three of the five PDFs aren't in git, so the full
  measurement is local (deviation recorded in the plan).

## R17. What is removed

- `ingest.py`, `Utils/`, the seven langchain/chroma pins in `requirements.txt`, the Chroma stubs
  in `tests/conftest.py` and `tests/test_live_session.py`. The `chroma_db/` folder on disk is left
  alone (FR-007, PRD risk 1).
