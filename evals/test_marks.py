"""Marks: what an earlier "I accept it" covers, and what it no longer covers.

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
from first_occupant.store import VersionStore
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


def told(first: dict, mark: str, later: dict, note: str = "") -> tuple[str | None, str]:
    """Mark `first`, then see `later`: which button shows as pressed, and what is said about the earlier mark."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        record_mark(version=first["version"], finding_id=first["id"], mark=mark, note=note, metric=first["metric"], context={**first, "rule_text": "A rule."}, marks_path=root / "marks.json", store_dir=root, regressions_path=root / "r.json")
        out = finding_in_words(annotate_review_with_marks({"findings": [{**later, "target_type": "building"}]}, marks_path=root / "marks.json")["findings"][0], {})
        return out["marked"], out["earlier"]


def test_an_earlier_mark_is_said_in_words() -> None:
    tall = finding("<=", 75, 78.293)
    now = lambda *about, **more: finding(*about, version="v73", **more)
    for mark, later, pressed, words in (
        ("accept", tall, "accept", ""),
        ("accept", now("<=", 75, 78.293), None, "You accepted this in v55 at 78.3 ft."),  # it still counts, but the button is for a mark on this version
        ("accept", now(">", 75, 78.293, mode="flag_if"), None, "You accepted this in v55 at 78.3 ft."),
        ("accept", now("<=", 75, 80), None, "You accepted this in v55 at 78.3 ft. It is worse now, so it counts again."),
        ("accept", now("<=", 75, 78.33), None, "You accepted this in v55 at 78.29 ft. It is worse now, so it counts again."),  # not "at 78.3 ft" beside a height of 78.3 ft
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
    assert told(way, "accept", {**way, "version": "v60"}) == (None, "You accepted this in v55.")
    assert told({k: v for k, v in finding("<=", 75, 78.3).items() if k not in ("op", "threshold", "value")}, "accept", finding("<=", 75, 78.3, version="v73")) == (None, "You accepted this in v55, with no number saved, so it counts again.")


def test_an_earlier_mark_comes_with_its_note_and_with_at_most() -> None:
    ways = {"id": "building:homes_reaching_lift", "version": "v29", "metric": "homes_reaching_lift", "op": ">=", "threshold": 40, "value": 14, "unit": "homes", "mode": "pass_if",
            "evidence": [{"metric": "homes_reaching_lift", "op": ">=", "threshold": 40, "value": 14, "at_most": True, "unit": "homes", "passed": False}]}
    assert told(ways, "change", {**ways, "version": "v73"}, "move the core") == (None, "You said you'd change this in v29, when it was at most 14. Your note: “move the core”")
    assert told(ways, "change", {**ways, "version": "v73"}) == (None, "You said you'd change this in v29, when it was at most 14.")
    assert told(finding("<=", 75, 78.293), "accept", finding("<=", 75, 80, version="v73"), "the parapet") == (None, "You accepted this in v55 at 78.3 ft. It is worse now, so it counts again. Your note: “the parapet”")


# ---------- taking a mark back ----------
class Marks:
    """A marks file and a file of the app's own tests, both empty, and one finding to mark."""

    def __enter__(self) -> "Marks":
        self.folder = tempfile.TemporaryDirectory(); self.root = Path(self.folder.name); self.marks, self.tests = self.root / "marks.json", self.root / "tests.json"
        return self

    def __exit__(self, *_: object) -> None: self.folder.cleanup()

    def mark(self, how: str, version: str = "v55", author: str = "human", limit: float = 75, note: str = "") -> dict:
        about = {**finding("<=", limit, 78.3, version=version), "rule_text": f"No building may be taller than {limit} feet.", "spec": {"applies_to": "building", "metric": "max_height_ft", "op": "<=", "value": limit}}
        return record_mark(version=version, finding_id=about["id"], metric="max_height_ft", mark=how, note=note, author=author, context=about, marks_path=self.marks, store_dir=self.root, regressions_path=self.tests)

    def shown(self, version: str = "v55", limit: float = 75) -> tuple[str | None, str]:
        out = annotate_review_with_marks({"findings": [{**finding("<=", limit, 78.3, version=version), "target_type": "building"}]}, marks_path=self.marks)["findings"][0]
        said = finding_in_words(out, {})
        return said["marked"], said["earlier"]

    def cases(self) -> list[str]: return [c["source_mark_id"] for c in json.loads(self.tests.read_text())["cases"]] if self.tests.exists() else []


def test_a_mark_can_be_taken_back() -> None:
    for how in ("right", "wrong", "change", "accept"):
        with Marks() as m:
            m.mark(how)
            assert m.shown()[0] == how and len(m.cases()) == (how == "wrong"), how
            out = m.mark("undo")
            assert m.shown() == (None, "") and m.cases() == [], (how, m.shown(), m.cases())
            assert (out["counter_metric"]["human_marks"], out["counter_metric"]["wrong_share_pct"]) == (0, None), out["counter_metric"]
            assert [x["mark"] for x in json.loads(m.marks.read_text())["marks"]] == [how, "undo"], "what happened stays on file"
            m.mark("accept"); assert m.shown()[0] == "accept", "it can be marked again"


def test_taking_a_mark_back_brings_back_what_was_said_on_another_version() -> None:
    with Marks() as m:
        m.mark("accept", "v55"); m.mark("right", "v73"); m.mark("wrong", "v73")
        assert m.shown("v73")[0] == "wrong"
        m.mark("undo", "v73")
        assert m.shown("v73") == (None, "You accepted this in v55 at 78.3 ft.") and m.shown("v55") == ("accept", ""), (m.shown("v73"), m.shown("v55"))


def test_only_a_mark_that_is_there_can_be_taken_back() -> None:
    with Marks() as m:
        m.mark("wrong", author="agent"); m.mark("accept", "v55")
        for version, author in (("v73", "human"), ("v73", "agent")):
            try: m.mark("undo", version, author); raise AssertionError("nothing to take back, yet no error")
            except ValueError as err: assert "no mark" in str(err), err
        m.mark("undo", "v55", "agent")
        assert m.shown() == ("accept", "") and m.cases() == [], "an agent takes back its own mark, never his"


def test_wrong_makes_one_test_and_a_change_of_mind_removes_it() -> None:
    with Marks() as m:
        m.mark("wrong"); m.mark("wrong", note="the parapet does not count")
        assert m.cases() == ["M0002"], m.cases()
        m.mark("wrong", "v73"); assert m.cases() == ["M0002", "M0003"]
        m.mark("right"); assert m.cases() == ["M0003"], m.cases()


def test_marks_at_two_limits_are_kept_apart() -> None:
    with Marks() as m:
        m.mark("wrong"); m.mark("right", limit=70)
        assert m.shown() == ("wrong", "") and m.shown(limit=70) == ("right", ""), (m.shown(), m.shown(limit=70))
        assert m.cases() == ["M0001"], "marking another rule right says nothing about this one"
        m.mark("undo", limit=70)
        assert m.shown() == ("wrong", "") and m.cases() == ["M0001"], (m.shown(), m.cases())
        assert m.shown("v73", 60) == (None, "You marked this wrong in v55 when the limit was at most 75 ft."), m.shown("v73", 60)


def test_a_mark_made_without_a_review_speaks_for_one_limit_too() -> None:
    """The command line and the MCP tool may have no saved review to read the limit from. His earlier marks have it."""
    at_70, at_75 = ({"rule_text": f"No building may be taller than {limit} feet."} for limit in (70, 75))
    for last, tests, taken in (({"mark": "right", **at_70}, ["M0001"], None), ({"mark": "undo"}, ["M0001"], ["M0002"]), ({"mark": "undo", **at_75}, ["M0002"], ["M0001"])):
        with Marks() as m:
            m.mark("wrong"); m.mark("wrong", limit=70)
            out = record_mark(version="v55", finding_id="building:max_height_ft", metric="max_height_ft", marks_path=m.marks, store_dir=m.root / "none", regressions_path=m.tests, **last)
            assert (m.cases(), out["mark"].get("takes_back")) == (tests, taken), (last, m.cases(), out["mark"].get("takes_back"))


def test_a_mark_on_a_rule_nobody_can_find_is_not_saved_without_its_limit() -> None:
    """It would show nowhere, and still count."""
    with Marks() as m:
        m.mark("wrong"); before = m.marks.read_text()
        for how, version, rule in [(how, version, "A rule he never marked.") for how in ("right", "accept", "change", "wrong") for version in ("v55", "v73")] + [("right", "v73", None)]:
            for metric in ("max_height_ft", None):
                try: record_mark(version=version, finding_id="building:max_height_ft", metric=metric, mark=how, rule_text=rule, marks_path=m.marks, store_dir=m.root / "none", regressions_path=m.tests)
                except ValueError as err: assert version in str(err) and (rule or "") in str(err), err
                else: raise AssertionError(f"{how!r} on {version} was saved without a limit")
        assert m.marks.read_text() == before and m.cases() == ["M0001"] and m.shown() == ("wrong", ""), m.shown()


def test_the_latest_word_on_another_version_does_not_hide_this_ones_own() -> None:
    with Marks() as m:
        m.mark("accept", "v55"); m.mark("right", "v73")
        assert m.shown("v55") == ("accept", "") and m.shown("v73") == ("right", ""), (m.shown("v55"), m.shown("v73"))
        assert m.shown("v80") == (None, "You marked this right in v73 at 78.3 ft."), m.shown("v80")


def test_a_mark_keeps_the_limit_of_the_rule_it_was_made_on() -> None:
    with Marks() as m:
        for label, limit in (("a", 60), ("b", 75), ("workbench", 70)):
            f = {**finding("<=", limit, 78.3), "tool_call_id": "rc-1"}
            VersionStore(m.root).save({"version": "v55", "rule_text": f"At most {limit} ft.", "findings": [f], "specs_run": [{"applies_to": "building", "metric": "max_height_ft", "op": "<=", "value": limit}]}, label=label)
        for limit in (75, 60, 70):
            out = record_mark(version="v55", finding_id="building:max_height_ft", metric="max_height_ft", mark="wrong", rule_text=f"At most {limit} ft.", marks_path=m.marks, store_dir=m.root, regressions_path=m.tests)
            assert (out["mark"]["threshold"], out["mark"]["spec"]["value"]) == (limit, limit), (limit, out["mark"])
        assert len(m.cases()) == 3, "three rules, three tests"


def test_one_file_of_marks_leaves_the_tests_of_another_alone() -> None:
    with Marks() as his, Marks() as other:
        his.mark("wrong"); other.tests = his.tests
        other.mark("wrong", "v73"); other.mark("undo", "v73")
        assert [c["version"] for c in json.loads(his.tests.read_text())["cases"]] == ["v55"], "both marks are called M0001"


def test_a_mark_whose_test_cannot_be_saved_changes_nothing() -> None:
    with Marks() as m:
        m.tests = m.root / "tests" / "tests.json"; m.mark("wrong")
        m.tests.parent.chmod(0o500)
        try: m.mark("wrong", note="again"); raise AssertionError("it was saved after all")
        except PermissionError: pass
        finally: m.tests.parent.chmod(0o700)
        assert m.cases() == ["M0001"] and [x["mark_id"] for x in json.loads(m.marks.read_text())["marks"]] == ["M0001"], m.cases()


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
