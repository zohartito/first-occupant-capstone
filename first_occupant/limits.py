"""The limits the AI sent: joined when they are about the same rooms, kept apart when some rooms have a looser one, and questioned when they cannot all hold (<=250 lines)."""
from __future__ import annotations

import copy
import json
from typing import Any, Iterable

from .comparisons import limits_said
from .conditions import but_not, tidy, without_sizes
from .mentions import shorten
from .tools import BUILDING_METRICS, ROOM_METRICS, _check_all_of_satisfiable, _validate_spec, run_check
from .wording import cannot_both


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


_TURNED = {">=": "<", ">": "<=", "<=": ">", "<": ">="}


def turned(test: dict[str, Any]) -> dict[str, Any] | None:
    """What passes, for a test that says what to flag, and the other way round. None for "exactly 5", whose opposite no check can say."""
    for group, other in (("all_of", "any_of"), ("any_of", "all_of")):
        if group in test: return {other: inner} if None not in (inner := [turned(t) for t in test[group]]) else None
    if type(test.get("value")) is bool: return {**test, "value": not test["value"]}
    return {**test, "op": _TURNED[test["op"]]} if test.get("op") in _TURNED else None


def must_meet(spec: dict[str, Any]) -> list[dict[str, Any]] | None:
    """The tests a room has to meet, every one of them, whether the check says what passes or what to flag."""
    flag = spec.get("mode") == "flag_if"
    tests = spec.get("any_of" if flag else "all_of") or [{k: v for k, v in spec.items() if k in ("metric", "op", "value", "all_of", "any_of")}]
    return tests if not flag else passing if None not in (passing := [turned(t) for t in tests]) else None


def _same_way(a: dict[str, Any], b: dict[str, Any]) -> bool: return "metric" in a and (a["metric"], a["op"][:1]) == (b.get("metric"), b.get("op", "")[:1])


def _looser(a: dict[str, Any], b: dict[str, Any]) -> bool: return _same_way(a, b) and (a["value"] < b["value"] if a["op"][:1] == ">" else a["op"][:1] == "<" and a["value"] > b["value"])


def apart(specs: list[dict[str, Any]], version_data: dict[str, Any]) -> list[dict[str, Any]]:
    """The checks with one limit for each room. Rooms with a looser limit of their own ("130 sf; micro bedrooms may be 80 sf") come out of the general check,
    and still have to meet the other things it asks for."""
    out, rooms = [*specs], [set(run_check(s, version_data, validate=False)["verdicts"]) if s["applies_to"] != "building" else set() for s in specs]
    wide_first = sorted(range(len(specs)), key=lambda i: -len(rooms[i]))
    for wide in wide_first:
        gone: set[str] = set()
        for few in wide_first:
            general, own = must_meet(out[wide]) or [], must_meet(out[few]) or []
            if not rooms[few] or not rooms[few] < rooms[wide] or rooms[few] <= gone or not any(_looser(a, b) for a in own for b in general): continue
            only, flag = out[few]["only"], out[few].get("mode") == "flag_if"
            tests = own + [b for b in general if b not in own and not any(_same_way(a, b) for a in own)]
            out[few] = bare({**{k: v for k, v in out[few].items() if k in ("applies_to", "only", "mode")}, "any_of" if flag else "all_of": [turned(t) for t in tests] if flag else tests})
            out[wide] = {**out[wide], "only": tidy({"all_of": [*filter(None, [out[wide].get("only")]), but_not(tidy(only))]})}
            gone |= rooms[few]
    return out


def settle(ids: list[str], specs: list[dict[str, Any]], trace: list[dict[str, Any]], version_data: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str | None]:
    """A rule's checks once all are in: `apart`, with what they found, or the question to ask when they can't all hold. `ids` are their tool calls; their results in the trace follow."""
    steps, final = {s["result"].get("tool_call_id"): s for s in trace if s["tool"] == "run_check"}, apart(specs, version_data)
    if conflict := at_odds(final, version_data):
        for call_id, step in steps.items(): step["result"] = {"tool_call_id": call_id, "error": conflict}
        return [], [], conflict
    for call_id, before, spec in zip(ids, specs, final):
        if spec != before: steps[call_id]["result"].update(run_check({k: v for k, v in spec.items() if k != "mode"}, version_data, call_id, validate=False, mode=spec.get("mode", "pass_if")))
    return final, [copy.deepcopy(f) for call_id in ids for f in steps[call_id]["result"]["findings"]], None


def bare(spec: dict[str, Any]) -> dict[str, Any]:
    """The same check without a group around a single limit."""
    for group, other in (("all_of", "any_of"), ("any_of", "all_of")):
        tests = spec.get(group)
        if isinstance(tests, list) and len(tests) == 1 and isinstance(tests[0], dict) and "metric" not in spec and other not in spec:
            return bare({**{k: v for k, v in spec.items() if k != group}, **tests[0]})
    return spec


_FOR_BOTH = {(what, up): metric for what, up, metric in (("trash_sf", ">", "min_trash_sf"), ("mail_sf", ">", "min_mail_sf"), ("laundry_sf", ">", "min_laundry_sf"),
                                                          ("egress_stairs", ">", "min_egress_routes_per_building"), ("elevators", "<", "max_elevators_per_building"))}


def _as_meant(spec: Any) -> Any:
    """The check with a habit of the local model put right: a group written as a field, {"metric": "any_of", "value": [...]}."""
    if not isinstance(spec, dict): return spec
    if spec.get("metric") in ("all_of", "any_of") and isinstance(spec.get("value"), list): spec = {**{k: v for k, v in spec.items() if k not in ("metric", "op", "value")}, spec["metric"]: spec["value"]}
    return {k: [_as_meant(c) for c in v] if k in ("all_of", "any_of") and isinstance(v, list) else _as_meant(v) if k == "only" else v for k, v in spec.items()}


def _every_building(spec: dict[str, Any], flag: bool) -> dict[str, Any]:
    """The same limit on A1 and on D, as the one number saved for every building, so that one rule has one answer and one mark."""
    group = "any_of" if flag else "all_of"
    if spec.get("applies_to") != "building" or not isinstance(spec.get(group), list): return spec
    tests = [*spec[group]]
    for (what, way), metric in _FOR_BOTH.items():
        for test in [t for t in tests if isinstance(t, dict) and t.get("metric") == f"a1_{what}" and str(t.get("op"))[:1] == ({"<": ">", ">": "<"}[way] if flag else way)]:
            if (other := {**test, "metric": f"d_{what}"}) in tests:
                tests[tests.index(test)] = {**test, "metric": metric}; tests.remove(other)
    return bare({**spec, group: tests})


def _read(call: dict[str, Any]) -> tuple[str, dict[str, Any]] | None:
    """Which rooms a run_check call is about, and what it says. None for any other call, or a check that cannot run."""
    try:
        args = json.loads(call["function"]["arguments"]); mode = args.get("mode") or args["spec"].get("mode") or "pass_if"
        spec = args["spec"] = _every_building(bare(args["spec"]), mode == "flag_if"); only = spec.get("only") or args.get("only") or None
        if call["function"]["name"] != "run_check" or _validate_spec(spec, BUILDING_METRICS if spec["applies_to"] == "building" else ROOM_METRICS, mode): return None
        return json.dumps([spec["applies_to"], mode, only and tidy(only)], sort_keys=True), args
    except (KeyError, TypeError, ValueError, AttributeError): return None


def same_rooms(a: dict[str, Any], b: dict[str, Any]) -> bool:
    one, other = _read(a), _read(b)
    return bool(one and other) and one[0] == other[0]


def only_some(few: dict[str, Any], every: dict[str, Any], rule: str) -> bool:
    """Whether `few` holds all the limits of `every`, but only for the rooms of some size or with some bed: the rule is about those ("bedrooms over 140 sf must be ..."), unless it says the limit twice."""
    if not ((one := _read(few)) and (other := _read(every))) or one[0] == other[0]: return False
    (*about, only), rooms, said = json.loads(one[0]), json.loads(other[0]), [s for s in limits_said(shorten(rule)) if s.role != "picks"]
    return [*about, only and without_sizes(only)] == rooms and all(t in _tests(one[1]) and all(sum(s.is_about(p) for s in said) < 2 for p in _parts(t)) for t in _tests(other[1]))


def _put_right(call: dict[str, Any]) -> dict[str, Any]:
    try:
        args = json.loads(call["function"]["arguments"])
        spec = _as_meant({**args["spec"], **({"only": args.pop("only")} if args.get("only") else {})})
        return call if spec == args["spec"] else {**call, "function": {**call["function"], "arguments": json.dumps({**args, "spec": spec})}}
    except (KeyError, TypeError, ValueError, AttributeError): return call  # not a check, or broken: whoever runs it says so


def together(calls: list[dict[str, Any]], ran: Iterable[dict[str, Any]] = ()) -> list[dict[str, Any]]:
    """The AI's tool calls, with the limits it sent separately for the same rooms joined in one check, so each room gets one answer.
    `ran` holds its checks from earlier turns; a limit it sends again, with the number corrected, takes the old one's place."""
    out, asked = [], {read[0]: read[1] for call in ran if (read := _read(call))}
    mine: dict[str, dict[str, Any]] = {}
    for call in map(_put_right, calls):
        if not (read := _read(call)): out.append(call); continue
        key, args = read
        if key in mine: earlier = json.loads(mine[key]["function"]["arguments"])
        else: earlier = asked.get(key); mine[key] = call = {**call, "function": {**call["function"]}}; out.append(call)
        if earlier: args = _join(earlier, args, corrected=mine[key] is call)
        mine[key]["function"]["arguments"] = json.dumps(args)
    return out


def _parts(test: dict[str, Any]) -> list[dict[str, Any]]:
    """The single limits in a test, whatever groups they are in."""
    return [test] if "metric" in test else [part for group in ("all_of", "any_of") for t in test.get(group) or [] for part in _parts(t)]


def _tests(args: dict[str, Any]) -> list[dict[str, Any]]:
    """What a check asks of each room. A room is flagged for any of these reasons, but has to pass all of them."""
    spec, group = args["spec"], "any_of" if "flag_if" in (args.get("mode"), args["spec"].get("mode")) else "all_of"
    return [*spec[group]] if group in spec else [{k: v for k, v in spec.items() if k in ("metric", "op", "value", "all_of", "any_of")}]


def _join(a: dict[str, Any], b: dict[str, Any], corrected: bool) -> dict[str, Any]:
    flag = "flag_if" in (a.get("mode"), a["spec"].get("mode"))
    group, old, new = "any_of" if flag else "all_of", _tests(a), _tests(b)
    if corrected:  # sent again with another number, or as a part of a longer condition: it counts once
        again = [part for n in new for part in _parts(n)]
        old = [t for t in old if not any("metric" in t and (t["metric"], t.get("op")) == (n.get("metric"), n.get("op")) for n in new) and not all(part in again for part in _parts(t))]
    tests = [*old, *(t for t in new if t not in old)]
    both = {**a, "spec": _every_building(bare({**{k: v for k, v in a["spec"].items() if k in ("applies_to", "only", "mode")}, group: tests}), flag)}
    for said in ("assumptions", "injection_warnings"):
        if texts := [*([] if corrected and b.get(said) else a.get(said) or []), *(b.get(said) or [])]: both[said] = texts
    if note := "; ".join(filter(None, (a.get("conversion_note"), b.get("conversion_note")))): both["conversion_note"] = note
    return both
