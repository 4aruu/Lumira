---

description: "Task list for Lumira's RAG Agent"
---

# Tasks: Lumira's RAG Agent

**Input**: Design documents from `specs/004-rag-agent/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/http.md](contracts/http.md), [contracts/modules.md](contracts/modules.md), [quickstart.md](quickstart.md)

**Tests**: Included. Constitution V requires TDD: in every story, write the test tasks first and watch them fail before the implementation tasks.

**Organization**: One phase per user story; each story is one PR (plan.md, "Delivery"). Every task ends with `ruff check . && ruff format --check . && pytest -q` green from `backend/`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: US1–US5 = spec user stories 1–5 = PRD US-001–US-005
- Paths are relative to the repository root

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Baseline numbers and the empty package, before any behaviour changes

- [X] T001 Run the baseline from quickstart.md ("Baseline") and record covered/uncovered/answer-time/crowd numbers with date and model in `specs/004-rag-agent/verification.md`
- [X] T002 [P] Create the empty package `backend/rag/__init__.py` (module docstring only) and add `rag` to the lint/coverage paths in `backend/pyproject.toml` if paths are listed there

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Settings every story reads

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [X] T003 Write failing tests in `backend/tests/test_config.py` for new settings: `rag_parallel` (int 1–8, default 4), `rag_max_waiting` (int 0–100, default 8), `rag_relevance_min` (float 0–1, default 0.0 until calibrated in T029), `rag_reranker` (`off`|`on`, default `off`); an invalid value fails startup naming the variable
- [X] T004 Add those four fields to `Settings` in `backend/core/config.py` and document them in `backend/.env.example`

**Checkpoint**: Settings ready; stories can start

---

## Phase 3: User Story 1 - An uploaded PDF is searchable at once and reliably (Priority: P1) 🎯 MVP

**Goal**: Lumira's own index in `lumira.db` replaces Chroma; answers unchanged (research R1–R5, R17)

**Independent Test**: quickstart.md "US-001: index" steps 1–6

### Tests for User Story 1 ⚠️ write first, watch fail

- [X] T005 [P] [US1] Write `backend/tests/test_parse.py`: sections from detected headings; every line keeps its page; passages ≈1,000 chars never split a line; repeated header/footer lines dropped; title = first heading else filename stem; text under 200 chars raises `Unreadable` (build small PDFs with fpdf2 in the test)
- [X] T006 [P] [US1] Write `backend/tests/test_index.py` on a temp DB: first index creates one `active` document; same file again is a no-op (same `documents.sha256`); changed file swaps atomically (old row `replaced`, its passages gone, no duplicates); a search during a build sees only the previous `active` version; a stale `building` row is removed by `sync_all`; unreadable PDF → `failed` with `documents.error`, previous version still active; `remove()` deletes documents, passages and FTS rows; `sync_all` indexes new PDFs, drops documents whose file is gone, and never writes to `Dataset/` or `chroma_db/`; with no active document yet, `rag.store.lines_of` returns the in-memory parse of the PDF with pages (research R9)
- [X] T007 [P] [US1] Extend `backend/tests/test_db.py`: `alembic upgrade head` creates `documents`, `passages`, `passages_fts` and the partial unique index `ux_documents_active`; FTS triggers keep `passages_fts` in sync on insert/delete
- [X] T008 [P] [US1] Extend `backend/tests/test_live_session.py` and add upload/delete cases to `backend/tests/test_upload_validation.py`: upload schedules `rag.index.index_pdf`; delete calls `rag.index.remove`; `GET /api/files` items carry `index` (`building`|`ready`|`failed`) and `index_error` (contracts/http.md); remove the `files.Chroma` stub

### Implementation for User Story 1

- [X] T009 [US1] Add `Document` and `Passage` to `backend/db/models.py` with every column and constraint of data-model.md `documents.id`, `documents.project`, `documents.sha256`, `documents.status`, `documents.title`, `documents.page_count`, `documents.char_count`, `documents.error`, `documents.created_at`, `passages.id`, `passages.document_id`, `passages.project`, `passages.ord`, `passages.section`, `passages.page_start`, `passages.page_end`, `passages.text`, `passages.lines`, `passages.context_header`, `passages.embedding`
- [X] T010 [US1] Write Alembic revision `backend/db/migrations/versions/0003_search_index.py` (revises `0002`): both tables, `ux_documents_active`, indexes on `documents.project` and `passages.document_id`, the FTS5 table `passages_fts` and its three triggers per data-model.md "passages_fts" (raw `op.execute`), and a full downgrade
- [X] T011 [US1] Implement `parse_pdf` and `Unreadable` in `backend/rag/parse.py` per research R5 and contracts/modules.md
- [X] T012 [US1] Implement `backend/rag/store.py`: a FastEmbed `TextEmbedding("BAAI/bge-small-en-v1.5")` loader (`load_embedder()`, cache from `FASTEMBED_CACHE_PATH`), `active_document`, `lines_of` (falls back to `rag.parse.parse_pdf` of the file, cached by mtime, while the project has no active document; research R9), `vectors` cached per `(project, document_id)`, `forget` (data-model.md "In-memory structures")
- [X] T013 [US1] Implement `index_pdf`, `remove`, `sync_all` in `backend/rag/index.py` per research R3–R4: sha256 no-op, `building` → `active` swap in one transaction, per-project `threading.Lock`, `failed` with reason, structured logging (no `print`)
- [X] T014 [US1] Point `backend/services/answers.py` at the new index: `notes_for` reads `rag.store.lines_of` for a fitting PDF, and `_search` becomes a cosine search over `rag.store.vectors` (temporary until US2), keeping its return shape so answers don't change
- [X] T015 [US1] Switch `backend/routes/files.py` upload, convert and delete to `rag.index.index_pdf` / `rag.index.remove`; add `index`/`index_error` to `list_files` items; drop the Chroma and `ingest` imports
- [X] T016 [US1] In `backend/main.py` lifespan, call `rag.store.load_embedder()` and run `rag.index.sync_all(Dataset dir)` in a background thread; register readiness check `search_index` in `backend/core/readiness.py` (contracts/http.md "GET /api/ready")
- [X] T017 [P] [US1] Show "Processing…" / "Couldn't read this PDF: <reason>" from `index`/`index_error` in `frontend/src/components/Dashboard.jsx`
- [X] T018 [US1] Delete `backend/ingest.py` and `backend/Utils/`; remove the seven langchain/chromadb pins from `backend/requirements.txt`; update the `isolated_storage` docstring in `backend/tests/conftest.py`; `grep -ri "langchain\|chroma" backend --include=*.py` returns nothing outside comments about the old folder
- [X] T019 [US1] Run quickstart.md "US-001" steps 1–6 and `python stress_test.py`; `stress_test.py` must run unchanged; record in `specs/004-rag-agent/verification.md` (answers within ±2 of the T001 baseline, with that tolerance recorded as the constitution V decision for this PR)

**Checkpoint**: PR 1 — Chroma gone, every PDF indexed with pages, no visitor-visible change

---

## Phase 4: User Story 2 - Search finds the right passage (Priority: P1)

**Goal**: hybrid keyword + meaning search with RRF, project routing and the relevance gate (research R6–R8)

**Independent Test**: quickstart.md "US-002: search"

### Tests for User Story 2 ⚠️ write first, watch fail

- [X] T020 [P] [US2] Write `backend/tests/test_search.py`: an exact-word question ranks the keyword passage first; a synonym question ranks the meaning passage in the top 4; RRF with k=60 merges two known rankings correctly; user text with FTS operators (`"`, `*`, `NEAR`, `-`) never errors; results are only from the given projects and only from `active` documents; `route_projects` adds a named project only when `allowed()` says so; `relevant()` is false when nothing passes `rag_relevance_min` and there is no keyword hit
- [X] T021 [P] [US2] Write `backend/search_test.py` (runnable script, no Ollama): for every covered question in `stress_questions.PROJECTS`, a hit is right when its passage text matches the question's answer pattern; prints recall@4, recall@8, MRR@8, median and p95 search ms, and cross-project hits (must be 0)

### Implementation for User Story 2

- [X] T022 [US2] Implement `search`, `Hit` and the FTS query sanitiser in `backend/rag/search.py`: BM25 top 30 joined to `passages` scoped by `passages.project` and active `documents.status` (data-model.md), cosine top 30 from `rag.store.vectors`, RRF k=60, top k
- [X] T023 [US2] Implement `route_projects` (matches `documents.title` and filename stems, data-model.md) and `relevant` in `backend/rag/search.py`
- [X] T024 [US2] Replace the temporary `_search` in `backend/services/answers.py` with `rag.search.search` (passages returned in document order)
- [X] T025 [US2] Run `python search_test.py`; record recall@4/@8, MRR@8 and timing in `specs/004-rag-agent/verification.md` (target ≥ 95%, < 50 ms)
- [X] T026 [US2] Reranker decision (research R7): ask the user before the ~80 MB download; if approved, add the `rag_reranker == "on"` path with FastEmbed `TextCrossEncoder` in `backend/rag/search.py`, run `search_test.py` both ways, and keep it only for ≥ +3 points recall@4, else remove the path, the `rag_reranker` setting (T004) and its test cases in `backend/tests/test_config.py` (T003) in this PR; record the result either way in `specs/004-rag-agent/verification.md`
- [X] T027 [US2] Add `search_test.py` as a non-gating step in `.github/workflows/ci.yml` (two committed PDFs; plan.md Complexity Tracking)

**Checkpoint**: PR 2 — recall@4 ≥ 95% in < 50 ms

---

## Phase 5: User Story 3 - Every answer is checked and knows its page (Priority: P1)

**Goal**: the agent of PRD section 3: cited lines, code proof, check on cited lines, one retry, pages shown not spoken (research R8–R11, R14)

**Independent Test**: quickstart.md "US-003: agent"

### Tests for User Story 3 ⚠️ write first, watch fail

- [ ] T028 [P] [US3] Write `backend/tests/test_agent.py` with `tests/fake_ollama.py`: answer cites lines → pages are the distinct pages of those lines; a cited line number that doesn't exist → refused (`proof`); a number or name not in the gathered text → refused; check says unsupported → refused (`check`); `missing` with real cited lines → exactly one retry, never two; gate fails → refused (`gate`) and the fake model was not called; a step over its time limit → polite line, reason `timeout`; whole PDF ≤ 18,000 chars gathered whole, longer PDFs gathered from search; the check is given only the cited lines
- [ ] T029 [P] [US3] Extend `backend/tests/test_conversation.py` and `backend/tests/test_answers.py`: small talk, nonsense, "tell me more", repeat and the five moods behave as before; a checked answer's stream ends with `SOURCES_METADATA:{"project":…,"pages":[…]}`; redirects, small talk and `ERROR_NOTIFICATION:` have no trailer (contracts/http.md)

### Implementation for User Story 3

- [ ] T030 [US3] Calibrate `rag_relevance_min`: script mode in `backend/search_test.py --gate` printing the lowest top score over the 120 covered questions and how many of the 79 uncovered fall below candidate thresholds; set the default in `backend/core/config.py` (research R8) and record it in `specs/004-rag-agent/verification.md`
- [ ] T031 [US3] In `backend/services/answers.py`, change the draft schema from `quote` to `lines: int[]` with the prompt numbering lines `L1…Ln`; keep `proven()`'s number/name/length/owns-up rules, add "every cited line exists"; `holds_up` receives only the cited lines; the second-thought retry keys on cited lines (research R10)
- [ ] T032 [US3] Implement `backend/rag/agent.py` per contracts/modules.md: route → remember → gather (whole PDF or search, gate always run) → answer → prove → check → retry once → `Reply` or `Refusal` with reason; per-step time limits and typed `StepTimeout` (research R14)
- [ ] T033 [US3] Make `backend/bot.py` a thin doorway: keeps `ask_lumira`, visitor memory and personality wording; calls `rag.agent.answer`; yields the `SOURCES_METADATA:` trailer after a checked answer; any agent failure becomes the personality's polite line
- [ ] T034 [US3] Update `/api/suggestions` in `backend/routes/chat.py` to read the project's lines via `rag.store.lines_of` (same response shape)
- [ ] T035 [P] [US3] In `frontend/src/App.jsx`, stop passing text to `speakText` from `SOURCES_METADATA:` on, and parse the trailer into `msg.pages` / `msg.sourceProject`
- [ ] T036 [P] [US3] Show a small "p. 4–5" line under an answer that has pages in `frontend/src/components/ChatView.jsx` (and `ChatView.css`); nothing for answers without pages
- [ ] T037 [US3] Make `backend/stress_test.py` judge replies from the stream alone (research R16): a reply is an answer when it ends with the `SOURCES_METADATA:` trailer; count answers without pages (SC-008, must be 0); time to the trailer is the answer-ready time (SC-005); time to the first words stays the crowd wait (SC-006); stop using `bot._NOT_COVERED` and `bot._visitor`
- [ ] T038 [US3] Run `python stress_test.py` and the browser checks of quickstart.md "US-003"; record in `specs/004-rag-agent/verification.md` (≥ 110/120, ≤ 7/79, 0 answers without pages, ≤ 1.5 s median to a checked answer) and record the PRD's approved 110/120 bar (2026-12-12) as the constitution V decision for the lower answer bar

**Checkpoint**: PR 3 — checked answers with pages; refusals polite; numbers met

---

## Phase 6: User Story 4 - Ten visitors at once still get quick answers (Priority: P2)

**Goal**: cached and prepared answers, four parallel model calls, a kind busy reply (research R12–R13)

**Independent Test**: quickstart.md "US-004: crowd"

### Tests for User Story 4 ⚠️ write first, watch fail

- [ ] T039 [P] [US4] Write `backend/tests/test_cache.py`: same question after case/space/punctuation normalisation hits; a new `documents.id` for the project misses (data-model.md "In-memory structures"); `evict` on delete/replace; follow-ups are never stored; only checked replies are stored; LRU holds at most 512; `prepare(project)` fills the cache with the project's suggested questions
- [ ] T040 [P] [US4] Write `backend/tests/test_busy.py`: with `rag_parallel=1` and `rag_max_waiting=1`, a third simultaneous question gets the busy line at once (no model call) and its stream has no trailer; at most `rag_parallel` model calls run concurrently; after the project's QR is deactivated, a visitor asking a cached question gets the 403, not the cached answer
- [ ] T041 [P] [US4] Extend `backend/tests/test_preflight.py`: `start_ollama` passes `OLLAMA_NUM_PARALLEL` equal to `rag_parallel` in the child environment; startup logs a warning when Ollama is already running and the variable is unset

### Implementation for User Story 4

- [ ] T042 [US4] Implement `backend/rag/cache.py` (`get`, `put`, `evict`, `prepare`) per research R12; call `evict` from `rag.index.index_pdf` swaps and `rag.index.remove` in `backend/rag/index.py`
- [ ] T043 [US4] Add the bounded semaphore and waiting counter around model calls in `backend/rag/agent.py`, and a cache lookup before gather / store after a checked answer (research R13)
- [ ] T044 [P] [US4] Add a `busy` line set to `backend/services/personality.py` (warm, short, asks to try again in a moment) and a test case in `backend/tests/test_personality.py`
- [ ] T045 [US4] Set `OLLAMA_NUM_PARALLEL` in `start_ollama` and warn otherwise in `backend/core/preflight.py`
- [ ] T046 [US4] In `backend/main.py`, after `sync_all`, run `rag.cache.prepare` for every indexed project in the background; `rag.index.index_pdf` triggers `prepare` for its project after a swap
- [ ] T047 [US4] Run `python stress_test.py --crowd`, the suggested-question timing and the busy check of quickstart.md "US-004"; record in `specs/004-rag-agent/verification.md` (median < 5 s, suggestions < 0.5 s); if VRAM runs out, set `rag_parallel` to 3 and re-measure

**Checkpoint**: PR 4 — ten at once under 5 s median

---

## Phase 7: User Story 5 - The exhibitor sees what Lumira couldn't answer (Priority: P3)

**Goal**: a trace per answer and an unanswered list on the dashboard (research R15)

**Independent Test**: quickstart.md "US-005: traces"

### Tests for User Story 5 ⚠️ write first, watch fail

- [ ] T048 [P] [US5] Write `backend/tests/test_trace.py`: one row per question for every outcome (`answered`, `refused`, `small_talk`, `busy`, `failed`) with steps and ms; cache hits set `traces.cached`; `traces.grounding` is the share of drafted sentences kept, and null for gate, small talk and busy; no session id, IP, user agent or reply text anywhere in the row; `unanswered()` groups refused questions with counts; `clear()` empties the table
- [ ] T049 [P] [US5] Write `backend/tests/test_unanswered_routes.py`: both new routes require an exhibitor (401 without); `limit` outside 1–200 is a 422; response shapes match contracts/http.md; `DELETE /api/analytics/clear` empties `traces`; update `backend/tests/test_route_table.py` for the two new routes

### Implementation for User Story 5

- [ ] T050 [US5] Add `TraceRow` to `backend/db/models.py` and Alembic revision `backend/db/migrations/versions/0004_traces.py` (revises `0003`) with data-model.md `traces.id`, `traces.created_at`, `traces.project`, `traces.question`, `traces.route`, `traces.outcome`, `traces.reason`, `traces.cached`, `traces.pages`, `traces.steps`, `traces.unsupported`, `traces.grounding`, `traces.total_ms`, `traces.model`, indexes on `created_at` and `project`, and a downgrade
- [ ] T051 [US5] Implement `Trace`, `unanswered`, `recent`, `clear` in `backend/rag/trace.py` per contracts/modules.md; writes never block or fail an answer (errors logged)
- [ ] T052 [US5] Wrap each agent step in `trace.step(...)` in `backend/rag/agent.py` and open one `Trace` per question in `backend/bot.py` (small talk and busy included); record `unsupported` and `grounding` from the proof
- [ ] T053 [US5] Add `GET /api/analytics/{project}/unanswered` and `GET /api/analytics/{project}/traces` to `backend/routes/analytics_routes.py` (thin: validate, call `rag.trace`, shape); make `analytics_clear` also call `rag.trace.clear()`
- [ ] T054 [P] [US5] Add a "Couldn't answer" list per project to `frontend/src/components/Dashboard.jsx` using the unanswered route
- [ ] T055 [US5] Run quickstart.md "US-005" steps 1–4 in the browser; record in `specs/004-rag-agent/verification.md`

**Checkpoint**: PR 5 — every answer explainable; unanswered questions visible

---

## Phase 8: Polish & Cross-Cutting Concerns

- [ ] T056 [P] Update `docs/superpowers/specs/2026-12-08-production-rag-design.md` section 9/10 with the deviations in plan.md "Complexity Tracking"
- [ ] T057 Run the full quickstart.md once more on the final branch and fill the before/after table in `specs/004-rag-agent/verification.md` against spec SC-001–SC-010
- [ ] T058 Whole-branch code review (constitution workflow step 6) before each PR is opened; push and PRs only with the user's go-ahead

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)** → **Foundational (Phase 2)** → stories
- **US1** blocks everything after it (the index)
- **US2** depends on US1
- **US3** depends on US2 (gate and search)
- **US4** and **US5** both depend on US3, not on each other; PR order stays US4 then US5 (PRD)
- **Polish** after US5

### Within Each Story

- Tests first, failing → models/migration → `rag/` modules → callers (`answers.py`, `bot.py`, routes) → frontend → measurement
- The measurement task closes the story and its PR

### Parallel Opportunities

- T001 ∥ T002
- US1: T005 ∥ T006 ∥ T007 ∥ T008; later T017 ∥ T016
- US2: T020 ∥ T021
- US3: T028 ∥ T029; T035 ∥ T036 ∥ T037 after T033
- US4: T039 ∥ T040 ∥ T041; T044 ∥ T042
- US5: T048 ∥ T049; T054 ∥ T051–T053 once the route shape is fixed
- US4 and US5 could be built at the same time by two people after US3, as separate PRs

## Parallel Example: User Story 1

```text
Task: "T005 Write backend/tests/test_parse.py"
Task: "T006 Write backend/tests/test_index.py"
Task: "T007 Extend backend/tests/test_db.py"
Task: "T008 Extend backend/tests/test_live_session.py and test_upload_validation.py"
```

## Implementation Strategy

### MVP First (User Story 1 only)

1. Phases 1–2, then Phase 3
2. **Stop and validate**: quickstart.md "US-001"; answers unchanged against the baseline
3. PR 1 (with the user's go-ahead)

### Incremental Delivery

Each story is one PR, merged before the next starts: US1 index → US2 search → US3 agent → US4 crowd → US5 traces. Every PR leaves `main` green and records its numbers in `verification.md`.

## Notes

- [P] = different files, no dependency on an unfinished task
- Stage files by explicit path only; never stage the untracked `tasks/` or `specs/003-*` files that belong to other work
- Commit after each task or logical group, with no attribution lines (no "Generated with" line and no `Co-Authored-By` trailer: user rule)
