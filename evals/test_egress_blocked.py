"""Checks that a home does not count as reaching the street or a lift when something stands across its way, or when nobody looked.

Small made-up plans test each case. The last test reads P3's real v55 plan data (read only) and is skipped without it.

Run: python3 evals/test_egress_blocked.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B))

from first_occupant.tools import evidence_gate, run_check
from routes import load_route_data, summarize_v55_routes

V55_PLAN = Path.home() / "projects/Fall 2026/302A/P3/massing/2026-11-30-v55/build/variants/v55/v7_input.json"
S093 = {"applies_to": "building", "metric": "all_units_continuous_egress_to_row", "op": "==", "value": True}
WALK = {"name": "front walk", "building": "A1", "level": 1, "pts": [[100.0, 720.0], [100.0, 702.0]]}


def thing(key: str, cat: str, x0: float, y0: float, x1: float, y1: float, z0: float, z1: float) -> dict[str, Any]:
    return {"key": key, "cat": cat, "prisms": [{"pts": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]], "holes": [], "z0": z0, "z1": z1}]}


FLOOR = thing("floor", "home", 80, 700, 120, 740, -1.0, 0.0)
GUARD = thing("guard top rail", "frame", 95, 724, 105, 724.5, 3.4, 3.5)


def outline(key: str, cat: str, pts: list[list[float]], holes: list[list[list[float]]] | None = None) -> dict[str, Any]:
    return {"key": key, "cat": cat, "prisms": [{"pts": pts, "holes": holes or [], "z0": 0.0, "z1": 8.0}]}


def summary(things: list[dict[str, Any]] | None, paths: list[dict[str, Any]] | None = None, **changes: Any) -> dict[str, Any]:
    """One home whose door is at (100, 730) and whose entry route runs south to a walk that ends on Melrose."""
    home = {"name": "H1", "building": "A1", "level": 1, "door": [100.0, 730.0], "entry_route": [[100.0, 730.0], [100.0, 720.0]]}
    data: dict[str, Any] = {"levels": {"1": 0.0}, "homes": [home], "paths": paths or [WALK]}
    if things is not None:
        data["things"] = things
    data.update(changes)
    return summarize_v55_routes(data)


def assert_blocked(s: dict[str, Any], by: list[str]) -> None:
    assert s["homes_with_continuous_egress_to_row"] == 0
    assert s["all_units_continuous_egress_to_row"] is False
    assert s["home_egress"]["H1"] == {"status": "blocked", "in_the_way": by, "beside_the_line": []}


def assert_unmeasured(s: dict[str, Any]) -> None:
    assert s["homes_with_continuous_egress_to_row"] is None
    assert s["all_units_continuous_egress_to_row"] is None
    assert s["home_egress"]["H1"]["status"] == "unmeasured"
    assert s["homes_egress_unmeasured"] == 1


def test_guard_across_entry_route_blocks_the_home() -> None:
    assert_blocked(summary([FLOOR, GUARD]), ["guard top rail"])


def test_low_curb_across_entry_route_blocks_the_home() -> None:
    assert_blocked(summary([FLOOR, thing("curb", "parapet", 95, 724, 105, 724.5, 0.0, 0.5)]), ["curb"])


def test_obstacle_on_the_shared_walk_blocks_the_home() -> None:
    assert_blocked(summary([FLOOR, thing("wall", "core", 95, 710, 105, 711, 0.0, 8.0)]), ["wall"])


def test_glass_wall_and_shoulder_height_bar_block_the_home() -> None:
    assert_blocked(summary([thing("glass", "glass", 95, 724, 105, 724.1, 0.0, 9.0)]), ["glass"])
    assert_blocked(summary([thing("bar", "frame", 95, 724, 105, 724.1, 5.5, 6.0)]), ["bar"])


def test_heights_are_measured_from_the_home_s_own_floor() -> None:
    home = {"name": "H1", "building": "A1", "level": 2, "door": [100.0, 730.0], "entry_route": [[100.0, 730.0], [100.0, 720.0]]}
    stair = {"name": "stair", "top_level": 2, "bottom_level": 1, "top_point": [100.0, 720.0], "bottom_point": [100.0, 720.0]}
    up = {"homes": [home], "flights": [stair], "levels": {"1": 0.0, "2": 16.0}}
    assert_blocked(summary([thing("guard up", "frame", 95, 724, 105, 724.5, 19.4, 19.5)], **up), ["guard up"])
    assert_unmeasured(summary([GUARD], **up))


def test_outline_with_a_hole_and_outline_met_at_its_corners() -> None:
    ring = [[90, 701], [110, 701], [110, 735], [90, 735]]
    hole = [[91, 701.5], [109, 701.5], [109, 734], [91, 734]]
    assert_unmeasured(summary([outline("ring wall", "core", ring, [hole])]))
    diamond = [[100, 728], [101, 727.5], [100, 727], [99, 727.5]]
    assert_blocked(summary([outline("diamond post", "frame", diamond)]), ["diamond post"])


def test_running_along_a_face_is_not_crossing_on_either_side() -> None:
    for x0, x1 in ((100, 101), (99, 100)):
        s = summary([thing("wall beside", "home", x0, 722, x1, 728, 0.0, 8.0)])
        assert_unmeasured(s)
        assert s["home_egress"]["H1"]["beside_the_line"] == ["wall beside"]


def test_only_things_on_the_way_to_the_street_are_named() -> None:
    dead_end = {"name": "closet", "building": "A1", "level": 1, "pts": [[100.0, 727.0], [110.0, 727.0]]}
    closet = thing("closet wall", "home", 104, 725, 105, 729, 0.0, 8.0)
    assert summary([GUARD, closet], [WALK, dead_end])["home_egress"]["H1"]["in_the_way"] == ["guard top rail"]


def test_way_round_an_obstacle_is_found() -> None:
    side = {"name": "side walk", "building": "A1", "level": 1, "pts": [[100.0, 720.0], [115.0, 720.0], [115.0, 702.0]]}
    assert_unmeasured(summary([FLOOR, thing("wall", "core", 95, 710, 105, 711, 0.0, 8.0)], [WALK, side]))


def test_clear_on_the_plan_is_unmeasured_not_passed() -> None:
    door = thing("front door", "door", 98, 728, 102, 728.1, 0.0, 8.0)
    beam = thing("beam", "structure", 95, 715, 105, 716, 7.0, 8.0)
    beside = thing("post", "frame", 103, 724, 104, 725, 0.0, 8.0)
    far = thing("far post", "frame", 101.5, 724, 102, 725, 0.0, 8.0)
    s = summary([FLOOR, door, beam, beside, far, thing("tag", "fire-rated tag", 95, 726, 105, 727, 0.0, 9.0)])
    assert_unmeasured(s)
    assert s["home_egress"]["H1"]["beside_the_line"] == []
    assert "3D model" in s["egress_not_checked"]


def test_no_objects_in_the_data_is_unmeasured() -> None:
    assert_unmeasured(summary(None))
    assert_unmeasured(summary([]))


def test_older_plan_data_without_floor_heights_or_outlines_is_unmeasured_and_does_not_crash() -> None:
    for levels in ({}, {"2": 16.0}):
        s = summary([FLOOR, GUARD], levels=levels)
        assert_unmeasured(s)
        assert "floor height" in s["egress_not_checked"]
    assert_unmeasured(summary([FLOOR, {"key": "mesh only", "cat": "frame", "mesh": {"v": [], "f": []}}]))


def test_saved_route_file_has_no_objects_so_every_home_is_unmeasured() -> None:
    s = summarize_v55_routes(load_route_data())
    assert s["homes_egress_unmeasured"] == 46
    assert s["homes_with_continuous_egress_to_row"] is None and s["all_units_continuous_egress_to_row"] is None


def test_home_with_no_drawn_way_to_the_street_does_not_count() -> None:
    s = summary([FLOOR], [{**WALK, "pts": [[200.0, 720.0], [200.0, 702.0]]}])
    assert s["home_egress"]["H1"]["status"] == "no_drawn_route"
    assert s["homes_with_continuous_egress_to_row"] == 0 and s["all_units_continuous_egress_to_row"] is False


def lift_summary(things: list[dict[str, Any]] | None, **changes: Any) -> dict[str, Any]:
    """One level 2 home whose entry route runs south from (100, 730) and meets the line to the lift door at (100, 700)."""
    home = {"name": "H1", "building": "A1", "level": 2, "door": [100.0, 730.0], "entry_route": [[100.0, 730.0], [100.0, 720.0]]}
    to_lift = {"name": "A1 L2 lift threshold", "building": "A1", "level": 2, "pts": [[100.0, 700.0], [100.0, 720.0]]}
    paths = changes.pop("paths", [to_lift])
    return summary(things, paths, **{"homes": [home], "levels": {"1": 0.0, "2": 16.0}, **changes})


LIFT_DOOR = thing("A1 lift (summit core) door L2", "frame", 98.5, 699.95, 101.5, 700.05, 16.0, 23.0)


def test_guard_across_the_way_to_the_lift_blocks_the_home() -> None:
    s = lift_summary([LIFT_DOOR, thing("guard", "frame", 95, 724, 105, 724.5, 19.4, 19.5)])
    assert s["home_lift"]["H1"] == {"status": "blocked", "in_the_way": ["guard"], "beside_the_line": []}
    assert s["homes_reaching_lift"] == 0 and s["homes_lift_blocked"] == 1


def test_lift_door_opens_so_the_home_is_unmeasured_not_blocked_and_not_passed() -> None:
    s = lift_summary([LIFT_DOOR])
    assert s["home_lift"]["H1"]["status"] == "unmeasured" and s["homes_lift_unmeasured"] == 1
    assert s["homes_reaching_lift"] is None
    rule = {"applies_to": "building", "metric": "homes_reaching_lift", "op": ">=", "value": 1}
    checked = run_check(rule, {"version": "t", "building": s})
    assert "missing" in checked["error"] and checked["verdicts"] == {}


def test_parts_around_a_lift_door_are_still_solid() -> None:
    for key in ("A1 lift (summit core) door jambs (V32)", "A1 lift (summit core) door head L2 (V32)", "A1 lift (summit core)"):
        s = lift_summary([LIFT_DOOR, thing(key, "core", 95, 705, 105, 706, 16.0, 23.0)])
        assert s["home_lift"]["H1"]["in_the_way"] == [key]


def test_only_a_whole_lift_door_name_is_treated_as_a_door() -> None:
    for key in ("A1 lift (summit core) door L2 frame", "A1 trash chute hopper door L2"):
        s = lift_summary([LIFT_DOOR, thing(key, "frame", 95, 705, 105, 706, 16.0, 23.0)])
        assert s["home_lift"]["H1"]["in_the_way"] == [key]


def test_another_building_s_lift_does_not_count() -> None:
    to_d = {"name": "D L2 lift threshold", "building": "D", "level": 2, "pts": [[100.0, 720.0], [100.0, 700.0]]}
    to_a1 = {"name": "A1 L2 lift threshold", "building": "A1", "level": 2, "pts": [[200.0, 700.0], [200.0, 720.0]]}
    s = lift_summary([LIFT_DOOR], paths=[to_d, to_a1])
    assert s["home_lift"]["H1"]["status"] == "no_drawn_route" and s["homes_reaching_lift"] == 0


def test_plan_without_homes_gives_no_lift_count() -> None:
    assert lift_summary([LIFT_DOOR], homes=[])["homes_reaching_lift"] is None


def test_lift_way_must_stay_on_the_home_s_own_level() -> None:
    stair = {"name": "A1 L1 walk", "building": "A1", "level": 1, "pts": [[100.0, 726.0], [110.0, 710.0]]}
    to_lift = {"name": "A1 L2 lift threshold", "building": "A1", "level": 2, "pts": [[100.0, 700.0], [100.0, 710.0]]}
    flights = [{"name": f"stair {i}", "top_level": 2, "bottom_level": 1, "top_point": top, "bottom_point": low}
               for i, (top, low) in enumerate([([100.0, 720.0], [100.0, 726.0]), ([100.0, 710.0], [110.0, 710.0])])]
    s = lift_summary([LIFT_DOOR], paths=[stair, to_lift], flights=flights)
    assert s["home_lift"]["H1"]["status"] == "no_drawn_route" and s["homes_reaching_lift"] == 0


def test_no_lift_or_no_objects_never_counts_as_reaching_a_lift() -> None:
    other = {"name": "walk", "building": "A1", "level": 2, "pts": [[100.0, 720.0], [100.0, 700.0]]}
    assert lift_summary([LIFT_DOOR], paths=[other])["home_lift"]["H1"]["status"] == "no_drawn_route"
    assert lift_summary(None)["homes_reaching_lift"] is None
    saved = summarize_v55_routes(load_route_data())
    assert saved["homes_reaching_lift"] is None and saved["homes_lift_unmeasured"] == 46


def test_rule_s093_fails_on_a_blocked_home_and_never_passes_an_unmeasured_one() -> None:
    blocked = run_check(S093, {"version": "t", "building": summary([FLOOR, GUARD])})
    assert blocked["fail_count"] == 1 and len(blocked["findings"]) == 1
    unknown = run_check(S093, {"version": "t", "building": summary([FLOOR])})
    assert "missing" in unknown["error"] and unknown["verdicts"] == {}


def test_count_rules_use_the_most_homes_that_could_have_a_way() -> None:
    blocked = summary([FLOOR, GUARD])
    unknown = summary([FLOOR])
    assert (blocked["homes_with_continuous_egress_to_row_at_most"], unknown["homes_with_continuous_egress_to_row_at_most"]) == (0, 1)
    some = {"homes_reaching_lift": None, "homes_reaching_lift_at_most": 14}

    def verdict(op: str, value: int, building: dict[str, Any] = some, mode: str = "pass_if") -> bool | None:
        spec = {"applies_to": "building", "metric": "homes_reaching_lift", "op": op, "value": value, "mode": mode}
        return next(iter(run_check(spec, {"version": "t", "building": building})["verdicts"].values()), None)

    assert [verdict(op, 46) for op in (">=", ">", "==", "<=", "<")] == [False, False, False, True, True]
    assert [verdict(op, 14) for op in (">=", ">", "==", "<=", "<")] == [None, False, None, True, None]
    assert [verdict(op, 10) for op in (">=", ">", "==", "<=", "<")] == [None] * 5
    assert verdict("<", 46, mode="flag_if") is False
    assert verdict(">=", 46, {"homes_reaching_lift": None}) is None
    assert verdict(">=", 46, {"homes_reaching_lift": 46, "homes_reaching_lift_at_most": 14}) is True, "a measured count wins"


def test_a_failed_count_says_at_most_and_passes_the_evidence_gate() -> None:
    spec = {"applies_to": "building", "metric": "homes_reaching_lift", "op": ">=", "value": 46}
    result = run_check(spec, {"version": "t", "building": {"homes_reaching_lift": None, "homes_reaching_lift_at_most": 14}}, "c1")
    finding = result["findings"][0]
    assert "homes_reaching_lift=at most 14 homes (req >= 46)" in finding["comment"]
    assert finding["numeric_context"] == {"homes_reaching_lift_at_most": 14}
    review = {"findings": [dict(finding)], "tool_trace": [{"tool": "run_check", "result": result}]}
    assert evidence_gate(review)["passed"] and review["findings"]


def test_real_v55_plan_data() -> None:
    if not V55_PLAN.exists():
        print("REAL DATA SKIPPED: P3's v55 plan data is not on this machine")
        return
    data = json.loads(V55_PLAN.read_text())
    s = summarize_v55_routes(data)
    blocked = {n for n, e in s["home_egress"].items() if e["status"] == "blocked"}
    one_beds = {h["name"] for h in data["homes"] if h["kind"] == "1B"}
    assert len(one_beds) == 30
    # Besides the one-beds, floor-to-ceiling glass closes two court homes (finding A03 of P3's Dec 22 audit).
    assert blocked == one_beds | {"A1-L2-07-3B", "A1-L2-08-3B"}
    assert "Perimeter +16 edge9 top rail" in s["home_egress"]["A1-L2-05-1B"]["in_the_way"]
    assert s["homes_egress_unmeasured"] == 14
    # A02 of the audit: a guard stands in the middle of these two doors, 0.005 ft beside the drawn line.
    for name, edge in (("A1-L3-LINK1-2B", "edge5"), ("D-L3-LINK2-2B", "edge16")):
        assert f"Perimeter +26 {edge} top rail" in s["home_egress"][name]["beside_the_line"]
    assert s["homes_with_continuous_egress_to_row"] is None and s["all_units_continuous_egress_to_row"] is False
    # The same objects stand between the same homes and their lift. No lift door is one of them.
    assert {n for n, e in s["home_lift"].items() if e["status"] == "blocked"} == blocked
    assert not any(" lift " in key for e in s["home_lift"].values() for key in e["in_the_way"])
    assert (s["homes_lift_blocked"], s["homes_lift_unmeasured"], s["homes_lift_no_drawn_route"]) == (32, 14, 0)
    assert s["homes_reaching_lift"] is None
    assert s["homes_reaching_lift_at_most"] == s["homes_with_continuous_egress_to_row_at_most"] == 14
    # Lengths and turns describe the drawn lines, so they do not depend on this check.
    drawn = summarize_v55_routes(load_route_data())
    for key in ("max_door_to_lift_ft", "max_door_to_lift_turns", "max_uncued_route_stretch_ft"):
        assert s[key] == drawn[key]


def test_saved_versions_only_hold_ways_that_could_be_checked() -> None:
    """v6-v17 plan data draws no stairs or gives no floor heights, so nothing about ways may be saved for them."""
    keys = ("homes_reaching_lift_at_most", "homes_with_continuous_egress_to_row_at_most", "all_units_continuous_egress_to_row", "max_door_to_lift_ft")
    for path in (SLICE_B / "data/versions").glob("v*.json"):
        saved = json.loads(path.read_text())
        early = int("".join(c for c in saved["version"] if c.isdigit())) < 18
        ways = [saved["building"].get(key) for key in keys]
        assert ways == [None] * 4 if early else ways[:3] == [14, 14, False] and ways[3] > 0, saved["version"]


def main() -> int:
    failed = 0
    for name, test in [(n, f) for n, f in globals().items() if n.startswith("test_")]:
        try:
            test()
            print(f"PASS {name}")
        except Exception as err:
            failed += 1
            print(f"FAIL {name}: {type(err).__name__} {err}")
    print(f"{'FAIL' if failed else 'PASS'}: {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
