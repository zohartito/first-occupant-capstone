"""D6 Deep Run Investigation: reproduce Nov 9 '11 m2 clear' refusal on today's stack + annotate full traces."""
from __future__ import annotations

import json
import time
import urllib.request
from pathlib import Path

SLICE_B = Path(__file__).resolve().parent.parent
OUT_DIR = SLICE_B / "runs" / "d6-investigation"
ENDPOINT = "http://127.0.0.1:8080/v1/chat/completions"
MODEL = "mlx-community/Qwen3.8-27B-4bit"

# Verbatim SYSTEM prompt from feasibility-2026-11-09/test-B/harness.py lines 18-34
NOV9_SYSTEM = """You convert an architecture design rule written in plain language into a JSON check spec that a program runs over a housing model.

The data has, per home, a list of bedrooms and at most one playroom. For each room these fields exist and nothing else:
- nominal_sf: room area to wall centerlines (sq ft)
- clear_sf: floor area inside the finished wall faces (sq ft)
- free_sf: clear area minus fixed furniture such as wardrobes (sq ft)
- min_clear_side_ft: the shorter side of the clear rectangle (ft)
- max_clear_side_ft: the longer side of the clear rectangle (ft)
- queen_fits: true/false, a queen bed (5 x 6.67 ft) plus 2 ft aisle fits
- two_singles_fits: true/false, two single beds (3.17 x 6.25 ft each) plus aisle fit

Output exactly one JSON object and nothing else, in one of these forms:
1. A simple check: {"applies_to": "bedroom" or "playroom", "metric": <field>, "op": ">=" | ">" | "<=" | "<" | "==", "value": <number or true/false>}
2. A combined check: {"applies_to": ..., "any_of": [<check without applies_to>, ...]} or {"applies_to": ..., "all_of": [...]}
3. {"cannot_check": "<reason>"} when the rule needs information the fields above do not contain.
4. {"needs_clarification": "<one question>"} when the rule is too vague to turn into a number or condition.
Do not invent fields or thresholds."""

RULE_X2 = "Bedrooms must have at least 11 m2 of clear floor area."


def call_raw(body: dict) -> dict:
    req = urllib.request.Request(ENDPOINT, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=180) as resp:
        payload = json.loads(resp.read())
    lat = round(time.time() - t0, 3)
    return {"latency_s": lat, "request": body, "response": payload}


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # Probe A: Exact Nov 9 harness.py request (no tools, /no_think, enable_thinking=False)
    probe_a = call_raw({
        "model": MODEL,
        "max_tokens": 500,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": NOV9_SYSTEM},
            {"role": "user", "content": f"Rule: {RULE_X2} /no_think"},
        ],
        "chat_template_kwargs": {"enable_thinking": False},
    })
    print("[Probe A - Exact Nov 9 replay]:", probe_a["latency_s"], "s ->", probe_a["response"]["choices"][0]["message"].get("content"))

    # Probe B: Same Nov 9 prompt WITH thinking enabled (inspects chain-of-thought reasoning & latency)
    probe_b = call_raw({
        "model": MODEL,
        "max_tokens": 1800,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": NOV9_SYSTEM},
            {"role": "user", "content": f"Rule: {RULE_X2}"},
        ],
        "chat_template_kwargs": {"enable_thinking": True},
    })
    mb = probe_b["response"]["choices"][0]["message"]
    print("[Probe B - Nov 9 with thinking]:", probe_b["latency_s"], "s -> content:", mb.get("content"), "| reasoning_len:", len(mb.get("reasoning") or mb.get("reasoning_content") or ""))

    # Probe C: Load baseline Slice B trace for T2 from runs/baseline/trace.jsonl
    baseline_t2 = None
    for line in (SLICE_B / "runs/baseline/trace.jsonl").read_text().splitlines():
        rec = json.loads(line)
        if rec["case_id"] == "T2" and rec["group"] == "core":
            baseline_t2 = rec
            break

    # Load historical Nov 9 X2 record for side-by-side comparison
    nov9_path = Path.home() / "projects/Fall 2026/TAC 376/capstone/feasibility-2026-11-09/test-B/results_1794289292.json"
    nov9_x2 = next(r for r in json.loads(nov9_path.read_text()) if r["id"] == "X2")

    doc = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "rule": RULE_X2,
        "historical_nov9_x2": nov9_x2,
        "probe_a_exact_nov9_replay": probe_a,
        "probe_b_nov9_with_thinking": probe_b,
        "probe_c_slice_b_baseline_t2": baseline_t2,
    }
    (OUT_DIR / "t2_investigation.json").write_text(json.dumps(doc, indent=2))
    print("Saved", OUT_DIR / "t2_investigation.json")


if __name__ == "__main__":
    main()
