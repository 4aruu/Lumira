# PR 1 — Foundations Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give the backend validated config, structured logging, a migrated SQLite database, readiness checks, a lint/test/CI toolchain and setup/run scripts. No user-visible behaviour changes.

**Architecture:** New `backend/core/` (config, logging, middleware, readiness) and `backend/db/` (engine, declarative base, Alembic migrations) packages. `main.py` becomes a `create_app(settings)` factory that wires them in. Legacy modules (`bot.py`, `ingest.py`, `analytics.py`, `auth.py`, `routes/chat.py`, `routes/files.py`, `Utils/`, `services/`) keep working untouched except where noted. They are rewritten in PRs 2–6 and excluded from lint until then.

**Tech Stack:** Python 3.13, FastAPI 0.123.2, pydantic-settings 2.10.1, SQLAlchemy 2.0.43, Alembic, pytest, ruff, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-08-production-rag-design.md` (sections 7.1, 7.2, 7.9, 7.10, 7.11, and section 8 item 1)

## Global Constraints

- All commands run from `backend/` with the repo venv: `..\.venv\Scripts\python.exe` (PowerShell) / `../.venv/Scripts/python.exe` (Git Bash).
- Every dependency is pinned with `==`. `requirements.txt` is UTF-8 without BOM.
- Config is read only through `core.config.get_settings()`. New code never calls `os.getenv` or `load_dotenv`.
- New code never uses `print`. It uses `logging.getLogger(__name__)`.
- Runtime data lives under `Settings.data_dir` (default `backend/data/`, gitignored): `lumira.db`, `logs/`.
- `ruff check` and `ruff format --check` pass on all non-excluded files. `pytest` passes. Both run after every task.
- **Never stage unrelated working-tree changes**: `analysis_output/`, `backend/bot.py`, `backend/ingest.py`, `backend/chroma_db/**`, `test_chat_performance.py`. Stage files by explicit path only; never use `git add -A` or `git add .`.
- `GET /api/health` keeps its exact current response: `{"status": "Lumira Backend Online"}`.

## Review Focus

1. **Missing `.env` or SMTP values on a fresh laptop**: startup fails with a validation error that names the missing variable, never a `None` crash later. *(Task 2: `test_missing_smtp_names_variable`)*
2. **Messy `CORS_ORIGINS`** such as `"http://a:5173, http://b:8000,"`: parsed to two clean origins with no empty entry. A non-http value is rejected. *(Task 2: `test_cors_origins_trimmed_and_empty_dropped`, `test_cors_origin_must_be_http`)*
3. **Hostile `X-Request-ID` header** (newlines, 10 KB long): replaced with a generated id so it can't inject log lines. *(Task 3: `test_invalid_request_id_replaced`)*
4. **Fresh clone with no `data/` folder**: the data and log directories are created on startup. *(Task 2: `test_ensure_data_dirs_creates_tree`)*
5. **A readiness check that raises** (e.g. a locked DB): `/api/ready` returns 503 with the error text, not a 500. *(Task 5: `test_ready_check_exception_reports_503`)*

---

### Task 0: Branch

- [ ] **Step 1:** `git switch -c feat/pr1-foundations` (working-tree changes carry over and stay unstaged).
- [ ] **Step 2:** `git status --short`. Expected: the same modified files as before, nothing staged.
- [ ] **Step 3:** `git add docs/superpowers/specs/2026-12-08-production-rag-design.md docs/superpowers/plans/2026-12-08-pr1-foundations.md`, then `git commit -m "docs: production RAG design and PR 1 plan"`.

---

### Task 1: Dependencies and tooling

**Files:**
- Modify (rewrite): `backend/requirements.txt`
- Create: `backend/requirements-dev.txt`, `backend/pyproject.toml`, `backend/tests/__init__.py`, `backend/tests/conftest.py`, `backend/tests/test_requirements.py`

**Interfaces:**
- Produces: the `pytest` and `ruff` commands used by every later task. The `conftest.py` fixture `settings_env(monkeypatch, tmp_path)` sets `SMTP_EMAIL=test@example.com`, `SMTP_PASSWORD=x`, `CORS_ORIGINS=http://localhost:5173`, `DATA_DIR=<tmp_path>/data`, clears the `get_settings` cache, and yields `tmp_path`.

- [ ] **Step 1: Write `tests/test_requirements.py`**

```python
from pathlib import Path

REQ = Path(__file__).resolve().parents[1] / "requirements.txt"

def test_requirements_is_utf8_without_bom():
    raw = REQ.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf") and not raw.startswith(b"\xff\xfe")
    raw.decode("utf-8")

def test_requirements_all_pinned_and_complete():
    lines = [l.strip() for l in REQ.read_text("utf-8").splitlines() if l.strip() and not l.startswith("#")]
    assert all("==" in l for l in lines)
    names = {l.split("==")[0].lower() for l in lines}
    for required in {"fastapi", "uvicorn", "python-multipart", "pydantic-settings", "sqlalchemy",
                     "alembic", "fastembed", "faster-whisper", "edge-tts", "ollama", "pypdf",
                     "fpdf2", "python-docx", "numpy"}:
        assert required in names
```

- [ ] **Step 2: Install the tooling**: `../.venv/Scripts/python.exe -m pip install alembic pytest ruff`, then note the installed versions (`pip show`).

- [ ] **Step 3: Rewrite `requirements.txt`** as UTF-8 with only top-level runtime deps, pinned to the installed versions: fastapi 0.123.2, uvicorn 0.35.0, python-multipart 0.0.22, python-dotenv 1.1.1, pydantic 2.11.9, pydantic-settings 2.10.1, SQLAlchemy 2.0.43, alembic (installed), numpy 2.3.3, pypdf 6.0.0, fpdf2 2.8.7, python-docx 1.2.0, fastembed 0.7.4, faster-whisper 1.2.1, edge-tts 7.2.7, ollama 0.5.4. Add a `# legacy — removed in PR 5` block for langchain 1.2.0, langchain-core 1.2.6, langchain-community 0.4.1, langchain-chroma 1.1.0, langchain-ollama 0.3.8, langchain-text-splitters 1.1.0, chromadb 1.4.0. Create `requirements-dev.txt` with `-r requirements.txt`, then pytest and ruff pinned.

- [ ] **Step 4: Create `pyproject.toml`** (tool config only, no packaging):
  - `[tool.pytest.ini_options]` with `pythonpath = ["."]`, `testpaths = ["tests"]`
  - `[tool.ruff]` with `target-version = "py313"`, `line-length = 100`, and `extend-exclude = ["bot.py", "ingest.py", "analytics.py", "auth.py", "Utils", "services", "models", "routes/chat.py", "routes/files.py", "routes/analytics_routes.py", "routes/auth_routes.py"]`, with a comment that each entry is removed when its PR rewrites the file
  - `[tool.ruff.lint] select = ["E", "F", "I", "B", "UP", "S", "LOG"]`, with `S101` ignored under `tests/`

- [ ] **Step 5: Write `tests/conftest.py`** with the `settings_env` fixture described in Interfaces. It imports `core.config` lazily, so this task passes before Task 2 exists: wrap the import in the fixture body.

- [ ] **Step 6: Verify**: `../.venv/Scripts/python.exe -m pytest -q` shows 2 passed, and `../.venv/Scripts/python.exe -m ruff check . && ../.venv/Scripts/python.exe -m ruff format --check .` exits 0 (run `ruff format .` first on new files only).

- [ ] **Step 7: Commit**: `git add backend/requirements.txt backend/requirements-dev.txt backend/pyproject.toml backend/tests/` then `git commit -m "build: pin dependencies as UTF-8, add pytest and ruff tooling"`

---

### Task 2: Validated config

**Files:**
- Create: `backend/core/__init__.py`, `backend/core/config.py`, `backend/tests/test_config.py`
- Modify: `backend/.env.example`, `backend/auth.py:7-11,95-104` (EmailService reads `get_settings()` instead of `os.getenv`, and the `load_dotenv` import and call are removed)

**Interfaces:**
- Produces:
  - `class Settings(BaseSettings)`: `data_dir: Path` (default `<backend>/data`), `cors_origins: list[str]`, `smtp_email: str`, `smtp_password: SecretStr`, `log_level: Literal["DEBUG","INFO","WARNING","ERROR"] = "INFO"`. `model_config` has `env_file=<backend>/.env`, `extra="ignore"`. Properties: `db_path -> Path` (`data_dir / "lumira.db"`) and `log_dir -> Path` (`data_dir / "logs"`).
  - `get_settings() -> Settings` (`functools.lru_cache`)
  - `ensure_data_dirs(settings: Settings) -> None`

- [ ] **Step 1: Write `tests/test_config.py`** (each test constructs `Settings(_env_file=None)` with `monkeypatch.setenv`):

```python
def test_cors_origins_trimmed_and_empty_dropped(monkeypatch): ...
    # CORS_ORIGINS="http://a:5173, http://b:8000," -> ["http://a:5173", "http://b:8000"]
def test_cors_origin_must_be_http(monkeypatch): ...
    # CORS_ORIGINS="ftp://x" -> pytest.raises(ValidationError)
def test_missing_smtp_names_variable(monkeypatch): ...
    # SMTP_EMAIL unset -> ValidationError and "smtp_email" in str(exc)
def test_smtp_password_not_leaked_in_repr(monkeypatch): ...
    # SMTP_PASSWORD="hunter2" -> "hunter2" not in repr(settings)
def test_ensure_data_dirs_creates_tree(settings_env): ...
    # after ensure_data_dirs(get_settings()): data_dir and log_dir exist
def test_db_path_under_data_dir(settings_env): ...
    # get_settings().db_path == data_dir / "lumira.db"
```

- [ ] **Step 2: Run**: `pytest tests/test_config.py -v`. Expected: FAIL (`ModuleNotFoundError: core`).
- [ ] **Step 3: Implement `core/config.py`.** `cors_origins` uses a `field_validator(mode="before")` that splits a comma string, strips each part, drops empties, and requires each to start with `http://` or `https://`. Declare the field with `NoDecode` so pydantic-settings doesn't try to JSON-parse it.
- [ ] **Step 4: Update `auth.py` and `.env.example`.** EmailService takes credentials from `get_settings()` and calls `.get_secret_value()` on the password. `.env.example` lists `SMTP_EMAIL`, `SMTP_PASSWORD`, `CORS_ORIGINS`, `DATA_DIR` (commented, optional) and `LOG_LEVEL` (optional).
- [ ] **Step 5: Run**: `pytest -q` (all pass) and `ruff check . && ruff format --check .`.
- [ ] **Step 6: Commit**: `git add backend/core/ backend/tests/test_config.py backend/.env.example backend/auth.py` then `git commit -m "feat(core): validated settings with data dir management"`

---

### Task 3: Structured logging and request ids

**Files:**
- Create: `backend/core/logging.py`, `backend/core/middleware.py`, `backend/tests/test_logging.py`

**Interfaces:**
- Consumes: `Settings.log_level`, `Settings.log_dir`
- Produces:
  - `request_id_var: ContextVar[str]` (default `"-"`)
  - `class JsonFormatter(logging.Formatter)`: one JSON object per line with keys `ts` (ISO-8601 UTC), `level`, `logger`, `msg`, `request_id`, plus `exc` when exc_info is present and any `extra` keys passed as `extra={"fields": {...}}`
  - `configure_logging(level: str, log_dir: Path) -> None`: root handler to stderr plus `RotatingFileHandler(log_dir / "lumira.log", maxBytes=5_000_000, backupCount=5)`, both with `JsonFormatter`. Idempotent (calling twice does not duplicate handlers).
  - `class RequestIdMiddleware` (pure ASGI). It reuses the incoming `X-Request-ID` if it matches `^[A-Za-z0-9-]{1,64}$`, otherwise uses `uuid4().hex`. It sets `request_id_var` for the request and adds `X-Request-ID` to the response.

- [ ] **Step 1: Write `tests/test_logging.py`**:

```python
def test_formatter_emits_json_with_request_id(): ...
    # set request_id_var to "abc"; format a record -> json.loads(line)["request_id"] == "abc", ["msg"] == "hello"
def test_formatter_includes_extra_fields(): ...
    # logger.info("x", extra={"fields": {"mode": "normal"}}) -> parsed["mode"] == "normal"
def test_configure_logging_idempotent(tmp_path): ...
    # call twice -> len(logging.getLogger().handlers) == 2
def test_valid_request_id_echoed(): ...
    # TestClient(app with middleware + one route), header X-Request-ID: "req-123" -> response header "req-123"
def test_invalid_request_id_replaced(): ...
    # header "bad\nid" and "a"*10_000 -> response header matches ^[0-9a-f]{32}$
def test_request_id_visible_inside_handler(): ...
    # route returns request_id_var.get() -> equals response header
```

- [ ] **Step 2: Run**: `pytest tests/test_logging.py -v`. Expected: FAIL (`ModuleNotFoundError`).
- [ ] **Step 3: Implement** `core/logging.py` and `core/middleware.py` per Interfaces.
- [ ] **Step 4: Run**: `pytest -q` and the ruff checks. All green.
- [ ] **Step 5: Commit**: `git add backend/core/logging.py backend/core/middleware.py backend/tests/test_logging.py` then `git commit -m "feat(core): JSON logging and request-id middleware"`

---

### Task 4: SQLite engine and Alembic baseline

**Files:**
- Create: `backend/db/__init__.py`, `backend/db/base.py`, `backend/db/engine.py`, `backend/alembic.ini`, `backend/db/migrations/env.py`, `backend/db/migrations/script.py.mako`, `backend/db/migrations/versions/0001_baseline.py`, `backend/tests/test_db.py`

**Interfaces:**
- Consumes: `get_settings().db_path`
- Produces:
  - `class Base(DeclarativeBase)` in `db/base.py`. Every later model subclasses it.
  - `create_db_engine(db_path: Path) -> Engine`. URL `sqlite:///<db_path>`, `connect_args={"check_same_thread": False}`. A `connect` event listener runs `PRAGMA journal_mode=WAL`, `PRAGMA foreign_keys=ON` and `PRAGMA busy_timeout=5000`.
  - `get_engine() -> Engine` (lru_cache, built from `get_settings().db_path`)
  - Alembic revision id `"0001"`, empty `upgrade`/`downgrade`. Later PRs add tables as new revisions.
  - `env.py` uses `config.get_main_option("sqlalchemy.url")` when set (tests), otherwise `sqlite:///{get_settings().db_path}`. `target_metadata = Base.metadata`, with `render_as_batch=True` (SQLite ALTER support).

- [ ] **Step 1: Write `tests/test_db.py`**:

```python
def test_engine_enables_wal_and_foreign_keys(tmp_path): ...
    # engine = create_db_engine(tmp_path / "t.db"); with engine.connect():
    # "PRAGMA journal_mode" -> "wal"; "PRAGMA foreign_keys" -> 1; "PRAGMA busy_timeout" -> 5000
def test_alembic_upgrade_head_creates_version_table(tmp_path): ...
    # cfg = alembic.config.Config("alembic.ini"); cfg.set_main_option("sqlalchemy.url", f"sqlite:///{tmp_path/'m.db'}")
    # command.upgrade(cfg, "head") -> SELECT version_num FROM alembic_version == "0001"
```

- [ ] **Step 2: Run**: `pytest tests/test_db.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `db/` and the Alembic files. Set `script_location = db/migrations` in `alembic.ini`.
- [ ] **Step 4: Run**: `pytest -q`, the ruff checks, and also `../.venv/Scripts/python.exe -m alembic upgrade head` against the real data dir. Expected: `backend/data/lumira.db` exists and the command prints `Running upgrade  -> 0001`.
- [ ] **Step 5: Commit**: `git add backend/db/ backend/alembic.ini backend/tests/test_db.py` then `git commit -m "feat(db): SQLite engine with WAL and Alembic baseline"`

---

### Task 5: Readiness checks and app factory

**Files:**
- Create: `backend/core/readiness.py`, `backend/tests/test_health.py`
- Modify: `backend/routes/health.py`, `backend/main.py` (whole file: becomes a factory)

**Interfaces:**
- Consumes: `get_settings`, `ensure_data_dirs`, `configure_logging`, `RequestIdMiddleware`, `get_engine`
- Produces:
  - `CheckFn = Callable[[], None]` (raises on failure)
  - `class ReadinessRegistry`: `register(name: str, fn: CheckFn) -> None`, `run() -> dict[str, dict]`. Each entry is `{"ok": True}` or `{"ok": False, "error": str(exc)}`. Exceptions never propagate.
  - `registry: ReadinessRegistry` (module singleton). Later PRs register `embeddings`, `reranker` and `ollama` checks.
  - `database_check() -> None`: runs `SELECT 1` and asserts that `alembic_version` exists.
  - Routes: `GET /api/health` → `{"status": "Lumira Backend Online"}` (unchanged). `GET /api/ready` → 200 `{"ready": true, "checks": {...}}` when all pass, otherwise 503 with the same body and `"ready": false`.
  - `create_app(settings: Settings) -> FastAPI` in `main.py`. In order: `ensure_data_dirs`, `configure_logging`, add `RequestIdMiddleware`, CORS from `settings.cors_origins`, register `database_check`, include all existing routers, then mount `frontend/dist` if it exists (path resolved relative to `main.py`, not the CWD). The `sys.path` hack and `load_dotenv` are removed, and the `print` is replaced with `logger.info`. Module level: `app = create_app(get_settings())`. The `__main__` block stays.

- [ ] **Step 1: Write `tests/test_health.py`** (builds a minimal `FastAPI()` with only `routes.health.router` and a fresh `ReadinessRegistry` injected via a dependency override; it does **not** import `main`, which loads Whisper):

```python
def test_health_unchanged(): ...
    # GET /api/health -> 200, == {"status": "Lumira Backend Online"}
def test_ready_all_ok(): ...
    # registry with one passing check -> 200, body["ready"] is True, body["checks"]["x"] == {"ok": True}
def test_ready_check_exception_reports_503(): ...
    # check raises RuntimeError("db locked") -> 503, body["checks"]["x"] == {"ok": False, "error": "db locked"}
def test_database_check_passes_after_migration(settings_env): ...
    # alembic upgrade head on settings db, then database_check() does not raise
def test_database_check_fails_without_migration(settings_env): ...
    # fresh db, no migration -> pytest.raises(Exception)
```

- [ ] **Step 2: Run**: `pytest tests/test_health.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `core/readiness.py` and update `routes/health.py`. The ready route gets the registry through `Depends(get_registry)`, so tests can override it.
- [ ] **Step 4: Rewrite `main.py`** as `create_app` per Interfaces.
- [ ] **Step 5: Run**: `pytest -q` and the ruff checks. All green.
- [ ] **Step 6: Manual smoke** (needs a real `.env`): `../.venv/Scripts/python.exe -m uvicorn main:app --port 8000`, then `curl -i localhost:8000/api/ready`. Expected: `200`, `"database": {"ok": true}`, an `X-Request-ID` header, and JSON lines in `data/logs/lumira.log`. Also `curl localhost:8000/api/files` still returns the file list (legacy routes still work).
- [ ] **Step 7: Commit**: `git add backend/core/readiness.py backend/routes/health.py backend/main.py backend/tests/test_health.py` then `git commit -m "feat: readiness endpoint and create_app factory"`

---

### Task 6: Repo hygiene, scripts and CI

**Files:**
- Modify: `.gitignore` (add `backend/data/`)
- Untrack: `backend/chroma_db/**`, `backend/Database/**` (already ignored but still tracked; local files are kept)
- Create: `scripts/setup.ps1`, `scripts/run.ps1`, `.github/workflows/ci.yml`

**Interfaces:**
- `setup.ps1` (idempotent, `$ErrorActionPreference = "Stop"`): creates `.venv` if missing, installs `backend/requirements-dev.txt`, copies `backend/.env.example` to `backend/.env` only if `.env` is missing (and tells the user to fill it in), then runs `alembic upgrade head` from `backend/`. Later PRs add the Ollama check, model pull and reindex.
- `run.ps1`: runs `npm ci` + `npm run build` in `frontend/` when `frontend/dist/index.html` is missing or older than the newest file in `frontend/src/`, then starts `uvicorn main:app --host 0.0.0.0 --port 8000` from `backend/`.
- `ci.yml`: runs on `pull_request` and pushes to `main`, `ubuntu-latest`, Python 3.13. Steps: pip cache, `pip install -r backend/requirements-dev.txt`, then in `backend/` run `ruff check .`, `ruff format --check .` and `pytest -q`.

- [ ] **Step 1:** `git rm -r --cached backend/chroma_db backend/Database`. Then `git status --short backend/chroma_db` shows `D` entries, and `ls backend/chroma_db` still lists the local files.
- [ ] **Step 2:** Add `backend/data/` to `.gitignore` under "Databases".
- [ ] **Step 3:** Write the two scripts and the workflow per Interfaces.
- [ ] **Step 4: Verify**: run `pwsh -File scripts/setup.ps1` (or `powershell -File`) twice. The second run makes no changes and exits 0. Then `git status --short` shows only intended files plus the pre-existing unrelated changes.
- [ ] **Step 5: Commit**: `git add .gitignore scripts/ .github/` then `git commit -m "chore: untrack vector stores, add setup/run scripts and CI"`. The index removals from Step 1 are included automatically.

---

### Task 7: Final verification

- [ ] `pytest -q`: all tests pass (≥ 19).
- [ ] `ruff check . && ruff format --check .`: clean.
- [ ] The Task 5 manual smoke passes against the real `.env`. A chat request with an active project still answers through the legacy pipeline (requires Ollama running; if it isn't installed, record that chat was not exercised).
- [ ] `git log --oneline main..HEAD` shows 6 commits, and `git diff --stat main..HEAD` touches none of the never-stage paths.
