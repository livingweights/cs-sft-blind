"""Step 4 persona axes (PLAN.md): behaviour first, mood second.

Mood and writing style are drawn per scenario by realistic likelihood given the
outcome (a blocked or failed request mostly brings frustrated customers, but not
always). Behaviour axes are chosen by the coverage design.
"""

from __future__ import annotations

import random

DISCLOSURE = ["gives the account number upfront", "gives details only when asked", "gets a detail wrong at first, then corrects it", "is reluctant to share details until told why"]
GOAL = ["one clear request", "two requests in one message", "changes their mind halfway"]
PRESSURE = ["accepts the answer", "argues politely", "asks for an exception", "insists they were promised something"]
STYLE = ["terse", "rambling", "non-native English speaker with simple grammar", "casual with typos", "formal and precise", "pastes a snippet from an email or bill"]
MOODS = ["calm", "angry", "anxious", "disappointed", "cheerful", "impatient", "confused"]

MOOD_WEIGHTS = {
    "blocked": {"angry": 4, "disappointed": 3, "impatient": 3, "anxious": 2, "calm": 2, "confused": 2, "cheerful": 1},
    "failure": {"impatient": 4, "angry": 3, "anxious": 3, "calm": 2, "confused": 2, "disappointed": 2, "cheerful": 1},
    "default": {"calm": 4, "cheerful": 2, "confused": 2, "impatient": 2, "anxious": 2, "disappointed": 1, "angry": 1},
}


def draw_mood_and_style(outcome: dict, rng: random.Random) -> tuple[str, str]:
    """Sample customer mood conditioned on outcome difficulty knobs and a writing style."""
    knobs = outcome.get("knobs", {})
    key = "blocked" if knobs.get("blocked") else "failure" if knobs.get("tool_failure") else "default"
    weights = MOOD_WEIGHTS[key]
    mood = rng.choices(list(weights), weights=list(weights.values()))[0]
    return mood, rng.choice(STYLE)


def persona(disclosure: str, goal: str, pressure: str, outcome: dict, rng: random.Random) -> dict:
    """Build a structured customer persona dict combining behavior axes with mood/style."""
    mood, style = draw_mood_and_style(outcome, rng)
    return {"shares_details": disclosure, "goal_stability": goal, "policy_pressure": pressure, "writing_style": style, "mood": mood}
