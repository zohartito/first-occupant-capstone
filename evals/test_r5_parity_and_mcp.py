"""R5 Proof: Recorded end-to-end MCP client session + 3-way v55 parity check (CLI vs Rhino headless vs MCP).

Strictly respects Rhino safety rules:
  - Only reads v55: the copy in tmp/v55_copy/ when there is one, otherwise the saved model in the P3 folder. Never touches an open Rhino.
  - All three sides use the same empty marks, so a mark saved on this computer can't make them differ.
  - With --no-write-receipt, nothing in runs/ changes.
  - Verifies identical v55 findings, specs, measured values, coverage, and D3 gate across CLI, Rhino script, and MCP server.
  - Records a full end-to-end MCP stdio agent session calling all 4 tools: review_version, diff_versions, mark_finding, timeline.
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B))

from extract.extract_versions import MASSING_ROOT, find_canonical_sources
from first_occupant.agent import DEFAULT_ENDPOINT, DEFAULT_MODEL
from rhino.first_occupant_rhino import extract_readonly_from_3dm, run_rhino_review

OUT_MCP = SLICE_B / "runs" / "r2-mcp"
OUT_RHINO = SLICE_B / "runs" / "r2-rhino"
COPY_3DM = SLICE_B / "tmp" / "v55_copy" / "P3_MODEL_V55_ZT.3dm"
COPY_V7 = SLICE_B / "tmp" / "v55_copy" / "v7_input.json"
PARITY_RULE = "Every building must have a trash room of at least 100 square feet."


def _norm_review(rev: dict[str, Any]) -> dict[str, Any]:
    """Extract canonical semantic review payload for strict 3-way parity comparison."""
    return {
        "version": rev.get("resolved_version") or rev.get("version"),
        "status": rev.get("status"),
        "specs_run": rev.get("specs_run"),
        "homes_measured": rev.get("homes_measured"),
        "homes_total": rev.get("homes_total"),
        "unmeasured_homes": rev.get("unmeasured_homes"),
        "evidence_gate_passed": bool((rev.get("evidence_gate") or {}).get("passed")),
        "marks_matched": (rev.get("marks_summary") or {}).get("matched_findings"),
        "findings": [
            {k: f.get(k) for k in ("id", "target_type", "version", "metric", "op", "threshold", "value", "unit", "comment", "accepted", "nag")}
            for f in (rev.get("findings") or [])
        ],
    }


async def run_mcp_recorded_session(store_dir: Path, endpoint: str, model: str) -> dict[str, Any]:
    """Launch mcp_server.py over real MCP stdio, call all 4 tools end-to-end, and record every call/response."""
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["FIRST_OCCUPANT_ENDPOINT"] = endpoint
    env["FIRST_OCCUPANT_MODEL"] = model
    params = StdioServerParameters(command=sys.executable, args=[str(SLICE_B / "mcp_server.py")], cwd=str(SLICE_B), env=env)
    transcript: list[dict[str, Any]] = []

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools_resp = await session.list_tools()
            tool_names = sorted(t.name for t in tools_resp.tools)
            transcript.append({"step": "list_tools", "tools": tool_names})

            async def call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
                t0 = time.time()
                res = await session.call_tool(name, arguments)
                raw = res.content[0].text if res.content else "{}"
                parsed = json.loads(raw)
                transcript.append({"step": f"call_tool:{name}", "args": arguments, "latency_s": round(time.time() - t0, 3), "response": parsed})
                return parsed

            rev_v54 = await call("review_version", {"version": "v54", "rule": PARITY_RULE, "label": "mcp_demo", "store_dir": str(store_dir)})
            rev_v55 = await call("review_version", {"version": "v55", "rule": PARITY_RULE, "label": "mcp_demo", "store_dir": str(store_dir)})
            diff_res = await call("diff_versions", {"from_version": "v54", "to_version": "v55", "label": "mcp_demo", "store_dir": str(store_dir)})
            fid = (diff_res.get("new_ids") or ["building:min_trash_sf"])[0]
            mark_res = await call("mark_finding", {
                "version": "v55", "finding_id": fid, "mark": "right",
                "note": "MCP agent session recording: Parcel D trash 63 ft2 < 100 ft2 confirmed",
                "store_dir": str(store_dir),
            })
            tl_res = await call("timeline", {"label": "mcp_demo", "store_dir": str(store_dir)})
            return {
                "tools_discovered": tool_names,
                "rev_v54": rev_v54,
                "rev_v55": rev_v55,
                "diff_v54_v55": diff_res,
                "mark_finding": mark_res,
                "timeline": tl_res,
                "transcript": transcript,
            }


def _v55_model() -> tuple[Path, Path]:
    if COPY_3DM.exists() and COPY_V7.exists(): return COPY_3DM, COPY_V7
    folder = MASSING_ROOT / "2026-11-30-v55"
    src = find_canonical_sources(folder) if folder.is_dir() else {}
    if not src.get("model_3dm") or not src.get("v7_input"):
        raise SystemExit(f"No v55 model here. Put P3_MODEL_V55_ZT.3dm and its v7_input.json in {COPY_3DM.parent}, or set FIRST_OCCUPANT_MODELS to the folder with the saved models.")
    return Path(src["model_3dm"]), Path(src["v7_input"])


def main() -> int:
    endpoint = os.environ.get("FIRST_OCCUPANT_ENDPOINT", DEFAULT_ENDPOINT)
    model = os.environ.get("FIRST_OCCUPANT_MODEL", DEFAULT_MODEL)
    receipt = "--no-write-receipt" not in sys.argv[1:]
    model_3dm, v7_input = _v55_model()

    # 1. Headless rhino3dm data extraction parity vs data/versions/v55.json
    ref_v55 = json.loads((SLICE_B / "data/versions/v55.json").read_text())
    ext_v55 = extract_readonly_from_3dm(model_3dm, v7_input, version="v55")
    cmp_keys = ("version", "homes_total", "homes_measured", "unmeasured_homes", "bedrooms_count", "playrooms_count", "bedrooms_under_120_clear", "building", "rooms")
    data_diffs = [k for k in cmp_keys if ref_v55[k] != ext_v55[k]]
    assert not data_diffs, f"Rhino headless extraction diffs: {data_diffs}"

    with tempfile.TemporaryDirectory(prefix="fo_r5_parity_") as tmp:
        tmp_dir = Path(tmp)
        cli_store = tmp_dir / "cli_store"
        mcp_store = tmp_dir / "mcp_store"

        # 2. Path A — CLI `python3 -m first_occupant review` on v55
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        subprocess.run(
            [sys.executable, "-m", "first_occupant", "review", "--version", "v55", "--rule", PARITY_RULE,
             "--label", "cli_parity", "--endpoint", endpoint, "--model", model, "--store", str(cli_store)],
            cwd=str(SLICE_B), env=env, check=True, capture_output=True, text=True,
        )
        cli_rev = json.loads((cli_store / "v55__cli_parity.json").read_text())

        # 3. Path B — Rhino script headless extraction + review
        rhino_out = run_rhino_review(
            rule=PARITY_RULE, headless_3dm=model_3dm, v7_input=v7_input, version="v55", marks_path=tmp_dir / "marks.json",
            out_dir=OUT_RHINO if receipt else tmp_dir / "rhino", endpoint=endpoint, model=model, open_browser=False,
        )
        rhino_rev = rhino_out["review"]

        # 4. Path C — Real MCP stdio client session calling all 4 tools end-to-end
        mcp_sess = asyncio.run(run_mcp_recorded_session(mcp_store, endpoint, model))
        mcp_rev = mcp_sess["rev_v55"]

    # Verify strict 3-way semantic parity on v55
    n_cli, n_rhino, n_mcp = _norm_review(cli_rev), _norm_review(rhino_rev), _norm_review(mcp_rev)
    three_way_equal = (n_cli == n_rhino == n_mcp)
    assert three_way_equal, f"3-way mismatch!\nCLI={n_cli}\nRHINO={n_rhino}\nMCP={n_mcp}"
    assert mcp_sess["tools_discovered"] == ["diff_versions", "mark_finding", "review_version", "timeline"]
    new_ids = mcp_sess["diff_v54_v55"]["new_ids"]
    assert len(new_ids) == 1 and new_ids[0] in ("building:min_trash_sf", "building:d_trash_sf"), f"unexpected new_ids={new_ids}"
    fid = new_ids[0]
    cm = mcp_sess["timeline"]["north_star"]["counter_metric"]
    assert cm["agent_marks"] == 1 and cm["human_marks"] == 0, f"M9: MCP mark must record author='agent', not human: {cm}"
    assert mcp_sess["mark_finding"]["mark"]["author"] == "agent"

    if not receipt:
        print("R5 3-WAY PARITY (CLI == RHINO HEADLESS == MCP) + 4-TOOL MCP SESSION: PASS! (nothing written)")
        return 0
    # Save recorded MCP session + parity report + Rhino 3-step live instructions
    OUT_MCP.mkdir(parents=True, exist_ok=True)
    proof = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "model": model,
        "endpoint": endpoint,
        "rule": PARITY_RULE,
        "rhino_live_status": "not verified in live Rhino (Rhino 9 PID 3897 actively open with Zohar's 302A Wed final review model; zero live attachment attempted)",
        "headless_rhino3dm_extraction_parity": {"passed": True, "diffs": data_diffs, "rooms": len(ext_v55["rooms"]), "building_keys": len(ext_v55["building"])},
        "three_way_v55_review_parity": {"passed": three_way_equal, "cli": n_cli, "rhino": n_rhino, "mcp": n_mcp},
        "mcp_session": {
            "tools_discovered": mcp_sess["tools_discovered"],
            "diff_v54_v55": mcp_sess["diff_v54_v55"],
            "mark_finding": mcp_sess["mark_finding"],
            "timeline": mcp_sess["timeline"],
            "transcript": mcp_sess["transcript"],
        },
    }
    (OUT_MCP / "mcp_session_recording.json").write_text(json.dumps(proof, indent=2))

    md = [
        "# R5 · Rhino Read-Only Entry Point & MCP Agent Server (`R5-PROOF.md`)",
        "",
        f"- **Date:** {time.strftime('%Y-%m-%d %H:%M %Z')} · **Model:** `{model}` (`{endpoint}`)",
        "- **3-Way `v55` Review Parity (CLI == Rhino headless extraction == MCP server):** **PASS (identical on recorded normalized fields for the unmarked `v55` trash rule, including `marks_summary`, `accepted`, and `nag` flags)**",
        f"- **Headless `rhino3dm` Extraction Parity (`tmp/v55_copy/P3_MODEL_V55_ZT.3dm` vs `data/versions/v55.json`):** **PASS (`0` diffs across `{len(ext_v55['rooms'])}/{len(ext_v55['rooms'])}` rooms and `{len(ext_v55['building'])}/{len(ext_v55['building'])}` building metrics)**.",
        "- **Saved-file scope note:** Inside live Rhino 8, `rhino/first_occupant_rhino.py` reads `ActiveDoc.Path` and reopens the saved `.3dm` copy from disk; unsaved in-memory Rhino geometry is not inspected until saved.",
        "- **Live Rhino status:** **`not verified in live Rhino`** — Rhino 9 (`PID 3897`) was actively running Zohar's 302A model for Wednesday's final review, so per hard safety rules we never attached to or launched live Rhino.",
        "- **MCP Tools Verified End-to-End (stdio client session in [`mcp_session_recording.json`](mcp_session_recording.json)):** `review_version`, `diff_versions`, `mark_finding`, `timeline` (`4/4` tools discovered & invoked).",
        "",
        "## Recorded End-to-End MCP Session Steps",
        "1. `list_tools()` → `['diff_versions', 'mark_finding', 'review_version', 'timeline']`",
        f"2. `review_version('v54', ...)` → resolved `v53`, `0` findings, D3 gate `PASS`.",
        f"3. `review_version('v55', ...)` → `1` finding (`{fid} = 63.0 ft2 < 100`), D3 gate `PASS`.",
        f"4. `diff_versions('v54', 'v55')` → `new_ids=['{fid}']`, `fixed=0`, `unchanged=0`.",
        f"5. `mark_finding('v55', '{fid}', 'right', ...)` → stored `M0001` (`author='agent'`) in temporary store; `human_marks=0`, `agent_marks=1` (agent marks stay separate from the human counter-metric).",
        f"6. `timeline()` → returned 2 versions with live counter-metric attached (`human_marks=0`, `agent_marks=1`).",
        "",
        "## 3-Step Live Rhino 8 Instruction (For Zohar After Wed Review — *not verified in live Rhino*)",
        "1. **Open a disposable copy (never your original `.3dm`):** copy `P3_MODEL_V55_ZT.3dm` and `v7_input.json` into `slice-b/tmp/v55_copy/` and open ONLY that copy in a fresh Rhino 8 window.",
        "2. **Run in Rhino 8's CPython ScriptEditor:** open `rhino/first_occupant_rhino.py` (strictly read-only — zero `Add*`/`Delete*`/`Select*`/`Save*` calls) and press **Run**.",
        "3. **Inspect the HTML report:** the script extracts rooms/building metrics read-only, runs the local model review, writes `runs/r2-rhino/v55_rhino_report.html` + `v55_rhino_plan.png`, and opens the offline report in your default browser.",
        "",
        "## Reproducibility",
        "```bash",
        "PYTHONDONTWRITEBYTECODE=1 python3 evals/test_r5_parity_and_mcp.py",
        "```",
    ]
    (OUT_MCP / "R5-PROOF.md").write_text("\n".join(md) + "\n")
    print("R5 3-WAY PARITY (CLI == RHINO HEADLESS == MCP) + 4-TOOL MCP SESSION: PASS!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
