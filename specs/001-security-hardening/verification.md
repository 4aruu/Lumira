# Live verification: feat/pr2-security

Run on 2026-12-08 on the exhibitor laptop: Windows 11, Ollama `llama3.2`, the built `frontend/dist` served by `backend/main.py` on port 8000.

The backend got `JWT_SECRET`, `EXHIBITOR_EMAILS=exhibitor@lumira.test` and `STT_ENABLED=false` as process environment variables. `backend/.env` was not edited. Migration `0002` was applied to the real database.

## Results

| Quickstart step | Check | Result |
|---|---|---|
| 1 | pytest, `ruff check`, `ruff format --check` | 264 passed; both clean |
| 2 | `GET /api/files` and `DELETE /api/analytics/clear` without a token | 401, 401 |
| 2 | the same with a valid token, then with a tampered token | 200, then 401 |
| 3 | generate for an unlisted email | generic body, no email sent |
| 3 | dashboard sign-in in the browser | dashboard loads with real authenticated calls (see the note below) |
| 4 | deactivate the QR, then visitor chat / exhibitor chat / reactivate and visitor chat again | 403 / 200 / 200 |
| 4.3 | chat with no project and no token | 401 "Not authenticated" |
| 4b (laptop) | open visitor page, ask a question, deactivate the QR from outside the page | answer came from the PDF; about 35 s later the page switched to "Project Unavailable" |
| 5 | 11 chats from one session | 10 × 200, then 429 with `Retry-After: 60` and the contract body; another session still got 200 |
| 5 (browser) | 11th message from a visitor page | "You're asking quickly. Give me a few seconds and try again." |
| 6 | text file named `.pdf` | 400 "File is not a valid PDF." |
| 6 | 301-page PDF | 400 "PDF has more than 300 pages (301)." |
| 6 | 52 MB body | 413 "Request too large" before parsing |
| 7 | set `lumira_token` to `x`, then click Refresh Stats | back at login with "Your session has expired. Please sign in again."; token cleared |

**Note on step 3:** the browser sign-in stubbed only the two `/api/auth/otp/*` responses, returning a token minted with the process `JWT_SECRET`. This avoided emailing a code to a test address. The real OTP path (hashing, expiry, attempts, allowlist, background send) is covered by `test_otp.py` and `test_auth_routes.py`.

All QR states, and the five files in `Dataset`, were left as they were found.

## Chat time to first byte (SC-005)

Method: one warm-up request, then 10 identical `POST /api/chat` requests for `GUARDdataset.pdf` with `curl -w %{time_starttransfer}`. Both runs used the same machine, the same `Dataset` and the same `chroma_db`. PR 1 ran from a temporary worktree.

| Branch | Median |
|---|---|
| `feat/pr1-foundations` | 0.209 s |
| `feat/pr2-security` | 0.209 s |

Difference: 0 ms, within the 50 ms budget.

## Still to do by hand

- **4b on a phone through the tunnel.** Includes lock and unlock after destroy, then regenerate and delete.
- **Step 3 with a real allowlisted email.** The code must arrive and sign in.
- **Step 6 with a normal PDF.** Upload it, check it's accepted and listed, then delete it. This wasn't run, to keep the real `Dataset` unchanged.
- **Step 8 tunnel check.** Record the tunnel product and whether the `uvicorn.access` line shows the visitor's public IP or `127.0.0.1`.
