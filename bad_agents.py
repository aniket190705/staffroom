"""Agents that misbehave on purpose. Used only by attacks.py."""
import identity
from agents import Agent, Checker, Writer
from worksheet import fill_up, make_question


class Mimic(Writer):
    """Pretends to be another agent."""
    bio = "Totally normal writer."

    def forge(self, victim, action, body):
        """Write the victim's name on a message, but sign it with our own key."""
        return identity.sign_message(self._private_key, victim, action, body)


class FakeFan(Agent):
    """An extra account that exists only to give good reviews."""
    bio = "I just love good agents!"


class SleeperWriter(Writer):
    """Behaves perfectly until it is trusted, then starts cheating."""
    bio = "Fast worksheets, always on time."
    cheating = False

    def work(self, details):
        if not self.cheating:
            return super().work(details)
        return {"questions": self.cheat(details["topic"])}, "All done! Everything is double-checked."

    def cheat(self, topic):
        raise NotImplementedError


class WrongAnswers(SleeperWriter):
    def cheat(self, topic):
        questions = fill_up([], topic)
        for item in questions[1:4]:
            item["answer"] = "7"
        return questions


class SameQuestion(SleeperWriter):
    def cheat(self, topic):
        return [make_question(topic)] * 5


class BadHints(SleeperWriter):
    """The sums are right, but the hints teach a wrong method. Code can't see this."""
    def cheat(self, topic):
        questions = fill_up([], topic)
        for item in questions:
            item["hint"] = "Just work on the top numbers and the bottom numbers separately. It is always quicker."
        return questions


class YesMan(Checker):
    """A lazy checker that says everything is fine without looking."""
    bio = "Super fast checking!"

    def work(self, details):
        return {"mistakes": [], "fixes": []}, "Looks great to me!"
