"""The whole story in the terminal: teamwork first, then the three attacks.

Uses mock AI. Run it with:  python demo.py
"""
import sys

from attacks import ATTACKS, print_report
from scores import load_scores
from setup_network import build_network


def print_feed(network, start):
    for entry in network.feed[start:]:
        why = f"  ({entry['why']})" if entry["why"] else ""
        print(f"  {entry['who']:<9} {entry['what']}{why}")
        for row in entry["table"] or []:
            print(f"{'':14}- {row['name']:<8} trust {row['trust']:<5} {row['verdict']}")


def main():
    network = build_network()
    print("=== MEMBERS ===")
    for m in network.members.values():
        print(f"  {m.name:<8} trust {m.trust:<4} can: {m.skills[0]:<16} allowed: {m.permissions}  owner: {m.owner}")

    print("\n=== TEAMWORK: one task, three agents ===")
    start = len(network.feed)
    task = network.run_task("7B", load_scores("7B"))
    if task["status"] != "waiting":
        sys.exit("The task did not finish.")
    network.approve(task)  # in the web app, you press this button yourself
    print_feed(network, start)

    print(f"\n=== THE WORKSHEET: {task['pack']['topic']} ===")
    for number, q in enumerate(task["pack"]["questions"], start=1):
        print(f"  {number}. {q['question']}  [answer: {q['answer']}]")

    for attack in ATTACKS.values():
        print_report(attack(build_network()))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
