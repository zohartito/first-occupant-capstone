"""Bonus Cross-Model Comparison: Mac Ollama Qwen4-35B-A3B:q8 (Unsloth Dynamic UD-Q8_K_XL + SSD Engram)
vs primary Mac Qwen3.8-27B-4bit across:
  1. Locked Round-1 Suite (23 cases) on post-fix harness
  2. Held-Out Batch 1 (30 cases) on EXACT frozen Round-1 prompt/tools (apples-to-apples vs 26/30!)
  3. Held-Out Batch 2 (10 unseen cases) on post-fix harness (apples-to-apples vs 9/10!)

Writes ONLY to runs/r2-qwen4-bonus/ (never touches Round-1 or Batch-1/Batch-2 primary results).
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B))

from evals.run_heldout import score_heldout_branch
from evals.run_suite import used_convert_units_tool
from first_occupant.agent import review_rule
from first_occupant.store import load_version_data

ENDPOINT = "http://127.0.0.1:11434/v1/chat/completions"
MODEL = "jetelain/Qwen4-35B-A3B:q8"
OUT_DIR = SLICE_B / "runs" / "r2-qwen4-bonus"


def unload_llama_swap_8080() -> None:
    """Unload Qwen3.8-27B-4bit from :8080 so unified memory stays well clear alongside Rhino 9."""
    try:
        with urllib.request.urlopen("http://127.0.0.1:8080/unload", timeout=10) as r:
            print("Unloaded :8080 llama-swap:", r.status, flush=True)
    except Exception as exc:
        print("Note on :8080 unload:", exc, flush=True)
    time.sleep(3)


def stop_ollama_qwen4() -> None:
    try:
        subprocess.run(["ollama", "stop", MODEL], env={"OLLAMA_HOST": "http://127.0.0.1:11434", "PATH": "/opt/homebrew/bin:/usr/bin:/bin"}, check=False, capture_output=True, timeout=15)
    except Exception:
        pass


def load_frozen_r1_prompt_and_tools() -> tuple[str, list[dict[str, Any]]]:
    """Read exact SYSTEM_PROMPT & TOOL_SCHEMAS from tag capstone-r2-heldout-run for apples-to-apples Batch 1."""
    src = subprocess.check_output(
        ["git", "-C", str(SLICE_B), "show", "capstone-r2-heldout-run:TAC 376/capstone/slice-b/first_occupant/agent.py"],
        text=True,
    )
    ns: dict[str, Any] = {}
    # Extract only SYSTEM_PROMPT and TOOL_SCHEMAS assignments safely via AST
    import ast
    tree = ast.parse(src)
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id in ("SYSTEM_PROMPT", "TOOL_SCHEMAS"):
                    ns[tgt.id] = ast.literal_eval(node.value)
    return ns["SYSTEM_PROMPT"], ns["TOOL_SCHEMAS"]


def run_heldout_set(
    defs_path: Path,
    *,
    tag_name: str,
    system_prompt: str | None = None,
    tools: list[dict[str, Any]] | None = None,
    trace_out: list[str],
) -> dict[str, Any]:
    defs = json.loads(defs_path.read_text())
    rows, by_cat = [], {}
    t0 = time.time()
    for c in defs["cases"]:
        per_ver, all_pass, all_gate, lat, used_cu = [], True, True, 0.0, False
        for ver in c["versions"]:
            vdata = load_version_data(ver)
            rev = review_rule(
                c["input"], vdata, endpoint=ENDPOINT, model=MODEL,
                system_prompt=system_prompt, tools=tools,
            )
            lat += rev["latency_s"]
            all_gate = all_gate and bool(rev["evidence_gate"]["passed"])
            used_cu = used_cu or used_convert_units_tool(rev)
            if "mutually_exclusive_pass_branches" in c:
                passed_v, notes = False, []
                for br in c["mutually_exclusive_pass_branches"]:
                    ok, rs = score_heldout_branch(rev, ver, br)
                    if ok:
                        passed_v, notes = True, [f"matched {br['branch_id']}: {'; '.join(rs)}"]
                        break
                    notes.append(f"{br['branch_id']} failed: {'; '.join(rs)}")
                reasons = notes
            else:
                passed_v, reasons = score_heldout_branch(rev, ver, c["expected_branch"])
            if not passed_v:
                all_pass = False
            trace_out.append(json.dumps({
                "group": f"qwen4_bonus_{tag_name}", "category": c["category"],
                "case_id": c["id"], "version": ver, "passed": passed_v, "review": rev,
            }))
            per_ver.append({
                "version": ver, "passed": passed_v, "reasons": reasons,
                "status": rev["status"], "specs_run": rev["specs_run"],
                "findings_count": len(rev["findings"]), "latency_s": rev["latency_s"],
                "evidence_gate": rev["evidence_gate"],
            })
        by_cat.setdefault(c["category"], []).append(all_pass)
        first_r = next((pv["reasons"][0] for pv in per_ver if not pv["passed"]), per_ver[0]["reasons"][0])
        print(f"  [{tag_name}] [{'PASS' if all_pass else 'FAIL'}] {c['id']:4s} ({lat:5.2f}s) | cu={used_cu} | {first_r}", flush=True)
        rows.append({"id": c["id"], "category": c["category"], "passed": all_pass, "latency_s": round(lat, 3),
                     "used_convert_units_tool": used_cu, "evidence_gate_passed": all_gate, "per_version": per_ver})
    passed_n = sum(r["passed"] for r in rows)
    return {
        "passed": passed_n, "total": len(rows),
        "pass_rate_pct": round(100.0 * passed_n / len(rows), 1),
        "by_category": {k: {"passed": sum(v), "total": len(v)} for k, v in by_cat.items()},
        "evidence_gate_all_passed": all(r["evidence_gate_passed"] for r in rows),
        "elapsed_s": round(time.time() - t0, 2),
        "failed_ids": [r["id"] for r in rows if not r["passed"]],
        "cases": rows,
    }


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    unload_llama_swap_8080()

    # Warm-up probe on Qwen4-35B-A3B:q8
    print(f"Warming up {MODEL} on {ENDPOINT}...", flush=True)
    t_warm = time.time()
    v29 = load_version_data("v29")
    warm_rev = review_rule("Every bedroom must have at least 120 square feet of clear floor area.", v29, endpoint=ENDPOINT, model=MODEL)
    warm_s = round(time.time() - t_warm, 2)
    print(f"Warmup complete in {warm_s}s: status={warm_rev['status']}, findings={len(warm_rev['findings'])}, D3={warm_rev['evidence_gate']['passed']}", flush=True)

    trace_lines: list[str] = []

    # 1. Locked Round-1 Suite (23 cases) on post-fix harness via evals/run_suite.py
    print("\n=== 1/3: Qwen4-35B-A3B:q8 on Round-1 Suite (23 cases, post-fix harness) ===", flush=True)
    t1 = time.time()
    subprocess.run(
        [sys.executable, str(SLICE_B / "evals/run_suite.py"), "--run-name", "r2-qwen4-bonus/r1_suite",
         "--endpoint", ENDPOINT, "--model", MODEL],
        cwd=str(SLICE_B), check=True,
    )
    r1_doc = json.loads((OUT_DIR / "r1_suite" / "results.json").read_text())
    r1_core, r1_ec, r1_reg = r1_doc["core"], r1_doc["ec"], r1_doc["reg"]
    r1_all = r1_core + r1_ec + r1_reg
    r1_sum = {
        "core_pass": sum(r["passed"] for r in r1_core), "core_total": len(r1_core),
        "ec_pass": sum(r["passed"] for r in r1_ec), "ec_total": len(r1_ec),
        "reg_pass": sum(r["passed"] for r in r1_reg), "reg_total": len(r1_reg),
        "total_pass": sum(r["passed"] for r in r1_all), "total": len(r1_all),
        "t2_latency_s": next((r["latency_s"] for r in r1_core if r["id"] == "T2"), None),
        "t2_passed": next((r["passed"] for r in r1_core if r["id"] == "T2"), False),
        "t2_cu": next((r["used_convert_units_tool"] for r in r1_core if r["id"] == "T2"), False),
        "evidence_gate_all_passed": bool(r1_doc["summary"].get("evidence_gate_all_passed")),
        "failed_ids": [r["id"] for r in r1_all if not r["passed"]],
        "elapsed_s": round(time.time() - t1, 2),
    }

    # 2. Held-Out Batch 1 (30 cases) on EXACT frozen Round-1 prompt/tools
    print("\n=== 2/3: Qwen4-35B-A3B:q8 on Held-Out Batch 1 (30 cases, frozen Round-1 prompt) ===", flush=True)
    frozen_prompt, frozen_tools = load_frozen_r1_prompt_and_tools()
    b1_sum = run_heldout_set(
        SLICE_B / "evals/heldout_pass_definitions.json",
        tag_name="batch1_frozen", system_prompt=frozen_prompt, tools=frozen_tools, trace_out=trace_lines,
    )

    # 3. Held-Out Batch 2 (10 unseen cases) on post-fix harness
    print("\n=== 3/3: Qwen4-35B-A3B:q8 on Held-Out Batch 2 (10 unseen cases, post-fix harness) ===", flush=True)
    b2_sum = run_heldout_set(
        SLICE_B / "evals/heldout_batch2_pass_definitions.json",
        tag_name="batch2_postfix", trace_out=trace_lines,
    )

    (OUT_DIR / "trace.jsonl").write_text("\n".join(trace_lines) + "\n")
    summary = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "model": MODEL,
        "endpoint": ENDPOINT,
        "hardware": "MacBook Pro M4 Max (64 GB unified RAM; Unsloth UD-Q8_K_XL 40.5 GB core + 21.8 GB SSD-mmap Engram via Ollama 0.40.21)",
        "warmup_cold_load_s": warm_s,
        "round1_suite_postfix": r1_sum,
        "heldout_batch1_frozen_r1_prompt": b1_sum,
        "heldout_batch2_postfix": b2_sum,
    }
    (OUT_DIR / "qwen4_bonus_summary.json").write_text(json.dumps(summary, indent=2))

    # Load Qwen3.8-27B-4bit baselines for clean side-by-side table
    b1_38 = json.loads((SLICE_B / "runs/r2-heldout/results.json").read_text())["summary"]
    b2_38 = json.loads((SLICE_B / "runs/r2-heldout-batch2/results.json").read_text())["summary"]

    md = [
        "# Bonus Cross-Model Comparison · Smarter Model (`Qwen4-35B-A3B:q8`) vs. Better Harness (`Qwen3.8-27B-4bit`)",
        "",
        f"- **Date:** {summary['timestamp']} · **Hardware:** MacBook Pro M4 Max (`64 GB` unified RAM, zero paid APIs)",
        f"- **New Model Tested:** `{MODEL}` (`Unsloth Dynamic v3.1 UD-Q8_K_XL`, `~40.5 GB` core + `21.8 GB` SSD-mapped Engram via Mac Ollama `v0.40.21`; cold load `{warm_s} s`)",
        "- **Why this is a bonus comparison (not replacing primary R1/R2):** R1 ablation and R2 Batch 1/2 stay on `mlx-community/Qwen3.8-27B-4bit` for apples-to-apples continuity with Dec 6. Running `Qwen4-35B-A3B:q8` on the exact same frozen prompts isolates **model upgrade vs. harness engineering**.",
        "",
        "## Side-by-Side Comparison (Mac Local Models)",
        "",
        "| Benchmark | `Qwen3.8-27B-4bit` (Primary, `:8080` MLX) | `Qwen4-35B-A3B:q8` (Bonus, `:11434` Ollama Q8) | Takeaway |",
        "|---|---|---|---|",
        f"| **Round-1 Suite (23 cases, post-fix harness)** | **23/23 (100%)** (`T2` `8.27s`, `cu=Yes`) | **{r1_sum['total_pass']}/23** (Core {r1_sum['core_pass']}/8, EC {r1_sum['ec_pass']}/2, Reg {r1_sum['reg_pass']}/13; `T2` `{r1_sum['t2_latency_s']}s`, `cu={r1_sum['t2_cu']}`) | Failed IDs: `{r1_sum['failed_ids']}` |",
        f"| **Held-Out Batch 1 (30 cases, FROZEN R1 prompt)** | **{b1_38['passed']}/30 ({b1_38['pass_rate_pct']}%)** (failed `H06, H17, H26, H27`) | **{b1_sum['passed']}/30 ({b1_sum['pass_rate_pct']}%)** (failed `{', '.join(b1_sum['failed_ids']) or 'none'}`) | Tests whether a stronger Q8 model overcomes frozen harness defects (`H06/H26` hidden fields, `H17` polarity, `H27` contradiction) |",
        f"| **Held-Out Batch 2 (10 unseen cases, post-fix harness)** | **{b2_38['passed']}/10 ({b2_38['pass_rate_pct']}%)** (failed `B04`) | **{b2_sum['passed']}/10 ({b2_sum['pass_rate_pct']}%)** (failed `{', '.join(b2_sum['failed_ids']) or 'none'}`) | Tests whether a stronger Q8 model + post-fix harness clears remaining polarity traps (`B04`) |",
        f"| **D3 Evidence Gate (0 unmeasured)** | **100% PASS** | **{'100% PASS' if (r1_sum['evidence_gate_all_passed'] and b1_sum['evidence_gate_all_passed'] and b2_sum['evidence_gate_all_passed']) else 'FAIL'}** | Deterministic code boundary holds identically across both model families |",
        "",
        "## Reproducibility",
        "```bash",
        "PYTHONDONTWRITEBYTECODE=1 python3 evals/run_qwen4_bonus.py",
        "```",
    ]
    (OUT_DIR / "QWEN4-BONUS.md").write_text("\n".join(md) + "\n")
    stop_ollama_qwen4()
    print(f"\nQWEN4 BONUS DONE! R1={r1_sum['total_pass']}/23 | B1={b1_sum['passed']}/30 | B2={b2_sum['passed']}/10")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
