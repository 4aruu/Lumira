# Feature Specification: Lumira's RAG Agent

**Feature Branch**: `feat/rag-agent`

**Created**: 2026-12-12

**Status**: Draft

**Input**: User description: "Lumira's RAG agent, seeded from the approved PRD at tasks/prd-rag-agent.md (approved 2026-12-12). Replace the Chroma+LangChain foundations with an agent Lumira owns: section-aware SQLite index (FTS5 + vectors), hybrid search with RRF and project routing, a route/remember/gather/answer/prove/check/retry agent with page citations, crowd readiness (precomputed and cached verified answers, 4 concurrent Ollama calls, kind queue-full message), and per-answer traces with an unanswered-questions dashboard. Keep voice, orb, personality, QR links and all existing tests unchanged. Success metrics per PRD section 8. Branch name: feat/rag-agent."

Source PRD: [tasks/prd-rag-agent.md](../../tasks/prd-rag-agent.md) (approved 2026-12-12). Builds on `feat/living-orb` and the design approved on 2026-12-08 (`docs/superpowers/specs/2026-12-08-production-rag-design.md`).

**Terms used here**

- **Project PDF:** the document an exhibitor uploads for one project. Lumira answers visitors only from it.
- **Passage:** a piece of a project PDF, kept with its section and the page each of its lines is on.
- **Search:** finding the passages of one project PDF that best answer a question.
- **Agent:** the steps Lumira takes from a visitor's question to a reply (PRD section 3).
- **Checked answer:** an answer that passed both the code check (every number and name is in the PDF) and the model check (no claim its cited lines don't support).
- **Redirect:** the polite reply a visitor gets when Lumira won't answer, such as "I don't have that in my notes, but I can tell you about…".
- **Trace:** the record of one answer: its steps, how long each took, the pages it used and, if it was refused, why.
- **Stress question set:** the fixed set of 120 questions the five project PDFs answer and 79 they don't, used to measure Lumira before and after.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - An uploaded PDF is searchable at once and reliably (Priority: P1)

An exhibitor uploads a project PDF from the dashboard. A moment later, visitors can ask about it. If the exhibitor uploads a new version, visitors get answers from the new version only. If they delete it, nothing of it remains. Today's PDFs keep working the first time the new Lumira starts, without the exhibitor doing anything.

**Why this priority**: Every other story searches what this story stores. The old index also crashes on some Windows consoles and can't tell which page a passage came from.

**Independent Test**: Upload a PDF, ask a question it answers, and check the reply cites the right page. Delete it and upload a changed version and check the old wording never comes back. Delete it and check no passage of it can be found. Upload a PDF with no readable text and check it is refused with a reason.

**Acceptance Scenarios**:

1. **Given** an exhibitor uploads a PDF with readable text, **When** the upload finishes, **Then** its passages are searchable, each knowing its section and page.
2. **Given** a PDF is already uploaded, **When** the exhibitor deletes it and uploads a new version, **Then** only the new version's passages exist, with no duplicates.
3. **Given** an upload is still being processed, **When** a visitor asks a question, **Then** they get answers from the previous complete version, or a redirect if there is none, and never from a half-processed one.
4. **Given** a PDF with no readable text (for example, a scan), **When** the exhibitor uploads it, **Then** it is refused with a message saying why.
5. **Given** an exhibitor deletes a PDF, **When** the deletion finishes, **Then** no passage, cached answer or index entry from it remains.
6. **Given** a laptop with PDFs from before this feature, **When** Lumira first starts, **Then** every existing PDF is indexed, and the old index folder is left untouched.

---

### User Story 2 - Search finds the right passage (Priority: P1)

A visitor asks, "How much power does it use?" Lumira finds the passage that answers it, even when the visitor's words differ from the PDF's ("power" versus "energy consumption"), and even when the exact term only appears once. When a question names another project at the booth, Lumira looks in that project.

**Why this priority**: An answer can only be as good as the passage it is written from. Today the right passage is among the first four only 79% of the time.

**Independent Test**: Run the stress question set's answerable questions through search alone. Check that the right passage is among the first four for at least 95% of them, that each search takes under 50 ms, and that no result ever comes from a project other than the one searched.

**Acceptance Scenarios**:

1. **Given** a question that uses the PDF's exact words, **When** Lumira searches, **Then** the passage with those words is among the first results.
2. **Given** a question that uses different words with the same meaning, **When** Lumira searches, **Then** the passage with that meaning is among the first results.
3. **Given** a visitor on project A's page asks about project B by name, **When** both projects are at the same booth, **Then** Lumira searches project B.
4. **Given** any search for a visitor, **When** results are returned, **Then** none come from a project the visitor can't access.

---

### User Story 3 - Every answer is checked and knows its page (Priority: P1)

A visitor asks a question. Lumira gathers the passages, writes an answer while naming the lines it relied on, then checks it: every number and name must appear in the PDF, and no claim may go beyond the lines it named. Only then does the visitor see and hear it. If any check fails, the visitor gets a polite redirect, never an unchecked answer. The voice, the orb and Lumira's lively manner are exactly as today.

**Why this priority**: "Answers only from the PDF" is Lumira's core promise (constitution, principle I). Today 16 of 79 questions the PDFs don't answer get an answer anyway.

**Independent Test**: Run the full stress question set. Check that at least 110 of 120 answerable questions are answered right, that at most 7 of 79 unanswerable ones get an answer, that every shown answer names the page it came from, and that a checked answer is ready in at most 1.5 seconds at the median.

**Acceptance Scenarios**:

1. **Given** a question the PDF answers, **When** Lumira replies, **Then** the reply is a checked answer, shown with the page it came from, and the page is not spoken.
2. **Given** a question the PDF doesn't answer, **When** Lumira replies, **Then** it gives a redirect.
3. **Given** an answer containing a number or name not in the PDF, **When** it is checked, **Then** the visitor gets a redirect instead.
4. **Given** the model refused while naming lines that exist in the PDF, **When** this happens, **Then** Lumira retries once, and never more than once.
5. **Given** any step fails or runs out of time, **When** this happens, **Then** the visitor gets a polite line, never an error and never an unchecked answer.
6. **Given** small talk, a trick question, gibberish or a follow-up such as "tell me more", **When** the visitor says it, **Then** Lumira handles it as well as today, remembering the last three exchanges.
7. **Given** the whole project PDF is short enough to read at once, **When** a question is asked, **Then** Lumira answers from the whole PDF rather than from search results.

---

### User Story 4 - Ten visitors at once still get quick answers (Priority: P2)

A school group arrives and ten visitors scan the QR code and ask at the same time. Each gets an answer quickly. Visitors tapping a suggested question get the answer at once. If too many are waiting, Lumira tells the newest visitor kindly that it's busy, instead of leaving them staring at a spinning orb.

**Why this priority**: Booths have rushes. Today the usual wait with ten people asking at once is 16 seconds, and visitors leave. It ranks below the first three because it speeds up answers that must first be right.

**Independent Test**: Run the crowd measurement with ten simultaneous visitors and check the usual (median) wait is under 5 seconds. Tap each suggested question and check its answer comes back at once. Overload Lumira and check the busy message appears.

**Acceptance Scenarios**:

1. **Given** the suggested questions on the visitor screen, **When** Lumira starts or a PDF changes, **Then** their checked answers are prepared ahead of time, and a visitor tapping one gets it at once.
2. **Given** a question was already answered and checked, **When** any visitor asks the same question again, **Then** the same checked answer is given at once, until the PDF changes.
3. **Given** a PDF is replaced or deleted, **When** a visitor asks a question answered before, **Then** no answer from the old version is reused.
4. **Given** several visitors ask at once, **When** Lumira answers, **Then** up to four are answered at the same time.
5. **Given** more visitors are waiting than Lumira can answer in reasonable time, **When** another asks, **Then** they get a kind busy message instead of waiting without end.

---

### User Story 5 - The exhibitor sees what Lumira couldn't answer (Priority: P3)

After a day at the booth, the exhibitor opens the dashboard and sees the questions Lumira couldn't answer, for each project. They add the missing facts to the PDF and upload it again. If a visitor reports a strange answer, the exhibitor can see how that answer was made: which steps ran, how long each took and which pages it used.

**Why this priority**: It doesn't change what a visitor gets today, but it is how the PDFs, and so the answers, get better over time.

**Independent Test**: Ask questions a PDF doesn't cover, then open the dashboard and check they are listed under that project. Check a trace exists for each answer, with its steps, times and pages, and contains nothing that identifies the visitor. Clear analytics and check traces are gone.

**Acceptance Scenarios**:

1. **Given** Lumira answered or refused a question, **When** it finishes, **Then** a trace records the steps, their times, the pages used and, if refused, why.
2. **Given** visitors asked questions Lumira couldn't answer, **When** the exhibitor opens the dashboard, **Then** those questions are listed for each project.
3. **Given** a trace, **When** anyone reads it, **Then** nothing in it says who the visitor was.
4. **Given** the exhibitor clears analytics, **When** it finishes, **Then** all traces are gone too.

---

### Edge Cases

- **Empty or tiny PDF:** a PDF with readable text but too little to answer anything is accepted. Unanswerable questions get a redirect.
- **Very large PDF:** Lumira searches it instead of reading it whole. Indexing may take longer, but visitors never see a half-finished index.
- **Upload interrupted or crashes mid-index:** the previous complete version stays in use, and the half-finished one is discarded at the next start.
- **Two uploads of the same PDF at once:** the last to finish wins, and there are never duplicate passages.
- **Same question, different wording:** only the same question (after ignoring case, spacing and punctuation) reuses a cached answer. Different wording gets a fresh, checked answer.
- **Follow-ups:** "tell me more" is never answered from the cache, because its meaning depends on the conversation.
- **Answer model not running:** visitors get the polite line, and the trace records why.
- **Question names two projects:** Lumira searches the project the visitor is on, plus the named one, and never a project they can't access.
- **Project ended (QR destroyed):** no search, cached answer or prepared answer of it is given to anyone.
- **Old visitor pages and printed QR links:** they keep working without change.
- **Checks disagree with each other:** if either check fails, the answer is not shown.

## Requirements *(mandatory)*

### Functional Requirements

**Index (Story 1)**

- **FR-001**: Lumira MUST split each project PDF into passages by section, keeping for every line the page it is on.
- **FR-002**: Lumira MUST keep all passages, and what is needed to search them by keyword and by meaning, in its one local database.
- **FR-003**: A new version of a PDF (deleted and uploaded again, converted again, or changed on disk) MUST replace its passages; it MUST never leave duplicates or a mix of old and new.
- **FR-004**: A partly processed PDF MUST never be searchable. Visitors MUST get the previous complete version, or a redirect if there is none.
- **FR-005**: A PDF with no readable text MUST be refused with a message saying why.
- **FR-006**: Deleting a PDF MUST remove its passages, search entries, cached answers and prepared answers.
- **FR-007**: On first start, Lumira MUST index every existing PDF that isn't indexed yet. It MUST NOT move, change or delete the PDFs or the old index folder.
- **FR-008**: The previous search component and the libraries only it needs MUST be removed.

**Search (Story 2)**

- **FR-009**: Search MUST combine keyword matching and meaning matching into one ranking.
- **FR-010**: A question that names another project at the same booth MUST also search that project.
- **FR-011**: Search MUST never return to a visitor passages of a project they can't access, or of a project whose QR is not live. Signed-in exhibitors may test any of their projects, as today.
- **FR-012**: An optional reranking step MUST be measured on the stress question set and kept only if it raises "right passage in the first four" by at least 3 points.

**Agent (Story 3)**

- **FR-013**: The agent MUST take these steps for each question: decide what kind of message it is (small talk, trick, off-topic, follow-up or question); recall the last three exchanges and any checked answer to the same question; gather the whole PDF if it fits, or else the best passages; write the answer while naming the lines it relies on; check in code that every number and name is in the PDF; check with the model that no claim goes beyond its named lines; retry at most once; reply or redirect.
- **FR-014**: The agent MUST NOT show or speak an answer that hasn't passed both checks.
- **FR-015**: There MUST be at most one retry per question, so a question can never loop.
- **FR-016**: Every step MUST have a time limit. When one is reached or a step fails, the visitor MUST get a polite line.
- **FR-017**: Every checked answer MUST carry the page or pages it came from. Pages MUST be shown and MUST NOT be spoken.
- **FR-018**: When no passage is relevant enough, Lumira MUST redirect without asking the answer model.
- **FR-019**: The voice, the orb, Lumira's lines, small-talk and gibberish handling, and per-visitor memory MUST behave as today.

**Crowd (Story 4)**

- **FR-020**: Checked answers to each project's suggested questions MUST be prepared when Lumira starts and whenever that project's PDF changes.
- **FR-021**: A checked answer MUST be reused for the same question in the same project until that project's PDF changes. Follow-ups MUST never be reused.
- **FR-022**: Lumira MUST answer up to four visitors at the same time.
- **FR-023**: When too many visitors are waiting to be answered in reasonable time, Lumira MUST give new askers a kind busy message instead of making them wait without end.

**Traces (Story 5)**

- **FR-024**: Each answer or refusal MUST record a trace: its steps, the time each took, the pages used and, if refused, the reason.
- **FR-025**: The dashboard MUST list, for each project, the questions Lumira couldn't answer.
- **FR-026**: Traces MUST NOT contain anything that identifies the visitor. They MUST stay on the laptop and MUST be removed when analytics are cleared.

**Throughout**

- **FR-027**: Project content MUST stay on the laptop.
- **FR-028**: Printed QR links, the visitor screen and every existing test MUST work unchanged.
- **FR-029**: The stress question set MUST be run before and after each story, and its results recorded.

### Key Entities

- **Project PDF**: the exhibitor's uploaded document; has a version that changes on each upload.
- **Passage**: a section of a project PDF; has numbered lines, each with its page.
- **Search entry**: what lets a passage be found by keyword and by meaning; belongs to one passage.
- **Checked answer**: an answer with its pages; belongs to one project and one PDF version; may be cached or prepared ahead.
- **Trace**: the record of one answer or refusal; has steps with times, pages and a refusal reason; holds the question text but nothing identifying the visitor.
- **Unanswered question**: a question Lumira refused, listed per project on the dashboard; derived from traces.

## Success Criteria *(mandatory)*

### Measurable Outcomes

Measured on the stress question set over the five real project PDFs, on the reference laptop.

- **SC-001**: The right passage is among the first four search results for at least 95% of answerable questions (now 79%).
- **SC-002**: Search takes under 50 ms per question.
- **SC-003**: At least 110 of 120 answerable questions are answered right (now 112; the bar allows run-to-run variation).
- **SC-004**: At most 7 of 79 unanswerable questions get an answer (now 16).
- **SC-005**: A checked answer, with its pages, is ready in at most 1.5 seconds at the median (now about 2 seconds; the PRD measured about 1.3 s).
- **SC-006**: With ten visitors asking at once, the usual (median) wait is under 5 seconds (now 16).
- **SC-007**: A tapped suggested question is answered in under 0.5 seconds.
- **SC-008**: 100% of shown answers name the page they came from, and 0 unchecked answers are shown.
- **SC-009**: 0 passages from another project are ever returned to a visitor.
- **SC-010**: Every existing test passes, and printed QR links open the right project.

## Assumptions

- **Approved PRD:** the methods in and out, the five stories and their order, and the targets come from the PRD's measurements (PRD section 2) and were approved on 2026-12-12. Each story is one PR.
- **Replaced components:** the previous search component is Chroma with LangChain, plus `ingest.py` and `Utils/`. The new index uses the local database Lumira already has (SQLite, with its keyword search), as the 2026-12-08 design decided.
- **Meaning search:** it keeps using the embedding model already on the laptop (`BAAI/bge-small-en-v1.5`), so no new download is needed for it.
- **Reranker download:** the optional 80 MB reranker needs a one-time download. It is fetched only with the user's go-ahead, and nothing is sent at answer time. If it isn't fetched, FR-012 is recorded as not measured and the reranker stays out.
- **Relevance gate:** constitution principle I requires redirecting without the model when nothing is relevant enough (FR-018). The threshold is set from the stress question set.
- **"Same question":** two questions are the same when they match after ignoring case, spacing and punctuation. Matching by meaning is out of scope.
- **Concurrency:** four answers at a time is what the reference laptop's 8 GB GPU allows with the chosen model; the busy threshold is set in the plan from the crowd measurement.
- **Trace contents:** the question text is kept, because the dashboard must show unanswered questions. Session ids, IP addresses and anything else that identifies a visitor are not.
- **Old index folder:** left in place until the user says to remove it (PRD risk 1).
- **Out of scope:** GraphRAG, cloud models, reading scanned pictures, answers from the internet, parent-child passages, and changing the voice, the orb or Lumira's lines.
