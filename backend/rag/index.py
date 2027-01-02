"""Writing the index: build a PDF's new version out of sight, then swap it in at once.

research.md R3-R4. A version is `building` while it is written and only becomes `active`, and
the old one `replaced`, in one transaction, so a search never sees half of one (FR-003, FR-004).
"""

import hashlib
import logging
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, select

from db.models import Document, Passage
from rag import cache, store
from rag.parse import PARSER_VERSION, Unreadable, parse_pdf

logger = logging.getLogger(__name__)

_ERROR_LENGTH = 255  # documents.error
_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()

synced = threading.Event()  # set once the startup sync has finished


def version_key(path: Path) -> str:
    """What says a PDF needs indexing again: its bytes and the parser that reads them. A new
    PARSER_VERSION gives every PDF a new key, so each is indexed once more with it."""
    digest = hashlib.sha256(f"lumira-parser-{PARSER_VERSION}\n".encode())
    digest.update(path.read_bytes())
    return digest.hexdigest()


@dataclass(frozen=True)
class IndexResult:
    project: str
    status: str  # "indexed", "unchanged" or "failed"
    document_id: int | None = None
    error: str | None = None


def _lock_for(project: str) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(project, threading.Lock())


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)  # stored as naive UTC, like `otps`


def index_pdf(path: Path) -> IndexResult:
    """Index one PDF from the Dataset folder. Its file name is the project."""
    project = path.name
    with _lock_for(project):
        sha = version_key(path)
        with store.session() as db:
            active = db.scalar(
                select(Document).where(Document.project == project, Document.status == "active")
            )
            if active is not None and active.sha256 == sha:
                return IndexResult(project, "unchanged", active.id)
            building = Document(
                project=project,
                sha256=sha,
                status="building",
                title=path.stem,
                page_count=0,
                char_count=0,
                created_at=_now(),
            )
            db.add(building)
            db.commit()
            document_id = building.id
        try:
            return _build(path, project, document_id)
        except Exception:
            _discard(document_id)
            raise


def _build(path: Path, project: str, document_id: int) -> IndexResult:
    try:
        parsed = parse_pdf(path)
    except Unreadable as error:
        reason = str(error)[:_ERROR_LENGTH]
        with store.session() as db:
            document = db.get(Document, document_id)
            document.status, document.error = "failed", reason
            db.execute(
                delete(Document).where(
                    Document.project == project,
                    Document.status == "failed",
                    Document.id != document_id,
                )
            )
            db.commit()
        logger.warning("PDF not indexed", extra={"fields": {"project": project, "reason": reason}})
        return IndexResult(project, "failed", document_id, reason)

    for held in parsed.held_back:
        # The exhibitor's own PDF: the line is theirs to see, and shows what was left out.
        logger.warning(
            "PDF line held back",
            extra={
                "fields": {
                    "project": project,
                    "page": held.page,
                    "reason": held.reason,
                    "text": held.text[:200],
                }
            },
        )
    found = parsed.passages
    vectors = store.embed_passages([f"{p.context_header}\n{p.text}" for p in found])
    with store.session() as db:
        db.add_all(
            Passage(
                document_id=document_id,
                project=project,
                ord=number,
                section=passage.section[:255],
                page_start=passage.page_start,
                page_end=passage.page_end,
                text=passage.text,
                lines=[list(line) for line in passage.lines],
                context_header=passage.context_header[:512],
                embedding=vector.tobytes(),
            )
            for number, (passage, vector) in enumerate(zip(found, vectors, strict=True))
        )
        document = db.get(Document, document_id)
        document.title = parsed.title[:255]
        document.page_count = parsed.page_count
        document.char_count = sum(len(text) for _, text in parsed.lines)
        db.commit()

    _swap(project, document_id)
    store.forget(project)
    cache.evict(project)
    cache.prepare_soon(project)  # FR-020: the suggested questions, answered for the new version
    logger.info(
        "PDF indexed",
        extra={"fields": {"project": project, "passages": len(found), "pages": parsed.page_count}},
    )
    return IndexResult(project, "indexed", document_id)


def _swap(project: str, document_id: int) -> None:
    """One transaction: the old version goes, the new one becomes the one searched."""
    with store.session() as db:
        old = list(
            db.scalars(
                select(Document.id).where(Document.project == project, Document.status == "active")
            )
        )
        if old:
            db.execute(
                Document.__table__.update().where(Document.id.in_(old)).values(status="replaced")
            )
            db.execute(delete(Passage).where(Passage.document_id.in_(old)))
        db.execute(delete(Document).where(Document.project == project, Document.status == "failed"))
        db.execute(
            Document.__table__.update().where(Document.id == document_id).values(status="active")
        )
        db.commit()


def _discard(document_id: int) -> None:
    with store.session() as db:
        db.execute(delete(Passage).where(Passage.document_id == document_id))
        db.execute(delete(Document).where(Document.id == document_id))
        db.commit()


def index_in_background(path: Path) -> None:
    """For upload and convert: a failure is logged, never raised into the response."""
    try:
        index_pdf(path)
    except Exception:
        logger.exception("indexing failed", extra={"fields": {"project": path.name}})


def remove(project: str) -> None:
    """Everything indexed for a project: documents, passages and their keyword entries."""
    with _lock_for(project):
        with store.session() as db:
            db.execute(delete(Passage).where(Passage.project == project))
            db.execute(delete(Document).where(Document.project == project))
            db.commit()
        store.forget(project)
        cache.evict(project)


def sync_all(dataset_dir: Path) -> None:
    """At startup: drop half-built versions, index new or changed PDFs, forget deleted ones.

    The PDFs and the old Chroma folder are only ever read (FR-007).
    """
    try:
        _drop_stale_builds()
        on_disk = sorted(
            path
            for path in dataset_dir.iterdir()
            if path.is_file() and path.suffix.lower() == ".pdf" and not path.name.startswith(".")
        )
        for path in on_disk:
            try:
                index_pdf(path)
            except Exception:
                logger.exception("indexing failed", extra={"fields": {"project": path.name}})
        names = {path.name for path in on_disk}
        with store.session() as db:
            known = set(db.scalars(select(Document.project).distinct()))
        for project in known - names:
            remove(project)
        # A restart starts with nothing kept, so every project is prepared, changed or not.
        for project in store.indexed_projects():
            cache.prepare_soon(project)
    finally:
        synced.set()


def sync_in_background(dataset_dir: Path) -> threading.Thread:
    """Startup: sync without delaying the first request. Answers read the PDF meanwhile."""

    def run() -> None:
        try:
            sync_all(dataset_dir)
        except Exception:
            logger.exception("startup index sync failed")

    synced.clear()
    thread = threading.Thread(target=run, name="index-sync", daemon=True)
    thread.start()
    return thread


def check() -> None:
    """Readiness: the model is loaded and, after the startup sync, no build is stuck."""
    if not store.is_loaded():
        raise RuntimeError("the embedding model is not loaded")
    if not synced.is_set():
        return
    with store.session() as db:
        building = set(db.scalars(select(Document.project).where(Document.status == "building")))
    stuck = sorted(project for project in building if not _lock_for(project).locked())
    if stuck:
        raise RuntimeError(f"indexing stuck for {', '.join(stuck)}")


def _drop_stale_builds() -> None:
    """`building` rows left by a crash. A build running in this process is left alone."""
    with store.session() as db:
        stale = db.execute(
            select(Document.id, Document.project).where(Document.status == "building")
        ).all()
    for document_id, project in stale:
        lock = _lock_for(project)
        if lock.acquire(blocking=False):
            try:
                _discard(document_id)
            finally:
                lock.release()


def states() -> dict[str, tuple[str, str | None]]:
    """Each project's latest version: ("building" | "ready" | "failed", reason if failed)."""
    with store.session() as db:
        rows = db.execute(
            select(Document.project, Document.status, Document.error).order_by(Document.id)
        ).all()
    latest = {row.project: (row.status, row.error) for row in rows}
    shown = {"active": "ready", "replaced": "ready", "building": "building", "failed": "failed"}
    return {project: (shown[status], error) for project, (status, error) in latest.items()}
