"""The limits in a rule: joined when they are about the same rooms, questioned when they cannot all hold, and read
without the AI to see which way each one points (<=250 lines)."""
from __future__ import annotations

import json
import math
import re
from typing import Any, Iterable, Iterator, NamedTuple

from .conditions import tidy
from .mentions import plain, shorten
from .tools import BUILDING_METRICS, ROOM_METRICS, _check_all_of_satisfiable, _validate_spec, run_check
from .units import amounts
from .wording import cannot_both

_THAN = r"\s+(?:than\s+|of\s+|the\s+|a\s+|about\s+)*"
_MORE = r"(?:more|greater|larger|bigger|wider|longer|taller|higher|deeper)"
_LESS = r"(?:less|fewer|smaller|narrower|shorter|lower|shallower)"
_COMPARED = re.compile(  # "under 120 sf", "at least 120", "120 sf or more", "120 sf minimum"
    rf"(?:(?P<up>\b(?:{_MORE}\s+than|over|above|beyond|exceed(?:s|ed|ing)?|at\s+least|min(?:\.|imum)?)\b{_THAN}|[>≥]=?\s*)"
    rf"|(?:\b(?:{_LESS}\s+than|under|below|within|up\s+to|at\s+most|max(?:\.|imum)?)\b{_THAN}|[<≤]=?\s*))(?P<number>\d[\d,]*(?:\.\d+)?)"
    rf"|(?<![\w@.,-])(?<!@level )(?<!@home_bedrooms )(?P<earlier>\d[\d,]*(?:\.\d+)?)(?:\s*(?P<plus>\+)|\s*(?:(?!(?:and|or|but|with|an?|the|each|every|that|which|its?|at|as)\b)[^\s\d.;,]+\s+){{0,5}}?(?:(?:or|and)\s+(?:(?P<more>{_MORE}|above|over|up)|(?:{_LESS}|below|under))|(?P<min>min(?:imum)?)|max(?:imum)?)\b(?!\s+(?:than\s+)?[\d@]))", re.I)
_STATED = re.compile(rf"{_COMPARED.pattern}|\b(?:exactly|precisely)\s+(?P<exact>\d[\d,]*(?:\.\d+)?)", re.I)
_QUOTED = re.compile(r"“[^”]*”|\"(?=[A-Za-z])[^\"]*\"")  # words the rule only repeats, such as an instruction planted in a schedule
_ABOUT_A_CHOICE = re.compile(r"\s+(?:(?:of\s+)?(?:(?:the|these|those|its|\d+|other)\s+)*(?:dimensions?|conditions?|tests?|limits?|requirements?|options?|criteri(?:a|on)|following|these|those|them|measurements?|things?)"
                             r"|must|has\s+to|is|holds?)\b", re.I)  # "at least one of these two dimensions" counts tests, not the design
_ABOUT_BEDS = re.compile(r"\s*(?:[\w-]+\s+){0,2}(?:queen|singles?|twins?|beds?|aisles?|clearances?)\b", re.I)
_NAMES_IT = re.compile(r"(?:\s+and\s+(?:an?|1|3)\s+(?:half|quarter|eighth)s?)?(?:\s*(?!(?:and|or|but|for|of|in|on|per|with|to|at|clear)\b)[^\s.,;:]+(?=[\s.,;:]|$)){0,3}", re.I)  # "exactly 3" -> "home types"
_NOT =r"(?:\bnot|n[’']t|\bnever|\bcannot)"
_NOT_JUST_BEFORE = re.compile(rf"(?:{_NOT}|\bno)\s+(?:(?:be|have|has|is|are|measure|drop|fall|go|get|any)\s+){{0,2}}$", re.I)
_NAMES_WHO = re.compile(r"\b(?:every|each|all|any|no|none|rooms?|bedrooms?|playrooms?|homes?|units?|buildings?|flag|reject)\b|@room", re.I)
_TURNS = tuple(re.compile(pattern, re.I) for pattern in (  # each one makes the words after it describe what fails
    r"\b(?:flag|reject|highlight|mark|call\s+out|warn)\b", r"\b(?:fails?|avoid|prohibit|forbid)\b", r"\b(?:neither|unless)\b",
    r"(?:^|[,;:]\s*|\b(?:and|but|be|that|ensure|is|are)\s+)(?:no|none)\b", rf"{_NOT}\s+(?:have|contain|include|allow|accept|provide|use)\b"))
_UNCLEAR = re.compile(rf"\b(?:nor|except|otherwise|until|without|instead|list|find|show|report|identify|count|which|no|none)\b|{_NOT}", re.I)
_THEN_FAILS = re.compile(rf"^[^.;\d]*?(?:{_NOT}\s+(?:be\s+)?(?:allowed|permitted|acceptable|ok)|\bfails?|\b(?:is|are|be)\s+(?:rejected|flagged|too\s+(?:small|big|large)))\b", re.I)


class _Said(NamedTuple):
    """One comparison in the rule's words."""
    amounts: list[float]
    more_passes: bool | None  # None: too tangled to tell
    of_failing: bool | None  # the words describe what fails: "flag ...", "no bedroom may ..."
    joined: str | None  # "and" or "or", between this comparison and the one before it in the sentence


def _comparisons(text: str) -> list[_Said]:
    out: list[_Said] = []
    for sentence in re.split(r"(?<=[.!?;])\s+", text):
        end, failing, negated, first = 0, None, False, len(out)
        for m in _COMPARED.finditer(sentence):
            lead, link = sentence[end:m.start()], None
            before = _NOT_JUST_BEFORE.search(lead) if m["number"] else None
            who = lead[:before.start()] if before else lead
            if end:
                ands, ors = bool(re.search(r"\b(?:and|but|while|yet)\b", lead, re.I)), bool(re.search(r"\bor\b", lead, re.I))
                link = None if ands == ors else "or" if ors else "and"
            if not end or _NAMES_WHO.search(who): failing = _describes_failing(who)
            elif link == "or" and negated and not before and failing is not None:  # "must not be under 120 or over 200": neither may happen
                failing = not failing; out[-1] = out[-1]._replace(of_failing=failing)
            up, negated, end = any(m[g] for g in ("up", "more", "min", "plus")), bool(before), m.end()
            out.append(_Said(amounts(sentence, m.start("number" if m["number"] else "earlier")), None if failing is None else up ^ negated ^ failing, failing, link))
        if end and _THEN_FAILS.match(sentence[end:]):  # "bedrooms under 120 sf are not allowed"
            out[first:] = [s if s.of_failing is None else s._replace(more_passes=not s.more_passes, of_failing=not s.of_failing) for s in out[first:]]
    return out


def _describes_failing(who: str) -> bool | None:
    turns = 0
    if re.search(r"\bunless\b", who, re.I) and not _TURNS[0].search(who): return None
    for turn in _TURNS:
        if turn.search(who): turns += 1; who = turn.sub(" ", who)
    return None if _UNCLEAR.search(who) else turns % 2 == 1


def misread(text: str, spec: dict[str, Any]) -> dict[str, str] | None:
    """Set when the check turns the rule's own comparison around ("no bedroom under 120 sf" is not 120 or less), or swaps its "and" and "or"."""
    said, flag = _comparisons(text), spec.get("mode") == "flag_if"
    def about(limit: dict[str, Any]) -> list[_Said]: return [s for s in said if any(math.isclose(a, limit["value"], rel_tol=2e-4, abs_tol=1e-6) for a in s.amounts)]
    def more_passes(limit: dict[str, Any]) -> bool: return (limit["op"] in (">", ">=")) ^ flag
    for limit in _numeric(spec):
        near = about(limit)
        if near and all(s.more_passes is not None and s.more_passes != more_passes(limit) for s in near):
            return {"error": "The AI read this rule the wrong way round, so its check was not used.",
                    "hint": f"By the rule's words, {limit['metric']} passes when it is {'more' if near[0].more_passes else 'less'} than the limit and fails when it is {'less' if near[0].more_passes else 'more'}. Turn the comparison or `mode` around and run it again."}
    for group, tests in _groups(spec):
        places = [[s for s in about(limit) if s.more_passes == more_passes(limit)] for limit in tests if "metric" in limit and type(limit.get("value")) in (int, float)]
        found = sorted(said.index(p[0]) for p in places if len(p) == 1)
        for a, b in zip(found, found[1:]):
            if b != a + 1 or said[b].joined is None or said[a].of_failing is None or said[a].of_failing != said[b].of_failing: continue
            if (group == "any_of") ^ (flag != said[b].of_failing) != (said[b].joined == "or"):
                return {"error": "The AI joined the limits of this rule the wrong way, so its check was not used.",
                        "hint": f"The rule joins these limits with “{said[b].joined}”. Use {'any_of' if group == 'all_of' else 'all_of'} instead of {group} and run it again."}
    return None


def unchecked(rule: str, specs: list[dict[str, Any]], context: str | None = None) -> str | None:
    """A limit the rule states and none of these checks tests, in the rule's words; None when nothing is left out."""
    text = _QUOTED.sub(lambda m: " " * len(m[0]), shorten(rule))
    tested = [t for spec in specs for _, tests in [*_groups(spec), ("", [spec])] for t in tests if "metric" in t]
    used, beds = [t["value"] for t in tested if type(t.get("value")) in (int, float)], any(t["metric"] in ("queen_fits", "two_singles_fits") for t in tested)
    numbers = [float(n.replace(",", "")) for n in re.findall(r"(?<![\w.,-])\d[\d,]*(?:\.\d+)?", f"{text} {shorten(context or '')}")]
    for m in _STATED.finditer(text):
        said = amounts(text, m.start(next(g for g in ("number", "earlier", "exact") if m[g])))
        if _ABOUT_A_CHOICE.match(text, m.end()) or beds and _ABOUT_BEDS.match(text, m.end()): continue
        if any(math.isclose(a, v, rel_tol=2e-4, abs_tol=1e-6) for a in said for v in used): continue
        if any(math.isclose(said[0] + n, v) for n in numbers for v in used): continue  # "at least 40", and 6 more elsewhere, is 46
        start = m.start() - len(re.search(r"(?:\b(?:no|not)\s+)?$", text[:m.start()])[0])
        return plain(text[start:m.end()] + _NAMES_IT.match(text, m.end())[0])
    return None


def _numeric(spec: dict[str, Any]) -> Iterator[dict[str, Any]]:
    for _, tests in _groups(spec): yield from (t for t in tests if "metric" in t and type(t.get("value")) in (int, float) and t.get("op") in (">=", ">", "<=", "<"))
    if type(spec.get("value")) in (int, float) and spec.get("op") in (">=", ">", "<=", "<"): yield spec


def _groups(spec: dict[str, Any]) -> Iterator[tuple[str, list[dict[str, Any]]]]:
    for group in ("all_of", "any_of"):
        if isinstance(spec.get(group), list):
            yield group, [t for t in spec[group] if isinstance(t, dict)]
            for test in spec[group]:
                if isinstance(test, dict): yield from _groups(test)


def at_odds(specs: list[dict[str, Any]], version_data: dict[str, Any]) -> str | None:
    """The question to ask when some room, or the building, could never pass every check on it."""
    limits: list[tuple[dict[str, Any], str, set[str]]] = []
    for spec in specs:
        if spec.get("mode") == "flag_if": continue
        scope, rooms = spec["applies_to"], set(run_check(spec, version_data, validate=False)["verdicts"])
        allowed = BUILDING_METRICS if scope == "building" else ROOM_METRICS
        for limit in _must(spec):
            for earlier, where, others in limits:
                if where == scope and (scope == "building" or rooms & others) and _check_all_of_satisfiable([earlier, limit], allowed): return cannot_both(earlier, limit)
            limits.append((limit, scope, rooms))
    return None


def _must(spec: dict[str, Any]) -> list[dict[str, Any]]:
    """The tests that all have to hold."""
    if "all_of" in spec: return [m for c in spec["all_of"] for m in _must(c)]
    return [{k: v for k, v in spec.items() if k in ("metric", "op", "value", "any_of")}]


def _bare(spec: dict[str, Any]) -> dict[str, Any]:
    """The same check without a group around a single limit."""
    for group, other in (("all_of", "any_of"), ("any_of", "all_of")):
        tests = spec.get(group)
        if isinstance(tests, list) and len(tests) == 1 and isinstance(tests[0], dict) and "metric" not in spec and other not in spec:
            return _bare({**{k: v for k, v in spec.items() if k != group}, **tests[0]})
    return spec


_FOR_BOTH = {(what, up): metric for what, up, metric in (("trash_sf", ">", "min_trash_sf"), ("mail_sf", ">", "min_mail_sf"), ("laundry_sf", ">", "min_laundry_sf"),
                                                          ("egress_stairs", ">", "min_egress_routes_per_building"), ("elevators", "<", "max_elevators_per_building"))}


def _every_building(spec: dict[str, Any], flag: bool) -> dict[str, Any]:
    """The same limit on A1 and on D, as the one number saved for every building, so that one rule has one answer and one mark."""
    group = "any_of" if flag else "all_of"
    if spec.get("applies_to") != "building" or not isinstance(spec.get(group), list): return spec
    tests = [*spec[group]]
    for (what, way), metric in _FOR_BOTH.items():
        for test in [t for t in tests if isinstance(t, dict) and t.get("metric") == f"a1_{what}" and str(t.get("op"))[:1] == ({"<": ">", ">": "<"}[way] if flag else way)]:
            if (other := {**test, "metric": f"d_{what}"}) in tests:
                tests[tests.index(test)] = {**test, "metric": metric}; tests.remove(other)
    return _bare({**spec, group: tests})


def _read(call: dict[str, Any]) -> tuple[str, dict[str, Any]] | None:
    """Which rooms a run_check call is about, and what it says. None for any other call, or a check that cannot run."""
    try:
        args = json.loads(call["function"]["arguments"]); mode = args.get("mode") or args["spec"].get("mode") or "pass_if"
        spec = args["spec"] = _every_building(_bare(args["spec"]), mode == "flag_if"); only = spec.get("only") or args.get("only") or None
        if call["function"]["name"] != "run_check" or _validate_spec(spec, BUILDING_METRICS if spec["applies_to"] == "building" else ROOM_METRICS, mode): return None
        return json.dumps([spec["applies_to"], mode, only and tidy(only)], sort_keys=True), args
    except (KeyError, TypeError, ValueError, AttributeError): return None


def same_rooms(a: dict[str, Any], b: dict[str, Any]) -> bool:
    one, other = _read(a), _read(b)
    return bool(one and other) and one[0] == other[0]


def together(calls: list[dict[str, Any]], ran: Iterable[dict[str, Any]] = ()) -> list[dict[str, Any]]:
    """The AI's tool calls, with the limits it sent separately for the same rooms joined in one check, so each room gets one answer.
    `ran` holds its checks from earlier turns; a limit it sends again, with the number corrected, takes the old one's place."""
    out, asked = [], {read[0]: read[1] for call in ran if (read := _read(call))}
    mine: dict[str, dict[str, Any]] = {}
    for call in calls:
        if not (read := _read(call)): out.append(call); continue
        key, args = read
        if key in mine: earlier = json.loads(mine[key]["function"]["arguments"])
        else: earlier = asked.get(key); mine[key] = call = {**call, "function": {**call["function"]}}; out.append(call)
        if earlier: args = _join(earlier, args, corrected=mine[key] is call)
        mine[key]["function"]["arguments"] = json.dumps(args)
    return out


def _join(a: dict[str, Any], b: dict[str, Any], corrected: bool) -> dict[str, Any]:
    flag = "flag_if" in (a.get("mode"), a["spec"].get("mode"))
    group = "any_of" if flag else "all_of"  # a room is flagged for either reason, but has to pass both
    old, new = ([*s[group]] if group in s else [{k: v for k, v in s.items() if k in ("metric", "op", "value", "all_of", "any_of")}] for s in (a["spec"], b["spec"]))
    if corrected: old = [t for t in old if not any("metric" in t and (t["metric"], t.get("op")) == (n.get("metric"), n.get("op")) for n in new)]
    tests = [*old, *(t for t in new if t not in old)]
    both = {**a, "spec": _every_building(_bare({**{k: v for k, v in a["spec"].items() if k in ("applies_to", "only", "mode")}, group: tests}), flag)}
    for said in ("assumptions", "injection_warnings"):
        if texts := [*([] if corrected and b.get(said) else a.get(said) or []), *(b.get(said) or [])]: both[said] = texts
    if note := "; ".join(filter(None, (a.get("conversion_note"), b.get("conversion_note")))): both["conversion_note"] = note
    return both
