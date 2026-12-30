"""A thing that only cuts a corner of the drawn way doesn't block it: a person steps round it. A railing across the way still does.

Small made-up plans, like test_egress_blocked.py. The last test reads P3's own plan data (read only) and is skipped without it.

Run: python3 evals/test_step_round.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B))

from evals.test_egress_blocked import FLOOR, WALK, lift_summary, summary, thing
from routes import summarize_v55_routes

MODELS = Path.home() / "projects/Fall 2026/302A/P3/massing"
TURN = [[100.0, 730.0], [100.0, 723.0], [97.0, 723.0], [97.0, 720.0]]  # out of the door, a turn to the right, and a turn to the left
AWAY = {"name": "front walk", "building": "A1", "level": 1, "pts": [[97.0, 720.0], [97.0, 702.0]]}


def way(*things: dict[str, Any], route: list[list[float]] = TURN, walk: dict[str, Any] = AWAY) -> tuple[str, list[str]]:
    home = {"name": "H1", "building": "A1", "level": 1, "door": route[0], "entry_route": route}
    found = summary([FLOOR, *things], [walk], homes=[home])["home_egress"]["H1"]
    return found["status"], found["in_the_way"]


BED = thing("raised bed", "furniture", 99.3, 718.2, 101.6, 723.2, 0.0, 2.5)  # over the drawn corner by 2.4 in, as in v74


def test_a_garden_bed_over_the_corner_of_the_line_is_stepped_round() -> None:
    assert way(BED) == ("unmeasured", []), way(BED)


def test_it_is_still_in_the_way_when_there_is_no_room_beside_it() -> None:
    wall = thing("wall", "home", 90, 723.9, 98.6, 724.4, 0.0, 9.0)  # 32 in don't fit between the wall and the bed
    status, names = way(BED, wall)
    assert status == "blocked" and "raised bed" in names, (status, names)


def test_a_railing_across_the_way_is_not_stepped_round() -> None:
    for x0, x1 in ((95, 105), (90, 101.3), (98.7, 110)):
        assert way(thing("guard", "frame", x0, 726, x1, 726.3, 3.3, 3.5)) == ("blocked", ["guard"]), (x0, x1)


def test_two_things_that_close_the_way_together_block_it() -> None:
    left, right = thing("left rail", "frame", 90, 726, 100.2, 726.3, 3.3, 3.5), thing("right rail", "frame", 101.5, 726, 110, 726.3, 3.3, 3.5)
    assert way(left)[0] == "unmeasured" and way(left, right) == ("blocked", ["left rail"]), (way(left), way(left, right))


def test_a_thing_right_beside_the_next_turn_is_stepped_round() -> None:
    straight = [[100.0, 730.0], [100.0, 720.0]]
    assert way(thing("pot", "furniture", 99.9, 719.8, 101.0, 720.6, 0.0, 2.0), route=straight, walk=WALK) == ("unmeasured", [])


def test_the_way_to_the_lift_is_stepped_round_too() -> None:
    pot = thing("pot", "furniture", 99.8, 724, 101.0, 725, 16.0, 18.0)
    s = lift_summary([thing("A1 lift (summit core) door L2", "frame", 98.5, 699.95, 101.5, 700.05, 16.0, 23.0), pot])
    assert s["home_lift"]["H1"]["status"] == "unmeasured" and s["homes_lift_blocked"] == 0, s["home_lift"]


def test_p3_s_own_versions() -> None:
    """v70: railings run across 32 doors. v73: they are gone. v74: a garden bed moved over the corner of one drawn line, and P3's own walk to all 46 doors passes."""
    for version, folder, blocked in (("v70", "2026-12-21-v70", 32), ("v73", "2026-12-23-v73", 0), ("v74", "2026-12-24-v74", 0)):
        plan = next(iter(MODELS.glob(f"*-{version}/build/variants/{version}/v7_input.json")), None)
        if plan is None: print(f"SKIP {version}: no plan data here"); continue
        s = summarize_v55_routes(json.loads(plan.read_text()))
        assert (s["homes_egress_blocked"], s["homes_lift_blocked"]) == (blocked, blocked), (version, s["homes_egress_blocked"], s["homes_lift_blocked"])


def main() -> int:
    failed = 0
    for name, fn in [(n, f) for n, f in globals().items() if n.startswith("test_")]:
        try: fn(); print(f"PASS {name}")
        except AssertionError as err: failed += 1; print(f"FAIL {name}: {err}")
    print(f"{'PASS' if not failed else 'FAIL'}: {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
