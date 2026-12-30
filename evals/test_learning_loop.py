"""R6 scripted round-trip verification (B4, B5, M8, M9, M16, M18):
- Real default-store lookup of saved R3 finding F4 (building:total_units) preserves exact rule_text + flagged_spec
- 'accept' mutes matching (finding_id, metric) without muting another metric on the same room
- 'wrong' writes regression atomically BEFORE persisting marks, and partial-write failure leaves marks.json untouched
- run_user_regression_suite FAILS on buggy spec AND FAILS on status='unparseable', PASSES on fixed spec
- Live counter-metric counts latest-marked unique human findings and separates agent-authored marks
- Pass --no-write-receipt for strictly read-only verification inside verify_all.py.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B))

from first_occupant.marks import (
    annotate_review_with_marks,
    compute_counter_metric,
    load_marks,
    record_mark,
    run_user_regression_suite,
)
from first_occupant.render import write_markdown_report
from first_occupant.store import VersionStore, load_version_data
from first_occupant.tools import evidence_gate, run_check

OUT_DIR = SLICE_B / "runs" / "r2-marks"


def _deterministic_review(spec: dict, vdata: dict, rule_text: str) -> dict:
    res = run_check(spec, vdata, tool_call_id="r6-rc-1")
    rev = {
        "version": vdata["version"], "requested_version": vdata["requested_version"], "alias_note": vdata.get("alias_note"),
        "rule_text": rule_text, "model": "deterministic-r6-test", "endpoint": "local",
        "status": "checked", "specs_run": [spec], "assumptions": [], "conversion_notes": [], "injection_warnings": [],
        "clarification_question": None, "cannot_check_reason": None,
        "homes_measured": vdata["homes_measured"], "homes_total": vdata["homes_total"], "unmeasured_homes": vdata["unmeasured_homes"],
        "findings": res["findings"], "tool_trace": [{"turn": 1, "tool": "run_check", "args": {"spec": spec}, "result": res}],
        "llm_trace": [], "latency_s": 0.01,
    }
    evidence_gate(rev)
    return rev


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-write-receipt", action="store_true", help="Run strictly read-only without updating runs/r2-marks/roundtrip_proof.json")
    args = ap.parse_args(argv)

    with tempfile.TemporaryDirectory(prefix="fo_r6_loop_") as tmp:
        tmp_dir = Path(tmp)
        store_dir = tmp_dir / "store"
        marks_path = store_dir / "marks.json"
        reg_path = tmp_dir / "user_regressions.json"
        store = VersionStore(store_dir)

        v55 = load_version_data("v55")
        v53 = load_version_data("v53")

        def cli(*cargs: str) -> dict:
            p = subprocess.run([sys.executable, "-m", "first_occupant", *cargs], cwd=str(SLICE_B), capture_output=True, text=True, check=True)
            return json.loads(p.stdout)

        # 0. B4 check: REAL saved R3 finding F4 (building:total_units) via default store lookup preserves real rule_text & flagged_spec
        b4_marks = tmp_dir / "b4_marks.json"
        b4_regs = tmp_dir / "b4_regs.json"
        m_real_f4 = cli(
            "mark", "--version", "v55", "--finding", "building:total_units", "--as", "wrong",
            "--note", "Parcel D adds +6 replacement units per S033 (40+6=46)",
            "--marks", str(b4_marks), "--regressions", str(b4_regs),
        )
        rc_f4 = m_real_f4["regression_case"]
        assert rc_f4 is not None and "40 units of housing" in (rc_f4.get("rule_text") or "").lower(), f"B4 lookup lost real rule_text: {rc_f4}"
        fspec = rc_f4.get("flagged_spec") or {}
        clauses = fspec.get("all_of") or [fspec]
        assert fspec.get("applies_to") == "building" and any(c.get("metric") == "total_units" and c.get("op") == "==" and c.get("value") == 40 for c in clauses), f"B4 lost flagged_spec: {rc_f4}"

        # 1. Seed reviews on v55 (height > 75, units == 40, trash >= 100, plus dual-metric room checks for M8)
        rev_h = _deterministic_review({"applies_to": "building", "metric": "max_height_ft", "op": "<=", "value": 75}, v55, "Max. building height: 75 ft")
        rev_u = _deterministic_review({"applies_to": "building", "metric": "total_units", "op": "==", "value": 40}, v55, "Add 40 units of housing")
        rev_t = _deterministic_review({"applies_to": "building", "metric": "min_trash_sf", "op": ">=", "value": 100}, v55, "Every building must have a trash room >= 100 sf")
        rev_r_area = _deterministic_review({"applies_to": "bedroom", "metric": "clear_sf", "op": ">=", "value": 200}, v55, "Bedrooms >= 200 sf clear")
        store.save(rev_h, label="height")
        store.save(rev_u, label="units")
        store.save(rev_t, label="trash")
        store.save(rev_r_area, label="room_area")

        # 2. Invoke REAL CLI `python3 -m first_occupant mark` for accept, wrong, right
        m_acc = cli("mark", "--version", "v55", "--finding", "building:max_height_ft", "--as", "accept",
                    "--note", "S4 roof canopy truss projection accepted", "--store", str(store_dir), "--marks", str(marks_path), "--regressions", str(reg_path))
        m_wrg = cli("mark", "--version", "v55", "--finding", "building:total_units", "--as", "wrong",
                    "--note", "Parcel D adds +6 replacement units per S033 (40+6=46)", "--store", str(store_dir), "--marks", str(marks_path), "--regressions", str(reg_path))
        m_rgt = cli("mark", "--version", "v55", "--finding", "building:min_trash_sf", "--as", "right",
                    "--note", "Parcel D trash room truly 63 ft2 < 100 ft2", "--store", str(store_dir), "--marks", str(marks_path), "--regressions", str(reg_path))
        assert m_acc["regression_case"] is None
        assert m_wrg["regression_case"] is not None and m_wrg["regression_case"]["id"] == "UREG-001"
        assert m_wrg["regression_case"]["rule_text"] == "Add 40 units of housing"
        assert reg_path.exists()

        # 3. Re-review on v55 and cross-version v53: 'accept' mutes nagging while keeping finding listed
        rev_h_again = _deterministic_review({"applies_to": "building", "metric": "max_height_ft", "op": "<=", "value": 75}, v55, "Max. building height: 75 ft")
        annotate_review_with_marks(rev_h_again, marks_path)
        assert len(rev_h_again["findings"]) == 1
        f0 = rev_h_again["findings"][0]
        assert f0["prior_mark"]["mark"] == "accept" and f0["accepted"] is True and f0["nag"] is False
        assert rev_h_again["marks_summary"]["active_nag_findings"] == 0 and rev_h_again["marks_summary"]["accepted_muted_findings"] == 1
        md_txt = write_markdown_report(rev_h_again, tmp_dir / "v55_rereview.md").read_text()
        assert "ACCEPTED (muted" in md_txt and "building:max_height_ft" in md_txt

        rev_v53 = _deterministic_review({"applies_to": "building", "metric": "max_height_ft", "op": "<=", "value": 75}, v53, "Max. building height: 75 ft")
        annotate_review_with_marks(rev_v53, marks_path)
        assert rev_v53["findings"][0]["prior_mark"]["version"] == "v55"

        # 4. M8 check: accepting clear_sf on room A1-L6-01-3B:BED must NOT mute a separate min_clear_side_ft finding on that same room
        m8_marks = tmp_dir / "m8_marks.json"
        sample_room = rev_r_area["findings"][0]["id"]
        record_mark(version="v55", finding_id=f"{sample_room}@clear_sf", mark="accept", note="accept area only", marks_path=m8_marks, store_dir=store_dir)
        rev_r_area2 = _deterministic_review({"applies_to": "bedroom", "metric": "clear_sf", "op": ">=", "value": 200}, v55, "Bedrooms >= 200 sf clear")
        rev_r_side = _deterministic_review({"applies_to": "bedroom", "metric": "min_clear_side_ft", "op": ">=", "value": 30}, v55, "Bedrooms min side >= 30 ft")
        annotate_review_with_marks(rev_r_area2, m8_marks)
        annotate_review_with_marks(rev_r_side, m8_marks)
        f_area = next(f for f in rev_r_area2["findings"] if f["id"] == sample_room)
        f_side = next(f for f in rev_r_side["findings"] if f["id"] == sample_room)
        assert f_area["accepted"] is True and f_area["nag"] is False, "M8: matching metric must be muted"
        assert f_side["accepted"] is False and f_side["nag"] is True and "prior_mark" not in f_side, "M8: different metric on same room must NOT be muted!"

        # 5. M9 check: re-marking one finding wrong -> right yields 0/1 wrong (latest unique denominator) + agent mark excluded from human share
        m9_marks = tmp_dir / "m9_marks.json"
        m9_regs = tmp_dir / "m9_regs.json"
        record_mark(version="v55", finding_id="building:total_units", mark="wrong", note="initial wrong", marks_path=m9_marks, store_dir=store_dir, regressions_path=m9_regs)
        record_mark(version="v55", finding_id="building:total_units", mark="right", note="corrected right", marks_path=m9_marks, store_dir=store_dir, regressions_path=m9_regs)
        record_mark(version="v55", finding_id="building:min_trash_sf", mark="wrong", author="agent", note="agent check", marks_path=m9_marks, store_dir=store_dir, regressions_path=m9_regs)
        cm9 = compute_counter_metric(m9_marks)
        assert cm9["human_marks"] == 1 and cm9["counts"]["wrong"] == 0 and cm9["wrong_share_pct"] == 0.0 and cm9["agent_marks"] == 1, f"M9 mismatch: {cm9}"

        # 6. M18 check: failed regression write (regressions_path is a directory) must NOT persist partial mark
        m18_marks = tmp_dir / "m18_marks.json"
        bad_reg_dir = tmp_dir / "not_a_file_dir"
        bad_reg_dir.mkdir()
        failed_as_expected = False
        try:
            record_mark(version="v55", finding_id="building:total_units", mark="wrong", marks_path=m18_marks, store_dir=store_dir, regressions_path=bad_reg_dir)
        except IsADirectoryError:
            failed_as_expected = True
        assert failed_as_expected and len(load_marks(m18_marks)) == 0, "M18: failed regression write must leave marks.json untouched!"

        # 7. B5 + R3 strict regression oracle check: UREG-001 fails on buggy spec, fails on equivalent <=40 spec,
        #    fails on status='unparseable' and status='cannot_check', passes on fixed spec
        reg_buggy = run_user_regression_suite(
            reg_path,
            reviewer_fn=lambda rule, vd: _deterministic_review({"applies_to": "building", "metric": "total_units", "op": "==", "value": 40}, vd, rule),
        )
        assert reg_buggy["total"] == 1 and reg_buggy["failed"] == 1 and reg_buggy["cases"][0]["repeated_wrong_finding"] is True

        reg_equiv_bug = run_user_regression_suite(
            reg_path,
            reviewer_fn=lambda rule, vd: _deterministic_review({"applies_to": "building", "metric": "total_units", "op": "<=", "value": 40}, vd, rule),
        )
        assert reg_equiv_bug["total"] == 1 and reg_equiv_bug["failed"] == 1 and reg_equiv_bug["cases"][0]["repeated_wrong_finding"] is True

        reg_unparseable = run_user_regression_suite(
            reg_path,
            reviewer_fn=lambda rule, vd: {
                "version": vd["version"], "status": "unparseable", "specs_run": [], "findings": [], "tool_trace": [],
                "evidence_gate": {"passed": True, "checked_comments": 0, "verified_comments": 0, "dropped_unmeasured": 0, "missing_suppressed": []},
            },
        )
        assert reg_unparseable["total"] == 1 and reg_unparseable["failed"] == 1 and reg_unparseable["cases"][0]["status_valid"] is False, f"B5: unparseable must FAIL! {reg_unparseable}"

        reg_cannot = run_user_regression_suite(
            reg_path,
            reviewer_fn=lambda rule, vd: {
                "version": vd["version"], "status": "cannot_check", "specs_run": [], "findings": [], "tool_trace": [],
                "evidence_gate": {"passed": True, "checked_comments": 0, "verified_comments": 0, "dropped_unmeasured": 0, "missing_suppressed": []},
            },
        )
        assert reg_cannot["total"] == 1 and reg_cannot["failed"] == 1 and reg_cannot["cases"][0]["status_valid"] is False, f"R3: cannot_check must FAIL! {reg_cannot}"

        reg_fixed = run_user_regression_suite(
            reg_path,
            reviewer_fn=lambda rule, vd: _deterministic_review({"applies_to": "building", "metric": "total_units", "op": ">=", "value": 40}, vd, rule),
        )
        assert reg_fixed["total"] == 1 and reg_fixed["passed"] == 1 and reg_fixed["cases"][0]["repeated_wrong_finding"] is False

        # 8. R3 hardening checks: (a) accept un-mutes on worsening breach or tightened threshold,
        #    (b) author='agent' accept NEVER mutes human findings, (c) mistyped wrong mark without --rule raises ValueError
        v55_taller = json.loads(json.dumps(v55))
        v55_taller["building"]["max_height_ft"] = 95.0
        rev_h_worse = _deterministic_review({"applies_to": "building", "metric": "max_height_ft", "op": "<=", "value": 75}, v55_taller, "Max. building height: 75 ft")
        annotate_review_with_marks(rev_h_worse, marks_path)
        assert rev_h_worse["findings"][0]["accepted"] is False and rev_h_worse["findings"][0]["nag"] is True, "R3: worsening height must un-mute accept!"

        rev_h_tighter = _deterministic_review({"applies_to": "building", "metric": "max_height_ft", "op": "<=", "value": 60}, v55, "Max. building height: 60 ft")
        annotate_review_with_marks(rev_h_tighter, marks_path)
        assert rev_h_tighter["findings"][0]["accepted"] is False and rev_h_tighter["findings"][0]["nag"] is True, "R3: tightened threshold must un-mute accept!"

        agent_marks = tmp_dir / "agent_marks.json"
        record_mark(version="v55", finding_id="building:max_height_ft", mark="accept", author="agent", note="agent tried to mute", marks_path=agent_marks, store_dir=store_dir)
        rev_agent_check = _deterministic_review({"applies_to": "building", "metric": "max_height_ft", "op": "<=", "value": 75}, v55, "Max. building height: 75 ft")
        annotate_review_with_marks(rev_agent_check, agent_marks)
        assert rev_agent_check["findings"][0]["accepted"] is False and rev_agent_check["findings"][0]["nag"] is True, "R3 OWASP LLM06: agent accept must NOT mute!"

        bad_wrong_raised = False
        try:
            record_mark(version="v55", finding_id="bogus:nonexistent", mark="wrong", marks_path=tmp_dir / "bad_m.json", store_dir=store_dir, regressions_path=tmp_dir / "bad_r.json")
        except ValueError:
            bad_wrong_raised = True
        assert bad_wrong_raised, "R3: wrong mark on mistyped finding without --rule must raise ValueError"

        # 9. Live counter-metric computed from marks in timeline
        tl_cli = cli("timeline", "--label", "height", "--store", str(store_dir), "--marks", str(marks_path))
        cm = tl_cli["north_star"]["counter_metric"]
        assert cm["total_marks"] == 3 and cm["counts"]["wrong"] == 1 and cm["wrong_share_pct"] == 33.33
        assert "Partner marking sheet" not in tl_cli["north_star"]["counter_metric_status"]

        if not args.no_write_receipt:
            OUT_DIR.mkdir(parents=True, exist_ok=True)
            proof = {
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                "passed": True,
                "steps_verified": [
                    "B4: default-store CLI mark on real R3 finding F4 (building:total_units) preserved exact brief rule_text and flagged_spec",
                    "CLI mark command persisted accept/wrong/right marks to marks.json",
                    "Re-review on v55 and cross-version v53 attached prior_mark beside matching findings",
                    "M8: 'accept' muted matching (finding_id, metric) without muting a separate metric on the same room",
                    "M9: counter-metric deduplicates by latest unique human finding (wrong->right = 0/1) and separates author='agent' marks",
                    "M18: 'wrong' writes regression atomically BEFORE saving marks; directory write failure leaves marks.json untouched",
                    "B5+R3: UREG-001 caught repeated wrong finding (==40 & <=40), rejected unparseable/cannot_check, and passed once fixed",
                    "R3 OWASP LLM06: accept un-mutes on worsening value (78.293->95.0) or tighter threshold (75->60); agent accept cannot mute; mistyped wrong mark fails closed",
                    "Timeline counter-metric computed live from marks (1/3 = 33.33% wrong), replacing Round-1 placeholder",
                ],
                "real_r3_f4_regression_case": rc_f4,
                "regression_on_buggy_spec": reg_buggy,
                "regression_on_unparseable_status": reg_unparseable,
                "regression_on_cannot_check_status": reg_cannot,
                "regression_on_fixed_spec": reg_fixed,
                "live_counter_metric": cm,
                "dedup_and_author_check": cm9,
            }
            (OUT_DIR / "roundtrip_proof.json").write_text(json.dumps(proof, indent=2))
        print("R6 LEARNING LOOP ROUND-TRIP: ALL 9 ASSERTION GROUPS PASSED!")
        print(json.dumps({"counter_metric": cm, "reg_buggy_passed": reg_buggy["passed"], "reg_unparseable_passed": reg_unparseable["passed"], "reg_fixed_passed": reg_fixed["passed"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
