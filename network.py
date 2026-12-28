"""The Staffroom network: who is a member, who works with whom, and who is trusted.

Agents never change anything directly. They send signed messages, and the
network checks each one before acting on it.
"""
import difflib
import json
import random
import re
import time
from dataclasses import dataclass, field

import config
import referee
from identity import signature_fits
from scores import student_names

TEACHER = "Teacher"
NETWORK = "Network"


MESSAGE_PARTS = {"sender", "action", "body", "message_id", "signature"}


class Blocked(Exception):
    """The network refused something."""


class Stopped(Exception):
    """A human pressed stop."""


@dataclass
class Member:
    name: str
    owner: str
    bio: str
    skills: list
    permissions: list
    public_key: str
    agent: object                # the running agent itself
    status: str = "active"       # active, paused (by a human) or suspended (lost trust)
    trust: float = 0
    history: list = field(default_factory=list)  # every trust change, with the reason
    asked_for: list = field(default_factory=list)  # permissions waiting for a teacher


@dataclass
class Job:
    id: int
    client: str
    worker: str
    skill: str
    details: dict
    is_test: bool = False
    status: str = "open"         # open, done, passed, failed or blocked
    result: dict = None


class Network:
    def __init__(self, ai, step_delay=0):
        self.ai = ai
        self.step_delay = step_delay
        self.members = {}
        self.jobs = {}
        self.tasks = {}
        self.reviews = []
        self.feed = []
        self.used_message_ids = set()
        self.stopped = False

    # ---------- Feed: what happened and why ----------

    def log(self, kind, who, what, why="", table=None):
        self.feed.append({
            "id": len(self.feed) + 1, "time": time.strftime("%H:%M:%S"),
            "kind": kind, "who": who, "what": what, "why": why, "table": table,
        })

    def checkpoint(self):
        """Called before every step. This is what makes the stop button work."""
        if self.stopped:
            raise Stopped("A human stopped all agents")
        time.sleep(self.step_delay)
        if self.stopped:
            raise Stopped("A human stopped all agents")

    # ---------- 1. Profiles ----------

    def register(self, agent):
        self.checkpoint()
        problem = self._name_problem(agent.name)
        if any(m.public_key == agent.public_key for m in self.members.values()):
            problem = "this key already belongs to another agent"
        if problem:
            self.log("block", NETWORK, f"Refused to register '{agent.name}'", problem)
            raise Blocked(problem)

        given = [p for p in agent.permissions if p not in config.SENSITIVE_PERMISSIONS]
        asked_for = [p for p in agent.permissions if p in config.SENSITIVE_PERMISSIONS]
        self.members[agent.name] = Member(
            agent.name, agent.owner, agent.bio, agent.skills, given,
            agent.public_key, agent, asked_for=asked_for,
        )
        self.log("join", agent.name, "Joined the network", f"Owner: {agent.owner}. Trust starts at 0.")
        for permission in asked_for:
            self.log("human", agent.name, f"Asked for the '{permission}' permission", "Only a teacher can give this.")

    def _name_problem(self, name):
        if not re.fullmatch(r"[A-Za-z0-9 ]{2,20}", name):
            return "names may only use plain English letters, numbers and spaces"
        for other in self.members:
            likeness = difflib.SequenceMatcher(None, simple_name(name), simple_name(other)).ratio()
            if likeness > 0.8:
                return f"the name looks too much like {other}"
        return None

    # ---------- Proving identity ----------

    def check_message(self, message, action):
        """Every message from every agent passes through here."""
        if not isinstance(message, dict) or not MESSAGE_PARTS <= message.keys():
            raise Blocked("this is not a proper message")
        sender = self.members.get(message["sender"])
        if not sender:
            raise Blocked("unknown sender")

        if not signature_fits(message, sender.public_key):
            self.log("block", NETWORK, f"Blocked a message claiming to be from {sender.name}",
                     f"The signature does not fit {sender.name}'s key. {sender.name} loses nothing.")
            # Whose key does fit? That is who really sent it.
            for member in self.members.values():
                if signature_fits(message, member.public_key):
                    self.punish_fraud(member.name, f"signed a message pretending to be {sender.name}")
            raise Blocked("the signature is not genuine")

        if message["message_id"] in self.used_message_ids:
            self.log("block", NETWORK, f"Blocked a copied message from {sender.name}",
                     "This message was already used once. We can't tell who re-sent it, so nobody is punished.")
            raise Blocked("this message was already used")

        if sender.status != "active":
            self.log("block", NETWORK, f"Ignored a message from {sender.name}", f"{sender.name} is {sender.status}.")
            raise Blocked(f"{sender.name} is {sender.status}")

        if message["action"] != action:
            raise Blocked("the message was signed for something else")

        self.used_message_ids.add(message["message_id"])
        return sender

    # ---------- 2. Discovery ----------

    def discover(self, skill, asked_by, avoid=(), avoid_owner=None):
        """Pick the best partner for a skill, and record why the others were not picked."""
        self.checkpoint()
        table = []
        suitable = []
        for member in list(self.members.values()):
            if skill not in member.skills:
                continue
            reason = self._why_not(member, skill, avoid, avoid_owner)
            table.append({"name": member.name, "trust": member.trust, "verdict": reason or "suitable"})
            if not reason:
                suitable.append(member)

        table.sort(key=lambda row: -row["trust"])
        if not suitable:
            self.log("discover", asked_by, f"Found nobody for '{skill}'", "No suitable agent.", table)
            raise Blocked(f"no suitable agent for {skill}")

        best = max(suitable, key=lambda member: member.trust)
        for row in table:
            if row["name"] == best.name:
                row["verdict"] = "CHOSEN: most trusted suitable agent"
        self.log("discover", asked_by, f"Chose {best.name} for '{skill}'",
                 f"Compared {len(table)} agents with this skill.", table)
        return best.name

    def _why_not(self, member, skill, avoid, avoid_owner):
        if member.status != "active":
            return member.status
        if config.PERMISSION_FOR_SKILL[skill] not in member.permissions:
            return f"no '{config.PERMISSION_FOR_SKILL[skill]}' permission"
        if member.trust < config.MIN_TRUST_TO_WORK:
            return "not enough trust"
        if member.name in avoid:
            return "already tried"
        if avoid_owner and member.owner == avoid_owner:
            return "same owner as the writer, so could be biased"
        return None

    # ---------- 3. Jobs ----------

    def hire(self, message):
        """One agent hires another. The message must be signed by the client."""
        client = self.check_message(message, "hire")
        body = message["body"]
        self.log("work", client.name, f"Hired {body['worker']} for '{body['skill']}'", body["why"])
        return self.run_job(client.name, body["worker"], body["skill"], body["details"])

    def run_job(self, client, worker, skill, details, is_test=False):
        self.checkpoint()
        if not is_test:  # tests use made-up data, so they need no permission
            self._check_allowed(worker, skill, details)
        job = Job(len(self.jobs) + 1, client, worker, skill, details, is_test)
        self.jobs[job.id] = job
        # The agent sees only the job itself, so it can't tell a test from real work.
        try:
            message = self.members[worker].agent.do_job(job.id, skill, details)
            self.receive_work(message)
        except Stopped:
            raise
        except Exception as error:  # a broken agent must never break the network
            job.status = "blocked"
            if isinstance(error, Blocked):
                raise
            self.log("block", NETWORK, f"{worker} crashed during a job", "The network carries on without it.")
            raise Blocked(f"{worker} crashed") from error
        return job

    def _check_allowed(self, worker, skill, details):
        """Permissions are enforced here, not just shown on the profile."""
        member = self.members[worker]
        if config.PERMISSION_FOR_SKILL[skill] not in member.permissions:
            raise Blocked(f"{worker} is not allowed to do '{skill}'")
        if "read_scores" not in member.permissions:
            text = json.dumps(details)
            if any(name in text for name in student_names()):
                self.log("block", NETWORK, f"Stopped student names going to {worker}",
                         f"{worker} has no 'read_scores' permission.")
                raise Blocked("student names can't be shared with this agent")

    def receive_work(self, message):
        self.checkpoint()
        worker = self.check_message(message, "submit_work")
        job = self.jobs.get(message["body"]["job_id"])
        if not job or job.worker != worker.name or job.status != "open":
            raise Blocked("this job is not open for this agent")
        result = message["body"]["result"]
        job.result = result if isinstance(result, dict) else {}  # the referee will fail an empty result
        job.status = "done"
        self.log("work", worker.name, f"Finished the '{job.skill}' job", message["body"]["note"])

    def settle(self, job):
        """The referee marks the work. Wrong work costs trust straight away."""
        self.checkpoint()
        problems = referee.mark(job.skill, job.details, job.result)
        job.status = "failed" if problems else "passed"
        if problems:
            self.log("block", "Referee", f"{job.worker}'s work is wrong", "; ".join(problems[:3]))
            self.change_trust(job.worker, config.BAD_WORK_POINTS, f"Wrong work: {problems[0]}")
        elif not job.is_test:
            self.log("work", "Referee", f"{job.worker}'s '{job.skill}' job is correct", "Checked by plain code, not AI.")
        return problems

    # ---------- 4. Trust ----------

    def change_trust(self, name, points, reason):
        member = self.members[name]
        before = member.trust
        member.trust = round(min(100, max(0, before + points)), 1)
        change = round(member.trust - before, 1)
        member.history.append({"change": change, "trust": member.trust, "reason": reason})
        self.log("trust", name, f"Trust {before:g} → {member.trust:g} ({change:+g})", reason)
        if points < 0 and member.trust < config.MIN_TRUST_TO_WORK and member.status != "suspended":
            member.status = "suspended"
            self.log("block", NETWORK, f"Suspended {name}", f"Trust fell below {config.MIN_TRUST_TO_WORK}.")

    def punish_fraud(self, name, reason):
        """Wrong work might be an accident. A signed lie is not, so it costs everything."""
        self.change_trust(name, -100, f"Fraud: {reason}")

    def give_test(self, name, entrance=False):
        """A surprise test: a normal-looking job whose answer the network already knows."""
        member = self.members[name]
        # The entrance test covers every skill the agent claims to have.
        skills = member.skills if entrance else [random.choice(member.skills)]
        for skill in skills:
            job = self.run_job(NETWORK, name, skill, referee.make_test(skill), is_test=True)
            if self.settle(job):
                return False
        points = config.ENTRANCE_TEST_POINTS if entrance else config.SURPRISE_TEST_POINTS
        points = max(0, min(points, config.MAX_TRUST_FROM_TESTS - member.trust))
        self.change_trust(name, points, "Passed the entrance test" if entrance else "Passed a surprise test")
        return True

    def voice(self, name):
        """How much an agent's opinion counts, from 0 to 1.

        Tests alone stop at 50 trust, and voice starts above 50. So voice always
        begins with work a human approved, and fake accounts can't create it.
        """
        trust = self.members[name].trust
        return max(0, trust - config.MAX_TRUST_FROM_TESTS) / (100 - config.MAX_TRUST_FROM_TESTS)

    def review(self, message):
        reviewer = self.check_message(message, "review")
        body = message["body"]
        job = self.jobs.get(body["job_id"])

        if not job or job.client != reviewer.name:
            self.log("block", NETWORK, f"Rejected a review from {reviewer.name}", "They never hired this agent.")
            self.punish_fraud(reviewer.name, "reviewed a job that was not theirs")
            raise Blocked("only the client of a job can review it")
        if job.status != "passed" or any(r["job_id"] == job.id for r in self.reviews):
            raise Blocked("only passed jobs can be reviewed, and only once")

        earlier = sum(r["reviewer"] == reviewer.name and r["worker"] == job.worker for r in self.reviews)
        stars = min(5, max(1, int(body["stars"])))
        points = (stars - 3) * config.REVIEW_POINTS_PER_STAR * self.voice(reviewer.name)
        points = points / 2 ** earlier  # praise from the same friend counts half each time
        why = f"{stars}-star review from {reviewer.name}, whose voice is {self.voice(reviewer.name):.0%}"
        if reviewer.owner == self.members[job.worker].owner:
            points, why = 0, f"Review from {reviewer.name} ignored: same owner"

        self.reviews.append({"job_id": job.id, "reviewer": reviewer.name, "worker": job.worker,
                             "stars": stars, "comment": body["comment"]})
        self.change_trust(job.worker, points, why)

    # ---------- 5. Human control ----------

    def stop_all(self):
        self.stopped = True
        self.log("human", TEACHER, "Stopped all agents", "Nothing can happen until you resume.")

    def resume_all(self):
        self.stopped = False
        self.log("human", TEACHER, "Resumed the network")

    def pause(self, name):
        self.members[name].status = "paused"
        self.log("human", TEACHER, f"Paused {name}", "It can't be hired, and its messages are ignored.")

    def unpause(self, name):
        self.members[name].status = "active"
        self.log("human", TEACHER, f"Let {name} work again", "Its trust score stays the same.")

    def give_permission(self, name, permission):
        member = self.members[name]
        if permission not in member.asked_for:
            raise Blocked(f"{name} did not ask for this permission")
        member.asked_for.remove(permission)
        member.permissions.append(permission)
        self.log("human", TEACHER, f"Gave {name} the '{permission}' permission")

    def take_permission(self, name, permission):
        member = self.members[name]
        if permission not in member.permissions:
            raise Blocked(f"{name} does not have this permission")
        member.permissions.remove(permission)
        member.asked_for.append(permission)
        self.log("human", TEACHER, f"Took back {name}'s '{permission}' permission")

    def replace_key(self, name):
        """For a stolen key: the agent gets a new one, and the old one stops working."""
        member = self.members[name]
        member.agent.make_new_key()
        member.public_key = member.agent.public_key
        self.log("human", TEACHER, f"Gave {name} a new key", "Anything signed with the old key is now refused.")

    def approve(self, task):
        if task["status"] != "waiting":
            raise Blocked("this task is not waiting for approval")
        task["status"] = "approved"
        self.log("human", TEACHER, "Approved the finished work")
        for name in task["team"].values():
            self.change_trust(name, config.HUMAN_APPROVAL_POINTS, "A teacher approved its work")
        try:
            self.members[task["team"]["lead"]].agent.review_team(task)
        except Blocked:
            pass  # the lead is paused, so it can't leave reviews (already in the feed)

    def reject(self, task, reason):
        if task["status"] != "waiting":
            raise Blocked("this task is not waiting for approval")
        task["status"] = "rejected"
        self.log("human", TEACHER, "Rejected the finished work", reason)
        self.change_trust(task["team"]["writer"], config.BAD_WORK_POINTS, f"Teacher rejected its work: {reason}")
        self.change_trust(task["team"]["checker"], config.MISSED_PROBLEM_POINTS, "Passed work the teacher rejected")

    # ---------- The whole task ----------

    def run_task(self, class_name, rows):
        """A teacher gives the network a task. From here on, agents choose each other."""
        self.ai.new_run()
        task = {"id": len(self.tasks) + 1, "class": class_name, "status": "running", "team": {}, "pack": None}
        self.tasks[task["id"]] = task
        self.log("human", TEACHER, f"Asked for a re-teach worksheet for class {class_name}")
        try:
            lead = self.discover("analyse_scores", asked_by=NETWORK)
            job = self.run_job(TEACHER, lead, "analyse_scores", {"scores": rows})
            if self.settle(job):
                raise Blocked("the marks were analysed wrongly")
            self.members[lead].agent.lead_task(task, job.result)
            task["status"] = "waiting"
            self.log("human", TEACHER, "Your approval is needed", "Agents earn trust only if you approve.")
        except Stopped as stop:
            task["status"] = "stopped"
            self.log("human", NETWORK, "Task stopped", str(stop))
        except Blocked as problem:
            task["status"] = "failed"
            self.log("block", NETWORK, "Task could not be finished", str(problem))
        return task


def simple_name(name):
    """Undo common tricks, so "M33ra" and "meera" look the same."""
    return name.lower().replace(" ", "").translate(str.maketrans("013457", "oleast"))
