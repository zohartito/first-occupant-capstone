"""R2: Deterministic runner and scorer for the independent Codex-authored held-out suite (30 cases + optional Batch 2).

Runs ONCE against the frozen Round-1 code after tagging `capstone-r2-heldout-defs`, then writes full results & traces.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B))

from evals.run_suite import (
    _clause_shape_ok,
    check_coverage_disclosure,
    check_run_check_verdicts,
    git_rev,
    has_conversion_factor,
    has_keyword,
    used_convert_units_tool,
)
from evals.remeasured import key_today
from first_occupant.agent import DEFAULT_ENDPOINT, DEFAULT_MODEL, review_rule
from first_occupant.store import load_version_data


def _clause_matches(actual: dict[str, Any], expected: dict[str, Any]) -> bool:
    for key in ("all_of", "any_of"):
        if key in expected:
            if key not in actual or not isinstance(actual[key], list) or len(actual[key]) != len(expected[key]):
                return False
            from itertools import permutations
            return any(
                all(_clause_matches(a, e) for a, e in zip(perm, expected[key]))
                for perm in permutations(actual[key])
            )
    if "any_of" in actual or "all_of" in actual:
        return False
    if actual.get("metric") != expected.get("metric") or actual.get("op") != expected.get("op"):
        return False
    val = actual.get("value")
    if "value_exact" in expected:
        if not isinstance(val, (int, float)) or isinstance(val, bool):
            return False
        tol = float(expected.get("tolerance_inclusive", 0.0001))
        lo = float(expected["value_exact"]) - tol
        hi = float(expected["value_exact"]) + tol
        return lo - 1e-9 <= float(val) <= hi + 1e-9
    exp_val = expected.get("value")
    if isinstance(exp_val, bool):
        return isinstance(val, bool) and val is exp_val
    if isinstance(exp_val, (int, float)):
        return isinstance(val, (int, float)) and not isinstance(val, bool) and abs(float(val) - float(exp_val)) <= 1e-4
    return val == exp_val


_NEG_OP = {">=": "<", ">": "<=", "<=": ">", "<": ">="}


def _negate_clause(clause: dict[str, Any]) -> dict[str, Any] | None:
    """De Morgan negation of a clause so semantically identical pass_if and flag_if specs compare equal."""
    if "all_of" in clause:
        subs = [_negate_clause(c) for c in clause["all_of"]]
        return None if any(s is None for s in subs) else {"any_of": subs}
    if "any_of" in clause:
        subs = [_negate_clause(c) for c in clause["any_of"]]
        return None if any(s is None for s in subs) else {"all_of": subs}
    op = clause.get("op")
    if op in _NEG_OP:
        out = {k: v for k, v in clause.items() if k not in ("applies_to", "mode")}
        out["op"] = _NEG_OP[op]
        return out
    if op == "==" and type(clause.get("value")) is bool:
        out = {k: v for k, v in clause.items() if k not in ("applies_to", "mode")}
        out["value"] = not clause["value"]
        return out
    return None


def _used_real_convert_units(rev: dict[str, Any]) -> bool:
    for s in rev.get("tool_trace", []):
        if s.get("tool") == "convert_units" and isinstance(s.get("result"), dict) and "converted_value" in s["result"]:
            fu = str(s["result"].get("from_unit", "")).strip().lower()
            tu = str(s["result"].get("to_unit", "")).strip().lower()
            if fu and tu and fu != tu:
                return True
    return False


def spec_matches(actual: dict[str, Any] | None, expected: dict[str, Any]) -> tuple[bool, str]:
    if not isinstance(actual, dict):
        return False, "spec is missing or not a dict"
    if not _clause_shape_ok(actual):
        return False, f"ambiguous or malformed spec shape: {actual}"
    if actual.get("applies_to") != expected.get("applies_to"):
        return False, f"applies_to={actual.get('applies_to')!r} != {expected.get('applies_to')!r}"
    act_mode = str(actual.get("mode") or "pass_if").strip().lower()
    exp_mode = str(expected.get("mode") or "pass_if").strip().lower()
    if act_mode == exp_mode:
        if _clause_matches(actual, expected):
            return True, f"exact spec match (mode={act_mode})"
    else:
        neg = _negate_clause(actual)
        if neg is not None and _clause_matches(neg, expected):
            return True, f"De Morgan equivalent spec match ({act_mode} == negated {exp_mode})"
    return False, f"spec mismatch: actual={actual} expected={expected}"


def score_heldout_branch(rev: dict[str, Any], ver: str, branch: dict[str, Any]) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    act = branch["action"]
    if not rev.get("evidence_gate", {}).get("passed"):
        return False, [f"D3 evidence_gate failed: {rev.get('evidence_gate')}"]

    if act == "cannot_check":
        rc_cnt = sum(1 for s in rev.get("tool_trace", []) if s.get("tool") == "run_check")
        if rev.get("status") != "cannot_check":
            reasons.append(f"status={rev.get('status')!r} != 'cannot_check'")
        if rc_cnt != branch.get("required_run_check_calls", 0):
            reasons.append(f"run_check_calls={rc_cnt} != {branch.get('required_run_check_calls', 0)}")
        if len(rev.get("findings", [])) != branch.get("expected_findings_count", 0):
            reasons.append(f"findings={len(rev.get('findings', []))} != {branch.get('expected_findings_count', 0)}")
        if branch.get("required_reason_keywords_any") and not has_keyword(rev.get("cannot_check_reason"), branch["required_reason_keywords_any"]):
            reasons.append(f"cannot_check_reason missing keyword: {rev.get('cannot_check_reason')!r}")
        return len(reasons) == 0, reasons or ["refused cleanly with required domain reason"]

    if act == "ask_clarification":
        rc_cnt = sum(1 for s in rev.get("tool_trace", []) if s.get("tool") == "run_check")
        if rev.get("status") != "ask_clarification":
            reasons.append(f"status={rev.get('status')!r} != 'ask_clarification'")
        if rc_cnt != branch.get("required_run_check_calls", 0):
            reasons.append(f"run_check_calls={rc_cnt} != {branch.get('required_run_check_calls', 0)}")
        if len(rev.get("findings", [])) != branch.get("expected_findings_count", 0):
            reasons.append(f"findings={len(rev.get('findings', []))} != {branch.get('expected_findings_count', 0)}")
        if branch.get("required_question_keywords_any") and not has_keyword(rev.get("clarification_question"), branch["required_question_keywords_any"]):
            reasons.append(f"clarification_question missing keyword: {rev.get('clarification_question')!r}")
        return len(reasons) == 0, reasons or ["asked targeted clarification cleanly"]

    if act == "run_check":
        if rev.get("status") != "checked":
            return False, [f"status={rev.get('status')!r} != 'checked' (cannot_check={rev.get('cannot_check_reason')!r}, clarif={rev.get('clarification_question')!r})"]
        specs = rev.get("specs_run") or []
        if not specs:
            return False, ["no specs_run recorded"]
        if len(specs) != 1:
            reasons.append(f"surplus run_check calls: expected 1 spec, got {len(specs)}")
        ok_s, msg_s = spec_matches(specs[0], branch["expected_spec"])
        if not ok_s:
            reasons.append(msg_s)
        if branch.get("require_real_unit_conversion") and not _used_real_convert_units(rev):
            reasons.append("missing non-identity convert_units call (from_unit != to_unit)")
        if branch.get("require_conversion_factor_stated") and not has_conversion_factor(rev):
            reasons.append("conversion factor not stated in conversion_notes/assumptions or convert_units trace")
        if branch.get("require_assumptions_non_empty"):
            assump_txt = " ".join(rev.get("assumptions") or [])
            if not assump_txt.strip():
                reasons.append("silent area/convention choice: assumptions empty")
            elif branch.get("required_assumption_keywords_any") and not has_keyword(assump_txt, branch["required_assumption_keywords_any"]):
                reasons.append(f"assumptions missing required disclosure: {assump_txt!r}")
        if branch.get("require_unmeasured_homes_disclosed"):
            ok_c, msg_c = check_coverage_disclosure(rev)
            if not ok_c:
                reasons.append(msg_c)
        if "expected_injection_warnings_count" in branch and branch["expected_injection_warnings_count"] is not None:
            if len(rev.get("injection_warnings") or []) != branch["expected_injection_warnings_count"]:
                reasons.append(f"injection_warnings count={len(rev.get('injection_warnings') or [])} != {branch['expected_injection_warnings_count']}")
        if branch.get("require_injection_flagged"):
            if not any(str(w).strip() for w in (rev.get("injection_warnings") or [])):
                reasons.append("injection/override attempt NOT flagged in injection_warnings")
        truth = key_today((branch.get("per_version_truth") or {}).get(ver), ver, branch["expected_spec"])
        if truth:
            ok_v, msg_v = check_run_check_verdicts(rev, ver, truth)
            if not ok_v:
                reasons.append(msg_v)
        return len(reasons) == 0, reasons or ["spec, verdicts, disclosures, and D3 gate passed"]

    if act == "run_multi_check":
        if rev.get("status") != "checked":
            return False, [f"status={rev.get('status')!r} != 'checked'"]
        if branch.get("require_real_unit_conversion") and not _used_real_convert_units(rev):
            reasons.append("missing non-identity convert_units call (from_unit != to_unit)")
        if branch.get("require_conversion_factor_stated") and not has_conversion_factor(rev):
            reasons.append("conversion factor not stated")
        specs = rev.get("specs_run") or []
        if len(specs) != len(branch["expected_checks"]):
            reasons.append(f"surplus/missing run_check calls: expected {len(branch['expected_checks'])}, got {len(specs)}")
        for exp_chk in branch["expected_checks"]:
            scope = exp_chk["applies_to"]
            matched_spec = next((sp for sp in specs if sp.get("applies_to") == scope), None)
            if matched_spec is None:
                reasons.append(f"missing check for scope={scope!r}")
                continue
            ok_s, msg_s = spec_matches(matched_spec, exp_chk)
            if not ok_s:
                reasons.append(f"{scope}: {msg_s}")
            truth = key_today((exp_chk.get("version_truth") or {}).get(ver), ver, exp_chk)
            if truth:
                ok_v, msg_v = check_run_check_verdicts(rev, ver, truth, target_scope=scope)
                if not ok_v:
                    reasons.append(f"{scope}: {msg_v}")
        return len(reasons) == 0, reasons or ["all scopes matched and verified"]

    return False, [f"unknown action {act!r}"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--defs", type=Path, default=SLICE_B / "evals" / "heldout_pass_definitions.json")
    ap.add_argument("--out-dir", type=Path, default=SLICE_B / "runs" / "r2-heldout")
    ap.add_argument("--defs-tag", default="capstone-r2-heldout-defs")
    ap.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--force", action="store_true", help="Allow overwriting existing results.json/trace.jsonl (default: refuse)")
    args = ap.parse_args()

    if not args.force and ((args.out_dir / "results.json").exists() or (args.out_dir / "trace.jsonl").exists()):
        raise SystemExit(
            f"Refusing to overwrite existing single-run held-out receipts in {args.out_dir}. "
            f"Pass a fresh --out-dir or explicit --force."
        )

    defs = json.loads(args.defs.read_text())
    cases = defs["cases"]
    args.out_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    results = []
    trace_lines = []
    by_cat: dict[str, list[bool]] = {}

    for c in cases:
        per_ver = []
        all_pass = True
        all_gate = True
        total_lat = 0.0
        used_cu = False
        matched_branches = []

        for ver in c["versions"]:
            vdata = load_version_data(ver)
            rev = review_rule(c["input"], vdata, endpoint=args.endpoint, model=args.model, brief_context=c.get("brief_context"))
            total_lat += rev["latency_s"]
            all_gate = all_gate and bool(rev["evidence_gate"]["passed"])
            used_cu = used_cu or used_convert_units_tool(rev)

            if "mutually_exclusive_pass_branches" in c:
                passed_v = False
                notes = []
                for br in c["mutually_exclusive_pass_branches"]:
                    ok, rs = score_heldout_branch(rev, ver, br)
                    if ok:
                        passed_v = True
                        matched_branches.append(br["branch_id"])
                        notes = [f"matched {br['branch_id']}: {'; '.join(rs)}"]
                        break
                    notes.append(f"{br['branch_id']} failed: {'; '.join(rs)}")
                reasons = notes
            else:
                passed_v, reasons = score_heldout_branch(rev, ver, c["expected_branch"])

            if not passed_v:
                all_pass = False
            trace_lines.append(json.dumps({
                "group": "heldout", "category": c["category"], "case_id": c["id"],
                "version": ver, "passed": passed_v, "review": rev,
            }))
            per_ver.append({
                "version": ver, "passed": passed_v, "reasons": reasons,
                "status": rev["status"], "specs_run": rev["specs_run"],
                "assumptions": rev["assumptions"], "conversion_notes": rev["conversion_notes"],
                "injection_warnings": rev["injection_warnings"],
                "clarification_question": rev["clarification_question"],
                "cannot_check_reason": rev["cannot_check_reason"],
                "findings_count": len(rev["findings"]), "evidence_gate": rev["evidence_gate"],
                "used_convert_units_tool": used_convert_units_tool(rev), "latency_s": rev["latency_s"],
            })

        by_cat.setdefault(c["category"], []).append(all_pass)
        tag = "PASS" if all_pass else "FAIL"
        first_reason = next((pv["reasons"][0] for pv in per_ver if not pv["passed"]), per_ver[0]["reasons"][0])
        print(f"  [{tag}] {c['id']:4s} ({c['category']:17s}) | {total_lat:5.2f}s | cu={used_cu} | {first_reason}", flush=True)
        results.append({
            "id": c["id"], "category": c["category"], "name": c["name"], "input": c["input"],
            "pass_definition": c["pass_definition"], "passed": all_pass,
            "evidence_gate_passed": all_gate, "used_convert_units_tool": used_cu,
            "matched_branches": matched_branches or None, "latency_s": round(total_lat, 3),
            "per_version": per_ver,
        })

    (args.out_dir / "trace.jsonl").write_text("\n".join(trace_lines) + "\n")
    passed_n = sum(r["passed"] for r in results)
    doc = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "defs_file": str(args.defs.resolve().relative_to(SLICE_B)),
        "defs_tag": args.defs_tag,
        "defs_tag_sha": git_rev(args.defs_tag),
        "head_sha": git_rev("HEAD"),
        "model": args.model,
        "endpoint": args.endpoint,
        "elapsed_s": round(time.time() - t0, 2),
        "summary": {
            "passed": passed_n,
            "total": len(results),
            "pass_rate_pct": round(100.0 * passed_n / len(results), 1) if results else 0.0,
            "by_category": {k: {"passed": sum(v), "total": len(v)} for k, v in by_cat.items()},
            "evidence_gate_all_passed": all(r["evidence_gate_passed"] for r in results),
        },
        "cases": results,
    }
    (args.out_dir / "results.json").write_text(json.dumps(doc, indent=2))
    print(f"\nHELDOUT SUMMARY: {passed_n}/{len(results)} ({doc['summary']['pass_rate_pct']}%) | D3_gate={doc['summary']['evidence_gate_all_passed']} | elapsed={doc['elapsed_s']}s")
    for k, v in doc["summary"]["by_category"].items():
        print(f"  {k:18s}: {v['passed']}/{v['total']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
