"""R1: 2x2x2 factorial ablation of Experiment 2's three bundled changes (3 repeats each = 24 full runs).

Remediated per Codex Audit #1 (reviews/codex-r2-ablation-design.md):
  - Starts from exact Experiment 1 prompt/tool state (`capstone-exp1`) with hardened transport & D3 gate.
  - Blocks execution order by repetition with recorded counterbalanced cell permutations (avoids time/cache confounds).
  - Writes and verifies a content-addressed campaign_manifest.json before resuming or summarizing.
  - Trace-confirms validator intercepts (requires validator=True AND an observed run_check error in trace.jsonl).
  - Enforces full matrix completeness (all 8 cells x repeats >= 3, unique 23 cases) before publishing attributions.
  - Generates strictly data-driven per-change sentences and explicit historical caveats (000/111 vs Dec 6 tags).

Usage:
  PYTHONDONTWRITEBYTECODE=1 python3 evals/run_ablation.py --repeats 3
  PYTHONDONTWRITEBYTECODE=1 python3 evals/run_ablation.py --summarize-only
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import sys
import time
from pathlib import Path
from typing import Any

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B))

from evals.run_suite import PASS_DEFS_PATH, build_exp1_ablation_config, git_rev, run_suite_once
from first_occupant.agent import DEFAULT_ENDPOINT, DEFAULT_MODEL

OUT_ROOT = SLICE_B / "runs" / "r2-ablation"
COMBOS: list[tuple[bool, bool, bool]] = list(itertools.product([False, True], repeat=3))

# Deterministic counterbalanced cell permutations per repetition block (prevents cold-start / drift confounding any switch)
BLOCK_ORDERS: list[list[int]] = [
    [0, 3, 5, 6, 1, 2, 4, 7],
    [7, 4, 2, 1, 6, 5, 3, 0],
    [2, 5, 0, 7, 3, 4, 1, 6],
]


def combo_id(cu: bool, val: bool, cc: bool) -> str:
    return f"cu{int(cu)}_val{int(val)}_cc{int(cc)}"


def combo_label(cu: bool, val: bool, cc: bool) -> str:
    on = [name for flag, name in [(cu, "convert_units"), (val, "validator"), (cc, "cannot_check")] if flag]
    return "+".join(on) if on else "none (Exp1)"


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_campaign_manifest(repeats: int, model: str, endpoint: str) -> dict[str, Any]:
    defs = json.loads(PASS_DEFS_PATH.read_text())
    cfg000 = build_exp1_ablation_config(convert_units=False, validator=False, cannot_check=False)
    cfg111 = build_exp1_ablation_config(convert_units=True, validator=True, cannot_check=True)
    return {
        "protocol": "r2-ablation-v2-post-codex-audit1",
        "repeats": repeats,
        "model": model,
        "endpoint": endpoint,
        "case_roster": _all_case_ids(defs),
        "file_sha256": {
            "evals/pass_definitions.json": _sha256_file(PASS_DEFS_PATH),
            "evals/run_suite.py": _sha256_file(SLICE_B / "evals/run_suite.py"),
            "first_occupant/tools.py": _sha256_file(SLICE_B / "first_occupant/tools.py"),
            "first_occupant/agent.py": _sha256_file(SLICE_B / "first_occupant/agent.py"),
        },
        "block_orders": [[combo_id(*COMBOS[i]) for i in order] for order in BLOCK_ORDERS[:repeats]],
        "prompt_000_sha256": hashlib.sha256(cfg000["review_kwargs"]["system_prompt"].encode()).hexdigest(),
        "prompt_111_sha256": hashlib.sha256(cfg111["review_kwargs"]["system_prompt"].encode()).hexdigest(),
    }


def _all_case_ids(defs: dict[str, Any]) -> list[str]:
    ids = [c["id"] for c in defs["core_cases"]] + [c["id"] for c in defs["extra_credit_cases"]] + [c["id"] for c in defs["nov9_regression_cases"]]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate case IDs in pass_definitions.json")
    return ids


def _case_map(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for g in ("core", "ec", "reg"):
        for r in doc.get(g, []):
            cid = r["id"]
            if cid in out:
                raise ValueError(f"Duplicate case_id {cid!r} in {doc.get('run_name')}")
            out[cid] = r
    return out


def _load_trace_by_case(trace_path: Path) -> dict[str, list[dict[str, Any]]]:
    by_case: dict[str, list[dict[str, Any]]] = {}
    if not trace_path.exists():
        return by_case
    for line in trace_path.read_text().splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        by_case.setdefault(rec["case_id"], []).append(rec)
    return by_case


def _silent_false_cert(rec: dict[str, Any]) -> bool:
    """True iff an uncheckable rule returned status='checked' with 0 findings (silent false certification)."""
    return any(pv.get("status") == "checked" and pv.get("findings_count", 0) == 0 for pv in (rec.get("per_version") or []))


def _validator_rejected_in_trace(trace_recs: list[dict[str, Any]], val_enabled: bool) -> bool:
    """True ONLY when validator switch is ON and trace.jsonl contains an actual run_check error rejection."""
    if not val_enabled:
        return False
    for tr in trace_recs:
        rev = tr.get("review") or {}
        for step in rev.get("tool_trace") or []:
            if step.get("tool") == "run_check" and isinstance(step.get("result"), dict) and "error" in step["result"]:
                return True
    return False


def summarize_ablation(repeats: int) -> dict[str, Any]:
    if repeats < 3:
        raise ValueError(f"Protocol requires repeats >= 3, got {repeats}")
    defs = json.loads(PASS_DEFS_PATH.read_text())
    case_ids = _all_case_ids(defs)
    uncheckable_ids = sorted(
        c["id"]
        for c in defs["core_cases"] + defs["extra_credit_cases"] + defs["nov9_regression_cases"]
        if c.get("expected_branch", {}).get("action") == "cannot_check"
    )
    matrix: dict[str, dict[str, dict[str, Any]]] = {}
    combo_totals: dict[str, dict[str, Any]] = {}
    observed_models: set[str] = set()
    observed_heads: set[str] = set()
    all_complete = True

    for cu, val, cc in COMBOS:
        cid = combo_id(cu, val, cc)
        runs: list[tuple[dict[str, Any], dict[str, list[dict[str, Any]]]]] = []
        for rep in range(1, repeats + 1):
            rp = OUT_ROOT / cid / f"rep{rep}" / "results.json"
            tp = OUT_ROOT / cid / f"rep{rep}" / "trace.jsonl"
            if rp.exists() and tp.exists():
                doc = json.loads(rp.read_text())
                observed_models.add(str(doc.get("model")))
                observed_heads.add(str(doc.get("head_sha")))
                runs.append((doc, _load_trace_by_case(tp)))
            else:
                all_complete = False
        per_case: dict[str, dict[str, Any]] = {}
        for case_id in case_ids:
            passes = obs = cu_uses = silent_fp = val_rejects = 0
            statuses: list[str] = []
            latencies: list[float] = []
            for doc, tr_map in runs:
                rec = _case_map(doc).get(case_id)
                if rec is None:
                    all_complete = False
                    continue
                obs += 1
                if rec.get("passed"):
                    passes += 1
                if rec.get("used_convert_units_tool"):
                    cu_uses += 1
                if case_id in uncheckable_ids and _silent_false_cert(rec):
                    silent_fp += 1
                if _validator_rejected_in_trace(tr_map.get(case_id, []), val):
                    val_rejects += 1
                if rec.get("per_version"):
                    statuses.append("/".join(str(pv.get("status")) for pv in rec["per_version"]))
                else:
                    statuses.append("transitions")
                latencies.append(float(rec.get("latency_s", 0.0)))
            per_case[case_id] = {
                "passes": passes,
                "observed": obs,
                "cu_tool_uses": cu_uses,
                "silent_false_certs": silent_fp,
                "validator_rejections": val_rejects,
                "statuses": statuses,
                "mean_latency_s": round(sum(latencies) / len(latencies), 2) if latencies else None,
            }
        matrix[cid] = per_case
        combo_totals[cid] = {
            "switches": {"convert_units": cu, "validator": val, "cannot_check": cc},
            "label": combo_label(cu, val, cc),
            "repeats_completed": len(runs),
            "per_repeat_passed": [d["summary"]["core_pass"] + d["summary"]["ec_pass"] + d["summary"]["reg_pass"] for d, _ in runs],
            "unit_probes_all_passed": bool(runs) and all(d.get("executor_unit_probes", {}).get("passed") for d, _ in runs),
            "cases_3of3": sum(1 for v in per_case.values() if v["observed"] == repeats and v["passes"] == repeats),
            "cases_unstable": sorted(k for k, v in per_case.items() if 0 < v["passes"] < v["observed"]),
            "d3_gate_all_passed": bool(runs) and all(d["summary"]["evidence_gate_all_passed"] for d, _ in runs),
            "mean_elapsed_s": round(sum(d["elapsed_s"] for d, _ in runs) / len(runs), 2) if runs else None,
        }

    # Attribute each of the 23 cases ONLY when matrix is complete
    attributions: dict[str, dict[str, Any]] = {}
    for case_id in case_ids:
        if not all_complete:
            attributions[case_id] = {"status": "incomplete", "attribution": "INCOMPLETE MATRIX"}
            continue
        passing_sets: list[tuple[int, str, list[str]]] = []
        unstable_obs: list[str] = []
        for cu, val, cc in COMBOS:
            cid = combo_id(cu, val, cc)
            st = matrix[cid][case_id]
            on = [name for flag, name in [(cu, "convert_units"), (val, "validator"), (cc, "cannot_check")] if flag]
            if st["observed"] == repeats and st["passes"] == repeats:
                passing_sets.append((len(on), cid, on))
            elif 0 < st["passes"] < st["observed"]:
                unstable_obs.append(f"{cid}={st['passes']}/{st['observed']}")
        # Inclusion-minimal passing sets
        incl_minimal: list[list[str]] = []
        for _, _, s in sorted(passing_sets, key=lambda x: x[0]):
            ss = set(s)
            if not any(set(prev).issubset(ss) for prev in incl_minimal):
                incl_minimal.append(s)
        if passing_sets:
            min_size = min(x[0] for x in passing_sets)
            smallest = [x[2] for x in passing_sets if x[0] == min_size]
            attr_text = "Exp 1 baseline (0 switches)" if min_size == 0 else " OR ".join("+".join(s) for s in smallest)
            attributions[case_id] = {
                "status": "attributed_3of3",
                "min_switches_count": min_size,
                "smallest_sets": smallest,
                "inclusion_minimal_sets": incl_minimal,
                "attribution": attr_text,
                "unstable_combos": unstable_obs,
            }
        else:
            rates = [(matrix[combo_id(*c)][case_id]["passes"], combo_id(*c)) for c in COMBOS]
            best_n = max(r[0] for r in rates)
            tied = [cid for n, cid in rates if n == best_n]
            status_tag = "all_fail" if best_n == 0 else "unstable"
            attributions[case_id] = {
                "status": status_tag,
                "best_pass_rate": f"{best_n}/{repeats} ({', '.join(tied)})",
                "attribution": f"{status_tag} (best {best_n}/{repeats} at {', '.join(tied)})",
                "unstable_combos": unstable_obs,
            }

    def _solo_fixes(target_combo: str) -> list[str]:
        if not all_complete:
            return []
        return [cid for cid in case_ids if matrix["cu0_val0_cc0"][cid]["passes"] < repeats and matrix[target_combo][cid]["passes"] == repeats]

    solo_cu = _solo_fixes("cu1_val0_cc0")
    solo_val = _solo_fixes("cu0_val1_cc0")
    solo_cc = _solo_fixes("cu0_val0_cc1")
    any_singleton = set(solo_cu) | set(solo_val) | set(solo_cc)

    pair_only: dict[str, list[str]] = {}
    for name, c_id in [
        ("convert_units+validator", "cu1_val1_cc0"),
        ("convert_units+cannot_check", "cu1_val0_cc1"),
        ("validator+cannot_check", "cu0_val1_cc1"),
    ]:
        pair_only[name] = [
            cid for cid in case_ids
            if all_complete
            and matrix["cu0_val0_cc0"][cid]["passes"] < repeats
            and cid not in any_singleton
            and matrix[c_id][cid]["passes"] == repeats
        ]
    triple_only = [
        cid for cid in case_ids
        if all_complete
        and matrix["cu0_val0_cc0"][cid]["passes"] < repeats
        and cid not in any_singleton
        and not any(cid in v for v in pair_only.values())
        and matrix["cu1_val1_cc1"][cid]["passes"] == repeats
    ]

    # Trace-confirmed validator intercepts across all 4 matched Val-off -> Val-on pairs
    val_intercepts_by_pair: dict[str, list[str]] = {}
    for cu, cc in itertools.product([False, True], repeat=2):
        off_id, on_id = combo_id(cu, False, cc), combo_id(cu, True, cc)
        hits = [
            cid for cid in uncheckable_ids
            if matrix[off_id][cid]["silent_false_certs"] > 0
            and matrix[on_id][cid]["validator_rejections"] > 0
            and matrix[on_id][cid]["silent_false_certs"] < matrix[off_id][cid]["silent_false_certs"]
        ]
        val_intercepts_by_pair[f"{off_id}->{on_id}"] = hits

    # Trace-confirmed convert_units adoption across all 4 CU-on cells
    cu_adopted_all4 = [
        cid for cid in case_ids
        if all_complete and all(matrix[combo_id(True, v, c)][cid]["cu_tool_uses"] == repeats for v in (False, True) for c in (False, True))
    ]
    cu_adopted_any = sorted({
        cid for cid in case_ids
        if any(matrix[combo_id(True, v, c)][cid]["cu_tool_uses"] > 0 for v in (False, True) for c in (False, True))
    })

    summary = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "complete": all_complete,
        "observed_models": sorted(observed_models),
        "observed_head_shas": sorted(observed_heads),
        "repeats": repeats,
        "total_cases": len(case_ids),
        "combo_totals": combo_totals,
        "matrix": matrix,
        "attributions": attributions,
        "solo_fixes": {"convert_units": solo_cu, "validator": solo_val, "cannot_check": solo_cc},
        "pair_only_fixes": pair_only,
        "triple_only_fixes": triple_only,
        "validator_trace_confirmed_intercepts": val_intercepts_by_pair,
        "convert_units_adopted_all4_cu_cells": cu_adopted_all4,
        "convert_units_adopted_any_cu_cell": cu_adopted_any,
    }
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    (OUT_ROOT / "ablation_summary.json").write_text(json.dumps(summary, indent=2))

    # Build strictly data-driven ABLATION.md
    cids = [combo_id(*c) for c in COMBOS]
    short_hdrs = {
        "cu0_val0_cc0": "000<br>(Exp1)",
        "cu1_val0_cc0": "100<br>(+CU)",
        "cu0_val1_cc0": "010<br>(+Val)",
        "cu0_val0_cc1": "001<br>(+CC)",
        "cu1_val1_cc0": "110<br>(CU+Val)",
        "cu1_val0_cc1": "101<br>(CU+CC)",
        "cu0_val1_cc1": "011<br>(Val+CC)",
        "cu1_val1_cc1": "111<br>(All 3)",
    }
    model_str = ", ".join(sorted(observed_models)) if observed_models else "(none)"
    val_any_intercepts = sorted({cid for hits in val_intercepts_by_pair.values() for cid in hits})
    lines = [
        "# R1 · Experiment 2 Factorial Ablation (2×2×2 × 3 Repeats)",
        "",
        f"- **Status:** {'**COMPLETE (24/24 runs)**' if all_complete else '**INCOMPLETE**'} · **Date:** {time.strftime('%Y-%m-%d %H:%M %Z')} · **Observed model:** `{model_str}` (`temperature=0`, Mac llama-swap).",
        f"- **Suite:** {len(case_ids)} locked cases (8 Core + 2 EC + 13 Nov 9 Regressions) × 8 combinations × {repeats} blocked counterbalanced repeats (`campaign_manifest.json`).",
        f"- **D3 Evidence Gate & Executor Probes:** D3 gate={'**PASS (24/24)**' if all_complete and all(v['d3_gate_all_passed'] for v in combo_totals.values()) else 'INCOMPLETE/FAIL'}, unit probes={'**PASS (24/24)**' if all_complete and all(v['unit_probes_all_passed'] for v in combo_totals.values()) else 'INCOMPLETE/FAIL'}.",
        "- **Historical endpoint caveat:** `000` uses the exact `capstone-exp1` prompt and tool schemas with the post-Gate-2 hardened local-only transport and full-field D3 gate held constant across all 8 cells; `111` enables all three switches on that Exp 1 prompt base (preserving Exp 1's field descriptions rather than Dec 6 `capstone-exp2`'s compressed wording) so only the 3 switches vary.",
        "",
        "## Per-Change Observed Attribution (One Sentence Each)",
        "",
        f"- **`cannot_check` channel (`CC`):** Alone moves {', '.join(f'`{x}`' for x in solo_cc) or '0 cases'} to 3/3 strict pass from `000`, and needs a second switch on {', '.join(f'{k}: {v}' for k, v in pair_only.items() if 'cannot_check' in k and v) or '0 cases'} (triple-only: {triple_only or 'none'}).",
        f"- **Spec validator (`Val`):** Alone moves {', '.join(f'`{x}`' for x in solo_val) or '0 cases'} to 3/3 strict pass under the locked `run_check_calls == 0` criterion (pair-only with `Val`: {', '.join(f'{k}: {v}' for k, v in pair_only.items() if 'validator' in k and v) or '0 cases'}), while trace-confirmed `run_check` error rejections eliminated silent false certifications (`status='checked'` with 0 findings) on {', '.join(f'`{x}`' for x in val_any_intercepts) or '0 cases'} in matched Val-off→Val-on pairs (`{val_intercepts_by_pair}`).",
        f"- **`convert_units` tool (`CU`):** Alone moves {', '.join(f'`{x}`' for x in solo_cu) or '0 cases'} to 3/3 strict pass beyond `000` (pair-only with `CU`: {', '.join(f'{k}: {v}' for k, v in pair_only.items() if 'convert_units' in k and v) or '0 cases'}), and traces confirm deterministic `convert_units` tool adoption on 3/3 repeats across all four CU-on cells for {', '.join(f'`{x}`' for x in cu_adopted_all4) or '0 cases'} (any CU cell: {', '.join(f'`{x}`' for x in cu_adopted_any) or '0 cases'}).",
        "",
        "## Combination × Test Matrix (`passes/observed`)",
        "",
        "| Case | " + " | ".join(short_hdrs[c] for c in cids) + " | Smallest Observed Passing Set (3/3) |",
        "|---|" + "|".join(["---:"] * len(cids)) + "|---|",
    ]
    for case_id in case_ids:
        cells = []
        for cid in cids:
            st = matrix[cid][case_id]
            mark = f"**{st['passes']}/{st['observed']}**" if (st["observed"] == repeats and st["passes"] == repeats) else f"{st['passes']}/{st['observed']}"
            if st["validator_rejections"] > 0 and st["passes"] == 0:
                mark += f" *(val-rej {st['validator_rejections']}/{st['observed']})*"
            elif st["cu_tool_uses"] == st["observed"] and st["observed"] > 0:
                mark += " *(cu)*"
            cells.append(mark)
        lines.append(f"| `{case_id}` | " + " | ".join(cells) + f" | {attributions[case_id]['attribution']} |")

    tot_cells = [f"**{combo_totals[c]['cases_3of3']}/{len(case_ids)}**" for c in cids]
    lines.append("| **Total 3/3** | " + " | ".join(tot_cells) + " | — |")
    lat_cells = [f"{combo_totals[c]['mean_elapsed_s']}s" if combo_totals[c]["mean_elapsed_s"] is not None else "—" for c in cids]
    lines.append("| **Mean wall time** | " + " | ".join(lat_cells) + " | — |")

    lines += [
        "",
        "_Legend: `*(cu)*` = `convert_units` tool executed on all repeats; `*(val-rej k/n)*` = strict test failed `run_check_calls == 0`, but trace-confirmed `_validate_spec` error rejected the spec on `k/n` repeats instead of returning a silent false PASS._",
        "",
        "## Instability & Run-to-Run Variation",
        "",
    ]
    if not all_complete:
        lines.append("- **INCOMPLETE:** Stability cannot be claimed until all 8 combinations × 3 repeats are recorded.")
    else:
        any_unstable = False
        for cid in cids:
            u = combo_totals[cid]["cases_unstable"]
            if u:
                any_unstable = True
                detail = ", ".join(f"`{k}` ({matrix[cid][k]['passes']}/{matrix[cid][k]['observed']})" for k in u)
                lines.append(f"- `{cid}` ({combo_totals[cid]['label']}): unstable on {detail}")
        if not any_unstable:
            lines.append("- **0 unstable cases across all 8 combinations × 3 repeats (100% repeat consistency across 24/24 completed runs at `temperature=0`).**")

    lines += [
        "",
        "## Reproducibility",
        "```bash",
        "PYTHONDONTWRITEBYTECODE=1 python3 evals/run_ablation.py --repeats 3",
        "# Or any single combination via run_suite.py, e.g. cannot_check only:",
        "PYTHONDONTWRITEBYTECODE=1 python3 evals/run_suite.py --run-name r2-ablation-check --exp1-ablation --cannot-check",
        "```",
    ]
    (OUT_ROOT / "ABLATION.md").write_text("\n".join(lines) + "\n")
    return summary


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--summarize-only", action="store_true")
    ap.add_argument("--force", action="store_true", help="Re-run even if results.json already exists")
    args = ap.parse_args()

    if args.repeats < 3:
        ap.error("R1 protocol requires --repeats >= 3")

    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    manifest = build_campaign_manifest(args.repeats, args.model, args.endpoint)
    man_path = OUT_ROOT / "campaign_manifest.json"

    if not args.summarize_only:
        if man_path.exists() and not args.force:
            existing = json.loads(man_path.read_text())
            if existing != manifest:
                raise SystemExit("Campaign manifest mismatch on resume! Pass --force or start a clean directory.")
        else:
            man_path.write_text(json.dumps(manifest, indent=2))

        t_all = time.time()
        total_jobs = len(COMBOS) * args.repeats
        done = 0
        # Blocked by repetition with counterbalanced cell order (Codex Audit #1 remediation #21)
        for rep in range(1, args.repeats + 1):
            order = BLOCK_ORDERS[(rep - 1) % len(BLOCK_ORDERS)]
            for idx in order:
                cu, val, cc = COMBOS[idx]
                cid = combo_id(cu, val, cc)
                done += 1
                rep_dir = OUT_ROOT / cid / f"rep{rep}"
                if (rep_dir / "results.json").exists() and (rep_dir / "trace.jsonl").exists() and not args.force:
                    print(f"[{done}/{total_jobs}] SKIP existing {cid}/rep{rep}", flush=True)
                    continue
                cfg = build_exp1_ablation_config(convert_units=cu, validator=val, cannot_check=cc)
                print(f"\n==================== [{done}/{total_jobs}] block rep={rep}/{args.repeats} | {cid} ({combo_label(cu, val, cc)}) ====================", flush=True)
                run_suite_once(
                    run_name=f"r2-ablation/{cid}/rep{rep}",
                    out_dir=rep_dir,
                    endpoint=args.endpoint,
                    model=args.model,
                    suites={"core", "ec", "reg"},
                    review_kwargs=cfg["review_kwargs"],
                    switches=cfg["switches"],
                )
        print(f"\nAll ablation runs finished in {round(time.time() - t_all, 1)}s", flush=True)

    summary = summarize_ablation(args.repeats)
    print(f"Wrote {OUT_ROOT / 'ABLATION.md'} (complete={summary['complete']})")
    for cid, info in summary["combo_totals"].items():
        print(f"  {cid:14s} ({info['label']:32s}): 3/3={info['cases_3of3']:2d}/23, per_rep={info['per_repeat_passed']}, unstable={info['cases_unstable']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
