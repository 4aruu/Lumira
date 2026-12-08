# Implementation Plan: Security Hardening

**Branch**: `feat/pr2-security` | **Date**: 2026-12-08 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/001-security-hardening/spec.md`. Source PRD: [tasks/prd-security.md](../../tasks/prd-security.md).

## Summary

Make the backend enforce what the exhibitor login only implies today:
- **Sign-in**: an env-configured email allowlist gates OTP sign-in. OTPs move to SQLite, stored as HMAC hashes. A correct code returns a 12-hour HS256 JWT.
- **Admin protection**: one FastAPI dependency, `require_exhibitor`, guards every admin route and re-checks the allowlist on each request. A route-table test keeps every `/api` route classified.
- **QR lifecycle**: chat with no project requires an exhibitor. A visitor's chat requires the project's QR to be live.
- **Rate limits**: slowapi limits each public route twice, per visitor session (`X-Session-ID`) and per IP. Behind the tunnel, the IP comes from uvicorn's trusted-proxy handling.
- **Input checks**: request models get explicit validation. A body-size middleware and content checks harden uploads.
- **Frontend**: a small `api.js` adds the token and session headers, and handles 401 and 429.
- **Testability**: Whisper loading moves out of import time, so tests and CI can build the real app.
- **Live session end (US6)**: the visitor page's existing 30-second visit check-in now sends the project it's viewing and gets that project's current QR state back. The page also checks in as soon as it becomes visible again. Any state other than `active` stops speech and shows the same unavailable screen a fresh scan would show (research R11).

## Technical Context

**Language/Version**: Python 3.13 (backend); JavaScript, React 18 with Vite (frontend)

**Primary Dependencies**: FastAPI 0.123.2, pydantic-settings 2.10.1, SQLAlchemy 2.0.43, Alembic 1.20.1, uvicorn 0.35.0, pypdf 6.0.0, python-docx 1.2.0. New: `pyjwt==2.15.1`, `slowapi==0.1.10`, plus `limits` pinned to the version slowapi requires.

**Storage**: SQLite at `backend/data/lumira.db` (WAL), with new table `otps` in Alembic revision `0002`

**Testing**: pytest 9.2.0 with FastAPI `TestClient`, ruff 0.17.6, and manual browser checks from [quickstart.md](quickstart.md)

**Target Platform**: Windows 11 exhibitor laptop (single uvicorn process); CI on ubuntu-latest with Python 3.13

**Project Type**: Web application (FastAPI backend + React SPA served from `frontend/dist`)

**Performance Goals**: no added visitor latency. The auth and rate-limit checks run in memory or with one indexed SQLite query, adding at most 50 ms to chat first byte (spec SC-005).

**Constraints**:
- No new outbound network calls.
- No secrets or codes in logs or responses.
- Visitor QR links (`?project=`) unchanged.
- Single process with in-memory limiter state.

**Scale/Scope**:
- Up to about 30 concurrent visitors per booth and a handful of exhibitors.
- 20 `/api` routes: 10 public, 10 protected.

## Constitution Check

*GATE: must pass before Phase 0 research. Re-checked after Phase 1 design.*

| Principle | Status | Evidence |
|---|---|---|
| I. Grounded Answers Only | N/A | No change to retrieval or generation. |
| II. Local-First Privacy | PASS | `pyjwt` and `slowapi` make no outbound calls. The only existing outbound path, SMTP for the OTP email, is unchanged. |
| III. Plan Before Code | PASS | The PRD (`tasks/prd-security.md`) and spec are approved. This plan is the next gate. |
| IV. One Task per PR | PASS | This is PR 2 (security) only. The legacy edits (lazy Whisper load, `request` params, validation) are the minimum needed to secure and test the existing routes, and they're tracked in research R8 and R5. |
| V. Test-First, Measured Quality | PASS | Every task is TDD. No retrieval change, so the eval isn't affected. |
| VI. Thin HTTP, Isolated Services | PASS | Logic lives in `core/security.py`, `core/ratelimit.py`, `core/bodylimit.py`, `services/otp.py` and `services/email.py`; routes only wire dependencies. Settings are validated, and startup fails with the variable's name. Silent fallbacks are removed: an unknown TTS voice used to fall back to the default and is now rejected. New code logs through `logging` with request ids and never uses `print`. |
| VII. Preserve Product Qualities | PASS | The QR lifecycle is strengthened. Visitor flow, voice in and out, and answer styles are unchanged. Whisper still loads before the first request (R8). A rate-limited visitor gets a spoken, friendly reply. |

**Post-design re-check (after Phase 1)**: PASS. No violations, so Complexity Tracking stays empty.

## Project Structure

### Documentation (this feature)

```text
specs/001-security-hardening/
├── plan.md              # This file
├── research.md          # Phase 0: R1–R10 decisions
├── data-model.md        # Phase 1: settings, otps table, token, request rules
├── quickstart.md        # Phase 1: validation guide
├── contracts/
│   └── http-api.md      # Phase 1: route classification and changed bodies
├── checklists/
│   └── requirements.md  # Spec quality checklist (passed)
└── tasks.md             # Phase 2: /speckit-tasks (not created here)
```

### Source Code (repository root)

```text
backend/
├── core/
│   ├── config.py            # MODIFY: jwt_secret, exhibitor_emails, max_upload_mb, stt_enabled, rate-limit strings
│   ├── security.py          # NEW: create/verify token, require_exhibitor, optional_exhibitor, PUBLIC_API_ROUTES
│   ├── ratelimit.py         # NEW: limiter, ip_key, session_key, session-exempt check, 429 handler
│   └── bodylimit.py         # NEW: per-path request size limit (ASGI)
├── db/
│   ├── models.py            # NEW: Otp ORM model
│   └── migrations/versions/0002_otps.py   # NEW
├── services/
│   ├── otp.py               # NEW: issue/verify, per-email window, purge (session factory injected)
│   ├── email.py             # NEW: EmailService moved from auth.py (behaviour and template unchanged)
│   └── stt_service.py       # MODIFY: load_stt_model() instead of loading at import
├── routes/
│   ├── auth_routes.py       # REWRITE: generic generate (background email), verify → token
│   ├── files.py             # MODIFY: require_exhibitor on admin routes; upload/convert content checks; limits on /exists
│   ├── analytics_routes.py  # MODIFY: require_exhibitor on read/clear; limits on session start/heartbeat; heartbeat returns qr_state (US6)
│   └── chat.py              # MODIFY: optional_exhibitor project rules; limits; stt size; speak validation
├── models/schemas.py        # MODIFY: validated request models
├── auth.py                  # DELETE
├── main.py                  # MODIFY: limiter state + 429 handler, BodyLimitMiddleware, lifespan STT load
├── pyproject.toml           # MODIFY: narrow ruff excludes (research R10)
├── requirements.txt         # MODIFY: + pyjwt, slowapi, limits
├── .env.example             # MODIFY: JWT_SECRET=, EXHIBITOR_EMAILS=, optional tunables
└── tests/
    ├── conftest.py              # MODIFY: new required env, STT_ENABLED=false, limiter reset, app/client fixtures, token helper, fake email
    ├── test_config.py           # MODIFY: new settings cases
    ├── test_security.py         # NEW: token create/verify, claims, tampering, allowlist re-check
    ├── test_route_table.py      # NEW: every /api route classified (FR-007)
    ├── test_admin_auth.py       # NEW: each protected route → 401 missing/expired/de-allowlisted; 2xx with a token (handlers stubbed)
    ├── test_otp.py              # NEW: hashing, expiry, attempts, single use, per-email window, unlisted parity, restart persistence
    ├── test_auth_routes.py      # NEW: generate/verify bodies, background email, enumeration parity
    ├── test_chat_access.py      # NEW: the visitor/exhibitor × project matrix (contract table)
    ├── test_rate_limits.py      # NEW: stacked limits proven first; session vs IP; X-Forwarded-For trust; Retry-After
    ├── test_input_validation.py # NEW: boundary tests for chat/speak/stt/analytics/otp bodies
    ├── test_body_limit.py       # NEW: Content-Length and chunked bodies over the limit → 413
    ├── test_live_session.py     # NEW: heartbeat returns active/inactive/destroyed/missing for the posted project
    ├── test_upload_validation.py # NEW: magic bytes, unreadable, >300 pages, docx/txt checks
    └── test_db.py               # MODIFY: migrations reach 0002 and create otps

frontend/src/
├── api.js                   # NEW: apiFetch, token storage, session id, expiry hook
├── App.jsx                  # MODIFY: use apiFetch; no admin fetch for visitors; 401 → login message; 429 → friendly spoken reply; heartbeat qr_state + visibilitychange → unavailable screen (US6)
├── components/ExhibitorLogin.jsx  # MODIFY: store token; generic "if registered" text; expiry message prop
├── components/Dashboard.jsx       # MODIFY: convert via apiFetch(auth)
└── hooks/useAudio.js        # MODIFY: speak via apiFetch (session header)

scripts/setup.ps1            # MODIFY: generate JWT_SECRET if absent; warn if EXHIBITOR_EMAILS missing
```

**Structure Decision**: this keeps the existing `backend/` + `frontend/` web layout and the `core/`, `db/`, `services/` packages introduced in PR 1 and named in the design (section 5). No new top-level directories.

## Implementation order (input to /speckit-tasks)

The phases follow the spec's priorities, and each is independently testable:

1. **Foundation**:
   - deps and settings
   - test fixtures
   - lazy STT load
   - `core/security.py` with the route-table test (it fails until US1 lands)
2. **US1 (P1)**: `otps` migration and service, email service move, auth routes, `require_exhibitor` on all admin routes, `test_admin_auth`, delete `auth.py`.
3. **US2 (P1)**: chat access matrix.
4. **US3 (P2)**: `frontend/src/api.js` and the App/Login/Dashboard/useAudio changes; browser verification per quickstart steps 3–4 and 7.
5. **US4 (P2)**: limiter, with a stacked-limits proof test first, then route limits, the 429 handler, and the frontend friendly reply.
6. **US6 (P2)**: the heartbeat returns `qr_state`; the frontend checks in on an interval and on `visibilitychange`, and ends the session; browser check on two devices (quickstart step 4b).
7. **US5 (P3)**: request validation, body-size middleware, upload content checks.
8. **Polish**:
   - `.env.example` and `setup.ps1`
   - narrow the ruff excludes
   - full quickstart run, including the tunnel check
   - whole-branch review

## Risks

| Risk | Mitigation |
|---|---|
| slowapi doesn't evaluate two stacked limits with different keys as expected | A proof test is the first US4 task. If it fails, fall back to one decorator with a composite `limit_value` and a key function per limit group (or `shared_limit`), decided then and ledgered. |
| The tunnel doesn't send `X-Forwarded-For` | Per-session limits still protect. Quickstart step 8 detects it, and it's recorded in the PR. |
| The user's `.env` lacks the new required settings, so the app won't start after pulling | `setup.ps1` generates `JWT_SECRET`; quickstart and the PR description tell the operator to set `EXHIBITOR_EMAILS`. The startup error names the variable. |
| SMTP failures are now silent to the exhibitor | Logged at ERROR with the request id. The exhibitor retries. Called out in the PR description. |
| Editing legacy route files (still lint-excluded) introduces bugs | Every edit is driven by a test in the new suites, and quickstart steps 4–6 run the real flows. |

## Complexity Tracking

No constitution violations; nothing to justify.
