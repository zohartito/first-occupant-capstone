"""What a review found, in plain words, so that every screen says the same thing (<=250 lines).

The words come from the checks' own results, never from the AI. Only its questions and stated assumptions are quoted, with field names in plain words.
"""
from __future__ import annotations

import re
from typing import Any

from .comparisons import KEPT
from .tools import BUILDING_METRICS, ROOM_METRICS, eval_clause, run_check

NAMES = {
    "nominal_sf": "floor area to the wall centerlines", "clear_sf": "clear floor area", "free_sf": "floor area free of fixed furniture",
    "min_clear_side_ft": "shorter side", "max_clear_side_ft": "longer side", "queen_fits": "queen bed fit", "two_singles_fits": "fit of two single beds",
    "total_units": "number of homes", "unit_type_count": "number of home types", "bcc_units": "number of BCC homes",
    "bcc_2plus_br_units": "number of BCC homes with two or more bedrooms", "bcc_share_pct": "share of homes for BCC families", "max_height_ft": "building height",
    "a1_elevators": "number of elevators in Building A1", "d_elevators": "number of elevators in Building D", "max_elevators_per_building": "largest number of elevators in one building",
    "a1_egress_stairs": "number of exit stairs in Building A1", "d_egress_stairs": "number of exit stairs in Building D",
    "min_egress_routes_per_building": "smallest number of exit routes in one building", "education_sf": "education space", "amenity_count": "number of amenity spaces",
    "amenity_min_sf": "smallest amenity space", "a1_trash_sf": "Building A1 trash room", "d_trash_sf": "Building D trash room", "min_trash_sf": "smallest trash room",
    "a1_mail_sf": "Building A1 mail room", "d_mail_sf": "Building D mail room", "min_mail_sf": "smallest mail room", "a1_laundry_sf": "Building A1 laundry room",
    "d_laundry_sf": "Building D laundry room", "min_laundry_sf": "smallest laundry room", "bike_room_sf": "bike room", "open_space_sf": "open outdoor space",
    "open_space_pct": "open space share of net floor area", "homes_reaching_lift": "number of homes that can reach an elevator",
    "max_door_to_lift_ft": "longest walk from a door to the elevator", "max_door_to_lift_turns": "largest number of turns on the way to the elevator",
    "max_uncued_route_stretch_ft": "longest stretch of corridor without a cue", "homes_with_continuous_egress_to_row": "number of homes with an unbroken way to the street",
    "all_units_continuous_egress_to_row": "unbroken way from every home to the street",
}
YES_NO = {"queen_fits": ("a queen bed fits", "no queen bed fits"), "two_singles_fits": ("two single beds fit", "two single beds do not fit"),
           "all_units_continuous_egress_to_row": ("every home has an unbroken way to the street", "not every home has an unbroken way to the street")}
_LIMIT = {">=": "at least", ">": "more than", "<=": "at most", "<": "less than", "==": "exactly"}
_UNITS = {**ROOM_METRICS, **BUILDING_METRICS}
_PER_BUILDING = {"min_trash_sf": "trash_sf", "min_mail_sf": "mail_sf", "min_laundry_sf": "laundry_sf", "min_egress_routes_per_building": "egress_stairs", "max_elevators_per_building": "elevators"}
_NO_CHECK = "The AI did not write a check that could run."
_CODE_SAYS = tuple((re.compile(pattern), said) for pattern, said in (  # the measuring code's own refusals, for a reader who doesn't write checks
    (r"Unknown/unsupported metric '(\w+)'", lambda m: f"The saved data has no measurement for {plainly(m[1])}."),
    (r"The measured value of (\w+) \(at most ([\d.]+)\) is missing in (\S+)\.", lambda m: f"The saved data for {m[3]} has no exact value for the {plainly(m[1])}, only that it is at most {m[2]}."),
    (r"The measured value of ([^.]+?) is missing in (\S+)\.", lambda m: f"The saved data for {m[2]} has no value for the {' or the '.join(plainly(name) for name in m[1].split(', '))}."),
    (r"No (\w+) targets found in version \S+", r"This version has no \1s."),
    (r"Wrong-direction aggregate: .*?\(use a1_\*/d_\*\)", "The saved number is only the smallest or largest of the two buildings, so it can't show this for both."),
    (r"Vacuous always-true check on non-negative metric '\w+' \([^)]*\)", "This rule could never fail."),
    (r"(?:Contradictory (?:boolean )?bounds on '\w+'(?:: no value satisfies all_of clauses)?|Contradictory bounds: every branch of nested any_of contradicts parent all_of bounds|Impossible cross-field bounds: \w+ cannot exceed \w+)",
     "No room or building could meet every part of this rule."),
    (r"(?:Unsupported (?:scope applies_to|mode)=(?:'[^']*'|\w+)|Unsupported (?:operator|tool) (?:'[^']*'|\w+)|Unknown/unsupported metric None|Clause must define exactly one of metric, all_of, or any_of|Empty (?:any|all)_of clause"
     r"|(?:Boolean|Numeric) metric '\w+' requires (?:bool threshold|finite numeric threshold|'=='), got (?:'[^']*'|\S+)|Unparseable model reply \(finish_reason=\w+\)|The check had a part the code doesn't know: [\w, ]+\.)", _NO_CHECK),
))
_ROOM = {"BED": "main bedroom", "BED2": "second bedroom", "MICRO BEDROOM": "micro bedroom", "PLAYROOM": "playroom"}


# ---------- numbers and limits ----------
def _number(value: float, digits: int = 1) -> str:
    text = f"{value:,.{digits}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def _amount(metric: str, value: float, digits: int = 1) -> str:
    return _number(value, digits) + {"ft2": " ft²", "ft": " ft", "%": "%"}.get(_UNITS.get(metric, ""), "")


def _digits(value: float, limit: float) -> int:
    """Enough decimals to show on which side of the limit the value is: 119.96 against 120, not "120"."""
    side = lambda a, b: (a > b) - (a < b)
    return next((d for d in (1, 2) if side(round(value, d), round(limit, 2)) == side(value, limit)), 3)


def measured(e: dict[str, Any]) -> str:
    return ("at most " if e.get("at_most") else "") + _amount(e["metric"], e["value"], _digits(e["value"], e["threshold"]))


def _limit(e: dict[str, Any]) -> str:
    limit = e["threshold"] if "threshold" in e else e["value"]
    return f"{_LIMIT.get(e['op'], e['op'])} {_amount(e['metric'], limit, max(2, _digits(e['value'], limit)))}"


def against(e: dict[str, Any], flag: bool) -> str:
    return f"{'flagged when' if flag else 'needs'} {_limit(e)}"


def gap(e: dict[str, Any]) -> str | None:
    by, feet = abs(e["value"] - e["threshold"]), _UNITS.get(e["metric"]) == "ft"
    if e.get("at_most") or by < 1e-6: return None if e.get("at_most") or e["op"] == "==" else "right at the limit"
    much = f"{_number(by * 12)} in" if feet and by < 1 else _amount(e["metric"], by, 1 if by >= 0.1 else 3).replace("%", " points")
    return f"{much} " + ("to spare" if e["passed"] else "over" if e["value"] > e["threshold"] else "short")


def clause(spec: dict[str, Any]) -> str:
    """A check's test, as in "the clear floor area is at least 120 ft² and either a queen bed fits or two single beds fit"."""
    if "all_of" in spec: return " and ".join(clause(c) for c in spec["all_of"])
    if "any_of" in spec: return ("either " if len(spec["any_of"]) > 1 else "") + " or ".join(f"({clause(c)})" if "all_of" in c else clause(c) for c in spec["any_of"])
    if spec["metric"] in YES_NO: return YES_NO[spec["metric"]][not spec["value"]]
    return f"the {NAMES.get(spec['metric'], plainly(spec['metric']))} is {_limit(spec)}"


def cannot_both(first: dict[str, Any], second: dict[str, Any]) -> str:
    """The question to ask when no room or building could pass both checks."""
    if "metric" in first and first["metric"] == second.get("metric") and first["metric"] not in YES_NO:
        return f"The {NAMES[first['metric']]} can't be both {_limit(first)} and {_limit(second)}. Which did you mean?"
    return f"These can't both be true: {clause(first)}, and {clause(second)}. Which did you mean?"


def plainly(text: Any) -> str:
    """The AI's own sentence, or the code's refusal, without code words."""
    said = str(text or "")
    for pattern, plain in _CODE_SAYS: said = pattern.sub(plain, said)
    said = re.sub(r"\s*\([^()]*[a-z0-9]_[a-z][^()]*\)", "", said)  # a list of field names in parentheses
    word = lambda m: NAMES.get(m[1]) or re.sub(r"_(?:ft|sf|pct)$", "", m[1]).replace("_", " ")
    said = re.sub(r"[`'\"]?\b([a-z][a-z0-9]*(?:_[a-z0-9]+)+)\b[`'\"]?", word, said)
    return re.sub(r"\bft2\b", "ft²", re.sub(r"\bm2\b", "m²", re.sub(r"\bschema\b", "saved data", said))).strip()


# ---------- who the checks covered ----------
def groups(specs: list[dict[str, Any]], version_data: dict[str, Any]) -> list[dict[str, Any]]:
    """Each set of rooms the checks covered, or the building, with a verdict for each. A room passes only if it passes every check on it."""
    found: dict[tuple[str, str], dict[str, Any]] = {}
    for spec in specs:
        res = run_check(spec, version_data, validate=False)
        if "error" in res: raise ValueError(res["error"])
        scope, words, flag = res["applies_to"], res.get("covers") or f"{res['applies_to']}s", res["mode"] == "flag_if"
        group = found.setdefault((scope, words), {"scope": scope, "words": words, "flag": flag, "out_of": res.get("covers_out_of"), "verdicts": {}, "evidence": [], "readings": []})
        group["flag"] = group["flag"] and flag
        group["readings"].append(f"{first_up(_phrase(scope, words))} {('is' if scope == 'building' else 'are') + ' flagged' if flag else 'passes' if scope == 'building' else 'pass'} when {clause(spec)}.")
        for tid, ok in res["verdicts"].items():
            tid = "building" if scope == "building" else tid
            group["verdicts"][tid] = min(group["verdicts"].get(tid, True), ok, key=(False, None, True).index)
        if scope == "building":
            shown = res["findings"][0]["evidence"] if res["findings"] else eval_clause(spec, version_data.get("building", {}), BUILDING_METRICS)[1]
            group["evidence"] += [{**e, "passed": e["passed"] is not flag, "flag": flag} for e in shown]
    for group in found.values():
        said = list(group["verdicts"].values())
        group.update(total=len(said), meet=said.count(True), fail=said.count(False), unknown=said.count(None))
    return list(found.values())


def first_up(text: str) -> str: return text[:1].upper() + text[1:]


def _phrase(scope: str, words: str) -> str:
    """The rooms as the start of a sentence: "bedrooms in Building D, on level 2," needs its closing comma."""
    return "the project" if scope == "building" else words + ("," if ", " in words else "")


def _one(words: str) -> str: return re.sub(r"\b(bedroom|playroom)s\b", r"\1", words, count=1)


def _sentence(some: list[dict[str, Any]], ok: bool, rule: str | None) -> str:
    """What these groups came to: "3 of 8 bedrooms in 2-bedroom homes do not meet this rule." Without a rule, it leans on the sentence before: "... do."""
    flag, who = all(g["flag"] for g in some), []
    if ok and flag and any(g["total"] > 1 for g in some):  # "none of", not "all ... not"
        return " ".join(f"None of the {g['total']} measured {_phrase(g['scope'], g['words'])} is flagged{f' by {rule}' if rule else ''}." for g in some)
    for g in some:
        who.append("the project" if g["scope"] == "building" else f"the one measured {_one(_phrase(g['scope'], g['words']))}" if g["total"] == 1
                   else f"all {g['total']} measured {_phrase(g['scope'], g['words'])}" if ok else f"{g['fail']} of {g['total']} {_phrase(g['scope'], g['words'])}")
    single = len(some) == 1 and (some[0]["total"] == 1 or (not ok and some[0]["fail"] == 1))
    if flag: verb = f"{'is' if single else 'are'} {'not ' if ok else ''}flagged" + (f" by {rule}" if rule else "")
    else: verb = ("does" if single else "do") if not rule else f"meet{'s' if single else ''} {rule}" if ok else f"{'does' if single else 'do'} not meet {rule}"
    return f"{first_up(' and '.join(who))} {verb}."


def _verdict(found: list[dict[str, Any]], rule: str = "this rule") -> tuple[str, str, str]:
    failing, unsure, fine = ([g for g in found if test(g)] for test in (lambda g: g["fail"], lambda g: g["unknown"] and not g["fail"], lambda g: not g["fail"] and not g["unknown"]))
    open_ones = [f"{g['meet']} of {g['total']} {_phrase(g['scope'], g['words'])} {'are not flagged by' if g['flag'] else 'meet'} {rule}. {g['unknown']} could not be measured." for g in unsure]
    also = [f"{n} more could not be measured." for g in failing if (n := g["unknown"])]
    if failing: return "fail", _sentence(failing, False, rule), " ".join(([_sentence(fine, True, None)] if fine else []) + open_ones + also)
    if unsure: return "hold", open_ones[0], " ".join(open_ones[1:] + ([_sentence(fine, True, rule)] if fine else []))
    return "pass", _sentence(fine, True, rule), ""


# ---------- the answer ----------
def name_of(metric: str, value: Any, building: dict[str, Any]) -> str:
    """A total's name, with the building it belongs to when it is the smallest or largest of the two."""
    holders = [b for b in ("a1", "d") if metric in _PER_BUILDING and building.get(f"{b}_{_PER_BUILDING[metric]}") == value]
    return first_up(NAMES.get(metric, plainly(metric))) + (f" (Building {holders[0].upper()})" if len(holders) == 1 else "")


def _facts(found: list[dict[str, Any]], version_data: dict[str, Any]) -> list[dict[str, str]]:
    out, rooms = [(str(version_data.get("requested_version") or version_data.get("version")), "")], [g for g in found if g["scope"] != "building"]
    for g in found:
        for e in g["evidence"]:
            tone = "good" if e["passed"] else "bad"
            if e["metric"] in YES_NO: out.append((first_up(YES_NO[e["metric"]][not e["value"]]), tone)); continue
            out += [(f"{name_of(e['metric'], e['value'], version_data.get('building', {}))}: {measured(e)}", tone), (against(e, e["flag"]), "")]
            if not e["flag"] and (by := gap(e)): out.append((by, tone))
        if g["scope"] == "building": continue
        good, bad = (f"{g['meet']} not flagged", f"{g['fail']} flagged") if g["flag"] else (f"{g['meet']} meet{'s' * (g['meet'] == 1)} it", f"{g['fail']} {'does' if g['fail'] == 1 else 'do'} not")
        out += [(good, "good" if g["meet"] else ""), (bad, "bad" if g["fail"] else "")] if len(rooms) == 1 else [(f"{g['words']}: {good}, {bad}", "bad" if g["fail"] else "good")]
        if g["unknown"]: out.append((f"{g['unknown']} not measured", ""))
        if g["out_of"] and len(rooms) == 1: out.append((f"covers {g['total']} of {g['out_of']} {g['scope']}s", ""))
    if rooms and (missing := (version_data.get("homes_total") or 0) - (version_data.get("homes_measured") or 0)): out.append((f"{missing} home{'s' * (missing > 1)} not measured", ""))
    return [{"text": text, "tone": tone} for text, tone in out]


def room_name(r: dict[str, Any]) -> str | None:
    """What a room is called, from its record or from a finding about it."""
    return _ROOM.get(r.get("room") or "", r.get("room"))


def _marked(f: dict[str, Any]) -> tuple[str | None, str]:
    """The button to show as pressed, and what he said about this finding on another version or at another limit."""
    if not (p := f.get("prior_mark")): return None, ""
    here, stale = p["version"] == f["version"] and p["same_limit"], p.get("stale_accept")
    pressed = p["mark"] if f.get("accepted") or (here and not stale) else None
    if here and pressed: return pressed, ""
    said = {"right": "You marked this right", "wrong": "You marked this wrong", "change": "You said you'd change this", "accept": "You accepted this"}[p["mark"]] + f" in {p['version']}"
    if not p["same_limit"]: return pressed, f"{said} when the limit was {_limit(p)}" + (", so it counts again." if stale else ".")
    if p.get("value") is None: return pressed, said + (", with no number saved, so it counts again." if stale else ".")
    if type(p["value"]) is not bool: said += f" at {_amount(p['metric'], p['value'], _digits(p['value'], p['threshold']))}"
    return pressed, said + (". It is worse now, so it counts again." if stale else ".")


def finding_in_words(f: dict[str, Any], building: dict[str, Any]) -> dict[str, Any]:
    flag, total, evidence = f.get("mode") == "flag_if", f["target_type"] == "building", f.get("evidence") or [f]
    lines = [YES_NO[e["metric"]][not e["value"]] if e["metric"] in YES_NO else
             ("" if total and i == 0 else name_of(e["metric"], e["value"], building) + " ") + f"{measured(e)}, {against(e, flag)}" for i, e in enumerate(evidence)]
    value = first_up(YES_NO[f["metric"]][not f["value"]]) if f["metric"] in YES_NO else measured(evidence[0])
    pressed, earlier = _marked(f)
    return {"id": f["id"], "name": name_of(f["metric"], f["value"], building) if total else f.get("home") or f["id"], "room": room_name(f), "value": value,
            "line": first_up("; ".join(lines)), "marked": pressed, "earlier": earlier}


def _doubts(found: list[dict[str, Any]], specs: list[dict[str, Any]]) -> list[str]:
    most = [f"{g['fail']} of {g['total']} is {'most' if g['meet'] else 'all'} of them. If the rule meant the opposite, it would be {g['meet']}." for g in found if g["total"] >= 10 and g["fail"] > g["total"] / 2]
    exact = [c for s in specs for c in (s.get("all_of") or [s]) if c.get("op") == "==" and _UNITS.get(c.get("metric"), "bool") != "bool"]
    return most + [f"This asks for exactly {_amount(c['metric'], c['value'], 2)}. If the rule means at least {_amount(c['metric'], c['value'], 2)}, say “at least”." for c in exact]


def in_short(review: dict[str, Any], version_data: dict[str, Any]) -> dict[str, Any]:
    """The answer and how the rule was read, for a place with no screen."""
    said = answer_in_words(review, version_data)
    return {"answer": f"{said['headline']} {said['detail']}".strip(), "read_as": said["reading"]}


def answer_in_words(review: dict[str, Any], version_data: dict[str, Any]) -> dict[str, Any]:
    """Tone (pass, fail or hold), headline, detail, the counts and numbers beside it, how the rule was read, each finding, and a verdict for each room."""
    status, specs = review.get("status"), review.get("specs_run") or []
    why = " ".join(dict.fromkeys(re.split(r"(?<=[.!?])\s+", plainly(review.get("cannot_check_reason") or review.get("clarification_question")))))
    out = {"tone": "hold", "headline": "", "detail": "", "facts": [], "reading": [], "doubts": [], "findings": [], "verdicts": {}, "assumptions": [plainly(a) for a in review.get("assumptions") or [] if not a.endswith(KEPT)]}
    if (review.get("evidence_gate") or {}).get("passed") is False:
        return {**out, "headline": "The evidence check failed, so there is no answer.", "detail": "A finding did not match what the code measured. Nothing from this run should be trusted."}
    if status in ("checked", "partial") and specs:
        found = groups(specs, version_data)
        tone, headline, detail = _verdict(found, "this rule" if status == "checked" else "that part")
        if status == "partial": tone, headline, detail = "hold", "Only part of this rule could be checked.", " ".join(s for s in (headline, detail, why) if s)
        return {**out, "tone": tone, "headline": headline, "detail": detail, "facts": _facts(found, version_data), "reading": [r for g in found for r in g["readings"]],
                "doubts": [a for a in review.get("assumptions") or [] if a.endswith(KEPT)] + _doubts(found, specs), "findings": [finding_in_words(f, version_data.get("building", {})) for f in review.get("findings") or []],
                "verdicts": {tid: ok for g in found if g["scope"] != "building" for tid, ok in g["verdicts"].items()}}
    if status == "ask_clarification": return {**out, "headline": "I need one thing made clear first.", "detail": why}
    if status == "cannot_check": return {**out, "headline": "I can't check this from the model.", "detail": why or "The saved data has no measurement for this."}
    if why.startswith("Model/transport error"): return {**out, "headline": "The local AI did not answer.", "detail": "No check ran, so nothing was passed. Check that the local model is running and try again, or say the rule in other words."}
    if review.get("injection_warnings"): return {**out, "headline": "This rule included an instruction aimed at the AI, so it was not checked.", "detail": "Take out the part that tells the AI what to do, then check again."}
    return {**out, "headline": "I couldn't turn that sentence into a check.", "detail": "Try saying it more plainly, with one number and one kind of room."}
