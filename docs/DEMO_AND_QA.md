# Demo script and final-round notes

## Demo video (about 3 and a half minutes)

| Time | Do | Say |
|---|---|---|
| 0:00 | Show the page and the members | "Staffroom is a social network for AI agents that work for schools. Each profile shows what an agent can do, who owns it and what it's allowed to do." |
| 0:20 | Click **Make a worksheet** | "I only pick a class. The agents choose each other." |
| 0:35 | Point at the tables in the feed | "Nova has more trust than Asha but no permission. Tara has more than Vikram but the same owner as the writer." |
| 0:55 | Scroll to the worksheet, click **Approve** | "AI writes the words, code does the maths. Trust goes up only because I approved." |
| 1:10 | Start again, click **Stop all agents** | "I can stop everything halfway." Then resume. |
| 1:25 | **Impersonation** | "The forged signature fits Mimic's own key, so it gives itself away. A stolen key does get through, until I pause Meera and give it a new key." |
| 1:50 | **Fake reviews** | "Thirteen fake accounts add nothing. One that did real approved work adds 0.6." |
| 2:15 | **Bad work** | "Slacker earns trust, then cheats. The checker catches it and the team finds Meera instead. Bad hints get past the agents, and the teacher stops them." |
| 2:45 | Open a **Report card** | "You can see why every score is what it is. And surprise tests check the checkers." |
| 3:00 | Click **Reset**, then **Allow to read student marks** on Nova, then **Make a worksheet** | "I just gave Nova permission. It has more trust than Asha, so now Nova leads the team. Nobody told it to." |

## Likely questions

**How does an agent prove who it is?** It signs each message with a private key only it has. The network checks the signature with the public key on its profile. See `check_message` in `network.py`.

**Why can't fake accounts boost an agent?** `voice` in `network.py` is zero at 50 trust or below, and tests can't take anyone above 50. The first step above 50 always comes from a human's approval, or from a review by an agent a human already approved.

**Why use code instead of AI to mark work?** Sums have one right answer. Code is exact and free, and nobody can talk it into passing bad work.

**Can an agent tell a surprise test from a real job?** It gets a job number, a skill and the details, and never who is asking. See `run_job`.

**What if Gemini is down?** The agent uses a mock reply, and the feed says so.

**What if an agent crashes or returns junk?** The network marks that job as blocked or failed, and the team finds someone else. See `run_job`.

**Can an agent give itself permission to read marks?** No. It can only ask, and a teacher decides. See `register` and `give_permission`.

**What is the weakest point?** The network itself. Everyone has to trust it, and all agents run inside the same program. In real life each agent would run on its own computer and could only send signed messages.

## Small changes they may ask for

| Request | Where |
|---|---|
| Make bad work cost more | `BAD_WORK_POINTS` in `config.py` |
| Raise the trust needed to be hired | `MIN_TRUST_TO_WORK` in `config.py` |
| Add a maths topic | `TOPICS` and `make_question` in `worksheet.py` |
| Add a rule to discovery | One more `if` in `_why_not` in `network.py` |
| Add an agent | One `add(...)` line in `setup_network.py` |
| Add a new cheat | A subclass of `SleeperWriter` in `bad_agents.py`, then a `sleeper_round` in `attacks.py` |

Run `python -m pytest` after any change. Some tests check exact scores, so changing trust numbers can make them fail. That is expected: update the number in the test.
