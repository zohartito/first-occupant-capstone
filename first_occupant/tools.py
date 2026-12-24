"""Deterministic measuring tools, unit converter, semantic guards, and strict D3 evidence gate."""
from __future__ import annotations

import math
import re
from typing import Any

OPS = {
    ">=": lambda a, b: type(a) in (int, float) and type(b) in (int, float) and a >= b - 1e-6,
    ">": lambda a, b: type(a) in (int, float) and type(b) in (int, float) and a > b + 1e-6,
    "<=": lambda a, b: type(a) in (int, float) and type(b) in (int, float) and a <= b + 1e-6,
    "<": lambda a, b: type(a) in (int, float) and type(b) in (int, float) and a < b - 1e-6,
    "==": lambda a, b: (abs(a - b) <= 1e-6) if (type(a) in (int, float) and type(b) in (int, float)) else (type(a) is type(b) and a == b),
}
ROOM_METRICS = {
    "nominal_sf": "ft2", "clear_sf": "ft2", "free_sf": "ft2",
    "min_clear_side_ft": "ft", "max_clear_side_ft": "ft", "queen_fits": "bool", "two_singles_fits": "bool",
}
BUILDING_METRICS = {
    "total_units": "units", "unit_type_count": "types", "bcc_units": "units", "bcc_2plus_br_units": "units",
    "bcc_share_pct": "%", "max_height_ft": "ft", "a1_elevators": "elevators", "d_elevators": "elevators",
    "max_elevators_per_building": "elevators", "a1_egress_stairs": "stairs", "d_egress_stairs": "stairs",
    "min_egress_routes_per_building": "routes", "education_sf": "ft2", "amenity_count": "spaces",
    "amenity_min_sf": "ft2", "a1_trash_sf": "ft2", "d_trash_sf": "ft2", "min_trash_sf": "ft2",
    "a1_mail_sf": "ft2", "d_mail_sf": "ft2", "min_mail_sf": "ft2", "a1_laundry_sf": "ft2",
    "d_laundry_sf": "ft2", "min_laundry_sf": "ft2", "bike_room_sf": "ft2", "open_space_sf": "ft2",
    "open_space_pct": "%", "homes_reaching_lift": "homes", "max_door_to_lift_ft": "ft",
    "max_door_to_lift_turns": "turns", "max_uncued_route_stretch_ft": "ft",
    "homes_with_continuous_egress_to_row": "homes", "all_units_continuous_egress_to_row": "bool",
}
_MIN_AGGS = {"min_trash_sf", "min_mail_sf", "min_laundry_sf", "min_egress_routes_per_building", "amenity_min_sf"}
_MAX_AGGS = {"max_elevators_per_building"}
_LENGTH_TO_FT = {"ft": 1.0, "feet": 1.0, "foot": 1.0, "'": 1.0, "in": 1 / 12, "inch": 1 / 12, "inches": 1 / 12, "yd": 3.0, "yard": 3.0, "yards": 3.0,
                 "m": 1 / 0.3048, "meter": 1 / 0.3048, "meters": 1 / 0.3048, "metre": 1 / 0.3048, "metres": 1 / 0.3048,
                 "cm": 1 / 30.48, "centimeter": 1 / 30.48, "centimeters": 1 / 30.48, "centimetre": 1 / 30.48, "centimetres": 1 / 30.48,
                 "mm": 1 / 304.8, "millimeter": 1 / 304.8, "millimeters": 1 / 304.8, "millimetre": 1 / 304.8, "millimetres": 1 / 304.8}
_AREA_TO_FT2 = {"ft2": 1.0, "sf": 1.0, "sqft": 1.0, "sq_ft": 1.0, "ft^2": 1.0, "ft²": 1.0, "sq ft": 1.0, "square foot": 1.0, "square feet": 1.0,
                **{k: 10.763910416709722 for k in ("m2", "sqm", "sq_m", "m^2", "m²", "sq m", "square meter", "square meters", "square metre", "square metres")}}
_FRACS = {"¼": 0.25, "½": 0.5, "¾": 0.75, "⅛": 0.125, "⅜": 0.375, "⅝": 0.625, "⅞": 0.875}


def _parse_feet_inches(text: str) -> float | None:
    s = text.strip().replace("′", "'").replace("″", '"').replace("’", "'").replace("”", '"')
    for ch, val in _FRACS.items():
        s = re.sub(rf"(\d)\s*{ch}", lambda m, v=val: str(float(m.group(1)) + v), s).replace(ch, str(val))
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*(?:'|ft|feet|foot)\s*[-\s]*(\d+(?:\.\d+)?)(?:\s+(\d+)/(\d+))?\s*(?:\"|in|inch|inches)?\s*$", s, re.I)
    return (float(m.group(1)) + (float(m.group(2)) + (float(m.group(3)) / float(m.group(4)) if m.group(3) else 0.0)) / 12.0) if m else None


def convert_units(value: Any, from_unit: str, to_unit: str, tool_call_id: str = "cu-0") -> dict[str, Any]:
    """Deterministic unit arithmetic (including compound feet-inches strings); code owns every factor."""
    fu, tu = str(from_unit).strip().lower(), str(to_unit).strip().lower()
    if isinstance(value, str):
        if (ft_val := _parse_feet_inches(value)) is not None and tu in _LENGTH_TO_FT:
            out = round(ft_val / _LENGTH_TO_FT[tu], 6)
            return {"tool_call_id": tool_call_id, "value": value, "from_unit": "ft_in", "to_unit": tu,
                    "factor": round(1.0 / _LENGTH_TO_FT[tu], 7), "converted_value": out, "formula": f"{value} = {out} {tu}"}
        try: num = float(value.replace(",", ""))
        except ValueError: return {"tool_call_id": tool_call_id, "error": f"Non-numeric value {value!r} for convert_units"}
    elif type(value) in (int, float) and math.isfinite(float(value)):
        num = float(value)
    else:
        return {"tool_call_id": tool_call_id, "error": f"Invalid numeric value {value!r} for convert_units"}
    for table in (_AREA_TO_FT2, _LENGTH_TO_FT):
        if fu in table and tu in table:
            factor = table[fu] / table[tu]; out = round(num * factor, 4)
            return {"tool_call_id": tool_call_id, "value": num, "from_unit": fu, "to_unit": tu, "factor": round(factor, 7), "converted_value": out, "formula": f"{num:g} {fu} * {factor:.7f} = {out} {tu}"}
    return {"tool_call_id": tool_call_id, "error": f"Unsupported unit conversion: {from_unit} -> {to_unit}"}

def eval_clause(clause: dict[str, Any], target: dict[str, Any], allowed: dict[str, str]) -> tuple[bool | None, list[dict[str, Any]]]:
    """Evaluate simple or nested all_of/any_of clauses; prunes false siblings from satisfied any_of branches."""
    if "any_of" in clause:
        sub = [eval_clause(c, target, allowed) for c in clause["any_of"]]; vs = [v for v, _ in sub]
        return (True, [e for v, es in sub if v is True for e in es]) if True in vs else ((None if None in vs else False), [e for _, es in sub for e in es])
    if "all_of" in clause:
        sub = [eval_clause(c, target, allowed) for c in clause["all_of"]]; vs = [v for v, _ in sub]
        return (False, [e for v, es in sub if v is False for e in es]) if False in vs else ((None if None in vs else True), [e for _, es in sub for e in es])
    metric, op, val = clause.get("metric"), clause.get("op"), clause.get("value")
    if metric not in allowed or op not in OPS: return None, []
    if (measured := target.get(metric)) is None:  # no exact count, but the most it can be may still settle the rule
        if (limit := target.get(f"{metric}_at_most")) is None: return None, []
        within = OPS[">=" if op == "==" else op](limit, val)
        if within != (op in ("<", "<=")): return None, []
        return within, [{"metric": metric, "op": op, "threshold": val, "value": limit, "at_most": True, "unit": allowed[metric], "passed": within}]
    passed = OPS[op](measured, val)
    return passed, [{"metric": metric, "op": op, "threshold": val, "value": measured, "unit": allowed[metric], "passed": passed}]


def _interval_empty(bounds: dict[str, list[Any]]) -> str | None:
    for m, (lo, li, hi, hi_i) in bounds.items():
        if lo > hi + 1e-6 or (abs(lo - hi) <= 1e-6 and not (li and hi_i)):
            return f"Contradictory bounds on {m!r}: no value satisfies all_of clauses"
    for lo_m, hi_m in (("min_clear_side_ft", "max_clear_side_ft"), ("free_sf", "clear_sf"), ("clear_sf", "nominal_sf")):
        if lo_m in bounds and hi_m in bounds:
            lo, li, hi, hi_i = bounds[lo_m][0], bounds[lo_m][1], bounds[hi_m][2], bounds[hi_m][3]
            if lo > hi + 1e-6 or (abs(lo - hi) <= 1e-6 and not (li and hi_i)):
                return f"Impossible cross-field bounds: {lo_m} cannot exceed {hi_m}"
    return None


def _apply_bound(bounds: dict[str, list[Any]], bools: dict[str, set[bool]], c: dict[str, Any], allowed: dict[str, str]) -> str | None:
    m, op, v = c.get("metric"), c.get("op"), c.get("value")
    if m not in allowed: return None
    if allowed[m] == "bool":
        bools.setdefault(m, set()).add(bool(v))
        return f"Contradictory boolean bounds on {m!r}" if len(bools[m]) > 1 else None
    lo, li, hi, hi_i = bounds.get(m, [float("-inf"), False, float("inf"), False]); fv = float(v)
    if op in (">=", ">", "=="):
        inc = op != ">"
        if fv > lo: lo, li = fv, inc
        elif abs(fv - lo) <= 1e-9: li = li and inc
    if op in ("<=", "<", "=="):
        inc = op != "<"
        if fv < hi: hi, hi_i = fv, inc
        elif abs(fv - hi) <= 1e-9: hi_i = hi_i and inc
    bounds[m] = [lo, li, hi, hi_i]; return _interval_empty(bounds)

def _check_all_of_satisfiable(clauses: list[dict[str, Any]], allowed: dict[str, str], p_b: dict[str, list[Any]] | None = None, p_bool: dict[str, set[bool]] | None = None) -> str | None:
    bounds, bools, nested_any = {k: list(v) for k, v in (p_b or {}).items()}, {k: set(v) for k, v in (p_bool or {}).items()}, []
    for c in clauses:
        if "all_of" in c:
            if err := _check_all_of_satisfiable(c["all_of"], allowed, bounds, bools): return err
            for leaf in c["all_of"]:
                if "metric" in leaf and (e := _apply_bound(bounds, bools, leaf, allowed)): return e
        elif "any_of" in c: nested_any.append(c["any_of"])
        elif err := _apply_bound(bounds, bools, c, allowed): return err
    for disj in nested_any:
        if all(_check_all_of_satisfiable([br], allowed, bounds, bools) is not None for br in disj):
            return "Contradictory bounds: every branch of nested any_of contradicts parent all_of bounds"
    return None


def _validate_spec(clause: dict[str, Any], allowed: dict[str, str], mode: str = "pass_if") -> str | None:
    if not isinstance(clause, dict) or sum(k in clause for k in ("any_of", "all_of", "metric")) != 1:
        return "Clause must define exactly one of metric, all_of, or any_of"
    if "any_of" in clause:
        if not isinstance(clause["any_of"], list) or not clause["any_of"]: return "Empty any_of clause"
        return next((e for c in clause["any_of"] if (e := _validate_spec(c, allowed, mode))), None)
    if "all_of" in clause:
        if not isinstance(clause["all_of"], list) or not clause["all_of"]: return "Empty all_of clause"
        return next((e for c in clause["all_of"] if (e := _validate_spec(c, allowed, mode))), None) or _check_all_of_satisfiable(clause["all_of"], allowed)
    metric, op, val = clause.get("metric"), clause.get("op"), clause.get("value")
    if metric not in allowed: return f"Unknown/unsupported metric {metric!r}"
    if op not in OPS: return f"Unsupported operator {op!r}"
    if allowed[metric] == "bool":
        if type(val) is not bool: return f"Boolean metric {metric!r} requires bool threshold, got {val!r}"
        return None if op == "==" else f"Boolean metric {metric!r} requires '==', got {op!r}"
    if type(val) not in (int, float) or not math.isfinite(float(val)):
        return f"Numeric metric {metric!r} requires finite numeric threshold, got {val!r}"
    fv = float(val)
    if (mode == "pass_if" and ((op == ">=" and fv <= 0) or (op == ">" and fv < 0))) or (mode == "flag_if" and ((op == "<" and fv <= 0) or (op == "<=" and fv < 0))):
        return f"Vacuous always-true check on non-negative metric {metric!r} ({op} {val})"
    if metric in _MIN_AGGS and ((mode == "pass_if" and op in ("<", "<=")) or (mode == "flag_if" and op in (">", ">="))):
        return f"Wrong-direction aggregate: {metric!r} is a cross-building minimum and cannot verify an upper bound (use a1_*/d_*)"
    if metric in _MAX_AGGS and ((mode == "pass_if" and op in (">", ">=")) or (mode == "flag_if" and op in ("<", "<="))):
        return f"Wrong-direction aggregate: {metric!r} is a cross-building maximum and cannot verify a lower bound (use a1_*/d_*)"
    return None


def run_check(spec: dict[str, Any], version_data: dict[str, Any], tool_call_id: str = "rc-0", *, validate: bool = True, mode: str = "pass_if") -> dict[str, Any]:
    """Execute a compiled check spec deterministically (mode='pass_if' flags False; mode='flag_if' flags True)."""
    eff_mode = str(spec.get("mode") or mode or "pass_if").strip().lower()
    if eff_mode not in ("pass_if", "flag_if"):
        return {"tool_call_id": tool_call_id, "error": f"Unsupported mode={eff_mode!r}", "findings": [], "verdicts": {}}
    scope, ver = spec.get("applies_to"), version_data.get("version", "unknown")
    if scope in ("bedroom", "playroom"): allowed, targets = ROOM_METRICS, [r for r in version_data.get("rooms", []) if r.get("type") == scope]
    elif scope == "building": allowed, targets = BUILDING_METRICS, [{"id": "building", **version_data.get("building", {})}]
    else: return {"tool_call_id": tool_call_id, "error": f"Unsupported scope applies_to={scope!r}", "findings": [], "verdicts": {}}
    if validate and (err := _validate_spec(spec, allowed, eff_mode)): return {"tool_call_id": tool_call_id, "error": err, "findings": [], "verdicts": {}}
    if validate and not targets: return {"tool_call_id": tool_call_id, "error": f"No {scope} targets found in version {ver}", "findings": [], "verdicts": {}}
    verdicts, findings = {}, []
    for t in targets:
        raw_res, ev = eval_clause(spec, t, allowed)
        passed = None if raw_res is None else (not raw_res if eff_mode == "flag_if" else raw_res)
        flagged_ev = [e for e in ev if (e["passed"] if eff_mode == "flag_if" else not e["passed"])] or ev
        lead = flagged_ev[0] if flagged_ev else {"metric": "check", "op": "?", "threshold": None, "value": None, "unit": ""}
        tid = t["id"] if scope != "building" else f"building:{lead['metric']}"
        verdicts[tid] = passed
        if passed is False:
            num_ctx = ({k: t[k] for k in ("nominal_sf", "clear_sf", "free_sf", "min_clear_side_ft", "max_clear_side_ft") if k in t}
                       if scope != "building" else {lead["metric"] + ("_at_most" if lead.get("at_most") else ""): lead["value"], **({"homes_with_continuous_egress_to_row": t["homes_with_continuous_egress_to_row"]} if type(lead["value"]) is bool and "homes_with_continuous_egress_to_row" in t else {})})
            lbl = "flag_if" if eff_mode == "flag_if" else "req"
            detail = "; ".join(f"{e['metric']}={'at most ' if e.get('at_most') else ''}{e['value']} {e['unit']} ({lbl} {e['op']} {e['threshold']})" for e in flagged_ev)
            findings.append({"id": tid, "target_type": scope, "version": ver, "home": t.get("home"), "room": t.get("room"),
                             "metric": lead["metric"], "op": lead["op"], "threshold": lead["threshold"], "value": lead["value"],
                             "unit": lead["unit"], "mode": eff_mode, "evidence": flagged_ev, "numeric_context": num_ctx,
                             "tool_call_id": tool_call_id, "comment": f"{tid} {'flagged' if eff_mode == 'flag_if' else 'failed'}: {detail}"})
    cannot_eval = sum(1 for v in verdicts.values() if v is None)
    if validate and targets and cannot_eval == len(targets):
        return {"tool_call_id": tool_call_id, "error": f"Metric value missing on all {len(targets)} targets", "findings": [], "verdicts": {}}
    return {"tool_call_id": tool_call_id, "version": ver, "applies_to": scope, "mode": eff_mode, "spec": spec,
            "measured_count": len(targets), "pass_count": sum(1 for v in verdicts.values() if v is True),
            "fail_count": sum(1 for v in verdicts.values() if v is False), "cannot_eval_count": cannot_eval,
            "homes_measured": version_data.get("homes_measured"), "homes_total": version_data.get("homes_total"),
            "unmeasured_homes": version_data.get("unmeasured_homes", []), "verdicts": verdicts, "findings": findings}


def evidence_gate(review: dict[str, Any]) -> dict[str, Any]:
    """D3 Evidence Gate: 1:1 provenance join of every finding to code-returned run_check values; 0 suppression or duplicates."""
    valid_shape = isinstance(review, dict) and isinstance(review.get("findings"), list) and isinstance(review.get("tool_trace"), list)
    tool_map: dict[tuple[str, str], dict[str, Any]] = {}
    for step in (review.get("tool_trace") or [] if isinstance(review, dict) else []):
        if step.get("tool") == "run_check" and isinstance(step.get("result"), dict) and step["result"].get("tool_call_id"):
            cid = step["result"]["tool_call_id"]
            for f in step["result"].get("findings", []): tool_map[(cid, f["id"])] = f
    verified, seen_keys, dropped = [], set(), 0
    for f in (review.get("findings") or [] if isinstance(review, dict) else []):
        key = (f.get("tool_call_id", ""), f.get("id", ""))
        src = tool_map.get(key)
        has_val = type(f.get("value")) is bool or (isinstance(f.get("numeric_context"), dict) and any(type(v) in (int, float) for v in f["numeric_context"].values()))
        if src and key not in seen_keys and has_val and all(src.get(k) == f.get(k) for k in ("version", "home", "room", "metric", "op", "threshold", "value", "unit", "numeric_context", "comment", "evidence")):
            verified.append(f); seen_keys.add(key)
        else: dropped += 1
    missing = sorted(f"{cid}:{fid}" for (cid, fid) in (set(tool_map) - seen_keys))
    res = {"passed": valid_shape and dropped == 0 and not missing, "checked_comments": len(verified) + dropped,
           "verified_comments": len(verified), "dropped_unmeasured": dropped, "missing_suppressed": missing}
    if isinstance(review, dict):
        review["findings"], review["evidence_gate"] = verified, res
    return res
