# R5 · Rhino Read-Only Entry Point & MCP Agent Server (`R5-PROOF.md`)

- **Date:** 2026-12-08 18:31 PST · **Model:** `mlx-community/Qwen3.8-27B-4bit` (`http://127.0.0.1:8080/v1/chat/completions`)
- **3-Way `v55` Review Parity (CLI == Rhino headless extraction == MCP server):** **PASS (identical on recorded normalized fields for the unmarked `v55` trash rule, including `marks_summary`, `accepted`, and `nag` flags)**
- **Headless `rhino3dm` Extraction Parity (`tmp/v55_copy/P3_MODEL_V55_ZT.3dm` vs `data/versions/v55.json`):** **PASS (`0` diffs across `68/68` rooms and `36/36` building metrics)**.
- **Saved-file scope note:** Inside live Rhino 8, `rhino/first_occupant_rhino.py` reads `ActiveDoc.Path` and reopens the saved `.3dm` copy from disk; unsaved in-memory Rhino geometry is not inspected until saved.
- **Live Rhino status:** **`not verified in live Rhino`** — Rhino 9 (`PID 3897`) was actively running Zohar's 302A model for Wednesday's final review, so per hard safety rules we never attached to or launched live Rhino.
- **MCP Tools Verified End-to-End (stdio client session in [`mcp_session_recording.json`](mcp_session_recording.json)):** `review_version`, `diff_versions`, `mark_finding`, `timeline` (`4/4` tools discovered & invoked).

## Recorded End-to-End MCP Session Steps
1. `list_tools()` → `['diff_versions', 'mark_finding', 'review_version', 'timeline']`
2. `review_version('v54', ...)` → resolved `v53`, `0` findings, D3 gate `PASS`.
3. `review_version('v55', ...)` → `1` finding (`building:min_trash_sf = 63.0 ft2 < 100`), D3 gate `PASS`.
4. `diff_versions('v54', 'v55')` → `new_ids=['building:min_trash_sf']`, `fixed=0`, `unchanged=0`.
5. `mark_finding('v55', 'building:min_trash_sf', 'right', ...)` → stored `M0001` (`author='agent'`) in temporary store; `human_marks=0`, `agent_marks=1` (agent marks stay separate from the human counter-metric).
6. `timeline()` → returned 2 versions with live counter-metric attached (`human_marks=0`, `agent_marks=1`).

## 3-Step Live Rhino 8 Instruction (For Zohar After Wed Review — *not verified in live Rhino*)
1. **Open a disposable copy (never your original `.3dm`):** copy `P3_MODEL_V55_ZT.3dm` and `v7_input.json` into `slice-b/tmp/v55_copy/` and open ONLY that copy in a fresh Rhino 8 window.
2. **Run in Rhino 8's CPython ScriptEditor:** open `rhino/first_occupant_rhino.py` (175 lines, strictly read-only — zero `Add*`/`Delete*`/`Select*`/`Save*` calls) and press **Run**.
3. **Inspect the HTML report:** the script extracts rooms/building metrics read-only, runs the local model review, writes `runs/r2-rhino/v55_rhino_report.html` + `v55_rhino_plan.png`, and opens the offline report in your default browser.

## Reproducibility
```bash
PYTHONDONTWRITEBYTECODE=1 python3 evals/test_r5_parity_and_mcp.py
```
