#!/usr/bin/env bash
# First Occupant (Slice B, Round 3) — Interactive Live Demo Journey (Human CLI + Rhino + MCP Agent + Traces).
# Usage: ./demo-live.sh [--non-interactive] [--write-runs-dir]
# Defaults to a disposable temp output dir so running the demo never dirties git status.
# For the interactive visual UI, run: python3 workbench.py  (http://127.0.0.1:8777)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT"
export PYTHONDONTWRITEBYTECODE=1

# Pin verified pyenv Python when present (falls back cleanly to PATH python3 on fresh machines)
if [[ -n "${FIRST_OCCUPANT_PYTHON:-}" ]]; then
  PY="$FIRST_OCCUPANT_PYTHON"
elif [[ -x "<HOME>/.pyenv/shims/python3" ]]; then
  PY="<HOME>/.pyenv/shims/python3"
else
  PY="$(command -v python3)"
fi

NON_INTERACTIVE=0
WRITE_RUNS_DIR=0
for arg in "$@"; do
  case "$arg" in
    --non-interactive) NON_INTERACTIVE=1 ;;
    --write-runs-dir)  WRITE_RUNS_DIR=1 ;;
  esac
done

ENDPOINT="${FIRST_OCCUPANT_ENDPOINT:-http://127.0.0.1:8080/v1/chat/completions}"
MODEL="${FIRST_OCCUPANT_MODEL:-mlx-community/Qwen3.8-27B-4bit}"
FRESH_STORE="$(mktemp -d "${TMPDIR:-/tmp}/fo_live_demo.XXXXXX")"
if [[ "$WRITE_RUNS_DIR" -eq 1 ]]; then
  OUT_DIR="$ROOT/runs/r2-demo-live"
  trap 'rm -rf "$FRESH_STORE"' EXIT
else
  OUT_DIR="$(mktemp -d "${TMPDIR:-/tmp}/fo_demo_out.XXXXXX")"
  trap 'rm -rf "$FRESH_STORE" "$OUT_DIR"' EXIT
fi
mkdir -p "$OUT_DIR"

pause_step() {
  if [[ "$NON_INTERACTIVE" -eq 0 ]]; then
    echo ""
    read -r -p ">>> Press Enter to continue to: $1 ... " _
  else
    echo ""
    echo ">>> [auto] Next step: $1"
  fi
}

T0=$("$PY" -c 'import time; print(time.time())')
echo "=================================================================="
echo " First Occupant (Slice B, Round 3) — Live Local Demo"
echo " Python:      $PY ($("$PY" --version))"
echo " Endpoint:    $ENDPOINT ($MODEL)"
echo " Temp store:  $FRESH_STORE"
echo " Output dir:  $OUT_DIR"
echo " Visual UI:   $PY workbench.py  (http://127.0.0.1:8777)"
echo "=================================================================="

pause_step "1/5 · Human CLI: v29 -> v30 bedroom fix (9/9 verified in-place) & persistent diff"
BED_RULE="Every bedroom must have at least 120 square feet of clear floor area."
T_S1=$("$PY" -c 'import time; print(time.time())')
"$PY" -m first_occupant review --version v29 --rule "$BED_RULE" --label bedroom --endpoint "$ENDPOINT" --model "$MODEL" --store "$FRESH_STORE" --out-dir "$OUT_DIR"
"$PY" -m first_occupant review --version v30 --rule "$BED_RULE" --label bedroom --endpoint "$ENDPOINT" --model "$MODEL" --store "$FRESH_STORE" --out-dir "$OUT_DIR"
"$PY" -m first_occupant diff --from v29 --to v30 --label bedroom --store "$FRESH_STORE" --out "$OUT_DIR/diff_v29_to_v30.json"
S1_ELAPSED=$("$PY" -c "import time; print(round(time.time() - $T_S1, 2))")
echo "Step 1 elapsed: ${S1_ELAPSED}s"

pause_step "2/5 · Human CLI: v54 (=v53) -> v55 trash catch (63 ft2) + R6 mark + live counter-metric"
TRASH_RULE="Every building must have a trash room of at least 100 square feet."
T_S2=$("$PY" -c 'import time; print(time.time())')
"$PY" -m first_occupant review --version v54 --rule "$TRASH_RULE" --label trash --endpoint "$ENDPOINT" --model "$MODEL" --store "$FRESH_STORE"
"$PY" -m first_occupant review --version v55 --rule "$TRASH_RULE" --label trash --endpoint "$ENDPOINT" --model "$MODEL" --store "$FRESH_STORE"
"$PY" -m first_occupant diff --from v54 --to v55 --label trash --store "$FRESH_STORE" --out "$OUT_DIR/diff_v54_to_v55.json"
"$PY" -m first_occupant mark --version v55 --finding building:min_trash_sf --as right --note "Live demo mark: Parcel D 63 ft2 confirmed" --store "$FRESH_STORE" --regressions "$FRESH_STORE/user_regressions.json"
"$PY" -m first_occupant timeline --label trash --store "$FRESH_STORE" --out-json "$OUT_DIR/timeline_trash.json"
S2_ELAPSED=$("$PY" -c "import time; print(round(time.time() - $T_S2, 2))")
echo "Step 2 elapsed: ${S2_ELAPSED}s"

pause_step "3/5 · Human in Rhino (read-only copy) & R4 Route Measurer (1.66% max diff)"
T_S3=$("$PY" -c 'import time; print(time.time())')
"$PY" -c 'import json; from routes import load_route_data, summarize_v55_routes; s = summarize_v55_routes(load_route_data()); s.pop("home_egress"); s.pop("home_lift"); print(json.dumps(s, indent=2))'
if [[ -f "$ROOT/tmp/v55_copy/P3_MODEL_V55_ZT.3dm" && -f "$ROOT/tmp/v55_copy/v7_input.json" ]]; then
  "$PY" rhino/first_occupant_rhino.py --headless-3dm "$ROOT/tmp/v55_copy/P3_MODEL_V55_ZT.3dm" --v7-input "$ROOT/tmp/v55_copy/v7_input.json" --rule "$TRASH_RULE" --out-dir "$OUT_DIR/rhino" --store "$FRESH_STORE" --endpoint "$ENDPOINT" --model "$MODEL" --no-browser
else
  echo "(Note: tmp/v55_copy/*.3dm not present — showing archived Rhino read-only proof: runs/r2-rhino/v55_rhino_report.html)"
fi
S3_ELAPSED=$("$PY" -c "import time; print(round(time.time() - $T_S3, 2))")
echo "Step 3 elapsed: ${S3_ELAPSED}s"

pause_step "4/5 · AI Agent via OWASP-hardened MCP stdio server (4/4 tools, server-forced author='agent')"
T_S4=$("$PY" -c 'import time; print(time.time())')
"$PY" - "$FRESH_STORE" "$ENDPOINT" "$MODEL" "$OUT_DIR/mcp_live_receipt.json" <<'PY'
import asyncio, json, os, sys
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

store_dir, endpoint, model, out_file = Path(sys.argv[1]) / "mcp", sys.argv[2], sys.argv[3], Path(sys.argv[4])
rule = "Every building must have a trash room of at least 100 square feet."

async def run():
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", FIRST_OCCUPANT_ENDPOINT=endpoint, FIRST_OCCUPANT_MODEL=model)
    params = StdioServerParameters(command=sys.executable, args=["mcp_server.py"], env=env)
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = sorted(t.name for t in (await s.list_tools()).tools)
            r54 = json.loads((await s.call_tool("review_version", {"version": "v54", "rule": rule, "label": "mcp", "store_dir": str(store_dir)})).content[0].text)
            r55 = json.loads((await s.call_tool("review_version", {"version": "v55", "rule": rule, "label": "mcp", "store_dir": str(store_dir)})).content[0].text)
            df = json.loads((await s.call_tool("diff_versions", {"from_version": "v54", "to_version": "v55", "label": "mcp", "store_dir": str(store_dir)})).content[0].text)
            fid = (df.get("new_ids") or ["building:min_trash_sf"])[0]
            mk = json.loads((await s.call_tool("mark_finding", {"version": "v55", "finding_id": fid, "mark": "right", "note": "Live MCP agent mark", "store_dir": str(store_dir)})).content[0].text)
            tl = json.loads((await s.call_tool("timeline", {"label": "mcp", "store_dir": str(store_dir)})).content[0].text)
            summary = {"tools": tools, "v54_findings": r54["findings_count"], "v55_findings": r55["findings_count"], "diff_new": df["new_ids"], "mark_author": mk["mark"]["author"], "counter_metric": tl["north_star"]["counter_metric"]}
            out_file.write_text(json.dumps(summary, indent=2))
            print(json.dumps(summary, indent=2))

asyncio.run(run())
PY
S4_ELAPSED=$("$PY" -c "import time; print(round(time.time() - $T_S4, 2))")
echo "Step 4 elapsed: ${S4_ELAPSED}s"

pause_step "5/5 · Readable Traces with Nested Spans (R8+R3) & Read-Only Master Verification"
T_S5=$("$PY" -c 'import time; print(time.time())')
"$PY" -m first_occupant trace runs/r3-post-fix-regcheck --case T2
"$PY" -m first_occupant trace runs/r3-adversarial --case D01 || "$PY" -m first_occupant trace runs/r2-heldout --case H27
S5_ELAPSED=$("$PY" -c "import time; print(round(time.time() - $T_S5, 2))")

TOTAL=$("$PY" -c "import time; print(round(time.time() - $T0, 2))")
echo ""
echo "=================================================================="
echo " LIVE DEMO COMPLETE in ${TOTAL}s (S1=${S1_ELAPSED}s S2=${S2_ELAPSED}s S3=${S3_ELAPSED}s S4=${S4_ELAPSED}s S5=${S5_ELAPSED}s)"
echo " Open Glass Box Workbench: $PY workbench.py -> http://127.0.0.1:8777"
echo "=================================================================="
