# Implementation Plan: Lumira's RAG Agent

**Branch**: `feat/rag-agent` | **Date**: 2026-12-12 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/004-rag-agent/spec.md`; PRD `tasks/prd-rag-agent.md`
(approved 2026-12-12).

## Summary

Replace Chroma + LangChain with a small retrieval-and-answer agent Lumira owns, in five PRs in
PRD order. Passages split by section, with a page for every line, go into the existing SQLite
database with FTS5 keyword search and in-memory vectors (US-001). Search combines both with
reciprocal rank fusion and routes to a named project (US-002). The agent writes answers by citing
line numbers, proves numbers and names in code, checks claims against the cited lines only,
retries at most once and shows pages without speaking them (US-003). Cached and prepared answers,
four parallel model calls and a busy reply handle a crowd (US-004). Each answer leaves a trace,
and the dashboard lists unanswered questions (US-005). Decisions and their evidence:
[research.md](research.md).

## Technical Context

**Language/Version**: Python 3.13 (backend), JavaScript/React 18 + Vite (frontend)

**Primary Dependencies**: FastAPI, SQLAlchemy 2 + Alembic, SQLite (WAL, FTS5), pypdf, FastEmbed
0.7.4 (`BAAI/bge-small-en-v1.5`; optional `Xenova/ms-marco-MiniLM-L-6-v2`), numpy, ollama client
(`qwen3.5:4b`). Removed: langchain ×6, chromadb.

**Storage**: `data/lumira.db`: new tables `documents`, `passages`, `passages_fts` (revision 0003)
and `traces` (0004). PDFs stay in `backend/Dataset/`. Answer cache and vectors in memory.

**Testing**: pytest with the existing fake Ollama (`tests/fake_ollama.py`) and temp SQLite;
`search_test.py` (no Ollama) and `stress_test.py` (Ollama) for measurement; ruff.

**Target Platform**: the reference Windows 11 laptop (RTX 4060 8 GB, 24 GB RAM); visitors on phones
and laptops over the tunnel.

**Project Type**: web application (FastAPI backend + React frontend)

**Performance Goals**: recall@4 ≥ 95%; search < 50 ms; checked answer ready ≤ 1.5 s median; ten at once
median wait < 5 s; tapped suggestion < 0.5 s (spec SC-001–SC-007).

**Constraints**: offline at answer time; no project content leaves the laptop; at most one retry;
every step time-limited; printed QR links and the visitor screen unchanged.

**Scale/Scope**: up to ~10 projects per booth, PDFs of a few to ~300 pages (hundreds of passages
each), bursts of ~10 simultaneous visitors.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | How |
|---|---|---|
| I. Grounded answers only | ✅ | Two checks before any answer (FR-014); relevance gate skips the model when nothing is relevant (R8); pages from cited lines (R10); dropped sentences counted in `traces.unsupported` (R15) |
| II. Local-first privacy | ✅ | Everything local; the only new fetch is the optional reranker, downloaded only with the user's go-ahead (R7) |
| III. Plan before code | ✅ | PRD approved → spec → this plan; tasks next. Files and callers read for this plan |
| IV. One task per PR | ✅ | Five PRs, US-001…US-005, each green on its own |
| V. Test-first, measured | ✅ (approved deviation) | TDD per task; `search_test` (recall@4/@8, MRR) + `stress_test` (refusal precision/recall, answers) before/after each story. Full eval is local only, approved 2026-12-12 (see Complexity Tracking). Lowered answer bar (112 → 110) is the PRD's approved decision, recorded in `verification.md` |
| VI. Thin HTTP, isolated services | ✅ | Logic in `backend/rag/`; routes only call it; new settings validated in `core.config.Settings`; structured logging, no `print` in new code |
| VII. Preserve product qualities | ✅ | QR lifecycle checked before search and cache; voice, orb, personality, memory unchanged; pages shown, never spoken (R11); printed links keep `?project=<filename>` (R2) |

**Post-design re-check (after Phase 1)**: unchanged. The data model keeps the QR state file as is
and scopes every search by project and active document; the HTTP changes are additive.

## Project Structure

### Documentation (this feature)

```text
specs/004-rag-agent/
├── spec.md
├── plan.md              # this file
├── research.md          # Phase 0
├── data-model.md        # Phase 1
├── quickstart.md        # Phase 1
├── contracts/
│   ├── http.md          # route changes
│   └── modules.md       # backend/rag interfaces
├── checklists/requirements.md
├── verification.md      # measurements per story (written during implementation)
└── tasks.md             # /speckit-tasks
```

### Source Code (repository root)

```text
backend/
├── rag/                         # NEW, all retrieval and answering logic
│   ├── __init__.py
│   ├── parse.py                 # US-001 PDF → titled, sectioned passages with per-line pages
│   ├── store.py                 # US-001 reads: active document, lines, cached vectors
│   ├── index.py                 # US-001 index_pdf (hash, build, atomic swap), remove, sync_all
│   ├── search.py                # US-002 FTS5 + cosine, RRF, routing, relevance gate
│   ├── agent.py                 # US-003 route → remember → gather → answer → prove → check → retry
│   ├── cache.py                 # US-004 answer LRU, prepared suggested answers
│   └── trace.py                 # US-005 Trace context manager, unanswered, recent, clear
├── db/models.py                 # US-001 Document, Passage; US-005 TraceRow
├── db/migrations/versions/
│   ├── 0003_search_index.py     # US-001
│   └── 0004_traces.py           # US-005
├── services/answers.py          # US-003 proof rules kept; quote schema → cited lines; model calls move behind rag/agent
├── services/personality.py      # US-004 busy line
├── bot.py                       # US-003 thin doorway: memory + personality + agent + SOURCES trailer
├── routes/files.py              # US-001 upload/convert/delete call rag.index; list shows index state
├── routes/chat.py               # US-003 /api/suggestions reads lines from rag.store
├── routes/analytics_routes.py   # US-005 unanswered + traces routes; clear also clears traces
├── core/config.py               # RAG_PARALLEL, RAG_MAX_WAITING, RAG_RELEVANCE_MIN, RAG_RERANKER
├── core/preflight.py            # US-004 OLLAMA_NUM_PARALLEL for an Ollama it starts
├── main.py                      # US-001 load embedder, sync_all in background; US-004 prepare
├── search_test.py               # US-002 recall@k and timing, no Ollama
├── requirements.txt             # US-001 drop langchain/chroma pins
├── ingest.py, Utils/            # US-001 DELETED
└── tests/
    ├── test_parse.py, test_index.py              # US-001
    ├── test_search.py                            # US-002
    ├── test_agent.py                             # US-003 (fake Ollama)
    ├── test_cache.py, test_busy.py               # US-004
    ├── test_trace.py, test_unanswered_routes.py  # US-005
    └── conftest.py, test_live_session.py         # Chroma stubs removed

frontend/src/
├── App.jsx                      # US-003 stop speech at SOURCES_METADATA, keep pages on the message
├── components/ChatView.jsx      # US-003 small "p. N" line under an answer
└── components/Dashboard.jsx     # US-001 index state; US-005 "Couldn't answer" list
```

**Structure Decision**: the existing web-application layout. New logic goes in one new package,
`backend/rag/`, per constitution VI. Existing modules shrink to callers.

## Delivery: one PR per story

| PR | Story | Depends on | Done when |
|---|---|---|---|
| 1 | US-001 index | — | Chroma gone; five PDFs indexed at first start; replace/delete/crash tests pass; answers unchanged (`stress_test` within ±2 of baseline) |
| 2 | US-002 search | PR 1 | `search_test`: recall@4 ≥ 95%, < 50 ms; reranker decided and recorded |
| 3 | US-003 agent | PR 2 | `stress_test`: ≥ 110/120, ≤ 7/79, ≤ 1.5 s median to a checked answer; pages shown, not spoken |
| 4 | US-004 crowd | PR 3 | crowd median < 5 s; suggestions < 0.5 s; busy line works |
| 5 | US-005 traces | PR 3 | traces written for every outcome; dashboard list; clear empties traces; browser-verified |

PR 1 alone changes no visitor behaviour: `answers.notes_for` reads lines from `rag.store` and its
`_search` uses a plain cosine search over the new index until PR 2 replaces it.

## Risks

| Risk | Mitigation |
|---|---|
| Four parallel 8k contexts don't fit 8 GB VRAM | `RAG_PARALLEL` setting; crowd test decides; 3 is the fallback |
| Line-number answers lose the 112 → 110 margin | Stress set run per PR; the bar is 110; retry-once on refusal with real lines |
| Relevance gate drops a covered question | Threshold calibrated so all 120 covered questions pass, with a margin |
| Ollama already running without `OLLAMA_NUM_PARALLEL` | App semaphore still caps at 4; startup warns; quickstart says to start via `start.py` |
| Migration on a booth laptop with existing `lumira.db` | Revisions are additive; `alembic upgrade head` runs at start as today; old `chroma_db/` untouched |

## Complexity Tracking

| Deviation | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| Constitution V: the full retrieval/answer eval runs locally, not in CI | Three of the five booth PDFs aren't in git, and the answer eval needs Ollama on a GPU | Committing the PDFs is the exhibitors' call; a CI GPU runner costs money. CI runs unit/API tests and `search_test` on the two committed PDFs as a report |
| Design 7.6: keep `text/plain` + `SOURCES_METADATA:` trailer instead of NDJSON | The frontend already strips the marker; NDJSON rewrites the stream reader for no visitor gain | NDJSON is deferred, not rejected; nothing here blocks it |
| Design 7.3: PDFs stay in `Dataset/`, keyed by filename | Printed QR links and FR-007 forbid moving them | UUID storage has no visitor benefit now |
| Design 7.4: rerank optional, not mandatory | PRD measurement: answer-model rerank no better and 917 ms; the small reranker is unmeasured | It is measured in PR 2 and kept only for ≥ +3 points |

The constitution V deviation (local-only full eval) was approved by the user on 2026-12-12, as
the constitution's governance section requires.
