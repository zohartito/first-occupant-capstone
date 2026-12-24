"""Zohar's own marks: what an earlier "I accept it" covers, and what it no longer covers.

    python3 evals/test_marks.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B))

from first_occupant.marks import annotate_review_with_marks, record_mark
from first_occupant.wording import finding_in_words


def finding(op: str, limit: float, value: float, mode: str = "pass_if", version: str = "v55") -> dict:
    return {"id": "building:max_height_ft", "version": version, "metric": "max_height_ft", "op": op, "threshold": limit, "value": value, "unit": "ft", "mode": mode}


def accepted(first: dict, later: dict) -> bool:
    """Accept `first`, then see whether `later` counts as accepted too."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder); (root / "store").mkdir()
        (root / "store" / f"{first['version']}__a.json").write_text(json.dumps({"rule_text": "A rule.", "findings": [first], "specs_run": [{}]}))
        record_mark(version=first["version"], finding_id=first["id"], mark="accept", metric=first["metric"], marks_path=root / "store" / "marks.json", store_dir=root / "store", regressions_path=root / "r.json")
        out = annotate_review_with_marks({"findings": [dict(later)]}, marks_path=root / "store" / "marks.json")["findings"][0]
        assert out["prior_mark"]["stale_accept"] is not out["accepted"], out
        return out["accepted"]


def test_an_accepted_miss_counts_again_once_it_is_worse() -> None:
    at_most, at_least = finding("<=", 75, 78.3), finding(">=", 600, 456)
    assert accepted(at_most, finding("<=", 75, 78.3, version="v73")) and accepted(at_most, finding("<=", 75, 76))
    assert not accepted(at_most, finding("<=", 75, 80))
    assert accepted(at_least, finding(">=", 600, 500)) and not accepted(at_least, finding(">=", 600, 400))
    exact = finding("==", 40, 46)
    assert accepted(exact, finding("==", 40, 44)) and not accepted(exact, finding("==", 40, 48)) and not accepted(exact, finding("==", 40, 30))


def test_a_rule_that_flags_works_the_same_way() -> None:
    over, under = finding(">", 75, 78.3, "flag_if"), finding("<", 600, 456, "flag_if")
    assert accepted(over, finding(">", 75, 76, "flag_if")) and not accepted(over, finding(">", 75, 80, "flag_if"))
    assert accepted(under, finding("<", 600, 500, "flag_if")) and not accepted(under, finding("<", 600, 400, "flag_if"))


def test_the_same_limit_said_the_other_way_round_is_the_same_limit() -> None:
    said, flagged = finding("<=", 75, 78.3), finding(">", 75, 78.3, "flag_if")
    assert accepted(said, flagged) and accepted(flagged, said)
    assert not accepted(said, finding("<=", 70, 78.3)) and not accepted(said, finding("<", 75, 78.3, "flag_if"))


def test_an_accept_with_no_number_saved_covers_only_its_own_version() -> None:
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        record_mark(version="v55", finding_id="building:max_height_ft", mark="accept", metric="max_height_ft", marks_path=root / "marks.json", store_dir=root, regressions_path=root / "r.json")
        for version, covered in (("v55", True), ("v73", False)):
            out = annotate_review_with_marks({"findings": [finding("<=", 75, 78.3, version=version)]}, marks_path=root / "marks.json")["findings"][0]
            assert out["accepted"] is covered, (version, out)


def test_a_mark_can_bring_the_finding_it_is_about() -> None:
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        about = {**finding(">", 75, 78.3, "flag_if"), "rule_text": "Flag any building over 75 feet.", "spec": {"applies_to": "building", "mode": "flag_if", "metric": "max_height_ft", "op": ">", "value": 75}}
        out = record_mark(version="v73", finding_id=about["id"], mark="wrong", metric="max_height_ft", context=about, marks_path=root / "marks.json", store_dir=root, regressions_path=root / "r.json")
        assert {k: out["mark"][k] for k in ("op", "threshold", "value", "mode", "rule_text")} == {"op": ">", "threshold": 75, "value": 78.3, "mode": "flag_if", "rule_text": "Flag any building over 75 feet."}, out["mark"]
        assert out["regression_case"]["flagged_spec"] == about["spec"]


def told(first: dict, mark: str, later: dict) -> tuple[str | None, str]:
    """Mark `first`, then see `later`: which button shows as pressed, and what is said about the earlier mark."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        record_mark(version=first["version"], finding_id=first["id"], mark=mark, metric=first["metric"], context={**first, "rule_text": "A rule."}, marks_path=root / "marks.json", store_dir=root, regressions_path=root / "r.json")
        out = finding_in_words(annotate_review_with_marks({"findings": [{**later, "target_type": "building"}]}, marks_path=root / "marks.json")["findings"][0], {})
        return out["marked"], out["earlier"]


def test_an_earlier_mark_is_said_in_words() -> None:
    tall = finding("<=", 75, 78.293)
    now = lambda *about, **more: finding(*about, version="v73", **more)
    for mark, later, pressed, words in (
        ("accept", tall, "accept", ""),
        ("accept", now("<=", 75, 78.293), "accept", "You accepted this in v55 at 78.3 ft."),
        ("accept", now(">", 75, 78.293, mode="flag_if"), "accept", "You accepted this in v55 at 78.3 ft."),
        ("accept", now("<=", 75, 80), None, "You accepted this in v55 at 78.3 ft. It is worse now, so it counts again."),
        ("accept", now("<=", 70, 78.293), None, "You accepted this in v55 when the limit was at most 75 ft, so it counts again."),
        ("accept", finding("<=", 70, 78.293), None, "You accepted this in v55 when the limit was at most 75 ft, so it counts again."),
        ("right", tall, "right", ""),
        ("right", now("<=", 75, 80), None, "You marked this right in v55 at 78.3 ft."),
        ("wrong", now("<=", 70, 80), None, "You marked this wrong in v55 when the limit was at most 75 ft."),
        ("change", now("<=", 75, 78.293), None, "You said you'd change this in v55 at 78.3 ft."),
    ):
        assert told(tall, mark, later) == (pressed, words), (mark, later, told(tall, mark, later))


def test_a_mark_without_a_number_is_still_said() -> None:
    way = {"id": "building:all_units_continuous_egress_to_row", "version": "v55", "metric": "all_units_continuous_egress_to_row", "op": "==", "threshold": True, "value": False, "unit": "bool", "mode": "pass_if"}
    assert told(way, "accept", {**way, "version": "v60"}) == ("accept", "You accepted this in v55.")
    assert told({k: v for k, v in finding("<=", 75, 78.3).items() if k not in ("op", "threshold", "value")}, "accept", finding("<=", 75, 78.3, version="v73")) == (None, "You accepted this in v55, with no number saved, so it counts again.")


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
