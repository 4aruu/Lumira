# HTTP contract changes: Lumira's RAG Agent

Every route not listed keeps its path, request and response exactly (FR-028).
`tests/test_route_table.py` is updated for the two new routes only.

## POST /api/chat — response body gains a trailer (US-003)

Request unchanged. Response stays `text/plain`, streamed as today. After a **checked answer**, the
stream ends with one extra line:

```text
<reply text, possibly in several pieces>
SOURCES_METADATA:{"project":"GUARDdataset.pdf","pages":[4,5]}
```

- Sent only when the reply contains a checked answer (`pages` non-empty). Redirects, small talk,
  busy replies and errors have no trailer.
- `project` is the PDF the pages belong to (it can differ from `active_file` when the question was
  routed to another project, FR-010).
- `ERROR_NOTIFICATION:` keeps its meaning and is never followed by a trailer.
- The busy reply (FR-023) is ordinary reply text, so old pages show and speak it.

**Frontend (`App.jsx`)**: everything from `SOURCES_METADATA:` on is (already) hidden from the
bubble, is (new) never passed to `speakText`, and is (new) parsed into `msg.pages`, shown as a
small "p. 4–5" line under the answer. An old page that ignores the marker shows today's text;
none of the marker is ever spoken by a new page.

## POST /api/upload, POST /api/convert, DELETE /api/files/{filename} (US-001)

Paths, status codes and bodies unchanged. Behaviour behind them:

| Route | Today | After |
|---|---|---|
| upload / convert | background `ingest_document` into Chroma | background `rag.index.index_pdf`; a PDF with no readable text is recorded `failed` with its reason |
| delete | removes file, then best-effort Chroma cleanup | removes file, its documents, passages, vectors and cached answers |

## GET /api/files — one optional field (US-001)

Each item gains `"index": "building" | "ready" | "failed"` and, when failed, `"index_error"`.
Existing fields are unchanged; the dashboard shows "Processing…" / "Couldn't read this PDF: …".

## NEW GET /api/analytics/{project}/unanswered (US-005, exhibitor only)

`require_exhibitor`. `project` validated as `ProjectName`.

```json
{
  "project": "GUARDdataset.pdf",
  "questions": [
    {"question": "does it work in snow", "count": 3, "last_asked": "2026-12-14T10:22:31Z"}
  ]
}
```

Sorted by count, then most recent; at most 100.

## NEW GET /api/analytics/{project}/traces?limit=50 (US-005, exhibitor only)

`limit` 1–200, default 50. Newest first.

```json
{
  "traces": [
    {
      "created_at": "2026-12-14T10:22:31Z",
      "question": "how fast is the alert",
      "route": "question",
      "outcome": "answered",
      "reason": null,
      "cached": false,
      "pages": [3],
      "steps": [{"step": "route", "ms": 0}, {"step": "gather", "ms": 9},
                {"step": "answer", "ms": 870}, {"step": "prove", "ms": 1},
                {"step": "check", "ms": 450}],
      "unsupported": 0,
      "grounding": 1.0,
      "total_ms": 1335,
      "model": "qwen3.5:4b"
    }
  ]
}
```

## DELETE /api/analytics/clear (US-005)

Unchanged shape; now also deletes every row of `traces`.

## GET /api/ready (US-001)

Gains a `search_index` check: the embedding model is loaded and no project is stuck `building`
after startup sync.
