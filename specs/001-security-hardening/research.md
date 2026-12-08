# Research: Security Hardening

Phase 0 output for [plan.md](plan.md). Every decision below was checked against the current code on `feat/pr2-security` (2026-12-08) and, for libraries, against current documentation (Context7: `/laurents/slowapi`, `/jpadilla/pyjwt`) and PyPI.

## R1. Dependency versions

- **Decision**: pin `pyjwt==2.15.1` and `slowapi==0.1.10`, and let pip resolve `limits` (slowapi's storage library) to the version slowapi requires, pinned with `==` in `requirements.txt`.
- **Rationale**: These are the latest releases on PyPI as of 2026-12-08. Neither makes outbound network calls (constitution II).
- **Alternatives considered**:
  - `python-jose` for tokens: less maintained, and it pulls in more crypto dependencies than HS256 needs.
  - A hand-rolled rate limiter (today's `RateLimiter` class): no per-route config, no standard `Retry-After` handling, and more code to own.

## R2. Token format and verification

- **Decision**: HS256 JWT with the claims `sub` (lowercased email), `iat` and `exp` (= `iat` + 12 h). Decode with `algorithms=["HS256"]`, `options={"require": ["exp", "iat", "sub"]}`, and no leeway.
- **Why it's safe**:
  - Passing an explicit algorithm list blocks `alg` confusion attacks.
  - The `require` option rejects tokens with missing claims (`MissingRequiredClaimError`).
  - PyJWT warns about HMAC keys shorter than 256 bits. The `JWT_SECRET` setting requires at least 32 characters, so a valid secret never triggers the warning.
  - `setup.ps1` generates a 64-character URL-safe secret.
- **Errors**: every `jwt.InvalidTokenError` subclass, plus an allowlist miss, returns the same 401 response.
- **Alternatives considered**:
  - Opaque session ids in SQLite: they need a sessions table and a cleanup job, and gain nothing over a stateless token for one laptop.
  - Asymmetric keys (RS256): there's no third-party verifier, so it's pointless here.

## R3. "Removal takes effect immediately" with an env-file allowlist

- **Decision**: `require_exhibitor` re-checks `sub` against `get_settings().exhibitor_emails` on every request.
- **What "immediately" means**: the allowlist lives in `backend/.env`, so the operator removes an email by editing `.env` and **restarting** the backend. From the first request after restart, that exhibitor's existing tokens are refused. Without the re-check (option 1B), those tokens would keep working for up to 12 hours after the restart.
- **Rationale**: This is the cheapest way to honour answer 1A. The check is a set lookup on cached settings.
- **Alternatives considered**:
  - Re-reading `.env` on every request: costs a file read per request, and the config could change between checks.
  - An allowlist table with an admin UI: out of scope (PRD non-goals).
- **Flag for the user**: removal needs a restart. This is stated in [quickstart.md](quickstart.md).

## R4. OTP storage, per-email limit and enumeration safety

- **Decision**: new table `otps` (see [data-model.md](data-model.md)).
  - **Hashing**: the code is stored as `HMAC-SHA256(JWT_SECRET, code)` and compared with `hmac.compare_digest`.
  - **Every request gets a row, allowlisted or not**: for an email that isn't on the allowlist, the row holds the hash of a random code that is never sent. Requests for unknown emails therefore follow the same database path and count toward the same per-email limit as real ones, so a 429 never reveals whether an email is listed.
  - **Per-email limit**: count rows for that email created in the last 10 minutes. With 3 or more, return 429. This count survives a restart.
  - **Verify**:
    - unknown id, consumed, expired, or ≥ 5 attempts → same 401 message
    - wrong code → increment `attempts`
    - right code → set `consumed_at`, then re-check the allowlist before issuing a token, so a row for an unlisted email can never produce a token
  - **Purge**: on each generate, delete rows created more than 10 minutes ago. Expired-but-recent rows must survive the purge, or the per-email count would drop.
  - **Sending**: email goes out in a FastAPI `BackgroundTask`, so no email is sent while the request is being answered, and listed and unlisted emails take the same database path (spec FR-002).
- **Behaviour change**: an SMTP failure no longer returns 500 "Email Failed". It is logged at ERROR with the request id, and the exhibitor sees the generic message. If the code never arrives, the exhibitor retries, and the operator checks the log.
- **Alternatives considered**:
  - Keep the in-memory store: loses codes on restart (spec US1 scenario 6) and stores them in plain text.
  - bcrypt or argon2 hashing: overkill for a 5-minute, 5-attempt, 6-digit code behind an IP rate limit.

## R5. Rate limiting with slowapi

- **Decision**: one `Limiter` in `core/ratelimit.py`, with `key_style="endpoint"`, in-memory storage, `headers_enabled=False`, and a custom `RateLimitExceeded` handler.
- **Key functions**:
  - **`ip_key(request)`**: `request.client.host`. uvicorn rewrites this from `X-Forwarded-For` only for trusted proxies (R6).
  - **`session_key(request)`**: `"s:" + X-Session-ID`.
  - **When the header is missing or malformed**: the session limit is skipped with `exempt_when`, and the per-IP limit still applies.
- **Why these settings**:
  - **Two decorators per route**: each public route gets a session limit and an IP limit, each with its own `key_func`. slowapi checks the limits in registration order (innermost decorator first), charges each one it passes, and stops at the first refusal. The session limit is therefore the innermost decorator, so a session-refused request never uses up the shared per-IP bucket (SC-006). The first task proves this with a test before anything relies on it.
  - **`key_style="endpoint"`**: the default `"url"` style would give every `/api/files/{name}/exists` URL its own bucket.
  - **`headers_enabled=False`**: with headers on, slowapi has to inject them into the response. Routes that return a dict would then need an extra `response: Response` parameter. The custom 429 handler sets `Retry-After` from `exc.limit.limit.get_expiry()` instead.
  - **`request: Request` parameter**: slowapi needs one on every decorated route. The legacy handlers in `routes/chat.py`, `routes/files.py` and `routes/analytics_routes.py` gain it.
  - **Limit strings come from settings**: one per route and key, validated at startup with `limits.parse_many`. An invalid value fails startup with the variable's name.
  - **Configured with arguments**: slowapi can also read `RATELIMIT_*` keys from a `.env` in the working directory. The plan passes every option explicitly, so a stray key can't silently change behaviour.
- **OTP limits**:
  - per IP, by slowapi: 10 per hour on generate, 30 per 10 minutes on verify
  - per email: by the OTP service (R4), because slowapi key functions can't read the JSON body
- **Tests**: call `limiter.reset()` in a fixture before each test.
- **Alternatives considered**:
  - `fastapi-limiter`: needs Redis.
  - A custom ASGI middleware: more code, and no per-route decorators.

## R6. Client IP behind the tunnel

- **Decision**: rely on uvicorn's proxy-header handling. `proxy_headers` is on by default, and `forwarded_allow_ips` defaults to `127.0.0.1`. The tunnel client runs on the same laptop, so its connections come from `127.0.0.1`, and uvicorn takes the client IP from `X-Forwarded-For`. Requests from any other address have that header ignored. `FORWARDED_ALLOW_IPS` stays overridable as uvicorn's own environment variable. `run.ps1` and `main.py` need no change.
- **Open item**: which tunnel is used. Implementation must confirm it sets `X-Forwarded-For`; cloudflared and ngrok both do. If it doesn't, per-IP limits collapse into one shared bucket, though per-session limits still work. A task in `tasks.md` records the check.

## R7. Upload and body size limits

- **Decision**: a small ASGI middleware, `core/bodylimit.py`, checks request size before any parsing.
  - **Limits by path**:
    - `/api/upload` and `/api/convert`: `MAX_UPLOAD_MB` + 1 MB for multipart overhead (default 51 MB)
    - `/api/stt`: 10 MB + 1 MB
    - all other paths: 1 MB
  - **When `Content-Length` is present**: if it exceeds the path's limit, the middleware returns 413 before anything is read.
  - **When the body is chunked (no `Content-Length`)**: the middleware counts bytes as they stream in and aborts with 413 once past the limit.
- **Handler checks**: the handlers then check `UploadFile.size` exactly, and the content:
  - **PDF**:
    - magic bytes `%PDF-` at offset 0
    - `pypdf.PdfReader` opens the file
    - at most 300 pages
  - **DOCX**: `zipfile.is_zipfile`, and the archive contains `word/document.xml`
  - **TXT**: decodes as UTF-8
- **Rationale**: Starlette spools uploads to disk above 1 MB but sets no overall size cap, so without the middleware a multi-GB body would be fully received before the handler's check ran.
- **Alternatives considered**:
  - Rely on the handler check only: that can't stop a huge body from being received.
  - A reverse-proxy limit: there's no reverse proxy on the laptop.

## R8. Making the full app importable in tests and CI

- **Finding**: `routes/chat.py` imports `services/stt_service.py`, which loads `WhisperModel("small")` **at import time**. The route-table test (spec FR-007) needs the real `create_app()`, so any test importing it would download and load Whisper. On CI that means roughly a 0.5 GB download.
- **Decision**:
  - Move the Whisper load into a function, `load_stt_model()`.
  - `create_app()` calls it during app startup (a lifespan hook) when `STT_ENABLED=true`, the default. The model therefore still loads before the first visitor request, as today.
  - Tests set `STT_ENABLED=false`, and `/api/stt` then returns 503 "STT Offline", as it does today when the model fails to load.
- **Rationale**: This is the smallest legacy change that makes the security tests possible. The design already names the `STT_ENABLED` setting.
- **Alternatives considered**:
  - Lazy-load on the first transcription: the first visitor's voice question would wait several seconds (constitution VII).
  - Mock the import in tests: fragile, and it hides the real route table.

## R9. Frontend token and session handling

- **Decision**: a new `frontend/src/api.js` exposes `apiFetch(path, { auth, ...init })`.
  - It adds `X-Session-ID` from the visitor session id.
  - With `auth: true`, it adds `Authorization: Bearer <token>` from `sessionStorage['lumira_token']`.
  - On a 401 from an authenticated call, it clears the token and calls a registered `onAuthExpired` handler. `App.jsx` sets that handler to show the login screen with the expiry message.
  - The visitor session id moves from `startAnalyticsSession` into the same module, so chat, stt, speak and analytics all share it.
  - The page-load `fetchUploadedFiles()` and `fetchAnalytics()` move into `handleLoginSuccess` and the dashboard mount.
  - Chat started from the dashboard (`isAdmin`) sends the token.
  - A 429 from `/api/chat` becomes an AI message with the friendly text, which is spoken like any other reply.
- **Alternatives considered**:
  - An httpOnly cookie: needs CSRF protection for the state-changing admin endpoints. `sessionStorage` matches the approved design.
  - `localStorage`: would survive closing the tab, which contradicts spec FR-009.

## R10. Lint scope after this PR

- **Decision**: narrow the ruff `extend-exclude` list.
  - **Linted from now on**: `auth.py` is deleted; `routes/auth_routes.py` and `models/` are rewritten under lint.
  - **Still excluded, as files rather than whole folders**: `services/stt_service.py` and `services/tts_service.py`. The new `services/otp.py` and `services/email.py` are therefore linted.
  - **Unchanged**: `routes/chat.py`, `routes/files.py` and `routes/analytics_routes.py` stay excluded, because their owning PRs (3, 5, 6) rewrite them. PR 2 makes only small, tested edits to them.

## R11. Ending open visitor sessions (US6)

- **Decision**: reuse `POST /api/analytics/session/heartbeat`, which the visitor page already sends every 30 s.
  - The body gains `project`, the file the page is showing.
  - The response gains `qr_state`: `"active" | "inactive" | "destroyed" | "missing"`, from the same `_get_qr_state` and dataset-existence logic that `/api/files/{f}/exists` uses.
  - The frontend also sends a heartbeat on `visibilitychange` when the page becomes visible.
  - On any value other than `active` it stops audio, aborts in-flight requests, clears the interval, and shows the existing `QrUnavailable` view (`inactive`/`destroyed`) or the not-found view (`missing`).
  - A network error or non-2xx response is ignored until the next tick, so a dropped connection never ends a session.
- **Why the client names the project**: the server could look the project up from the analytics `sessions` table instead, but then clearing analytics would end every visitor session. That table is also legacy code that PR 6 rewrites. The state is already public through `/exists`, so letting the client name its project leaks nothing new.
- **Why visibilitychange**: mobile browsers throttle or pause timers in background tabs and on locked phones. Checking in when the page becomes visible again catches up straight away (spec US6 scenario 4).
- **Alternatives considered**:
  - Server-sent events or a WebSocket push: instant, but a long-lived connection per visitor through the tunnel. That's a new connection type to keep alive on flaky phone networks, for a 30-second requirement.
  - Polling `/exists` separately: a second timer and a second request when one already exists.
