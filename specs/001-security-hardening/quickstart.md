# Quickstart: Validating Security Hardening

Phase 1 output for [plan.md](plan.md). This guide is for validation only: it proves the feature works end to end. Endpoint details are in [contracts/http-api.md](contracts/http-api.md).

## Prerequisites

1. The branch `feat/pr2-security` is checked out, and `scripts/setup.ps1` has been run. This installs `pyjwt` and `slowapi`, applies migration `0002`, and adds a generated `JWT_SECRET` to `backend/.env` if it's missing.
2. Add your exhibitor emails to `backend/.env` yourself; setup does not do this:
   ```
   EXHIBITOR_EMAILS=you@example.com,colleague@example.com
   ```
   Without this line the backend refuses to start, and the error names `EXHIBITOR_EMAILS`.
3. Ollama is running with `llama3.2`. You only need it for the chat steps.

**Removing an exhibitor:** edit `EXHIBITOR_EMAILS` and restart the backend. Their existing sign-in stops working on their next request after the restart (research R3).

## 1. Automated checks

Run from `backend/`:

```powershell
..\.venv\Scripts\python.exe -m pytest -q
```
```powershell
..\.venv\Scripts\python.exe -m ruff check .
```
```powershell
..\.venv\Scripts\python.exe -m ruff format --check .
```

Expected: all three pass. The suite includes:
- `test_route_table.py`: every `/api` route is classified as public or protected.
- `test_admin_auth.py`: every protected route rejects a missing token, an expired token, and a token for an email removed from the allowlist.
- `test_otp.py`, `test_chat_access.py`, `test_rate_limits.py`, `test_input_validation.py` and `test_upload_validation.py`.

## 2. Admin endpoints are closed

Start the backend with `scripts/run.ps1`, then send these requests from a second terminal.

```powershell
curl.exe -s -o NUL -w "%{http_code}`n" http://localhost:8000/api/files
```
Expected: `401`.

```powershell
curl.exe -s -o NUL -w "%{http_code}`n" -X DELETE http://localhost:8000/api/analytics/clear
```
Expected: `401`. Analytics are untouched.

## 3. Sign-in

1. Open `http://localhost:8000` and choose exhibitor login.
2. Enter an allowlisted email, then enter the code you receive.

   Expected: the dashboard lists the projects and analytics.
3. Repeat with an email that isn't on the list.

   Expected: the same message appears, no email arrives, and no code signs that email in.
4. Close the tab and reopen the site.

   Expected: the dashboard requires signing in again.

## 4. The QR lifecycle can't be bypassed

1. In the dashboard, deactivate the QR for one project, such as `Buspingdataset.pdf`.
2. Open its visitor link, `http://localhost:8000/?project=Buspingdataset.pdf`, in a private window.

   Expected: the "QR unavailable" screen.
3. Send a chat with no project and no token:
   ```powershell
   curl.exe -s -w "`n%{http_code}`n" -X POST http://localhost:8000/api/chat -H "Content-Type: application/json" -d '{\"message\":\"What does this project do?\"}'
   ```
   Expected: `401`.
4. In the dashboard, open chat for the inactive project.

   Expected: it answers, so an exhibitor can test before activating.
5. Reactivate the QR, then reopen the visitor link.

   Expected: chat and voice work as before, with no console errors and no requests to `/api/files` or `/api/analytics` in the network tab.

## 4b. Ending a project ends open sessions (US6)

1. Open the same visitor link on a phone (through the tunnel) and on the laptop, and ask one question on each.
2. In the dashboard, deactivate the project's QR. Don't touch either visitor page.

   Expected: within 30 seconds both pages show the "unavailable" screen, and any speech stops.
3. Reactivate the QR, reload both pages, then lock the phone. Destroy the QR, wait 40 seconds, and unlock the phone.

   Expected: the "ended" screen appears as soon as the page is visible.
4. Regenerate the QR (it becomes inactive), activate it again, and reload. Then delete the project.

   Expected: both pages show "not found" within 30 seconds.

## 5. Rate limiting

1. Send 11 chat messages within a minute from one visitor tab.

   Expected: the 11th reply is shown and spoken as "You're asking quickly. Give me a few seconds and try again." Chat works again after the minute passes.
2. Meanwhile, a second visitor tab keeps working normally.

## 6. Upload validation

In the dashboard, try each file:

| File | Expected |
|---|---|
| A `.txt` file renamed to `.pdf` | Rejected: "not a valid PDF" |
| A PDF of more than 300 pages | Rejected: "more than 300 pages" |
| A normal PDF | Accepted and listed as today |

## 7. Session expiry

1. While signed in, run `sessionStorage.setItem('lumira_token','x')` in the browser console.
2. Click any dashboard action.

Expected: you're back at login with "Your session has expired. Please sign in again."

## 8. Tunnel check (records research R6)

With the tunnel running, open a visitor link through the tunnel URL and send a chat. In `backend/data/logs/lumira.log`, the `uvicorn.access` line for that request must show the visitor's public IP, not `127.0.0.1`.

If it shows `127.0.0.1`, the tunnel isn't forwarding the visitor's address. Record the finding in the PR. Per-session limits still work, but every visitor shares one per-IP bucket.
