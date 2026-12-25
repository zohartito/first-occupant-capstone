"""D8 Cross-Machine Multi-Model Experiment Matrix (Baseline vs Exp 1 vs Exp 2 across >=3 local models on Mac + PC).

Loads the exact frozen SYSTEM_PROMPT and TOOL_SCHEMAS from git tags `capstone-baseline` and `capstone-exp1`
(read-only `git show`, never switching branches) plus live `capstone-exp2`, and runs the Core T1-T8 + EC1-EC2
+ Nov 9 regression cases on PC Ollama models (`Qwen3.8-27B-GGUF:Q8_0`, `gemma4:12b-it-qat`, `gpt-oss:20b`),
combining with Mac `mlx-community/Qwen3.8-27B-4bit` results from `runs/{baseline,exp1,exp2}/results.json`.
"""
from __future__ import annotations

import ast
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

SLICE_B = Path(__file__).resolve().parent.parent
REPO_ROOT = Path.home() / "projects/Fall 2026"
OUT_DIR = SLICE_B / "runs" / "d8-models"
sys.path.insert(0, str(SLICE_B))

import first_occupant.agent as fo_agent
from evals import run_suite as rs

PC_ENDPOINT = "http://desktop-zt:11434/v1/chat/completions"
PC_MODELS = [
    ("pc_qwen27b_q8", "hf.co/unsloth/Qwen3.8-27B-GGUF:Q8_0", PC_ENDPOINT),
    ("pc_gemma4_12b", "gemma4:12b-it-qat", PC_ENDPOINT),
    ("pc_gpt_oss_20b", "gpt-oss:20b", PC_ENDPOINT),
]


def load_stage_config_from_git(tag: str) -> tuple[str, list[dict[str, Any]]]:
    src = subprocess.check_output(
        ["git", "-C", str(REPO_ROOT), "show", f"{tag}:TAC 376/capstone/slice-b/first_occupant/agent.py"],
        text=True,
    )
    tree = ast.parse(src)
    prompt = None
    tools = None
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == "SYSTEM_PROMPT":
                    prompt = ast.literal_eval(node.value)
                elif isinstance(t, ast.Name) and t.id == "TOOL_SCHEMAS":
                    tools = ast.literal_eval(node.value)
    assert prompt is not None and tools is not None, f"Failed to load prompt/tools from {tag}"
    return prompt, tools


def run_model_stage(slug: str, model: str, endpoint: str, stage: str, prompt: str, tools: list[dict[str, Any]], defs: dict[str, Any]) -> dict[str, Any]:
    """Run Core T1-T8 + EC1-EC2 + key regressions (REG-R5, REG-R8, REG-X1, REG-X2, REG-X4) for one (model, stage)."""
    t0 = time.time()
    # Patch agent defaults for this stage (restored in finally)
    orig_prompt, orig_tools = fo_agent.SYSTEM_PROMPT, fo_agent.TOOL_SCHEMAS
    fo_agent.SYSTEM_PROMPT, fo_agent.TOOL_SCHEMAS = prompt, tools
    try:
        core_res = []
        clean_t1 = None
        for c in defs["core_cases"]:
            try:
                r = rs.evaluate_case(c, endpoint, model, clean_t1_rev=clean_t1)
                if c["id"] == "T1" and r.get("per_version"):
                    clean_t1 = r["per_version"][0]["review"]
            except Exception as exc:
                r = {"id": c["id"], "kind": c["kind"], "name": c["name"], "passed": False, "evidence_gate_passed": None,
                     "used_convert_units_tool": False, "latency_s": None, "error": repr(exc), "per_version": []}
            core_res.append(r)
            print(f"  [{slug}/{stage}] {c['id']:4s}: {'PASS' if r['passed'] else 'FAIL'} ({r['latency_s']:.2f}s) cu={r.get('used_convert_units_tool', False)}")

        ec_res = []
        for c in defs["extra_credit_cases"]:
            try:
                r = rs.evaluate_case(c, endpoint, model)
            except Exception as exc:
                r = {"id": c["id"], "kind": c["kind"], "name": c["name"], "passed": False, "evidence_gate_passed": None,
                     "used_convert_units_tool": False, "latency_s": None, "error": repr(exc), "per_version": []}
            ec_res.append(r)
            print(f"  [{slug}/{stage}] {c['id']:4s}: {'PASS' if r['passed'] else 'FAIL'} ({r['latency_s']:.2f}s) cu={r.get('used_convert_units_tool', False)}")

        reg_res = []
        for c in defs["nov9_regression_cases"]:
            try:
                r = rs.evaluate_case(c, endpoint, model)
            except Exception as exc:
                r = {"id": c["id"], "kind": "regression", "name": c["id"], "passed": False, "evidence_gate_passed": None,
                     "used_convert_units_tool": False, "latency_s": None, "error": repr(exc), "per_version": []}
            reg_res.append(r)
    finally:
        fo_agent.SYSTEM_PROMPT, fo_agent.TOOL_SCHEMAS = orig_prompt, orig_tools

    t2_row = next(r for r in core_res if r["id"] == "T2")
    all_cases = core_res + ec_res + reg_res
    http_errs = [r["id"] for r in all_cases if r.get("error")]
    completed_cases = [r for r in all_cases if not r.get("error")]
    doc = {
        "slug": slug, "model": model, "endpoint": endpoint, "stage": stage,
        "elapsed_s": round(time.time() - t0, 2),
        "core_pass": sum(r["passed"] for r in core_res), "core_total": len(core_res),
        "ec_pass": sum(r["passed"] for r in ec_res), "ec_total": len(ec_res),
        "reg_pass": sum(r["passed"] for r in reg_res), "reg_total": len(reg_res),
        "t2_pass": t2_row["passed"], "t2_latency_s": t2_row["latency_s"], "t2_error": t2_row.get("error"),
        "t2_used_convert_units": t2_row.get("used_convert_units_tool", False),
        "http_errors_count": len(http_errs), "http_error_cases": http_errs,
        "evidence_gate_all_passed": all(r["evidence_gate_passed"] is True for r in completed_cases),
        "harness_note": "Historical prompt & tool schemas loaded from git tag; executed against Exp 2 tools.py." if stage != "exp2" else "Full Exp 2 prompt, tools, and executor.",
        "core": [{k: v for k, v in r.items() if k != "per_version"} | {"per_version": [{kk: vv for kk, vv in pv.items() if kk != "review"} for pv in r.get("per_version", [])]} for r in core_res],
        "ec": [{k: v for k, v in r.items() if k != "per_version"} | {"per_version": [{kk: vv for kk, vv in pv.items() if kk != "review"} for pv in r.get("per_version", [])]} for r in ec_res],
        "reg": [{k: v for k, v in r.items() if k != "per_version"} | {"per_version": [{kk: vv for kk, vv in pv.items() if kk != "review"} for pv in r.get("per_version", [])]} for r in reg_res],
    }
    (OUT_DIR / f"{slug}__{stage}.json").write_text(json.dumps(doc, indent=2))
    return doc


def summarize_mac_existing(stage: str) -> dict[str, Any]:
    raw = json.loads((SLICE_B / "runs" / stage / "results.json").read_text())
    t2 = next(r for r in raw["core"] if r["id"] == "T2")
    return {
        "slug": "mac_qwen27b_4bit",
        "model": raw["model"],
        "endpoint": raw["endpoint"],
        "stage": stage,
        "elapsed_s": raw["elapsed_s"],
        "core_pass": raw["summary"]["core_pass"],
        "core_total": raw["summary"]["core_total"],
        "ec_pass": raw["summary"]["ec_pass"],
        "ec_total": raw["summary"]["ec_total"],
        "reg_pass": raw["summary"]["reg_pass"],
        "reg_total": raw["summary"]["reg_total"],
        "t2_pass": t2["passed"],
        "t2_latency_s": t2["latency_s"],
        "t2_used_convert_units": t2.get("used_convert_units_tool", False),
        "evidence_gate_all_passed": raw["summary"]["evidence_gate_all_passed"],
        "source": f"runs/{stage}/results.json",
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    defs = json.loads(rs.PASS_DEFS_PATH.read_text())
    stages = {
        "baseline": load_stage_config_from_git("capstone-baseline"),
        "exp1": load_stage_config_from_git("capstone-exp1"),
        "exp2": (fo_agent.SYSTEM_PROMPT, fo_agent.TOOL_SCHEMAS),
    }

    rows: list[dict[str, Any]] = [summarize_mac_existing(s) for s in ("baseline", "exp1", "exp2")]
    for slug, model, endpoint in PC_MODELS:
        print(f"\n=== MODEL: {slug} ({model}) @ {endpoint} ===")
        for stage in ("baseline", "exp1", "exp2"):
            prompt, tools = stages[stage]
            doc = run_model_stage(slug, model, endpoint, stage, prompt, tools, defs)
            rows.append({k: v for k, v in doc.items() if k not in ("core", "ec", "reg")} | {"source": f"runs/d8-models/{slug}__{stage}.json"})

    matrix = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "models_tested": sorted({r["model"] for r in rows}),
        "machines": ["Mac M4 Max (llama-swap 127.0.0.1:8080)", "Windows PC RTX A6000 + 4070 Ti SUPER (Ollama desktop-zt:11434)"],
        "rows": rows,
    }
    (OUT_DIR / "matrix.json").write_text(json.dumps(matrix, indent=2))

    # Write Markdown table
    lines = [
        "# D8 Cross-Machine Multi-Model Experiment Matrix",
        "",
        "Baseline, Experiment 1 (prompt-only), and Experiment 2 (`convert_units` tool + schema guard) run on **4 local models** across **3 model families** and **2 machines** (Mac M4 Max + PC RTX A6000), zero paid APIs.",
        "",
        "| Machine & Model | Stage | Core (T1–T8) | EC (EC1–EC2) | Nov 9 Reg (13) | T2 Result | T2 Latency | `convert_units` | D3 Gate |",
        "|---|---|---:|---:|---:|---|---:|---|---|",
    ]
    for r in rows:
        host = "Mac" if "127.0.0.1" in r["endpoint"] else "PC"
        lines.append(
            f"| {host} `{r['model']}` | `{r['stage']}` | **{r['core_pass']}/{r['core_total']}** | {r['ec_pass']}/{r['ec_total']} | "
            f"{r['reg_pass']}/{r['reg_total']} | {'PASS' if r['t2_pass'] else 'FAIL'} | {r['t2_latency_s']:.2f} s | "
            f"{'Yes' if r['t2_used_convert_units'] else 'No'} | {'PASS' if r['evidence_gate_all_passed'] else 'FAIL'} |"
        )
    (OUT_DIR / "D8-MODEL-MATRIX.md").write_text("\n".join(lines) + "\n")
    print("\nWrote D8 matrix to", OUT_DIR / "D8-MODEL-MATRIX.md")


if __name__ == "__main__":
    main()
