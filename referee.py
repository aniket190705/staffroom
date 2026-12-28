"""The referee: plain code that marks work. It has no opinions and cannot be talked round.

The same marking is used for real jobs and for surprise tests.
"""
import random

from scores import weakest_topic
from worksheet import TOPICS, fill_up, find_mistakes


def mark(skill, details, result):
    """Return a list of problems with some work. An empty list means it passed."""
    try:
        if skill == "analyse_scores":
            correct = weakest_topic(details["scores"])
            return [] if result["topic"] == correct else [f"the weakest topic is {correct}"]

        if skill == "write_worksheet":
            mistakes = find_mistakes(result["questions"], details["topic"])
            return [f"question {m['number']} {m['problem']}" for m in mistakes]

        if skill == "check_worksheet":
            real = {m["number"] for m in find_mistakes(details["questions"], details["topic"])}
            reported = {m["number"] for m in result["mistakes"]}
            problems = [f"missed the mistake in question {n}" for n in sorted(real - reported)]
            return problems + [f"question {n} was fine" for n in sorted(reported - real)]
    except (KeyError, TypeError, AttributeError):
        return ["the work was not in the agreed format"]
    return [f"unknown skill {skill}"]


def make_test(skill):
    """Make a job that looks real, but whose correct answer we already know."""
    topic = random.choice(list(TOPICS))

    if skill == "analyse_scores":
        rows = [
            {"student": f"Test Student {n}",
             "marks": {t: random.randint(5, 35) if t == topic else random.randint(50, 95) for t in TOPICS}}
            for n in range(1, 6)
        ]
        return {"scores": rows}

    if skill == "write_worksheet":
        return {"topic": topic}

    # For a checker, hide one wrong answer in a good worksheet.
    questions = fill_up([], topic)
    random.choice(questions)["answer"] = "1000"
    return {"topic": topic, "questions": questions}
