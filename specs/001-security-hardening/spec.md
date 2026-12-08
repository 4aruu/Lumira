# Feature Specification: Security Hardening

**Feature Branch**: `feat/pr2-security`

**Created**: 2026-12-08

**Status**: Draft

**Input**: User description: "Security for Lumira (PR 2 of the production RAG rebuild), seeded from the approved PRD at tasks/prd-security.md: exhibitor email allowlist, hashed OTPs in SQLite, JWT access tokens, every admin endpoint protected with a route-table test, chat cannot bypass the QR lifecycle, dashboard token handling, per-session + per-IP rate limits on public endpoints, public input validation, upload validation, retire legacy auth module."

Source PRD: [tasks/prd-security.md](../../tasks/prd-security.md) (approved 2026-12-08).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Only signed-in exhibitors can manage projects (Priority: P1)

An exhibitor opens the dashboard, enters their email, receives a one-time code and signs in. From then on they can upload documents, delete projects, switch QR codes on or off, destroy or regenerate them, and read or clear analytics. Anyone else who reaches the system, through the public visitor link or by calling it directly, can do none of these. Only people on the operator's exhibitor list can obtain a code. Someone removed from the list loses access on their very next action.

**Why this priority**: Today any visitor who finds the system address can delete projects or wipe analytics. This is the core risk the feature exists to remove.

**Independent Test**: Without signing in, attempt every management action and confirm each is refused. Then sign in as a listed exhibitor and confirm each succeeds. Remove that exhibitor from the list and confirm their next action is refused.

**Acceptance Scenarios**:

1. **Given** a visitor who isn't signed in, **When** they attempt any management action (upload, convert, delete, QR change, list projects, read or clear analytics), **Then** the action is refused and nothing changes.
2. **Given** an email on the exhibitor list, **When** the exhibitor requests a code and enters it within 5 minutes, **Then** they are signed in for up to 12 hours and every management action succeeds.
3. **Given** an email not on the exhibitor list, **When** a code is requested for it, **Then** the response looks identical to a listed email's, no code is sent, and no code can ever sign that email in.
4. **Given** a signed-in exhibitor, **When** the operator removes their email from the list, **Then** their next management action is refused.
5. **Given** a one-time code, **When** it is entered wrongly 5 times, used once already, or more than 5 minutes old, **Then** it no longer signs anyone in.
6. **Given** a code was issued, **When** the system restarts before it is used, **Then** the code still works within its 5 minutes.

---

### User Story 2 - Visitors can only reach projects whose QR is live (Priority: P1)

A visitor scans a project's QR code and chats with it by voice or text, exactly as today. When the exhibitor deactivates or destroys that QR, the project becomes unreachable to visitors by every route. That includes asking without naming a project, which today searches all projects. Exhibitors who are signed in can still chat with any project, including one whose QR isn't live yet, so they can test it first.

**Why this priority**: The QR lifecycle is how exhibitors control what visitors see. A bypass makes deactivation meaningless.

**Independent Test**: Deactivate a project's QR, then try to reach its content as a visitor (naming the project, and naming no project) and confirm both are refused. Repeat signed in as an exhibitor and confirm both work.

**Acceptance Scenarios**:

1. **Given** a project with a live QR, **When** a visitor opens its link and asks a question, **Then** they get an answer as today, by text and by voice.
2. **Given** a project with an inactive or destroyed QR, **When** a visitor asks about it, **Then** they're told the project is offline and no project content is returned.
3. **Given** a visitor who isn't signed in, **When** they ask a question without naming a project, **Then** the request is refused.
4. **Given** a signed-in exhibitor, **When** they chat with a project whose QR is inactive, or with no project named, **Then** they get answers.

---

### User Story 3 - The dashboard stays smooth with sign-in (Priority: P2)

After signing in, the exhibitor uses the dashboard exactly as before. When their sign-in ends (12 hours, closed tab, or removal from the list), the next action takes them back to the sign-in screen with a clear message instead of failing silently. Visitors arriving from a QR link never see sign-in prompts or errors.

**Why this priority**: Protection must not degrade the exhibitor's workflow or the visitor's first impression.

**Independent Test**: Sign in and perform every dashboard action. Let the sign-in lapse and confirm the message and redirect. Open a visitor link in a fresh tab and confirm the chat works with no errors.

**Acceptance Scenarios**:

1. **Given** a signed-in exhibitor, **When** they use any dashboard feature, **Then** it behaves exactly as before this feature.
2. **Given** an exhibitor whose sign-in has ended, **When** they take any dashboard action, **Then** they return to the sign-in screen with "Your session has expired. Please sign in again."
3. **Given** a visitor opening a QR link, **When** the page loads and they chat, **Then** they see no sign-in prompt and no error, and the page makes no management requests.
4. **Given** a signed-in exhibitor, **When** they close the browser tab, **Then** reopening the dashboard requires signing in again.

---

### User Story 4 - Fair use for visitors (Priority: P2)

One visitor, or one script, can't flood the booth with questions, speech requests or sign-in code requests. Normal visitors, including many on the same venue Wi-Fi, are never slowed down. A visitor who asks too fast gets a friendly spoken reply asking them to wait a few seconds.

**Why this priority**: The booth laptop serves everyone from one GPU. One abusive client could make it unusable for the rest, or use up the email account's sending quota.

**Independent Test**: From one visitor session, send questions faster than the limit and confirm the friendly message appears after the limit. Confirm a second visitor on the same network is unaffected.

**Acceptance Scenarios**:

1. **Given** a visitor asking at a normal pace, **When** they chat for a whole visit, **Then** they never hit a limit.
2. **Given** a visitor sending more than 10 questions within one minute, **When** they send the next one, **Then** they see and hear "You're asking quickly. Give me a few seconds and try again." They can continue once the minute has passed.
3. **Given** 30 visitors on the same venue Wi-Fi each asking at a normal pace, **When** they chat at the same time, **Then** none of them is limited.
4. **Given** someone requesting sign-in codes repeatedly, **When** they exceed 3 requests for one email within 10 minutes, **Then** further requests are refused and no more emails are sent.

---

### User Story 6 - Ending a project ends every open visitor session (Priority: P2)

Visitors can keep a scanned project open on any device, from anywhere with internet. When the exhibitor deactivates the QR, destroys it, or deletes the project, every open visitor page stops within 30 seconds, even if the visitor isn't asking anything. Any speech stops, and the page shows the same "unavailable" screen a fresh scan would show. A visitor who switches back to a page left in the background sees the change straight away.

**Why this priority**: The exhibitor's control over a project has to reach visitors who are already connected, not only new scans. Otherwise a deactivated project stays usable on phones that are still open.

**Independent Test**: Open the same visitor link on a phone and a laptop. Deactivate the QR in the dashboard. Within 30 seconds both pages show the unavailable screen without any visitor action. Repeat with destroy and with delete.

**Acceptance Scenarios**:

1. **Given** visitors with the project open on several devices, **When** the exhibitor deactivates its QR, **Then** every open page shows the "unavailable" screen within 30 seconds, and any speech stops.
2. **Given** the same, **When** the exhibitor destroys the QR, **Then** every page shows the "ended" variant of that screen within 30 seconds.
3. **Given** the same, **When** the exhibitor deletes the project, **Then** every page shows the "not found" screen within 30 seconds.
4. **Given** a visitor's page is in the background (phone locked, or another tab), **When** they return to it after the project was ended, **Then** the screen updates as soon as the page is visible again.
5. **Given** the project is still live, **When** the page checks in, **Then** nothing changes for the visitor.

---

### User Story 5 - Bad input and bad uploads are rejected clearly (Priority: P3)

Oversized or malformed visitor input (very long questions, unknown voice names, huge audio clips) is rejected before it reaches the model or the speech services. An exhibitor uploading a file that isn't really a PDF, is broken, is too large or has more than 300 pages gets a clear reason instead of a silent failure later.

**Why this priority**: It protects the booth's resources and the project index, but it's less urgent than access control.

**Independent Test**: Send boundary-length questions and speech text, an unknown voice, an oversized audio clip, a renamed text file as a PDF, and a 301-page PDF, and confirm each is rejected with a clear reason while valid input is accepted.

**Acceptance Scenarios**:

1. **Given** a question longer than 1,000 characters, **When** it is sent, **Then** it is rejected and the model is not used.
2. **Given** a request to speak more than 1,000 characters, or with an unknown voice, **When** it is sent, **Then** it is rejected.
3. **Given** an audio clip larger than 10 MB, **When** it is sent for transcription, **Then** it is rejected.
4. **Given** a file renamed to `.pdf` that isn't a PDF, **When** an exhibitor uploads it, **Then** it is rejected with "not a valid PDF".
5. **Given** a PDF with more than 300 pages or larger than 50 MB, **When** an exhibitor uploads it, **Then** it is rejected with the reason.
6. **Given** a valid PDF, DOCX or TXT file within limits, **When** an exhibitor uploads or converts it, **Then** it is accepted as today.

### Edge Cases

- **Mixed-case email:** an exhibitor enters their email in a different case than the list, or with surrounding spaces. It's treated as the same email.
- **Lapse mid-upload:** a sign-in expires while an upload is in progress. The upload is refused, and the exhibitor is returned to sign-in with the expiry message.
- **Empty list:** the operator starts the system with an empty or malformed exhibitor list, or without the signing secret. The system refuses to start and names the missing or invalid setting.
- **Tampered credential:** a sign-in credential is edited, made with a different secret, or expired. Management actions refuse it without revealing which check failed. Chat treats the requester as a visitor.
- **No visitor session:** a visitor's browser sends no session identifier. The per-network ceiling still applies.
- **Spoofed address:** a request claims a different network address through a forwarding header without coming through the local tunnel. The claim is ignored.
- **Two codes:** two codes are requested for the same email. Each works on its own until used or expired.
- **QR deactivated mid-visit:** a visitor is mid-conversation when the QR is deactivated. An answer already streaming finishes. The page then switches to "unavailable" at its next check-in, and any later question gets the "offline" reply.
- **Missed check-in:** a visitor's network drops during a check-in. The page keeps its state and tries again at the next interval. A missed check-in never shows the "unavailable" screen on its own.
- **Reactivated after ending:** a QR is reactivated after visitors saw "unavailable". The visitor rescans or reloads to continue; pages don't resume on their own.
- **New endpoint:** a new management feature is added in a later change without protection. An automated check fails before it can ship.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST refuse to start when the exhibitor list or the signing secret is missing or invalid, naming the setting. A secret must be at least 32 characters; the list must contain at least one valid email.
- **FR-002**: The system MUST send sign-in codes only to emails on the exhibitor list. For emails not on the list it MUST return the same status and body, record a code of the same shape, and never send email while the request is being answered, so the response doesn't reveal whether the email is listed.
- **FR-003**: Sign-in codes MUST be single-use, expire 5 minutes after issue, be invalidated after 5 wrong attempts, survive a restart, and never be stored or logged in readable form.
- **FR-004**: A correct code MUST sign the exhibitor in for 12 hours.
- **FR-005**: Every management action MUST be refused unless the request comes from a signed-in exhibitor whose email is on the exhibitor list at the moment of the request. This covers upload, convert, delete, QR toggle, destroy and regenerate, listing projects, and reading and clearing analytics.
- **FR-006**: The public features MUST remain available without sign-in: project-existence check, chat, transcription, speech, visit tracking, sign-in itself, health and readiness.
- **FR-007**: An automated check MUST fail whenever any system endpoint is neither explicitly public nor protected.
- **FR-008**: Chat without a named project MUST require a signed-in exhibitor. Chat naming a project MUST require that project's QR to be live, unless the requester is a signed-in exhibitor.
- **FR-009**: The dashboard MUST keep the sign-in only for the browser tab's lifetime, use it for every management action, and return to sign-in with an expiry message whenever it is refused.
- **FR-010**: The visitor page MUST make no management requests and show no sign-in prompts.
- **FR-011**: Public features MUST be limited per visitor session and per network address, with configurable defaults:
  - chat: 10 per minute per session, 120 per minute per address
  - transcription: 10 per minute per session, 120 per minute per address
  - speech: 60 per minute per session, 600 per minute per address
  - visit tracking: 10 per minute per session, 300 per minute per address
  - project-existence check: 60 per minute per address
  - code requests: 3 per 10 minutes per email, 10 per hour per address
  - code checks: 30 per 10 minutes per address
- **FR-012**: A limited request MUST tell the client when to retry. In chat, the visitor MUST see and hear a friendly message rather than an error.
- **FR-013**: The visitor's network address MUST be taken from the local tunnel's forwarding information only. The same information from any other source MUST be ignored.
- **FR-014**: The system MUST reject, before any processing:
  - questions longer than 1,000 characters, or empty after trimming
  - speech text longer than 1,000 characters
  - unknown voices
  - audio over 10 MB, or empty
  - malformed session identifiers in request bodies (a malformed session identifier sent alongside a request only loses the per-session limit; the per-address limit still applies)
- **FR-015**: The system MUST reject these uploads with a clear reason:
  - not a genuine PDF
  - unreadable
  - over 300 pages
  - over the configurable size limit (default 50 MB)
  - for conversion: a DOCX without a document body, or a TXT that isn't valid UTF-8
- **FR-016**: Secrets, sign-in codes and sign-in credentials MUST never appear in logs or error messages.
- **FR-017**: The previous in-memory sign-in code handling MUST be removed, so only one sign-in implementation exists.
- **FR-018**: An open visitor page MUST learn its project's current QR state at least every 30 seconds, and immediately when the page becomes visible again. When the state is no longer live (inactive, destroyed or deleted), the page MUST stop speech, stop checking in, and show the same screen a fresh scan would show. A failed check-in MUST NOT end the session.

### Key Entities

- **Exhibitor**: a person allowed to manage projects, identified by email. The operator's configured list is the only source of truth for who is an exhibitor. Every exhibitor manages every project.
- **Sign-in code**: a short-lived, single-use code sent by email. It records the email it was issued for, an unreadable form of the code, when it expires, and how many wrong attempts have been made.
- **Sign-in credential**: proof of a successful sign-in, valid for 12 hours, naming the exhibitor's email. It's held by the dashboard for the tab's lifetime.
- **Visitor session**: an anonymous identifier the visitor page creates per visit. It's used to count requests for fair use and already exists for visit tracking.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Without sign-in, none of the management actions succeeds when tried from outside the dashboard: 0 of 10.
- **SC-002**: Every system endpoint is classified as public or protected, and the automated check enforces it on every future change.
- **SC-003**: An exhibitor removed from the list is refused on their first action after removal.
- **SC-004**: A visitor can't retrieve any content from a project whose QR is inactive or destroyed: 0 successful attempts across all public features.
- **SC-005**: The visitor journey (scan, ask by voice, hear the answer) takes the same number of steps as before, and the first words of an answer appear no later than before (within 50 ms).
- **SC-006**: A flood of 200 questions from one visitor session is cut off after 10 within a minute, while 30 normal visitors sharing one network see no refusals.
- **SC-007**: Every rejected upload tells the exhibitor the reason in one sentence, and no rejected file reaches the project index.
- **SC-008**: After an exhibitor deactivates, destroys or deletes a project, 100% of its open visitor pages that are in the foreground show the unavailable screen within 30 seconds, and pages in the background show it as soon as they become visible again.

## Assumptions

- **Single team:** all exhibitors manage all projects, with no per-project ownership or roles.
- **One laptop:** the system runs as a single process on one laptop. Usage counters and code-request counters reset on restart, which is acceptable.
- **Tunnel:** the visitor tunnel runs on the same laptop and forwards the visitor's network address. The tunnel product still has to be confirmed during implementation.
- **No new outbound connections:** the operator sets the exhibitor email list in local configuration. The signing secret is generated automatically on first setup if absent.
- **Upload limit:** stays at today's 50 MB rather than the design's 25 MB, so no upload that works today starts failing.
- **Visitor session id:** the existing visit-tracking session identifier is reused for fair-use counting.
- **Live session end:** it reuses the page's existing 30-second visit check-in, so it adds no new kind of connection. Clearing analytics doesn't end visitor sessions; only QR or project changes do.
- **Added scope:** User Story 6 was added on 2026-12-08 at the user's request, after the spec was first approved.
- **Out of scope:**
  - multi-device sign-out and refresh of sign-ins
  - CAPTCHA
  - multi-machine deployments
  - HTTPS (provided by the tunnel)
  - moving QR states and analytics storage (later PRs)
  - changes to the sign-in email's wording
