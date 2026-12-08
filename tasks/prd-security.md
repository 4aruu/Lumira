# PRD: Security (PR 2 of the production RAG rebuild)

## Introduction

Lumira's admin API has no server-side protection. Anyone who can reach the backend can do all of the following:
- upload, convert or delete project files
- switch a project's QR code on or off, destroy it or regenerate it
- read or clear the analytics

The login screen only hides the dashboard in the browser. The backend is exposed to the internet through the visitor tunnel, so these endpoints are public today.

This PR makes the backend enforce what the login screen implies:
- Only allowlisted exhibitors can sign in.
- Every admin endpoint requires a valid exhibitor token.
- Public visitor endpoints are rate-limited and validate their input.
- The QR lifecycle can no longer be bypassed by chatting without a project.

Implements section 7.7 of `docs/superpowers/specs/2026-12-08-production-rag-design.md`, and the upload validation from 7.3 step 1.

## Goals

- No admin action succeeds without a valid exhibitor token. A test enforces this for every route.
- Only emails in `EXHIBITOR_EMAILS` can obtain a token. Removing an email locks that exhibitor out on their next request.
- A visitor can't reach a project whose QR is inactive or destroyed, by any route.
- One visitor, or one IP address, can't exhaust the booth's CPU, GPU or email quota.
- The visitor experience is unchanged: QR link → chat → voice works exactly as today, at today's speed.

## Decisions taken with the user (2026-12-08)

- **Allowlist removal takes effect immediately.** Every admin request re-checks the allowlist (answer 1A).
- **All-projects chat is for exhibitors only.** Visitors must name a project whose QR is active (2A).
- **Visitors' connection type is mixed or unknown.** Rate limits are keyed per visitor session, with a generous per-IP ceiling, so a crowd on shared venue Wi-Fi isn't blocked (3C).

## User Stories

### US-001: Validated security settings
**Description:** As the operator, I want the app to refuse to start without its security settings, so that it can never run with admin endpoints unprotected.

**Acceptance Criteria:**
- [ ] `Settings` gains `jwt_secret: SecretStr` (required, at least 32 characters) and `exhibitor_emails: list[str]`. The second is required: comma-separated, trimmed, lowercased, and must contain at least one entry. Each entry must look like an email (`local@domain.tld`).
- [ ] If a value is missing or invalid, startup fails with an error naming `JWT_SECRET` or `EXHIBITOR_EMAILS`. The secret is never included in the message or in `repr(settings)`.
- [ ] `.env.example` documents both with blank placeholders. A placeholder value fails validation.
- [ ] `setup.ps1` generates a random `JWT_SECRET` into `.env` only when it's missing, and never overwrites an existing one.
- [ ] Tests cover: missing, too short, empty list, malformed email, mixed-case input normalized.
- [ ] `ruff check`, `ruff format --check` and `pytest` pass.

### US-002: OTPs stored hashed in SQLite
**Description:** As an exhibitor, I want my login code to stay valid across a server restart, and never be stored in readable form.

**Acceptance Criteria:**
- [ ] Alembic migration `0002` creates `otps(id, email, otp_hash, expires_at, attempts, created_at)`.
- [ ] The code is stored as HMAC-SHA256(`JWT_SECRET`, code) and compared in constant time. The plain code never reaches the database or the logs.
- [ ] A code expires 5 minutes after issue, works once, and is deleted after 5 wrong attempts.
- [ ] Expired rows are purged whenever a new code is issued.
- [ ] Tests cover: correct code, wrong code increments attempts, 6th attempt rejected, expired code rejected, reuse rejected, and the stored value differs from the code.

### US-003: Only allowlisted emails receive a code
**Description:** As the operator, I want only my exhibitors to get login codes, without revealing who is on the list.

**Acceptance Criteria:**
- [ ] For an allowlisted email, `POST /api/auth/otp/generate` sends the code by email.
- [ ] For any other email it sends nothing.
- [ ] Both cases return the same status (200) and the same body shape: `{"success": true, "message": "If this email is registered, a code was sent.", "session_id": "<opaque>"}`.
- [ ] Email is sent in a background task, so response time doesn't reveal whether the address is on the list.
- [ ] A `session_id` issued to a non-allowlisted email always fails verification, with the same message as a wrong code.
- [ ] The existing limit stays: 3 codes per email per 10 minutes. It moves onto the shared rate limiter (US-008).
- [ ] Tests cover: allowlisted email sends; unknown email doesn't send; both responses are equal apart from `session_id`.

### US-004: Verifying a code returns an access token
**Description:** As an exhibitor, I want a successful login to give me a token that the dashboard uses for admin actions.

**Acceptance Criteria:**
- [ ] On success, `POST /api/auth/otp/verify` returns `{"success": true, "email": ..., "access_token": "<jwt>", "token_type": "bearer", "expires_in": 43200}`.
- [ ] The JWT is HS256, signed with `JWT_SECRET`, and carries `sub` = email, `iat`, and `exp` = issue time + 12 hours.
- [ ] Failure returns 401 with a generic message.
- [ ] Tests decode the token and check its claims and expiry.

### US-005: Admin endpoints require an exhibitor token
**Description:** As the operator, I want every admin endpoint to reject requests without a valid token, so the tunnel exposes only visitor features.

**Acceptance Criteria:**
- [ ] A single FastAPI dependency `require_exhibitor` (in `core/security.py`) works as follows:
  - It reads `Authorization: Bearer <jwt>`.
  - It verifies the signature and expiry.
  - It checks that `sub` is **currently** in `EXHIBITOR_EMAILS`.
  - It returns the email.
- [ ] Failures return 401 with a `WWW-Authenticate: Bearer` header: a missing, malformed, expired or wrongly signed token, or an email no longer on the allowlist. The 401 body never says which check failed.
- [ ] The dependency protects these endpoints:
  - `POST /api/upload`, `POST /api/convert`, `DELETE /api/files/{filename}`, `GET /api/files`
  - `POST /api/files/{filename}/toggle-qr`, `POST /api/files/{filename}/destroy-qr`, `POST /api/files/{filename}/regenerate-qr`
  - `GET /api/analytics`, `GET /api/analytics/{project}`, `DELETE /api/analytics/clear`
- [ ] These stay public:
  - `GET /api/health`, `GET /api/ready`
  - `POST /api/auth/otp/generate`, `POST /api/auth/otp/verify`
  - `GET /api/files/{filename}/exists`
  - `POST /api/chat`, `POST /api/stt`, `GET /api/speak`
  - `POST /api/analytics/session/start`, `POST /api/analytics/session/heartbeat`
  - the frontend static files
- [ ] A **route-table test** walks `app.routes`. It fails if any `/api/*` route is neither in the public list above nor protected by `require_exhibitor`, so a future endpoint can't ship unprotected by accident.
- [ ] For every protected route, a test asserts 401 without a token, 401 with an expired token, and 401 for a token whose email was removed from the allowlist.
- [ ] Route handlers keep their current behaviour once authorized.

### US-006: Chat can't bypass the QR lifecycle
**Description:** As an exhibitor, I want a deactivated or destroyed QR to make my project unreachable by visitors, whatever request they send.

**Acceptance Criteria:**
- [ ] `POST /api/chat` without `active_file` returns 401 unless the request carries a valid exhibitor token. With a token, all-projects chat works as today.
- [ ] With `active_file`, the existing checks still apply:
  - the dataset must exist
  - the QR must be `active`
- [ ] An exhibitor with a token may chat with a project whose QR is inactive. This is the dashboard's "open chat" for testing before activating a QR.
- [ ] `POST /api/stt` and `GET /api/speak` don't reach project data, so they need no project check.
- [ ] Tests cover: visitor with no project → 401; visitor + inactive QR → blocked; visitor + active QR → streams; exhibitor + no project → streams; exhibitor + inactive QR → streams.

### US-007: Dashboard uses the token
**Description:** As an exhibitor, I want the dashboard to keep working after login, and to send me back to login when my session ends.

**Acceptance Criteria:**
- [ ] After a successful verify, the frontend stores `access_token` in `sessionStorage`, so closing the tab signs out.
- [ ] Every admin call sends `Authorization: Bearer <token>`: files, upload, convert, delete, the QR actions and analytics. So does chat started from the dashboard.
- [ ] Visitors loading the page no longer call `/api/files` or `/api/analytics`. These are fetched only after login, so visitors see no 401 errors in the console.
- [ ] Any 401 on an admin call clears the token and returns to the login screen with the message "Your session has expired. Please sign in again."
- [ ] Logout clears the token.
- [ ] A visitor QR link (`?project=<filename>`) works exactly as before: no login, chat, voice in and out.
- [ ] Verify in the browser pane:
  - login → dashboard loads files and analytics
  - toggle a QR
  - a visitor link in a fresh tab chats with no console errors
  - an expired or removed token returns to login

### US-008: Rate limits on public endpoints
**Description:** As the operator, I want one visitor or script to be unable to monopolise the model, the speech services or the OTP email.

**Acceptance Criteria:**
- [ ] `slowapi` with in-memory storage, configured in `core/ratelimit.py`.
- [ ] Requests are keyed by visitor session id from the `X-Session-ID` header, plus a per-IP ceiling. When the header is absent, only the per-IP limit applies.
- [ ] The frontend sends `X-Session-ID` (its existing analytics session id) on chat, stt, speak and analytics calls.
- [ ] Default limits are configurable through settings, each validated as a slowapi limit string:

  | Endpoint | Per session | Per IP |
  |---|---|---|
  | `POST /api/chat` | 10/minute | 120/minute |
  | `POST /api/stt` | 10/minute | 120/minute |
  | `GET /api/speak` | 60/minute | 600/minute |
  | `POST /api/analytics/session/*` | 10/minute | 300/minute |
  | `GET /api/files/{f}/exists` | — | 60/minute |
  | `POST /api/auth/otp/generate` | 3 per 10 minutes per email | 10/hour |
  | `POST /api/auth/otp/verify` | — | 30/10 minutes |

- [ ] When a limit is exceeded, the endpoint returns 429 with a `Retry-After` header.
- [ ] In chat, the frontend shows and speaks "You're asking quickly. Give me a few seconds and try again." It doesn't show an error banner.
- [ ] Client IP is taken from uvicorn's proxy-header handling, which trusts `X-Forwarded-For` only from `FORWARDED_ALLOW_IPS` (default `127.0.0.1`, the local tunnel client). A spoofed header from any other source is ignored.
- [ ] Tests cover: the 11th chat in a minute from one session → 429; a second session on the same IP is still allowed; the IP ceiling trips across many sessions; the `Retry-After` header is present.

### US-009: Public inputs are validated
**Description:** As the operator, I want malformed or oversized visitor input rejected before it reaches the model or the speech services.

**Acceptance Criteria:**
- [ ] `ChatRequest`:
  - `message` is 1–1,000 characters after trimming
  - `active_file` and `session_id` are at most 255 characters
  - `session_id` matches `[A-Za-z0-9_-]{1,64}`
  - violations → 422
- [ ] `GET /api/speak`: `text` is 1–1,000 characters, and `voice` must be one of the supported voices. Violations → 422.
- [ ] `POST /api/stt`: the audio upload is at most 10 MB and must be non-empty. Violations → 413 or 400.
- [ ] Analytics session endpoints validate `session_id` and `project` the same way as chat.
- [ ] Tests cover each boundary: at the limit passes, one over the limit fails.

### US-010: Upload validation
**Description:** As an exhibitor, I want uploads checked properly, so a renamed or broken file can't break ingestion.

**Acceptance Criteria:**
- [ ] `MAX_UPLOAD_MB` setting, default **50** (today's limit). The size check streams the upload, so the whole file isn't read into memory before rejection.
- [ ] `/api/upload`:
  - the file must start with the PDF magic bytes `%PDF-`
  - pypdf must open it
  - it may have at most 300 pages
  - otherwise 400 with a clear reason ("not a valid PDF", "more than 300 pages")
- [ ] `/api/convert`:
  - `.pdf` gets the same checks
  - `.docx` must be a valid zip containing `word/document.xml`
  - `.txt` must decode as UTF-8
  - other extensions → 400
- [ ] The existing filename sanitization and duplicate check are kept.
- [ ] Tests cover: a text file renamed `.pdf` → 400; 301 pages → 400; an oversize file → 413; a valid PDF → accepted.

### US-011: Retire the legacy auth module
**Description:** As a developer, I want one auth implementation, so there's no stale in-memory OTP path left.

**Acceptance Criteria:**
- [ ] `OTPManager` and `RateLimiter` are removed from `auth.py`.
- [ ] `EmailService` moves to `services/email.py`, keeping its behaviour and template.
- [ ] `routes/auth_routes.py` and `auth.py` leave the ruff `extend-exclude` list and pass lint.
- [ ] No module imports the removed classes.

## Functional Requirements

- FR-1: Startup must fail with a message naming the variable if `JWT_SECRET` (≥ 32 characters) or `EXHIBITOR_EMAILS` (≥ 1 valid email) is missing or invalid.
- FR-2: OTP generation must return an identical response for allowlisted and other emails, and send email only to allowlisted ones.
- FR-3: OTPs must be stored as HMAC-SHA256 digests, expire in 5 minutes, work once and allow at most 5 attempts.
- FR-4: Successful verification must return an HS256 JWT (`sub`, `iat`, `exp` = 12 hours).
- FR-5: Every admin endpoint listed in US-005 must return 401 unless the request carries a valid, unexpired token whose `sub` is currently allowlisted.
- FR-6: A test must fail if any `/api/*` route is unclassified (neither public-listed nor protected).
- FR-7: Chat without `active_file` must require an exhibitor token. Chat with `active_file` must require an active QR unless an exhibitor token is present.
- FR-8: Public endpoints must be rate-limited per visitor session (`X-Session-ID`) with a per-IP ceiling, return 429 with `Retry-After`, and the chat UI must show a friendly, spoken message.
- FR-9: Public inputs must be validated as in US-009. Invalid input returns 4xx and never reaches the model, Whisper or TTS.
- FR-10: Uploads must pass the size, magic-byte, parse and page-count checks in US-010.
- FR-11: The frontend must store the token in `sessionStorage`, send it on admin calls, never call admin endpoints for visitors, and return to login on any 401.
- FR-12: Secrets and OTP codes must never be logged or returned in a response other than the one meant to deliver them (the code by email, the token at verify).

## Non-Goals (Out of Scope)

- Per-project ownership or roles. The single-team model stays: every exhibitor manages every project.
- Refresh tokens, server-side logout or a token revocation list. Removing an email from the allowlist is the revocation path.
- CAPTCHA or bot detection.
- Multi-process or Redis-backed rate limiting. There's one uvicorn process on one laptop.
- HTTPS termination. The tunnel provides it.
- Moving QR states or analytics into SQLite (PRs 3 and 6), and storage-key UUIDs for files (PR 3, ingestion).
- Changing the OTP email's wording or design.

## Design Considerations

- The UI only changes in three places: the "session expired" message on the login screen, the friendly rate-limit reply in chat, and the generic "if this email is registered" text after requesting a code.
- The login flow keeps its current two steps: email → code.

## Technical Considerations

- New dependencies, pinned with `==`: `pyjwt`, `slowapi`. Neither makes outbound network calls, so the constitution's local-first rule (Principle II) is respected.
- New modules: `core/security.py` (token creation and verification, `require_exhibitor`) and `core/ratelimit.py` (limiter, key functions). The OTP store goes behind a small service in `services/otp.py`. Routes stay thin (Principle VI).
- The tunnel client runs on the same laptop and connects from `127.0.0.1`. uvicorn's `proxy_headers` (on by default) then uses `X-Forwarded-For` as the client IP. Without this, every visitor would look like `127.0.0.1` and share one IP limit.
- Rate-limit state and per-email OTP counters reset on restart. That's acceptable on one laptop.
- Tests must not send real email. `EmailService` is injected as a dependency and replaced with a fake.

## Success Metrics

- The route-table test passes: 100% of `/api/*` routes are classified.
- All protected routes return 401 for missing, expired and de-allowlisted tokens (automated).
- The visitor QR-link flow passes manual verification with no console errors and no added latency: chat first-byte time stays within 50 ms of today's.
- A script sending 200 chat requests from one session gets 429s after the 10th, and other sessions are unaffected.

## Open Questions

- **Tunnel:** which tunnel is used (cloudflared, ngrok, other)? The rate-limit design assumes it runs on the laptop and sets `X-Forwarded-For`. Most do; this must be confirmed during implementation.
- **Exhibitor list:** which emails go into `EXHIBITOR_EMAILS` for the first deployment? The user sets this in `.env`; it's not in the code.
- **Upload size:** the design proposed `MAX_UPLOAD_MB` = 25, but today's limit is 50 MB. This PRD keeps 50 so no exhibitor upload that works today starts failing. Lower it later if wanted.
