"""Reads from Lumira's index: active documents, their lines and vectors. Holds the embedder.

Only `active` documents are ever read (FR-004), so a version being built is invisible.
"""

import logging
import os
import threading
from functools import lru_cache
from pathlib import Path

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from db.engine import get_engine
from db.models import Document, Passage
from rag.parse import ParsedPdf, Unreadable, parse_pdf

logger = logging.getLogger(__name__)

MODEL = "BAAI/bge-small-en-v1.5"  # already on the laptop (research R6); no new download
DIMENSIONS = 384

_embedder = None
_embedder_lock = threading.Lock()
# project -> (document id, normalised passage vectors, passage ids in the same order)
_vectors: dict[str, tuple[int, np.ndarray, list[int]]] = {}
_vectors_lock = threading.Lock()


# ---- The embedding model -----------------------------------------------------------------


def load_embedder() -> None:
    """Load the model once. start.py points FASTEMBED_CACHE_PATH at data/models/fastembed."""
    global _embedder
    with _embedder_lock:
        if _embedder is None:
            from fastembed import TextEmbedding  # slow import; only when really needed

            _embedder = TextEmbedding(MODEL, cache_dir=os.environ.get("FASTEMBED_CACHE_PATH"))
            logger.info("embedding model ready", extra={"fields": {"model": MODEL}})


def is_loaded() -> bool:
    return _embedder is not None


def embed_passages(texts: list[str]) -> np.ndarray:
    load_embedder()
    if not texts:
        return np.zeros((0, DIMENSIONS), dtype=np.float32)
    return _normalised(np.array(list(_embedder.passage_embed(texts)), dtype=np.float32))


def embed_query(text: str) -> np.ndarray:
    load_embedder()
    return _normalised(np.array(list(_embedder.query_embed(text)), dtype=np.float32))[0]


def _normalised(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix / np.where(norms == 0, 1, norms)


# ---- Reading the index -------------------------------------------------------------------


def session() -> Session:
    return Session(get_engine(), expire_on_commit=False)


def active_document(project: str) -> Document | None:
    with session() as db:
        return db.scalar(
            select(Document).where(Document.project == project, Document.status == "active")
        )


def lines_of(project: str, pdf: Path | None = None) -> list[tuple[int, str]]:
    """Every line of the project's active PDF, with its page.

    Before the PDF's first index is ready, `pdf` is read directly so the first visitors after
    a fresh install are answered as before (research R9). [] if there is nothing to read.
    """
    document = active_document(project)
    if document is not None:
        with session() as db:
            rows = db.scalars(
                select(Passage).where(Passage.document_id == document.id).order_by(Passage.ord)
            ).all()
        lines: list[tuple[int, str]] = []
        for number, row in enumerate(rows):
            for position, (page, text) in enumerate(row.lines):
                if number and position == 0 and lines and lines[-1] == (page, text):
                    continue  # the one-line overlap between passages
                lines.append((page, text))
        return lines
    if pdf is not None and pdf.is_file():
        parsed = _parsed(pdf, pdf.stat().st_mtime_ns)
        return parsed.lines if parsed else []
    return []


@lru_cache(maxsize=16)
def _parsed(pdf: Path, changed: int) -> ParsedPdf | None:
    """`changed` only makes a replaced PDF a different cache entry."""
    try:
        return parse_pdf(pdf)
    except Unreadable:
        logger.warning("project PDF can't be read", extra={"fields": {"project": pdf.name}})
        return None


def vectors(project: str) -> tuple[np.ndarray, list[int]]:
    """The active document's passage vectors and ids; cached until the version changes."""
    document = active_document(project)
    if document is None:
        return np.zeros((0, DIMENSIONS), dtype=np.float32), []
    with _vectors_lock:
        cached = _vectors.get(project)
        if cached and cached[0] == document.id:
            return cached[1], cached[2]
    with session() as db:
        rows = db.execute(
            select(Passage.id, Passage.embedding)
            .where(Passage.document_id == document.id)
            .order_by(Passage.ord)
        ).all()
    ids = [row.id for row in rows]
    matrix = (
        np.vstack([np.frombuffer(row.embedding, dtype=np.float32) for row in rows])
        if rows
        else np.zeros((0, DIMENSIONS), dtype=np.float32)
    )
    with _vectors_lock:
        _vectors[project] = (document.id, matrix, ids)
    return matrix, ids


def passages(ids: list[int]) -> list[Passage]:
    """Passages by id, in the order asked."""
    with session() as db:
        found = {row.id: row for row in db.scalars(select(Passage).where(Passage.id.in_(ids)))}
    return [found[i] for i in ids if i in found]


def indexed_projects() -> list[str]:
    with session() as db:
        return list(
            db.scalars(select(Document.project).where(Document.status == "active").distinct())
        )


def forget(project: str) -> None:
    with _vectors_lock:
        _vectors.pop(project, None)


def forget_all() -> None:
    with _vectors_lock:
        _vectors.clear()
    _parsed.cache_clear()
