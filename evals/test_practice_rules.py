"""260 ways to write a rule, each with the exact condition it means (practice_rules.json).

Every correct check of a rule must be accepted. Most wrong ones (turned around, joined the wrong way, one limit
turned or left out) must be refused; when the words are too tangled to read, the AI's own reading stands.
Rules that let some rooms off, or are about rooms the data can't place, are in test_which_rooms.py.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path
from typing import Any, Iterator

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from first_occupant.left_out import unchecked
from first_occupant.rule_words import overlooked

RULES = json.loads((HERE / "practice_rules.json").read_text())
BEDS = ("queen_fits", "two_singles_fits")
OPPOSITE, TURNED = ({">=": "<", ">": "<=", "<=": ">", "<": ">="}, {">=": "<=", ">": "<", "<=": ">=", "<": ">"})
MOST = 0.89  # how many of the wrong checks have to be refused; 1188 of 1325 were on December 24, 2026


def limits(condition: dict[str, Any]) -> list[dict[str, Any]]:
    return [limit for group in ("all_of", "any_of") for part in condition.get(group, []) for limit in limits(part)] or [condition]


def opposite(condition: dict[str, Any]) -> dict[str, Any]:
    if "all_of" in condition: return {"any_of": [opposite(part) for part in condition["all_of"]]}
    if "any_of" in condition: return {"all_of": [opposite(part) for part in condition["any_of"]]}
    return {**condition, "value": not condition["value"]} if condition["metric"] in BEDS else {**condition, "op": OPPOSITE[condition["op"]]}


def joined_the_other_way(condition: dict[str, Any]) -> dict[str, Any]:
    return {"any_of": condition["all_of"]} if "all_of" in condition else {"all_of": condition["any_of"]} if "any_of" in condition else condition


def one_turned(condition: dict[str, Any], limit: dict[str, Any]) -> dict[str, Any]:
    for group in ("all_of", "any_of"):
        if group in condition: return {group: [one_turned(part, limit) for part in condition[group]]}
    if condition is not limit: return condition
    return {**condition, "value": not condition["value"]} if condition["metric"] in BEDS else {**condition, "op": TURNED[condition["op"]]}


def holds(condition: dict[str, Any], room: dict[str, Any]) -> bool:
    if "all_of" in condition: return all(holds(part, room) for part in condition["all_of"])
    if "any_of" in condition: return any(holds(part, room) for part in condition["any_of"])
    size, value = room[condition["metric"]], condition["value"]
    return {"==": size == value, ">=": size >= value, ">": size > value, "<=": size <= value, "<": size < value}[condition["op"]]


def check(rule: dict[str, Any], condition: dict[str, Any], mode: str = "pass_if") -> dict[str, Any]:
    return {"applies_to": rule["rooms"], **condition, "mode": mode, **({"only": rule["only"]} if rule["only"] else {})}


def wrong_checks(rule: dict[str, Any], pick: random.Random) -> Iterator[tuple[dict[str, Any], str]]:
    """The mistakes an AI makes with this rule, leaving out any that would give every made-up room the right answer after all."""
    means = rule["passes"]
    sizes = [limit["value"] for limit in limits(means) if limit["metric"] not in BEDS] or [100]
    rooms = [{limit["metric"]: pick.random() < 0.5 if limit["metric"] in BEDS else pick.choice(sizes) * pick.uniform(0.6, 1.4) for limit in limits(means)} for _ in range(400)]
    right = [[holds(reading, room) for room in rooms] for reading in (means, *(also for also in rule["also"] if {x["metric"] for x in limits(also)} <= rooms[0].keys()))]
    swapped = joined_the_other_way(means)
    for condition, mode in ((opposite(means), "pass_if"), (means, "flag_if"), (swapped, "pass_if"), (opposite(swapped), "flag_if"), *((one_turned(means, limit), "pass_if") for limit in limits(means))):
        if [holds(condition, room) == (mode == "pass_if") for room in rooms] not in right: yield condition, mode


def test_every_right_check_is_accepted() -> None:
    for rule in RULES:
        means = rule["passes"]
        parts = [means, *means.get("all_of", [])]  # the AI may send each limit on its own
        for sent in [check(rule, part) for part in parts] + [check(rule, opposite(part), "flag_if") for part in parts]:
            assert overlooked(rule["rule"], sent) is None, f"{rule['rule']} {sent}: {overlooked(rule['rule'], sent)}"
        assert unchecked(rule["rule"], [check(rule, means)]) is None, f"{rule['rule']}: {unchecked(rule['rule'], [check(rule, means)])}"


def test_most_wrong_checks_are_refused() -> None:
    pick, refused, wrong = random.Random(5), 0, 0
    for rule in RULES:
        for condition, mode in wrong_checks(rule, pick):
            wrong += 1; refused += overlooked(rule["rule"], check(rule, condition, mode)) is not None
        for left_out in rule["passes"].get("all_of", []):
            kept = [part for part in rule["passes"]["all_of"] if part is not left_out]
            wrong += 1; refused += unchecked(rule["rule"], [check(rule, part) for part in kept]) is not None
        if rule["only"]: assert overlooked(rule["rule"], check({**rule, "only": None}, rule["passes"])), f"{rule['rule']}: checked on every room"
    assert refused >= MOST * wrong, f"only {refused} of {wrong} wrong checks were refused"


if __name__ == "__main__":
    failed = 0
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            try: test()
            except AssertionError as e: failed += 1; print(f"FAIL {name}: {e}")
    print(f"{'FAIL' if failed else 'PASS'}: {failed} failed")
    raise SystemExit(1 if failed else 0)
