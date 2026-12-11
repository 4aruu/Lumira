"""Ask Lumira what a real crowd would, and count how it does. Needs Ollama and the project PDFs.

Run it after any change to the answers, from the backend folder:

    python stress_test.py            every question, with anything suspicious listed
    python stress_test.py --all      every reply too, for reading through
    python stress_test.py --crowd    how long visitors wait when many ask at once
"""

import argparse
import re
import sys
import threading
import time

import bot
from services import answer_model, answers
from stress_questions import CONVERSATIONS, ODD, PROJECTS

TEAM = re.compile(
    r"(?:Core Team|Project Leads|Guidance|Supervision|Guided by)\W+([^\u2022\uf0b7\n]+)", re.I
)


class Crowd:
    def __init__(self, show_all: bool) -> None:
        self.show_all, self.waits, self.visitors = show_all, [], 0

    def ask(self, question: str, project: str, session: str | None = None) -> tuple[str, bool]:
        """(the reply, whether it was an answer rather than a redirect or small talk)"""
        if session is None:
            self.visitors += 1
            session = f"visitor-{self.visitors}"
        turns = bot._visitor(session, project).turns
        before = list(turns)
        started = time.perf_counter()
        pieces = bot.ask_lumira(question, project, session)
        reply = next(pieces)
        self.waits.append(time.perf_counter() - started)  # until the first words
        reply += "".join(pieces)
        answered = list(turns) != before and turns[-1][1] != bot._NOT_COVERED
        if self.show_all:
            print(f"    {question}\n      -> {reply}")
        return reply, answered


def question_run(crowd: Crowd) -> bool:
    covered_total = right_total = uncovered_total = made_up_total = errors = 0
    for project, questions in PROJECTS.items():
        if not (answers.DATASET_DIR / project).is_file():
            print(f"{project}: skipped, the PDF isn't here")
            continue
        team = " ".join(TEAM.findall(answers.notes_for(project, "")))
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
    return right_total >= 0.9 * covered_total and errors == 0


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
