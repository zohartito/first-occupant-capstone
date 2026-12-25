"""First Occupant (Slice B) — Master Verification Script (Round 1 D1-D15 + Round 2 R1-R9).

Prints PASS, DROPPED, PENDING (with --pre-freeze), or FAIL with exact measured numbers for every Core and Stretch item.
Strictly read-only (never mutates tracked files). Hardened after Codex Audits #2 & #3 against empty/stub payloads,
broken evidence_gate comment/evidence tampering, missing files, tag ancestry/blob checks, and unverified receipts.
"""
from __future__ import annotations

import argparse
import ast
import copy
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

SLICE_B = Path(__file__).resolve().parent
sys.path.insert(0, str(SLICE_B))

from first_occupant.agent import _is_local_host
from first_occupant.store import diff_reviews
from first_occupant.tools import convert_units, evidence_gate, run_check

CORE_FILES = ("__init__.py", "__main__.py", "agent.py", "cli.py", "render.py", "store.py", "tools.py")
R2_MODULES = (
    "model_settings.py",
    "first_occupant/compare.py", "first_occupant/requirements.py", "first_occupant/library.py",
    "first_occupant/conditions.py", "first_occupant/instructions.py",
    "first_occupant/comparisons.py", "first_occupant/misreadings.py", "first_occupant/left_out.py",
    "first_occupant/limits.py", "first_occupant/questions.py",
    "first_occupant/mentions.py",
    "first_occupant/rule_words.py", "first_occupant/which_rooms.py", "first_occupant/stated.py", "first_occupant/unplaced.py",
    "first_occupant/units.py",
    "first_occupant/wording.py", "first_occupant/names.py",
    "first_occupant/marks.py", "first_occupant/regressions.py",
    "first_occupant/trace_view.py",
    "routes.py",
    "egress.py",
    "rhino/first_occupant_rhino.py",
    "mcp_server.py",
    "workbench.py",
)
ABLA_COMBOS = (
    "cu0_val0_cc0", "cu0_val0_cc1", "cu0_val1_cc0", "cu0_val1_cc1",
    "cu1_val0_cc0", "cu1_val0_cc1", "cu1_val1_cc0", "cu1_val1_cc1",
)


def _git(*args: str) -> tuple[int, str]:
    p = subprocess.run(["git", "-C", str(SLICE_B), *args], capture_output=True, text=True, check=False)
    return p.returncode, p.stdout.strip()


def _has_git_repo() -> bool:
    rc, out = _git("rev-parse", "--is-inside-work-tree")
    if not (rc == 0 and out == "true"): return False
    # A share copy (unzipped bundle, or the private repo built from it) has no capstone tags: treat it as standalone.
    return _git("rev-parse", "-q", "--verify", "refs/tags/capstone-pass-defs")[0] == 0


HAS_GIT = _has_git_repo()


def git_tag_time(tag: str) -> int | None:
    rc, out = _git("log", "-1", "--format=%ct", tag)
    return int(out) if rc == 0 and out.isdigit() else None


def git_tag_exists(tag: str) -> bool:
    return git_tag_time(tag) is not None


def git_is_ancestor(older: str, newer: str) -> bool:
    rc, _ = _git("merge-base", "--is-ancestor", older, newer)
    return rc == 0


def git_file_matches_tag(tag: str, rel_from_slice_b: str) -> bool:
    rc, top = _git("rev-parse", "--show-toplevel")
    if rc != 0:
        return False
    rel_repo = (SLICE_B / rel_from_slice_b).resolve().relative_to(Path(top).resolve()).as_posix()
    rc2, blob = _git("show", f"{tag}:{rel_repo}")
    if rc2 != 0:
        return False
    disk = (SLICE_B / rel_from_slice_b).read_text()
    return blob.strip() == disk.strip()


def check_d1() -> tuple[bool, bool, str]:
    inv_p, sem_p, idx_p = SLICE_B / "data/inventory.json", SLICE_B / "runs/semester/summary.json", SLICE_B / "data/versions/index.json"
    if not (inv_p.exists() and sem_p.exists() and idx_p.exists()):
        return False, False, "missing inventory.json, index.json, or runs/semester/summary.json"
    inv, sem, idx = json.loads(inv_p.read_text()), json.loads(sem_p.read_text()), json.loads(idx_p.read_text())
    vers = {r["version"] for r in idx.get("versions", [])}
    core_n, full_n = int(sem.get("versions_reviewed_core_v29_v55", 0)), int(sem.get("versions_reviewed_full", 0))
    v54_ok = bool(sem.get("v54_alias_of_v53")) and inv.get("v54_note", {}).get("alias_target") == "v53"
    has_required_saves = {"v6", "v29", "v41a", "v41", "v53", "v55"}.issubset(vers)
    aud = inv.get("audit_186_vs_17", {})
    recon_ok = aud.get("checks_bedrooms_dir_total_files") == 17 and aud.get("case_insensitive_bedroom_json_total") == 186 and aud.get("bedroom_schema_json_total") == 27
    core_pass = core_n >= 27 and v54_ok and recon_ok and {"v29", "v41a", "v41", "v53", "v55"}.issubset(vers) and len(vers) >= 51
    stretch_pass = core_pass and full_n >= 51 and full_n == inv.get("usable_room_versions_total") and has_required_saves
    return core_pass, stretch_pass, f"core_v29_v55={core_n} (incl. v41a+v41, v54=v53), full_semester={full_n}/65 dirs (incl. v6), 186-vs-17={recon_ok}"


def check_d2() -> tuple[bool, str]:
    p = SLICE_B / "runs/d2-brief/brief_classification.json"
    if not p.exists():
        return False, "missing runs/d2-brief/brief_classification.json"
    d = json.loads(p.read_text())
    sents = d.get("sentences") or []
    if len(sents) < 149 or len(sents) != int(d.get("total_sentences") or 0):
        return False, f"sentences list mismatch: actual={len(sents)}, reported={d.get('total_sentences')}"
    recomp = defaultdict(int)
    for s in sents:
        recomp[s.get("classification")] += 1
    classified = recomp["checkable"] + recomp["needs_clarification"] + recomp["cannot_check"]
    pct = round(100.0 * classified / len(sents), 2)
    silent = int(d.get("silent_choices_count", 99))
    chk = recomp["checkable"]
    counts_match = (d.get("counts") or {}).get("checkable") == chk and d.get("classified_count") == classified
    ok = pct == 100.0 and silent == 0 and chk >= 8 and counts_match and d.get("evidence_gate_all_passed") is True
    return ok, f"{classified}/{len(sents)} ({pct}%), silent={silent}, checkable={chk}, needs_clarif={recomp['needs_clarification']}, cannot_check={recomp['cannot_check']}"


def _verify_review_provenance(rev: dict[str, Any]) -> tuple[int, int, int]:
    """Re-verify a single review dict against its own tool_trace without mutating disk."""
    probe = copy.deepcopy(rev)
    g = evidence_gate(probe)
    gate_fail = 0 if g["passed"] else 1
    unm = int(g["dropped_unmeasured"]) + len(g["missing_suppressed"])
    return len(rev.get("findings", [])), unm, gate_fail


def check_d3() -> tuple[bool, str]:
    """Recursively verify EVERY review output across runs/**, store/semester/**, runs/demo/store/, runs/r2-v55/store/, D2, and D8."""
    files_checked = comments_checked = unmeasured = gate_failures = 0

    for tp in sorted((SLICE_B / "runs").rglob("trace.jsonl")):
        files_checked += 1
        for line in tp.read_text().splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            c, u, gf = _verify_review_provenance(rec.get("review", rec))
            comments_checked += c; unmeasured += u; gate_failures += gf

    for root_dir in (SLICE_B / "store/semester", SLICE_B / "runs/demo/store", SLICE_B / "runs/r2-v55/store"):
        if not root_dir.exists():
            continue
        for sp in sorted(root_dir.rglob("*.json")):
            files_checked += 1
            rev = json.loads(sp.read_text())
            for r in (rev["reviews"] if "reviews" in rev else [rev]):
                c, u, gf = _verify_review_provenance(r)
                comments_checked += c; unmeasured += u; gate_failures += gf

    rh_rev = SLICE_B / "runs/r2-rhino/v55_review.json"
    if rh_rev.exists():
        files_checked += 1
        c, u, gf = _verify_review_provenance(json.loads(rh_rev.read_text()))
        comments_checked += c; unmeasured += u; gate_failures += gf

    d2_p = SLICE_B / "runs/d2-brief/brief_classification.json"
    if d2_p.exists():
        files_checked += 1
        d2 = json.loads(d2_p.read_text())
        if not d2.get("evidence_gate_all_passed"):
            gate_failures += 1
        for s in d2.get("sentences", []):
            for f in s.get("v55_findings", []):
                comments_checked += 1
                nc = f.get("numeric_context") or {}
                if not f.get("tool_call_id") or not any(type(v) in (int, float) for v in nc.values()):
                    unmeasured += 1

    d8_dir = SLICE_B / "runs/d8-models"
    if d8_dir.exists():
        for dp in sorted(d8_dir.glob("*__*.json")):
            files_checked += 1
            doc = json.loads(dp.read_text())
            for sec in ("core", "ec", "reg"):
                for r in doc.get(sec, []):
                    if r.get("error"):
                        continue
                    if r.get("evidence_gate_passed") is not True:
                        gate_failures += 1

    ok = files_checked > 0 and comments_checked > 0 and unmeasured == 0 and gate_failures == 0
    return ok, f"unmeasured={unmeasured}, gate_failures={gate_failures} across {comments_checked} comments in {files_checked} files (recursive incl. store, demo, r2-v55, D2, D8)"


def check_d4() -> tuple[bool, str]:
    p = SLICE_B / "data/d4_independent_truth.json"
    if not p.exists():
        return False, "missing data/d4_independent_truth.json"
    samples = json.loads(p.read_text()).get("samples", [])
    seen_pairs: set[tuple[str, str]] = set()
    by_ver: dict[str, list[dict[str, Any]]] = {}
    for s in samples:
        seen_pairs.add((s["version"], s["id"]))
        by_ver.setdefault(s["version"], []).append(s)

    total = agree = 0
    for ver, rows in by_ver.items():
        vdata = json.loads((SLICE_B / "data/versions" / f"{ver}.json").read_text())
        r_120 = run_check({"applies_to": "bedroom", "metric": "clear_sf", "op": ">=", "value": 120.0}, vdata, "d4-120")["verdicts"]
        r_11 = run_check({"applies_to": "bedroom", "metric": "clear_sf", "op": ">=", "value": 11.0 * 10.763910416709722}, vdata, "d4-11")["verdicts"]
        r_1012 = run_check({"applies_to": "bedroom", "all_of": [{"metric": "min_clear_side_ft", "op": ">=", "value": 10.0}, {"metric": "max_clear_side_ft", "op": ">=", "value": 12.0}]}, vdata, "d4-1012")["verdicts"]
        r_play = run_check({"applies_to": "playroom", "metric": "free_sf", "op": ">=", "value": 90.0}, vdata, "d4-play")["verdicts"]
        r_bed = run_check({"applies_to": "bedroom", "any_of": [{"metric": "queen_fits", "op": "==", "value": True}, {"metric": "two_singles_fits", "op": "==", "value": True}]}, vdata, "d4-bed")["verdicts"]
        for s in rows:
            rid = s["id"]
            total += 1
            if s["type"] == "bedroom":
                ok_row = (
                    r_120.get(rid) == s["verdicts"]["clear_ge_120"]
                    and r_11.get(rid) == s["verdicts"]["clear_ge_11m2"]
                    and r_1012.get(rid) == s["verdicts"]["dim_10x12_clear"]
                    and ("bed_fits_queen_or_2singles" not in s["verdicts"] or r_bed.get(rid) == s["verdicts"]["bed_fits_queen_or_2singles"])
                )
            else:
                ok_row = r_play.get(rid) == s["verdicts"]["playroom_free_ge_90"]
            agree += int(ok_row)
    pct = round(100.0 * agree / total, 2) if total else 0.0
    unique_ok = len(seen_pairs) == len(samples)
    ok = total >= 40 and unique_ok and pct >= 98.0
    return ok, f"{agree}/{total} ({pct}%) unique-sample agreement across {len(by_ver)} versions (unique={unique_ok}, threshold >=98% on >=40)"


def check_d5() -> tuple[bool, str]:
    defs_p, base_p, exp2_p = SLICE_B / "evals/pass_definitions.json", SLICE_B / "runs/baseline/results.json", SLICE_B / "runs/exp2/results.json"
    if not (defs_p.exists() and base_p.exists() and exp2_p.exists()):
        return False, "missing pass_definitions.json, baseline, or exp2 results"
    defs, base, exp2 = json.loads(defs_p.read_text()), json.loads(base_p.read_text()), json.loads(exp2_p.read_text())
    anc_ok = (git_is_ancestor("capstone-pass-defs", "capstone-baseline") and git_file_matches_tag("capstone-pass-defs", "evals/pass_definitions.json")) if HAS_GIT else True
    base_core_actual = sum(bool(r.get("passed")) for r in base.get("core", []))
    exp2_core_actual = sum(bool(r.get("passed")) for r in exp2.get("core", []))
    exp2_ec_actual = sum(bool(r.get("passed")) for r in exp2.get("ec", []))
    exp2_reg_actual = sum(bool(r.get("passed")) for r in exp2.get("reg", []))
    not_all_green = len(base.get("core", [])) == 8 and base_core_actual < 8
    exp2_ok = exp2_core_actual == 8 and exp2_ec_actual == 2 and exp2_reg_actual == 13
    ok = anc_ok and len(defs.get("core_cases", [])) == 8 and len(defs.get("extra_credit_cases", [])) == 2 and len(defs.get("nov9_regression_cases", [])) == 13 and not_all_green and exp2_ok
    git_lbl = str(anc_ok) if HAS_GIT else "SKIPPED(no .git)"
    return ok, f"tag_ancestor+locked={git_lbl}, baseline={base_core_actual}/8 (not all-green={not_all_green}), exp2={exp2_core_actual}/8 core + {exp2_ec_actual}/2 EC + {exp2_reg_actual}/13 reg"


def check_d6() -> tuple[bool, str]:
    jp, mp = SLICE_B / "runs/d6-investigation/t2_investigation.json", SLICE_B / "runs/d6-investigation/D6-RUN-INVESTIGATION.md"
    if not (jp.exists() and mp.exists()):
        return False, "missing D6 investigation files"
    d = json.loads(jp.read_text())
    repro_refusal = any(
        any(k in (p["response"]["choices"][0]["message"].get("content") or "") for k in ("cannot_check", "needs_clarification"))
        for p in d.get("additional_repro_probes", [])
    )
    txt = mp.read_text().lower()
    diag_ok = "prompt layer" in txt and "harness" in txt and "118.35" in txt
    return repro_refusal and diag_ok, f"refusal_reproduced={repro_refusal}, multi_layer_diagnosis={diag_ok}, probes={2 + len(d.get('additional_repro_probes', []))}"


def check_d7() -> tuple[bool, str]:
    req_files = [
        "runs/exp1/HYPOTHESIS.md", "runs/exp1/diff.patch", "runs/exp1/results.json", "runs/exp1/DECISION.md",
        "runs/exp2/HYPOTHESIS.md", "runs/exp2/diff.patch", "runs/exp2/results.json", "runs/exp2/DECISION.md",
    ]
    missing = [f for f in req_files if not (SLICE_B / f).exists()]
    tags_ok = (git_is_ancestor("capstone-baseline", "capstone-exp1") and git_is_ancestor("capstone-exp1", "capstone-exp2")) if HAS_GIT else True
    e1 = json.loads((SLICE_B / "runs/exp1/results.json").read_text()) if not missing else {}
    e2 = json.loads((SLICE_B / "runs/exp2/results.json").read_text()) if not missing else {}
    t2_cu = next((r.get("used_convert_units_tool") for r in e2.get("core", []) if r["id"] == "T2"), False)
    e1_cp = sum(bool(r.get("passed")) for r in e1.get("core", []))
    e2_cp = sum(bool(r.get("passed")) for r in e2.get("core", []))
    ok = not missing and tags_ok and bool(t2_cu) and e2_cp == 8
    git_lbl = str(tags_ok) if HAS_GIT else "SKIPPED(no .git)"
    return ok, f"missing={len(missing)}, tag_chain_ok={git_lbl}, exp1={e1_cp}/8 -> exp2={e2_cp}/8, exp2_T2_convert_units={t2_cu}"


def check_d8() -> tuple[bool, str]:
    mp, md = SLICE_B / "runs/d8-models/matrix.json", SLICE_B / "runs/d8-models/D8-MODEL-MATRIX.md"
    if not (mp.exists() and md.exists()):
        return False, "missing runs/d8-models/matrix.json"
    d = json.loads(mp.read_text())
    rows = d.get("rows") or []
    distinct_models = sorted({str(r.get("model")) for r in rows if r.get("model")})
    distinct_pairs = {(r.get("model"), r.get("stage")) for r in rows if r.get("model") and r.get("stage")}
    scored_rows = sum(1 for r in rows if isinstance(r.get("core_pass"), int) and isinstance(r.get("core_total"), int) and r["core_total"] == 8 and (SLICE_B / str(r.get("source", ""))).exists())
    hosts = {("Mac" if "127.0.0.1" in str(r.get("endpoint", "")) else "PC") for r in rows if r.get("endpoint")}
    http_errs = d.get("total_http_errors", 0)
    ok = len(distinct_models) >= 3 and hosts == {"Mac", "PC"} and len(rows) >= 12 and len(distinct_pairs) == len(rows) and scored_rows == len(rows)
    return ok, f"distinct_models={len(distinct_models)} ({', '.join(distinct_models)}), hosts={sorted(hosts)}, scored_rows={scored_rows}/{len(rows)}, logged_http_500s={http_errs}"


def check_d9() -> tuple[bool, str]:
    e2_p, sem_p = SLICE_B / "runs/exp2/results.json", SLICE_B / "runs/semester/summary.json"
    if not (e2_p.exists() and sem_p.exists()):
        return False, "missing exp2 or semester timing"
    e2, sem = json.loads(e2_p.read_text()), json.loads(sem_p.read_text())
    t2 = next(r for r in e2["core"] if r["id"] == "T2")
    t2_s, sem_s, vers_n = float(t2["latency_s"]), float(sem.get("total_wall_clock_s", 9999.0)), int(sem.get("versions_reviewed_full", 0))
    ok = bool(t2["passed"]) and t2_s < 10.0 and vers_n >= 51 and sem_s < 600.0
    return ok, f"T2={t2_s:.2f}s (PASS={t2['passed']}, <10s), full_{vers_n}_versions={sem_s:.2f}s (<600s)"


def check_d10() -> tuple[bool, str]:
    sem_p = SLICE_B / "runs/semester/summary.json"
    if not sem_p.exists():
        return False, "missing runs/semester/summary.json"
    sem = json.loads(sem_p.read_text())
    ns = sem.get("north_star_full_brief") or sem.get("north_star_full_49_brief", {})
    ns_bed = sem.get("north_star_core_v29_v55_bedroom", {})
    non_comp = diff_reviews({"version": "v29", "status": "checked", "findings": [{"id": "x", "value": 1, "unit": "ft2"}]},
                            {"version": "v30", "status": "cannot_check", "findings": []})
    comp_guard_ok = (non_comp.get("comparable") is False and non_comp.get("fixed_count") == 0)
    ok = (ns.get("is_proxy") is True and "not" in (ns.get("honesty_note") or "").lower() and bool(ns.get("counter_metric_name"))
          and ns.get("total_fixed_in_next_version", 0) > 0 and ns_bed.get("total_fixed_in_next_version", 0) == 10 and comp_guard_ok)
    return ok, f"full_brief fixed_next={ns.get('total_fixed_in_next_version')}/{ns.get('total_prior_finding_opportunities')} ({ns.get('next_version_fix_rate_pct')}%), core_bed_fixed={ns_bed.get('total_fixed_in_next_version')}, proxy_named={ns.get('is_proxy')}, diff_guard={comp_guard_ok}"


def check_d11() -> tuple[bool, bool, str]:
    demo_dir = SLICE_B / "runs/demo"
    demo_r, demo_md, demo_png = demo_dir / "demo_receipt.json", demo_dir / "v29_report.md", demo_dir / "v29_plan.png"
    demo_html, sem_html = demo_dir / "timeline.html", SLICE_B / "runs/semester/timeline.html"
    demo_store_files = list((demo_dir / "store").glob("*.json")) if (demo_dir / "store").exists() else []
    elapsed = float(json.loads(demo_r.read_text()).get("elapsed_s", 999.0)) if demo_r.exists() else 999.0
    core_ok = ((SLICE_B / "demo.sh").exists() and demo_r.exists() and elapsed < 300.0 and demo_md.exists() and demo_png.exists()
               and (demo_dir / "diff_v29_to_v30.json").exists() and (demo_dir / "diff_v54_to_v55.json").exists() and len(demo_store_files) >= 5)
    html_offline = bool(demo_html.exists() and sem_html.exists() and all(("<svg" in t and "http://" not in t and "https://" not in t) for t in (demo_html.read_text(), sem_html.read_text())))
    return core_ok, core_ok and html_offline, f"demo.sh={elapsed:.2f}s (<300s), demo_artifacts+traces({len(demo_store_files)})=True, offline_html(demo+semester)={html_offline}"


def check_d12() -> tuple[bool, str]:
    missing_core = [name for name in CORE_FILES if not (SLICE_B / "first_occupant" / name).exists()]
    missing_r2 = [m for m in R2_MODULES if not (SLICE_B / m).exists()]
    if missing_core or missing_r2:
        return False, f"missing required modules: core={missing_core}, r2={missing_r2}"
    py_files = [SLICE_B / "first_occupant" / name for name in CORE_FILES]
    total_lines = sum(len(p.read_text().splitlines()) for p in py_files)
    stdlib = set(sys.stdlib_module_names)
    third_party: set[str] = set()
    for p in py_files:
        tree = ast.parse(p.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    top = a.name.split(".")[0]
                    if top not in stdlib and top != "first_occupant":
                        third_party.add(top)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                top = node.module.split(".")[0]
                if top not in stdlib and top != "first_occupant":
                    third_party.add(top)
    # B7 guard: verify EVERY .py file under slice-b (excluding tmp/) parses cleanly on this Python
    syntax_errs = []
    for p in sorted(SLICE_B.rglob("*.py")):
        if "tmp" in p.relative_to(SLICE_B).parts:
            continue
        try:
            ast.parse(p.read_text(), filename=str(p))
        except SyntaxError as exc:
            syntax_errs.append(f"{p.relative_to(SLICE_B)}:{exc.lineno}")

    mod_sizes = {m: len((SLICE_B / m).read_text().splitlines()) for m in R2_MODULES}
    mods_ok = len(mod_sizes) == len(R2_MODULES) and all(n <= 250 for n in mod_sizes.values())
    v29 = json.loads((SLICE_B / "data/versions/v29.json").read_text())
    host_ok = _is_local_host("127.0.0.1") and _is_local_host("100.64.0.1") and (not _is_local_host("100.1.2.3")) and (not _is_local_host("api.openai.com"))
    val_ok = all("error" in run_check({"applies_to": "bedroom", "metric": "clear_sf", "op": ">=", "value": bad}, v29, "v") for bad in (None, "120", True, float("nan"), float("inf"), 0, -5))
    r3_guards_ok = (
        "error" in run_check({"applies_to": "building", "metric": "min_trash_sf", "op": "<=", "value": 150}, v29, "wd1")
        and "error" in run_check({"applies_to": "building", "metric": "max_elevators_per_building", "op": ">=", "value": 2}, v29, "wd2")
        and "error" in run_check({"applies_to": "bedroom", "all_of": [{"metric": "min_clear_side_ft", "op": ">=", "value": 12}, {"metric": "max_clear_side_ft", "op": "<=", "value": 10}]}, v29, "cf1")
        and "error" in run_check({"applies_to": "bedroom", "all_of": [{"metric": "clear_sf", "op": ">=", "value": 150}, {"any_of": [{"metric": "clear_sf", "op": "<=", "value": 100}, {"metric": "clear_sf", "op": "<=", "value": 120}]}]}, v29, "nc1")
        and convert_units("12'-6\"", "ft_in", "ft").get("converted_value") == 12.5
        and diff_reviews({"version": "v29", "status": "checked", "specs_run": [{"applies_to": "bedroom", "metric": "clear_sf", "op": ">=", "value": 120}], "findings": []},
                         {"version": "v30", "status": "checked", "specs_run": [{"applies_to": "bedroom", "metric": "clear_sf", "op": ">=", "value": 100}], "findings": []}).get("comparable") is False
    )
    r1 = run_check({"applies_to": "bedroom", "metric": "clear_sf", "op": ">=", "value": 120.0}, v29, "g1")
    r1_flag = run_check({"applies_to": "bedroom", "metric": "clear_sf", "op": "<", "value": 120.0}, v29, "g1f", mode="flag_if")
    flag_mode_ok = (r1["verdicts"] == r1_flag["verdicts"] and [f["id"] for f in r1["findings"]] == [f["id"] for f in r1_flag["findings"]])
    r2 = run_check({"applies_to": "bedroom", "metric": "min_clear_side_ft", "op": ">=", "value": 10.0}, v29, "g2")
    tamper_th = {"findings": copy.deepcopy(r1["findings"]), "tool_trace": [{"tool": "run_check", "result": r1}]}
    tamper_th["findings"][0]["threshold"] = 999.0
    tamper_cm = {"findings": copy.deepcopy(r1["findings"]), "tool_trace": [{"tool": "run_check", "result": r1}]}
    tamper_cm["findings"][0]["comment"] = "Invented measurement: 999 ft2"
    tamper_ev = {"findings": copy.deepcopy(r1["findings"]), "tool_trace": [{"tool": "run_check", "result": r1}]}
    tamper_ev["findings"][0]["evidence"] = [{"metric": "clear_sf", "value": 999.0}]
    dup_f = {"findings": copy.deepcopy(r1["findings"]) + [copy.deepcopy(r1["findings"][0])], "tool_trace": [{"tool": "run_check", "result": r1}]}
    suppress2 = {"findings": copy.deepcopy(r1["findings"]), "tool_trace": [{"tool": "run_check", "result": r1}, {"tool": "run_check", "result": r2}]}
    empty_obj = {}
    gate_invariants_ok = (
        (not evidence_gate(tamper_th)["passed"])
        and (not evidence_gate(tamper_cm)["passed"])
        and (not evidence_gate(tamper_ev)["passed"])
        and (not evidence_gate(dup_f)["passed"])
        and (not evidence_gate(suppress2)["passed"])
        and (not evidence_gate(empty_obj)["passed"])
    )
    import mcp_server as _mcp_mod
    mcp_sec_ok = False
    try:
        _mcp_mod._safe_path("/etc/passwd", SLICE_B / "store")
    except ValueError:
        mcp_sec_ok = True
    ok = total_lines < 700 and len(py_files) == 7 and len(third_party) <= 2 and mods_ok and not syntax_errs and host_ok and val_ok and r3_guards_ok and flag_mode_ok and gate_invariants_ok and mcp_sec_ok
    mod_note = ", ".join(f"{Path(k).name}={v}" for k, v in mod_sizes.items())
    return ok, f"core_lines={total_lines} (<700) across {len(py_files)}/7 files, third_party={sorted(third_party)}, r2_mods<=250({mods_ok}: {mod_note}), py_syntax_errs={len(syntax_errs)}, invariants={host_ok and val_ok and r3_guards_ok and flag_mode_ok and gate_invariants_ok and mcp_sec_ok}"


def _check_md_links(md_path: Path) -> tuple[int, list[str]]:
    txt = md_path.read_text()
    links = re.findall(r"\]\(([^)#]+)\)", txt)
    broken = []
    run_links = 0
    for lk in links:
        if lk.startswith(("http://", "https://", "mailto:")):
            continue
        if "runs/" in lk:
            run_links += 1
        if not (md_path.parent / lk).resolve().exists():
            broken.append(lk)
    return run_links, broken


def check_d13() -> tuple[bool, str]:
    p = SLICE_B / "MEMO-DRAFT.md"
    if not p.exists():
        return False, "missing MEMO-DRAFT.md"
    txt = p.read_text()
    secs = ["Section 1", "Section 2", "Section 3", "Section 4", "Extra Credit"]
    have = [s for s in secs if s in txt]
    run_links, broken = _check_md_links(p)
    ok = len(have) == len(secs) and run_links >= 8 and not broken
    return ok, f"sections={len(have)}/5, runs_links={run_links}, broken_links={len(broken)}"


def check_d14() -> tuple[bool, str]:
    p = SLICE_B / "teach-me.md"
    if not p.exists():
        return False, "missing teach-me.md"
    txt = p.read_text()
    q_blocks = re.split(r"(?m)^(?=###\s+Q\d+\b)", txt)
    q_entries = [b for b in q_blocks if re.match(r"^###\s+Q\d+\b", b)]
    q_with_links = sum(1 for b in q_entries if re.search(r"\]\([^)]+\)", b))
    dims = ["User Problem", "Live Product", "Two Meaningful AI", "System Design", "Baseline Testing", "Failure Probes", "Run Reconstruction", "Experiments", "Product Metrics"]
    dims_hit = sum(1 for d in dims if d.lower() in txt.lower())
    has_fallback = "live demo fails" in txt.lower() or "if the demo fails" in txt.lower()
    _, broken = _check_md_links(p)
    ok = len(q_entries) >= 25 and q_with_links == len(q_entries) and dims_hit == 9 and has_fallback and not broken
    return ok, f"questions={len(q_entries)} (>=25), linked={q_with_links}/{len(q_entries)}, rubric_dims={dims_hit}/9, demo_fallback={has_fallback}, broken_links={len(broken)}"


def check_d15() -> tuple[bool, str]:
    p = SLICE_B / "partner-marking-sheet.md"
    if not p.exists():
        return False, "missing partner-marking-sheet.md"
    txt = p.read_text().lower()
    ok = "v54" in txt and "v55" in txt and "right" in txt and "wrong" in txt and "would change the design" in txt and "15" in txt
    return ok, f"partner_sheet_present={p.exists()}, has_v54_v55_and_3_marks={ok}"


def check_r1() -> tuple[str, str]:
    base = SLICE_B / "runs/r2-ablation"
    sp, mp, man_p, rev = base / "ablation_summary.json", base / "ABLATION.md", base / "campaign_manifest.json", SLICE_B / "reviews/codex-r2-ablation-design.md"
    if not (sp.exists() and mp.exists() and man_p.exists() and rev.exists()):
        return "FAIL", "missing ablation_summary.json, ABLATION.md, campaign_manifest.json, or codex audit"
    d = json.loads(sp.read_text())
    man = json.loads(man_p.read_text())
    combos = d.get("combo_totals") or {}
    all8 = all(k in combos and isinstance(combos[k].get("cases_3of3"), int) and combos[k].get("d3_gate_all_passed") is True for k in ABLA_COMBOS)
    # Count real rep result files, trace lines, and executor probes on disk
    rep_files = 0
    trace_lines = 0
    probes_ok = 0
    probes_total = 0
    for c in ABLA_COMBOS:
        cdir = base / c
        if not cdir.is_dir():
            continue
        for rdir in sorted(cdir.glob("rep*")):
            rp = rdir / "results.json"
            tp = rdir / "trace.jsonl"
            if rp.exists() and tp.exists():
                rep_files += 1
                trace_lines += sum(1 for ln in tp.read_text().splitlines() if ln.strip())
                rj = json.loads(rp.read_text())
                for pr in (rj.get("executor_unit_probes") or {}).get("probes") or []:
                    probes_total += 1
                    probes_ok += int(bool(pr.get("passed")) and pr.get("expected_failing_ids") == pr.get("actual_failing_ids"))
    attrs = d.get("attributions") or {}
    attributed = sum(1 for v in attrs.values() if v.get("status") in ("attributed_3of3", "unstable", "all_fail"))
    ok = bool(d.get("complete")) and int(d.get("repeats", 0)) >= 3 and all8 and attributed == 23 and rep_files == 24 and trace_lines >= 900 and probes_total == 96 and probes_ok == 96 and bool(man.get("file_sha256"))
    c000 = combos.get("cu0_val0_cc0", {}).get("cases_3of3")
    c111 = combos.get("cu1_val1_cc1", {}).get("cases_3of3")
    return ("PASS" if ok else "FAIL"), f"runs={rep_files}/24, traces={trace_lines}, probes={probes_ok}/{probes_total}, attributed={attributed}/23, 000={c000}/23 -> 111={c111}/23, all8_D3={all8}"


def _recompute_heldout_trace(trace_path: Path) -> tuple[int, int, int]:
    """Recompute (cases_passed, cases_total, version_records) directly from trace.jsonl."""
    by_case: dict[str, list[bool]] = defaultdict(list)
    n_lines = 0
    for ln in trace_path.read_text().splitlines():
        if not ln.strip():
            continue
        n_lines += 1
        rec = json.loads(ln)
        by_case[rec["case_id"]].append(bool(rec.get("passed")))
    return sum(all(vs) for vs in by_case.values()), len(by_case), n_lines


def check_r2() -> tuple[str, str]:
    dp, rp, tp = SLICE_B / "evals/heldout_pass_definitions.json", SLICE_B / "runs/r2-heldout/results.json", SLICE_B / "runs/r2-heldout/trace.jsonl"
    md, ec = SLICE_B / "runs/r2-heldout/HELDOUT.md", SLICE_B / "runs/r2-heldout/EXTRA-CREDIT-HELDOUT.md"
    if not (dp.exists() and rp.exists() and tp.exists() and md.exists() and ec.exists()):
        return "FAIL", "missing held-out definitions, results, trace.jsonl, HELDOUT.md, or EXTRA-CREDIT-HELDOUT.md"
    defs, res = json.loads(dp.read_text()), json.loads(rp.read_text())
    b1_anc = git_is_ancestor("capstone-r2-heldout-defs", "capstone-r2-heldout-run") if HAS_GIT else True
    b1_blob = git_file_matches_tag("capstone-r2-heldout-defs", "evals/heldout_pass_definitions.json") if HAS_GIT else True
    t_pass, t_tot, t_lines = _recompute_heldout_trace(tp)
    s = res.get("summary", {})
    passed, total = int(s.get("passed", -1)), int(s.get("total", -1))
    b1_match = (t_pass == passed == sum(bool(c.get("passed")) for c in res.get("cases", [])) and t_tot == total == 30 and t_lines >= 30)
    not_trivial = total == 30 and passed < total
    d3_ok = bool(s.get("evidence_gate_all_passed"))

    extra_notes = []
    b2_ok = True
    b2_rp, b2_tp = SLICE_B / "runs/r2-heldout-batch2/results.json", SLICE_B / "runs/r2-heldout-batch2/trace.jsonl"
    if b2_rp.exists():
        b2_res = json.loads(b2_rp.read_text())
        b2_s = b2_res.get("summary", {})
        if not b2_tp.exists():
            b2_ok = False
        else:
            b2p, b2t, _ = _recompute_heldout_trace(b2_tp)
            b2_git = (git_is_ancestor("capstone-r2-heldout-b2-defs", "capstone-r2-heldout-b2-run")
                      and git_file_matches_tag("capstone-r2-heldout-b2-defs", "evals/heldout_batch2_pass_definitions.json")) if HAS_GIT else True
            b2_ok = (b2p == b2_s.get("passed") and b2t == b2_s.get("total") == 10 and b2_git)
            extra_notes.append(f"batch2_diag={b2p}/{b2t}")

    b3_ok = True
    b3_dp, b3_rp, b3_tp = SLICE_B / "evals/heldout_batch3_pass_definitions.json", SLICE_B / "runs/r2-heldout-batch3/results.json", SLICE_B / "runs/r2-heldout-batch3/trace.jsonl"
    if b3_rp.exists() or b3_dp.exists():
        if not (b3_dp.exists() and b3_rp.exists() and b3_tp.exists()):
            b3_ok = False
        else:
            b3_res = json.loads(b3_rp.read_text())
            b3_s = b3_res.get("summary", {})
            b3p, b3t, _ = _recompute_heldout_trace(b3_tp)
            b3_anc = (git_is_ancestor("capstone-r2-fixes-pinned", "capstone-r2-heldout-b3-defs")
                      and git_is_ancestor("capstone-r2-heldout-b3-defs", "capstone-r2-heldout-b3-run")
                      and git_file_matches_tag("capstone-r2-heldout-b3-defs", "evals/heldout_batch3_pass_definitions.json")) if HAS_GIT else True
            b3_ok = (b3p == b3_s.get("passed") and b3t == b3_s.get("total") == 10 and b3_anc and bool(b3_s.get("evidence_gate_all_passed")))
            extra_notes.append(f"batch3_post_fix={b3p}/{b3t} (chain={b3_anc if HAS_GIT else 'SKIPPED'})")

    b4_dp, b4_rp, b4_tp = SLICE_B / "evals/heldout_batch4_pass_definitions.json", SLICE_B / "runs/r3-adversarial/results.json", SLICE_B / "runs/r3-adversarial/trace.jsonl"
    if not (b4_dp.exists() and b4_rp.exists() and b4_tp.exists()):
        b4_ok = False
    else:
        b4_res = json.loads(b4_rp.read_text())
        b4_s = b4_res.get("summary", {})
        b4p, b4t, _ = _recompute_heldout_trace(b4_tp)
        b4_anc = (git_is_ancestor("capstone-r3-fixes-pinned", "capstone-r3-heldout-b4-defs")
                  and git_is_ancestor("capstone-r3-heldout-b4-defs", "capstone-r3-heldout-b4-run")
                  and git_file_matches_tag("capstone-r3-heldout-b4-defs", "evals/heldout_batch4_pass_definitions.json")) if HAS_GIT else True
        b4_ok = (b4p == b4_s.get("passed") and b4t == b4_s.get("total") == 15 and b4_anc and bool(b4_s.get("evidence_gate_all_passed")))
        extra_notes.append(f"batch4_r3_adv={b4p}/{b4t} (chain={b4_anc if HAS_GIT else 'SKIPPED'})")

    ok = len(defs.get("cases", [])) == 30 and b1_anc and b1_blob and b1_match and not_trivial and d3_ok and b2_ok and b3_ok and b4_ok
    tail = (", " + ", ".join(extra_notes)) if extra_notes else ""
    chain_lbl = str(b1_anc and b1_blob) if HAS_GIT else "SKIPPED(no .git)"
    return ("PASS" if ok else "FAIL"), f"batch1={passed}/{total} ({s.get('pass_rate_pct')}%, {t_lines} ver recs), locked_chain={chain_lbl}, D3={d3_ok}{tail}"


def check_r3() -> tuple[str, str]:
    md, jp, png = SLICE_B / "V55-FINDINGS.md", SLICE_B / "runs/r2-v55/v55_brief_run.json", SLICE_B / "runs/r2-v55/v55_findings_plan.png"
    sdir = SLICE_B / "runs/r2-v55/store"
    if not (md.exists() and jp.exists() and png.exists() and sdir.exists()):
        return "FAIL", "missing V55-FINDINGS.md, v55_brief_run.json, v55_findings_plan.png, or runs/r2-v55/store"
    d = json.loads(jp.read_text())
    rules = d.get("rules") or []
    txt = md.read_text()
    _, broken = _check_md_links(md)
    recomp_findings = [f for r in rules for f in (r.get("findings") or [])]
    found_metrics = {f.get("metric") for f in recomp_findings}
    req_metrics_ok = (bool(found_metrics & {"min_trash_sf", "d_trash_sf"}) and {"max_height_ft", "amenity_min_sf", "total_units"}.issubset(found_metrics))
    gates_ok = len(rules) >= 11 and all(bool((r.get("evidence_gate") or {}).get("passed")) for r in rules)
    stored_n = len(list(sdir.glob("v55__r3_*.json")))
    boxes = txt.count("[ ] right") >= 4 and txt.count("[ ] wrong") >= 4 and txt.count("[ ] I'll change it") >= 4 and txt.count("[ ] I accept it as is") >= 4
    chutes_and_height = ("chute" in txt.lower()) and ("78.293" in txt) and ("63.0" in txt)
    png_magic = png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    ok = (len(rules) == d.get("checkable_rules_run") and len(recomp_findings) == d.get("total_findings") and len(recomp_findings) >= 4
          and req_metrics_ok and gates_ok and stored_n >= 11 and boxes and chutes_and_height and png_magic and not broken)
    return ("PASS" if ok else "FAIL"), f"rules={len(rules)}, stored={stored_n}, findings={len(recomp_findings)} (4 core metrics={req_metrics_ok}), gates={gates_ok}, boxes={boxes}, broken_links={len(broken)}"


def check_r4() -> tuple[str, str]:
    drop_p = SLICE_B / "runs/r2-routes/DROPPED.md"
    gp, hc, rp, reclass_p = SLICE_B / "runs/r2-routes/r4_gate_result.json", SLICE_B / "runs/r2-routes/HAND-CHECK.md", SLICE_B / "routes.py", SLICE_B / "runs/r2-routes/d2_reclassification.json"
    if drop_p.exists():
        dtxt = drop_p.read_text().strip()
        if len(dtxt) < 200 or not re.search(r"\d", dtxt):
            return "FAIL", "DROPPED.md exists but lacks measured evidence (>=200 chars with numbers)"
        return "DROPPED", "dropped with measured evidence in runs/r2-routes/DROPPED.md"
    if not (rp.exists() and gp.exists() and hc.exists() and reclass_p.exists()):
        return "FAIL", "missing routes.py, HAND-CHECK.md, r4_gate_result.json, or d2_reclassification.json"
    d = json.loads(gp.read_text())
    loc = len(rp.read_text().splitlines())
    three = d.get("three_routes") or []
    three_ok = (len(three) == 3 and all(
        float(r.get("graph_length_ft", 0)) > 10 and float(r.get("rhino_length_ft", 0)) > 10
        and abs(float(r["graph_length_ft"]) - float(r["rhino_length_ft"])) / float(r["rhino_length_ft"]) * 100.0 <= 5.0
        and r.get("graph_turns") == r.get("rhino_turns")
        for r in three
    ))
    # The drawn route lines still connect every home to every street exit (B3 guard: zero interior landing links!).
    # That says nothing about things standing across them: the saved route file holds no objects, so routes.py must
    # call all 46 homes unmeasured there, not passed.
    from routes import RouteGraph, load_route_data, summarize_v55_routes
    rdata = load_route_data()
    g = RouteGraph(rdata)
    row_names = [k for k in g.landmarks if k.startswith("ROW:")]
    row_no_landing = bool(row_names) and all("landing" not in k.lower() for k in row_names)
    row_all_reach = all(all(g.shortest_path(g.landmarks[h["name"]], g.landmarks[rk]) is not None for h in rdata["homes"]) for rk in row_names)
    rsum = summarize_v55_routes(rdata)
    none_passed = (rsum["homes_egress_unmeasured"] == len(rdata["homes"]) == 46 and rsum["homes_with_continuous_egress_to_row"] is None
                   and rsum["all_units_continuous_egress_to_row"] is None and rsum["homes_lift_unmeasured"] == 46 and rsum["homes_reaching_lift"] is None)
    egress_test = subprocess.run([sys.executable, str(SLICE_B / "evals/test_egress_blocked.py")], cwd=str(SLICE_B), capture_output=True, text=True, check=False)

    # No saved version may pass its homes: plan data can find a way to the lift or street blocked or unmeasured, never clear.
    saved = [json.loads(p.read_text())["building"] for p in sorted((SLICE_B / "data/versions").glob("v*.json"))]
    no_saved_pass = len(saved) >= 51 and not any(b.get("all_units_continuous_egress_to_row") or b.get("homes_with_continuous_egress_to_row") or b.get("homes_reaching_lift") for b in saved)

    rc = json.loads(reclass_p.read_text())
    rc_sents = rc.get("sentences") or []
    reclass_chk = sum(1 for s in rc_sents if s.get("classification") == "checkable")
    gate_ok = bool(d.get("gate_passed")) and float(d.get("max_length_diff_pct", 99)) <= 5.0 and bool(d.get("all_turns_exact")) and three_ok
    ok = loc <= 250 and gate_ok and row_no_landing and row_all_reach and none_passed and no_saved_pass and egress_test.returncode == 0 and len(rc_sents) >= 149 and reclass_chk > 11
    return ("PASS" if ok else "FAIL"), f"routes_loc={loc} (<=250), 3_routes_gate={gate_ok} (max_diff={d.get('max_length_diff_pct')}%), drawn_lines_connect_46_homes_to_{len(row_names)}_exits={row_no_landing and row_all_reach}, saved_routes_unmeasured_not_passed={none_passed}, egress_test_exit={egress_test.returncode} (real v55 plan {'SKIPPED' if 'REAL DATA SKIPPED' in egress_test.stdout else 'read'}), no_saved_version_passed={no_saved_pass}, brief_checkable={reclass_chk}/149 (>11)"


def check_r5() -> tuple[str, str]:
    rh, mc, rec, md = SLICE_B / "rhino/first_occupant_rhino.py", SLICE_B / "mcp_server.py", SLICE_B / "runs/r2-mcp/mcp_session_recording.json", SLICE_B / "runs/r2-mcp/R5-PROOF.md"
    if not (rh.exists() and mc.exists() and rec.exists() and md.exists()):
        return "FAIL", "missing rhino script, mcp_server.py, or runs/r2-mcp/ proof"
    rh_txt = rh.read_text()
    rh_loc, mc_loc = len(rh_txt.splitlines()), len(mc.read_text().splitlines())
    # AST static read-only check on Rhino script (no mutating attribute calls)
    tree = ast.parse(rh_txt)
    bad_attrs = {"Add", "AddBrep", "AddMesh", "AddCurve", "AddPoint", "AddLayer", "Delete", "DeleteLayer", "Select", "Save", "SaveAs", "ModifyObjectAttributes", "Transform"}
    mut_calls = [
        node.attr for node in ast.walk(tree)
        if isinstance(node, ast.Attribute) and node.attr in bad_attrs
    ]
    d = json.loads(rec.read_text())
    ext = d.get("headless_rhino3dm_extraction_parity") or {}
    ext_ok = bool(ext.get("passed")) and ext.get("diffs") == [] and int(ext.get("rooms", 0)) >= 68 and int(ext.get("building_keys", 0)) >= 30
    par = d.get("three_way_v55_review_parity") or {}
    cli_p, rh_p, mcp_p = par.get("cli"), par.get("rhino"), par.get("mcp")
    par_ok = (bool(par.get("passed")) and isinstance(cli_p, dict) and bool(cli_p.get("findings"))
              and cli_p.get("evidence_gate_passed") is True and cli_p == rh_p == mcp_p)
    ms = d.get("mcp_session") or {}
    tools = ms.get("tools_discovered") or []
    transcript = ms.get("transcript") or []
    called_tools = {step.get("step", "").split("call_tool:", 1)[1] for step in transcript if str(step.get("step", "")).startswith("call_tool:") and isinstance(step.get("response"), dict) and step["response"]}
    req_tools = {"review_version", "diff_versions", "timeline", "mark_finding"}
    tools_ok = set(tools) == req_tools and req_tools.issubset(called_tools)
    live_note = "not verified in live rhino" in md.read_text().lower()
    ok = rh_loc <= 250 and mc_loc <= 250 and (not mut_calls) and ext_ok and par_ok and tools_ok and live_note
    return ("PASS" if ok else "FAIL"), f"rhino_loc={rh_loc}, mcp_loc={mc_loc}, readonly_ast={not mut_calls}, headless={ext.get('rooms')}r/{ext.get('building_keys')}b, 3way_equal={par_ok}, mcp_called={len(called_tools & req_tools)}/4, live_note={live_note}"


def check_r6() -> tuple[str, str]:
    mp, pf, ms, ur = SLICE_B / "first_occupant/marks.py", SLICE_B / "runs/r2-marks/roundtrip_proof.json", SLICE_B / "store/marks.json", SLICE_B / "evals/user_regressions.json"
    if not (mp.exists() and pf.exists() and ms.exists() and ur.exists()):
        return "FAIL", "missing marks.py, roundtrip_proof.json, store/marks.json, or evals/user_regressions.json"
    loc = len(mp.read_text().splitlines())
    proof = json.loads(pf.read_text())
    proof_ok = bool(proof.get("passed")) and len(proof.get("steps_verified") or []) >= 6
    # Strictly read-only & offline verification (never calls live LLM during verify_all.py)
    proc = subprocess.run([sys.executable, str(SLICE_B / "evals/test_learning_loop.py"), "--no-write-receipt"], cwd=str(SLICE_B), capture_output=True, text=True, check=False)
    ureg_cases = (json.loads(ur.read_text()).get("cases") or [])
    ureg_schema_ok = all(isinstance(c, dict) and c.get("id") and c.get("version") and c.get("rule_text") for c in ureg_cases)
    ok = loc <= 250 and proof_ok and proc.returncode == 0 and ureg_schema_ok
    return ("PASS" if ok else "FAIL"), f"marks_loc={loc} (<=250), readonly_roundtrip_exit={proc.returncode}, proof_steps={len(proof.get('steps_verified') or [])}, persisted_user_regs={len(ureg_cases)} (schema_ok={ureg_schema_ok})"


def check_r7() -> tuple[str, str]:
    jp, md = SLICE_B / "runs/r2-judges/judges_results.json", SLICE_B / "runs/r2-judges/JUDGES.md"
    if not (jp.exists() and md.exists()):
        return "FAIL", "missing runs/r2-judges/judges_results.json or JUDGES.md"
    d = json.loads(jp.read_text())
    txt_raw = md.read_text()
    txt = txt_raw.lower()
    judges = d.get("judges") or {}
    completed = []
    rates = []
    for jid, rep in judges.items():
        if rep.get("status") != "completed":
            continue
        cal = rep.get("calibration") or {}
        items = cal.get("items") or []
        planted = [it for it in items if it.get("ground_truth") == "error"]
        controls = [it for it in items if it.get("ground_truth") != "error"]
        caught = sum(1 for it in planted if it.get("verdict") in ("incorrect", "misleading"))
        fa = sum(1 for it in controls if it.get("verdict") in ("incorrect", "misleading"))
        v55_rows = rep.get("v55_verdicts") or []
        if len(planted) == 12 and len(controls) >= 8 and len(v55_rows) >= 11 and jid in txt_raw and caught == cal.get("planted_errors_caught"):
            completed.append(jid)
            rates.append(f"{jid}={caught}/12(FA={fa}/{len(controls)})")
    honest = ("automated" in txt) and ("not" in txt and "human users" in txt)
    ok = len(set(completed)) >= 3 and int(d.get("active_judges_count", 0)) >= 3 and honest
    return ("PASS" if ok else "FAIL"), f"verified_judges={len(completed)}/3 ({', '.join(rates)}), labeled_automated={honest}"


def check_r8() -> tuple[str, str]:
    req = [SLICE_B / "HARNESS.md", SLICE_B / "harness.svg", SLICE_B / "harness.png", SLICE_B / "evals/board.html", SLICE_B / "HOW-ENGINEERS-DO-THIS.md", SLICE_B / "first_occupant/trace_view.py", SLICE_B / "workbench.py", SLICE_B / "workbench_ui.html"]
    missing = [p.name for p in req if not p.exists()]
    if missing:
        return "FAIL", f"missing R8 files: {missing}"
    broken_all = []
    for mp in (SLICE_B / "HARNESS.md", SLICE_B / "HOW-ENGINEERS-DO-THIS.md"):
        _, b = _check_md_links(mp)
        broken_all.extend(f"{mp.name}:{x}" for x in b)
    svg_ok = "<svg" in (SLICE_B / "harness.svg").read_text()
    png_ok = (SLICE_B / "harness.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    board_txt = (SLICE_B / "evals/board.html").read_text()
    wb_ui_txt = (SLICE_B / "workbench_ui.html").read_text()
    row_hits = len(re.findall(r'"id"\s*:\s*"(?:T\d|EC\d|REG-|H\d|B\d|C\d|D\d)', board_txt))
    board_offline = ("http://" not in board_txt and "https://" not in board_txt and "showTrace" in board_txt and row_hits >= 88)
    wb_offline = ("http://" not in wb_ui_txt and "https://" not in wb_ui_txt and len((SLICE_B / "workbench.py").read_text().splitlines()) <= 250)
    p1 = subprocess.run([sys.executable, "-m", "first_occupant", "trace", "runs/exp2", "--case", "T2"], cwd=str(SLICE_B), capture_output=True, text=True, check=False)
    p2 = subprocess.run([sys.executable, "-m", "first_occupant", "trace", "runs/r2-routes", "--case", "S093"], cwd=str(SLICE_B), capture_output=True, text=True, check=False)
    trace_ok = (p1.returncode == 0 and "TRACE STORY:" in p1.stdout and "convert_units" in p1.stdout
                and p2.returncode == 0 and "unscored" in p2.stdout and "FAIL)" not in p2.stdout)
    tloc = len((SLICE_B / "first_occupant/trace_view.py").read_text().splitlines())
    ok = not broken_all and svg_ok and png_ok and board_offline and wb_offline and trace_ok and tloc <= 250
    return ("PASS" if ok else "FAIL"), f"broken={len(broken_all)}, graphics={svg_ok and png_ok}, board_offline={board_offline} (rows={row_hits}), workbench_ok={wb_offline}, trace_cli={trace_ok}, trace_loc={tloc}"


def check_r9(pre_freeze: bool = False) -> tuple[str, str]:
    if pre_freeze:
        return "PENDING", "post-freeze deliverable (skipped in --pre-freeze mode)"
    req = [SLICE_B / "RUN-OF-SHOW.md", SLICE_B / "demo-live.sh", SLICE_B / "MEMO-FACTS.md", SLICE_B / "MEMO-INTERVIEW.md", SLICE_B / "teach-me.md", SLICE_B / "HANDOFF.md", SLICE_B / "export-share.sh"]
    missing = [p.name for p in req if not p.exists()]
    if missing:
        return "FAIL", f"missing R9 files: {missing}"
    mf_txt = (SLICE_B / "MEMO-FACTS.md").read_text()
    mf_words = len(mf_txt.split())
    _, mf_broken = _check_md_links(SLICE_B / "MEMO-FACTS.md")
    mi_txt = (SLICE_B / "MEMO-INTERVIEW.md").read_text()
    q_cnt = len(re.findall(r"(?m)^\s*(?:\d+\.|###\s*Q?\d+)", mi_txt))
    timings_p = SLICE_B / "runs/r2-demo-live/timings.json"
    timings_ok = False
    if timings_p.exists():
        td = json.loads(timings_p.read_text())
        timings_ok = isinstance(td.get("cold_elapsed_s"), (int, float)) and isinstance(td.get("warm_elapsed_s"), (int, float))
    freeze_tag = (git_tag_exists("capstone-freeze") and git_tag_exists("capstone-freeze-r3")) if HAS_GIT else True
    codex3 = (SLICE_B / "reviews/codex-r2-frozen-pack.md").exists()
    exp_txt = (SLICE_B / "export-share.sh").read_text()
    exp_safe = "tmp" in exp_txt and ".3dm" in exp_txt
    ok = mf_words <= 1200 and not mf_broken and q_cnt >= 15 and timings_ok and freeze_tag and codex3 and exp_safe
    ft_lbl = str(freeze_tag) if HAS_GIT else "SKIPPED(no .git)"
    return ("PASS" if ok else "FAIL"), f"memo_facts_words={mf_words} (<=1200), broken={len(mf_broken)}, interview_qs={q_cnt} (>=15), timings={timings_ok}, freeze_tag={ft_lbl}, codex3={codex3}, export_safe={exp_safe}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pre-freeze", action="store_true", help="Verify all pre-freeze items (R1 D1-D15 + R2 R1-R8) with R9 marked PENDING")
    args = ap.parse_args(argv)

    d1_core, d1_stretch, d1_msg = check_d1()
    d2_ok, d2_msg = check_d2()
    d3_ok, d3_msg = check_d3()
    d4_ok, d4_msg = check_d4()
    d5_ok, d5_msg = check_d5()
    d6_ok, d6_msg = check_d6()
    d7_ok, d7_msg = check_d7()
    d8_ok, d8_msg = check_d8()
    d9_ok, d9_msg = check_d9()
    d10_ok, d10_msg = check_d10()
    d11_core, d11_stretch, d11_msg = check_d11()
    d12_ok, d12_msg = check_d12()
    d13_ok, d13_msg = check_d13()
    d14_ok, d14_msg = check_d14()
    d15_ok, d15_msg = check_d15()

    r1_st, r1_msg = check_r1()
    r2_st, r2_msg = check_r2()
    r3_st, r3_msg = check_r3()
    r4_st, r4_msg = check_r4()
    r5_st, r5_msg = check_r5()
    r6_st, r6_msg = check_r6()
    r7_st, r7_msg = check_r7()
    r8_st, r8_msg = check_r8()
    r9_st, r9_msg = check_r9(pre_freeze=args.pre_freeze)

    r1_rows = [
        ("D1-core", "core", "PASS" if d1_core else "FAIL", d1_msg),
        ("D1-stretch", "stretch", "PASS" if d1_stretch else "FAIL", d1_msg),
        ("D2", "stretch", "PASS" if d2_ok else "FAIL", d2_msg),
        ("D3", "core", "PASS" if d3_ok else "FAIL", d3_msg),
        ("D4", "core", "PASS" if d4_ok else "FAIL", d4_msg),
        ("D5", "core", "PASS" if d5_ok else "FAIL", d5_msg),
        ("D6", "core", "PASS" if d6_ok else "FAIL", d6_msg),
        ("D7", "core", "PASS" if d7_ok else "FAIL", d7_msg),
        ("D8", "stretch", "PASS" if d8_ok else "FAIL", d8_msg),
        ("D9", "stretch", "PASS" if d9_ok else "FAIL", d9_msg),
        ("D10", "core", "PASS" if d10_ok else "FAIL", d10_msg),
        ("D11-core", "core", "PASS" if d11_core else "FAIL", d11_msg),
        ("D11-stretch", "stretch", "PASS" if d11_stretch else "FAIL", d11_msg),
        ("D12", "core", "PASS" if d12_ok else "FAIL", d12_msg),
        ("D13", "core", "PASS" if d13_ok else "FAIL", d13_msg),
        ("D14", "core", "PASS" if d14_ok else "FAIL", d14_msg),
        ("D15", "core", "PASS" if d15_ok else "FAIL", d15_msg),
    ]
    r2_rows = [
        ("R1", "r2-core", r1_st, r1_msg), ("R2", "r2-core", r2_st, r2_msg),
        ("R3", "r2-core", r3_st, r3_msg), ("R4", "r2-str", r4_st, r4_msg),
        ("R5", "r2-str", r5_st, r5_msg), ("R6", "r2-core", r6_st, r6_msg),
        ("R7", "r2-core", r7_st, r7_msg), ("R8", "r2-core", r8_st, r8_msg),
        ("R9", "r2-core", r9_st, r9_msg),
    ]

    if not HAS_GIT:
        print("[STANDALONE SHARE MODE] This copy has no capstone git tags (share zip or the private repo built from it): git tag/ancestry checks are SKIPPED; all data, D3/D4/R4/R5/R6/R7/R8 invariants, traces, and archived receipts are still verified.")
    print(f"{'ITEM':12s} | {'KIND':7s} | {'STATUS':7s} | MEASURED EVIDENCE")
    print("-" * 116)
    for item, kind, st, msg in r1_rows:
        print(f"{item:12s} | {kind:7s} | {st:7s} | {msg}")
    print("-" * 116)
    for item, kind, st, msg in r2_rows:
        print(f"{item:12s} | {kind:7s} | {st:7s} | {msg}")

    r1_core = [r for r in r1_rows if r[1] == "core"]
    r1_str = [r for r in r1_rows if r[1] == "stretch"]
    r2_core = [r for r in r2_rows if r[1] == "r2-core" and not (args.pre_freeze and r[0] == "R9")]
    r2_str = [r for r in r2_rows if r[1] == "r2-str"]

    r1_cp = sum(r[2] == "PASS" for r in r1_core)
    r1_sp = sum(r[2] == "PASS" for r in r1_str)
    r2_cp = sum(r[2] == "PASS" for r in r2_core)
    r2_sp = sum(r[2] in ("PASS", "DROPPED") for r in r2_str)
    print("-" * 116)
    mode_tag = " [PRE-FREEZE]" if args.pre_freeze else ""
    print(f"R1 CORE:    {r1_cp}/{len(r1_core)} PASS   | R1 STRETCH: {r1_sp}/{len(r1_str)} PASS")
    print(f"R2 CORE:    {r2_cp}/{len(r2_core)} PASS{mode_tag}   | R2 STRETCH: {r2_sp}/{len(r2_str)} PASS/DROPPED")
    all_ok = (r1_cp == len(r1_core) and r1_sp == len(r1_str) and r2_cp == len(r2_core) and r2_sp == len(r2_str))
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
