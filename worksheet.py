"""Maths worksheets: making questions, and checking them with plain code.

The AI writes the words. It is never trusted to do the arithmetic.
"""
import ast
import random
import re
from fractions import Fraction

from config import QUESTIONS_PER_SHEET

# "symbols" must appear in every sum on that topic.
TOPICS = {
    "Adding fractions": {
        "symbols": ["/", "+"],
        "stories": [
            "Farah drinks {a} litre of juice, then {b} litre more. How much juice is that in total?",
            "Omar walks {a} km to the shop, then {b} km to the park. How far does he walk?",
            "A recipe needs {a} cup of rice and {b} cup of dal. How many cups is that altogether?",
            "Zoya reads {a} of a book on Monday and {b} of it on Tuesday. How much has she read?",
            "A painter uses {a} tin of blue paint and {b} tin of white paint. How much paint is used?",
        ],
        "hint": "Change both fractions to the same denominator first. Then add only the top numbers.",
    },
    "Subtracting fractions": {
        "symbols": ["/", "-"],
        "stories": [
            "A ribbon is {a} metre long. Omar cuts off {b} metre. How much ribbon is left?",
            "A jug holds {a} litre of milk. Farah pours out {b} litre. How much milk is left?",
            "There is {a} of a pizza on the table. Zoya eats {b} of a whole pizza. How much is left?",
            "The shop is {a} km away. Imran has walked {b} km. How much further must he go?",
            "A bag has {a} kg of sugar. {b} kg is used for a cake. How much sugar is left?",
        ],
        "hint": "Change both fractions to the same denominator first. Then subtract only the top numbers.",
    },
    "Multiplying decimals": {
        "symbols": [".", "*"],
        "stories": [
            "One notebook weighs {a} kg. How much do {b} of the same notebooks weigh?",
            "A bottle holds {a} litre of water. How much water do {b} bottles hold?",
            "One lap of the garden is {a} km. Imran runs {b} laps. How far does he run?",
            "A tile is {a} metre wide. {b} tiles are laid in a row. How long is the row?",
            "Zoya saves {a} litre of water each day. How much does she save in {b} days?",
        ],
        "hint": "Multiply as if there were no decimal point. Then put back the same number of decimal places.",
    },
    "Percentages": {
        "symbols": ["/100", "*"],
        "stories": [
            "A school has {b} students. {a}% of them walk to school. How many students walk?",
            "A library has {b} books. {a}% are story books. How many story books are there?",
            "A bicycle trip is {b} km long. Omar has finished {a}% of it. How many km has he done?",
            "Farah has {b} rupees and spends {a}% of it. How much does she spend?",
            "A farm has {b} trees. {a}% are mango trees. How many mango trees are there?",
        ],
        "hint": "Percent means out of 100. Divide the percentage by 100, then multiply by the total.",
    },
}


# ---------- Arithmetic ----------

def calculate(sum_text):
    """Work out a sum such as "1/2 + 1/4" exactly. We never use eval(), which could run any code."""
    try:
        return _solve(ast.parse(str(sum_text)[:80], mode="eval").body)
    except (SyntaxError, ZeroDivisionError, RecursionError) as error:
        raise ValueError(f"cannot work out '{sum_text}'") from error


def _solve(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return Fraction(str(node.value))
    if isinstance(node, ast.BinOp):
        left, right = _solve(node.left), _solve(node.right)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
    raise ValueError("only numbers and + - * / are allowed")


def answer_text(sum_text):
    """The answer as a student would write it: 0.84 for decimals, 3/4 for fractions."""
    value = calculate(sum_text)
    if value.denominator == 1:
        return str(value.numerator)
    if "." in sum_text or "/100" in sum_text:
        return str(float(value))
    return str(value)


# ---------- Making questions ----------

def make_question(topic, story_number=0):
    if topic == "Multiplying decimals":
        a, b = f"0.{random.randint(11, 99)}", str(random.randint(3, 12))
        sum_text = f"{a} * {b}"
    elif topic == "Percentages":
        a, b = str(random.randrange(5, 96, 5)), str(random.randrange(100, 1000, 20))
        sum_text = f"{a}/100 * {b}"
    else:
        a = f"{random.randint(3, 5)}/{random.randint(6, 9)}"
        b = f"1/{random.randint(4, 12)}"
        sum_text = f"{a} + {b}" if topic == "Adding fractions" else f"{a} - {b}"
    stories = TOPICS[topic]["stories"]
    return {
        "question": stories[story_number % len(stories)].format(a=a, b=b),
        "sum": sum_text,
        "answer": answer_text(sum_text),
        "hint": TOPICS[topic]["hint"],
    }


def fill_up(questions, topic):
    """Add new questions, all different, until the sheet is full."""
    questions = list(questions)
    while len(questions) < QUESTIONS_PER_SHEET:
        new = make_question(topic, story_number=len(questions))
        if new["sum"] not in [q["sum"] for q in questions]:
            questions.append(new)
    return questions


# ---------- Checking questions ----------

def find_mistakes(questions, topic):
    """Return a list of {"number", "problem"}. An empty list means the maths is right."""
    mistakes = []
    if not isinstance(questions, list):
        questions = []
    if len(questions) != QUESTIONS_PER_SHEET:
        mistakes.append({"number": 0, "problem": f"needs {QUESTIONS_PER_SHEET} questions"})

    seen = set()
    for number, item in enumerate(questions, start=1):
        try:
            correct = calculate(item["sum"])
            sum_text = item["sum"].replace(" ", "")
            if Fraction(item["answer"]) != correct:
                problem = f"says {item['answer']} but {item['sum']} = {answer_text(item['sum'])}"
            elif sum_text in seen:
                problem = "repeats an earlier question"
            elif not all(symbol in item["sum"] for symbol in TOPICS[topic]["symbols"]):
                problem = f"is not about {topic.lower()}"
            elif not item["question"].strip() or not item["hint"].strip():
                problem = "has no question text or no hint"
            else:
                problem = None
            seen.add(sum_text)
        except (ValueError, KeyError, TypeError, AttributeError, ZeroDivisionError):
            problem = "is not a sum we can check"
        if problem:
            mistakes.append({"number": number, "problem": problem})
    return mistakes


def difficulty(item):
    """A simple guess: bigger numbers make a harder question."""
    return max(int(number) for number in re.findall(r"\d+", item["sum"]))


def easy_to_hard(questions):
    return sorted(questions, key=difficulty)
