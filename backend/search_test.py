"""How well search finds the passage that answers each crowd question. No Ollama needed.

Builds a fresh index of the project PDFs in a temporary folder (data/ is never touched), then
asks every covered question in stress_questions.py. A hit is right when its passage matches the
question's answer pattern. Run it after any change to parsing or search, from the backend folder:

    python search_test.py                  the Dataset folder
    python search_test.py --dataset DIR    another folder of PDFs
    python search_test.py --gate           also: what each relevance threshold would stop (T030)

It prints a report; it is not a test that fails (specs/004-rag-agent T021, T025).
"""

import argparse
import os
import re
import statistics
import sys
import tempfile
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parent
TOP = 8


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dataset", type=Path, default=BACKEND / "Dataset")
    parser.add_argument("--gate", action="store_true", help="compare relevance thresholds")
    args = parser.parse_args()
    if not args.dataset.is_dir():
        print(f"no such folder: {args.dataset}", file=sys.stderr)
        return 2

    with tempfile.TemporaryDirectory() as data_dir:
        # Before anything reads the settings: the index goes to the temporary folder.
        os.environ["DATA_DIR"] = data_dir
        models = BACKEND / "data" / "models" / "fastembed"
        if models.is_dir():
            os.environ.setdefault("FASTEMBED_CACHE_PATH", str(models))
        report = _run(args.dataset, args.gate)
        from db.engine import get_engine

        get_engine().dispose()  # Windows won't delete an open database
    return report


def _run(dataset: Path, gate: bool = False) -> int:
    from alembic import command
    from alembic.config import Config

    from rag import index, search, store
    from stress_questions import PROJECTS, TEAM

    command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")
    started = time.perf_counter()
    store.load_embedder()
    for pdf in sorted(dataset.glob("*.pdf")):
        index.index_pdf(pdf)
    print(f"indexed {len(store.indexed_projects())} PDFs in {time.perf_counter() - started:.1f} s")

    ranks: list[int | None] = []  # 1-based rank of the first right passage, None if not in top 8
    times: list[float] = []
    cross = 0
    best_covered: list[tuple[bool, float]] = []  # (keyword, cosine) of each top hit
    best_uncovered: list[tuple[bool, float]] = []
    search.search("warm up", store.indexed_projects())  # first query pays for loading

    for project, questions in PROJECTS.items():
        if store.active_document(project) is None:
            print(f"\n{project}: not in {dataset}, skipped")
            continue
        notes = "\n".join(line for _, line in store.lines_of(project))
        team = " ".join(TEAM.findall(notes))
        names = "|".join(re.findall(r"[A-Z][a-z]{2,}", team)) or "(no team named)"
        texts = {row.id: re.sub(r"\s+", " ", row.text) for row in _all_passages(project)}

        print(f"\n{project}")
        found = 0
        for question, pattern in questions["covered"]:
            began = time.perf_counter()
            hits = search.search(question, [project], k=TOP)
            times.append((time.perf_counter() - began) * 1000)
            cross += sum(hit.project != project for hit in hits)
            right = names if pattern == "@team" else pattern
            matches = [re.search(right, texts[hit.passage_id], re.I) for hit in hits]
            rank = next((n for n, match in enumerate(matches, 1) if match), None)
            ranks.append(rank)
            if hits:
                best_covered.append((hits[0].keyword, hits[0].cosine))
            if rank is not None and rank <= 4:
                found += 1
            else:
                print(f"  {'NOT IN 8' if rank is None else f'RANK {rank}':8} {question}")
        print(f"  right passage in the first 4: {found} of {len(questions['covered'])}")
        for question in questions["uncovered"]:
            hits = search.search(question, [project], k=TOP)
            if hits:
                best_uncovered.append((hits[0].keyword, hits[0].cosine))

    _summary(ranks, times, cross, best_covered, best_uncovered)
    if gate:
        _gate(best_covered, best_uncovered)
    return 0


def _all_passages(project: str):
    from sqlalchemy import select

    from db.models import Passage
    from rag import store

    document = store.active_document(project)
    with store.session() as db:
        return db.scalars(select(Passage).where(Passage.document_id == document.id)).all()


def _summary(ranks, times, cross, best_covered, best_uncovered) -> None:
    total = len(ranks)
    if not total:
        print("\nno covered questions were asked")
        return
    at = {k: sum(1 for r in ranks if r is not None and r <= k) for k in (1, 4, 8)}
    mrr = sum(1 / r for r in ranks if r is not None) / total
    times.sort()
    p95 = times[min(len(times) - 1, int(0.95 * len(times)))]
    print(f"\nTOTAL {total} covered questions")
    for k, count in at.items():
        print(f"  recall@{k}: {count}/{total} = {100 * count / total:.1f}%")
    print(f"  MRR@{TOP}: {mrr:.3f}")
    print(f"  search time: median {statistics.median(times):.1f} ms, p95 {p95:.1f} ms")
    print(f"  passages from another project: {cross} (must be 0)")

    # For the relevance gate (research R8): where covered and uncovered questions sit.
    semantic = sorted(cosine for keyword, cosine in best_covered if not keyword)
    lowest = min(cosine for _, cosine in best_covered)
    print("\nrelevance gate (top hit of each question)")
    keyword_hits = len(best_covered) - len(semantic)
    print(f"  covered: {keyword_hits} keyword hits; lowest cosine {lowest:.3f}")
    if semantic:
        print(f"  covered without a keyword hit: {len(semantic)}, lowest cosine {semantic[0]:.3f}")
    stopped = sum(1 for keyword, cosine in best_uncovered if not keyword and cosine < lowest)
    uncovered_keyword = sum(1 for keyword, _ in best_uncovered if keyword)
    print(
        f"  uncovered: {len(best_uncovered)}, {uncovered_keyword} with a keyword hit on top; "
        f"{stopped} would be redirected at a threshold of {lowest:.3f}"
    )


def _gate(best_covered, best_uncovered) -> None:
    """The gate passes a question when its top hit is a keyword hit or its cosine is at least
    the threshold (rag.search.relevant), so only top hits without a keyword hit count here."""
    covered = sorted(cosine for keyword, cosine in best_covered if not keyword)
    uncovered = sorted(cosine for keyword, cosine in best_uncovered if not keyword)
    highest = covered[0] if covered else 1.0
    print("\nrelevance thresholds (top hits without a keyword hit)")
    print(f"  covered: {len(covered)}, lowest cosine {highest:.3f} (no threshold above it)")
    print(f"  uncovered: {len(uncovered)} of {len(best_uncovered)}")
    candidates = sorted({round(t / 100, 2) for t in range(20, 60, 5)} | {highest})
    for threshold in candidates:
        lost = sum(cosine < threshold for cosine in covered)
        stopped = sum(cosine < threshold for cosine in uncovered)
        print(
            f"  {threshold:.3f}: covered questions lost {lost}, "
            f"uncovered redirected without the model {stopped} of {len(best_uncovered)}"
        )


if __name__ == "__main__":
    sys.exit(main())
