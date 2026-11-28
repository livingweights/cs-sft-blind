"""Step 4 coverage design (PLAN.md).

Pairwise coverage over the axes that change what the agent must do:
  outcome (task x outcome, which fixes the difficulty knobs), how details are
  shared, goal stability, policy pressure.
A rule list removes impossible pairs, so the knobs and the persona never
contradict each other. Mood and writing style are then drawn per scenario by
realistic likelihood (sft.personas).
"""

from __future__ import annotations

import itertools
import random

from sft import personas


def allowed(outcome: dict, disclosure: str, goal: str, pressure: str) -> bool:
    """Return True if a (disclosure, goal, pressure) persona cell matches outcome knobs."""
    k = outcome.get("knobs", {})
    upfront = disclosure == personas.DISCLOSURE[0]
    if k.get("missing_details") and upfront:
        return False  # a missing detail cannot be given upfront
    if not k.get("missing_details") and not upfront and disclosure != personas.DISCLOSURE[2]:
        return False  # nothing is missing, so the customer volunteers details (or gets one wrong first)
    if bool(k.get("multi_request")) != (goal != personas.GOAL[0]):
        return False  # two requests or a change of mind exists only when the outcome says so
    if not k.get("blocked") and pressure in personas.PRESSURE[2:]:
        return False  # asking for an exception only makes sense when something is refused
    return True


def pairwise(outcomes: list[tuple[dict, dict]], seed: int = 0) -> list[dict]:
    """Greedy pairwise covering array over (outcome, disclosure, goal, pressure) under `allowed`."""
    rng = random.Random(seed)
    axes = [list(range(len(outcomes))), personas.DISCLOSURE, personas.GOAL, personas.PRESSURE]

    def ok(combo) -> bool:
        return allowed(outcomes[combo[0]][1], combo[1], combo[2], combo[3])

    feasible = [c for c in itertools.product(*axes) if ok(c)]
    needed = set()
    for c in feasible:
        for i, j in itertools.combinations(range(4), 2):
            needed.add((i, c[i], j, c[j]))
    chosen: list[tuple] = []
    rng.shuffle(feasible)
    while needed:
        best = max(feasible, key=lambda c: sum((i, c[i], j, c[j]) in needed for i, j in itertools.combinations(range(4), 2)))
        gain = [(i, best[i], j, best[j]) for i, j in itertools.combinations(range(4), 2)]
        if not any(g in needed for g in gain):
            break
        chosen.append(best)
        needed -= set(gain)
    return [
        {"task": outcomes[c[0]][0], "outcome": outcomes[c[0]][1], "disclosure": c[1], "goal": c[2], "pressure": c[3]}
        for c in chosen
    ]


def grid_for_catalog(catalog: dict, seed: int = 0) -> list[dict]:
    """Generate a pairwise covering array of persona cells paired with catalog outcomes."""
    outcomes = [(t, o) for t in catalog["tasks"] if not t.get("problems") for o in t["outcomes"]]
    cells = pairwise(outcomes, seed)
    rng = random.Random(seed + 1)
    for cell in cells:
        cell["persona"] = personas.persona(cell["disclosure"], cell["goal"], cell["pressure"], cell["outcome"], rng)
    return cells


# --------------------------------------------------------------------------- scale-up sizing (SCALE_PLAN.md stage 3)

DIFFICULTY_MIX = {1: 0.10, 2: 0.20, 3: 0.30, 4: 0.25, 5: 0.15}
MIN_PER_OUTCOME = 3
MAX_SAME_CELL = 3  # same (task, outcome, disclosure, goal, pressure); persona mood/style still differ


def _cell_key(c: dict) -> tuple:
    return (c["task"]["task_id"], c["outcome"]["outcome_id"], c["disclosure"], c["goal"], c["pressure"])


def balanced_grid(catalog: dict, target: int, seed: int = 0) -> list[dict]:
    """Pairwise cover first, then top up to `target` cells.

    Guarantees: the full pairwise cover is kept (or its first `target` cells if larger);
    every outcome gets at least MIN_PER_OUTCOME cells when the target allows; the rest is
    filled towards DIFFICULTY_MIX, preferring the least-used outcomes. Extra cells come from
    pairwise covers built with other seeds, so they are always feasible combinations, and
    each gets its own persona draw.
    """
    from sft.tasks import difficulty

    base = grid_for_catalog(catalog, seed)
    pool: list[dict] = []
    s = seed
    while len(pool) < 4 * target and s < seed + 4000:
        s += 100
        pool.extend(grid_for_catalog(catalog, s))
    chosen = base[:target]
    counts_key: dict[tuple, int] = {}
    counts_out: dict[str, int] = {}
    counts_lvl: dict[int, int] = {}

    def take(c: dict) -> None:
        chosen.append(c) if c not in chosen else None
        k = _cell_key(c)
        counts_key[k] = counts_key.get(k, 0) + 1
        o = c["outcome"]["outcome_id"]
        counts_out[o] = counts_out.get(o, 0) + 1
        lv = difficulty(c["outcome"].get("knobs", {}))
        counts_lvl[lv] = counts_lvl.get(lv, 0) + 1

    seeded = list(chosen)
    chosen = []
    for c in seeded:
        take(c)
    all_outcomes = {(t["task_id"], o["outcome_id"]) for t in catalog["tasks"] if not t.get("problems") for o in t["outcomes"]}
    rng = random.Random(seed + 7)
    rng.shuffle(pool)

    def usable(c: dict) -> bool:
        return counts_key.get(_cell_key(c), 0) < MAX_SAME_CELL

    # 1. minimum per outcome
    for _, oid in sorted(all_outcomes):
        for c in pool:
            if len(chosen) >= target or counts_out.get(oid, 0) >= MIN_PER_OUTCOME:
                break
            if c["outcome"]["outcome_id"] == oid and usable(c) and c not in chosen:
                take(c)
    # 2. difficulty quotas over the remaining slots
    levels_present = {difficulty(c["outcome"].get("knobs", {})) for c in pool + chosen}
    mix = {lv: w for lv, w in DIFFICULTY_MIX.items() if lv in levels_present}
    norm = sum(mix.values()) or 1.0
    quota = {lv: w / norm * target for lv, w in mix.items()}
    while len(chosen) < target:
        lv = max(quota, key=lambda x: quota[x] - counts_lvl.get(x, 0))
        cands = [c for c in pool if c not in chosen and usable(c) and difficulty(c["outcome"].get("knobs", {})) == lv]
        if not cands:
            quota.pop(lv)
            if not quota:
                break
            continue
        take(min(cands, key=lambda c: counts_out.get(c["outcome"]["outcome_id"], 0)))
    return chosen


def grid_summary(cells: list[dict]) -> dict:
    """Summarize scenario grid distribution across difficulty levels, outcomes, and blocked share."""
    from collections import Counter

    from sft.tasks import difficulty

    return {
        "cells": len(cells),
        "by_difficulty": dict(sorted(Counter(difficulty(c["outcome"].get("knobs", {})) for c in cells).items())),
        "outcomes": len({c["outcome"]["outcome_id"] for c in cells}),
        "min_per_outcome": min(Counter(c["outcome"]["outcome_id"] for c in cells).values()) if cells else 0,
        "blocked_share": round(sum(bool(c["outcome"].get("knobs", {}).get("blocked")) for c in cells) / max(1, len(cells)), 2),
    }
