# PRD: Lumira's RAG agent

Status: approved 2026-12-12; spec at `specs/004-rag-agent/spec.md`. Builds on `feat/living-orb` and on the design approved
on 2026-12-08 (`docs/superpowers/specs/2026-12-08-production-rag-design.md`).

## 1. Introduction

Lumira answers well today, but its foundations are not production grade:

- The search index (Chroma + LangChain) is a leftover. It finds the right passage in its first four
  results 79% of the time, and importing it crashes on a Windows console that can't print an emoji.
- The model copies out its evidence word by word, which is slow and can't be traced to a page.
- Nobody can see why an answer came out the way it did, or what visitors asked that it couldn't answer.
- With 10 people asking at once, the usual wait is 16 seconds.

This replaces the foundations with a small agent Lumira owns outright, keeping the voice, the orb,
the personality and every existing test.

## 2. What was measured first

On the five real PDFs, 120 questions they answer and 79 they don't. A method is in only if it helped.

| Method | Result | Decision |
|---|---|---|
| Section-aware passages + keyword and meaning search + project routing | Right passage in the top 4: 79% → 96%; top 8: 100%. 8 ms | **In** |
| Pointing at numbered lines instead of copying quotes | Answered something it shouldn't: 16 → 7 of 79. Right answers 110 of 120 (was 112). Answer plus check about 1.3 s | **In** |
| Checking an answer against its cited lines only | 0.5 s (was about 1 s) | **In** |
| Parent-child passages | No better (95%), four times slower | Out |
| Reranking with the answer model | 95%, but 917 ms | Out |
| Reranking with a small dedicated model (80 MB) | Not measured: needs a download | Test, keep only if it helps |
| GraphRAG | Not measured: one short PDF per project has no graph worth building | Out |

The two fewer right answers (112 → 110) are within run-to-run variation, and several "misses" were
correct on reading. Section 8 holds the bar.

## 3. How the agent works

    question
      → route        small talk, trick, off-topic, follow-up, question
      → remember     the last three exchanges; a verified answer to the same question
      → gather       the whole PDF if it fits; otherwise hybrid search for the best passages
      → answer       the model names the lines that answer it, then replies
      → prove        code: every number and name is in the PDF
      → check        the model looks for a claim its own lines don't support
      → retry once   if it refused while pointing at real lines
      → reply, or a polite redirect

Every step is recorded with its time, so any answer can be explained afterwards.

## 4. User stories (one PR each, in this order)

### US-001: An index Lumira owns
**Description:** As the exhibitor, I want an uploaded PDF to be searchable reliably and at once.

**Files:** new `backend/rag/{__init__,parse,store,index}.py`, `db/migrations/versions/0003_*.py`,
`db/models.py`; `routes/files.py` (upload, convert, delete); `main.py` (index anything new at
startup); `requirements.txt`; delete `ingest.py` and `Utils/`.

**Acceptance Criteria:**
- [ ] PDFs are split by section into numbered lines that know their page
- [ ] One SQLite database holds passages, keyword index (FTS5) and vectors
- [ ] Uploading again replaces, never duplicates; deleting removes everything
- [ ] A half-finished index is never visible
- [ ] A PDF with no readable text is refused with a clear reason
- [ ] LangChain and Chroma are gone; the existing PDFs are indexed at first start
- [ ] Tests and ruff pass

### US-002: Hybrid search
**Files:** new `backend/rag/search.py`, `backend/search_test.py`.

**Acceptance Criteria:**
- [ ] Keyword and meaning searches are combined with reciprocal rank fusion
- [ ] A question that names a project searches that project
- [ ] Right passage in the top 4 at least 95% of the time, in under 50 ms
- [ ] The 80 MB reranker is measured; it stays only if it adds at least 3 points
- [ ] Tests and ruff pass

### US-003: The agent
**Files:** new `backend/rag/agent.py`; `services/answers.py`; `bot.py` becomes a thin doorway.

**Acceptance Criteria:**
- [ ] The steps in section 3, each a small function with its own tests
- [ ] Every answer knows the PDF page it came from
- [ ] If any check breaks, the visitor gets a polite line, never an unchecked answer
- [ ] Section 8 is met
- [ ] Tests and ruff pass

### US-004: Ready for a crowd
**Files:** new `backend/rag/cache.py`; `core/preflight.py`; `services/personality.py`.

**Acceptance Criteria:**
- [ ] The tappable questions are answered ahead of time, so they come back at once
- [ ] A verified answer is reused for the same question until the PDF changes
- [ ] Ollama answers four people at a time
- [ ] When too many are waiting, Lumira says so kindly instead of hanging
- [ ] 10 people at once: usual wait under 5 s (now 16 s)
- [ ] Tests and ruff pass

### US-005: See what it's doing
**Files:** new `backend/rag/trace.py`, `db/migrations/versions/0004_*.py`, `routes/analytics_routes.py`,
`frontend/src/components/Dashboard.jsx`.

**Acceptance Criteria:**
- [ ] Each answer records its steps, times, PDF pages and why it was refused
- [ ] The dashboard lists the questions Lumira couldn't answer, so the PDF can be improved
- [ ] Nothing recorded says who the visitor was; it stays on the laptop and clears with analytics
- [ ] Tests and ruff pass; verified in the browser

## 5. Functional requirements

- FR-1: Project content must stay on the laptop.
- FR-2: The agent must never show an answer that hasn't passed both checks.
- FR-3: There must be at most one retry, so a question can never loop.
- FR-4: Search must never return another project's passages to a visitor.
- FR-5: Every step must have a time limit and a polite fallback.
- FR-6: Printed QR links and the visitor screen must work unchanged.

## 6. Non-goals

- GraphRAG, cloud models, reading scanned pictures, answers from the internet.
- Changing the voice, the orb or Lumira's lines.

## 7. Risks

- Moving the index touches upload and delete. The PDFs themselves are never moved or changed, and
  the old index folder is left in place until you say to remove it.
- A small model can still be wrong. The stress test is how we know how often.

## 8. Success metrics

| | Now | Target |
|---|---|---|
| Right passage in the top 4 | 79% | at least 95% |
| Covered questions answered right | 112 of 120 | at least 110 of 120 |
| Uncovered questions answered anyway | 16 of 79 | at most 7 of 79 |
| Answer ready to say | about 2 s | about 1.3 s |
| Usual wait, 10 people at once | 16 s | under 5 s |
