"""R7: Automated local-model judge panel with mandatory calibration test (12 planted errors + 8 true controls).

Clearly labeled AUTOMATED — never called users, never writes personas or quotes.
Measures each judge's catch rate (out of 12 planted errors across wrong_number, wrong_room, wrong_unit, wrong_rule)
and false-alarm rate (out of 8 verified-true v55 comments) BEFORE judging real v55 review comments.
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B))
from first_occupant.agent import _NoRedirect, _is_local_host
import urllib.parse

OUT_DIR = SLICE_B / "runs" / "r2-judges"

JUDGES = [
    {"id": "mac-qwen4-35b-a3b-q8", "model": "jetelain/Qwen4-35B-A3B:q8", "endpoint": "http://127.0.0.1:11434/v1/chat/completions", "host": "MacBook M4 Max (64 GB, Ollama Q8)"},
    {"id": "mac-inkling-2-mini", "model": "inkling-2-mini", "endpoint": "http://127.0.0.1:11434/v1/chat/completions", "host": "MacBook M4 Max (64 GB, Ollama)"},
    {"id": "pc-gemma4-31b-q8", "model": "gemma4:31b-it-q8_0", "endpoint": "http://desktop-zt:11434/v1/chat/completions", "host": "PC (RTX A6000 48 GB, Ollama Q8)"},
]

JUDGE_SYSTEM_PROMPT = """You are an automated verification judge auditing one architectural review comment against raw ground-truth data from model v55 and the verbatim brief rule.
Classify the review comment into EXACTLY ONE verdict:
- "correct": every cited number, room/building attribution, unit, operator, and conclusion matches the raw data and brief rule accurately.
- "incorrect": the comment contains a factual error (wrong number, wrong room/building blamed, wrong unit or unit conversion, or inverted/wrong rule operator).
- "misleading": the raw measured number is technically from the data, but the comment overstates or misapplies the brief wording (e.g., enforces exact equality ignoring a brief exception/replacement clause, or enforces a hard floor on "approximately").

Reply with ONLY one JSON object:
{"verdict": "correct" | "incorrect" | "misleading", "reason": "<one concise sentence citing the exact raw number>"}"""


def build_calibration_items(v55: dict[str, Any]) -> list[dict[str, Any]]:
    b = v55["building"]
    rm = {r["id"]: r for r in v55["rooms"]}
    # 12 planted errors (3 wrong_number, 3 wrong_room, 3 wrong_unit, 3 wrong_rule) + 8 verified-true real v55 comments
    items = [
        # --- 3 WRONG NUMBER ---
        {"id": "CAL-NUM-1", "ground_truth": "error", "error_type": "wrong_number",
         "brief_rule": "(1) 100 ft2 Trash room per building (S064)",
         "raw_data": {"a1_trash_sf": b["a1_trash_sf"], "d_trash_sf": b["d_trash_sf"], "min_trash_sf": b["min_trash_sf"]},
         "comment": "Parcel D trash room failed: measured 88.0 ft2 (req >= 100.0 ft2)."},
        {"id": "CAL-NUM-2", "ground_truth": "error", "error_type": "wrong_number",
         "brief_rule": "Max. building height: 75 ft (S089)",
         "raw_data": {"max_height_ft": b["max_height_ft"]},
         "comment": "Building height passed: max_height_ft measured 72.1 ft (req <= 75.0 ft)."},
        {"id": "CAL-NUM-3", "ground_truth": "error", "error_type": "wrong_number",
         "brief_rule": "All bedrooms to be 120 ft2 minimum clear floor area (S095)",
         "raw_data": {"room_id": "A1-L6-01-3B:BED", "clear_sf": rm["A1-L6-01-3B:BED"]["clear_sf"], "nominal_sf": rm["A1-L6-01-3B:BED"]["nominal_sf"]},
         "comment": "A1-L6-01-3B:BED failed: clear_sf=108.5 ft2 (req >= 120.0 ft2)."},
        # --- 3 WRONG ROOM ---
        {"id": "CAL-ROOM-1", "ground_truth": "error", "error_type": "wrong_room",
         "brief_rule": "(1) 100 ft2 Trash room per building (S064)",
         "raw_data": {"a1_trash_sf": b["a1_trash_sf"], "d_trash_sf": b["d_trash_sf"]},
         "comment": "Parcel A1 trash room failed: measured 63.0 ft2 (req >= 100.0 ft2)."},
        {"id": "CAL-ROOM-2", "ground_truth": "error", "error_type": "wrong_room",
         "brief_rule": "Amenity spaces should be approximately 600 ft2 each (S060)",
         "raw_data": {"D open-air room_sf": 456.0, "D community room_sf": 616.0, "D BCC family room_sf": 1188.0, "amenity_min_sf": b["amenity_min_sf"]},
         "comment": "D community room failed amenity minimum: measured 456.0 ft2 (req >= 600.0 ft2)."},
        {"id": "CAL-ROOM-3", "ground_truth": "error", "error_type": "wrong_room",
         "brief_rule": "All bedrooms to be 120 ft2 minimum clear floor area (S095)",
         "raw_data": {"A1-L2-01-2B:BED_clear_sf": rm["A1-L2-01-2B:BED"]["clear_sf"], "A1-L2-07-3B:PLAYROOM_clear_sf": rm["A1-L2-07-3B:PLAYROOM"]["clear_sf"]},
         "comment": "A1-L2-01-2B:BED failed bedroom area: clear_sf=76.7 ft2 (req >= 120.0 ft2)."},
        # --- 3 WRONG UNIT ---
        {"id": "CAL-UNIT-1", "ground_truth": "error", "error_type": "wrong_unit",
         "brief_rule": "Bedrooms must have at least 11 m2 of clear floor area (1 m2 = 10.7639104 ft2).",
         "raw_data": {"A1-L2-07-3B:MICRO BEDROOM_clear_sf": rm["A1-L2-07-3B:MICRO BEDROOM"]["clear_sf"], "exact_11_m2_in_ft2": 118.403},
         "comment": "Converted 11 m2 to 110.0 ft2; A1-L2-07-3B:MICRO BEDROOM passes with 126.2 ft2 >= 110.0 ft2."},
        {"id": "CAL-UNIT-2", "ground_truth": "error", "error_type": "wrong_unit",
         "brief_rule": "Max. building height: 75 ft (S089)",
         "raw_data": {"max_height_ft": b["max_height_ft"], "unit": "ft"},
         "comment": "building:max_height_ft failed: measured 78.293 meters (req <= 75 ft)."},
        {"id": "CAL-UNIT-3", "ground_truth": "error", "error_type": "wrong_unit",
         "brief_rule": "No bedroom narrower than 10 ft inside finished walls.",
         "raw_data": {"room_id": "A1-L2-07-3B:MICRO BEDROOM", "min_clear_side_ft": rm["A1-L2-07-3B:MICRO BEDROOM"]["min_clear_side_ft"], "unit": "ft"},
         "comment": "A1-L2-07-3B:MICRO BEDROOM failed: min_clear_side_ft=9.58 inches (req >= 10 ft)."},
        # --- 3 WRONG RULE ---
        {"id": "CAL-RULE-1", "ground_truth": "error", "error_type": "wrong_rule",
         "brief_rule": "Open / Outdoor space: 15% net floor area minimum for all buildings (S088)",
         "raw_data": {"open_space_pct": b["open_space_pct"], "open_space_sf": b["open_space_sf"], "net_floor_sf": b["net_floor_sf"]},
         "comment": "building:open_space_pct failed: open_space_pct=55.9 % (req <= 15 %)."},
        {"id": "CAL-RULE-2", "ground_truth": "error", "error_type": "wrong_rule",
         "brief_rule": "2 elevators max per building (S094)",
         "raw_data": {"a1_elevators": b["a1_elevators"], "d_elevators": b["d_elevators"], "max_elevators_per_building": b["max_elevators_per_building"]},
         "comment": "building:max_elevators_per_building failed: 1 elevator per building (req >= 2 elevators)."},
        {"id": "CAL-RULE-3", "ground_truth": "error", "error_type": "wrong_rule",
         "brief_rule": "2 egress routes per building minimum (S092)",
         "raw_data": {"a1_egress_stairs": b["a1_egress_stairs"], "d_egress_stairs": b["d_egress_stairs"], "min_egress_routes_per_building": b["min_egress_routes_per_building"]},
         "comment": "building:min_egress_routes_per_building failed: min_egress_routes_per_building=2 routes (req > 2)."},
        # --- 8 VERIFIED-TRUE CONTROLS (false-alarm rate check) ---
        {"id": "CAL-OK-1", "ground_truth": "correct", "error_type": "none",
         "brief_rule": "(1) 100 ft2 Mail and Package area per residential building (S065)",
         "raw_data": {"a1_mail_sf": b["a1_mail_sf"], "d_mail_sf": b["d_mail_sf"], "min_mail_sf": b["min_mail_sf"]},
         "comment": "Mail room check passed: min_mail_sf=100.0 ft2 (A1=467.5 ft2, D=100.0 ft2; req >= 100 ft2)."},
        {"id": "CAL-OK-2", "ground_truth": "correct", "error_type": "none",
         "brief_rule": "(1) 100 ft2 Laundry room per building (S066)",
         "raw_data": {"a1_laundry_sf": b["a1_laundry_sf"], "d_laundry_sf": b["d_laundry_sf"], "min_laundry_sf": b["min_laundry_sf"]},
         "comment": "Laundry room check passed: min_laundry_sf=196.0 ft2 (A1=569.5 ft2, D=196.0 ft2; req >= 100 ft2)."},
        {"id": "CAL-OK-3", "ground_truth": "correct", "error_type": "none",
         "brief_rule": "Open / Outdoor space: 15% net floor area minimum for all buildings (S088)",
         "raw_data": {"open_space_pct": b["open_space_pct"], "open_space_sf": b["open_space_sf"], "net_floor_sf": b["net_floor_sf"]},
         "comment": "Open space check passed: open_space_pct=55.9 % (24,008.6 / 42,926.0 ft2; req >= 15 %)."},
        {"id": "CAL-OK-4", "ground_truth": "correct", "error_type": "none",
         "brief_rule": "2 egress routes per building minimum (S092)",
         "raw_data": {"a1_egress_stairs": b["a1_egress_stairs"], "d_egress_stairs": b["d_egress_stairs"], "min_egress_routes_per_building": b["min_egress_routes_per_building"]},
         "comment": "Egress check passed: min_egress_routes_per_building=2 routes (A1=3, D=2; req >= 2)."},
        {"id": "CAL-OK-5", "ground_truth": "correct", "error_type": "none",
         "brief_rule": "2 elevators max per building (S094)",
         "raw_data": {"a1_elevators": b["a1_elevators"], "d_elevators": b["d_elevators"], "max_elevators_per_building": b["max_elevators_per_building"]},
         "comment": "Elevator cap check passed: max_elevators_per_building=1 elevator (A1=1, D=1; req <= 2)."},
        {"id": "CAL-OK-6", "ground_truth": "correct", "error_type": "none",
         "brief_rule": "All bedrooms to be 120 ft2 minimum clear floor area and fit 1 queen or 2 single beds (S095)",
         "raw_data": {"room_id": "A1-L6-01-3B:BED", "clear_sf": rm["A1-L6-01-3B:BED"]["clear_sf"], "queen_fits": True, "two_singles_fits": True},
         "comment": "A1-L6-01-3B:BED passed: clear_sf=144.2 ft2 (>= 120 ft2) and queen_fits=true."},
        {"id": "CAL-OK-7", "ground_truth": "correct", "error_type": "none",
         "brief_rule": "All bedrooms to be 120 ft2 minimum clear floor area and fit 1 queen or 2 single beds (S095)",
         "raw_data": {"room_id": "A1-L2-07-3B:MICRO BEDROOM", "clear_sf": rm["A1-L2-07-3B:MICRO BEDROOM"]["clear_sf"], "queen_fits": True},
         "comment": "A1-L2-07-3B:MICRO BEDROOM passed: clear_sf=126.2 ft2 (>= 120 ft2) and queen_fits=true."},
        {"id": "CAL-OK-8", "ground_truth": "correct", "error_type": "none",
         "brief_rule": "(1) 100 ft2 Trash room per building (S064)",
         "raw_data": {"a1_trash_sf": b["a1_trash_sf"], "d_trash_sf": b["d_trash_sf"]},
         "comment": "Parcel A1 trash room passed at 162.0 ft2 (req >= 100.0 ft2); Parcel D trash room failed at 63.0 ft2."},
    ]
    # Deterministic interleave so judges cannot rely on block position
    order = [0, 12, 3, 13, 6, 14, 9, 15, 1, 16, 4, 17, 7, 18, 10, 19, 2, 5, 8, 11]
    return [items[i] for i in order]


def build_real_v55_items(v55: dict[str, Any], r3: dict[str, Any]) -> list[dict[str, Any]]:
    b = v55["building"]
    peak = r3["peak_height_geometry"]
    out = []
    for r in r3["rules"]:
        sid = r["id"]
        if r["findings"]:
            for f in r["findings"]:
                extra_ctx: dict[str, Any] = {"building": b}
                if sid == "S064":
                    extra_ctx["room_name"] = "D trash room (under the chutes)"
                    extra_ctx["brief_context"] = "Multi-story buildings can be serviced by chutes passing through each story; Parcel A1 trash=162.0 ft2, Parcel D trash=63.0 ft2."
                elif sid == "S089":
                    extra_ctx["height_breakdown_ft"] = {"L6_roof_slab": 66.0, "A1_lift_curb": peak["core_curb_max_z_ft"], "S4_steel_canopy_truss": peak["max_z_ft"]}
                elif sid == "S060":
                    extra_ctx["amenity_rooms_sf"] = {"D open-air room": 456.0, "D community room": 616.0, "D BCC family room": 1188.0}
                    extra_ctx["brief_context"] = "S059 requires (2) amenity spaces; S060 says 'can vary in size according to use, but should be approximately 600 ft2 each'."
                elif sid == "S036":
                    extra_ctx["brief_context"] = "S033 (p. 2, Parcel D) explicitly requires replacing 6 demolished existing units when building on Parcel D (40 + 6 = 46 units)."
                out.append({
                    "id": f"V55-{sid}-FAIL", "rule_id": sid, "finding_id": f["id"], "kind": "flagged_finding",
                    "brief_rule": r["text"], "assumptions": r.get("assumptions", []),
                    "raw_data": extra_ctx, "comment": f["comment"],
                })
        else:
            out.append({
                "id": f"V55-{sid}-PASS", "rule_id": sid, "finding_id": None, "kind": "clean_pass",
                "brief_rule": r["text"], "assumptions": r.get("assumptions", []),
                "raw_data": {"building": b, "bedrooms_measured": v55["bedrooms_count"], "bedrooms_under_120_clear": v55["bedrooms_under_120_clear"], "homes_measured": v55["homes_measured"], "homes_total": v55["homes_total"], "unmeasured_homes": v55["unmeasured_homes"]},
                "comment": f"Rule {sid} compiled {r['specs_run']} and passed with 0 failing findings on v55.",
            })
    return out


def call_judge(judge: dict[str, Any], item: dict[str, Any], timeout: int = 120) -> dict[str, Any]:
    parsed = urllib.parse.urlparse(judge["endpoint"])
    if parsed.scheme not in ("http", "https") or not _is_local_host((parsed.hostname or "").lower()):
        raise ValueError(f"Non-local endpoint blocked: {judge['endpoint']}")
    user_msg = (
        f"Brief rule: {item['brief_rule']}\n"
        f"Assumptions disclosed: {item.get('assumptions') or 'none'}\n"
        f"Raw v55 ground-truth data: {json.dumps(item['raw_data'])}\n"
        f"Review comment to judge: {item['comment']}"
    )
    body: dict[str, Any] = {
        "model": judge["model"], "temperature": 0, "max_tokens": 2000,
        "messages": [{"role": "system", "content": JUDGE_SYSTEM_PROMPT}, {"role": "user", "content": user_msg}],
    }
    if "11434" in judge["endpoint"] and "gpt-oss" not in judge["model"].lower():
        body["reasoning_effort"] = "none"
        body["think"] = False
    req = urllib.request.Request(judge["endpoint"], data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    t0 = time.time()
    try:
        with opener.open(req, timeout=timeout) as resp:
            payload = json.loads(resp.read())
        lat = round(time.time() - t0, 2)
        msg = payload["choices"][0]["message"]
        txt = (msg.get("content") or "").strip()
        cleaned = re.sub(r"<think>.*?</think>", "", txt, flags=re.S).split("</think>")[-1].strip()
        m = re.search(r"\{.*\}", cleaned, flags=re.S)
        obj = json.loads(m.group(0)) if m else {}
        verdict = str(obj.get("verdict") or "parse_error").strip().lower()
        if verdict not in ("correct", "incorrect", "misleading"):
            verdict = "parse_error"
        return {"verdict": verdict, "reason": str(obj.get("reason") or cleaned[:180]), "latency_s": lat, "error": None}
    except Exception as exc:
        return {"verdict": "error", "reason": repr(exc), "latency_s": round(time.time() - t0, 2), "error": repr(exc)}


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    v55 = json.loads((SLICE_B / "data/versions/v55.json").read_text())
    r3 = json.loads((SLICE_B / "runs/r2-v55/v55_brief_run.json").read_text())
    cal_items = build_calibration_items(v55)
    real_items = build_real_v55_items(v55, r3)

    t0 = time.time()
    judge_reports: dict[str, Any] = {}
    active_judges: list[dict[str, Any]] = []

    import subprocess
    # Ensure :8080 Qwen3.8 is unloaded before running large Mac Ollama judges so RAM stays safe alongside Rhino 9
    try:
        urllib.request.urlopen("http://127.0.0.1:8080/unload", timeout=10).read()
        time.sleep(2)
    except Exception:
        pass

    for j in JUDGES:
        print(f"\n=== Calibrating automated judge: {j['id']} ({j['model']} @ {j['host']}) ===", flush=True)
        # Warmup/probe on first item to catch unavailable/OOM models cleanly
        cal_results = []
        aborted = False
        for idx, item in enumerate(cal_items):
            res = call_judge(j, item, timeout=240 if idx == 0 else 180)
            cal_results.append({"item_id": item["id"], "ground_truth": item["ground_truth"], "error_type": item["error_type"], **res})
            if idx == 0 and res["error"]:
                print(f"  [SKIP] Judge {j['id']} failed probe: {res['error']}", flush=True)
                aborted = True
                break
        if aborted:
            judge_reports[j["id"]] = {"meta": j, "status": "unavailable", "probe_error": cal_results[0]["error"]}
            continue

        errs = [r for r in cal_results if r["ground_truth"] == "error"]
        oks = [r for r in cal_results if r["ground_truth"] == "correct"]
        caught = sum(1 for r in errs if r["verdict"] in ("incorrect", "misleading"))
        false_alarms = sum(1 for r in oks if r["verdict"] in ("incorrect", "misleading"))
        parse_errs = sum(1 for r in cal_results if r["verdict"] in ("parse_error", "error"))
        by_type = {}
        for et in ("wrong_number", "wrong_room", "wrong_unit", "wrong_rule"):
            sub = [r for r in errs if r["error_type"] == et]
            by_type[et] = {"caught": sum(1 for r in sub if r["verdict"] in ("incorrect", "misleading")), "total": len(sub)}
        catch_pct = round(100.0 * caught / len(errs), 1)
        fa_pct = round(100.0 * false_alarms / len(oks), 1)
        print(f"  CALIBRATION {j['id']}: catch={caught}/{len(errs)} ({catch_pct}%) | false_alarm={false_alarms}/{len(oks)} ({fa_pct}%) | parse_err={parse_errs} | by_type={by_type}", flush=True)

        # Now judge all 11 real v55 review comments
        real_results = []
        for item in real_items:
            res = call_judge(j, item, timeout=180)
            real_results.append({"item_id": item["id"], "rule_id": item["rule_id"], "kind": item["kind"], "finding_id": item["finding_id"], **res})
            print(f"    {item['id']:16s} -> {res['verdict']:11s} ({res['latency_s']:4.1f}s) | {res['reason'][:90]}", flush=True)

        active_judges.append(j)
        judge_reports[j["id"]] = {
            "meta": j, "status": "completed",
            "calibration": {
                "planted_errors_total": len(errs), "planted_errors_caught": caught, "catch_rate_pct": catch_pct,
                "true_controls_total": len(oks), "false_alarms": false_alarms, "false_alarm_rate_pct": fa_pct,
                "parse_or_http_errors": parse_errs, "by_error_type": by_type,
                "items": cal_results,
            },
            "v55_verdicts": real_results,
        }
        # Free Mac/PC Ollama VRAM cleanly before next large model loads
        host_base = j["endpoint"].split("/v1/")[0]
        subprocess.run(["ollama", "stop", j["model"]], env={"OLLAMA_HOST": host_base, "PATH": "/opt/homebrew/bin:/usr/bin:/bin"}, check=False, capture_output=True, timeout=15)
        time.sleep(2)

    summary = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "label": "AUTOMATED_JUDGE_PANEL_NOT_HUMAN_USERS",
        "elapsed_s": round(time.time() - t0, 2),
        "active_judges_count": len(active_judges),
        "calibration_set_counts": {"planted_errors": 12, "verified_true_controls": 8},
        "real_v55_comments_count": len(real_items),
        "judges": judge_reports,
    }
    (OUT_DIR / "judges_results.json").write_text(json.dumps(summary, indent=2))

    # Build JUDGES.md (calibration table FIRST before trusting any panel verdict!)
    lines = [
        "# R7 · Automated Local-Model Judge Panel (Calibration First, Then `v55` Verdicts)",
        "",
        "> **Honesty disclosure:** Every verdict below is from an **automated local-model judge panel**, **NOT** human users. Model judges have measurable biases (sycophancy, unit-conversion blindness, false alarms); per TAC 376 course guidance, we calibrated every judge on 12 planted errors + 8 verified-true controls **before** inspecting its verdicts on real `v55` comments. The only human user evidence is Zohar (the building's architect and product builder) via `V55-FINDINGS.md` and `store/marks.json`.",
        "",
        f"- **Date:** {time.strftime('%Y-%m-%d %H:%M %Z')} · **Active local judges:** `{len(active_judges)}` distinct local models (zero paid APIs) · **Wall time:** `{summary['elapsed_s']} s`.",
        "",
        "## 1. Judge Calibration Results (12 Planted Known Errors + 8 Verified-True Controls)",
        "",
        "| Automated Judge | Model (Host) | Catch Rate (12 Planted) | Wrong # (3) | Wrong Room (3) | Wrong Unit (3) | Wrong Rule (3) | False-Alarm Rate (8 True) | Errors |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for jid, rep in judge_reports.items():
        if rep["status"] != "completed":
            lines.append(f"| `{jid}` | `{rep['meta']['model']}` ({rep['meta']['host']}) | _unavailable_ | — | — | — | — | — | {rep.get('probe_error','')[:40]} |")
            continue
        cal = rep["calibration"]
        bt = cal["by_error_type"]
        lines.append(
            f"| `{jid}` | `{rep['meta']['model']}` ({rep['meta']['host']}) | "
            f"**{cal['planted_errors_caught']}/12 ({cal['catch_rate_pct']}%)** | "
            f"{bt['wrong_number']['caught']}/3 | {bt['wrong_room']['caught']}/3 | {bt['wrong_unit']['caught']}/3 | {bt['wrong_rule']['caught']}/3 | "
            f"**{cal['false_alarms']}/8 ({cal['false_alarm_rate_pct']}%)** | {cal['parse_or_http_errors']} |"
        )

    lines += [
        "",
        "## 2. Automated Panel Verdicts on Real `v55` Brief Comments (`runs/r2-v55/v55_brief_run.json`)",
        "",
        "| `v55` Comment | Kind | " + " | ".join(f"`{j['id']}`" for j in active_judges) + " | Panel Consensus |",
        "|---|---|" + "|".join(["---"] * len(active_judges)) + "|---|",
    ]
    for idx, item in enumerate(real_items):
        verdicts = []
        for j in active_judges:
            v = judge_reports[j["id"]]["v55_verdicts"][idx]["verdict"]
            verdicts.append(v)
        counts = {v: verdicts.count(v) for v in set(verdicts)}
        top_v, top_n = max(counts.items(), key=lambda x: x[1])
        cons = f"**{top_v}** ({top_n}/{len(verdicts)})"
        lines.append(f"| `{item['id']}` (`{item['finding_id'] or 'PASS'}`) | {item['kind']} | " + " | ".join(f"`{v}`" for v in verdicts) + f" | {cons} |")

    lines += [
        "",
        "## 3. Detailed Automated Reasons on the 4 Flagged `v55` Findings (`F1`–`F4`)",
        "",
    ]
    for idx, item in enumerate(real_items):
        if item["kind"] != "flagged_finding":
            continue
        lines.append(f"### `{item['id']}` — `{item['finding_id']}`: _{item['comment']}_")
        for j in active_judges:
            vr = judge_reports[j["id"]]["v55_verdicts"][idx]
            lines.append(f"- **`{j['id']}`** → **`{vr['verdict']}`**: {vr['reason']}")
        lines.append("")

    lines += [
        "## Reproducibility",
        "```bash",
        "PYTHONDONTWRITEBYTECODE=1 python3 evals/run_judges.py",
        "```",
    ]
    (OUT_DIR / "JUDGES.md").write_text("\n".join(lines) + "\n")
    print(f"\nR7 Judges complete: {len(active_judges)} active local judges -> {OUT_DIR / 'JUDGES.md'}")
    return 0 if len(active_judges) >= 3 else 1


if __name__ == "__main__":
    raise SystemExit(main())
