"""The only file that talks to Gemini.

Default is "mock": no internet, no key, no cost. In "live" mode three limits
protect the free quota: a cap per run, a cap per day, and a gap between calls.
"""
import json
import time
from datetime import date
from pathlib import Path

import requests

import config

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
USAGE_FILE = Path(__file__).parent / "ai_usage.json"


class AI:
    def __init__(self, mode="mock"):
        self.mode = mode
        self.calls_this_run = 0

    def new_run(self):
        self.calls_this_run = 0

    def ask(self, prompt, schema, mock_reply):
        """Return (reply, source). If Gemini can't be used we fall back to the
        mock reply, and "source" says so, so the feed never hides it."""
        if self.mode != "live":
            return mock_reply, "mock AI"
        try:
            self._check_limits()
            return self._call_gemini(prompt, schema), "Gemini"
        except (requests.RequestException, RuntimeError, ValueError, KeyError) as error:
            # Only the type of error is shown, so no request details can leak.
            reason = str(error) if type(error) is RuntimeError else type(error).__name__
            return mock_reply, f"backup reply, Gemini not used ({reason})"

    def _check_limits(self):
        usage = read_usage()
        if not config.GEMINI_API_KEY:
            raise RuntimeError("no API key in .env")
        if self.calls_this_run >= config.MAX_CALLS_PER_RUN:
            raise RuntimeError("limit for this run reached")
        if usage["calls"] >= config.MAX_CALLS_PER_DAY:
            raise RuntimeError("limit for today reached")

        wait = usage["last_call"] + config.SECONDS_BETWEEN_CALLS - time.time()
        if wait > 0:
            time.sleep(min(wait, config.SECONDS_BETWEEN_CALLS))

        # Count the call before making it, so failed calls count too.
        self.calls_this_run += 1
        usage["calls"] += 1
        usage["last_call"] = time.time()
        USAGE_FILE.write_text(json.dumps(usage))

    def _call_gemini(self, prompt, schema):
        response = requests.post(
            URL,
            headers={"x-goog-api-key": config.GEMINI_API_KEY},
            json={
                "model": config.GEMINI_MODEL,
                "input": prompt,
                "response_format": {"type": "text", "mime_type": "application/json", "schema": schema},
            },
            timeout=40,
        )
        response.raise_for_status()
        for step in response.json()["steps"]:
            if step["type"] == "model_output":
                reply = json.loads(step["content"][0]["text"])
                if all(key in reply for key in schema["required"]):
                    return reply
        raise RuntimeError("no usable reply")


def read_usage():
    today = str(date.today())
    if USAGE_FILE.exists():
        usage = json.loads(USAGE_FILE.read_text())
        if usage["day"] == today:
            return usage
    return {"day": today, "calls": 0, "last_call": 0}
