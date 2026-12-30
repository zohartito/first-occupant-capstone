"""The exam's answer keys were written on December 6 to 8 and stay as they are.

Since then the reader redraws walls whose saved faces were joined to the wrong corners, so a few rooms measure differently. remeasured_rooms.json lists
every room that this moves across a limit in a key, with its size then and now. For those rooms, and no others, the exam takes today's size.
evals/test_answer_keys.py puts the old sizes back and checks that every key then comes out exactly as it was written.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterator

from first_occupant.store import load_version_data
from first_occupant.tools import run_check

ROOMS: dict[str, dict[str, dict[str, list[Any]]]] = json.loads((Path(__file__).parent / "remeasured_rooms.json").read_text())["rooms"]


def failing(expected: dict[str, Any], version_data: dict[str, Any]) -> set[str]:
    """The rooms that fail a key's own check."""
    def bare(part: dict[str, Any]) -> dict[str, Any]:
        return {k: [bare(p) for p in part[k]] for k in ("all_of", "any_of") if k in part} or {"metric": part["metric"], "op": part["op"], "value": part.get("value", part.get("value_exact"))}
    res = run_check({"applies_to": expected["applies_to"], **bare(expected)}, version_data, "key", mode=expected.get("mode", "pass_if"))
    if "error" in res: raise ValueError(res["error"])
    return {room for room, ok in res["verdicts"].items() if ok is False}


def key_today(truth: dict[str, Any] | None, version: str, expected: dict[str, Any]) -> dict[str, Any] | None:
    """An answer key with today's verdict for the remeasured rooms."""
    if not truth or not (moved := ROOMS.get(version)) or expected.get("applies_to") == "building": return truth
    ids = sorted(set(truth["failing_ids"]) - moved.keys() | failing(expected, load_version_data(version)) & moved.keys())
    return {**truth, "failing_ids": ids, "fail": len(ids)}


def room_keys(case: Any) -> Iterator[tuple[str, dict[str, Any], dict[str, Any]]]:
    """Every (version, expected check, answer) about rooms in a saved question."""
    if isinstance(case, list):
        for part in case: yield from room_keys(part)
    elif isinstance(case, dict):
        spec = case.get("expected_spec")
        if spec and spec["applies_to"] != "building":
            yield from ((v, spec, t) for v, t in (case.get("per_version_truth") or {}).items() if t.get("failing_ids") is not None)
        if case.get("version_truth") and case["applies_to"] != "building": yield from ((v, case, t) for v, t in case["version_truth"].items())
        if "v29_failing_ids" in case: yield "v29", case, {"measured": case["v29_measured"], "fail": case["v29_fail"], "failing_ids": case["v29_failing_ids"]}
        for part in case.values(): yield from room_keys(part)
