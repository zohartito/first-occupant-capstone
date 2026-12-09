"""D1 (Core v29-final->v55 + Stretch full v7->v55), D9 (Speed <10m), D10 (North Star), D11 (Reports/PNG/HTML).

Compiles the real 302A brief check rules ONCE via our local `capstone-exp2` model, then runs deterministic
code (`first_occupant.tools.run_check` + `evidence_gate`) across ALL 49 saved versions (`v7`..`v55`, plus
`v54` explicitly aliased to `v53`), persists every version into `store/semester/`, computes both:
  1. Core-range (`v29-final`..`v55`) and Full-semester (`v7`..`v55`) timelines & North Star proxy;
  2. Key Markdown reports (`v29`, `v30`, `v31`, `v54`, `v55`), scaled architectural plan PNGs (`v29`, `v30`, `v31`, `v55`),
     key diffs (`v29->v30`, `v30->v31`, `v54->v55`), and the single self-contained offline HTML timeline!
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B))

from first_occupant.agent import DEFAULT_ENDPOINT, DEFAULT_MODEL, review_rule
from first_occupant.render import render_html_timeline, render_plan_png, write_markdown_report
from first_occupant.store import VersionStore, build_timeline, diff_reviews, load_version_data, version_sort_key
from first_occupant.tools import evidence_gate, run_check

OUT_DIR = SLICE_B / "runs" / "semester"
STORE_DIR = SLICE_B / "store" / "semester"

# Real checkable clauses from Arch 302al_FA26_P3.pdf (compiled LIVE by local model once, then executed over all 49 versions)
BRIEF_RULES = [
    ("BR-01", "Every bedroom must have at least 120 square feet of clear floor area and fit either 1 queen bed or 2 single beds."),
    ("BR-02", "Maximum building height must be at most 75 feet."),
    ("BR-03", "Every building must have a trash room of at least 100 square feet."),
    ("BR-04", "Every building must have a mail and package area of at least 100 square feet."),
    ("BR-05", "Every building must have a laundry room of at least 100 square feet."),
    ("BR-06", "Educational space must be at least 5000 square feet."),
    ("BR-07", "Open and outdoor space must be at least 15 percent of net floor area."),
    ("BR-08", "Provide at least 46 total housing units when Parcel D's 6 replacement units are included."),
    ("BR-09", "Provide at least 8 affordable 2+ bedroom units for Blind Children's Center families."),
    ("BR-10", "Provide at least 2 amenity spaces."),
    ("BR-11", "Each building must have at most 2 elevators."),
    ("BR-12", "Each building must have at least 2 egress stair routes."),
]


def execute_compiled_brief_on_version(compiled: list[dict[str, Any]], vdata: dict[str, Any]) -> dict[str, Any]:
    per_rule = []
    all_findings = []
    for idx, item in enumerate(compiled):
        rid = item["rule_id"]
        specs = item["specs"]
        tool_trace = []
        findings = []
        for sidx, sp in enumerate(specs):
            cid = f"{vdata['version']}-{rid}-{sidx}"
            res = run_check(sp, vdata, tool_call_id=cid)
            tool_trace.append({"turn": 1, "tool": "run_check", "args": {"spec": sp}, "result": res})
            for f in res.get("findings", []):
                f["rule_id"] = rid
                findings.append(f)
        rev = {
            "rule_id": rid,
            "rule_text": item["rule_text"],
            "version": vdata["version"],
            "requested_version": vdata["requested_version"],
            "alias_note": vdata.get("alias_note"),
            "status": "checked" if specs else item["compile_status"],
            "specs_run": specs,
            "assumptions": item["assumptions"],
            "conversion_notes": item["conversion_notes"],
            "injection_warnings": [],
            "homes_measured": vdata["homes_measured"],
            "homes_total": vdata["homes_total"],
            "unmeasured_homes": vdata["unmeasured_homes"],
            "findings": findings,
            "tool_trace": tool_trace,
        }
        evidence_gate(rev)
        per_rule.append(rev)
        all_findings.extend(rev["findings"])
    return {
        "version": vdata["version"],
        "requested_version": vdata["requested_version"],
        "alias_note": vdata.get("alias_note"),
        "homes_measured": vdata["homes_measured"],
        "homes_total": vdata["homes_total"],
        "unmeasured_homes": vdata["unmeasured_homes"],
        "rules_count": len(compiled),
        "findings_count": len(all_findings),
        "findings": all_findings,
        "reviews": per_rule,
        "evidence_gate_all_passed": all(r["evidence_gate"]["passed"] for r in per_rule),
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "reports").mkdir(exist_ok=True)
    (OUT_DIR / "plans").mkdir(exist_ok=True)
    (OUT_DIR / "diffs").mkdir(exist_ok=True)
    store = VersionStore(STORE_DIR)

    t_total_start = time.time()
    # 1. Compile all 12 checkable brief rules ONCE using the local capstone-exp2 model on v55
    t_compile_start = time.time()
    v55 = load_version_data("v55")
    compiled: list[dict[str, Any]] = []
    print("=== Step 1: Compiling 12 real 302A brief rules via local model ===")
    for rid, rtext in BRIEF_RULES:
        rev = review_rule(rtext, v55, endpoint=DEFAULT_ENDPOINT, model=DEFAULT_MODEL)
        compiled.append({
            "rule_id": rid,
            "rule_text": rtext,
            "compile_status": rev["status"],
            "specs": rev["specs_run"],
            "assumptions": rev["assumptions"],
            "conversion_notes": rev["conversion_notes"],
            "compile_latency_s": rev["latency_s"],
            "compile_evidence_gate": rev["evidence_gate"]["passed"],
        })
        print(f"  [{rid}] {rev['status']:8s} ({rev['latency_s']:4.2f}s) specs={rev['specs_run']}")
    compile_s = round(time.time() - t_compile_start, 2)
    (OUT_DIR / "compiled_brief.json").write_text(json.dumps(compiled, indent=2))

    # 2. Execute across ALL 49 saved versions (v7 -> v55) in deterministic code + persist to VersionStore
    t_exec_start = time.time()
    idx_doc = json.loads((SLICE_B / "data/versions/index.json").read_text())
    all_vers = [r["version"] for r in idx_doc["versions"]]
    core_vers = [v for v in all_vers if version_sort_key(v)[0] >= 29]

    all_gate_ok = True
    for v in all_vers:
        vdata = load_version_data(v)
        # Full 12-rule brief review
        full_rev = execute_compiled_brief_on_version(compiled, vdata)
        store.save(full_rev, label="full_brief")
        # Bedroom-only (BR-01) review
        bed_rev = full_rev["reviews"][0]
        store.save(bed_rev, label="bedroom_120")
        all_gate_ok = all_gate_ok and full_rev["evidence_gate_all_passed"] and bed_rev["evidence_gate"]["passed"]

    # Also store v54 explicitly (resolved via v53 with alias_note) for partner review v54 -> v55
    v54_data = load_version_data("v54")
    v54_full = execute_compiled_brief_on_version(compiled, v54_data)
    store.save(v54_full, label="partner_v54_v55")
    v55_full = store.load("v55", label="full_brief")
    store.save(v55_full, label="partner_v54_v55")

    exec_s = round(time.time() - t_exec_start, 2)

    # 3. Compute timelines & North Star for BOTH Full Semester (49 versions) and Core Range (v29..v55, 26 versions)
    tl_full_all = build_timeline(store, label="full_brief", keyed_by_rule=True)
    tl_bed_all = build_timeline(store, label="bedroom_120", keyed_by_rule=False)

    # Core-range (v29..v55) timeline using a temporary filtered store view
    core_store = VersionStore(STORE_DIR / "_core_v29_v55")
    for v in core_vers:
        core_store.save(store.load(v, label="full_brief"), label="full_brief")
        core_store.save(store.load(v, label="bedroom_120"), label="bedroom_120")
    tl_full_core = build_timeline(core_store, label="full_brief", keyed_by_rule=True)
    tl_bed_core = build_timeline(core_store, label="bedroom_120", keyed_by_rule=False)

    (OUT_DIR / "timeline_full_51_brief.json").write_text(json.dumps(tl_full_all, indent=2))
    (OUT_DIR / "timeline_full_51_bedroom.json").write_text(json.dumps(tl_bed_all, indent=2))
    (OUT_DIR / "timeline_core_v29_v55_brief.json").write_text(json.dumps(tl_full_core, indent=2))
    (OUT_DIR / "timeline_core_v29_v55_bedroom.json").write_text(json.dumps(tl_bed_core, indent=2))

    # 4. Render Markdown reports, PNG plans, key diffs, and offline HTML timeline (D11)
    t_render_start = time.time()
    for v in ("v29", "v30", "v31", "v55"):
        vd = load_version_data(v)
        fr = store.load(v, label="full_brief")
        write_markdown_report(fr, OUT_DIR / "reports" / f"{v}_report.md")
        render_plan_png(vd, fr, OUT_DIR / "plans" / f"{v}_plan.png")
    write_markdown_report(v54_full, OUT_DIR / "reports" / "v54_report.md")

    for va, vb, lbl, keyed in [
        ("v29", "v30", "full_brief", True),
        ("v30", "v31", "full_brief", True),
        ("v29", "v30", "bedroom_120", False),
        ("v54", "v55", "partner_v54_v55", True),
    ]:
        d = diff_reviews(store.load(va, label=lbl), store.load(vb, label=lbl), keyed_by_rule=keyed)
        (OUT_DIR / "diffs" / f"{va}_to_{vb}__{lbl}.json").write_text(json.dumps(d, indent=2))

    render_html_timeline(tl_full_all, OUT_DIR / "timeline.html")
    render_s = round(time.time() - t_render_start, 2)
    total_s = round(time.time() - t_total_start, 2)

    timing = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "model": DEFAULT_MODEL,
        "endpoint": DEFAULT_ENDPOINT,
        "versions_reviewed_full": len(all_vers),
        "versions_reviewed_core_v29_v55": len(core_vers),
        "v54_alias_of_v53": True,
        "rules_compiled": len(compiled),
        "compile_s": compile_s,
        "execute_all_versions_s": exec_s,
        "render_reports_pngs_html_s": render_s,
        "total_wall_clock_s": total_s,
        "under_10_min_stretch_pass": total_s < 600.0,
        "evidence_gate_all_passed": all_gate_ok,
        "north_star_full_brief": tl_full_all["north_star"],
        "north_star_full_bedroom": tl_bed_all["north_star"],
        "north_star_core_v29_v55_brief": tl_full_core["north_star"],
        "north_star_core_v29_v55_bedroom": tl_bed_core["north_star"],
    }
    (OUT_DIR / "summary.json").write_text(json.dumps(timing, indent=2))
    print("\n=== SEMESTER REVIEW COMPLETE ===")
    print(json.dumps({k: v for k, v in timing.items() if not k.startswith("north_star_")}, indent=2))
    print(f"\nNorth Star (Full {len(all_vers)} versions, 12-rule brief):", json.dumps(tl_full_all["north_star"], indent=2))
    print("\nNorth Star (Core v29->v55, bedroom rule):", json.dumps(tl_bed_core["north_star"], indent=2))


if __name__ == "__main__":
    main()
