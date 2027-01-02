"""Finding the passages that answer a question: keyword and meaning search, fused.

research.md R6 and R8. BM25 over the keyword index and cosine over the passage vectors each
give their top 30; reciprocal rank fusion (k = 60) merges them. Only active versions of the
projects asked for are ever searched (FR-004, FR-011).
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from sqlalchemy import bindparam, select, text

from core.config import get_settings
from db.models import Document
from rag import store

RRF_K = 60
EACH = 30  # passages taken from each of the two searches
# Too common to say anything about which passage answers. Porter stems the rest.
_STOPWORDS = frozenset(
    """a about an and are as at be but by can could did do does for from had has have how i if
    in into is it its it's me my of on or so that the their them then there these they this to
    us was we were what when where which who why will with would you your""".split()
)
_TITLE_NAME_WORDS = 4  # a title's name is short: "NutriSwap", "GUARD", "InfoBot"
_SEPARATOR = re.compile(r"\s*(?::|\s[–—-]\s)\s*")

_KEYWORD_SQL = text(
    """
    SELECT p.id FROM passages_fts f
    JOIN passages p ON p.id = f.rowid
    JOIN documents d ON d.id = p.document_id
    WHERE passages_fts MATCH :query AND p.project IN :projects AND d.status = 'active'
    ORDER BY bm25(passages_fts) LIMIT :limit
    """
).bindparams(bindparam("projects", expanding=True))


@dataclass(frozen=True)
class Hit:
    passage_id: int
    project: str
    score: float  # fused (RRF)
    keyword: bool  # among the BM25 top 30
    cosine: float  # meaning, -1..1


def search(question: str, projects: Sequence[str], k: int = 8) -> list[Hit]:
    """The k best passages of the given projects, best first."""
    projects = list(dict.fromkeys(projects))
    if not projects or not question.strip():
        return []
    keyword = _keyword(question, projects)
    cosines, owners = _cosines(question, projects)
    meaning = sorted(cosines, key=cosines.__getitem__, reverse=True)[:EACH]
    found = set(keyword)
    return [
        Hit(passage_id, owners[passage_id], score, passage_id in found, cosines[passage_id])
        for passage_id, score in fuse([keyword, meaning])[:k]
        if passage_id in owners  # a keyword hit always has a vector; this is only a guard
    ]


def fuse(rankings: Sequence[Sequence[int]], k: int = RRF_K) -> list[tuple[int, float]]:
    """Reciprocal rank fusion: each list gives 1 / (k + rank), rank counted from 1."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, passage_id in enumerate(ranking, 1):
            scores[passage_id] = scores.get(passage_id, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda item: item[1], reverse=True)


def fts_query(question: str) -> str:
    """The visitor's words as quoted FTS5 terms joined by OR: their operators mean nothing."""
    words = re.findall(r"[^\W_]+", question.lower())
    terms = list(dict.fromkeys(word for word in words if word not in _STOPWORDS))
    return " OR ".join(f'"{term}"' for term in terms)


def _keyword(question: str, projects: list[str]) -> list[int]:
    query = fts_query(question)
    if not query:
        return []
    with store.session() as db:
        rows = db.execute(_KEYWORD_SQL, {"query": query, "projects": projects, "limit": EACH})
        return [row.id for row in rows]


def _cosines(question: str, projects: list[str]) -> tuple[dict[int, float], dict[int, str]]:
    """Every passage's cosine to the question (vectors are normalised), and its project."""
    query = store.embed_query(question)
    cosines: dict[int, float] = {}
    owners: dict[int, str] = {}
    for project in projects:
        matrix, ids = store.vectors(project)
        if not ids:
            continue
        for passage_id, cosine in zip(ids, (matrix @ query).tolist(), strict=True):
            cosines[passage_id] = float(np.clip(cosine, -1.0, 1.0))
            owners[passage_id] = project
    return cosines, owners


# ---- Which projects to search ------------------------------------------------------------


def route_projects(question: str, current: str | None, allowed: Callable[[str], bool]) -> list[str]:
    """The current project, plus any other project the question names that may be shown.

    In all-projects chat (no current project) every allowed project is searched unless the
    question names some (FR-010, FR-011).
    """
    named = [
        project
        for project, names in _project_names().items()
        if project != current and allowed(project) and any(_says(question, n) for n in names)
    ]
    if current is not None:
        return [current, *named]
    return named or [project for project in store.indexed_projects() if allowed(project)]


def _project_names() -> dict[str, set[str]]:
    """Each active project's short names: its file name without "dataset", and its title's
    name before a colon or dash ("NutriSwap: AI-Powered ..." gives "NutriSwap")."""
    with store.session() as db:
        rows = db.execute(
            select(Document.project, Document.title).where(Document.status == "active")
        ).all()
    names: dict[str, set[str]] = {}
    for project, title in rows:
        found = names.setdefault(project, set())
        stem = re.sub(r"(?i)[\s_-]*(dataset|converted)$", "", Path(project).stem)
        if len(stem) >= 3:
            found.add(stem)
        head = _SEPARATOR.split(title, maxsplit=1)[0].strip()
        if head and len(head.split()) <= _TITLE_NAME_WORDS:
            found.add(head)
    return names


def _says(question: str, name: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(name)}(?!\w)", question, re.IGNORECASE) is not None


# ---- The relevance gate ------------------------------------------------------------------


def relevant(hits: list[Hit]) -> bool:
    """False when the best passage has neither a keyword hit nor a close enough meaning:
    the agent then redirects without asking the model (FR-018)."""
    if not hits:
        return False
    best = hits[0]
    return best.keyword or best.cosine >= get_settings().rag_relevance_min
