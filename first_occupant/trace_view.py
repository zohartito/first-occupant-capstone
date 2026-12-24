"""R8 readable trace story viewer, nested span waterfall, and plain-English spec explainer + mirror check (<=250 lines)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .conditions import in_words
from .tools import run_check

SLICE_B = Path(__file__).resolve().parent.parent
_METRIC_PLAIN = {
    "nominal_sf": "centerline room area (ft²)", "clear_sf": "clear floor area inside finished walls (ft²)",
    "free_sf": "free floor area after fixed furniture (ft²)", "min_clear_side_ft": "shorter clear room side (ft)",
    "max_clear_side_ft": "longer clear room side (ft)", "queen_fits": "fits a queen bed + 2 ft aisle",
    "two_singles_fits": "fits two single beds + aisle", "total_units": "total apartments on site",
    "max_height_ft": "highest building elevation (ft)", "min_trash_sf": "smallest trash room across buildings (ft²)",
    "a1_trash_sf": "Building A1 trash room area (ft²)", "d_trash_sf": "Building D trash room area (ft²)",
    "a1_mail_sf": "Building A1 mail room (ft²)", "d_mail_sf": "Building D mail room (ft²)",
    "min_mail_sf": "smallest mail room (ft²)", "a1_laundry_sf": "Building A1 laundry (ft²)",
    "d_laundry_sf": "Building D laundry (ft²)", "min_laundry_sf": "smallest laundry room (ft²)",
    "amenity_min_sf": "smallest amenity space (ft²)", "amenity_count": "amenity spaces count",
    "education_sf": "educational floor area (ft²)", "bcc_share_pct": "affordable BCC unit share (%)",
    "a1_elevators": "Building A1 elevators", "d_elevators": "Building D elevators",
    "max_elevators_per_building": "max elevators in any building", "min_egress_routes_per_building": "min egress stairs per building",
    "a1_egress_stairs": "Building A1 egress stairs", "d_egress_stairs": "Building D egress stairs",
    "bike_room_sf": "bike room area (ft²)", "open_space_sf": "open outdoor space (ft²)", "open_space_pct": "open space share (%)",
    "unit_type_count": "distinct apartment types", "bcc_units": "affordable BCC units", "bcc_2plus_br_units": "2+ bedroom BCC units",
    "homes_reaching_lift": "homes reaching elevator", "max_door_to_lift_ft": "longest door-to-lift walk (ft)",
    "max_door_to_lift_turns": "max turns from door to lift", "max_uncued_route_stretch_ft": "longest uncued corridor stretch (ft)",
    "homes_with_continuous_egress_to_row": "homes with continuous street egress",
    "all_units_continuous_egress_to_row": "all homes have continuous egress to public street",
}
_OP_PLAIN = {">=": "at least", ">": "strictly over", "<=": "at most", "<": "strictly under", "==": "equal to"}


def _clause_plain(cl: dict[str, Any]) -> str:
    if "all_of" in cl: return "(" + " AND ".join(_clause_plain(c) for c in cl["all_of"]) + ")"
    if "any_of" in cl: return "(" + " OR ".join(_clause_plain(c) for c in cl["any_of"]) + ")"
    m, op, val = cl.get("metric", "?"), cl.get("op", "?"), cl.get("value")
    nm = _METRIC_PLAIN.get(m, m)
    if type(val) is bool: return f"{nm} is {'YES' if val else 'NO'}"
    return f"{nm} is {_OP_PLAIN.get(op, op)} {val}"


def explain_spec_plain(spec: dict[str, Any]) -> str:
    """Deterministically translate a compiled spec into one non-architect plain-English sentence."""
    scope = spec.get("applies_to", "target")
    mode = spec.get("mode", "pass_if")
    verb = "FLAG a" if mode == "flag_if" else "PASS a"
    other = "otherwise pass" if mode == "flag_if" else "flag when violated"
    covers = f" Covers only {in_words(spec['only'], scope)}." if spec.get("only") else ""
    return f"{verb} {scope} when {_clause_plain(spec)} ({other}).{covers}"


def compute_mirror_summary(review: dict[str, Any], version_data: dict[str, Any]) -> dict[str, Any]:
    """Compute opposite-reading count & polarity sanity warning for non-architect curation UX."""
    specs = review.get("specs_run") or []
    if not specs: return {"available": False}
    sp = specs[0]
    cur_mode = sp.get("mode", "pass_if")
    opp_mode = "pass_if" if cur_mode == "flag_if" else "flag_if"
    res_cur = run_check({**sp, "mode": cur_mode}, version_data, "exp-cur", validate=False, mode=cur_mode)
    res_opp = run_check({**sp, "mode": opp_mode}, version_data, "exp-opp", validate=False, mode=opp_mode)
    n_tot = int(res_cur.get("measured_count") or 0)
    n_fail = int(res_cur.get("fail_count") or 0)
    n_opp = int(res_opp.get("fail_count") or 0)
    warnings = []
    if n_tot >= 10 and n_fail > n_tot * 0.5:
        warnings.append(f"Polarity sanity notice: {n_fail}/{n_tot} ({round(100*n_fail/n_tot)}%) flagged — read the opposite way, {n_opp}/{n_tot} would fail.")
    if any(c.get("op") == "==" and c.get("metric") in ("total_units", "education_sf", "clear_sf", "nominal_sf", "free_sf") for c in (sp.get("all_of") or [sp])):
        warnings.append("Exact equality (==) used on a count or continuous area — confirm brief doesn't mean 'at least' or allow a tolerance.")
    return {"available": True, "plain_english": explain_spec_plain(sp), "mode": cur_mode,
            "covers": res_cur.get("covers"), "covers_out_of": res_cur.get("covers_out_of"),
            "measured_count": n_tot, "flagged_count": n_fail, "opposite_flagged_count": n_opp, "warnings": warnings}


def _resolve_records(target: str, case_id: str | None = None) -> list[tuple[str, dict[str, Any]]]:
    p = Path(target)
    if not p.exists():
        for cand in (SLICE_B / target, SLICE_B / "runs" / target / "trace.jsonl", SLICE_B / "runs" / target):
            if cand.exists(): p = cand; break
        else: raise FileNotFoundError(f"Trace target not found: {target}")
    if p.is_dir():
        if (p / "trace.jsonl").exists(): p = p / "trace.jsonl"
        else:
            jsons = sorted(p.glob("*.json"))
            if not jsons: raise FileNotFoundError(f"No trace.jsonl or review JSON found in {p}")
            p = jsons[0]
    if p.suffix == ".jsonl":
        out = []
        for idx, line in enumerate(p.read_text().splitlines(), 1):
            if not line.strip(): continue
            rec = json.loads(line)
            cid = rec.get("case_id") or f"line-{idx}"
            if case_id and cid.lower() != case_id.lower(): continue
            pflag = rec.get("passed")
            outcome = "PASS" if pflag is True else ("FAIL" if pflag is False else "unscored")
            out.append((f"{cid} ({rec.get('version', '?')}, {outcome})", rec.get("review", rec)))
        if not out: raise ValueError(f"No matching case_id={case_id!r} in {p}")
        return out
    doc = json.loads(p.read_text())
    if "reviews" in doc:
        return [(f"{rev.get('rule_id') or f'rule-{i}'} ({doc.get('version', '?')})", rev)
                for i, rev in enumerate(doc["reviews"], 1) if not case_id or str(rev.get("rule_id") or f"rule-{i}").lower() == case_id.lower()]
    return [(p.name, doc)]


def _short(obj: Any, limit: int = 220) -> str:
    txt = " ".join((obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)).split())
    return txt if len(txt) <= limit else txt[: limit - 3] + "..."


def format_review_story(header: str, rev: dict[str, Any]) -> str:
    """Format one review trace as a plain-English story with nested span timings (when recorded)."""
    spans = rev.get("spans") or []
    span_note = f"{len(spans)} timed spans" if spans else "tool/gate not timed separately"
    lines = [
        f"=== TRACE STORY: {header} ===",
        f"Version:   {rev.get('requested_version', rev.get('version'))} (resolved: {rev.get('version')}) | Model: {rev.get('model')} | Total: {rev.get('latency_s')}s ({span_note})",
        "1. WHAT YOU ASKED:", f"   {rev.get('rule_text')}",
    ]
    if rev.get("specs_run"):
        lines += ["", "   HOW CODE READ IT (deterministic):", f"   {explain_spec_plain(rev['specs_run'][0])}"]
    lines += ["", "2. MODEL TURNS & TOOL CALLS:"]
    llm_turns, tool_steps = rev.get("llm_trace") or [], rev.get("tool_trace") or []
    by_turn: dict[int, list[dict[str, Any]]] = {}
    for st in tool_steps: by_turn.setdefault(int(st.get("turn", 1)), []).append(st)
    if not llm_turns: lines.append("   (no LLM turns recorded — deterministic check)")
    for t in llm_turns:
        tn, usage = int(t.get("turn", 1)), t.get("usage") or {}
        tok = f"prompt={usage.get('prompt_tokens','?')}, completion={usage.get('completion_tokens','?')}" if usage else "usage=n/a"
        lines.append(f"   [Turn {tn} · {t.get('latency_s', '?')}s · {tok}]")
        if t.get("content"): lines.append(f"     Model text: {_short(t['content'], 240)}")
        for tc in (t.get("tool_calls") or []):
            lines.append(f"     Model called `{tc.get('function',{}).get('name')}` with: {_short(tc.get('function',{}).get('arguments'), 220)}")
        for st in by_turn.get(tn, []):
            res, tool = st.get("result") or {}, st.get("tool")
            if tool == "convert_units": summary = res.get("formula") or res.get("error") or _short(res)
            elif tool == "run_check":
                summary = f"VALIDATOR REJECTED: {res['error']}" if "error" in res else f"mode={res.get('mode','pass_if')}, measured={res.get('measured_count')}, pass={res.get('pass_count')}, fail={res.get('fail_count')}"
            else: summary = f"kind={res.get('kind','clarification')}, conflict={res.get('conflict')}, q={_short(res.get('question',''), 150)}"
            lines.append(f"     -> Code `{tool}` returned: {summary}")
    if spans:
        lines += ["", "   NESTED SPAN WATERFALL:"]
        for sp in spans: lines.append(f"   - {sp['name']:15s} | turn={sp.get('turn',0)} | {sp.get('duration_ms',0):8.2f} ms | status={sp.get('status')}")
    gate = rev.get("evidence_gate") or {}
    lines += [
        "", "3. EVIDENCE GATE (D3):",
        f"   Result: {'PASS' if gate.get('passed') else 'FAIL'} | checked={gate.get('checked_comments', 0)}, verified={gate.get('verified_comments', 0)}, dropped={gate.get('dropped_unmeasured', 0)}, missing={len(gate.get('missing_suppressed') or [])}",
        "", "4. FINAL OUTCOME:",
        f"   Status: `{rev.get('status')}` | Findings: {len(rev.get('findings') or [])} | Coverage: {rev.get('homes_measured')}/{rev.get('homes_total')} homes (unmeasured: {rev.get('unmeasured_homes')})",
    ]
    for lbl, key in (("Conversions", "conversion_notes"), ("Assumptions", "assumptions"), ("Injection warnings", "injection_warnings")):
        if rev.get(key): lines.append(f"   {lbl}: {'; '.join(rev[key])}")
    if rev.get("cannot_check_reason"): lines.append(f"   Cannot-check reason: {rev['cannot_check_reason']}")
    if rev.get("clarification_question"): lines.append(f"   Clarification asked: {rev['clarification_question']}")
    for f in (rev.get("findings") or [])[:8]:
        pm = f" [PRIOR MARK: {f['prior_mark']['mark'].upper()}]" if f.get("prior_mark") else ""
        lines.append(f"   - {f.get('comment')}{pm}")
    if len(rev.get("findings") or []) > 8: lines.append(f"   ... (+{len(rev['findings']) - 8} more findings)")
    return "\n".join(lines)


def render_trace_cli(target: str, *, case_id: str | None = None, show_all: bool = False) -> str:
    recs = _resolve_records(target, case_id=case_id)
    chosen = recs if (show_all or case_id) else recs[:1]
    out = [format_review_story(hdr, rev) for hdr, rev in chosen]
    if not show_all and not case_id and len(recs) > 1:
        out.append(f"\n(Showing 1 of {len(recs)} traces in {target}. Pass --case <ID> or --all to view others.)")
    return "\n\n".join(out)
