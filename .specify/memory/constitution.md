<!--
Sync Impact Report
- Version change: (template) → 1.0.0 (initial ratification)
- Principles added: I. Grounded Answers Only; II. Local-First Privacy; III. Plan Before Code;
  IV. One Task per PR; V. Test-First, Measured Quality; VI. Thin HTTP, Isolated Services;
  VII. Preserve Product Qualities
- Sections added: Technical Constraints; Development Workflow; Governance
- Removed sections: none
- Deferred TODOs: none
-->

# Lumira Constitution

## Core Principles

### I. Grounded Answers Only (NON-NEGOTIABLE)

- Every factual answer MUST come from retrieved project material. Each answer MUST carry
  page-level citations derived from the chunks that support it.
- If the best retrieval score falls below the configured relevance gate, Lumira MUST NOT call
  the LLM. It MUST say the topic isn't covered and suggest related topics instead.
- Answers MUST NOT introduce names, terms, numbers or features absent from the material.
  Unsupported sentences MUST be detected and logged with a grounding score.

Rationale: "answers only from the project material" is the product's core promise. It must be
enforced by code and measured, not left to prompt wording.

### II. Local-First Privacy

- Project documents, embeddings, retrieval and LLM inference MUST run on the exhibitor's
  device. No third-party AI or vector service may receive project content.
- Any new outbound network dependency MUST be named in the feature's PRD, with what data it
  sends, and approved before it is built.
- The known exceptions are edge-tts (spoken answer text) and the visitor tunnel. They are
  documented, and replacing them is tracked separately.

Rationale: the project runs locally for privacy and cost (decided 2026-12-08).

### III. Plan Before Code

- Every new feature MUST start with a PRD (`prd` skill, `tasks/prd-<feature>.md`) with user
  stories and verifiable acceptance criteria. The flow is then `/speckit-specify` →
  `/speckit-plan` → `/speckit-tasks`, each approved before `/speckit-implement`.
- Infrastructure or refactor work without user-facing behaviour MAY skip the PRD. It MUST
  still have an approved plan.
- Before any edit, the exact files, schemas and callers involved MUST be read. Paths and
  signatures MUST NOT be guessed.

Rationale: decisions made up front are cheaper than rework, and reviewers need something
concrete to approve.

### IV. One Task per PR

- Each PR delivers exactly one isolated task or feature phase. It MUST pass tests and lint on
  its own.
- Tests and `ruff` MUST run after every change. The main branch MUST never be left broken.
- Unrelated working-tree changes MUST NOT be staged. Files are staged by explicit path.

Rationale: small, green PRs are reviewable and reversible.

### V. Test-First, Measured Quality

- Logic changes follow TDD: write a failing test, implement, then pass.
- Retrieval quality (recall@4, MRR, refusal precision/recall) MUST be measured by the
  golden-question eval, which runs in CI. A change that lowers these below the recorded
  baseline MUST NOT merge without an explicit, documented decision.
- Answer quality (grounding score, unsupported-sentence rate, latency) MUST be re-measured
  whenever the model, prompts or retrieval change.

Rationale: tuning without measurement is guesswork, and this project has already paid for that.

### VI. Thin HTTP, Isolated Services

- Route handlers MUST only parse and validate input and shape output. Business logic lives in
  service modules (`rag/`, `ingest/`, `services/`).
- Configuration MUST come from validated environment variables (`core.config.Settings`).
  Missing or invalid values fail startup with a message naming the variable.
- External input MUST be validated explicitly. Silent fallbacks are forbidden. Secrets MUST
  never be logged or returned.
- Logging MUST be structured and carry a request id. New code MUST NOT use `print`.

Rationale: clear boundaries keep the code testable and failures diagnosable.

### VII. Preserve Product Qualities

- These MUST NOT regress: the QR lifecycle (inactive/active/destroyed, enforced on every chat
  request), voice in and out, spoken-length answers in the five answer styles, small-talk and
  gibberish handling, per-visitor memory, and the exhibitor dashboard and analytics.
- Printed QR links (`?project=<filename>`) MUST keep working.
- Booth latency target: first token ≤ 2.5 s p50 in `normal` mode on the reference laptop.
- Citations are displayed and MUST NOT be spoken by TTS.

Rationale: the rebuild exists to make the product trustworthy, not to change how it feels.

## Technical Constraints

- Reference machine: Windows 11, RTX 4060 Laptop (8 GB VRAM), 24 GB RAM, Python 3.13.
- Stack: FastAPI, SQLite (WAL, FTS5) via SQLAlchemy 2 + Alembic, FastEmbed (embeddings +
  cross-encoder rerank), Ollama (7–8B instruct model chosen by eval), faster-whisper,
  edge-tts, React/Vite frontend.
- All dependencies are pinned with `==`. `requirements.txt` is UTF-8.
- Runtime data lives under `backend/data/` and is never committed.
- Admin endpoints require an allowlisted exhibitor's JWT. Public endpoints are rate-limited.

## Development Workflow

1. **PRD** (`prd` skill) → user approves stories and acceptance criteria.
2. **`/speckit-specify`** seeded with the PRD → optional `/speckit-clarify` → approve the spec.
3. **`/speckit-plan`** → optional `/speckit-checklist` → approve the plan.
4. **`/speckit-tasks`** → `/speckit-analyze` for consistency → approve the tasks.
5. **`/speckit-implement`** on a feature branch, one PR per feature, with tests and lint green
   at every task. Then `/speckit-converge` until it reports converged.
6. **Review**: a whole-branch code review before the PR is opened. Pushing and opening PRs
   need the user's explicit go-ahead.
7. **After merge**: 2–3 concise suggestions for what to tackle next, with downstream effects
   flagged.

## Governance

- This constitution supersedes conflicting practices in this repository. The user's global
  instructions (`~/.claude/CLAUDE.md`) take precedence where they are stricter.
- Every PRD, spec, plan and PR review MUST check compliance with these principles. A deviation
  MUST be justified in the plan's complexity or exceptions section and approved by the user.
- Amendments are proposed as a diff to this file with rationale, approved by the user, and
  versioned semantically. MAJOR: a principle is removed or redefined. MINOR: a principle or
  section is added or materially expanded. PATCH: clarifications only.

**Version**: 1.0.0 | **Ratified**: 2026-12-08 | **Last Amended**: 2026-12-08
