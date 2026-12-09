# Data Model: Security Hardening

Phase 1 output for [plan.md](plan.md). Decisions are explained in [research.md](research.md).

## Settings (new fields on `core.config.Settings`)

| Env var | Field | Type | Rule | Default |
|---|---|---|---|---|
| `JWT_SECRET` | `jwt_secret` | `SecretStr` | required, at least 32 characters | none |
| `EXHIBITOR_EMAILS` | `exhibitor_emails` | `frozenset[str]` (`NoDecode`) | required; comma-separated; trimmed and lowercased; at least 1 entry; each matches `^[^@\s]+@[^@\s]+\.[^@\s]+$` | none |
| `MAX_UPLOAD_MB` | `max_upload_mb` | `int` | 1–200 | `50` |
| `STT_ENABLED` | `stt_enabled` | `bool` | | `true` |
| `RATE_LIMIT_CHAT_SESSION` | `rate_limit_chat_session` | `str` | valid limit string (`limits.parse_many`) | `10/minute` |
| `RATE_LIMIT_CHAT_IP` | `rate_limit_chat_ip` | `str` | same | `120/minute` |
| `RATE_LIMIT_STT_SESSION` | `rate_limit_stt_session` | `str` | same | `10/minute` |
| `RATE_LIMIT_STT_IP` | `rate_limit_stt_ip` | `str` | same | `120/minute` |
| `RATE_LIMIT_SPEAK_SESSION` | `rate_limit_speak_session` | `str` | same | `60/minute` |
| `RATE_LIMIT_SPEAK_IP` | `rate_limit_speak_ip` | `str` | same | `600/minute` |
| `RATE_LIMIT_VISIT_SESSION` | `rate_limit_visit_session` | `str` | same | `10/minute` |
| `RATE_LIMIT_VISIT_IP` | `rate_limit_visit_ip` | `str` | same | `300/minute` |
| `RATE_LIMIT_EXISTS_IP` | `rate_limit_exists_ip` | `str` | same | `60/minute` |
| `RATE_LIMIT_OTP_GENERATE_IP` | `rate_limit_otp_generate_ip` | `str` | same | `10/hour` |
| `RATE_LIMIT_OTP_VERIFY_IP` | `rate_limit_otp_verify_ip` | `str` | same | `30/10minutes` |

Constants (not settings):
- OTP validity: 5 minutes.
- OTP max attempts: 5.
- Per-email OTP requests: 3 per 10 minutes.
- Token lifetime: 12 hours.
- Max PDF pages: 300.
- STT max audio: 10 MB.
- Max chat or speech text: 1,000 characters.

`repr(settings)` and every validation error mask `jwt_secret`, as they already mask `smtp_password`.

## Table `otps` (Alembic revision `0002`, down-revision `0001`)

| Column | Type | Constraints | Meaning |
|---|---|---|---|
| `id` | `String(32)` | primary key | Opaque id, `uuid4().hex`. Returned to the client as `session_id`. |
| `email` | `String(254)` | not null, indexed | Lowercased email the code was requested for. Listed or not. |
| `otp_hash` | `String(64)` | not null | Hex of `HMAC-SHA256(JWT_SECRET, code)`. |
| `created_at` | `DateTime(timezone=True)` | not null, indexed | UTC issue time. Used for the per-email window and the purge. |
| `expires_at` | `DateTime(timezone=True)` | not null | `created_at` + 5 minutes. |
| `attempts` | `Integer` | not null, default 0 | Wrong guesses so far. |
| `consumed_at` | `DateTime(timezone=True)` | nullable | Set on successful verification. |

ORM model: `db/models.py` → `class Otp(Base)`. This is the first ORM model, so `Base.metadata` now has a table. The migration is written by hand; autogenerate isn't relied on.

### Lifecycle

```
issued ──(wrong code, attempts < 5)──▶ issued (attempts+1)
issued ──(right code, not expired)───▶ consumed   → token issued only if email still allowlisted
issued ──(now > expires_at)──────────▶ expired    (verify → 401)
issued ──(attempts ≥ 5)──────────────▶ locked     (verify → 401)
any    ──(created_at < now − 10 min, on next generate)──▶ purged (row deleted)
```

All verify failures return the same 401 body: `{"detail": "Invalid or expired code"}`. The failure cases are an unknown id, consumed, expired, locked, a wrong code, and a correct code for an email that is no longer allowlisted.

### Invariants
- The plain code exists only in memory, in the email body, and never in the database, the logs or a response.
- Rows for unlisted emails are indistinguishable in shape from rows for listed ones.
- Per-email requests in any 10-minute window are at most 3. The 4th returns 429 for listed and unlisted emails alike.

## Access token (not stored)

| Claim | Value |
|---|---|
| `sub` | lowercased exhibitor email |
| `iat` | issue time (UTC seconds) |
| `exp` | `iat` + 43,200 |

The token is valid only while all of these hold:
- the signature verifies with `JWT_SECRET` (HS256 only)
- the token hasn't expired
- all three claims are present
- `sub` is in `settings.exhibitor_emails` at request time

## Visitor session id (existing, not stored by this feature)

The frontend creates `s_<ms>_<6 chars>` when a visitor opens a QR link. It's sent as the `X-Session-ID` header (rate limiting) and in the existing `session_id` body fields (conversation memory, analytics).

Validation: `^[A-Za-z0-9_-]{1,64}$`.
- Body field: 422 if invalid.
- Header: if invalid, the session limit is skipped and only the IP limit applies.

## Request model changes (`models/schemas.py`)

| Model | Field | New rule |
|---|---|---|
| `ChatRequest` | `message` | stripped, 1–1,000 characters |
| | `active_file` | optional, at most 255 characters |
| | `session_id` | optional, session-id pattern |
| `OTPGenerateRequest` | `email` | stripped, lowercased, at most 254 characters, email pattern |
| `OTPVerifyRequest` | `session_id` | 32 hex characters |
| | `otp` | exactly 6 digits |
| `SessionStartRequest` | `session_id` | session-id pattern |
| | `project` | 1–255 characters |
| `SessionHeartbeatRequest` | `session_id` | session-id pattern |
| | `project` | **new**, required, 1–255 characters (US6) |

`GET /api/speak` query parameters:
- `text`: stripped, 1–1,000 characters.
- `voice`: optional; must be a key of `services.tts_service.VOICE_MAP`. Today an unknown voice silently falls back to the default; from now on it is rejected.

## Heartbeat response (US6)

`POST /api/analytics/session/heartbeat` returns `{"status": "ok", "qr_state": <state>}`. `<state>` is one of:

| Value | When |
|---|---|
| `active` | The dataset file exists and its QR state is `active` |
| `inactive` | The dataset exists and its QR state is `inactive` |
| `destroyed` | The dataset exists and its QR state is `destroyed` |
| `missing` | No dataset file with that (sanitized) name |

Nothing is stored. The state is read from the same source as `/api/files/{filename}/exists`.
