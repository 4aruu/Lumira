# HTTP Contract: Security Hardening

Phase 1 output for [plan.md](plan.md). This is the full classification of `/api/*` routes after PR 2. `PUBLIC_API_ROUTES` in `backend/core/security.py` mirrors the public table, and the route-table test fails if code and contract disagree.

## Common rules

- **Admin auth**: `Authorization: Bearer <access_token>`. Failure → `401 {"detail": "Not authenticated"}` with `WWW-Authenticate: Bearer`. It's the same response whatever the reason: missing, malformed, bad signature, expired, missing claim, or email not allowlisted.
- **Visitor session**: `X-Session-ID: <session id>`. This header is optional; it's used for per-session rate limits.
- **Rate limited**: `429 {"detail": "Too many requests. Please wait a moment and try again."}` with `Retry-After: <seconds>`.
- **Too large**: `413 {"detail": "Request too large"}`, returned before the body is parsed (see the size table).
- **Validation**: FastAPI's standard 422 body.

## Public routes (no token)

| Method | Path | Limits (session / IP) | Change in this PR |
|---|---|---|---|
| GET | `/api/health` | — | none |
| GET | `/api/ready` | — | none |
| POST | `/api/auth/otp/generate` | per email 3/10 min / IP `10/hour` | Generic response; email sent in background (below) |
| POST | `/api/auth/otp/verify` | — / IP `30/10minutes` | Returns an access token (below) |
| GET | `/api/files/{filename}/exists` | — / `60/minute` | Rate limit only |
| POST | `/api/chat` | `10/minute` / `120/minute` | Exhibitor-aware project rules (below); validated body |
| POST | `/api/stt` | `10/minute` / `120/minute` | Audio at most 10 MB, not empty |
| GET | `/api/speak` | `60/minute` / `600/minute` | `text` 1–1,000 characters; `voice` must be known |
| POST | `/api/analytics/session/start` | `10/minute` / `300/minute` | Validated body |
| POST | `/api/analytics/session/heartbeat` | `10/minute` / `300/minute` | Validated body; now requires `project` and returns `qr_state` (US6, below) |

All non-`/api` paths (the frontend static files) are public and unchanged.

## Protected routes (token required)

| Method | Path | Notes |
|---|---|---|
| GET | `/api/files` | |
| POST | `/api/upload` | Also: PDF magic bytes, parses, at most 300 pages, at most `MAX_UPLOAD_MB` |
| POST | `/api/convert` | Also: per-type checks (PDF as above, DOCX has `word/document.xml`, TXT is UTF-8) |
| DELETE | `/api/files/{filename}` | |
| POST | `/api/files/{filename}/toggle-qr` | |
| POST | `/api/files/{filename}/destroy-qr` | |
| POST | `/api/files/{filename}/regenerate-qr` | |
| GET | `/api/analytics` | |
| GET | `/api/analytics/{project}` | |
| DELETE | `/api/analytics/clear` | |

Once a request is authorized, each route's success and error responses are unchanged.

## Changed bodies

### `POST /api/auth/otp/generate`

Request: `{"email": "Exhibitor@Example.com "}`. The email is trimmed and lowercased, at most 254 characters, and must match the email pattern; otherwise 422.

Response `200`, identical for listed and unlisted emails:

```json
{"success": true, "message": "If this email is registered, a code was sent.", "session_id": "<32 hex>"}
```

`429` when the email already has 3 requests in the last 10 minutes, or the IP limit is hit. Listed and unlisted emails behave the same way.

### `POST /api/auth/otp/verify`

Request: `{"session_id": "<32 hex>", "otp": "123456"}`.

Here `session_id` is the sign-in code's id (`Otp.id`, returned by generate), not the visitor session id used everywhere else. The name is kept because the login screen already sends it.

Response `200`:

```json
{"success": true, "email": "exhibitor@example.com", "access_token": "<jwt>", "token_type": "bearer", "expires_in": 43200}
```

`401 {"detail": "Invalid or expired code"}` for every failure (see the lifecycle in [data-model.md](../data-model.md)).

### `POST /api/chat`

Request: `{"message": "...", "active_file": "X.pdf" | null, "session_id": "s_..." | null}`. Validation is in the data model.

| Caller | `active_file` | Result |
|---|---|---|
| Visitor | missing or null | `401 {"detail": "Not authenticated"}` |
| Visitor | file doesn't exist | `404` (unchanged message) |
| Visitor | QR not `active` | `403` (unchanged message) |
| Visitor | QR `active` | `200` streamed answer (unchanged) |
| Exhibitor (valid token) | missing or null | `200` all-projects answer |
| Exhibitor | file doesn't exist | `404` |
| Exhibitor | QR any state | `200` streamed answer |

An **invalid** token sent to `/api/chat` is treated as a visitor. It isn't rejected outright, so a stale dashboard token never breaks a visitor-style chat.

### `POST /api/analytics/session/heartbeat` (US6)

Request: `{"session_id": "s_...", "project": "Buspingdataset.pdf"}`

Response `200`: `{"status": "ok", "qr_state": "active" | "inactive" | "destroyed" | "missing"}`

Frontend behaviour:
- Send every 30 s, and on `visibilitychange` when the page becomes visible.
- Any value other than `active` ends the session: stop audio, abort requests, stop the timer, then show `QrUnavailable` (`inactive`/`destroyed`) or the not-found view (`missing`).
- A network failure or non-2xx response is ignored.

## Body size limits (enforced before parsing)

| Path | Max body |
|---|---|
| `/api/upload`, `/api/convert` | `MAX_UPLOAD_MB` + 1 MB (default 51 MB) |
| `/api/stt` | 11 MB |
| every other path | 1 MB |

## Frontend contract (`frontend/src/api.js`)

| Export | Behaviour |
|---|---|
| `apiFetch(path, { auth = false, ...init })` | Prefixes `API_BASE_URL`. Always adds `X-Session-ID` once a visitor session exists. With `auth`, adds `Authorization: Bearer`. On a 401 from an `auth` call, clears the token and calls the registered expiry handler. Returns the `Response`. |
| `setToken(token)` / `clearToken()` / `hasToken()` | Manage `sessionStorage['lumira_token']`. |
| `getSessionId()` / `newSessionId()` | The visitor session id that analytics, chat, stt and speak share. |
| `onAuthExpired(handler)` | Registers the handler. `App.jsx` uses it to show the login screen with "Your session has expired. Please sign in again." |
