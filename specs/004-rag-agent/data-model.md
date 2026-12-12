# Data Model: Lumira's RAG Agent

All tables live in `data/lumira.db` and are created by hand-written Alembic revisions, like
`0001` and `0002`. Times are naive UTC (as in `otps`).

## documents (revision 0003, US-001)

One indexed version of one project PDF.

| Column | Type | Rules |
|---|---|---|
| id | INTEGER PK | autoincrement; a new id for every version |
| project | VARCHAR(255) | sanitized PDF filename in `backend/Dataset/`; indexed |
| sha256 | CHAR(64) | content hash; equal hash to the active row → indexing is a no-op |
| status | VARCHAR(16) | `building` · `active` · `replaced` · `failed` |
| title | VARCHAR(255) | first heading, else the filename stem; used for project routing |
| page_count | INTEGER | |
| char_count | INTEGER | decides "whole PDF fits" (≤ 18,000) |
| error | VARCHAR(255) NULL | only for `failed`, shown to the exhibitor |
| created_at | DATETIME | |

Constraint: at most one `active` row per project (partial unique index
`ux_documents_active ON documents(project) WHERE status='active'`).

**State transitions**

```text
(new) ──index starts──▶ building ──swap──▶ active ──newer version swapped in──▶ replaced (passages deleted)
                           │                  │
                           │                  └──PDF deleted──▶ row and passages deleted
                           ├──parse fails / no readable text──▶ failed (previous active untouched)
                           └──process dies──▶ deleted at next startup
```

## passages (revision 0003, US-001)

| Column | Type | Rules |
|---|---|---|
| id | INTEGER PK | |
| document_id | INTEGER FK → documents.id | `ON DELETE CASCADE`; indexed |
| project | VARCHAR(255) | denormalised for scoping every query by project |
| ord | INTEGER | order within the document |
| section | VARCHAR(255) | detected heading, "" if none |
| page_start, page_end | INTEGER | 1-based |
| text | TEXT | the passage's lines joined by newlines |
| lines | JSON | `[[page, text], …]`, one entry per line, same order as `text` |
| context_header | VARCHAR(512) | `"<title> › <section>"`, embedded and keyword-indexed with the text |
| embedding | BLOB | float32[384], `BAAI/bge-small-en-v1.5` passage embedding of `context_header + text` |

## passages_fts (revision 0003, US-001)

FTS5 virtual table, external content `passages`, columns `context_header, text`,
`tokenize='porter unicode61'`. Kept in sync by `AFTER INSERT / DELETE / UPDATE` triggers on
`passages`. Queried with `bm25()` and always joined back to `passages` filtered by `project` and the
document's `status='active'`.

## traces (revision 0004, US-005)

One answer, refusal, busy reply or failure. Nothing that identifies the visitor.

| Column | Type | Rules |
|---|---|---|
| id | INTEGER PK | |
| created_at | DATETIME | indexed |
| project | VARCHAR(255) NULL | null for the exhibitor's all-projects chat; indexed |
| question | VARCHAR(1000) | the visitor's text as asked (bounded by `MAX_TEXT_LENGTH`) |
| route | VARCHAR(16) | `small_talk` · `nonsense` · `follow_up` · `question` · `trick` · `off_topic` |
| outcome | VARCHAR(16) | `answered` · `refused` · `small_talk` · `busy` · `failed` |
| reason | VARCHAR(32) NULL | for `refused`/`failed`: `gate` · `missing` · `proof` · `check` · `muddled` · `timeout` · `model_down` · `error` |
| cached | BOOLEAN | the answer came from the cache |
| pages | JSON | e.g. `[4, 5]`; `[]` when none |
| steps | JSON | `[{"step": "gather", "ms": 8}, {"step": "answer", "ms": 910}, …]` |
| unsupported | INTEGER | sentences dropped by the proof (grounding signal, constitution I) |
| grounding | REAL NULL | share of the drafted reply's sentences the proof kept, 0–1 (constitution I grounding score); null when no reply was drafted (gate, small talk, busy) |
| total_ms | INTEGER | |
| model | VARCHAR(64) | answer model name at the time |

Never stored: session id, IP address, user agent, exhibitor email, Lumira's reply text.
Cleared by `DELETE /api/analytics/clear` together with `analytics.db`.

**Unanswered question** (derived, not a table): `traces` rows with `outcome='refused'` for a
project, grouped by normalised question, with a count and the latest time.

## In-memory structures (no table)

| Structure | Module | Key | Invalidated by |
|---|---|---|---|
| Vector matrix | `rag/store.py` | `(project, document_id)` | new active document, delete |
| Answer cache (LRU 512) | `rag/cache.py` | `(project, document_id, normalised question)` | new active document, delete, restart |
| Line map for one question | `rag/agent.py` | per request | end of request |
| Per-project index lock | `rag/index.py` | project | — |

## Validation rules (from the spec)

- A PDF whose extracted text is under 200 characters → `failed`, reason "no readable text" (FR-005).
- A search never returns rows whose document isn't `active` (FR-004) or whose project the visitor
  can't access (FR-011).
- An answer is cached only if it passed both checks and the route wasn't `follow_up` (FR-021).
- At most one retry per question (FR-015).
