# Quickstart: validating Lumira's RAG Agent

Run from `backend/` on the reference laptop. Record every number in
`specs/004-rag-agent/verification.md`, before and after each story (FR-029).

## Prerequisites

- `.venv` active, `pip install -r requirements-dev.txt`
- Ollama running with `qwen3.5:4b` (`python start.py` starts it with `OLLAMA_NUM_PARALLEL=4`)
- The five PDFs in `backend/Dataset/`
- Embedding model cached in `data/models/fastembed` (done by `start.py`)

## Every story

```powershell
ruff check .
ruff format --check .
pytest -q
```

All pass, with no test skipped that passed before (SC-010).

## Baseline (before US-001)

```powershell
python stress_test.py
python stress_test.py --crowd
```

Expect about 112/120 covered right, 16/79 uncovered answered, crowd median ≈ 16 s.

## US-001: index

1. Start Lumira on a copy of `data/` from before this feature. The log shows each of the five PDFs
   indexed once; `chroma_db/` and `Dataset/` are unchanged (compare file hashes).
2. Restart: no PDF is re-indexed (hashes unchanged).
3. Dashboard: upload a text PDF → "Processing…" then ready; ask a question it answers.
4. Upload a scanned/blank PDF → listed as "Couldn't read this PDF: no readable text".
5. Delete a PDF → `SELECT count(*) FROM passages WHERE project='<name>'` is 0.
6. Kill the process during indexing a large PDF; restart → no `building` rows, previous version
   still answers.

## US-002: search

```powershell
python search_test.py
```

Expect recall@4 ≥ 95%, recall@8 ≈ 100%, MRR@8 recorded, median search < 50 ms, 0 cross-project
passages.
Reranker: only with the user's go-ahead for the ~80 MB download, run
`$env:RAG_RERANKER="on"; python search_test.py`, and keep it only for ≥ +3 points.

## US-003: agent

```powershell
python stress_test.py
```

Expect ≥ 110/120 covered right, ≤ 7/79 uncovered answered, 0 answers without pages, and a checked
answer ready (time to the `SOURCES_METADATA:` trailer) in ≤ 1.5 s median.
In the browser (visitor link): a covered question shows "p. N" under the answer and the page is not
spoken; an uncovered one gets a redirect with no pages; stop Ollama and ask → polite line, no error
text.

## US-004: crowd

```powershell
python stress_test.py --crowd
```

Expect median wait < 5 s with ten visitors. Tap each suggested question → answer in < 0.5 s.
Set `RAG_MAX_WAITING=1`, fire five questions at once → the extra visitors get the busy line.
If GPU memory runs out with four parallel answers, set `RAG_PARALLEL=3` and re-measure.

## US-005: traces

1. Ask three uncovered questions on one project.
2. Dashboard → the project's "Couldn't answer" list shows them with counts.
3. `GET /api/analytics/<project>/traces` shows steps, times and pages; no session id or IP in
   any row (`SELECT * FROM traces`).
4. Clear analytics → `traces` is empty.
