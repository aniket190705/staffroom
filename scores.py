"""Reads the made-up quiz marks and works out averages."""
import csv
from pathlib import Path

SCORES_FILE = Path(__file__).parent / "data" / "scores.csv"
PASS_MARK = 50


def load_scores(class_name):
    """Return one row per student: {"student": name, "marks": {topic: mark}}."""
    rows = []
    with open(SCORES_FILE, newline="", encoding="utf-8") as file:
        for line in csv.DictReader(file):
            if line.pop("class") == class_name:
                student = line.pop("student")
                rows.append({"student": student, "marks": {t: int(m) for t, m in line.items()}})
    return rows


def class_names():
    with open(SCORES_FILE, newline="", encoding="utf-8") as file:
        return sorted({line["class"] for line in csv.DictReader(file)})


def student_names():
    with open(SCORES_FILE, newline="", encoding="utf-8") as file:
        return [line["student"] for line in csv.DictReader(file)]


def topic_averages(rows):
    topics = rows[0]["marks"]
    return {t: round(sum(row["marks"][t] for row in rows) / len(rows), 1) for t in topics}


def weakest_topic(rows):
    averages = topic_averages(rows)
    return min(averages, key=averages.get)
