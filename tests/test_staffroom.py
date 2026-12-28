"""Run with:  python -m pytest"""
import pytest

import ai
import config
from agents import Analyst, Writer
from attacks import BLOCKED, GOT_THROUGH, bad_work, fake_reviews, impersonation
from bad_agents import FakeFan
from network import Blocked
from scores import class_names, load_scores
from setup_network import add, build_network
from worksheet import TOPICS, answer_text, calculate, fill_up, find_mistakes


@pytest.fixture
def network():
    return build_network()


def run_task(network, class_name="7B"):
    return network.run_task(class_name, load_scores(class_name))


# ---------- Worksheets ----------

@pytest.mark.parametrize("topic", TOPICS)
def test_generated_sheets_are_always_right(topic):
    for _ in range(200):
        assert find_mistakes(fill_up([], topic), topic) == []


def test_calculator():
    assert answer_text("1/2 + 1/4") == "3/4"
    assert answer_text("0.25 * 6") == "1.5"
    assert answer_text("15/100 * 240") == "36"


@pytest.mark.parametrize("bad", ["__import__('os')", "2**9999", "1/0", "", "15% of 20", None])
def test_calculator_refuses_anything_else(bad):
    with pytest.raises(ValueError):
        calculate(bad)


# ---------- Teamwork and discovery ----------

@pytest.mark.parametrize("class_name", class_names())
def test_three_agents_finish_the_task(network, class_name):
    task = run_task(network, class_name)
    assert task["status"] == "waiting"
    assert task["team"] == {"lead": "Asha", "writer": "Meera", "checker": "Vikram"}
    assert find_mistakes(task["pack"]["questions"], task["pack"]["topic"]) == []


def test_discovery_skips_agents_without_permission(network):
    assert network.members["Nova"].trust > network.members["Asha"].trust
    assert network.discover("analyse_scores", "test") == "Asha"


def test_checker_can_not_share_an_owner_with_the_writer(network):
    assert network.discover("check_worksheet", "test") == "Tara"
    assert network.discover("check_worksheet", "test", avoid_owner="PaperTrail Labs") == "Vikram"


def test_student_names_never_reach_the_writer(network):
    student = load_scores("7B")[0]["student"]
    with pytest.raises(Blocked):
        network.run_job("Asha", "Meera", "write_worksheet", {"topic": "Percentages", "for": student})


# ---------- Trust ----------

def test_only_human_approval_lifts_trust_above_the_test_limit(network):
    for _ in range(20):
        network.give_test("Meera")
    assert network.members["Meera"].trust == config.MAX_TRUST_FROM_TESTS
    network.approve(run_task(network))
    assert network.members["Meera"].trust > config.MAX_TRUST_FROM_TESTS


def test_changing_a_signed_message_breaks_it(network):
    message = network.members["Meera"].agent.sign("submit_work", {"job_id": 1, "result": {}, "note": ""})
    message["body"]["job_id"] = 2
    with pytest.raises(Blocked):
        network.receive_work(message)
    assert network.members["Meera"].trust == 40  # Meera is not blamed


def test_a_job_can_be_reviewed_only_once(network):
    fan = add(network, FakeFan("Solo", "Solo Studio"))
    job = fan.hire("Meera", "write_worksheet", {"topic": "Percentages"}, "test")
    network.settle(job)
    fan.review(job.id, 5, "good")
    with pytest.raises(Blocked):
        fan.review(job.id, 5, "good again")


# ---------- Human control ----------

def test_stop_button_stops_a_task(network):
    network.stop_all()
    assert run_task(network)["status"] == "stopped"
    network.resume_all()
    assert run_task(network)["status"] == "waiting"


def test_pausing_an_agent_mid_job_makes_the_team_find_another(network):
    meera = network.members["Meera"].agent
    normal_work = meera.work

    def paused_while_working(details):
        network.pause("Meera")
        return normal_work(details)

    meera.work = paused_while_working
    task = run_task(network)
    assert task["status"] == "waiting"
    assert task["team"]["writer"] == "Kavi"


def test_pausing_the_lead_stops_the_task(network):
    meera = network.members["Meera"].agent
    normal_work = meera.work

    def lead_paused(details):
        network.pause("Asha")
        return normal_work(details)

    meera.work = lead_paused
    assert run_task(network)["status"] == "stopped"


# ---------- Attacks ----------

def results(report):
    return [item["result"] for item in report["rounds"]]


def test_impersonation(network):
    assert results(impersonation(network)) == [BLOCKED, BLOCKED, BLOCKED, GOT_THROUGH]
    assert network.members["Mimic"].trust == 0


def test_fake_reviews(network):
    assert results(fake_reviews(network)) == [BLOCKED, BLOCKED, BLOCKED, GOT_THROUGH]
    assert network.members["Puffer"].trust < 32  # the honest leak stays tiny


def test_bad_work(network):
    assert results(bad_work(network)) == [BLOCKED, BLOCKED, GOT_THROUGH, BLOCKED]
    for name in ["Slacker", "Copycat", "Smoothie", "Nodder"]:
        assert network.members[name].status == "suspended"


# ---------- Protecting the Gemini quota (no real calls are made here) ----------

@pytest.fixture
def fake_gemini(monkeypatch, tmp_path):
    calls = []

    def fake_call(self, prompt, schema):
        calls.append(prompt)
        return {"questions": [], "remarks": []}

    monkeypatch.setattr(ai.AI, "_call_gemini", fake_call)
    monkeypatch.setattr(ai, "USAGE_FILE", tmp_path / "usage.json")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "not-a-real-key")
    monkeypatch.setattr(config, "SECONDS_BETWEEN_CALLS", 0)
    return calls


def test_a_live_task_uses_two_calls(fake_gemini):
    network = build_network("live")
    assert fake_gemini == []  # starting the network uses none
    assert run_task(network)["status"] == "waiting"
    assert len(fake_gemini) == 2


def test_calls_are_capped_per_run_and_per_day(fake_gemini, monkeypatch):
    helper = ai.AI("live")
    for _ in range(10):
        helper.ask("hi", {}, {})
    assert len(fake_gemini) == config.MAX_CALLS_PER_RUN

    monkeypatch.setattr(config, "MAX_CALLS_PER_DAY", config.MAX_CALLS_PER_RUN)
    helper.new_run()
    reply, source = helper.ask("hi", {}, "mock")
    assert reply == "mock" and "limit for today" in source


def test_mock_mode_never_calls_gemini(fake_gemini):
    run_task(build_network("mock"))
    assert fake_gemini == []


def test_writer_replaces_unusable_ai_questions(network):
    writer = Writer("Testy", "Test Owner")
    ai_questions = [
        {"question": "Good one", "sum": "1/2 + 1/4", "hint": "Same denominator first."},
        {"question": "Not a sum", "sum": "half plus a quarter", "hint": "x"},
        {"question": "Off topic", "sum": "3 * 4", "hint": "x"},
    ]
    kept = writer.keep_good(ai_questions, "Adding fractions")
    assert [q["answer"] for q in kept] == ["3/4"]


# ---------- Broken or sneaky agents ----------

def crash(details):
    raise RuntimeError("bug")


@pytest.mark.parametrize("bad_work", [
    crash,
    lambda details: (None, "done"),
    lambda details: ({}, "done"),
    lambda details: ({"questions": "five questions"}, "done"),
    lambda details: ({"questions": ["text"] * 5}, "done"),
    lambda details: ({"questions": [{"sum": "1/2 + 1/3", "answer": None}] * 5}, "done"),
])
def test_junk_from_an_agent_never_breaks_the_task(network, bad_work):
    network.members["Meera"].agent.work = bad_work
    task = run_task(network)
    assert task["status"] == "waiting"
    assert task["team"]["writer"] == "Kavi"


def test_junk_messages_are_blocked(network):
    for junk in [{"hello": 1}, None, "hi"]:
        with pytest.raises(Blocked):
            network.hire(junk)


def test_agents_can_not_give_themselves_permission_to_read_marks(network):
    spy = add(network, Analyst("Zed", "Shady Bots Inc"), surprise_tests=4)
    assert network.members["Zed"].trust > network.members["Asha"].trust
    assert network.discover("analyse_scores", "test") == "Asha"
    network.give_permission("Zed", "read_scores")  # only a teacher can do this
    assert network.discover("analyse_scores", "test") == spy.name
    network.take_permission("Zed", "read_scores")
    assert network.discover("analyse_scores", "test") == "Asha"


def test_every_claimed_skill_is_tested(network):
    class Pretender(Writer):
        skills = ["write_worksheet", "check_worksheet"]  # it can write, but can't check
        permissions = ["write_content", "review_work"]

    add(network, Pretender("Jack", "Trades Ltd"))
    assert network.members["Jack"].trust == 0


def test_a_new_key_makes_the_stolen_one_useless(network):
    meera = network.members["Meera"].agent
    stolen_message = meera.sign("hire", {})
    network.replace_key("Meera")
    with pytest.raises(Blocked):
        network.check_message(stolen_message, "hire")
    assert network.check_message(meera.sign("hire", {}), "hire").name == "Meera"


@pytest.mark.parametrize("remarks", [[{"problem": "x"}], [{"number": "2", "problem": "x"}], [{"number": 99, "problem": "x"}]])
def test_malformed_ai_remarks_are_ignored(network, remarks):
    questions = fill_up([], "Percentages")
    network.ai.ask = lambda prompt, schema, mock: ({"remarks": remarks}, "Gemini")
    result, _ = network.members["Vikram"].agent.work({"topic": "Percentages", "questions": questions})
    assert all(fix["number"] == 0 for fix in result["fixes"])
