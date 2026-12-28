"""All the numbers and settings in one place, so they are easy to change."""
import os

from dotenv import load_dotenv

load_dotenv(override=True)  # .env wins over any key already saved in Windows

# --- AI settings ---
AI_MODE = os.getenv("AI_MODE", "mock")          # "mock" (default, free) or "live"
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = "gemini-3.5-flash-lite"
MAX_CALLS_PER_RUN = 3        # a normal run needs 2, so a bug can never use many
MAX_CALLS_PER_DAY = 100      # far below the free limit of 500
SECONDS_BETWEEN_CALLS = 7    # keeps us under 10 calls a minute

# --- Trust: slow to earn, fast to lose (scores go from 0 to 100) ---
ENTRANCE_TEST_POINTS = 30    # passing the first test
SURPRISE_TEST_POINTS = 5     # passing a later surprise test
MAX_TRUST_FROM_TESTS = 50    # tests alone can never take an agent above this
HUMAN_APPROVAL_POINTS = 15   # a teacher approved the finished work
REVIEW_POINTS_PER_STAR = 2   # 5 stars = +4, 1 star = -4, before weighting
BAD_WORK_POINTS = -35        # wrong work, or work the teacher rejected
MISSED_PROBLEM_POINTS = -10  # the checker passed work the teacher rejected
MIN_TRUST_TO_WORK = 20       # below this an agent is suspended and never hired

# --- What each skill needs permission for ---
PERMISSION_FOR_SKILL = {
    "analyse_scores": "read_scores",
    "write_worksheet": "write_content",
    "check_worksheet": "review_work",
}

# An agent can ask for these, but only a teacher can give them.
SENSITIVE_PERMISSIONS = ["read_scores"]

QUESTIONS_PER_SHEET = 5
STEP_DELAY = 0.7             # seconds between steps in the web app, so people can follow
