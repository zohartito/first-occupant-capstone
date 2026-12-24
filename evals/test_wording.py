"""What the screens say about a review, in plain words. The counts are recomputed here from the saved data, not taken from the app.

    python3 evals/test_wording.py
"""
from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B)); sys.path.insert(0, str(SLICE_B / "evals"))

from first_occupant.agent import review_rule
from first_occupant.compare import compare
from first_occupant.store import load_version_data
from first_occupant.tools import run_check
from first_occupant.wording import answer_in_words, plainly
from test_review_loop import Model, call, check, clear, v55


def is_(fact: str, value: object, op: str = "==") -> dict:
    return {"metric": fact, "op": op, "value": value}


TWO_BED, MICRO, NOT_MICRO, A1, D = is_("home_bedrooms", 2), is_("room", "MICRO BEDROOM"), is_("room", "MICRO BEDROOM", "!="), is_("building", "A1"), is_("building", "D")
BEDS = [r for r in v55["rooms"] if r["type"] == "bedroom"]
TRASH = {"applies_to": "building", "metric": "min_trash_sf", "op": ">=", "value": 100}


def told(rule: str, *checks: dict, reply: list | None = None) -> dict:
    with Model(reply or [check(c) for c in checks]) as model: rev = model.review(rule)
    return answer_in_words(rev, v55)


def says(out: dict) -> tuple[str, str]:
    return out["tone"], out["headline"]


def facts(out: dict) -> list[str]:
    return [f["text"] for f in out["facts"]]


def test_one_group_of_rooms() -> None:
    for rule, spec, tone, headline in (
        ("Every bedroom in a two-bedroom home must have at least 130 sf of clear floor area.", clear(130, TWO_BED), "fail", "3 of 8 bedrooms in 2-bedroom homes do not meet this rule."),
        ("Every bedroom must have at least 120 sf of clear floor area.", clear(120), "pass", "All 58 measured bedrooms meet this rule."),
        ("Micro bedrooms must have at least 122.5 sf of clear floor area.", clear(122.5, MICRO), "fail", "1 of 10 micro bedrooms does not meet this rule."),
        ("The top floor bedrooms in Building D must have at least 180 sf of clear floor area.", clear(180, {"all_of": [D, is_("level", "top")]}), "fail",
         "The one measured bedroom in Building D, on the top floor (level 5), does not meet this rule."),
        ("The micro bedrooms in Building D must fit a queen bed.", {"applies_to": "bedroom", "only": {"all_of": [D, MICRO]}, "metric": "queen_fits", "op": "==", "value": True}, "pass",
         "The one measured micro bedroom in Building D meets this rule."),
    ):
        assert says(told(rule, spec)) == (tone, headline), (says(told(rule, spec)), headline)


def test_the_counts_beside_the_answer() -> None:
    out = told("Every bedroom in a two-bedroom home must have at least 130 sf of clear floor area.", clear(130, TWO_BED))
    assert facts(out) == ["v55", "5 meet it", "3 do not", "covers 8 of 58 bedrooms", "2 homes not measured"], facts(out)
    assert [f["tone"] for f in out["facts"]] == ["", "good", "bad", "", ""]
    assert out["verdicts"] == {r["id"]: r["clear_sf"] >= 130 for r in BEDS if r["kind"] == "2B"}
    assert facts(told("Every bedroom must have at least 120 sf of clear floor area.", clear(120))) == ["v55", "58 meet it", "0 do not", "2 homes not measured"]


def test_only_homes_the_rule_could_cover_are_said_to_be_missing() -> None:
    """v55 has no rooms for A1-L3-LINK1-2B and D-L3-LINK2-2B: two-bedroom homes on level 3, one in each building."""
    level = lambda n, op="==": is_("level", n, op)
    shown = lambda *checks: [f for f in facts(answer_in_words({"status": "checked", "specs_run": list(checks)}, v55)) if "home" in f and "not measured" in f]
    for only, missing in ((None, 2), (TWO_BED, 2), (level(3), 2), (is_("level", 4, "<="), 2), (NOT_MICRO, 2), (is_("room", "BED2"), 2), (A1, 1), (D, 1), ({"all_of": [D, TWO_BED]}, 1), (is_("building", "D", "!="), 1),
                          (level(4), 0), (level("top"), 0), (is_("home_bedrooms", 3), 0), (MICRO, 0), (is_("home", "D-L3-02"), 0), ({"any_of": [level(4), {"all_of": [D, level(3)]}]}, 1)):
        assert shown(clear(100, only)) == ([f"{missing} home{'s' * (missing > 1)} not measured"] if missing else []), (only, shown(clear(100, only)))
    assert shown(clear(100, D), clear(100, {"all_of": [A1, level(4)]})) == ["1 home not measured"] and shown({**clear(60), "applies_to": "playroom"}) == [], "two groups, and playrooms"


def test_a_rule_that_flags_rooms() -> None:
    under = lambda limit, only=None: {**clear(limit, only), "op": "<"}
    for rule, spec, tone, headline in (
        ("Flag any micro bedroom with less than 125 sf of clear floor area.", under(125, MICRO), "fail", "8 of 10 micro bedrooms are flagged by this rule."),
        ("Flag any micro bedroom with less than 110 sf of clear floor area.", under(110, MICRO), "pass", "None of the 10 measured micro bedrooms is flagged by this rule."),
        ("Flag the building if a trash room is under 100 sf.", {**TRASH, "op": "<"}, "fail", "The project is flagged by this rule."),
        ("Flag the building if a trash room is under 50 sf.", {**TRASH, "op": "<", "value": 50}, "pass", "The project is not flagged by this rule."),
    ):
        out = told(rule, reply=[check(spec, mode="flag_if")])
        assert says(out) == (tone, headline), (says(out), headline)
    assert out["reading"] == ["The project is flagged when the smallest trash room is less than 50 ft²."], out["reading"]


def test_rooms_with_different_limits() -> None:
    out = told("Bedrooms in Building A1 need at least 130 sf of clear floor area and bedrooms in Building D need at least 120 sf of clear floor area.", clear(130, A1), clear(120, D))
    assert says(out) == ("fail", "11 of 43 bedrooms in Building A1 do not meet this rule.") and out["detail"] == "All 15 measured bedrooms in Building D do.", (says(out), out["detail"])
    assert facts(out) == ["v55", "bedrooms in Building A1: 32 meet it, 11 do not", "bedrooms in Building D: 15 meet it, 0 do not", "2 homes not measured"], facts(out)
    assert out["reading"] == ["Bedrooms in Building A1 pass when the clear floor area is at least 130 ft².", "Bedrooms in Building D pass when the clear floor area is at least 120 ft²."], out["reading"]
    both = told("All bedrooms except the micro bedrooms need at least 130 sf of clear floor area. Micro bedrooms need at least 125 sf of clear floor area.", clear(130, NOT_MICRO), clear(125, MICRO))
    assert says(both) == ("fail", "3 of 48 bedrooms other than micro bedrooms and 8 of 10 micro bedrooms do not meet this rule."), says(both)
    fine = told("Bedrooms in Building A1 need at least 120 sf of clear floor area and bedrooms in Building D need at least 122 sf of clear floor area.", clear(120, A1), clear(122, D))
    assert says(fine) == ("pass", "All 43 measured bedrooms in Building A1 and all 15 measured bedrooms in Building D meet this rule."), says(fine)


def test_two_checks_on_the_same_rooms_are_one_answer() -> None:
    side = {"applies_to": "bedroom", "metric": "min_clear_side_ft", "op": ">=", "value": 9.5}
    out = told("Every bedroom must have at least 130 sf of clear floor area. Every bedroom must have a shorter side of at least 9.5 ft.", clear(130), side)
    worst = [r for r in BEDS if r["clear_sf"] < 130 or r["min_clear_side_ft"] < 9.5]
    assert says(out) == ("fail", f"{len(worst)} of 58 bedrooms do not meet this rule."), says(out)
    assert {i for i, ok in out["verdicts"].items() if not ok} == {r["id"] for r in worst}


def test_the_building_and_its_numbers() -> None:
    education, homes = {"applies_to": "building", "metric": "education_sf", "op": ">=", "value": 5000}, {"applies_to": "building", "metric": "homes_reaching_lift", "op": ">=", "value": 40}
    for rule, spec, tone, headline, numbers in (
        ("Every building must have a trash room of at least 100 sf.", TRASH, "fail", "The project does not meet this rule.", ["Smallest trash room (Building D): 63 ft²", "needs at least 100 ft²", "37 ft² short"]),
        ("The project needs at least 5,000 sf of education space.", education, "pass", "The project meets this rule.", ["Education space: 5,325.2 ft²", "needs at least 5,000 ft²", "325.2 ft² to spare"]),
        ("The building may be at most 75 feet tall.", {"applies_to": "building", "metric": "max_height_ft", "op": "<=", "value": 75}, "fail", "The project does not meet this rule.", ["Building height: 78.3 ft", "needs at most 75 ft", "3.3 ft over"]),
        ("At least 40 homes must be able to reach an elevator on their own floor.", homes, "fail", "The project does not meet this rule.", ["Number of homes that can reach an elevator: at most 14", "needs at least 40"]),
        ("At most 20 homes may be able to reach an elevator.", {**homes, "op": "<=", "value": 20}, "pass", "The project meets this rule.", ["Number of homes that can reach an elevator: at most 14", "needs at most 20"]),
        ("Every home needs an unbroken way out to the public street.", {"applies_to": "building", "metric": "all_units_continuous_egress_to_row", "op": "==", "value": True}, "fail", "The project does not meet this rule.",
         ["Not every home has an unbroken way to the street"]),
    ):
        out = told(rule, spec)
        assert (says(out), facts(out)) == ((tone, headline), ["v55", *numbers]), (says(out), facts(out))
    mixed = told("Every building must have a trash room of at least 100 sf. Every bedroom must have at least 120 sf of clear floor area.", TRASH, clear(120))
    assert says(mixed) == ("fail", "The project does not meet this rule.") and mixed["detail"] == "All 58 measured bedrooms do.", (says(mixed), mixed["detail"])


def test_each_finding_can_be_read() -> None:
    out = told("Every bedroom in a two-bedroom home must have at least 129.99 sf of clear floor area.", clear(129.99, TWO_BED))
    first = out["findings"][0]
    assert (first["name"], first["room"], first["value"]) == ("A1-L2-01-2B", "second bedroom", "129.6 ft²"), first
    assert first["line"] == "Clear floor area 129.6 ft², needs at least 129.99 ft²", first["line"]
    close = told("Every bedroom must have at least 122.81 sf of clear floor area.", clear(122.81))
    assert "Clear floor area 122.8 ft², needs at least 122.81 ft²" in [f["line"] for f in close["findings"]], close["findings"]
    beds = copy.deepcopy(v55)
    beds["rooms"][0].update(type="bedroom", queen_fits=False)
    with Model([check({"applies_to": "bedroom", "metric": "queen_fits", "op": "==", "value": True})]) as model: rev = model.review("Every bedroom must fit a queen bed.", version_data=beds)
    assert [f["line"] for f in answer_in_words(rev, beds)["findings"]] == ["No queen bed fits"]
    assert answer_in_words(rev, beds)["reading"] == ["Bedrooms pass when a queen bed fits."]


def test_what_was_not_measured_is_never_called_a_pass() -> None:
    beds = copy.deepcopy(v55)
    next(r for r in beds["rooms"] if r["type"] == "bedroom")["queen_fits"] = None
    with Model([check({"applies_to": "bedroom", "metric": "queen_fits", "op": "==", "value": True})]) as model: rev = model.review("Every bedroom must fit a queen bed.", version_data=beds)
    out = answer_in_words(rev, beds)
    assert says(out) == ("hold", "57 of 58 bedrooms meet this rule. 1 could not be measured."), says(out)


def test_when_there_is_no_answer() -> None:
    asks = lambda kind, question, *more: [call("ask_clarification", {"kind": kind, "question": question}), *more]
    out = told("Every bedroom needs a 9 foot ceiling.", reply=asks("cannot_check", "The schema has no ceiling_height_ft field (only `clear_sf` and free_sf)."))
    assert says(out) == ("hold", "I can't check this from the model.") and out["detail"] == "The saved data has no ceiling height field.", (says(out), out["detail"])
    out = told("The trash room must be big enough.", reply=asks("clarification", "How large must it be, in ft2?"))
    assert says(out) == ("hold", "I need one thing made clear first.") and out["detail"] == "How large must it be, in ft²?", (says(out), out["detail"])
    out = told("Every bedroom needs 120 sf of clear floor area and a 9 foot ceiling.", reply=asks("cannot_check", "Ceiling heights are not saved.", check(clear(120))))
    assert says(out) == ("hold", "Only part of this rule could be checked."), says(out)
    assert out["detail"] == "All 58 measured bedrooms meet that part. Ceiling heights are not saved.", out["detail"]
    with Model([check(clear(130))]) as model: rev = model.review("Every bedroom must have at least 130 sf of clear floor area.")
    rev["evidence_gate"]["passed"] = False
    out = answer_in_words(rev, v55)
    assert says(out) == ("hold", "The evidence check failed, so there is no answer.") and not (out["findings"] or out["verdicts"]), out


def test_a_check_that_could_not_run_is_explained_without_code_words() -> None:
    building = lambda metric, op, value: {"applies_to": "building", "metric": metric, "op": op, "value": value}
    no_check = "The AI did not write a check that could run."
    for rule, spec, why in (
        ("Every building needs a trash room of 100 sf.", building("trash_room_sf", ">=", 100), "The saved data has no measurement for trash room."),
        ("No trash room may be over 200 sf.", building("min_trash_sf", "<=", 200), "The saved number is only the smallest or largest of the two buildings, so it can't show this for both."),
        ("Every building needs a trash room of 100 sf.", building("min_trash_sf", "over", 100), no_check),
        ("Every building needs a trash room of 100 sf.", building("min_trash_sf", ">=", "100"), no_check),
        ("Every bedroom must fit a queen bed.", {"applies_to": "bedroom", "metric": "queen_fits", "op": ">=", "value": True}, no_check),
        ("Every kitchen needs 100 sf.", {"applies_to": "kitchen", "metric": "clear_sf", "op": ">=", "value": 100}, no_check),
        ("Every building needs a trash room of 100 sf.", {"applies_to": "building", "all_of": []}, no_check),
    ):
        out = told(rule, spec)
        assert says(out) == ("hold", "I can't check this from the model.") and out["detail"] == why, (spec, says(out), out["detail"])
    rooms = {**v55, "rooms": [r for r in v55["rooms"] if r["type"] == "bedroom"]}
    with Model([check({"applies_to": "playroom", "metric": "clear_sf", "op": ">=", "value": 60})]) as model: rev = model.review("Every playroom needs 60 sf of clear floor area.", version_data=rooms)
    assert answer_in_words(rev, rooms)["detail"] == "This version has no playrooms.", answer_in_words(rev, rooms)["detail"]
    with Model("I think that is fine.") as model: rev = model.review("Every bedroom must have 120 sf clear.")
    assert says(answer_in_words(rev, v55)) == ("hold", "I couldn't turn that sentence into a check."), answer_in_words(rev, v55)
    rev = review_rule("Every bedroom must have 120 sf clear.", v55, endpoint="http://127.0.0.1:9/v1/chat/completions", model="none")
    assert says(answer_in_words(rev, v55)) == ("hold", "The local AI did not answer."), answer_in_words(rev, v55)


def test_doubts_are_said_plainly() -> None:
    out = told("Flag any micro bedroom with less than 125 sf of clear floor area.", reply=[check({**clear(125, MICRO), "op": "<"}, mode="flag_if")])
    assert out["doubts"] == ["8 of 10 is most of them. If the rule meant the opposite, it would be 2."], out["doubts"]
    out = told("Every playroom must have at least 150 sf of clear floor area.", {"applies_to": "playroom", "metric": "clear_sf", "op": ">=", "value": 150})
    assert out["doubts"] == ["10 of 10 is all of them. If the rule meant the opposite, it would be 0."], out["doubts"]
    out = told("Provide 40 homes.", {"applies_to": "building", "metric": "total_units", "op": "==", "value": 40})
    assert out["doubts"] == ["This asks for exactly 40. If the rule means at least 40, say “at least”."], out["doubts"]
    assert told("Every bedroom must have at least 130 sf of clear floor area.", clear(130))["doubts"] == []


def test_no_saved_review_is_explained_in_code_words() -> None:
    seen, data = 0, {}
    for trace in sorted((SLICE_B / "runs").glob("*/trace.jsonl")):
        for line in trace.read_text().splitlines():
            rev = json.loads(line).get("review")
            if not rev or not rev.get("version") or "status" not in rev: continue
            vd = data.setdefault(rev["version"], load_version_data(rev["version"]))
            out = answer_in_words(rev, vd); seen += 1
            text = " ".join([out["headline"], out["detail"], *facts(out), *out["reading"], *out["assumptions"], *out["doubts"], *(f["name"] + f["line"] + f["value"] for f in out["findings"])])
            assert not re.search(r"[a-z]_[a-z]|schema|\bft2\b|\bm2\b|\bNone\b(?! (?:of|is|are)\b)|\{|\bnull\b", text), (trace.parent.name, text[:400])
            assert not out["headline"][0].islower() and out["headline"].endswith("."), out["headline"]
    assert seen > 300, seen


def compared(old: str, new: str, *specs: dict) -> dict:
    return compare(list(specs), "any", load_version_data(old), load_version_data(new))["answer"]


def under(version: str, needs: float, kind: str = "") -> set[str]:
    return {r["id"] for r in load_version_data(version)["rooms"] if r["type"] == "bedroom" and kind in r["kind"] and r["clear_sf"] < needs}


def ids(version: str) -> set[str]:
    return {r["id"] for r in load_version_data(version)["rooms"]}


def size(version: str, room: str) -> str:
    return f"{next(r['clear_sf'] for r in load_version_data(version)['rooms'] if r['id'] == room):.1f}".removesuffix(".0") + " ft²"


def test_rooms_compared_between_two_versions() -> None:
    out = compared("v30", "v31", clear(120))
    assert says(out) == ("pass", "v30: 1 of 58 failed → v31: 0 of 58 failed (1 fixed)"), says(out)
    assert facts(out) == ["v30 → v31", "1 fixed", "0 still failing", "0 new"], facts(out)
    assert out["states"] == {i: {"state": "fixed", "words": f"fixed in v31 ({size('v31', i)})"} for i in under("v30", 120)}, out["states"]

    out, left = compared("v27", "v55", clear(120)), under("v27", 120) - ids("v55")
    assert len(left) == 1 and says(out) == ("pass", "v27: 10 of 58 failed → v55: 0 of 58 failed (9 fixed, 1 not in v55)"), says(out)
    assert out["states"][left.pop()] == {"state": "gone", "words": "not in v55"}
    assert out["detail"] == "A failing room counts as fixed only if v55 has the same room and it passes there."

    out, were, are = compared("v29", "v55", clear(130, TWO_BED)), under("v29", 130, "2B"), under("v55", 130, "2B")
    assert were & are and out["tone"] == "fail" and out["headline"].startswith(f"Bedrooms in 2-bedroom homes · v29: {len(were)} of 8 failed → v55: {len(are)} of 8 failed ("), says(out)
    assert out["states"][min(were & are)] == {"state": "still", "words": f"still failing in v55 ({size('v55', min(were & are))})"}

    out = compared("v31", "v29", clear(120))
    assert says(out) == ("fail", "v31: 0 of 58 failed → v29: 10 of 58 failed (10 new)"), says(out)
    assert {f["id"] for f in out["new"]} == under("v29", 120) and all(re.fullmatch(r"Clear floor area [\d.]+ ft², needs at least 120 ft²", f["line"]) for f in out["new"]), out["new"]
    assert says(compared("v53", "v55", clear(120))) == ("pass", "v53: 0 of 58 failed → v55: 0 of 58 failed (no change)")


def test_rooms_that_left_the_rule_are_not_called_fixed() -> None:
    old, new = copy.deepcopy(v55), copy.deepcopy(v55)
    first, second = [r for r in new["rooms"] if r["id"] in under("v55", 130, "2B")][:2]
    for r in new["rooms"]:
        if r["home"] == first["home"]: r["kind"] = "3B"
        if r["id"] == second["id"]: r["clear_sf"] = None
    new.update(version="v99", requested_version="v99")
    out = compare([clear(130, TWO_BED)], "any", old, new)["answer"]
    assert out["states"][first["id"]] == {"state": "gone", "words": "not covered by this rule in v99"}, out["states"]
    assert out["states"][second["id"]] == {"state": "gone", "words": "not measured in v99"}, out["states"]


def test_a_later_version_is_told_what_each_problem_was_before() -> None:
    """On the newest version, each room that fails now says how it was in the earlier one, and the problems that went away are listed."""
    out, were, are = compared("v29", "v55", clear(130, TWO_BED)), under("v29", 130, "2B"), under("v55", 130, "2B")
    assert {i: w["state"] for i, w in out["before"].items()} == {i: "still" if i in were else "new" for i in are}, out["before"]
    assert out["before"][min(were & are)]["words"] == f"already failing in v29 ({size('v29', min(were & are))})"
    out = compared("v27", "v55", clear(120))
    assert out["before"] == {} and {f["id"] for f in out["no_longer"]} == under("v27", 120), out["no_longer"]
    assert {f["words"] for f in out["no_longer"]} == {f"fixed in v55 ({size('v55', i)})" if i in ids("v55") else "not in v55" for i in under("v27", 120)} and all(f["name"] and f["room"] and f["line"] for f in out["no_longer"]), out["no_longer"]
    assert compared("v53", "v55", TRASH)["before"] == {"building:min_trash_sf": {"state": "new", "words": "met this rule in v53 (117 ft²)"}}
    assert compared("v53", "v55", TRASH)["no_longer"] == []

    old, new = copy.deepcopy(v55), copy.deepcopy(v55)
    new.update(version="v99", requested_version="v99")
    added, unmeasured, moved = [r for r in old["rooms"] if r["id"] in under("v55", 130, "2B")][:3]
    old["rooms"] = [r for r in old["rooms"] if r["id"] != added["id"]]; unmeasured["clear_sf"] = None; moved["kind"] = "3B"
    before = compare([clear(130, TWO_BED)], "any", old, new)["answer"]["before"]
    assert [before[r["id"]]["words"] for r in (added, unmeasured, moved)] == ["not in v55", "not measured in v55", "not covered by this rule in v55"], before


def test_a_number_beside_what_became_of_a_room_never_contradicts_it() -> None:
    old, new = copy.deepcopy(v55), copy.deepcopy(v55)
    new.update(version="v99", requested_version="v99")
    room, other = [r for r in old["rooms"] if r["id"] in under("v55", 130)][:2]
    here, there = (next(r for r in new["rooms"] if r["id"] == x["id"]) for x in (room, other))
    room["queen_fits"], here["queen_fits"] = False, True  # fixed by the bed, with the same floor area
    either = {"applies_to": "bedroom", "any_of": [is_("clear_sf", 130, ">="), is_("queen_fits", True)]}
    assert compare([either], "any", old, new)["answer"]["states"][room["id"]] == {"state": "fixed", "words": "fixed in v99"}
    there["clear_sf"], there["min_clear_side_ft"] = 140.0, 5.5  # big enough now, but too narrow
    both = {"applies_to": "bedroom", "all_of": [is_("clear_sf", 130, ">="), is_("min_clear_side_ft", 7, ">=")]}
    assert compare([both], "any", old, new)["answer"]["states"][other["id"]] == {"state": "still", "words": "still failing in v99 (shorter side 5.5 ft)"}
    beds = {**either, "any_of": [is_("queen_fits", True)]}
    room["queen_fits"] = here["queen_fits"] = False
    assert compare([beds], "any", old, new)["answer"]["states"][room["id"]] == {"state": "still", "words": "still failing in v99"}, "a bed has no number"


def test_flagged_rooms_compared() -> None:
    out = compared("v27", "v55", {**clear(120), "op": "<", "mode": "flag_if"})
    assert says(out) == ("pass", "v27: 10 of 58 flagged → v55: 0 of 58 flagged (9 no longer flagged, 1 not in v55)"), says(out)
    assert facts(out)[1:] == ["9 no longer flagged", "1 not in v55", "0 still flagged", "0 newly flagged"], facts(out)
    flagged = {**clear(120), "op": "<", "mode": "flag_if"}
    for a, b, words in (("v31", "v29", "not flagged"), ("v27", "v29", "already flagged")):
        before = compared(a, b, flagged)["before"]
        assert before and all(w["words"] == f"{words} in {a} ({size(a, i)})" for i, w in before.items()), before


def test_totals_compared() -> None:
    height = {"applies_to": "building", "metric": "max_height_ft", "op": "<=", "value": 75}
    ways = {"applies_to": "building", "metric": "all_units_continuous_egress_to_row", "op": "==", "value": True}
    for old, new, spec, tone, headline in (
        ("v12", "v14", TRASH, "pass", "Smallest trash room · v12: 99 ft² → v14: 144 ft² (now meets this rule)"),
        ("v12", "v55", TRASH, "fail", "Smallest trash room · v12: 99 ft² → v55: 63 ft² (still does not meet this rule)"),
        ("v45", "v55", TRASH, "fail", "Smallest trash room · v45: 117 ft² → v55: 63 ft² (no longer meets this rule)"),
        ("v31", "v45", TRASH, "pass", "Smallest trash room · v31: 144 ft² → v45: 117 ft² (still meets this rule)"),
        ("v43", "v55", height, "fail", "Building height · v43: 74.9 ft → v55: 78.3 ft (no longer meets this rule)"),
        ("v29", "v55", ways, "fail", "v29: not every home has an unbroken way to the street → v55: not every home has an unbroken way to the street (still does not meet this rule)"),
        ("v45", "v55", {**TRASH, "op": "<", "mode": "flag_if"}, "fail", "Smallest trash room · v45: 117 ft² → v55: 63 ft² (now flagged)"),
    ):
        out = compared(old, new, spec)
        assert says(out) == (tone, headline), (says(out), headline)
    out = compared("v12", "v55", TRASH)
    assert facts(out) == ["v12 → v55", "needs at least 100 ft²", "37 ft² short in v55"] and out["states"] == {"building:min_trash_sf": {"state": "still", "words": "still failing in v55 (63 ft²)"}}, (facts(out), out["states"])


def test_several_totals_are_compared_one_by_one() -> None:
    both = {"applies_to": "building", "all_of": [{"metric": "min_trash_sf", "op": ">=", "value": 100}, {"metric": "education_sf", "op": ">=", "value": 5000}]}
    out = compared("v12", "v14", both)  # trash 99 -> 144, education 5130 -> 4937.5
    assert says(out) == ("fail", "v12 → v14: the project still does not meet this rule"), says(out)
    assert facts(out) == ["v12 → v14", "Smallest trash room: 99 ft² → 144 ft²", "needs at least 100 ft²", "Education space: 5,130 ft² → 4,937.5 ft²", "needs at least 5,000 ft²"], facts(out)
    assert [f["tone"] for f in out["facts"]] == ["", "good", "", "bad", ""]
    assert out["states"] == {"building:min_trash_sf": {"state": "fixed", "words": "fixed in v14 (144 ft²)"}}, out["states"]
    assert [f["id"] for f in out["new"]] == ["building:education_sf"], out["new"]


def test_rooms_and_a_total_compared_together() -> None:
    out = compared("v30", "v55", TRASH, clear(120))
    assert says(out) == ("fail", "Smallest trash room · v30: 144 ft² → v55: 63 ft² (no longer meets this rule)"), says(out)
    assert out["detail"].startswith("v30: 1 of 58 failed → v55: 0 of 58 failed (1 fixed)."), out["detail"]


def test_a_comparison_one_version_cannot_answer() -> None:
    lift = {"applies_to": "building", "metric": "homes_reaching_lift", "op": ">=", "value": 40}
    out = compare([lift], "any", load_version_data("v55"), load_version_data("v12"))
    assert out == {"comparable": False, "warning": "The saved data for v12 has no value for the number of homes that can reach an elevator."}, out


def test_a_number_known_only_as_a_ceiling_is_said_that_way() -> None:
    vd = copy.deepcopy(load_version_data("v55")); vd["building"].update(homes_reaching_lift=None, homes_reaching_lift_at_most=46)
    res = run_check({"applies_to": "building", "metric": "homes_reaching_lift", "op": ">=", "value": 40}, vd)
    assert "missing" in res["error"] and plainly(res["error"]) == "The saved data for v55 has no exact value for the number of homes that can reach an elevator, only that it is at most 46.", (res["error"], plainly(res["error"]))
    vd["building"].pop("homes_reaching_lift_at_most")
    res = run_check({"applies_to": "building", "metric": "homes_reaching_lift", "op": ">=", "value": 40}, vd)
    assert plainly(res["error"]) == "The saved data for v55 has no value for the number of homes that can reach an elevator.", plainly(res["error"])


def test_a_group_that_meets_only_its_own_limit_is_not_said_to_meet_the_rule() -> None:
    """All 8 bedrooms under 125 sf are micro bedrooms, so "all 10 micro bedrooms do" would deny the sentence before it."""
    width = {"applies_to": "bedroom", "metric": "min_clear_side_ft", "op": ">=", "value": 9, "only": MICRO}
    out = told("Bedrooms need 125 sf clear; micro bedrooms must also be at least 9 ft wide.", clear(125), width)
    assert (out["headline"], out["detail"]) == ("8 of 58 bedrooms do not meet this rule.", "All 10 measured micro bedrooms meet the other limit: the shorter side is at least 9 ft."), (out["headline"], out["detail"])


def main() -> int:
    failed = 0
    for name, test in [(n, t) for n, t in globals().items() if n.startswith("test_")]:
        try: test()
        except Exception as err: failed += 1; print(f"FAIL {name}: {type(err).__name__} {str(err)[:600]}")
        else: print(f"PASS {name}")
    print(f"{'PASS' if not failed else 'FAIL'}: {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
