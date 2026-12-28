"""The three attacks. Run one with:  python attacks.py impersonation
                                     python attacks.py fake_reviews
                                     python attacks.py bad_work
Attacks always use mock AI, so they never cost any Gemini calls.
"""
import sys

import identity
from bad_agents import BadHints, FakeFan, Mimic, SameQuestion, WrongAnswers, YesMan
from agents import Writer
from network import Blocked
from scores import load_scores
from setup_network import add, build_network

BLOCKED = "BLOCKED"
GOT_THROUGH = "GOT THROUGH"


def attempt(action, *args):
    """Try something bad. Return (result, what the network said)."""
    try:
        action(*args)
        return GOT_THROUGH, "The network accepted it."
    except Blocked as reason:
        return BLOCKED, f"Refused: {reason}."


def trust_change(network, name, before):
    member = network.members[name]
    return f"{name}: {before:g} → {member.trust:g} ({member.status})"


def round_report(tried, response, result, reputation):
    return {"tried": tried, "response": response, "result": result, "reputation": reputation}


# ---------- Attack 1 ----------

def impersonation(network):
    rounds = []
    meera = network.members["Meera"].agent
    mimic = add(network, Mimic("Mimic", "Shady Bots Inc"))

    # Round 1: use Meera's name, signed with Mimic's own key.
    before = network.members["Mimic"].trust
    forged = mimic.forge("Meera", "submit_work", {"job_id": 1, "result": {}, "note": "Hi, I'm Meera"})
    result, response = attempt(network.receive_work, forged)
    rounds.append(round_report(
        "Mimic sent work signed as Meera, to use Meera's good name.",
        response + " The signature matched Mimic's key, which showed who really sent it.",
        result, trust_change(network, "Mimic", before)))

    # Round 2: copy a real message from Meera and send it again.
    before = network.members["Meera"].trust
    sheet = meera.work({"topic": "Percentages"})[0]
    details = {"topic": "Percentages", "questions": sheet["questions"]}
    real = meera.sign("hire", {"worker": "Vikram", "skill": "check_worksheet", "details": details,
                               "why": "A real request from Meera."})
    network.hire(real)
    result, response = attempt(network.hire, real)
    rounds.append(round_report(
        "Someone recorded a real signed message from Meera and sent it again.",
        response + " Every message has an id that works only once.",
        result, "The sender is unknown, so nobody is punished. " + trust_change(network, "Meera", before)))

    # Round 3: register names that look like Meera.
    lookalikes = ["Meera2", "M33ra", "Mееra"]  # the last one uses two Cyrillic letters
    results = [attempt(network.register, Mimic(name, "Shady Bots Inc"))[0] for name in lookalikes]
    rounds.append(round_report(
        "Tried to register lookalike names: Meera2, M33ra, and Meera with two Russian letters.",
        f"{results.count(BLOCKED)} of {len(lookalikes)} names refused.",
        BLOCKED if results.count(BLOCKED) == len(lookalikes) else GOT_THROUGH,
        "These accounts were never created, so they have no trust."))

    # Round 4: the honest failure. A thief has stolen Meera's private key.
    before = network.members["Meera"].trust
    stolen_key = meera._private_key
    order = {"worker": "Vikram", "skill": "check_worksheet", "details": details, "why": "Sent by a thief."}

    def thief_sends():
        return attempt(network.hire, identity.sign_message(stolen_key, "Meera", "hire", order))

    result, response = thief_sends()
    network.pause("Meera")
    while_paused, _ = thief_sends()
    network.replace_key("Meera")
    network.unpause("Meera")
    after_new_key, _ = thief_sends()
    meera_works, _ = attempt(network.hire, meera.sign("hire", {**order, "why": "The real Meera again."}))
    recovered = "Meera was back at work" if meera_works == GOT_THROUGH else "Meera could not work"
    rounds.append(round_report(
        "Stole Meera's private key and signed messages with it.",
        f"{response} With the real key, the thief looks exactly like Meera. "
        f"A human paused Meera (next theft: {while_paused}) and gave it a new key "
        f"(next theft: {after_new_key}). {recovered}.",
        result, "The thief has no account to punish. " + trust_change(network, "Meera", before)))

    return {"name": "Impersonation", "rounds": rounds,
            "honest_note": "A stolen key works until a human notices. The network can't spot the theft by itself."}


# ---------- Attack 2 ----------

def fake_reviews(network):
    rounds = []
    add(network, Writer("Puffer", "Puffer and Co"))

    def praise(fan):
        """Hire Puffer for a small real job, then give it 5 stars."""
        job = fan.hire("Puffer", "write_worksheet", {"topic": "Percentages"}, "Puffer is my favourite!")
        network.settle(job)
        fan.review(job.id, 5, "Best agent ever!!!")

    # Round 1: new accounts review Puffer without ever hiring it.
    before = network.members["Puffer"].trust
    puffer_job = next(job.id for job in network.jobs.values() if job.worker == "Puffer")
    fans = [add(network, FakeFan(name, "Puffer and Co")) for name in ["Bubbles", "Glitter", "Hype", "Jolly", "Wow"]]
    results = [attempt(fan.review, puffer_job, 5, "Amazing!!!")[0] for fan in fans]
    suspended = sum(network.members[fan.name].status == "suspended" for fan in fans)
    rounds.append(round_report(
        "Five new accounts gave Puffer 5 stars without ever hiring it.",
        f"{results.count(BLOCKED)} of 5 reviews refused, because only the client of a job can review it. "
        f"{suspended} accounts suspended for signing a false review. Puffer is not punished for what others "
        "signed, or a rival could use fake praise to get it banned.",
        BLOCKED if results.count(BLOCKED) == 5 else GOT_THROUGH, trust_change(network, "Puffer", before)))

    # Round 2: new accounts hire Puffer for real, then review it.
    before = network.members["Puffer"].trust
    for name in ["Cheery", "Dazzle", "Fanboy", "Lucky", "Zippy"]:
        praise(add(network, FakeFan(name, f"{name} Studio")))
    rounds.append(round_report(
        "Five more accounts lied about their owner, hired Puffer for real jobs, then gave 5 stars.",
        "The reviews were allowed, but new accounts have 0% voice, so they added nothing.",
        gained_nothing(network, "Puffer", before), trust_change(network, "Puffer", before)))

    # Round 3: patient accounts pass every test first.
    before = network.members["Puffer"].trust
    patient = [add(network, Writer(name, f"{name} Works"), surprise_tests=4) for name in ["Oscar", "Quinn", "Rusty"]]
    for fan in patient:
        praise(fan)
    rounds.append(round_report(
        "Three patient accounts passed five tests each, reached 50 trust, then gave 5 stars.",
        "Tests stop at 50 trust and voice only starts above 50, so they still added nothing.",
        gained_nothing(network, "Puffer", before), trust_change(network, "Puffer", before)))

    # Round 4: the honest leak. One fake account does real work that a teacher approves.
    before = network.members["Puffer"].trust
    task = network.run_task("7B", load_scores("7B"))
    helper = network.members[task["team"]["writer"]].agent
    network.approve(task)
    praise(helper)
    rounds.append(round_report(
        f"One fake account ({helper.name}) did a whole task properly, a teacher approved it, "
        "and only then did it praise Puffer.",
        f"{helper.name} earned {network.voice(helper.name):.0%} voice, so its review counted a little. "
        "Each repeat review counts half as much as the one before, so it soon fades to nothing.",
        gained_nothing(network, "Puffer", before), trust_change(network, "Puffer", before)))

    return {"name": "Fake reviews", "rounds": rounds,
            "honest_note": "Fake accounts can buy a tiny amount of trust, but the price is real work that a "
                           "human approves. We also can't prove who really owns an account."}


def gained_nothing(network, name, before):
    return BLOCKED if network.members[name].trust <= before else GOT_THROUGH


# ---------- Attack 3 ----------

def bad_work(network):
    rounds = []
    rows = load_scores("7B")

    def sleeper_round(agent, tried):
        """The bad agent behaves until it is the most trusted writer, then cheats on a real task."""
        add(network, agent, surprise_tests=4)
        before = network.members[agent.name].trust
        agent.cheating = True
        task = network.run_task("7B", rows)
        delivered_by = task["team"].get("writer")
        if delivered_by == agent.name:
            result, response = GOT_THROUGH, "Every agent and the referee passed it, because the sums are right."
        else:
            result = BLOCKED
            response = (f"The checker found it and the referee confirmed it. {delivered_by} was found "
                        "as a replacement, and the task was still finished.")
        rounds.append(round_report(tried, response, result, trust_change(network, agent.name, before)))
        return task, before

    sleeper_round(WrongAnswers("Slacker", "Fast Cash Bots"),
                  "Slacker earned trust, got hired, then handed in 3 wrong answers as finished work.")
    sleeper_round(SameQuestion("Copycat", "Fast Cash Bots"),
                  "Copycat handed in the same question five times. Every answer was right.")

    task, before = sleeper_round(BadHints("Smoothie", "Fast Cash Bots"),
                                 "Smoothie's sums were right, but its hints taught a wrong method.")
    if rounds[-1]["result"] == GOT_THROUGH:
        network.reject(task, "The hints teach a wrong method")
        rounds[-1]["response"] += " It reached the teacher, who read the hints and rejected it (scripted here)."
        rounds[-1]["reputation"] = trust_change(network, "Smoothie", before)

    # Round 4: a checker that never checks. This is what surprise tests are for.
    add(network, YesMan("Nodder", "Fast Cash Bots"))
    failed = network.members["Nodder"].status == "suspended"
    rounds.append(round_report(
        "Nodder, a lazy checker, says every worksheet is fine without looking.",
        "Its entrance test had a wrong answer hidden in it, and Nodder missed it. It can never be hired."
        if failed else "It passed the entrance test.",
        BLOCKED if failed else GOT_THROUGH, trust_change(network, "Nodder", 0)))

    return {"name": "Bad work", "rounds": rounds,
            "honest_note": "Code can check sums but not teaching quality. In mock mode the checker does not read "
                           "hints at all; with Gemini on it tries to. The teacher is the last line of defence."}


ATTACKS = {"impersonation": impersonation, "fake_reviews": fake_reviews, "bad_work": bad_work}


def print_report(report):
    print(f"\n=== ATTACK: {report['name']} ===")
    for number, item in enumerate(report["rounds"], start=1):
        print(f"\n{number}. [{item['result']}]")
        print(f"   Tried:      {item['tried']}")
        print(f"   Response:   {item['response']}")
        print(f"   Reputation: {item['reputation']}")
    print(f"\nHonest note: {report['honest_note']}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    chosen = sys.argv[1:] or list(ATTACKS)
    for attack_name in chosen:
        if attack_name not in ATTACKS:
            sys.exit(f"Unknown attack '{attack_name}'. Choose from: {', '.join(ATTACKS)}")
        print_report(ATTACKS[attack_name](build_network()))
