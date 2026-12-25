"""Rules about only some rooms: a home size, the micro bedrooms, a floor, a building, "all except".

The expected counts were worked out from data/versions/v55.json by a separate script that does not
import this project's checking code.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B))

from first_occupant.comparisons import limits_said
from first_occupant.left_out import unchecked
from first_occupant.mentions import shorten
from first_occupant.rule_words import overlooked
from first_occupant.store import load_version_data
from first_occupant.tools import run_check
from first_occupant.unplaced import unplaced


def clear_area(at_least: float, only: object = None) -> dict:
    spec = {"applies_to": "bedroom", "metric": "clear_sf", "op": ">=", "value": at_least}
    return spec if only is None else {**spec, "only": only}


def is_(metric: str, value: object, op: str = "==") -> dict:
    return {"metric": metric, "op": op, "value": value}


def bed(metric: str, fits: bool = True) -> dict:
    return {"applies_to": "bedroom", **is_(metric, fits)}


V55_ANSWERS = (  # who the rule is about, the condition, square feet, bedrooms that fail, bedrooms it covers
    ("two-bedroom homes", is_("home_bedrooms", 2), 130, 3, 8),
    ("three-bedroom homes", is_("home_bedrooms", 3), 130, 10, 20),
    ("micro bedrooms", is_("room", "MICRO BEDROOM"), 125, 8, 10),
    ("Building A1", is_("building", "A1"), 130, 11, 43),
    ("level 3", is_("level", 3), 130, 2, 16),
    ("the top floor of each building", is_("level", "top"), 130, 1, 3),
    ("all but the micro bedrooms", is_("room", "MICRO BEDROOM", "!="), 130, 3, 48),
)


def test_a_rule_about_some_bedrooms_checks_only_those() -> None:
    v55 = load_version_data("v55")
    for who, only, sf, fails, covered in V55_ANSWERS:
        res = run_check(clear_area(sf, only), v55)
        assert "error" not in res, f"{who}: {res.get('error')}"
        assert (res["fail_count"], res["measured_count"]) == (fails, covered), f"{who}: {res['fail_count']} of {res['measured_count']}"


def test_a_condition_means_the_same_however_it_is_spelled() -> None:
    v55 = load_version_data("v55")
    for spelled, plain in (
        ({"field": "home_bedrooms", "op": "=", "value": "2"}, is_("home_bedrooms", 2)),
        ([is_("building", "Building A1"), is_("level", "L3")], {"all_of": [is_("building", "A1"), is_("level", 3)]}),
        ({"building": "d", "level": "4th"}, {"all_of": [is_("building", "D"), is_("level", 4)]}),
        (is_("room", "micro bedroom"), is_("room", "MICRO BEDROOM")),
        (is_("level", [3, 4], "in"), {"any_of": [is_("level", 3), is_("level", 4)]}),
        (is_("level", [3, 4], "any_of"), {"any_of": [is_("level", 3), is_("level", 4)]}),
        (is_("level", [3, 4], "not_in"), {"all_of": [is_("level", 3, "!="), is_("level", 4, "!=")]}),
        (is_("home", "home a1-l2-08-3b"), is_("home", "A1-L2-08")),
        (is_("home", "1B"), is_("home_bedrooms", 1)),
        (is_("home", "two-bedroom", "!="), is_("home_bedrooms", 2, "!=")),
        ({"all_of": [is_("level", "highest")]}, is_("level", "top")),
    ):
        a, b = run_check(clear_area(130, spelled), v55), run_check(clear_area(130, plain), v55)
        assert "error" not in a and "error" not in b, f"{spelled}: {a.get('error') or b.get('error')}"
        assert a["spec"] == b["spec"], f"{spelled} was kept as {a['spec']}"
        assert a["verdicts"] == b["verdicts"] and 0 < a["measured_count"] < 58, f"{spelled}: {a['measured_count']}"


def test_the_top_floor_of_a_building_is_that_buildings_top_floor() -> None:
    v55 = load_version_data("v55")  # A1 goes up to level 6, D only to level 5, where it has one bedroom of 176.3 sf
    a1, d = {"A1-L6-01-3B:BED": False, "A1-L6-01-3B:MICRO BEDROOM": False}, {"D-L5-01-1B:BED": False}
    in_d, either = {"all_of": [is_("level", "top"), is_("building", "D")]}, {"any_of": [{"all_of": [is_("level", "top"), is_("building", b)]} for b in ("A1", "D")]}
    for only, rooms in ((in_d, d), (is_("level", "top"), a1 | d), (either, a1 | d)):
        assert run_check(clear_area(180, only), v55)["verdicts"] == rooms, only
    below = run_check(clear_area(100, [is_("level", "top", "<"), is_("level", 4, ">")]), v55)
    assert (below["covers"], {home[:5] for home in below["verdicts"]}) == ("bedrooms below the top floor (level 6 in Building A1, level 5 in Building D), above level 4", {"A1-L5"}), below
    for rule in ("Bedrooms on the top floor must have at least 180 sf clear.", "Bedrooms on the top floor of each building must have at least 180 sf clear.", "On each building's top floor, bedrooms need 180 sf clear."):
        for only in (is_("level", "top"), either): assert overlooked(rule, clear_area(180, only)) is None, (rule, only, overlooked(rule, clear_area(180, only)))
        assert overlooked(rule, clear_area(180, is_("level", 6))), rule  # that passes over the top floor of Building D


def test_a_condition_that_cannot_be_applied_is_refused() -> None:
    v55 = load_version_data("v55")
    for only, words in (
        (is_("level", 9), "no bedrooms on level 9"),
        (is_("orientation", "north"), "orientation"),
        (is_("building", "C"), "building"),
        (is_("home", 4), "no home 4"),
        (is_("room", "bedroom"), "room"),
        (is_("ceiling_ft", 8, ">="), "ceiling_ft"),
        (is_("clear_sf", "big"), "clear_sf"),
        (is_("queen_fits", 1), "queen_fits"),
        (is_("building", "A1", ">="), "building"),
        ({"all_of": []}, "which rooms"),
        ({}, "which rooms"),
        ("level 3", "which rooms"),
    ):
        res = run_check(clear_area(130, only), v55)
        assert words in res.get("error", "").lower() and not res["findings"], f"{only}: {res.get('error')}"
    trash = {"applies_to": "building", "metric": "min_trash_sf", "op": ">=", "value": 100, "only": is_("building", "D")}
    assert "error" in run_check(trash, v55), "a building total cannot be limited to some rooms"
    nested = {"applies_to": "bedroom", "any_of": [{"metric": "clear_sf", "op": ">=", "value": 130, "only": is_("level", 3)}]}
    assert "error" in run_check(nested, v55), "a condition inside a clause must not be ignored"


def test_the_result_says_which_rooms_it_covered() -> None:
    v55 = load_version_data("v55")
    for only, words in (
        (is_("home_bedrooms", 2), "bedrooms in 2-bedroom homes"),
        (is_("home_bedrooms", 2, ">="), "bedrooms in homes with 2 or more bedrooms"),
        (is_("room", "MICRO BEDROOM"), "micro bedrooms"),
        (is_("room", "MICRO BEDROOM", "!="), "bedrooms other than micro bedrooms"),
        (is_("level", "top"), "bedrooms on the top floor (level 6 in Building A1, level 5 in Building D)"),
        ([is_("building", "D"), is_("room", "BED"), is_("level", 3, ">=")], "main bedrooms in Building D, on level 3 or higher"),
        (BETWEEN, "bedrooms on levels 3 to 5"),
        ([is_("building", "A1"), BETWEEN], "bedrooms in Building A1, on levels 3 to 5"),
        ([is_("level", 4, ">="), is_("level", "top", "<=")], "bedrooms on levels 4 to the top"),
    ):
        res = run_check(clear_area(130, only), v55)
        assert (res.get("covers"), res.get("covers_out_of")) == (words, 58), res
    assert "covers" not in run_check(clear_area(130), v55)


BETWEEN = {"all_of": [is_("level", 3, ">="), is_("level", 5, "<=")]}
SOME_ROOMS = (  # a rule about some rooms, as a person might write it, and the condition it needs
    ("Every bedroom in a two-bedroom home must have at least 130 square feet of clear floor area.", is_("home_bedrooms", 2)),
    ("Bedrooms in 3BR units need 130 sf clear.", is_("home_bedrooms", 3)),
    ("In homes with two or more bedrooms, every bedroom must have 130 sf clear.", is_("home_bedrooms", 2, ">=")),
    ("Bedrooms in 2+ bedroom homes must have 130 sf clear.", is_("home_bedrooms", 2, ">=")),
    ("Bedrooms in 2BR+ units must have 130 sf clear.", is_("home_bedrooms", 2, ">=")),
    ("Every bedroom in a two-or-more-bedroom home needs 130 sf clear.", is_("home_bedrooms", 2, ">=")),
    ("Bedrooms in homes of two bedrooms or more must have 130 sf clear.", is_("home_bedrooms", 2, ">=")),
    ("In one- and two-bedroom apartments every bedroom must have 130 sf clear.", {"any_of": [is_("home_bedrooms", 1), is_("home_bedrooms", 2)]}),
    ("Micro bedrooms must have at least 130 sf of clear floor area.", is_("room", "MICRO BEDROOM")),
    ("Every bedroom except the micro bedrooms must have 130 sf clear.", is_("room", "MICRO BEDROOM", "!=")),
    ("The main bedroom in every three-bedroom home needs 130 sf clear.", {"all_of": [is_("home_bedrooms", 3), is_("room", "BED")]}),
    ("All bedrooms in Building A1 must be at least 130 sf clear.", is_("building", "A1")),
    ("Bedrooms that are not in Building D must have 130 sf clear.", is_("building", "D", "!=")),
    ("Level 3 bedrooms must have 130 sf clear.", is_("level", 3)),
    ("Bedrooms on the third floor must have 130 sf clear.", is_("level", 3)),
    ("Bedrooms on levels 3 to 5 must have 130 sf clear.", BETWEEN),
    ("Bedrooms on levels 3-5 must have 130 sf clear.", BETWEEN),
    ("Levels 3–5: every bedroom needs 130 sf clear.", BETWEEN),
    ("Bedrooms on the 3rd-5th floors must have 130 sf clear.", BETWEEN),
    ("L3-L5 bedrooms must have 130 sf clear.", BETWEEN),
    ("Bedrooms on floors 3 through 5 must have 130 sf clear.", BETWEEN),
    ("Bedrooms in 2-3 bedroom homes must have 130 sf clear.", is_("home_bedrooms", 2, ">=")),
    ("Bedrooms above the third floor must have 130 sf clear.", is_("level", 3, ">")),
    ("Bedrooms on level 4 and up must have 130 sf clear.", is_("level", 4, ">=")),
    ("Bedrooms on the top floor must have 130 sf clear.", is_("level", "top")),
    ("On the top floor of Building D, every bedroom must have 130 sf clear.", {"all_of": [is_("building", "D"), is_("level", "top")]}),
    ("This rule is for level 3 only. Every bedroom must have 130 sf clear.", is_("level", 3)),
    ("The bedroom of home A1-L3-04 must have 130 sf clear.", is_("home", "A1-L3-04")),
    ("2B bedrooms need 130 sf clear.", is_("home_bedrooms", 2)),
    ("3BR bedrooms in A1: 130 sf clear minimum.", {"all_of": [is_("home_bedrooms", 3), is_("building", "A1")]}),
    ("1B and 2B bedrooms must have 130 sf clear.", {"any_of": [is_("home_bedrooms", 1), is_("home_bedrooms", 2)]}),
    ("Bedrooms in the 2Bs need 130 sf clear.", is_("home_bedrooms", 2)),
    ("Bedrooms in a 3B must have 130 sf clear.", is_("home_bedrooms", 3)),
    ("Bedrooms on the 4th and up need 130 sf clear.", is_("level", 4, ">=")),
    ("Upper floors (4th and up): bedrooms need 130 sf clear.", is_("level", 4, ">=")),
    ("Bedrooms on the upper floors, levels 3 to 5, need 130 sf clear.", BETWEEN),
)
v55_rooms = load_version_data("v55")


def test_a_check_that_leaves_out_who_the_rule_is_about_is_refused() -> None:
    for rule, right in SOME_ROOMS:
        assert overlooked(rule, clear_area(130, right)) is None, f"{rule} -> {overlooked(rule, clear_area(130, right))}"
        missed = overlooked(rule, clear_area(130))
        assert missed, f"nothing said about: {rule}"
        offered = run_check(clear_area(130, json.loads(re.search(r"use `only`: (\{.*\})\.", missed["hint"])[1])), v55_rooms)["verdicts"]
        assert offered == run_check(clear_area(130, right), v55_rooms)["verdicts"], f"{rule} -> {missed}"


def test_a_check_on_the_wrong_rooms_is_refused() -> None:
    for rule, wrong in (
        ("Bedrooms on level 3 must have 130 sf clear.", is_("level", 4)),
        ("Bedrooms on the top floor must have 130 sf clear.", is_("level", 5)),
        ("Bedrooms above level 3 must have 130 sf clear.", is_("level", 3, ">=")),
        ("Every bedroom except the micro bedrooms must have 130 sf clear.", is_("room", "MICRO BEDROOM")),
        ("Bedrooms in two-bedroom homes must have 130 sf clear.", is_("home_bedrooms", 3)),
        ("Bedrooms in Building D must have 130 sf clear.", is_("building", "A1")),
        # too few rooms: the failures in the others would go unsaid
        ("Bedrooms above level 3 must have 130 sf clear.", is_("level", 4)),
        ("Bedrooms on levels 3 to 5 must have 130 sf clear.", is_("level", 3)),
        ("In homes with two or more bedrooms, every bedroom must have 130 sf clear.", is_("home_bedrooms", 2)),
        ("Every bedroom, including the micro bedrooms, must have 130 sf clear.", is_("room", "MICRO BEDROOM")),
        ("Bedrooms in both Building A1 and Building D must have 130 sf clear.", is_("building", "A1")),
    ):
        assert overlooked(rule, clear_area(130, wrong)), f"{rule} accepted {wrong}"


def test_a_check_may_answer_one_part_of_a_rule_with_several_limits() -> None:
    micro, others = is_("room", "MICRO BEDROOM"), is_("room", "MICRO BEDROOM", "!=")
    for rule, parts in (
        ("Bedrooms in Building A1 must have 130 sf clear and those in Building D 120 sf.", ((130, is_("building", "A1")), (120, is_("building", "D")))),
        ("Every bedroom must have 130 sf clear, but micro bedrooms may be 110 sf.", ((130, others), (110, micro))),
        ("Micro bedrooms need 100 sf clear and main bedrooms need 150 sf clear.", ((100, micro), (150, is_("room", "BED")))),
        ("Bedrooms in Building A1 must have 130 sf clear but those in Building D only 120 sf.", ((130, is_("building", "A1")), (120, is_("building", "D")))),
        ("At least 130 sf clear is needed in Building A1 bedrooms, and 120 sf in Building D bedrooms.", ((130, is_("building", "A1")), (120, is_("building", "D")))),
    ):
        for sf, only in parts:
            assert overlooked(rule, clear_area(sf, only)) is None, f"{rule} -> {overlooked(rule, clear_area(sf, only))}"
            if (sf, only) != (130, others):  # 130 for every bedroom is fine there: the code takes the micro bedrooms out (test_which_rooms.py)
                assert overlooked(rule, clear_area(sf)), f"{rule} accepted {sf} for every bedroom"


def test_a_second_limit_is_about_the_same_rooms() -> None:
    side = {"applies_to": "bedroom", "metric": "min_clear_side_ft", "op": ">=", "value": 10}
    rule = "Bedrooms in Building D must have 130 sf clear and a shorter side of at least 10 ft."
    for check in (clear_area(130), side):
        assert overlooked(rule, check), f"accepted {check}"
        assert overlooked(rule, {**check, "only": is_("building", "D")}) is None
    assert overlooked("Every bedroom needs 130 sf clear, but micro bedrooms may be smaller.", clear_area(130, is_("room", "MICRO BEDROOM", "!="))) is None
    trash_and_stairs = "Building D needs a 100 sf trash room, and every building needs at least 2 stairs."
    assert overlooked(trash_and_stairs, total("min_egress_routes_per_building", ">=", 2)) is None
    assert overlooked(trash_and_stairs, total("min_trash_sf", ">=", 100))


def test_each_limit_in_a_combined_check_covers_its_own_rooms() -> None:
    both = {"applies_to": "bedroom", "all_of": [is_("clear_sf", 130, ">="), is_("min_clear_side_ft", 9.5, ">=")]}
    a1 = {**both, "only": is_("building", "A1")}
    for rule, right in (
        ("Bedrooms in Building A1 must have 130 sf clear and a shorter side of at least 9.5 ft.", a1),
        ("Every bedroom must have 130 sf clear and a shorter side of at least 9.5 ft.", both),
    ):
        wrong = both if right is a1 else a1
        assert overlooked(rule, right) is None, f"{rule} -> {overlooked(rule, right)}"
        assert overlooked(rule, wrong), f"{rule} accepted {wrong}"
    mixed = "Bedrooms in Building A1 must have 130 sf clear. Every bedroom needs a shorter side of at least 9.5 ft."
    assert overlooked(mixed, a1) and overlooked(mixed, both), "one check cannot answer for two groups of rooms"


def test_the_same_rooms_picked_another_way_are_accepted() -> None:
    either = {"any_of": [is_("building", "D"), is_("level", "top")]}
    for rule, only in (
        ("In homes with two or more bedrooms, every bedroom must have 130 sf clear.", {"any_of": [is_("home_bedrooms", 2), is_("home_bedrooms", 3)]}),
        ("Every bedroom except the micro bedrooms must have 130 sf clear.", {"any_of": [is_("room", "BED"), is_("room", "BED2")]}),
        ("Bedrooms that are not in Building D must have 130 sf clear.", is_("building", "A1")),
        ("Bedrooms in Building D or on the top floor must have 130 sf clear.", either),
    ):
        assert overlooked(rule, clear_area(130, only)) is None, f"{rule} -> {overlooked(rule, clear_area(130, only))}"


def test_a_guess_at_which_rooms_are_meant_becomes_a_question() -> None:
    longer = {"applies_to": "bedroom", "metric": "max_clear_side_ft", "op": "<=", "value": 12}
    for rule, check, guess, unknown in (
        ("The kids' bedrooms must have 130 sf clear.", clear_area(130), is_("room", "BED2"), "kids' bedrooms"),
        ("For the compact-bedroom study the longer inside-finish dimension may be at most four yards.", longer, is_("room", "MICRO BEDROOM"), None),
    ):
        missed, everyone = overlooked(rule, {**check, "only": guess}), overlooked(rule, check)
        assert missed and "ask" in missed["hint"], f"{rule} -> {missed}"
        assert f"“{unknown}”" in everyone["hint"] if unknown else everyone is None, f"{rule} -> {everyone}"
    named_before = "Building D is the small one and has at least 15 homes. Its bedrooms need 130 sf clear."
    assert overlooked(named_before, {**clear_area(130), "only": is_("building", "D")}) is None, overlooked(named_before, {**clear_area(130), "only": is_("building", "D")})


def test_homes_the_data_cannot_pick_out_are_never_dropped() -> None:
    for homes in ("family-size homes", "larger units", "duplex apartments"):
        missed = overlooked(f"Bedrooms in {homes} must have 130 sf clear.", clear_area(130))
        assert missed and "hint" not in missed and homes in missed["error"], f"{homes} -> {missed}"
    for homes in ("all homes", "the residential units", "every dwelling unit", "both buildings' homes", "two-bedroom homes on level 3"):
        said = (overlooked(f"Bedrooms in {homes} must have 130 sf clear.", clear_area(130)) or {}).get("error", "")
        assert "doesn't say which" not in said, f"{homes} -> {said}"


def test_a_number_about_something_else_does_not_turn_a_check_around() -> None:
    longer = is_("max_clear_side_ft", 14, "<=")
    for rule in ("Every bedroom needs 130 sf clear and at most 2 windows.", "Bedrooms on level 3 or lower need 130 sf clear.",
                 "Every bedroom needs 130 sf clear and a maximum longer side of 14 ft.", "Every bedroom needs 130 sf clear, with 14 ft as the maximum longer side."):
        for check in (clear_area(130), {**clear_area(130), "only": is_("level", 3, "<=")}, {"applies_to": "bedroom", "all_of": [is_("clear_sf", 130, ">="), longer]}):
            said = (overlooked(rule, check) or {}).get("error", "")
            assert "wrong way" not in said, f"{rule} -> {said}"


def test_a_limit_no_check_used_is_noticed() -> None:
    types, share = total("unit_type_count", "==", 3), total("bcc_share_pct", ">=", 20)
    for rule, checks, left in (
        ("The project needs exactly three home types and at least 20 percent of homes for BCC families.", [share], "exactly 3 home types"),
        ("The project needs exactly three home types and at least 20 percent of homes for BCC families.", [share, types], None),
        ("Every bedroom needs 130 sf clear and a ceiling of at least 9 feet.", [clear_area(130)], "at least 9 feet"),
        ("Every bedroom must be at least 12 m² inside the finished walls.", [clear_area(129.1669)], None),
        ("Bedrooms on level 3 or higher, in homes with at least two bedrooms, need at least 130 sf clear.", [clear_area(130)], None),
        ("Every bedroom must fit at least one queen bed with at least a 2 ft aisle.", [{"applies_to": "bedroom", "metric": "queen_fits", "op": "==", "value": True}], None),
        ("All 58 bedrooms must have at least 130 sf clear.", [clear_area(130)], None),
        ("The longest walk to the elevator should be no more than 213 and a quarter feet.", [total("max_door_to_lift_ft", "<=", 213.25)], None),
        ("The longest walk to the elevator should be no more than 213 and a quarter feet.", [total("homes_reaching_lift", ">=", 46)], "no more than 213 and a quarter feet"),
        ("Keep every playroom's longer side under 115½ inches.", [{"applies_to": "playroom", "metric": "max_clear_side_ft", "op": "<", "value": 9.625}], None),
        ("Every bedroom's longer side must be at least 12′-6½″.", [{"applies_to": "bedroom", "metric": "max_clear_side_ft", "op": ">=", "value": 12.541667}], None),
        ("Bedrooms must have at least 11 m2 of clear floor area.", [clear_area(118.35)], "at least 11 m2"),  # 11 m2 is 118.4 ft2: the AI did the sum in its head
        ("Bedrooms must have at least 11 m2 of clear floor area.", [clear_area(118.4)], None),
        ("Provide at least 8 affordable 2+ bedroom units for BCC families.", [total("bcc_2plus_br_units", ">=", 8)], None),
        ("Bedrooms must be at least 130 sf clear with a min dimension of 9 ft.", [clear_area(130)], "min dimension of 9 ft"),
        ("Bedrooms on the 4th and up need 130 sf clear.", [clear_area(130)], None),
        ("Bedrooms must be at least 100 sf but no more than 200 sf.", [{**clear_area(200), "op": "<="}], "at least 100 sf"),
        ("Bedrooms must fit both a queen and two singles.", [bed("queen_fits")], "two single beds"),
        ("Reject bedrooms under 100 sf or that can't take a queen.", [clear_area(100)], "a queen bed"),
        ("Bedrooms must fit a queen or two singles.", [{"applies_to": "bedroom", "any_of": [is_("queen_fits", True), is_("two_singles_fits", True)]}], None),
        ("Bedrooms need 130 sf clear and 9 ft on the short side.", [clear_area(130)], "9 ft"),
        ("Bedrooms need 130 sf clear so that a queen bed fits comfortably.", [clear_area(130)], None),  # the reason for the rule, not a second one
        ("A 130 sf bedroom, big enough for a queen bed, is the minimum.", [clear_area(130)], None),
    ):
        assert unchecked(rule, checks) == (left and f"The rule also says “{left}”."), f"{rule} -> {unchecked(rule, checks)}"


def test_a_rule_about_rooms_covers_the_playrooms_too() -> None:
    small, queen = {"metric": "clear_sf", "op": ">=", "value": 90}, is_("queen_fits", True)
    bedrooms_, playrooms = ({"applies_to": scope} for scope in ("bedroom", "playroom"))
    for rule, test in (
        ("Every room must be at least 90 sf clear.", small),
        ("a room is fine as long as its 90 sf clear", small),
        ("Queen has to fit. Otherwise room is fail.", queen),
        ("flag every room a queen bed doesnt fit in", queen),
        ("Flag anything with under 90 sf clear.", small),
    ):
        assert "playrooms too" in (unchecked(rule, [{**bedrooms_, **test}]) or ""), rule
        assert "bedrooms too" in (unchecked(rule, [{**playrooms, **test}]) or ""), rule
        assert unchecked(rule, [{**bedrooms_, **test}, {**playrooms, **test}]) is None, rule
    for rule, checks in (
        ("Every bedroom must be a room of at least 90 sf clear.", [{**bedrooms_, **small}]),
        ("Playrooms must be at least 90 sf clear, whatever the other rooms are.", [{**playrooms, **small}]),
        ("Every building needs a trash room of at least 90 sf.", [total("min_trash_sf", ">=", 90)]),
        ("Micro rooms must be at least 90 sf clear.", [{**bedrooms_, **small, "only": is_("room", "MICRO BEDROOM")}]),
        ("The main bedroom needs room for a queen.", [{**bedrooms_, **queen}]),
        ("Keep a two-foot aisle in the room beside a queen in each bedroom.", [{**bedrooms_, **queen}]),
    ):
        assert unchecked(rule, checks) is None, f"{rule} -> {unchecked(rule, checks)}"
    v55 = load_version_data("v55")  # its playrooms are all in three-bedroom homes
    for n, left in ((2, None), (3, "playrooms too")):
        said = unchecked(f"Rooms in {n}-bedroom homes must be at least 90 sf clear.", [{**bedrooms_, **small, "only": is_("home_bedrooms", n)}], version_data=v55)
        assert said is None if left is None else left in said, (n, said)


def test_a_rule_about_every_room_is_left_alone() -> None:
    for rule in (
        "Every bedroom, including the micro bedrooms, must have 130 sf of clear floor area.",
        "All bedrooms and micro bedrooms must have 130 sf clear.",
        "Bedrooms in both Building A1 and Building D must have 130 sf clear.",
        "Every bedroom on every level needs a clear floor of 130 sf.",
        "Building D needs a 100 sf trash room. Every bedroom must have 130 sf clear.",
        "Every bedroom must have 130 sf clear. On the top floor it must also fit a queen bed.",
    ):
        assert overlooked(rule, clear_area(130)) is None, f"{rule} -> {overlooked(rule, clear_area(130))}"


def _checks_in(expected: object) -> list[dict]:
    """The checks an exam question expects, as the AI would write them."""
    if isinstance(expected, list): return [c for v in expected for c in _checks_in(v)]
    if not isinstance(expected, dict): return []
    return [_as_written(expected)] if "applies_to" in expected else [c for v in expected.values() for c in _checks_in(v)]


def _as_written(clause: dict) -> dict:
    kept = {k: v for k, v in clause.items() if k in ("applies_to", "metric", "op", "value", "mode")}
    if "value_exact" in clause: kept["value"] = clause["value_exact"]
    return {**kept, **{group: [_as_written(c) for c in clause[group]] for group in ("all_of", "any_of") if group in clause}}


def test_a_word_for_throwing_out_needs_rooms_after_it() -> None:
    """"Drop bedrooms under 125 sf" throws rooms out. "Drop the minimum to 125 sf" does not, and a refuse room is a trash room."""
    area = lambda op, value, mode="pass_if": bedrooms("clear_sf", op, value, mode)
    side = lambda op, value, mode="pass_if": bedrooms("min_clear_side_ft", op, value, mode)
    trash = lambda op: {"applies_to": "building", "metric": "d_trash_sf", "op": op, "value": 100, "mode": "pass_if"}
    both = lambda group, op, mode: {"applies_to": "bedroom", group: [{"metric": "clear_sf", "op": op, "value": 125}, {"metric": "min_clear_side_ft", "op": op, "value": 9}], "mode": mode}
    small = lambda limit: ((area("<", limit, "flag_if"), area(">=", limit)), (area("<", limit), area(">=", limit, "flag_if")))
    for rule, (right, wrong) in {
        "Drop the minimum to 120 sf for every bedroom.": ((area(">=", 120),), (area("<", 120),)), "Set the minimum bedroom size to 130 sf.": ((area(">=", 130),), (area("<", 130),)),
        "Remove any doubt: each bedroom has at least 125 sf.": ((area(">=", 125),), ()), "Knock out the closet walls so that every bedroom has at least 130 sf.": ((area(">=", 130),), ()),
        "Push back the walls: every bedroom needs at least 130 sf.": ((area(">=", 130),), (area("<", 130),)),
        "The refuse room in Building D must be at least 100 square feet.": ((trash(">="),), (trash("<"),)),
        "Drop bedrooms under 125 sf.": small(125), "We remove any bedroom under 125 sf.": small(125), "Push back every bedroom with less than 125 sf.": small(125),
        "Which bedrooms don't reach 130 sf?": small(130), "Which bedrooms do not meet the 130 sf minimum?": small(130), "Tell me which bedrooms miss the 130 sf mark.": small(130),
        "Flag any too-narrow bedroom: below 9 ft.": ((side("<", 9, "flag_if"), side(">=", 9)), (side("<", 9),)),
        "Reject bedrooms that lack 125 sf clear or a 9 ft short side.": ((both("any_of", "<", "flag_if"), both("all_of", ">=", "pass_if")), (both("any_of", ">=", "flag_if"), both("all_of", "<", "pass_if"))),
        "Every bedroom must be at least 9'6\" wide.": ((side(">=", 9.5),), (side("<=", 9.5),)), "Every bedroom must be at least 11'6\" by 11'6\".": ((side(">=", 11.5),), (side("<=", 11.5),)),
        "Every bedroom must be at least 9 feet 6 inches wide.": ((side(">=", 9.5),), (side("<=", 9.5),)),
    }.items():
        for spec in right: assert overlooked(rule, spec) is None and unchecked(rule, [spec]) is None, f"{rule} {spec} -> {overlooked(rule, spec) or unchecked(rule, [spec])}"
        for spec in wrong: assert overlooked(rule, spec), f"{rule} {spec} was let through"
    assert unplaced("Bedrooms that lack a window need 130 sf clear.") and unplaced("Bedrooms lacking a window need 130 sf clear.")


def test_limits_the_way_architects_write_them() -> None:
    """Each rule with the check it means and the same check turned around."""
    room = lambda metric, op, value, mode="pass_if", **more: {"applies_to": "bedroom", "metric": metric, "op": op, "value": value, "mode": mode, **more}
    whole = lambda metric, op, value: {"applies_to": "building", "metric": metric, "op": op, "value": value, "mode": "pass_if"}
    micro, in_d = {"metric": "room", "op": "==", "value": "MICRO BEDROOM"}, {"metric": "building", "op": "==", "value": "D"}
    area = lambda value, **more: (room("clear_sf", ">=", value, **more), room("clear_sf", "<=", value, **more))
    side, walk = lambda value: (room("min_clear_side_ft", ">=", value), room("min_clear_side_ft", "<=", value)), (whole("max_door_to_lift_ft", "<=", 200), whole("max_door_to_lift_ft", ">=", 200))
    for rule, (right, wrong) in {
        "Provide 125 sf clear in each bedroom.": area(125), "125 SF CLR MIN @ ALL BEDROOMS": area(125), "Bedrooms (typ.): 10'-0\" min. clear width": side(10), "Bedrooms 10'-6\" or wider.": side(10.5),
        "Bedrooms: 9 ft 6 in minimum on the short side.": side(9.5), "Micro bedrooms can go down to 110 sf.": area(110, only=micro), "In Building D nothing under 130 sf passes as a bedroom.": area(130, only=in_d),
        "Limit the walk to the elevator to 200 feet.": walk, "Nobody should walk further than 200 ft to an elevator.": walk, "No home may be farther than 200 ft from an elevator.": walk,
        "Bedrooms are supposed to have 9'-6\" clear between walls.": side(9.5), "Check whether every bedroom has at least 125 sf.": area(125), "Would every bedroom have at least 125 sf?": area(125),
        "How many bedrooms would fail a 125 sf minimum?": area(125), "If a bedroom is under 125 sf, tell me.": area(125), "Tell me if any bedroom is under 125 sf.": area(125), "Let me know when a bedroom has less than 125 sf.": area(125),
        "The smallest bedroom should be no less than 122 sf.": area(122), "The smallest bedroom in each home must have at least 130 sf.": area(130), "The narrowest bedroom must be at least 9 ft wide.": side(9), "The biggest bedroom can't be more than 250 sf.": area(250)[::-1],
    }.items():
        said = overlooked(rule, right) or unchecked(rule, [right])
        assert said is None, f"{rule} {right} -> {said}"
        assert overlooked(rule, wrong), f"{rule} {wrong} was let through"
    for other in ("The smallest bedroom must be at most 130 sf.", "The biggest bedroom must have at least 150 sf.", "The smallest bedroom in Building D must be at most 130 sf."):  # about one room, not about every room
        assert unplaced(shorten(other)), other
    for other in ("The limit is 125 sf for every bedroom.", "Bring the walk to the elevator down to 200 ft."): assert not any(limit.up for limit in limits_said(shorten(other))), other


def test_no_saved_exam_question_is_refused() -> None:
    seen = 0
    for path in sorted((SLICE_B / "evals").glob("*pass_definitions.json")) + [SLICE_B / "evals" / "user_regressions.json"]:
        doc = json.loads(path.read_text())
        for case in [c for key in doc if key.endswith("cases") for c in doc[key]]:
            rule = case.get("input") or case.get("rule") or case.get("rule_text")
            for branch in case.get("mutually_exclusive_pass_branches") or [{k: v for k, v in case.items() if k not in ("input", "rule", "rule_text")}]:
                if checks := _checks_in(branch): assert (left := unchecked(rule, checks, case.get("brief_context"))) is None, f"{path.stem} {case.get('id')}: {left}"
            for whole in _checks_in({k: v for k, v in case.items() if k not in ("input", "rule", "rule_text")}):
                split = [{"applies_to": whole["applies_to"], **clause} for clause in whole.get("all_of", []) if whole.get("mode") != "flag_if"]  # the AI may send each limit on its own
                for check in (whole, *split):
                    said = overlooked(rule, check, context=case.get("brief_context"))
                    assert said is None, f"{path.stem} {case.get('id')} {check}: {said}"
                    seen += 1
    assert seen > 60, seen


def total(metric: str, op: str, value: float, **more: object) -> dict:
    return {"applies_to": "building", "metric": metric, "op": op, "value": value, **more}


def test_a_project_total_does_not_answer_for_one_building_or_floor() -> None:
    for rule, check in (
        ("Building D must have a trash room of at least 100 square feet.", total("min_trash_sf", ">=", 100)),
        ("Parcel D needs a laundry room of 100 sf or more.", total("min_laundry_sf", ">=", 100)),
        ("Building A1 must have at least 20 homes.", total("total_units", ">=", 20)),
        ("Every home on level 3 must be able to reach an elevator.", total("homes_reaching_lift", ">=", 46)),
        ("There must be at least 10 two-bedroom homes.", total("total_units", ">=", 10)),
        ("Every building must be at least 60 feet tall.", total("max_height_ft", ">=", 60)),
        ("Flag any building under 60 feet tall.", total("max_height_ft", "<", 60, mode="flag_if")),
        ("From the door of every home, provide two separate, continuous ways out to the public street.", total("all_units_continuous_egress_to_row", "==", True)),
        ("Every unit must have at least two independent egress routes to the street.", total("homes_with_continuous_egress_to_row", ">=", 46)),
        ("The waste hauler needs 275 sq ft of trash-room space across A1 and D together.", total("min_trash_sf", ">=", 275)),
        ("The combined laundry area must be at least 300 sf.", total("a1_laundry_sf", ">=", 300)),
    ):
        assert overlooked(rule, check), f"accepted {check} for: {rule}"
    for rule, check in (
        ("Building D must have a trash room of at least 100 square feet.", total("d_trash_sf", ">=", 100)),
        ("Every building must have a trash room of at least 100 square feet.", total("min_trash_sf", ">=", 100)),
        ("Provide at least 46 total housing units when Parcel D's 6 replacement units are included.", total("total_units", ">=", 46)),
        ("At least 40 homes must be able to reach an elevator on their own floor.", total("homes_reaching_lift", ">=", 40)),
        ("Reserve 8 BCC units with two or more bedrooms.", total("bcc_2plus_br_units", ">=", 8)),
        ("No building may be taller than 75 feet.", total("max_height_ft", "<=", 75)),
        ("The tallest building must be at least 60 feet tall.", total("max_height_ft", ">=", 60)),
        ("Every home needs an unbroken way out to the public street.", total("all_units_continuous_egress_to_row", "==", True)),
        ("Each building needs at least two egress routes, and every home an unbroken way to the street.", total("all_units_continuous_egress_to_row", "==", True)),
        ("Each building needs at least two egress routes, and every home an unbroken way to the street.", total("min_egress_routes_per_building", ">=", 2)),
    ):
        assert overlooked(rule, check) is None, f"{rule} -> {overlooked(rule, check)}"


def bedrooms(metric: str, op: str, value: float, mode: str = "pass_if") -> dict:
    return {"applies_to": "bedroom", "metric": metric, "op": op, "value": value, "mode": mode}


def test_a_check_that_points_the_other_way_is_refused() -> None:
    height = lambda op, mode="pass_if": total("max_height_ft", op, 75, mode=mode)
    clear, side, longer = (lambda op, value, mode="pass_if", m=m: bedrooms(m, op, value, mode) for m in ("clear_sf", "min_clear_side_ft", "max_clear_side_ft"))
    between = lambda low, high: {"applies_to": "bedroom", "all_of": [is_("clear_sf", 120, low), is_("clear_sf", 200, high)]}
    fits, lacks = (lambda bed, mode="pass_if", v=v: bedrooms(f"{bed}_fits" if bed == "queen" else "two_singles_fits", "==", v, mode) for v in (True, False))
    must_fit = lambda bed: ((fits(bed), lacks(bed, "flag_if")), (lacks(bed), fits(bed, "flag_if")))
    for rule, right, wrong in (
        ("Reject any measured bedroom whose longer clear side does not exceed 12′-6″.", (longer("<=", 12.5, "flag_if"), longer(">", 12.5)), (longer(">", 12.5, "flag_if"), longer("<=", 12.5))),
        ("No bedroom may be under 120 sf clear.", (clear(">=", 120), clear("<", 120, "flag_if")), (clear("<", 120), clear(">=", 120, "flag_if"))),
        ("No bedroom may exceed 200 sf of clear floor area.", (clear("<=", 200), clear(">", 200, "flag_if")), (clear(">=", 200), clear("<", 200, "flag_if"))),
        ("Bedrooms must not be smaller than 120 sf clear.", (clear(">=", 120),), (clear("<=", 120), clear("<", 120))),
        ("Every bedroom needs 120 sf clear or more.", (clear(">=", 120),), (clear("<=", 120),)),
        ("Bedrooms need a minimum of 120 sf clear.", (clear(">=", 120),), (clear("<=", 120),)),
        ("Flag any bedroom with less than 120 sf clear.", (clear("<", 120, "flag_if"), clear(">=", 120)), (clear("<", 120), clear(">=", 120, "flag_if"))),
        ("A bedroom fails if its clear floor area is under 120 sf.", (clear(">=", 120), clear("<", 120, "flag_if")), (clear("<", 120),)),
        ("No bedroom may be narrower than 305 cm inside the finished walls.", (side(">=", 10.0066),), (side("<=", 10.0066),)),
        ("The building can't be taller than 75 feet.", (height("<="), height(">", "flag_if")), (height(">="),)),
        ("The building may be at most 75 feet tall.", (height("<="),), (height(">="),)),
        ("Each bedroom should be no less than 120 sf clear and no more than 200 sf clear.", (between(">=", "<="),), (between("<=", ">="),)),
        ("Keep the longest walk to the elevator under 200 feet.", (total("max_door_to_lift_ft", "<", 200),), (total("max_door_to_lift_ft", ">=", 200),)),
        ("For a bedroom to work for us, I want at least 118.3 square feet clear.", (clear(">=", 118.3),), (clear(">=", 118.3, "flag_if"),)),
        ("Reject a bedroom unless it has at least 120 sf clear.", (clear(">=", 120), clear("<", 120, "flag_if")), (clear(">=", 120, "flag_if"),)),
        ("The plan must not have bedrooms under 120 sf clear.", (clear(">=", 120),), (clear("<", 120),)),
        ("Bedrooms under 120 sf clear are not allowed.", (clear(">=", 120),), (clear("<", 120),)),
        ("Flag a bedroom under 10.5 m² inside its finished walls. Also flag it if its longer inside span exceeds 4.08 m.",
         (clear("<", 113.0211, "flag_if"), longer(">", 13.3858, "flag_if")), (clear(">", 113.0211, "flag_if"), longer("<", 13.3858, "flag_if"))),
        ("Bedrooms need a min. of 120 sf clear.", (clear(">=", 120),), (clear("<=", 120),)),
        ("Bedrooms need a minimum clear width of 10 ft.", (side(">=", 10),), (side("<=", 10),)),
        ("Bedrooms must have at least 120 sf clear, otherwise they are flagged.", (clear(">=", 120), clear("<", 120, "flag_if")), (clear(">=", 120, "flag_if"), clear("<", 120))),
        ("Bedrooms need at least 120 sf clear or they are rejected.", (clear(">=", 120), clear("<", 120, "flag_if")), (clear(">=", 120, "flag_if"), clear("<", 120))),
        ("A bedroom is unacceptable if it has under 120 sf clear.", (clear(">=", 120), clear("<", 120, "flag_if")), (clear("<", 120),)),
        ("Every bedroom must fit a queen bed.", *must_fit("queen")),
        ("Reject any bedroom that can't take a queen bed.", *must_fit("queen")),
        ("Flag bedrooms that are too small for a queen bed.", *must_fit("queen")),
        ("Flag any bedroom where a queen bed won't fit.", *must_fit("queen")),
        ("No bedroom may be without room for a queen.", *must_fit("queen")),
        ("A bedroom that can't fit a queen bed is not acceptable.", *must_fit("queen")),
        ("Don't accept a bedroom that cannot hold two single beds.", *must_fit("singles")),
        ("Flag any bedroom that doesn't fit two twin beds.", *must_fit("singles")),
        ("Flag any bedroom that fits a queen bed.", (fits("queen", "flag_if"),), (lacks("queen", "flag_if"),)),
        ("flag every bedroom a queen bed doesnt fit in", *must_fit("queen")),
        ("bedrooms cant be under 120 sf clear", (clear(">=", 120), clear("<", 120, "flag_if")), (clear("<", 120),)),
        ("dont allow bedrooms that wont take two singles", *must_fit("singles")),
        ("No bedroom may be narrower than 9 ft, nor smaller than 120 sf clear.", (clear(">=", 120), clear("<", 120, "flag_if")), (clear("<", 120), clear(">=", 120, "flag_if"))),
        ("Bedrooms must not be narrower than 9 ft nor smaller than 120 sf clear.", (clear(">=", 120), clear("<", 120, "flag_if")), (clear("<", 120), clear(">=", 120, "flag_if"))),
        ("Bedrooms must be neither under 120 sf clear nor over 200 sf clear.", (clear(">=", 120), clear("<=", 200)), (clear("<", 120), clear(">", 200))),
    ):
        for check in right: assert overlooked(rule, check) is None, f"{rule} {check} -> {overlooked(rule, check)}"
        for check in wrong: assert "hint" in (overlooked(rule, check) or {}), f"{rule} accepted {check}"


def test_a_question_points_the_same_way_as_a_rule() -> None:
    small = (bedrooms("clear_sf", "<", 125, "flag_if"), bedrooms("clear_sf", ">=", 125)), (bedrooms("clear_sf", "<", 125), bedrooms("clear_sf", ">=", 125, "flag_if"))
    large = (bedrooms("clear_sf", ">", 200, "flag_if"), bedrooms("clear_sf", "<=", 200)), (bedrooms("clear_sf", ">", 200), bedrooms("clear_sf", "<=", 200, "flag_if"))
    queen = lambda fits, mode="pass_if": bedrooms("queen_fits", "==", fits, mode)
    no_queen = (queen(False, "flag_if"), queen(True)), (queen(False), queen(True, "flag_if"))
    for question, right, wrong in (
        ("Which bedrooms are smaller than 125 sf?", *small), ("What bedrooms are under 125 sf clear?", *small), ("Which of the bedrooms have less than 125 sf clear?", *small),
        ("Are any bedrooms under 125 sf?", *small), ("Is any bedroom smaller than 125 sf clear?", *small), ("Do any bedrooms have less than 125 sf clear?", *small), ("Are any of the bedrooms below 125 sf?", *small),
        ("Is there a bedroom under 125 sf?", *small), ("Are there any bedrooms below 125 sf?", *small), ("How many bedrooms are under 125 sf?", *small), ("How many of the bedrooms are smaller than 125 sf?", *small),
        ("List the bedrooms under 125 sf.", *small), ("Show me every bedroom with less than 125 sf clear.", *small), ("Find bedrooms under 125 sf.", *small), ("Tell me which bedrooms are under 125 sf.", *small), ("Can you list all bedrooms under 125 sf?", *small),
        ("Are any bedrooms over 200 sf?", *large), ("Which bedrooms are bigger than 200 sf?", *large),
        ("Which bedrooms can't fit a queen bed?", *no_queen), ("Is there any bedroom where a queen bed won't fit?", *no_queen),
        ("Kick back any bedroom that is under 125 sf clear.", *small), ("Throw back any bedroom under 125 sf clear.", *small), ("Turn down every bedroom that has less than 125 sf clear.", *small), ("Refuse any bedroom under 125 sf clear.", *small),
        ("Please remove bedrooms with less than 125 sf clear.", *small), ("Weed out the bedrooms under 125 sf clear.", *small),
        ("Flag bedrooms that are too small: under 125 sf clear.", *small), ("Flag any bedroom that is too small (under 125 sf clear).", *small),
    ):
        for check in right: assert overlooked(question, check) is None, f"{question} {check} -> {overlooked(question, check)}"
        for check in wrong: assert "hint" in (overlooked(question, check) or {}), f"{question} accepted {check}"
    for question, checks in (  # either list answers these, and "yes" is an answer about the project
        ("Which bedrooms have at least 130 sf clear?", (bedrooms("clear_sf", ">=", 130), bedrooms("clear_sf", ">=", 130, "flag_if"), bedrooms("clear_sf", "<", 130, "flag_if"))),
        ("Which bedrooms fit a queen bed?", (queen(True), queen(True, "flag_if"))),
        ("Which bedrooms must be at least 130 sf clear?", (bedrooms("clear_sf", ">=", 130), bedrooms("clear_sf", "<", 130, "flag_if"))),
        ("Are there more than 40 homes?", (total("total_units", ">", 40), total("total_units", "<=", 40, mode="flag_if"))),
        ("Is any building taller than 75 feet?", (total("max_height_ft", ">", 75, mode="flag_if"), total("max_height_ft", "<=", 75))),
        ("Show that every bedroom has at least 120 sf clear.", (bedrooms("clear_sf", ">=", 120), bedrooms("clear_sf", "<", 120, "flag_if"))),
    ):
        for check in checks: assert overlooked(question, check) is None, f"{question} {check} -> {overlooked(question, check)}"


def test_limits_joined_the_wrong_way_are_refused() -> None:
    both = lambda group, *tests, mode="pass_if", scope="bedroom": {"applies_to": scope, group: [is_(m, v, op) for m, op, v in tests], "mode": mode}
    big, wide, small, thin, huge = ("clear_sf", ">=", 120), ("min_clear_side_ft", ">=", 10), ("clear_sf", "<", 120), ("min_clear_side_ft", "<", 10), ("clear_sf", ">", 200)
    fine = ("clear_sf", "<=", 200)
    inside, left = ("clear_sf", ">=", 86.1113), ("free_sf", "<", 86.1113)
    span, reach = ("min_clear_side_ft", ">", 11.25), ("max_clear_side_ft", ">=", 13.5)
    queen, twins, no_queen, no_twins = ("queen_fits", "==", True), ("two_singles_fits", "==", True), ("queen_fits", "==", False), ("two_singles_fits", "==", False)
    needs_all = lambda a, b, not_a, not_b: ((both("all_of", a, b), both("any_of", not_a, not_b, mode="flag_if")), (both("any_of", a, b), both("all_of", not_a, not_b, mode="flag_if")))
    needs_one = lambda *tests: needs_all(*tests)[::-1]
    for rule, right, wrong in (
        ("Every bedroom must have at least 120 sf clear and a shorter side of at least 10 ft.", (both("all_of", big, wide), both("any_of", small, thin, mode="flag_if")), (both("any_of", big, wide),)),
        ("Every bedroom must have at least 120 sf clear or a shorter side of at least 10 ft.", (both("any_of", big, wide),), (both("all_of", big, wide), both("any_of", small, thin, mode="flag_if"))),
        ("No bedroom may be under 120 sf clear or over 200 sf clear.", (both("all_of", big, fine), both("any_of", small, huge, mode="flag_if")), (both("any_of", big, fine),)),
        ("Bedrooms must not be under 120 sf clear or over 200 sf clear.", (both("all_of", big, fine),), (both("any_of", big, fine),)),
        ("Flag a bedroom if it is under 120 sf clear and its shorter side is under 10 ft.", (both("all_of", small, thin, mode="flag_if"), both("any_of", big, wide)), (both("any_of", small, thin, mode="flag_if"),)),
        ("Flag a playroom when it has at least 8 m² inside the finished walls but drops below 8 m² once the fixed furniture is deducted.",
         (both("all_of", inside, left, mode="flag_if", scope="playroom"),), (both("any_of", inside, left, mode="flag_if", scope="playroom"),)),
        ("Reject a bedroom if neither of these is true when measured between the finished walls: its shorter span is more than 11 ft 3 in, or its longer span reaches at least 13'-6\".",
         (both("any_of", span, reach),), (both("any_of", span, reach, mode="flag_if"), both("all_of", span, reach))),
        # a room that misses either limit fails, however the rule says so
        ("Bedrooms must be at least 120 sf clear with a min dimension of 10 ft, otherwise flag them.", *needs_all(big, wide, small, thin)),
        ("Bedrooms need 120 sf clear and 10 ft on the short side. Flag the rest.", *needs_all(big, wide, small, thin)),
        ("Bedrooms need 120 sf clear plus a 10 ft short side.", *needs_all(big, wide, small, thin)),
        ("Flag any bedroom that isn't at least 120 sf clear and 10 ft wide.", *needs_all(big, wide, small, thin)),
        ("Flag any bedroom that doesn't have at least 120 sf clear and at least 10 ft of width.", *needs_all(big, wide, small, thin)),
        ("Every bedroom must fit a queen bed and have at least 120 sf clear.", *needs_all(queen, big, no_queen, small)),
        ("Every bedroom has to take both a queen and two singles.", *needs_all(queen, twins, no_queen, no_twins)),
        # one of the two is enough
        ("Every bedroom must either fit a queen bed or have at least 120 sf clear.", *needs_one(queen, big, no_queen, small)),
        ("Every bedroom should fit a queen bed or two single beds.", *needs_one(queen, twins, no_queen, no_twins)),
        ("Flag bedrooms under 120 sf clear that are also narrower than 10 ft.", *needs_one(big, wide, small, thin)),
        ("Bedrooms with less than 120 sf clear and a shorter side under 10 ft should be flagged.", *needs_one(big, wide, small, thin)),
        ("Flag bedrooms that are neither over 120 sf clear nor over 10 ft wide.", *needs_one(("clear_sf", ">", 120), ("min_clear_side_ft", ">", 10), ("clear_sf", "<=", 120), ("min_clear_side_ft", "<=", 10))),
        ("Flag any bedroom that has neither 120 sf of clear area nor a short side of at least 10 ft.", *needs_one(big, wide, small, thin)),
        ("Flag any bedroom that has neither 120 sf clear nor a 10 ft short side.", *needs_one(big, wide, small, thin)),
        ("A bedroom with neither 120 sf clear nor a 10 ft short side is not acceptable.", *needs_one(big, wide, small, thin)),
        ("Flag bedrooms that don't have 120 sf clear or don't have a 10 ft short side.", *needs_all(big, wide, small, thin)),
        ("No bedroom may be narrower than 10 ft, nor smaller than 120 sf clear.", *needs_all(big, wide, small, thin)),
    ):
        for check in right: assert overlooked(rule, check) is None, f"{rule} {check} -> {overlooked(rule, check)}"
        for check in wrong: assert "hint" in (overlooked(rule, check) or {}), f"{rule} accepted {check}"


def test_a_sentence_too_tangled_to_read_is_left_to_the_ai() -> None:
    for rule in (
        "Show that every bedroom has at least 120 sf clear.",
        "Every bedroom has at least 120 sf clear, unless it is a micro bedroom.",
        "A bedroom with no closet needs at least 120 sf clear.",
        "Every bedroom needs 120 sf clear.",
        "Is there any bedroom with less than 120 sf clear?",
        "If a bedroom has less than 120 sf clear, tell me.",
    ):
        for check in (bedrooms("clear_sf", ">=", 120), {**bedrooms("clear_sf", ">=", 120), "only": is_("room", "MICRO BEDROOM", "!=")}):
            said = (overlooked(rule, check) or {}).get("error", "")
            assert "wrong way" not in said and "joined" not in said, f"{rule} -> {said}"
    large, queen, twins = is_("clear_sf", 120, ">="), is_("queen_fits", True), is_("two_singles_fits", True)
    for rule, tests in (  # the first half only says which rooms the second is about, so one of the two is enough
        ("A bedroom that doesn't fit a queen bed must fit two single beds.", [queen, twins]),
        ("Bedrooms under 120 sf clear must fit two single beds.", [large, twins]),
        ("If a bedroom has less than 120 sf clear, it must fit two single beds.", [large, twins]),
    ):
        assert overlooked(rule, {"applies_to": "bedroom", "any_of": tests}) is None, f"{rule} -> {overlooked(rule, {'applies_to': 'bedroom', 'any_of': tests})}"


def test_only_the_beds_that_were_tested_are_answered() -> None:
    queen, twins = bedrooms("queen_fits", "==", True), bedrooms("two_singles_fits", "==", True)
    for rule, check in (("Every bedroom must fit a king bed.", queen), ("Every bedroom must fit a king-size bed.", queen), ("Every bedroom must fit a double bed.", queen),
                        ("Every bedroom must fit a full-size bed.", queen), ("Every bedroom must fit two queen beds.", queen), ("Every bedroom must fit a single bed.", twins),
                        ("Every bedroom must fit three twin beds.", twins), ("Every bedroom must fit a bunk bed.", twins)):
        missed = overlooked(rule, check)
        assert missed and "hint" not in missed and "bed" in missed["error"], f"{rule} -> {missed}"
    for rule, check in (("Every bedroom must fit a queen-size bed.", queen), ("Every single bedroom must fit a queen bed.", queen), ("Every bedroom must fit a single queen bed.", queen),
                        ("Every bedroom must fit two twin beds.", twins), ("Every bedroom must fit a pair of single beds.", twins), ("Every bedroom must have space for twin beds.", twins)):
        assert overlooked(rule, check) is None, f"{rule} -> {overlooked(rule, check)}"


def test_a_rule_about_some_of_the_rooms_is_not_answered_for_every_room() -> None:
    for rule in (
        "In each home, at least one bedroom must have 130 square feet of clear floor area. Other bedrooms in the same home may be smaller.",
        "Each home must have at least one bedroom of 130 sf clear.",
        "At least two of the micro bedrooms must have 130 sf clear.",
        "Half of the bedrooms must have 130 sf clear.",
        "At least 80% of bedrooms must have 130 sf clear.",
        "Most bedrooms must have 130 sf clear.",
        "At most three bedrooms may have less than 130 sf clear.",
        "Bedrooms must average 130 sf clear.",
        "The bedrooms in each home must add up to 130 sf clear.",
        "At least half of the rooms must be bigger than 130 sf clear.",
        "No more than 10 rooms may be under 130 sf clear.",
    ):
        for check in (clear_area(130), clear_area(130, is_("room", "MICRO BEDROOM"))):
            missed = overlooked(rule, check)
            assert missed and "only" not in missed and "hint" not in missed, f"{rule} -> {missed}"
    queen = {"applies_to": "bedroom", "metric": "queen_fits", "op": "==", "value": True}
    for rule, check in (
        ("All 58 bedrooms must have 130 sf clear.", clear_area(130)),
        ("All 68 rooms must have 130 sf clear.", clear_area(130)),
        ("Every one of the bedrooms must have 130 sf clear.", clear_area(130)),
        ("Each bedroom must fit at least one queen bed.", queen),
        ("Every bedroom in a home with two bedrooms must have 130 sf clear.", clear_area(130, is_("home_bedrooms", 2))),
        ("One-bedroom homes need bedrooms of 130 sf clear.", clear_area(130, is_("home_bedrooms", 1))),
    ):
        assert overlooked(rule, check) is None, f"{rule} -> {overlooked(rule, check)}"


def test_rooms_the_saved_data_cannot_pick_out_are_never_guessed() -> None:
    for rule in (
        "Bedrooms in corner units must have 130 sf clear.",
        "Every bedroom in a BCC home must have 130 sf clear.",
        "Bedrooms facing the street must have 130 sf clear.",
        "North-facing bedrooms must have 130 sf clear.",
        "Bedrooms above the trash room must have 130 sf clear.",
        "Bedrooms in accessible homes must have 130 sf clear.",
        "Bedrooms on the upper floors must have 130 sf clear.",
        "Bedrooms on the top two floors must have 130 sf clear.",
        "Bedrooms in Building B must have 130 sf clear.",
        "Bedrooms in the basement must have 130 sf clear.",
    ):
        for check in (clear_area(130), clear_area(130, is_("level", "top"))):
            missed = overlooked(rule, check)
            assert missed and "only" not in missed and "hint" not in missed, f"{rule} -> {missed}"


def test_no_way_of_writing_a_rule_breaks_the_reader() -> None:
    for words in ("levels 2-4", "levels 3-top", "level 12", "the tenth floor", "6-bedroom homes", "@level x", "@room attic", "@home nowhere", "home A1-L9-99", "level 3rd", "L-shaped homes"):
        for check in (clear_area(130), clear_area(130, is_("level", 3))):
            overlooked(f"Bedrooms on {words} must have 130 sf clear.", check)
            unchecked(f"Bedrooms on {words} must have 130 sf clear.", [check])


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
