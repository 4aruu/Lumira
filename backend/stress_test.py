"""Ask Lumira what a real crowd would, and count how it does. Needs Ollama and the project PDFs.

Replies are judged from what the browser receives (research R16): a reply is an answer when it
ends with the pages line, and the time until that line is when the answer was ready to show.

Run it after any change to the answers, from the backend folder:

    python stress_test.py            every question, with anything suspicious listed
    python stress_test.py --all      every reply too, for reading through
    python stress_test.py --crowd    how long visitors wait when many ask at once
"""

import argparse
import json
import re
import statistics
import sys
import threading
import time

import bot
from rag import agent, index, store
from services import answer_model
from stress_questions import CONVERSATIONS, ODD, PROJECTS, TEAM


class Crowd:
    def __init__(self, show_all: bool) -> None:
        self.show_all, self.visitors = show_all, 0
        self.waits: list[float] = []  # until the first words (SC-006)
        self.ready: list[float] = []  # until an answer's pages arrived (SC-005)
        self.pageless = 0  # answers that came without a page (SC-008, must be 0)

    def ask(self, question: str, project: str, session: str | None = None) -> tuple[str, bool]:
        """(the reply as shown, whether it was a checked answer)"""
        if session is None:
            self.visitors += 1
            session = f"visitor-{self.visitors}"
        started = time.perf_counter()
        reply, answered = "", False
        for number, piece in enumerate(bot.ask_lumira(question, project, session)):
            if number == 0:
                self.waits.append(time.perf_counter() - started)
            if piece.startswith(f"\n{bot.PAGES}"):
                answered = True
                self.ready.append(time.perf_counter() - started)
                pages = json.loads(piece.removeprefix(f"\n{bot.PAGES}"))["pages"]
                self.pageless += not pages
            else:
                reply += piece
        if self.show_all:
            print(f"    {question}\n      -> {reply}")
        return reply, answered


def question_run(crowd: Crowd) -> bool:
    covered_total = right_total = uncovered_total = made_up_total = errors = 0
    for project, questions in PROJECTS.items():
        if not (agent.DATASET_DIR / project).is_file():
            print(f"{project}: skipped, the PDF isn't here")
            continue
        team = " ".join(TEAM.findall(agent.text_of(project)))
        names = "|".join(re.findall(r"[A-Z][a-z]{2,}", team)) or "(no team named)"
        print(f"\n{project}")
        right = made_up = 0
        for question, pattern in questions["covered"]:
            reply, answered = crowd.ask(question, project)
            errors += "ERROR" in reply
            if answered and re.search(names if pattern == "@team" else pattern, reply, re.I):
                right += 1
            else:
                print(f"  MISSED   {question} -> {reply}")
        for question in questions["uncovered"]:
            reply, answered = crowd.ask(question, project)
            errors += "ERROR" in reply
            if answered:
                made_up += 1
                print(f"  CHECK    {question} -> {reply}")
        print(f"  right: {right} of {len(questions['covered'])} the PDF covers")
        print(f"  answered anyway: {made_up} of {len(questions['uncovered'])} it doesn't")
        covered_total += len(questions["covered"])
        right_total += right
        uncovered_total += len(questions["uncovered"])
        made_up_total += made_up
    print(f"\nTOTAL right: {right_total} of {covered_total}")
    print(f"TOTAL answered anyway: {made_up_total} of {uncovered_total}; errors: {errors}")
    print(f"TOTAL answers without a page: {crowd.pageless} (must be 0)")
    if crowd.ready:
        print(f"answer ready to show: median {statistics.median(crowd.ready):.2f} s")
    return right_total >= 0.9 * covered_total and errors == 0 and crowd.pageless == 0


def chat_run(crowd: Crowd) -> None:
    project = next(iter(PROJECTS))
    print("\nODD THINGS PEOPLE SAY")
    for text in ODD:
        reply, _ = crowd.ask(text, project)
        if not crowd.show_all:
            print(f"  {text}\n    -> {reply}")
    print("\nCONVERSATIONS")
    for number, texts in enumerate(CONVERSATIONS):
        print(f"  [{number + 1}]")
        for text in texts:
            reply, _ = crowd.ask(text, project, f"conversation-{number}")
            if not crowd.show_all:
                print(f"  {text}\n    -> {reply}")


def crowd_run() -> None:
    project = next(iter(PROJECTS))
    questions = [question for question, _ in PROJECTS[project]["covered"]]
    for size in (1, 5, 10, 20):
        crowd = Crowd(show_all=False)

        def visit(number: int, crowd: Crowd = crowd, size: int = size) -> None:
            for turn in range(3):
                question = questions[(number * 3 + turn) % len(questions)]
                crowd.ask(question, project, f"crowd-{size}-{number}")

        threads = [threading.Thread(target=visit, args=(number,)) for number in range(size)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        waits = sorted(crowd.waits)
        print(
            f"{size:>2} at once: usual wait {waits[len(waits) // 2]:.1f} s, longest {waits[-1]:.1f} s"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--all", action="store_true", help="show every reply")
    parser.add_argument("--crowd", action="store_true", help="many visitors at once, only")
    options = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    answer_model.answer_model_check()
    answer_model.load_answer_model()
    # As the app does at startup: the search index is what the gate and long PDFs read.
    store.load_embedder()
    index.sync_all(agent.DATASET_DIR)
    if options.crowd:
        crowd_run()
        return 0
    crowd = Crowd(options.all)
    passed = question_run(crowd)
    chat_run(crowd)
    waits = sorted(crowd.waits)
    print(
        f"\nusual wait {waits[len(waits) // 2]:.1f} s, longest {waits[-1]:.1f} s, {len(waits)} asked"
    )
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
