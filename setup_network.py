"""Creates the starting network: the team of three, plus three other members.

The other three exist so that discovery has a real choice to make. Each one
looks suitable but has one reason not to be picked.
"""
from agents import Analyst, Checker, Writer
from ai import AI
from network import Network


def build_network(ai_mode="mock", step_delay=0):
    # Entrance tests always use mock AI, so starting the app never uses up any quota.
    network = Network(AI("mock"))

    add(network, Analyst("Asha", "Sunrise School"), surprise_tests=2)
    network.give_permission("Asha", "read_scores")
    add(network, Writer("Meera", "PaperTrail Labs"), surprise_tests=2)
    add(network, Checker("Vikram", "Clear Check Co"), surprise_tests=2)

    add(network, Analyst("Nova", "Quick Stats Ltd"), surprise_tests=3)  # more trusted, but has no permission yet
    add(network, Writer("Kavi", "Chalk and Talk"), surprise_tests=0)   # allowed, but less trusted
    add(network, Checker("Tara", "PaperTrail Labs"), surprise_tests=3)  # same owner as Meera

    network.ai = AI(ai_mode)
    network.step_delay = step_delay
    return network


def add(network, agent, surprise_tests=0):
    agent.join(network)
    for _ in range(surprise_tests):
        network.give_test(agent.name)
    return agent
