---
description: "Task list for Security Hardening (PR 2)"
---

# Tasks: Security Hardening

**Input**: design documents in `specs/001-security-hardening/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/http-api.md](contracts/http-api.md), [quickstart.md](quickstart.md)

**Tests**: REQUIRED. Constitution principle V makes TDD mandatory. Every implementation task is preceded by a test task, and that test must be watched failing before the implementation starts.

**Organization**: tasks are grouped by user story, so each story can be implemented and tested on its own.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: the user story from spec.md (US1–US5)
- All backend paths are under `backend/`; all frontend paths are under `frontend/src/`.
- Run every command from `backend/` with `..\.venv\Scripts\python.exe -m pytest -q` and `-m ruff check .` / `-m ruff format --check .`. Both must be green at the end of every task.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: dependencies and lint scope.

- [X] T001 Add `pyjwt==2.15.1`, `slowapi==0.1.10` and `limits==<the version pip resolves for slowapi 0.1.10>` to `backend/requirements.txt` (research R1). Install into `.venv`, run `pip check`, and extend `backend/tests/test_requirements.py` so the three names are asserted as pinned.
- [X] T002 [P] Narrow the ruff `extend-exclude` list in `backend/pyproject.toml` per research R10:
  - replace `"services"` with `"services/stt_service.py"` and `"services/tts_service.py"`
  - remove `"models"`, then fix any lint in `backend/models/schemas.py` that this exposes
  - keep the `auth.py` and `routes/auth_routes.py` entries for now (removed in T024)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: settings, a test app that imports cheaply, the token core, and the route classification. Every story depends on this phase.

**⚠️ CRITICAL**: no user story work starts until this phase is complete.

- [X] T003 Write failing tests in `backend/tests/test_config.py` for the new settings (data-model.md, Settings table):
  - `Settings.jwt_secret`: missing, or 31 characters → error naming `JWT_SECRET`; the secret never appears in the error or in `repr`
  - `Settings.exhibitor_emails`: missing, empty, or containing a malformed entry → error naming `EXHIBITOR_EMAILS`; `" A@B.com , c@d.org"` → `{"a@b.com", "c@d.org"}`
  - `Settings.max_upload_mb`: defaults to 50, and 0 or 201 are rejected
  - `Settings.stt_enabled`: defaults to true
  - every `Settings.rate_limit_*`: the table's default, and `"ten per minute"` is rejected with the variable's name
- [X] T004 Implement the T003 settings in `backend/core/config.py` per data-model.md (`Settings.jwt_secret`, `Settings.exhibitor_emails`, `Settings.max_upload_mb`, `Settings.stt_enabled`, `Settings.rate_limit_chat_session`, `Settings.rate_limit_chat_ip`, `Settings.rate_limit_stt_session`, `Settings.rate_limit_stt_ip`, `Settings.rate_limit_speak_session`, `Settings.rate_limit_speak_ip`, `Settings.rate_limit_visit_session`, `Settings.rate_limit_visit_ip`, `Settings.rate_limit_exists_ip`, `Settings.rate_limit_otp_generate_ip`, `Settings.rate_limit_otp_verify_ip`):
  - `exhibitor_emails` is `Annotated[frozenset[str], NoDecode]` with a before-validator
  - the rate-limit strings are validated with `limits.parse_many`
  - update `backend/tests/conftest.py`'s `settings_env` to set `JWT_SECRET` (64 characters), `EXHIBITOR_EMAILS=exhibitor@example.com` and `STT_ENABLED=false`
- [X] T005 Write a failing test, `backend/tests/test_app_factory.py`, that imports `main.create_app` under `settings_env` and builds the app without loading Whisper (assert `services.stt_service.stt_model is None`, and that no `WhisperModel` was constructed: monkeypatch it to raise).
- [X] T006 Move Whisper loading out of import time (research R8), using `Settings.stt_enabled` (data-model.md):
  - `backend/services/stt_service.py`: expose `load_stt_model()`, which sets the module-level `stt_model`
  - `backend/main.py`: `create_app()` calls it in a lifespan startup hook when `settings.stt_enabled`
  - `backend/routes/chat.py`: read `stt_service.stt_model` at request time instead of importing the name
- [X] T007 Add shared fixtures to `backend/tests/conftest.py`:
  - `app` (`create_app(get_settings())` under `settings_env`)
  - `client` (`TestClient`)
  - `make_token(email, *, exp_delta=timedelta(hours=12), secret=None)`
  - `auth_headers(email="exhibitor@example.com")`
  - `isolated_storage` (autouse, every test): monkeypatches `routes.files._get_upload_dir` to return `tmp_path / "Dataset"`, `routes.analytics_routes._DATASET_DIR` to that same folder, `routes.chat._BASE_DIR` to `tmp_path`, and `analytics.DB_PATH` to `tmp_path / "analytics.db"`. It closes and clears `analytics._local.conn` before and after each test, because the connection is cached per thread, then calls `analytics.init_db()` so the temp database has its tables (`analytics.py:221` creates them at import, but only in the real `backend/analytics.db`; that import-time call creates missing tables and deletes nothing). Note: `routes/files.py` `delete_file` still builds its `Dataset` and `chroma_db` paths inline, so tests must reach it only with filenames absent from the temp folder (404 before any write).
  - a guard test, `backend/tests/test_isolation.py`: under the fixture, `files._get_upload_dir()`, `analytics_routes._DATASET_DIR` and the file behind `analytics._get_conn()` all resolve inside `tmp_path`; it fails if any points at the real `backend/` tree.
- [X] T008 [P] Write failing tests in `backend/tests/test_security.py` for `create_access_token` and `verify_access_token` (data-model.md, access token):
  - the claims are `sub`, `iat` and `exp` = `iat` + 43200
  - each of these raises one `AuthError`: a wrong secret, the `none` algorithm, an expired token, a missing `exp`/`iat`/`sub`, or a tampered payload
  - a `sub` that isn't in `Settings.exhibitor_emails` at verify time is rejected
- [X] T009 Implement `backend/core/security.py`:
  - `create_access_token(email, settings)`
  - `verify_access_token(token, settings) -> str`, using HS256 only, `require=["exp","iat","sub"]`, and the allowlist re-check (research R2, R3)
  - the FastAPI dependencies `require_exhibitor` (401 `{"detail":"Not authenticated"}` with `WWW-Authenticate: Bearer`) and `optional_exhibitor` (returns `None` on a missing or invalid token)
  - the `PUBLIC_API_ROUTES` set, copied from contracts/http-api.md
- [X] T010 Write `backend/tests/test_route_table.py` (spec FR-007). It walks `app.routes` for paths starting with `/api` and asserts each `(method, path)` is either in `PUBLIC_API_ROUTES` or has `require_exhibitor` somewhere in its dependant tree, and never both. It also asserts every entry in `PUBLIC_API_ROUTES` exists. Expected result now: it **fails**, listing the 10 unprotected admin routes. Mark it `xfail(strict=True)` with the reason "protected in US1", and remove the mark in T023.

**Checkpoint**:
- The settings are validated.
- The app builds in tests in under a few seconds, without Whisper.
- The token core is tested.
- The route-table test exists and is red, marked xfail.

---

## Phase 3: User Story 1 - Only signed-in exhibitors can manage projects (Priority: P1) 🎯 MVP

**Goal**: allowlisted OTP sign-in issues a token, and every admin route requires a token whose email is currently allowlisted.

**Independent Test**: spec US1. Without a token, every protected route in contracts/http-api.md returns 401. With a token they succeed. Removing the email from settings makes the same token fail.

### Tests for User Story 1 ⚠️ write first, watch them fail

- [X] T011 [P] [US1] Write failing tests in `backend/tests/test_db.py` for migration `0002`: it reaches head `0002`, creates `otps` with the columns in data-model.md (`Otp.id`, `Otp.email`, `Otp.otp_hash`, `Otp.created_at`, `Otp.expires_at`, `Otp.attempts`, `Otp.consumed_at`), and downgrades back to `0001`.
- [X] T012 [P] [US1] Write failing tests in `backend/tests/test_otp.py` for `services/otp.py` against a temp database:
  - `issue(email)` returns `(id, code)` with a 6-digit code; the stored `Otp.otp_hash` ≠ code and equals the HMAC of the code
  - `verify(id, code)` returns the email, then fails on reuse
  - a wrong code increments `Otp.attempts`; the 6th try fails even with the right code
  - expiry: the code works at 4:59 and fails at 5:01 (inject a clock)
  - a 4th `issue` for the same email within 10 minutes raises `TooManyRequests`, with listed and unlisted emails treated the same
  - the purge deletes only rows with `Otp.created_at` older than 10 minutes
  - a code survives a new engine (simulated restart)
  - two codes issued for the same email both verify independently; using one doesn't consume the other (spec edge case "Two codes")
- [X] T013 [P] [US1] Write failing tests in `backend/tests/test_auth_routes.py`, with `EmailService` replaced by a fake via dependency override:
  - generate for the allowlisted email: 200 with the generic body from contracts/http-api.md, and the fake receives exactly one send
  - generate for an unlisted email: the same status and body keys, and no send
  - generate for a listed and for an unlisted email each writes exactly one `otps` row (spec FR-002)
  - the send is outside the response (spec FR-002): with `TestClient(app, raise_server_exceptions=False)` and a fake send that raises, generate for the allowlisted email still returns 200 with the generic body
  - verify with the right code: 200 with `access_token`, `token_type`, `expires_in` = 43200, and the token's `sub` is the email
  - verify for an unlisted email's row: 401 "Invalid or expired code"
  - `OTPGenerateRequest.email`, `OTPVerifyRequest.session_id` and `OTPVerifyRequest.otp` (data-model.md): a malformed value returns 422
- [X] T014 [P] [US1] Write failing tests in `backend/tests/test_admin_auth.py`, parametrized over the 10 protected routes in contracts/http-api.md:
  - 401 with `WWW-Authenticate: Bearer` and the identical body when the token is missing, malformed, has a bad signature, is expired, or belongs to an email removed from `EXHIBITOR_EMAILS` (change the env, clear the settings cache)
  - with `auth_headers()`, the status is not 401. Inputs are chosen so no handler changes anything, all under T007's `isolated_storage`:
    - `POST /api/upload` and `POST /api/convert` with no file → 422
    - `DELETE /api/files/{filename}` and the three QR actions on a filename absent from the temp `Dataset` → 404 before any write
    - `GET /api/files`, `GET /api/analytics` and `GET /api/analytics/{project}` read the empty temp stores
    - `DELETE /api/analytics/clear` runs against the temp analytics database

### Implementation for User Story 1

- [X] T015 [US1] Create `backend/db/models.py` (the `Otp` model) and `backend/db/migrations/versions/0002_otps.py`, hand-written per data-model.md (`Otp.id`, `Otp.email`, `Otp.otp_hash`, `Otp.created_at`, `Otp.expires_at`, `Otp.attempts`, `Otp.consumed_at`; indexes on `Otp.email` and `Otp.created_at`). T011 passes.
- [X] T016 [US1] Implement `backend/services/otp.py` (`OtpService` with an injected session factory, settings and clock) per research R4 and the data-model.md lifecycle. T012 passes.
- [X] T017 [US1] Move `EmailService` from `backend/auth.py` to `backend/services/email.py`:
  - keep its template and behaviour, and read settings via `get_settings()`
  - replace its `print` calls with `logging`
  - make sending failures log at ERROR, never with the code in the message
- [X] T018 [US1] Rewrite `backend/routes/auth_routes.py` to use `OtpService`, the `EmailService` dependency and a `BackgroundTasks` send:
  - generate returns the generic body, and `TooManyRequests` → 429
  - verify issues the token via `core.security.create_access_token`
  - update `OTPGenerateRequest.email`, `OTPVerifyRequest.session_id` and `OTPVerifyRequest.otp` in `backend/models/schemas.py` per data-model.md
  - T013 passes
- [X] T019 [US1] Add `Depends(require_exhibitor)` to `GET /api/files`, `POST /api/upload`, `POST /api/convert`, `DELETE /api/files/{filename}` and the three QR routes in `backend/routes/files.py`.
- [X] T020 [US1] Add `Depends(require_exhibitor)` to `GET /api/analytics`, `GET /api/analytics/{project}` and `DELETE /api/analytics/clear` in `backend/routes/analytics_routes.py`.
- [X] T021 [US1] Delete `backend/auth.py`. Grep the repo to confirm nothing imports `otp_manager`, `rate_limiter` or `OTPManager`.
- [X] T022 [US1] Run T014 (`backend/tests/test_admin_auth.py`); all cases must pass.
- [X] T023 [US1] Remove the `xfail` mark from `backend/tests/test_route_table.py`; it must now pass.
- [X] T024 [US1] Remove `"auth.py"` and `"routes/auth_routes.py"` from ruff `extend-exclude` in `backend/pyproject.toml`. Lint passes.

**Checkpoint**: US1 works on its own. The admin API is closed and sign-in issues tokens. The current frontend can't use admin features until US3, which is expected.

---

## Phase 4: User Story 2 - Visitors can only reach projects whose QR is live (Priority: P1)

**Goal**: chat follows the contract's caller × project table.

**Independent Test**: spec US2, the full matrix in `test_chat_access.py`.

### Tests for User Story 2 ⚠️

- [X] T025 [P] [US2] Write failing tests in `backend/tests/test_chat_access.py`, covering every row of the `POST /api/chat` table in contracts/http-api.md:
  - monkeypatch `routes.chat.ask_lumira` to yield `"ok"`, and stub `_dataset_exists`, `_is_qr_active` and the `analytics.log_message` background calls
  - include "an invalid token is treated as a visitor"
  - assert `ask_lumira` is never called on a refused request

### Implementation for User Story 2

- [X] T026 [US2] In `backend/routes/chat.py`, add `exhibitor: str | None = Depends(optional_exhibitor)` to `chat_endpoint`:
  - no `active_file` and no exhibitor → 401
  - the QR check is skipped for exhibitors
  - the dataset-existence check stays for everyone
  - T025 passes

**Checkpoint**: the QR lifecycle can't be bypassed through chat.

---

## Phase 5: User Story 3 - The dashboard stays smooth with sign-in (Priority: P2)

**Goal**: the frontend stores and sends the token, visitors make no admin calls, and a 401 returns the exhibitor to login with the expiry message.

**Independent Test**: quickstart steps 3, 4 and 7 in the browser pane.

- [X] T027 [US3] Create `frontend/src/api.js` per the frontend contract in contracts/http-api.md:
  - `apiFetch`, `setToken`, `clearToken`, `hasToken`, `getSessionId`, `newSessionId`, `onAuthExpired`
  - the token is stored in `sessionStorage['lumira_token']`
- [X] T028 [US3] Update `frontend/src/components/ExhibitorLogin.jsx`:
  - on verify success, call `setToken(data.access_token)` before `onLoginSuccess()`
  - after the code request, show "If this email is registered, a code was sent."
  - accept an `expiredMessage` prop and display it
- [X] T029 [US3] Update `frontend/src/App.jsx`:
  - remove `fetchUploadedFiles()` and `fetchAnalytics()` from the mount effect, and call them in `handleLoginSuccess`
  - route every admin call (files, delete, delete-all, upload, analytics, clear, the QR actions) through `apiFetch(..., { auth: true })`
  - chat and stt use `apiFetch`, with `auth: isAdmin`
  - `startAnalyticsSession` uses `newSessionId()`
  - register `onAuthExpired`: set `isAdmin` false, show `exhibitor-login`, and pass the expiry message
  - `handleLogout` calls `clearToken()`
- [X] T030 [P] [US3] Update `frontend/src/components/Dashboard.jsx` so convert uses `apiFetch('/api/convert', { auth: true, ... })`.
- [X] T031 [P] [US3] Update `frontend/src/hooks/useAudio.js` so speak uses `apiFetch`, which sends `X-Session-ID`. Confirm the voice picker's values are exactly the keys of `VOICE_MAP` in `backend/services/tts_service.py`.
- [X] T032 [US3] Run `npm run build` in `frontend/`, then verify in the browser pane with the backend on `run.ps1`:
  - quickstart step 3: login loads the files and analytics, and closing the tab signs out
  - quickstart step 4.5: a visitor link has no 401s in the console and makes no `/api/files` or `/api/analytics` requests
  - quickstart step 7: a bad token returns to login with the message

**Checkpoint**: the exhibitor workflow and the visitor flow both work end to end with protection on.

---

## Phase 6: User Story 4 - Fair use for visitors (Priority: P2)

**Goal**: each public route is limited per session and per IP, and the chat UI answers a 429 kindly.

**Independent Test**: spec US4 and `test_rate_limits.py`.

### Tests for User Story 4 ⚠️

- [X] T033 [US4] **Proof test first** (plan risk 1): in `backend/tests/test_rate_limits.py`, build a tiny FastAPI app with one route carrying two stacked `@limiter.limit` decorators with different `key_func`s (session and IP). Assert that each limit trips on its own:
  - session A is blocked after N requests while session B on the same IP continues
  - many sessions trip the IP limit

  If it fails, choose the fallback in plan Risks, record a ruling in the ledger and the PR description, and continue.
- [X] T034 [P] [US4] Write failing tests in `backend/tests/test_rate_limits.py` against the real app, using small limits set through the `Settings.rate_limit_*` env vars (data-model.md):
  - the 11th chat request from one `X-Session-ID` → 429 with `Retry-After` and the contract body
  - another session from the same IP → 200
  - without `X-Session-ID`, only the IP limit applies
  - `X-Forwarded-For` from a non-trusted client doesn't change the IP bucket. Use `TestClient`'s `client` address with uvicorn's `ProxyHeadersMiddleware` configured as in research R6; or, if `TestClient` can't simulate it, test the key function with a crafted scope.
  - OTP generate is limited per IP at `Settings.rate_limit_otp_generate_ip`, and verify at `Settings.rate_limit_otp_verify_ip`
  - `/api/files/{f}/exists` is limited per endpoint, not per URL (research R5 `key_style`)

### Implementation for User Story 4

- [X] T035 [US4] Implement `backend/core/ratelimit.py` per research R5:
  - `limiter = Limiter(key_func=ip_key, key_style="endpoint", headers_enabled=False, storage_uri="memory://")`
  - `ip_key`, `session_key`, and `no_valid_session(request)` (the exempt check)
  - `rate_limit_exceeded_handler`, which returns the contract body and `Retry-After` computed from `exc.limit.limit.get_expiry()`
- [X] T036 [US4] Wire the limiter in `backend/main.py`: set `app.state.limiter`, add the exception handler, and make sure the app is served with proxy headers trusted only from `127.0.0.1` (research R6). Add `uvicorn.run(..., proxy_headers=True, forwarded_allow_ips="127.0.0.1")` in `__main__`; the `run.ps1` CLI defaults already match.
- [X] T037 [US4] Apply limits as in the contracts/http-api.md public table. Each limit string reads from `Settings.rate_limit_*` (data-model.md) via a callable, and every decorated handler gains a `request: Request` parameter:
  - `backend/routes/chat.py`: chat, stt and speak
  - `backend/routes/analytics_routes.py`: session start and heartbeat
  - `backend/routes/files.py`: exists
  - `backend/routes/auth_routes.py`: generate and verify, IP only
  - T034 passes
- [X] T038 [US4] In `frontend/src/App.jsx` `sendMessageToBackend`: a 429 response adds an AI message "You're asking quickly. Give me a few seconds and try again." and speaks it with `speakText`. Check it in the browser pane (quickstart step 5).

**Checkpoint**: one session can't flood the booth, and a crowd on one IP isn't blocked.

---

## Phase 7: User Story 6 - Ending a project ends every open visitor session (Priority: P2)

**Goal**: the visitor heartbeat returns the project's QR state, and every open page ends its session within 30 s, or as soon as it's visible again.

**Independent Test**: spec US6, `test_live_session.py`, and quickstart step 4b on two devices.

### Tests for User Story 6 ⚠️

- [X] T039 [P] [US6] Write failing tests in `backend/tests/test_live_session.py`:
  - `POST /api/analytics/session/heartbeat` with `SessionHeartbeatRequest.project` (data-model.md) returns `{"status":"ok","qr_state":...}` for each row of the data-model heartbeat table: `active`, `inactive`, `destroyed`, and `missing` for a nonexistent file
  - a missing `project` → 422
  - the state follows a toggle, a destroy and a delete made through the protected routes (with `auth_headers()`) between two heartbeats
  - stub `analytics.heartbeat_session` and point the dataset dir at `tmp_path`

### Implementation for User Story 6

- [X] T040 [US6] Add `project` to `SessionHeartbeatRequest` in `backend/models/schemas.py`, per data-model.md `SessionHeartbeatRequest.project`.
- [X] T041 [US6] In `backend/routes/analytics_routes.py`, return `qr_state` from the heartbeat, computed by a shared helper `project_qr_state(filename) -> str` added to `backend/routes/files.py`. It reuses `_sanitize_filename`, the dataset check and `_get_qr_state`, and also backs `/exists` so the two can't drift. T039 passes.
- [ ] T042 [US6] In `frontend/src/App.jsx`:
  - the heartbeat sends `project`
  - extract `endVisitorSession(state)`: `stopEverything()`, clear the heartbeat interval, then `setErrorProject`, `setErrorReason` and the view (`qr-unavailable` for `inactive`/`destroyed`, `error` for `missing`)
  - call it when a heartbeat returns anything but `active`
  - add a `visibilitychange` listener that sends a heartbeat when `document.visibilityState === 'visible'`
  - ignore network errors and non-2xx responses
  - `npm run build`, then run quickstart step 4b in the browser pane plus a phone through the tunnel

**Checkpoint**: deactivating, destroying or deleting a project ends it on every open device.

---

## Phase 8: User Story 5 - Bad input and bad uploads are rejected clearly (Priority: P3)

**Goal**: explicit validation of public input, body-size limits, and upload content checks.

**Independent Test**: spec US5, `test_input_validation.py`, `test_body_limit.py` and `test_upload_validation.py`.

### Tests for User Story 5 ⚠️

- [X] T043 [P] [US5] Write failing tests in `backend/tests/test_input_validation.py`, with boundary pairs (at the limit passes, one over fails with 422):
  - `ChatRequest.message` (1,000 characters, after stripping; blank fails), `ChatRequest.active_file`, `ChatRequest.session_id`
  - `SessionStartRequest.session_id`/`project`, `SessionHeartbeatRequest.session_id`
  - speak query `text` and `voice` (data-model.md, `GET /api/speak`): an unknown voice → 422
  - stt: an empty upload → 400
- [X] T044 [P] [US5] Write failing tests in `backend/tests/test_body_limit.py` against a minimal app wrapped in `BodyLimitMiddleware`:
  - a `Content-Length` over the path's limit → 413 before the handler runs (assert the handler was not called)
  - a chunked body over the limit → 413
  - at the limit → passes
  - the per-path limits in the contracts body-size table, using `Settings.max_upload_mb` (data-model.md)
- [X] T045 [P] [US5] Write failing tests in `backend/tests/test_upload_validation.py`, generating fixtures with pypdf in `tmp_path` and stubbing ingestion and the dataset directory:
  - a text file named `.pdf` → 400 "not a valid PDF"
  - a truncated PDF → 400 "not a valid PDF"
  - a 301-page PDF → 400 "more than 300 pages"
  - a 300-page PDF → accepted
  - convert: a `.docx` without `word/document.xml` → 400; a non-UTF-8 `.txt` → 400; a valid docx and txt → accepted
  - in every rejection case above, the stubbed ingestion was never called and no file remains in the temp `Dataset` (spec SC-007)

### Implementation for User Story 5

- [X] T046 [US5] Update `backend/models/schemas.py` per data-model.md (`ChatRequest.message`, `ChatRequest.active_file`, `ChatRequest.session_id`, `SessionStartRequest.session_id`, `SessionStartRequest.project`, `SessionHeartbeatRequest.session_id`). In `backend/routes/chat.py`, validate the speak query parameters per data-model.md (`GET /api/speak` → `text`, `voice`): `text` with `Query(min_length=1, max_length=1000)` after stripping, `voice` against `VOICE_MAP` keys, and reject an empty stt upload with 400. T043 passes.
- [X] T047 [US5] Implement `backend/core/bodylimit.py` (`BodyLimitMiddleware`, a pure ASGI middleware) per research R7, and add it in `backend/main.py` inside `RequestIdMiddleware`, so 413 responses carry a request id. T044 passes.
- [X] T048 [US5] In `backend/routes/files.py`, replace the `MAX_FILE_SIZE_MB` constant with `Settings.max_upload_mb` (data-model.md) and add the content checks for upload and convert per research R7. Keep the filename sanitization and duplicate check. T045 passes.

**Checkpoint**: all six stories work independently, and the full suite is green.

---

## Phase 9: Polish & Cross-Cutting Concerns

- [X] T049 [P] Update `backend/.env.example`:
  - `JWT_SECRET=` and `EXHIBITOR_EMAILS=` as required blanks with comments
  - commented optional lines for `MAX_UPLOAD_MB`, `STT_ENABLED` and the `RATE_LIMIT_*` settings
  - extend the T003 placeholder test so blank values fail
- [X] T050 [P] Update `scripts/setup.ps1`:
  - generate `JWT_SECRET` with Python `secrets.token_urlsafe(48)` and append it to `backend/.env` only if no `JWT_SECRET=` line has a value
  - print a warning naming `EXHIBITOR_EMAILS` if it's missing or blank
  - run it twice and confirm the second run changes nothing
- [X] T051 Grep `backend/core`, `backend/services/otp.py`, `backend/services/email.py` and `backend/routes/auth_routes.py` for `print(`, and for logging of `otp`, `code`, `token` or `secret` values (spec FR-016). Add one test that triggers a send failure and asserts the code isn't in the captured logs.
- [ ] T052 Run quickstart.md end to end (steps 1–8, including 4b), including the **tunnel check in step 8** (research R6). Record the tunnel product and whether `X-Forwarded-For` arrives, for the PR description.
- [X] T053 Measure chat time to first byte (spec SC-005). Warm Ollama with one throwaway request, then send 10 identical `POST /api/chat` requests for an active project with `curl.exe -s -o NUL -w "%{time_starttransfer}"`, first on `feat/pr1-foundations`, then on this branch, on the same machine. Record both medians in the PR description; this branch's median must be no more than 50 ms above PR 1's.
- [X] T054 Run `/speckit-converge` until it reports converged (constitution workflow), and implement any tasks it appends.
- [ ] T055 Run the full suite plus `ruff check` and `ruff format --check`. Then dispatch a whole-branch review (most capable model) against `specs/001-security-hardening/spec.md`, `plan.md` and `contracts/http-api.md`, and fix the Critical and Important findings with RED→GREEN tests.

---

## Dependencies & Execution Order

### Phase dependencies

- **Setup (1)** → **Foundational (2)** → the user stories.
- **US1 (3)** needs phase 2. It's the MVP.
- **US2 (4)** needs phase 2 (`optional_exhibitor`). It's independent of US1's routes, so it can run alongside US1 after T009.
- **US3 (5)** needs US1, because the frontend needs real tokens.
- **US4 (6)** needs phase 2. It touches the same route files as US1, US2 and US5, so run it after US1 and US2 to avoid conflicting edits.
- **US6 (7)** needs US1 (protected QR routes in its tests) and US3 (`apiFetch` in `App.jsx`). It edits `analytics_routes.py`, `files.py` and `App.jsx`, so run it after US4.
- **US5 (8)** needs phase 2. It shares `routes/files.py` and `routes/chat.py` with the stories before it, so run it after US6.
- **Polish (9)** comes after all stories. Inside it, T053 needs a running app and a warm model; T054 runs after T049–T053; T055 runs last.

### Within each story

Tests are written first and must fail. Then models, services, routes, and the frontend. Commit at the end of each task with both checks green.

### Parallel opportunities

- **Setup**: T002 runs alongside T001.
- **Foundational**: T008 runs alongside T005–T007.
- **US1**: T011, T012, T013 and T014 (all new test files) run in parallel.
- **US3**: T030 and T031 run alongside each other after T027.
- **US5**: T043, T044 and T045 run in parallel.
- **Polish**: T049 and T050 run in parallel.

## Parallel example: User Story 1

```text
Task: "T011 migration tests in backend/tests/test_db.py"
Task: "T012 OtpService tests in backend/tests/test_otp.py"
Task: "T013 auth route tests in backend/tests/test_auth_routes.py"
Task: "T014 protected-route tests in backend/tests/test_admin_auth.py"
```

## Implementation Strategy

### MVP first (US1 only)

1. Phases 1 and 2.
2. Phase 3 (US1). The admin API is closed. **Stop and validate**: run quickstart step 2 and the route-table test.
3. The current frontend can't reach the dashboard until US3, so don't demo or merge an MVP-only state. The PR ships with all six stories.

### Incremental delivery within this PR

US1 → US2 (closes the QR bypass) → US3 (restores the dashboard) → US4 (fair use) → US6 (live session end) → US5 (validation) → Polish. Each checkpoint leaves the suite green.

## Notes

- [P] means different files with no unmet dependency.
- Every deviation from this file during implementation gets a `Ruling:` line in the execution ledger and appears in the PR description.
- Stage files by explicit path only, and commit after each task.

## Phase 10: Convergence

- [X] T056 Reject `/api/stt` audio over 10 MB with 413 in `backend/routes/chat.py` (`UploadFile.size`, exact limit; the 11 MB body cap only covers multipart overhead), with a boundary test in `backend/tests/test_input_validation.py` per FR-014 (partial)
