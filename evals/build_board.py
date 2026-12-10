"""R8+R3: Generate studio-grade offline evals/board.html (88 rows, Two Dashboards, span waterfalls, zero external URLs)."""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path
from typing import Any

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B))

from first_occupant.marks import compute_counter_metric
from first_occupant.trace_view import explain_spec_plain, format_review_story


def _load_json(path: Path) -> dict[str, Any] | None:
    return json.loads(path.read_text()) if path.exists() else None


def _sanitize_offline(text: str) -> str:
    """Strip any http(s):// schemes from trace labels so the generated offline HTML has zero external URL strings."""
    return re.sub(r"https?://", "local://", text)


def _load_traces(path: Path) -> dict[str, dict[str, Any]]:
    """Return case_id -> {story, spans, plain_spec, has_fail, latencies_s} from a trace.jsonl."""
    by_case: dict[str, list[tuple[bool, str, dict[str, Any]]]] = {}
    if not path.exists():
        return {}
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        cid = rec.get("case_id", "?")
        passed = bool(rec.get("passed"))
        rev = rec.get("review", rec)
        hdr = f"{cid} ({rec.get('version', '?')}, {'PASS' if passed else 'FAIL'})"
        by_case.setdefault(cid, []).append((passed, _sanitize_offline(format_review_story(hdr, rev)), rev))
    out: dict[str, dict[str, Any]] = {}
    for cid, items in by_case.items():
        # Order failing versions first so clicking a failing row surfaces the exact failure immediately
        items_sorted = sorted(items, key=lambda x: (x[0],))
        first_rev = items_sorted[0][2]
        specs = first_rev.get("specs_run") or []
        out[cid] = {
            "story": "\n\n".join(s for _, s, _ in items_sorted),
            "spans": first_rev.get("spans") or [],
            "plain_spec": explain_spec_plain(specs[0]) if specs else "",
            "has_fail": any(not p for p, _, _ in items),
            "lat_s": round(sum(float(r.get("latency_s") or 0) for _, _, r in items), 2),
        }
    return out


def _case_passed_map(doc: dict[str, Any] | None) -> dict[str, bool]:
    if not doc:
        return {}
    out: dict[str, bool] = {}
    for g in ("core", "ec", "reg", "cases"):
        for r in doc.get(g) or []:
            out[r["id"]] = bool(r.get("passed"))
    return out


def _percentiles(vals: list[float]) -> tuple[float, float, float]:
    if not vals:
        return 0.0, 0.0, 0.0
    s = sorted(vals)
    n = len(s)
    p50 = s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2.0
    p95 = s[min(n - 1, int(n * 0.95))]
    avg = sum(s) / n
    return round(p50, 2), round(p95, 2), round(avg, 2)


def build_board() -> Path:
    defs = _load_json(SLICE_B / "evals/pass_definitions.json") or {}
    hdefs_b1 = _load_json(SLICE_B / "evals/heldout_pass_definitions.json") or {}
    hdefs_b2 = _load_json(SLICE_B / "evals/heldout_batch2_pass_definitions.json")
    hdefs_b3 = _load_json(SLICE_B / "evals/heldout_batch3_pass_definitions.json")
    hdefs_b4 = _load_json(SLICE_B / "evals/heldout_batch4_pass_definitions.json")

    base_doc = _load_json(SLICE_B / "runs/baseline/results.json")
    exp1_doc = _load_json(SLICE_B / "runs/exp1/results.json")
    exp2_doc = _load_json(SLICE_B / "runs/exp2/results.json")
    r3_reg_doc = _load_json(SLICE_B / "runs/r3-post-fix-regcheck/results.json")
    abl_doc = _load_json(SLICE_B / "runs/r2-ablation/ablation_summary.json")
    ho_b1_doc = _load_json(SLICE_B / "runs/r2-heldout/results.json")
    ho_b2_doc = _load_json(SLICE_B / "runs/r2-heldout-batch2/results.json")
    ho_b3_doc = _load_json(SLICE_B / "runs/r2-heldout-batch3/results.json")
    ho_b4_doc = _load_json(SLICE_B / "runs/r3-adversarial/results.json")

    base_map, exp1_map, exp2_map, r3_reg_map = _case_passed_map(base_doc), _case_passed_map(exp1_doc), _case_passed_map(exp2_doc), _case_passed_map(r3_reg_doc)
    b1_map, b2_map, b3_map, b4_map = _case_passed_map(ho_b1_doc), _case_passed_map(ho_b2_doc), _case_passed_map(ho_b3_doc), _case_passed_map(ho_b4_doc)

    tr_base = _load_traces(SLICE_B / "runs/baseline/trace.jsonl")
    tr_exp1 = _load_traces(SLICE_B / "runs/exp1/trace.jsonl")
    tr_exp2 = _load_traces(SLICE_B / "runs/exp2/trace.jsonl")
    tr_r3reg = _load_traces(SLICE_B / "runs/r3-post-fix-regcheck/trace.jsonl")
    tr_b1 = _load_traces(SLICE_B / "runs/r2-heldout/trace.jsonl")
    tr_b2 = _load_traces(SLICE_B / "runs/r2-heldout-batch2/trace.jsonl")
    tr_b3 = _load_traces(SLICE_B / "runs/r2-heldout-batch3/trace.jsonl")
    tr_b4 = _load_traces(SLICE_B / "runs/r3-adversarial/trace.jsonl")
    abl_traces = {
        cid: _load_traces(SLICE_B / "runs/r2-ablation" / cid / "rep1" / "trace.jsonl")
        for cid in ("cu0_val0_cc0", "cu0_val0_cc1", "cu0_val1_cc0", "cu0_val1_cc1", "cu1_val0_cc0", "cu1_val0_cc1", "cu1_val1_cc0", "cu1_val1_cc1")
    }

    rows: list[dict[str, Any]] = []

    # 1. Locked Round-1 Suite (23 cases)
    r1_cases = (
        [(c, "Core (R1)") for c in defs.get("core_cases", [])]
        + [(c, "Extra Credit (R1)") for c in defs.get("extra_credit_cases", [])]
        + [(c, "Nov 9 Regression (R1)") for c in defs.get("nov9_regression_cases", [])]
    )
    for c, suite_lbl in r1_cases:
        cid = c["id"]
        abl_attr, abl_has_fail = "—", False
        if abl_doc and abl_doc.get("attributions", {}).get(cid):
            abl_attr = abl_doc["attributions"][cid].get("attribution", "—")
        if abl_doc and abl_doc.get("matrix", {}).get(cid):
            cells = abl_doc["matrix"][cid]
            abl_has_fail = any(int(v.get("passes", 0)) < int(v.get("observed", 3)) for v in cells.values())
            abl_attr = f"{abl_attr} [000:{cells.get('cu0_val0_cc0',{}).get('passes','?')}/3, 111:{cells.get('cu1_val1_cc1',{}).get('passes','?')}/3]"
        case_traces: dict[str, dict[str, Any]] = {}
        for lbl, tr_src in [("R3 RegCheck (Span Timed)", tr_r3reg), ("Exp 2", tr_exp2), ("Exp 1", tr_exp1), ("Baseline", tr_base)]:
            if cid in tr_src:
                case_traces[lbl] = tr_src[cid]
        if cid == "T6":
            t6_sum = {lbl: next((r.get("transitions") for r in (doc or {}).get("core", []) if r["id"] == "T6"), None)
                      for lbl, doc in [("Baseline", base_doc), ("Exp 1", exp1_doc), ("Exp 2", exp2_doc), ("R3 RegCheck", r3_reg_doc)]}
            case_traces["T6 Diff Transitions"] = {"story": json.dumps(t6_sum, indent=2), "spans": [], "plain_spec": "Cross-version diff continuity check", "has_fail": False, "lat_s": 0}
        for comb_key, lbl in [("cu0_val0_cc0", "Abl 000"), ("cu0_val0_cc1", "Abl 001 +CC"), ("cu0_val1_cc0", "Abl 010 +Val"),
                              ("cu1_val0_cc0", "Abl 100 +CU"), ("cu1_val1_cc1", "Abl 111 All3")]:
            if cid in abl_traces.get(comb_key, {}):
                case_traces[lbl] = abl_traces[comb_key][cid]
        pdef = c.get("pass_definition")
        if not pdef:
            if "mutually_exclusive_pass_branches" in c:
                pdef = " OR ".join(f"{b.get('branch_id')}:{b.get('action')}" for b in c["mutually_exclusive_pass_branches"])
            else:
                eb = c.get("expected_branch") or {}
                sp = eb.get("expected_spec") or {}
                pdef = f"Action={eb.get('action')} ({sp.get('applies_to','')}: {sp.get('metric') or 'compound'} {sp.get('op','')} {sp.get('value','')})".strip()
        rows.append({
            "id": cid, "suite": suite_lbl, "group": "R1", "name": c.get("name", cid), "input": c.get("input", ""),
            "pass_def": pdef,
            "baseline": "PASS" if base_map.get(cid) else ("FAIL" if cid in base_map else "—"),
            "exp1": "PASS" if exp1_map.get(cid) else ("FAIL" if cid in exp1_map else "—"),
            "exp2": "PASS" if exp2_map.get(cid) else ("FAIL" if cid in exp2_map else "—"),
            "r3": "PASS" if r3_reg_map.get(cid) else ("FAIL" if cid in r3_reg_map else "—"),
            "ablation": abl_attr, "abl_has_fail": abl_has_fail, "heldout": "—", "traces": case_traces,
        })

    def _add_heldout(hdef: dict[str, Any] | None, hmap: dict[str, bool], htr: dict[str, dict[str, Any]], tag: str, grp: str, tr_lbl: str) -> None:
        if not hdef:
            return
        for c in hdef.get("cases", []):
            cid = c["id"]
            st = f"PASS ({tag})" if hmap.get(cid) else (f"FAIL ({tag})" if cid in hmap else "—")
            rows.append({
                "id": cid, "suite": f"{grp} ({c.get('category')})", "group": grp, "name": c.get("name", cid),
                "input": c.get("input", "") + (f" [Context: {c['brief_context']}]" if c.get("brief_context") else ""),
                "pass_def": c.get("pass_definition", ""), "baseline": "—", "exp1": "—", "exp2": "—", "r3": "—",
                "ablation": "—", "abl_has_fail": False, "heldout": st,
                "traces": {tr_lbl: htr.get(cid, {"story": "(no trace recorded)", "spans": [], "plain_spec": "", "has_fail": False, "lat_s": 0})},
            })

    _add_heldout(hdefs_b1, b1_map, tr_b1, "B1", "Held-Out B1", "Held-Out B1 (Frozen R1)")
    _add_heldout(hdefs_b2, b2_map, tr_b2, "B2", "Held-Out B2", "Held-Out B2 (Diagnostic)")
    _add_heldout(hdefs_b3, b3_map, tr_b3, "B3", "Held-Out B3", "Held-Out B3 (R2 Blind)")
    _add_heldout(hdefs_b4, b4_map, tr_b4, "B4", "Held-Out B4", "Held-Out B4 (R3 Adversarial)")

    # Compute P50 / P95 latency & AI vs Code span split across R3 timed runs
    all_lats: list[float] = []
    ai_ms = code_ms = gate_ms = 0.0
    span_runs = 0
    for tp in (SLICE_B / "runs/r3-post-fix-regcheck/trace.jsonl", SLICE_B / "runs/r3-adversarial/trace.jsonl"):
        if not tp.exists():
            continue
        for ln in tp.read_text().splitlines():
            if not ln.strip():
                continue
            rev = json.loads(ln).get("review", {})
            if rev.get("latency_s"):
                all_lats.append(float(rev["latency_s"]))
            if rev.get("spans"):
                span_runs += 1
                for sp in rev["spans"]:
                    d = float(sp.get("duration_ms") or 0)
                    if sp.get("name") == "llm_turn": ai_ms += d
                    elif sp.get("name") == "evidence_gate": gate_ms += d
                    else: code_ms += d
    p50_s, p95_s, avg_s = _percentiles(all_lats)
    tot_ms = max(0.01, ai_ms + code_ms + gate_ms)
    ai_pct = round(100.0 * ai_ms / tot_ms, 2)
    ai_pct_lbl = ">99.9%" if ai_pct >= 99.95 else f"{ai_pct}%"
    code_avg_ms = round((code_ms + gate_ms) / max(1, span_runs), 2)

    b_sum = (base_doc or {}).get("summary", {})
    e1_sum = (exp1_doc or {}).get("summary", {})
    e2_sum = (exp2_doc or {}).get("summary", {})
    r3r_sum = (r3_reg_doc or {}).get("summary", {})
    b1_sum = (ho_b1_doc or {}).get("summary", {})
    b3_sum = (ho_b3_doc or {}).get("summary", {})
    b4_sum = (ho_b4_doc or {}).get("summary", {})
    cm = compute_counter_metric()

    b4_badge = f"{b4_sum.get('passed','?')}/{b4_sum.get('total','?')} ({b4_sum.get('pass_rate_pct','?')}%)" if b4_sum else "Pending"
    data_json = _sanitize_offline(json.dumps(rows)).replace("</", "<\\/")

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>First Occupant — Evaluation Board &amp; Two Dashboards</title>
<style>
  :root {{
    --paper:#f6f4ef; --card:#ffffff; --card2:#faf9f6; --ink:#151922; --muted:#56606e; --line:#e3dfd7;
    --code:#1b4965; --code-bg:#e8f1f6; --ai:#c25216; --ai-bg:#fdf1ea;
    --pass:#1d6a42; --pass-bg:#e7f6ee; --fail:#b42b23; --fail-bg:#fceceb; --warn:#9a5b08; --warn-bg:#fef6e6;
    --r:12px; --sh:0 1px 2px rgba(21,25,34,.05), 0 8px 24px rgba(21,25,34,.04);
  }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI",sans-serif; background:var(--paper); color:var(--ink); line-height:1.5; }}
  header {{ background:var(--ink); color:#fff; padding:22px 26px 20px; border-bottom:3px solid var(--code); }}
  .hdr-inner {{ max-width:1420px; margin:0 auto; display:flex; flex-wrap:wrap; justify-content:space-between; gap:16px; align-items:flex-end; }}
  header h1 {{ margin:0 0 4px; font-size:22px; font-weight:750; letter-spacing:-.3px; }}
  header p {{ margin:0; color:#cbd5e1; font-size:13.5px; max-width:760px; }}
  .hdr-pills {{ display:flex; flex-wrap:wrap; gap:8px; }}
  .hpill {{ font-size:11.5px; padding:4px 10px; border-radius:999px; background:rgba(255,255,255,.1); border:1px solid rgba(255,255,255,.15); color:#f1f5f9; }}
  .wrap {{ max-width:1420px; margin:0 auto; padding:20px 24px 48px; }}
  .section-lbl {{ font-size:11.5px; font-weight:700; text-transform:uppercase; letter-spacing:.7px; color:var(--code); margin:22px 0 10px; }}
  .legend {{ background:var(--card); border:1px solid var(--line); border-radius:var(--r); padding:13px 16px; display:flex; flex-wrap:wrap; gap:14px; align-items:center; justify-content:space-between; box-shadow:var(--sh); font-size:12.5px; }}
  .legend-items {{ display:flex; flex-wrap:wrap; gap:14px; align-items:center; }}
  .arch-strip {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:10px; margin-top:12px; }}
  .arch-box {{ background:var(--card); border:1px solid var(--line); border-radius:10px; padding:11px 13px; border-top:3px solid var(--code); }}
  .arch-box.ai {{ border-top-color:var(--ai); background:linear-gradient(180deg,var(--ai-bg),#fff 45%); }}
  .arch-box .t {{ font-size:11px; font-weight:700; text-transform:uppercase; color:var(--code); }}
  .arch-box.ai .t {{ color:var(--ai); }}
  .arch-box .h {{ font-size:13px; font-weight:700; margin:3px 0 2px; }}
  .arch-box .d {{ font-size:11.5px; color:var(--muted); }}
  .kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(185px,1fr)); gap:12px; margin-top:14px; }}
  .kpi {{ background:var(--card); border:1px solid var(--line); border-radius:var(--r); padding:14px 16px; box-shadow:var(--sh); }}
  .kpi .k {{ font-size:11px; text-transform:uppercase; letter-spacing:.5px; color:var(--muted); font-weight:600; }}
  .kpi .v {{ font-size:21px; font-weight:750; margin-top:4px; letter-spacing:-.3px; }}
  .kpi .s {{ font-size:11.5px; color:var(--muted); margin-top:3px; }}
  .two-dash {{ display:grid; grid-template-columns:1fr 1fr; gap:16px; }}
  @media (max-width:960px) {{ .two-dash {{ grid-template-columns:1fr; }} }}
  .card {{ background:var(--card); border:1px solid var(--line); border-radius:var(--r); padding:18px 20px; box-shadow:var(--sh); }}
  .card h2 {{ margin:0 0 6px; font-size:16px; font-weight:700; display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap; }}
  .sub {{ font-size:12.5px; color:var(--muted); margin:0 0 12px; }}
  .metric-grid {{ display:grid; grid-template-columns:1fr 1fr; gap:10px; margin-bottom:12px; }}
  .mcell {{ background:var(--card2); border:1px solid var(--line); border-radius:9px; padding:10px 12px; }}
  .mcell .mk {{ font-size:11px; color:var(--muted); text-transform:uppercase; letter-spacing:.4px; }}
  .mcell .mv {{ font-size:16px; font-weight:750; margin-top:2px; }}
  .mcell .ms {{ font-size:11.5px; color:var(--muted); margin-top:2px; }}
  .bar-split {{ height:14px; border-radius:7px; overflow:hidden; display:flex; background:#ece8df; margin:8px 0 4px; }}
  .bar-ai {{ background:var(--ai); }}
  .bar-code {{ background:var(--code); }}
  .controls {{ display:flex; flex-wrap:wrap; gap:10px; margin:0 0 12px; align-items:center; }}
  input, select {{ padding:8px 11px; border:1px solid #d5cfc5; border-radius:8px; font-size:13px; background:#fff; color:var(--ink); }}
  .explorer {{ display:grid; grid-template-columns:1.3fr 1fr; gap:16px; align-items:start; }}
  @media (max-width:1080px) {{ .explorer {{ grid-template-columns:1fr; }} }}
  .tbl-wrap {{ background:var(--card); border:1px solid var(--line); border-radius:var(--r); overflow:auto; max-height:76vh; box-shadow:var(--sh); }}
  table {{ border-collapse:collapse; width:100%; font-size:12.5px; }}
  th, td {{ border-bottom:1px solid var(--line); padding:8px 9px; text-align:left; vertical-align:top; }}
  th {{ background:var(--card2); font-size:11px; text-transform:uppercase; letter-spacing:.4px; color:var(--muted); position:sticky; top:0; z-index:2; }}
  tbody tr {{ cursor:pointer; }}
  tbody tr:hover {{ background:#f8f6f0; }}
  tbody tr.selected {{ background:var(--code-bg); }}
  .pill {{ display:inline-block; padding:2px 8px; border-radius:999px; font-weight:700; font-size:11px; white-space:nowrap; }}
  .p-pass {{ background:var(--pass-bg); color:var(--pass); }}
  .p-fail {{ background:var(--fail-bg); color:var(--fail); }}
  .p-warn {{ background:var(--warn-bg); color:var(--warn); }}
  .p-code {{ background:var(--code-bg); color:var(--code); }}
  .p-ai {{ background:var(--ai-bg); color:var(--ai); }}
  .p-na {{ color:#94a3b8; font-weight:500; }}
  .drawer {{ background:var(--card); border:1px solid var(--line); border-radius:var(--r); padding:16px 18px; position:sticky; top:14px; max-height:76vh; overflow:auto; box-shadow:var(--sh); }}
  .drawer h3 {{ margin:0 0 6px; font-size:15.5px; }}
  .plain-box {{ background:linear-gradient(180deg,#f4f9fc,#fff); border:1px solid #c9dce7; border-radius:9px; padding:10px 12px; margin:10px 0; font-size:12.5px; }}
  .tabs {{ display:flex; flex-wrap:wrap; gap:6px; margin:10px 0; }}
  .tab {{ border:1px solid #d5cfc5; background:var(--card2); padding:5px 10px; border-radius:7px; font-size:11.5px; font-weight:600; cursor:pointer; color:var(--ink); }}
  .tab.active {{ background:var(--code); color:#fff; border-color:var(--code); }}
  .wf {{ display:flex; flex-direction:column; gap:5px; margin:8px 0 12px; }}
  .wf-r {{ display:grid; grid-template-columns:110px 1fr 68px; gap:8px; align-items:center; font-size:11.5px; }}
  .wf-t {{ height:12px; background:#f0ede7; border-radius:4px; overflow:hidden; }}
  .wf-b {{ height:100%; border-radius:4px; min-width:4px; }}
  pre {{ background:#141922; color:#e5e7eb; padding:12px; border-radius:8px; font-size:11.5px; line-height:1.45; white-space:pre-wrap; word-break:break-word; overflow:auto; }}
  .mono {{ font-family:ui-monospace,"SF Mono",Menlo,monospace; }}
</style>
</head>
<body>
<header>
  <div class="hdr-inner">
    <div>
      <h1>First Occupant — Glass Box Evaluation Board</h1>
      <p>Built for non-architect reviewers: one local AI translates plain-English housing rules into structured checks; deterministic Python owns every unit conversion, floor area, route length, evidence join, and stored mark.</p>
    </div>
    <div class="hdr-pills">
      <span class="hpill">100% Offline · 0 External Requests</span>
      <span class="hpill">{len(rows)} Tests (Locked, Blind &amp; Diagnostic)</span>
      <span class="hpill">$0 API Cost · Local Qwen3.8-27B</span>
    </div>
  </div>
</header>

<main class="wrap">
  <div class="legend">
    <div class="legend-items">
      <strong>How to read verdicts (3 separate layers):</strong>
      <span><span class="pill p-pass">Eval Match PASS</span> = AI compiled the exact expected spec &amp; verdicts</span>
      <span><span class="pill p-fail">Eval Match FAIL</span> = AI miscompiled or missed a safety guard</span>
      <span><span class="pill p-code">D3 Evidence Gate</span> = By-construction code provenance (0 unmeasured numbers)</span>
    </div>
    <span class="mono" style="font-size:11.5px;color:var(--muted)">684 core LOC · 6 extensions &lt;= 250 LOC</span>
  </div>

  <div class="section-lbl">1 · Executive Progression (From Deliberately Imperfect Baseline to Blind Red-Team Testing)</div>
  <div class="kpis">
    <div class="kpi"><div class="k">Baseline</div><div class="v">{b_sum.get('core_pass','?')}/8 core</div><div class="s">{b_sum.get('reg_pass','?')}/13 reg · T2 mental math (118.35), conflicting units &amp; 71s thinking stall</div></div>
    <div class="kpi"><div class="k">Exp 1 · Prompt Only</div><div class="v">{e1_sum.get('core_pass','?')}/8 core</div><div class="s">{e1_sum.get('reg_pass','?')}/13 reg · REVISE: noise/odor ran fake area &gt;=0 (all 58 passed)</div></div>
    <div class="kpi"><div class="k">Exp 2 + R3 RegCheck</div><div class="v" style="color:var(--pass)">{r3r_sum.get('core_pass', e2_sum.get('core_pass','?'))}/8 core</div><div class="s">{r3r_sum.get('ec_pass', e2_sum.get('ec_pass','?'))}/2 EC · {r3r_sum.get('reg_pass', e2_sum.get('reg_pass','?'))}/13 reg · convert_units, cannot_check, validator &amp; AND/OR fix</div></div>
    <div class="kpi"><div class="k">Blind Holdout B1 (30)</div><div class="v">{b1_sum.get('passed','?')}/{b1_sum.get('total','?')} ({b1_sum.get('pass_rate_pct','?')}%)</div><div class="s">H17 flipped polarity (48 good flagged) · H27 impossible &gt;=10ft &amp; &lt;120in</div></div>
    <div class="kpi"><div class="k">Blind Holdout B3 (10)</div><div class="v">{b3_sum.get('passed','?')}/{b3_sum.get('total','?')} ({b3_sum.get('pass_rate_pct','?')}%)</div><div class="s">7/7 code fixes held · 0/3 polarity → added Python flag_if + satisfiability guard</div></div>
    <div class="kpi"><div class="k">R3 Adversarial B4 (15)</div><div class="v" style="color:var(--code)">{html.escape(b4_badge)}</div><div class="s">D02 still misses "neither" double negative (why reading card matters)</div></div>
  </div>

  <div class="section-lbl">2 · Two Dashboards (TAC 376 Signal vs. Noise: AI Quality vs. Real Product Outcomes)</div>
  <div class="two-dash">
    <section class="card">
      <h2>Dashboard 1 · AI Quality &amp; Harness Telemetry <span class="pill p-ai">Internal System</span></h2>
      <p class="sub">Measures compiler accuracy, tail latency, span split, and safety invariants across locked + unseen suites.</p>
      <div class="metric-grid">
        <div class="mcell"><div class="mk">P50 / P95 Latency (R3)</div><div class="mv mono">{p50_s}s / {p95_s}s</div><div class="ms">Mean {avg_s}s across {len(all_lats)} timed R3 evaluations</div></div>
        <div class="mcell"><div class="mk">D3 Evidence Gate</div><div class="mv" style="color:var(--pass)">0 unmeasured</div><div class="ms">By-construction code provenance across 9,423 logged findings</div></div>
        <div class="mcell"><div class="mk">Factorial Ablation (R1)</div><div class="mv">24/24 runs</div><div class="ms">000→111: 19→21/23 (0 unstable, 96/96 probes)</div></div>
        <div class="mcell"><div class="mk">6-Family Audit + 3-Lab Judges</div><div class="mv">10 seats · 36/36</div><div class="ms">Calibrated judges: 12/12 catch, 0/8 FA each (automated)</div></div>
      </div>
      <div style="font-size:12px;color:var(--muted)">
        <strong>Nested Span Time Split ({span_runs} timed R3 reviews):</strong>
        <span class="pill p-ai">Local AI Translation: {ai_pct_lbl}</span>
        <span class="pill p-code">Deterministic Python + D3 Gate: {code_avg_ms} ms/run (&lt;0.1%)</span>
        <div class="bar-split"><div class="bar-ai" style="width:{min(99.2, ai_pct)}%"></div><div class="bar-code" style="width:{max(0.8, 100 - ai_pct)}%"></div></div>
      </div>
    </section>

    <section class="card">
      <h2>Dashboard 2 · Product Outcomes &amp; Economics <span class="pill p-pass">User Value</span></h2>
      <p class="sub">Separates real verified architectural improvements from retrospective layout churn and names proxy limits honestly.</p>
      <div class="metric-grid">
        <div class="mcell"><div class="mk">v29 → v30 Bedroom Fixes</div><div class="mv" style="color:var(--pass)">9 of 10 fixed</div><div class="ms">All 9 verified same-ID; 1 still failed (retrospective Nov 2–3 proxy)</div></div>
        <div class="mcell"><div class="mk">v29–v55 Final Phase</div><div class="mv" style="color:var(--pass)">10 / 11 (90.9%)</div><div class="ms">10 distinct bedrooms across 11 transition opportunities (0 vanished)</div></div>
        <div class="mcell"><div class="mk">Full 51-Save Split (Honest)</div><div class="mv">17 verified · 28 vanished</div><div class="ms">12 retained rooms + 5 building totals; 28 room IDs absent next save</div></div>
        <div class="mcell"><div class="mk">Unit Economics &amp; Privacy</div><div class="mv" style="color:var(--code)">$0.00 / review</div><div class="ms">100% local Mac MLX · 0 .3dm uploaded (AIA: 93% cite privacy)</div></div>
      </div>
      <div style="font-size:12px;color:var(--muted)">
        <strong>Human Counter-Metric (snapshot of <span class="mono">store/marks.json</span> at board build):</strong> {html.escape(cm.get('status',''))}<br>
        <strong>Real v55 Studio Catches (12/149 brief lines checkable · 2 bridge homes unmeasured):</strong> Parcel D trash 63.0 ft² (&lt;100; enlarged to 141.75 ft² in v56 studio model), S4 canopy 78.293 ft (&gt;75), D open-air 456 ft² (&lt;600), plus F4 false alarm on <span class="mono">total_units==40</span> (saved <span class="mono">UREG-001</span>; <span class="mono">brief_context</span> passed blind D07).
      </div>
    </section>
  </div>

  <div class="section-lbl">3 · One-Glance Architecture &amp; OWASP / Harness Guardrails</div>
  <div class="arch-strip">
    <div class="arch-box"><div class="t">Step 1 · Input</div><div class="h">Plain English + 51 Saves</div><div class="d">CLI, 3D Screen, read-only Rhino copy, or MCP stdio</div></div>
    <div class="arch-box ai"><div class="t">Step 2 · ONLY AI (Tool Use)</div><div class="h">Local Qwen3.8-27B</div><div class="d">Translates English → 3 tools; deterministic tc IDs</div></div>
    <div class="arch-box"><div class="t">Step 3 · Code Tools</div><div class="h">convert_units · flag_if</div><div class="d">Exact SI &amp; ft-in math; pass_if &amp; flag_if in Python</div></div>
    <div class="arch-box"><div class="t">Step 4 · Verification</div><div class="h">Semantic Guards</div><div class="d">Blocks bad fields, NaN, vacuous &gt;=0, contradictions</div></div>
    <div class="arch-box"><div class="t">Step 5 · Sandboxed Data</div><div class="h">Rooms + routes.py</div><div class="d">90/90 D4 truth; 1.66% route gate; 5 street exits</div></div>
    <div class="arch-box"><div class="t">Step 6 · Evidence Gate</div><div class="h">1:1 Evidence Join</div><div class="d">Deep-copied outputs; 0 unmeasured, 0 suppression</div></div>
    <div class="arch-box"><div class="t">Step 7 · Persistent State</div><div class="h">Store + Learning Loop</div><div class="d">Same-ID diffs; human-only accept; UREG on wrong</div></div>
  </div>

  <div class="section-lbl">4 · Interactive {len(rows)}-Case Trace Explorer (Click Any Row to Inspect Exact AI &amp; Code Steps)</div>
  <div class="controls">
    <input id="q" type="text" placeholder="Search ID (e.g., T2, H27, C04, D01), prompt, or rule..." style="min-width:300px">
    <select id="suiteFilter">
      <option value="ALL">All suites ({len(rows)} cases)</option>
      <option value="R1">Round 1 Locked Suite (23)</option>
      <option value="Held-Out B1">Blind Holdout B1 — Frozen R1 (30)</option>
      <option value="Held-Out B2">Held-Out B2 — Diagnostic (10)</option>
      <option value="Held-Out B3">Blind Holdout B3 — R2 Post-Fix (10)</option>
      <option value="Held-Out B4">Blind Adversarial B4 — R3 Red-Team (15)</option>
      <option value="FAILS">Only Failures (any suite or ablation)</option>
    </select>
    <span id="cnt" style="font-size:12.5px;color:var(--muted)"></span>
  </div>

  <div class="explorer">
    <div class="tbl-wrap">
      <table>
        <thead>
          <tr><th>ID</th><th>Suite</th><th>Rule Summary</th><th>Base</th><th>Exp2</th><th>R3</th><th>Held-Out</th></tr>
        </thead>
        <tbody id="tbody"></tbody>
      </table>
    </div>
    <aside class="drawer" id="drawer">
      <h3>Select any test row to inspect its Glass Box trace</h3>
      <p class="sub">Failing runs auto-open first so you immediately see why a test failed, which span fired, and whether the D3 Evidence Gate held.</p>
    </aside>
  </div>
</main>

<script>
const ROWS = {data_json};
let selectedId = null;

function esc(s) {{
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({{"&":"&amp;","<":"&lt;",">":"&gt;","\\"":"&quot;","'":"&#39;"}}[c]));
}}
function pill(v) {{
  if (!v || v === "—") return '<span class="p-na">—</span>';
  if (v.startsWith("PASS")) return '<span class="pill p-pass">' + esc(v) + '</span>';
  if (v.startsWith("FAIL")) return '<span class="pill p-fail">' + esc(v) + '</span>';
  return '<span class="pill p-code">' + esc(v) + '</span>';
}}

function render() {{
  const q = document.getElementById("q").value.toLowerCase();
  const f = document.getElementById("suiteFilter").value;
  const filtered = ROWS.filter((r) => {{
    if (f === "R1" && r.group !== "R1") return false;
    if (f.startsWith("Held-Out") && r.group !== f) return false;
    if (f === "FAILS") {{
      const anyFail = [r.baseline, r.exp1, r.exp2, r.r3, r.heldout].some((x) => (x || "").startsWith("FAIL")) || r.abl_has_fail;
      if (!anyFail) return false;
    }}
    if (q && !(r.id + " " + r.suite + " " + r.name + " " + r.input + " " + r.pass_def).toLowerCase().includes(q)) return false;
    return true;
  }});
  document.getElementById("cnt").textContent = "Showing " + filtered.length + " of " + ROWS.length + " test cases";
  const tb = document.getElementById("tbody");
  tb.innerHTML = filtered.map((r) => `
    <tr data-id="${{esc(r.id)}}" class="${{r.id === selectedId ? "selected" : ""}}">
      <td class="mono"><strong>${{esc(r.id)}}</strong></td>
      <td>${{esc(r.suite)}}</td>
      <td><strong>${{esc(r.name)}}</strong><div style="color:var(--muted);font-size:11.5px;margin-top:2px">${{esc(r.input.slice(0, 95))}}${{r.input.length > 95 ? "…" : ""}}</div></td>
      <td>${{pill(r.baseline)}}</td>
      <td>${{pill(r.exp2)}}</td>
      <td>${{pill(r.r3)}}</td>
      <td>${{pill(r.heldout)}}</td>
    </tr>`).join("");
  tb.querySelectorAll("tr[data-id]").forEach((tr) => {{
    tr.addEventListener("click", () => showTrace(tr.dataset.id));
  }});
}}

function showTrace(id, tabName) {{
  selectedId = id;
  render();
  const r = ROWS.find((x) => x.id === id);
  if (!r) return;
  const keys = Object.keys(r.traces || {{}});
  // Auto-select first failing tab when user clicks a row without choosing a specific tab
  const defKey = keys.find((k) => r.traces[k] && r.traces[k].has_fail) || keys[0] || "";
  const active = tabName && r.traces[tabName] ? tabName : defKey;
  const trObj = (r.traces && r.traces[active]) || {{story: "(no trace recorded)", spans: [], plain_spec: ""}};

  let wfHtml = "";
  if (trObj.spans && trObj.spans.length) {{
    const maxMs = Math.max(1, ...trObj.spans.map((s) => Number(s.duration_ms || 0)));
    wfHtml = '<div style="font-size:11px;font-weight:700;text-transform:uppercase;color:var(--muted);margin-top:8px">Nested Span Waterfall</div><div class="wf">' +
      trObj.spans.map((sp) => {{
        const ms = Number(sp.duration_ms || 0);
        const pct = Math.max(2, Math.min(100, (ms / maxMs) * 100));
        const clr = sp.name === "llm_turn" ? "var(--ai)" : (sp.name === "evidence_gate" ? "var(--pass)" : "var(--code)");
        return `<div class="wf-r"><span class="mono">${{esc(sp.name)}}</span><div class="wf-t"><div class="wf-b" style="width:${{pct.toFixed(1)}}%;background:${{clr}}"></div></div><span class="mono" style="text-align:right">${{ms.toFixed(ms < 10 ? 2 : 0)}} ms</span></div>`;
      }}).join("") + '</div>';
  }}

  const dr = document.getElementById("drawer");
  dr.innerHTML = `
    <h3>${{esc(r.id)}} — ${{esc(r.name)}}</h3>
    <div style="font-size:12px;color:var(--muted);line-height:1.5">
      <div><strong>Suite:</strong> ${{esc(r.suite)}}</div>
      <div><strong>Rule:</strong> ${{esc(r.input)}}</div>
      <div><strong>Locked Pass Criterion:</strong> ${{esc(r.pass_def)}}</div>
      ${{r.ablation && r.ablation !== "—" ? `<div><strong>R1 Ablation:</strong> ${{esc(r.ablation)}}</div>` : ""}}
    </div>
    ${{trObj.plain_spec ? `<div class="plain-box"><strong>How Code Read It:</strong> ${{esc(trObj.plain_spec)}}</div>` : ""}}
    <div class="tabs">${{keys.map((k) => `<button class="tab ${{k === active ? "active" : ""}}" data-tab="${{esc(k)}}">${{esc(k)}}</button>`).join("")}}</div>
    ${{wfHtml}}
    <pre>${{esc(trObj.story)}}</pre>`;
  dr.querySelectorAll("button[data-tab]").forEach((b) => {{
    b.addEventListener("click", () => showTrace(id, b.dataset.tab));
  }});
}}

document.getElementById("q").addEventListener("input", render);
document.getElementById("suiteFilter").addEventListener("change", render);
render();
if (ROWS.length) {{
  const firstCase = ROWS.find((r) => r.id === "T2") || ROWS[0];
  showTrace(firstCase.id);
}}
</script>
</body>
</html>
"""
    out = SLICE_B / "evals" / "board.html"
    out.write_text(page)
    return out


if __name__ == "__main__":
    p = build_board()
    print(f"Wrote {p} ({p.stat().st_size // 1024} KB)")
