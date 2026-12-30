"""The project's own requirements, checked by code on any version. Expected results are read off the saved numbers by hand.

    python3 evals/test_requirements.py
"""
from __future__ import annotations

import copy
import json
import sys
import tempfile
from pathlib import Path

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B))

from first_occupant.marks import DEFAULT_MARKS_PATH, record_mark
from first_occupant.requirements import REQUIREMENTS, check_requirements
from first_occupant.store import load_version_data

NO_MARKS = Path("no-such-folder/marks.json")


def checked(version: str | dict, previous: str | None = None, marks: Path = NO_MARKS) -> dict:
    vd = load_version_data(version) if isinstance(version, str) else version
    return check_requirements(vd, load_version_data(previous) if previous else None, marks_path=marks)


def row(out: dict, rid: str) -> dict:
    return next(r for r in out["rows"] if r["id"] == rid)


def by_tone(out: dict) -> dict[str, list[str]]:
    return {tone: sorted(r["id"] for r in out["rows"] if r["tone"] == tone) for tone in ("fail", "hold", "pass")}


def test_v55_meets_ten_of_fourteen() -> None:
    out = checked("v55")  # trash room D 63, smallest amenity 456, height 78.293, at most 14 homes with a way out
    assert by_tone(out) == {"fail": ["amenity", "height", "street", "trash"], "hold": [],
                            "pass": ["bcc", "bedrooms", "education", "elevators", "exits", "homes", "laundry", "mail", "open", "types"]}, by_tone(out)
    assert out["headline"] == "v55 meets 10 of the 14 requirements this app can measure." and out["tone"] == "fail", out["headline"]
    assert [r["id"] for r in out["rows"]][:4] == ["amenity", "trash", "height", "street"], "what fails comes first"
    assert row(out, "trash")["numbers"] == ["Smallest trash room (Building D): 63 ft²", "needs at least 100 ft²", "37 ft² short"], row(out, "trash")
    assert row(out, "street")["numbers"] == ["Number of homes with an unbroken way to the street: at most 14", "needs at least 46"], row(out, "street")
    assert row(out, "bedrooms")["numbers"] == ["58 meet it", "0 do not", "2 homes not measured"], row(out, "bedrooms")


def test_every_requirement_has_words_a_reader_and_the_ai_can_use() -> None:
    assert len({r["id"] for r in REQUIREMENTS}) == len(REQUIREMENTS) == 14
    for r in checked("v55")["rows"]: assert r["title"] and r["rule"].endswith(".") and "_" not in r["title"] + r["rule"] + " ".join(r["numbers"]), r
    assert len(checked("v55")["cannot"]) >= 6 and all("_" not in line for line in checked("v55")["cannot"])


def test_what_an_older_save_never_measured_is_not_called_met_or_missed() -> None:
    out = checked("v12")  # no floor heights saved, so no ways out
    assert row(out, "street")["tone"] == "hold" and row(out, "street")["numbers"] == ["The saved data for v12 has no value for the number of homes with an unbroken way to the street."], row(out, "street")
    met, missed = by_tone(out)["pass"], by_tone(out)["fail"]
    assert out["headline"] == f"v12 meets {len(met)} of the 14 requirements this app can measure." and out["detail"].endswith("1 could not be measured in v12."), (out["headline"], out["detail"], missed)


def test_a_number_known_only_as_a_ceiling_does_not_count_as_met() -> None:
    vd = copy.deepcopy(load_version_data("v55"))
    vd["building"].update(homes_with_continuous_egress_to_row=None, homes_with_continuous_egress_to_row_at_most=46)
    out = row(checked(vd), "street")
    assert (out["tone"], out["numbers"]) == ("hold", ["The saved data for v55 has no exact value for the number of homes with an unbroken way to the street, only that it is at most 46."]), out


def test_what_changed_since_the_version_before() -> None:
    out = checked("v55", "v53")  # trash D 117 -> 63, amenities 4 -> 3 (smallest 450 -> 456), mail 156.8 -> 100, laundry 236.2 -> 196, education 5567 -> 5325.2; height 78.253 -> 78.293 is half an inch
    changed = {r["id"]: r["was"] for r in out["rows"] if r["was"]}
    assert out["previous"] == "v53" and changed["trash"] == "In v53 the smallest trash room was 117 ft².", changed
    assert changed["amenity"] == "In v53 the smallest amenity space was 450 ft² and the number of amenity spaces was 4." and changed["education"] == "In v53 the education space was 5,567 ft².", changed
    assert set(changed) == {"trash", "amenity", "mail", "laundry", "education"}, changed
    assert row(checked("v31", "v29"), "bedrooms")["was"] == "In v29, 10 of 58 did not.", row(checked("v31", "v29"), "bedrooms")
    assert not any(r["was"] for r in checked("v55")["rows"])


def test_his_earlier_marks_still_belong_to_the_same_findings() -> None:
    out = checked("v55", marks=DEFAULT_MARKS_PATH)
    marks = {r["id"]: f["prior_mark"]["mark"] for r in out["rows"] for f in r["findings"] if "prior_mark" in f}
    assert marks == {"amenity": "accept", "height": "accept", "trash": "right"}, marks
    assert out["detail"].startswith("It misses 4: amenity rooms, trash rooms, building height and way to the street. You accepted 2 of them."), out["detail"]
    assert [r["accepted"] for r in out["rows"][:4]] == [True, False, True, False], out["rows"][:4]


def test_a_miss_he_accepted_counts_again_once_it_gets_worse() -> None:
    vd = copy.deepcopy(load_version_data("v55")); vd.update(version="v99", requested_version="v99")
    vd["building"]["max_height_ft"] = 80.0
    out = checked(vd, marks=DEFAULT_MARKS_PATH)
    assert not row(out, "height")["accepted"] and row(out, "height")["findings"][0]["prior_mark"]["stale_accept"], row(out, "height")


def test_every_miss_accepted_is_neither_a_pass_nor_a_failure() -> None:
    vd = copy.deepcopy(load_version_data("v55"))
    vd["building"].update(d_trash_sf=141.8, min_trash_sf=141.8, homes_with_continuous_egress_to_row=46, all_units_continuous_egress_to_row=True)
    out = checked(vd, marks=DEFAULT_MARKS_PATH)
    assert (out["tone"], out["headline"]) == ("hold", "v55 meets 12 of the 14 requirements this app can measure."), out["headline"]
    assert out["detail"] == "It misses 2: amenity rooms and building height. You accepted both.", out["detail"]
    vd["building"].update(amenity_min_sf=600, max_height_ft=75)
    assert (checked(vd)["tone"], checked(vd)["headline"], checked(vd)["detail"]) == ("pass", "v55 meets all 14 requirements this app can measure.", "")


def test_a_failing_bedroom_is_named() -> None:
    out = row(checked("v29"), "bedrooms")
    assert out["tone"] == "fail" and out["numbers"][:2] == ["48 meet it", "10 do not"] and len(out["lines"]) == 10, out["numbers"]
    small = {r["home"] for r in load_version_data("v29")["rooms"] if r["type"] == "bedroom" and r["clear_sf"] < 120}
    assert {line["name"] for line in out["lines"]} == small


def test_a_mark_on_a_requirement_keeps_the_number_it_was_about() -> None:
    with tempfile.TemporaryDirectory() as folder:
        marks = Path(folder) / "marks.json"
        finding = row(checked("v55"), "trash")["findings"][0]
        out = record_mark(version="v55", finding_id=finding["id"], mark="accept", metric=finding["metric"], context=finding, marks_path=marks, store_dir=Path(folder), regressions_path=Path(folder) / "r.json")
        assert (out["mark"]["op"], out["mark"]["threshold"], out["mark"]["value"]) == (">=", 100, 63.0), out["mark"]
        assert row(checked("v55", marks=marks), "trash")["accepted"]
        smaller = copy.deepcopy(load_version_data("v55")); smaller["building"].update(d_trash_sf=50.0, min_trash_sf=50.0)
        assert not row(checked(smaller, marks=marks), "trash")["accepted"]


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
