"""The command line, the saved-review comparison, the MCP server and the Rhino report say what the screen says.

    python3 evals/test_same_words.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B)); sys.path.insert(0, str(SLICE_B / "evals"))

from first_occupant.marks import annotate_review_with_marks
from first_occupant.store import build_timeline, VersionStore, load_version_data
from rhino.first_occupant_rhino import sources_for, write_offline_html_report
from test_review_loop import Model, check, clear

TWO_BED = {"metric": "home_bedrooms", "op": "==", "value": 2}
TWO_BED_RULE = "Every bedroom in a two-bedroom home must have at least 130 square feet of clear floor area."
SAID, READ = "3 of 8 bedrooms in 2-bedroom homes do not meet this rule.", "Bedrooms in 2-bedroom homes pass when the clear floor area is at least 130 ft²."
ALL_RULE = "Every bedroom must have at least 120 square feet of clear floor area."


def _cli(*args: object) -> dict:
    out = subprocess.run([sys.executable, "-m", "first_occupant", *map(str, args)], cwd=SLICE_B, capture_output=True, text=True, check=False)
    assert out.returncode == 0, out.stderr[-1500:]
    return json.loads(out.stdout)


def _review(folder: Path, version: str, rule: str, spec: dict, **more: object) -> dict:
    with Model([check(spec)]) as model:
        return _cli("review", "--version", version, "--rule", rule, "--store", folder, "--endpoint", f"http://127.0.0.1:{model.server.server_port}/v1/chat/completions",
                    *(x for k, v in more.items() for x in (f"--{k.replace('_', '-')}", v)))


def test_the_command_line_says_which_rooms_a_rule_covered() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        out = _review(folder, "v55", TWO_BED_RULE, clear(130, TWO_BED), out_dir=folder / "report")
        report = (folder / "report/v55_report.md").read_text()
    assert out["answers"] == [{"rule": TWO_BED_RULE, "answer": SAID, "read_as": [READ]}], out
    assert SAID in report and READ in report, report[:900]


def test_a_rule_that_could_not_be_checked_says_why_on_the_command_line() -> None:
    with tempfile.TemporaryDirectory() as tmp, Model("The data has no ceiling heights.") as model:
        rules = Path(tmp) / "rules.txt"; rules.write_text("# two rules\nEvery ceiling must be nine feet high.\nEvery bedroom must have a window.\n")
        out = _cli("review", "--version", "v55", "--brief-file", rules, "--store", tmp, "--endpoint", f"http://127.0.0.1:{model.server.server_port}/v1/chat/completions")
    assert [a["rule"] for a in out["answers"]] == ["Every ceiling must be nine feet high.", "Every bedroom must have a window."], out
    assert all(a["answer"] and not a["read_as"] for a in out["answers"]), out["answers"]


def test_a_room_that_is_gone_is_not_called_fixed_when_saved_reviews_are_compared() -> None:
    old, new = ({r["id"]: r["clear_sf"] >= 120 for r in load_version_data(v)["rooms"] if r["type"] == "bedroom"} for v in ("v29", "v55"))
    failed = {i for i, ok in old.items() if not ok}
    fixed, gone = {i for i in failed if new.get(i)}, {i for i in failed if i not in new}
    assert (len(failed), len(fixed), len(gone)) == (10, 9, 1)
    with tempfile.TemporaryDirectory() as tmp:
        for v in ("v29", "v55"): _review(Path(tmp), v, ALL_RULE, clear(120))
        diff, line = _cli("diff", "--from", "v29", "--to", "v55", "--store", tmp), build_timeline(VersionStore(Path(tmp)))
    assert (set(diff["fixed_ids"]), diff["fixed_count"], set(diff["gone_ids"]), diff["gone_count"]) == (fixed, 9, gone, 1), diff
    assert {d["id"] for d in diff["fixed_details"]} == fixed
    assert line["north_star"]["total_fixed_in_next_version"] == 9 and line["versions"][1]["gone_from_prev"] == 1, line["north_star"]


def test_an_agent_gets_the_same_answer() -> None:
    try: import mcp_server
    except ImportError: print("  (the mcp package is not installed, so its server was not checked)"); return
    with tempfile.TemporaryDirectory() as tmp, Model([check(clear(130, TWO_BED))]) as model:
        out = mcp_server.review_version("v55", TWO_BED_RULE, store_dir=tmp, endpoint=f"http://127.0.0.1:{model.server.server_port}/v1/chat/completions", model="stand-in")
    assert (out["answer"], out["read_as"]) == (SAID, [READ]), out.get("answer")


def test_the_rhino_script_reads_the_model_the_way_the_app_does() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve() / "2026-12-23-v73"; model = folder / "rhino/P3_MODEL_V73_ZT.3dm"; trial = folder / "rhino/P3_MODEL_V73_T3B_ZT.3dm"
        ours, trials = (folder / f"build/variants/{name}/v7_input.json" for name in ("v73", "v73t3b"))
        beside = Path(tmp).resolve() / "copy/P3_MODEL_V55_ZT.3dm"
        for f in (model, trial, ours, trials, beside, beside.parent / "v7_input.json"): f.parent.mkdir(parents=True, exist_ok=True); f.touch()
        src, copy, told = sources_for(model), sources_for(beside), sources_for(trial, trials, "v73-t3b")
        try: guess = sources_for(trial)
        except FileNotFoundError as err: guess = str(err)
    assert (src["version"], src["date"], src["model_3dm"], src["v7_input"]) == ("v73", "2026-12-23", str(model), str(ours)), src
    assert (copy["version"], copy["date"], copy["v7_input"]) == ("v55", None, str(beside.parent / "v7_input.json")), copy
    assert (told["version"], told["v7_input"]) == ("v73-t3b", str(trials)), told
    assert guess == "Could not tell which floor data belongs to P3_MODEL_V73_T3B_ZT.3dm. Name its v7_input.json with --v7-input.", guess


def test_the_rhino_report_says_it_too() -> None:
    v55 = load_version_data("v55")
    with tempfile.TemporaryDirectory() as tmp, Model([check(clear(130, TWO_BED))]) as model:
        rev = model.review(TWO_BED_RULE, v55); annotate_review_with_marks(rev, Path(tmp) / "marks.json")
        page = write_offline_html_report(rev, None, Path(tmp) / "report.html", v55).read_text()
    assert SAID in page and READ in page, page[-2500:]


if __name__ == "__main__":
    failed = 0
    for name, test in [(k, v) for k, v in globals().items() if k.startswith("test_")]:
        try: test(); print(f"ok   {name}")
        except Exception as err: failed += 1; print(f"FAIL {name}: {type(err).__name__}: {str(err)[:700]}")
    print(f"{'PASS' if not failed else 'FAIL'}: {failed} failed"); sys.exit(1 if failed else 0)
