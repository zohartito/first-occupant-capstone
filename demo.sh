#!/usr/bin/env bash
# First Occupant (Slice B) — End-to-end offline demo from a fresh temporary store (< 5 minutes, zero paid APIs).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT"
export PYTHONDONTWRITEBYTECODE=1
ENDPOINT="${FIRST_OCCUPANT_ENDPOINT:-http://127.0.0.1:8080/v1/chat/completions}"
MODEL="${FIRST_OCCUPANT_MODEL:-mlx-community/Qwen3.8-27B-4bit}"
DEMO_OUT="$ROOT/runs/demo"
FRESH_STORE="$(mktemp -d "${TMPDIR:-/tmp}/first_occupant_demo.XXXXXX")"
trap 'rm -rf "$FRESH_STORE"' EXIT
mkdir -p "$DEMO_OUT/store"
rm -f "$DEMO_OUT"/store/*.json

T0=$(python3 -c 'import time; print(time.time())')
echo "=== First Occupant (Slice B) Offline Demo ==="
echo "Endpoint:    $ENDPOINT ($MODEL)"
echo "Fresh store: $FRESH_STORE"
echo "Output dir:  $DEMO_OUT"

RULE="Every bedroom must have at least 120 square feet of clear floor area."
TRASH_RULE="Every building must have a trash room of at least 100 square feet."

echo ""
echo "[1/5] Reviewing v29 (known 10 failing micro bedrooms)..."
python3 -m first_occupant review --version v29 --rule "$RULE" --label bedroom --endpoint "$ENDPOINT" --model "$MODEL" --store "$FRESH_STORE" --out-dir "$DEMO_OUT"

echo ""
echo "[2/5] Reviewing v30 (9 fixed, 1 remaining) and v31 (0 remaining)..."
python3 -m first_occupant review --version v30 --rule "$RULE" --label bedroom --endpoint "$ENDPOINT" --model "$MODEL" --store "$FRESH_STORE" --out-dir "$DEMO_OUT"
python3 -m first_occupant review --version v31 --rule "$RULE" --label bedroom --endpoint "$ENDPOINT" --model "$MODEL" --store "$FRESH_STORE" --out-dir "$DEMO_OUT"

echo ""
echo "[3/5] Diffing v29 -> v30 and v30 -> v31 from fresh persistent store..."
python3 -m first_occupant diff --from v29 --to v30 --label bedroom --store "$FRESH_STORE" --out "$DEMO_OUT/diff_v29_to_v30.json"
python3 -m first_occupant diff --from v30 --to v31 --label bedroom --store "$FRESH_STORE" --out "$DEMO_OUT/diff_v30_to_v31.json"

echo ""
echo "[4/5] Reviewing v54 (aliased to v53) -> v55 on building trash room rule..."
python3 -m first_occupant review --version v54 --rule "$TRASH_RULE" --label trash --endpoint "$ENDPOINT" --model "$MODEL" --store "$FRESH_STORE" --out-dir "$DEMO_OUT"
python3 -m first_occupant review --version v55 --rule "$TRASH_RULE" --label trash --endpoint "$ENDPOINT" --model "$MODEL" --store "$FRESH_STORE" --out-dir "$DEMO_OUT"
python3 -m first_occupant diff --from v54 --to v55 --label trash --store "$FRESH_STORE" --out "$DEMO_OUT/diff_v54_to_v55.json"

echo ""
echo "[5/5] Generating timeline + offline HTML and archiving demo traces..."
python3 -m first_occupant timeline --label bedroom --store "$FRESH_STORE" --out-json "$DEMO_OUT/timeline.json" --out-html "$DEMO_OUT/timeline.html"
cp "$FRESH_STORE"/*.json "$DEMO_OUT/store/"

ELAPSED=$(python3 -c "import time; print(round(time.time() - $T0, 2))")
python3 - <<PY
import json, time
from pathlib import Path
Path("$DEMO_OUT/demo_receipt.json").write_text(json.dumps({
    "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    "elapsed_s": $ELAPSED,
    "under_5_min": $ELAPSED < 300.0,
    "offline_local_only": True,
    "artifacts": [
        "runs/demo/v29_report.md",
        "runs/demo/v29_plan.png",
        "runs/demo/v30_plan.png",
        "runs/demo/v31_plan.png",
        "runs/demo/diff_v29_to_v30.json",
        "runs/demo/diff_v30_to_v31.json",
        "runs/demo/diff_v54_to_v55.json",
        "runs/demo/timeline.html"
    ]
}, indent=2))
PY
echo ""
echo "=== DEMO COMPLETE in ${ELAPSED}s (limit: 300s) ==="
