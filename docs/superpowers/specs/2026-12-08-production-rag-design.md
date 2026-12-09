# Lumira — Production RAG Design (local deployment)

Date: 2026-12-08 · Status: draft for approval

## 1. Intent

Lumira is an exhibition booth guide. An exhibitor uploads a project document,
visitors scan a QR code and ask questions by voice or text, and Lumira answers
in short spoken replies. The promise is "answers only from the project
material". Today that promise rests on prompt wording. Retrieval has no relevance
gate, no citations and no measurement, and the admin API has no server-side
auth.

This design rebuilds the RAG core so the promise is enforced and measured. It
runs **entirely on the exhibitor's own laptop**, for **privacy and cost**:
project documents and generated answers stay on the device, and there are no
per-question model fees. The visible product stays the same.

## 2. What must stay exactly as it is (product qualities)

- QR lifecycle: `inactive` / `active` / `destroyed`, regenerate, enforced on every chat request.
- Voice in (Whisper STT) and voice out (edge-tts with voice presets), slide-to-cancel recording.
- Short, conversational, spoken-length answers with the five answer styles:
  `normal`, `elaborate`, `deep`, `comparison`, `summary`.
- Small-talk replies, gibberish detection, and "didn't catch that" handling.
- Per-visitor conversation memory scoped by `session_id`.
- Exhibitor OTP login, dashboard, upload/convert (PDF/DOCX/TXT → dataset), analytics.
- Visitor access as today (laptop exposed through the existing tunnel setup).
- Error toasts (today `ERROR_NOTIFICATION:`; the new stream protocol replaces the prefix with an equivalent error event).

## 3. Goals, non-goals, anti-goals

**Goals**
1. Every factual answer is grounded in retrieved chunks and shows page-level citations.
2. When the material has no answer, Lumira says so without calling the LLM.
3. Retrieval quality and answer groundedness are measured by a golden-question eval. The retrieval part runs in CI.
4. Ingestion is idempotent. Re-uploading a file replaces its chunks and never duplicates them.
5. Admin endpoints require an authenticated exhibitor, and public endpoints are rate-limited.
6. Setup is one-command reproducible on a fresh Windows laptop, and all config comes from validated environment variables.

**Non-goals (this round)**
- Cloud hosting, multi-tenant signup, billing.
- Fully offline operation. Voice out (edge-tts) and the visitor tunnel still need internet (see Risks).
- Changing the frontend look and feel. The only UI addition is small citation chips.
- Multi-language support, OCR of scanned PDFs, table extraction.

**Anti-goals (a failure even if it "works")**
- An answer that names a term, feature or number not in the project material.
- Slower booth replies than today (today ~4–12s round trip). Target: first token ≤ 2.5s p50 for `normal` mode on the RTX 4060.
- Citations spoken aloud by TTS.
- Breaking already-printed QR links (URL shape `?project=<filename>` is kept).
- Project documents or answers sent to any third-party AI service.

## 4. Constraints

- Target machine: Windows 11, i7-13650HX (14 cores), 24 GB RAM, RTX 4060 Laptop (8 GB VRAM). Python 3.13 venv.
- Ollama is not installed yet. Setup must install or verify it and pull the chosen model.
- Existing data: 5 PDFs in `backend/Dataset/`, QR states in `.qr_status.json`, analytics in `analytics.db`. All are migrated, and the old Chroma stores are dropped.
- Verified locally: SQLite 3.49 with FTS5, FastEmbed 0.7.4 (query/passage embedding, cross-encoders incl. `Xenova/ms-marco-MiniLM-L-6-v2`, `BAAI/bge-reranker-base`), `ollama` client 0.5.4.
- CLAUDE.md: thin routes, logic in service modules, validated env config, no silent fallbacks, one task per PR, tests and lint after every change.

## 5. Approaches considered

| | Approach | Trade-off | Verdict |
|---|---|---|---|
| A | Hosted: container + Claude API + Postgres | Best answer quality, native citations. Documents leave the device, per-question cost | Rejected: privacy/cost (user decision) |
| B | Local: Ollama 7–8B on GPU + SQLite (FTS5 + vectors) | Private, free per question, no Docker, single-file DB. Smaller model, so citations and grounding need our own checks | **Chosen** |
| C | Local: Ollama + Postgres/pgvector in Docker | Same as B plus a heavier stack (Docker Desktop must run at the booth) for no gain at this data size | Rejected |

**Why SQLite**: a few hundred chunks per project. Brute-force cosine over an
in-memory numpy matrix takes about a millisecond, and FTS5 gives BM25 keyword
search. One file holds chunks, QR state, OTPs, memory and analytics. It's easy
to back up and needs no extra service. It replaces Chroma, `analytics.db` and
`.qr_status.json`.

**LangChain is removed**. The pipeline is small enough to own directly (pypdf,
FastEmbed, SQLAlchemy, the `ollama` client), and doing so removes the layer
that hid today's truncation and scoring problems.

## 6. Architecture

```
Phone (QR) ──► tunnel ──► FastAPI on the laptop
                            │  routes/ (thin HTTP)
                            │  core/   config · logging · security · rate limit
                            │  rag/    guards → classify → condense → retrieve → gate → generate → attribute
                            │  ingest/ parse → chunk → embed → swap (background job)
                            │  services/ stt · tts · storage · analytics
                            ▼
                 SQLite (data/lumira.db, WAL): projects, documents, chunks,
                 chunks_fts (FTS5), ingestion_jobs, conversation_turns, otps, analytics
                            │
                 Ollama (local GPU)  ·  FastEmbed embeddings + reranker (local CPU)
```

Package layout under `backend/`:
`core/` (config, logging, security, ratelimit), `db/` (engine, models, Alembic
migrations), `ingest/`, `rag/`, `services/`, `routes/`, `eval/`, `tests/`.
Runtime data lives in `backend/data/` (gitignored): `lumira.db` and `files/`.
Removed: `bot.py`, `ingest.py`, `Utils/pdfvectorising.py`, `chroma_db/`,
`Database/`, `analytics.db`, `.qr_status.json` (after import).

## 7. Components

### 7.1 Config (`core/config.py`)
`pydantic-settings` `Settings` class, loaded once from `backend/.env` and validated at startup. Missing required values fail startup with a clear message.
Required: `JWT_SECRET`, `EXHIBITOR_EMAILS`, `SMTP_EMAIL`, `SMTP_PASSWORD`, `CORS_ORIGINS`.
Tunables with defaults: `DATA_DIR` (`backend/data`), `OLLAMA_URL` (`http://localhost:11434`), `LLM_MODEL` (picked in phase 5), `LLM_NUM_CTX` (8192), `EMBED_MODEL` (`BAAI/bge-small-en-v1.5`), `RERANK_MODEL` (`Xenova/ms-marco-MiniLM-L-6-v2`), `RELEVANCE_THRESHOLD`, `CITATION_THRESHOLD`, `MAX_UPLOAD_MB` (25), `RATE_LIMIT_CHAT`, `STT_ENABLED`, `STT_DEVICE` (`cpu`).
At startup the app checks that Ollama is reachable and the model is pulled. If not, `/api/ready` reports it and chat returns a clear error event. There is no silent fallback.

### 7.2 Data model (SQLAlchemy 2 + Alembic, SQLite in WAL mode)
- `projects(id, slug unique /* = sanitized filename, used in QR URL */, title, owner_email, qr_state, created_at)`
- `documents(id, project_id, storage_key, content_sha256, page_count, status, embed_model, chunker_version, active, created_at)`. At most one active document per project.
- `chunks(id, document_id, project_id, chunk_index, page_start, page_end, section, text, context_header, embedding BLOB /* float32[384] */, token_count)`
- `chunks_fts` FTS5 virtual table over `context_header, text` (porter tokenizer), kept in sync by triggers.
- `ingestion_jobs(id, project_id, document_id, status queued|running|succeeded|failed, error, started_at, finished_at)`
- `conversation_turns(id, session_id, project_id, role, text, created_at)`. The last 6 turns are read, and rows older than 24h are purged at startup and hourly.
- `otps(session_id, email, otp_hash, expires_at, attempts)`. OTPs are stored hashed.
- `analytics_sessions`, `analytics_messages`, ported 1:1 from today's schema.

### 7.3 Ingestion (`ingest/`)
1. **Validate**: size ≤ `MAX_UPLOAD_MB`, PDF magic bytes, ≤ 300 pages, extension whitelist for convert (pdf/docx/txt).
2. **Store** the original under `data/files/<uuid>.pdf` via a `Storage` interface.
3. **Hash** the content (sha256). If it matches the active document, the job is a no-op.
4. **Parse** per page with pypdf. Normalize whitespace, drop repeated headers and footers (lines that recur on more than half the pages), and keep page numbers.
5. **Chunk** structure-aware. Detect heading lines heuristically (short, no terminal period, numbered or title-cased) and use them as `section`. Pack paragraphs up to ~1,000 chars with ~150 chars of sentence-aligned overlap. A chunk never splits a sentence. Each chunk records `page_start`/`page_end` and gets `context_header` = `"<project title> › <section>"`.
6. **Embed** `context_header + text` with FastEmbed `passage_embed`. The query side uses `query_embed`.
7. **Swap atomically**: in one transaction, insert the new document and chunks, mark them active, and delete the old document's chunks. Readers never see a half-ingested project. The in-memory vector matrix for that project is invalidated.
8. Run as a background job with status in `ingestion_jobs`. `GET /api/projects/{slug}/ingestion` returns status, and the dashboard shows "processing / ready / failed (reason)".
9. CLI `python -m ingest.reindex [--all|--project slug]`. It is used once for the 5 existing PDFs and again whenever `chunker_version` or `embed_model` changes.

### 7.4 Retrieval (`rag/retrieve.py`)
Scoped to one project or, when no `active_file` is given, to all projects whose QR is `active` (citations then name the project). Inactive or destroyed projects are never searched.
1. **Lexical**: FTS5 `MATCH` with `bm25()`, top 30. The query is sanitized into FTS5 syntax: quoted terms, no operators from user input.
2. **Dense**: cosine against the project's in-memory float32 matrix (loaded lazily, cached per project, invalidated on ingest), top 30.
3. **Fuse** with Reciprocal Rank Fusion (k=60) and take the top 20 candidates.
4. **Rerank** with FastEmbed `TextCrossEncoder` (`RERANK_MODEL`).
5. **Relevance gate**: if the best rerank score is below `RELEVANCE_THRESHOLD`, return `NoAnswer`. The reply is "That isn't covered in this project's material — try asking about …" with two topics taken from section names, and **the LLM is not called**. The threshold is calibrated on the eval set (7.8).
6. **Select** per mode: `normal` top 4, `elaborate`/`deep` top 6, `comparison`/`summary` top 8 with MMR diversification over the reranked set. Chunks are whole, and the budget is counted in chunks, never characters.

### 7.5 Generation (`rag/generate.py`)
- The `ollama` Python client (`AsyncClient.chat`, streaming), with `keep_alive` set so the model stays loaded, `num_ctx = LLM_NUM_CTX` and temperature 0.2.
- **Model choice (phase 5)**: benchmark `qwen2.5:7b-instruct` and `llama3.1:8b-instruct` (Q4, fully on GPU), plus any newer ~8B instruct model in the Ollama library at build time. Use the answer eval (7.8) and a TTFT measurement, and pick the best groundedness that meets the ≤ 2.5s TTFT target. The winner goes in `.env`.
- System prompt: Lumira persona + today's rules (spoken style, no greetings, no headers, never invent terms) + a per-mode length instruction. It is ported from the five existing templates.
- Context: selected chunks as numbered blocks `[1] (p.4, Section) text…`, with an instruction to use only these blocks and to say "I don't have that information" otherwise.
- History: the last 3 turns from `conversation_turns`, as chat messages.
- `num_predict` per mode (normal 300, others 700) keeps replies spoken-length.
- Errors (Ollama unreachable, model missing, timeout) are mapped to typed internal exceptions and then to user-safe `error` events. No string-matching on `"10061"`.

**Citation attribution** (`rag/attribute.py`): this runs after generation instead of trusting the small model to cite. The answer is split into sentences and each sentence is embedded. It is matched by cosine to the chunks that were sent. A sentence at or above `CITATION_THRESHOLD` cites its best chunk's page. A sentence below it is marked *unsupported*. The answer's **grounding score** (fraction of supported sentences) is logged with every answer and aggregated by the eval. The citations event lists the unique pages of the supporting chunks.

**Follow-up condensation** (`rag/condense.py`): only when history exists and the question looks like a follow-up (`elaborate` mode, or ≤ 8 words containing it/that/this/they/those). One short non-streaming Ollama call (`num_predict` 60) rewrites it as a standalone search query. Retrieval uses the rewrite, and generation sees the original question.

**Guards and classification** (`rag/guards.py`, `rag/classify.py`): today's small-talk, noise and gibberish logic is ported unchanged in behaviour, with one bug fixed: patterns match on word boundaries, so `"vs"` no longer matches inside other words. Every pattern gets unit tests.

### 7.6 API contract changes
- `POST /api/chat`: request unchanged. Response becomes `application/x-ndjson`, one JSON object per line:
  `{"type":"delta","text":"…"}` · `{"type":"citations","items":[{"project","page","snippet"}]}` · `{"type":"error","code":"…","message":"…"}` · `{"type":"done"}`.
  The frontend (`App.jsx` stream reader) parses lines. It appends `delta` text and replaces the `ERROR_NOTIFICATION:` check with `error` events. It renders citations as small "p. 4" chips under the bubble. Only `delta` text goes to TTS.
- `POST /api/auth/otp/verify` additionally returns `access_token` (JWT, HS256, 12h, `sub` = email).
- New: `GET /api/projects/{slug}/ingestion`, `GET /api/ready`.
- All other routes keep their paths and shapes.

### 7.7 Security
The laptop is reachable from the internet through the tunnel, so this matters as much as it would when hosted.
- **Who is an exhibitor**: only emails in the `EXHIBITOR_EMAILS` allowlist can request an OTP. Other addresses get the same generic "if this email is registered, a code was sent" response.
- **Single-team model**: every allowlisted exhibitor manages every project. `owner_email` is recorded (backfilled with the first allowlisted email) but not enforced.
- **Admin endpoints require `Authorization: Bearer <jwt>`**: upload, convert, delete, toggle/destroy/regenerate QR, `GET /api/files`, and analytics read/clear. Only the visitor endpoints stay public: `files/{f}/exists`, `chat`, `stt`, `speak` and analytics session start/heartbeat. The frontend keeps the token in `sessionStorage`.
- `slowapi` rate limits on public endpoints, keyed by IP + session_id, with in-memory storage (single process).
- OTPs are hashed and capped at 5 attempts. Upload validation is per 7.3. Filenames are sanitized (existing logic), and storage keys are UUIDs.
- CORS from config only. No secrets in logs or responses.

### 7.8 Evaluation (`backend/eval/`)
- `eval/golden/<slug>.yaml` per project has 15–25 answerable questions, each with expected page(s), and 5–8 unanswerable questions that must be refused. Claude drafts these from the PDFs, and the user reviews them.
- `python -m eval.retrieval` reports recall@4, MRR and refusal precision/recall per project, and picks `RELEVANCE_THRESHOLD` by maximizing refusal F1 while keeping recall@4 ≥ 0.9. It needs no LLM and **runs in CI**.
- `python -m eval.answers` runs the full pipeline against local Ollama and reports mean grounding score, unsupported-sentence rate, refusal correctness and TTFT/total latency per model. It is free to run, it's used for the phase-5 model pick, and the results are committed as a dated report.

### 7.8a Eval-gated upgrades

Three upgrades are built behind a setting and are adopted only if the eval shows they help. The baseline is the pipeline in 7.3–7.5.

**How a decision is made**
- Each upgrade is measured against the baseline on the same golden sets.
- An upgrade is adopted only if it meets its own rule below. It must also not lower refusal precision and must keep TTFT within the anti-goal (≤ 2.5 s p50).
- The numbers and the decision go into the dated eval report, whether the upgrade is adopted or not.
- A rejected upgrade keeps its default setting off and stays in the code, so it can be measured again when the model or the documents change.

**1. LLM contextual headers** (`CONTEXT_HEADERS=heuristic|llm`, PR 4)
- At ingest, one local Ollama call per chunk (non-streaming, `num_predict` 80) writes one or two sentences placing the chunk in its document. The call gets the chunk and its section, up to ±1 page around it.
- That text replaces the heuristic `"<project title> › <section>"` in `context_header`, so it is embedded and FTS-indexed with the chunk.
- It runs inside the background ingestion job.
  - Cost: about one second per chunk on the RTX 4060.
  - A failed call falls back to the heuristic header for that chunk and is logged; the job does not fail.
  - The ingestion status reports progress.
- It changes `chunker_version`, so the reindex CLI rebuilds existing projects.
- Everything stays on the laptop; no document text goes to a third party.
- **Adopt if:** recall@4 or MRR improves by at least 0.03, and refusal F1 does not drop.

**2. Parent-child chunks** (`CHUNK_MODE=flat|parent_child`, PR 4)
- *Children* are small, sentence-aligned chunks of about 300–400 characters. They are what FTS, dense search and the reranker score.
- *Parents* are the ~1,000-character section-bounded chunks from 7.3 step 5. They are what the LLM is sent.
- Data model: `chunks` gains `parent_id`, which is null for parents; only children are embedded and indexed.
- **Select** (7.4 step 6) works on parents: children are grouped by parent, a parent takes its best child's score, and the per-mode budget counts parents.
- Attribution (7.5) still matches answer sentences against the text that was sent, which is the parents.
- **Adopt if:** recall@4 (scored at the parent level) improves by at least 0.03. The answer eval must also show grounding not lower and TTFT within budget, because parents add prompt tokens.

**3. One retry on a gate miss** (`RETRY_ON_MISS=false|true`, PR 5)
- When the best rerank score is below `RELEVANCE_THRESHOLD`, one non-streaming Ollama call (`num_predict` 60) rewrites the question as a search query. It is given the project's section names, so it can use the document's own terms.
- Retrieval and the gate run once more on the rewrite.
  - If the gate passes, generation sees the original question.
  - If it fails, the no-answer reply from 7.4 is returned.
- There is never more than one retry, and it runs after follow-up condensation (7.5).
- This adds one LLM call to misses only. Answers that already pass the gate are unchanged.
- The golden sets gain 5 vague or paraphrased answerable questions per project, so this path is measured.
- **Adopt if:** recall@4 on those questions improves, refusal precision does not drop, and no-answer latency stays ≤ 1.5 s p50.

### 7.9 Observability
- JSON structured logging (stdlib `logging`) to console and a rotating file in `data/logs/`, replacing all `print`. A request-id middleware tags every line.
- Per chat request, the log records mode, candidate count, top rerank score, gate decision, grounding score, and retrieve/rerank/TTFT/total ms. Question text is logged at DEBUG only.
- `/api/health` (liveness) and `/api/ready` (DB OK, embedding and rerank models loaded, Ollama reachable and model pulled).

### 7.10 Testing & CI
- pytest. Unit tests cover the chunker, guards, classifier, FTS query sanitizer, RRF, gate, attribution and NDJSON encoder. Integration tests use a temp SQLite DB and cover ingestion idempotency, replace-on-reupload, retrieval scoping and QR enforcement. API tests use a fake LLM client, so no Ollama is needed.
- `ruff` lint + format check.
- GitHub Actions runs lint, tests and the retrieval eval on every PR.

### 7.11 Running it
- `requirements.txt` is rewritten as UTF-8. It is pinned and adds the missing `fastapi`, `uvicorn`, `fastembed`, `faster-whisper`, `edge-tts`, `ollama`, `sqlalchemy`, `alembic`, `pydantic-settings`, `slowapi` and `pyjwt`, and drops LangChain, Chroma and the unused transitive pins. `requirements-dev.txt` holds pytest and ruff.
- `scripts/setup.ps1` creates the venv and installs requirements. It checks for Ollama (prints the install link if missing; it does not install it silently), pulls `LLM_MODEL`, pre-downloads the FastEmbed models, runs `alembic upgrade head`, runs the one-off imports, and runs `ingest.reindex --all`.
- `scripts/run.ps1` builds the frontend if `dist` is stale, then starts uvicorn and prints the `/api/ready` status.
- `scripts/backup.ps1` makes a consistent copy of `data/` (SQLite online backup API).

## 8. Delivery plan (one PR each, every PR green)

1. **Foundations**: config, logging, requirements cleanup, pytest/ruff/CI, SQLite engine + Alembic baseline, `data/` layout and gitignore, untrack `chroma_db/` and `Database/`, health/ready, setup/run scripts (skeleton).
2. **Security**: allowlist + JWT on admin endpoints + frontend token handling, rate limiting, upload validation, OTPs in SQLite.
3. **Ingestion + projects**: new pipeline, jobs + status endpoint, reindex CLI, files routes rewired, one-off import of `.qr_status.json` into `projects.qr_state` so live QRs stay live.
4. **Retrieval + eval**: FTS5 + dense hybrid, rerank, gate, golden sets (drafted by Claude, reviewed by user), retrieval eval in CI, threshold calibrated. Then measure LLM contextual headers and parent-child chunks against that baseline (7.8a), and adopt or reject each.
5. **Generation + stream protocol**: Ollama client, prompts, condensation, attribution, memory table, NDJSON + frontend parsing and citation chips, model benchmark and pick, and the gate-miss retry measured per 7.8a. Delete `bot.py`, LangChain and Chroma.
6. **Analytics**: a one-off import from `analytics.db`, then the old file is removed.
7. **Ship**: finished setup/run/backup scripts, README rewrite, answer-eval report.

## 9. Calls made by Claude (check these)

- Local on the laptop, chosen by the user for privacy and cost. SQLite (FTS5 + in-memory vectors) instead of Postgres or Chroma. LangChain removed.
- LLM picked by measurement among ~7–8B models that fit 8 GB VRAM, not fixed up front.
- Citations by post-hoc sentence attribution, plus a grounding score, instead of model-written citations.
- The no-answer path skips the LLM and suggests topics.
- Global chat searches only projects with an active QR.
- Exhibitors are an email allowlist with single-team access.
- Existing QR states and analytics history are migrated, not reset.
- QR URL shape unchanged. Citations shown as chips, never spoken.
- Golden questions drafted by Claude, reviewed by the user.
- Three upgrades (LLM contextual headers, parent-child chunks, one retry on a gate miss) are adopted only if the eval shows a gain (7.8a).
- GraphRAG, agentic multi-step retrieval and context distillation are left out. The material is one PDF per project, and each would add LLM calls to a latency-bound booth.
- edge-tts and the tunnel kept as they are (see Risks).

## 10. Left to the builder

Exact heading heuristic, `CITATION_THRESHOLD` starting value, sentence splitter,
SQLAlchemy session handling, log field names, whether STT moves to the GPU
(`STT_DEVICE=cuda`) after measuring VRAM headroom next to the LLM.

## 11. Risks

- **Privacy gaps that remain**: edge-tts sends each spoken answer's text to Microsoft's TTS service, and the tunnel provider relays visitor traffic. Documents themselves never leave the laptop. Local TTS (e.g. Piper) is a possible follow-up if answer text must stay local too.
- **GPU contention**: one GPU serves every visitor, so concurrent questions queue. Mitigations: the gate skips the LLM on misses, `OLLAMA_NUM_PARALLEL=2`, short `num_predict`, and queueing latency measured in phase 5.
- **Small-model grounding**: 7–8B models can still drift. Attribution flags unsupported sentences, and the eval tracks the rate. A later option is to drop unsupported sentences before the answer is shown, but that needs non-streamed answers, which hurts latency, so it isn't in this round.
- **Threshold mis-calibration** with small golden sets could over-refuse. It's tracked by the eval and tunable in `.env`.
- **Upgrades judged on small golden sets**: a gain of 0.03 on 20–30 questions can be noise. The 7.8a report shows the numbers per project, and an upgrade that helps one project but hurts another is rejected.
- **A retry can make a refusal into a wrong answer**: rewriting a question the material can't answer may find a chunk that clears the gate. Refusal precision is part of the adoption rule for that reason, and the unanswerable questions in the golden sets cover it.
- **Single file, single machine**: SQLite + laptop is a single point of failure. The backup script covers it.
