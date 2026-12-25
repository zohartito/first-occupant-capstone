"""The AI's check beside the limits that the rule's own words state: is one turned around, are two joined the wrong way, and which of them only say
which rooms are meant (<=250 lines)."""
from __future__ import annotations

from typing import Any, Iterator

from .comparisons import BEDS, limits_said
from .conditions import SIZES, groups, tidy
from .limits import bare, turned
from .wording import clause


def asks_more(test: dict[str, Any]) -> bool:
    """Whether a bigger room, or one where the bed fits, is the one this test is true of."""
    return bool(test["value"]) == (test["op"] == "==") if test["metric"] in BEDS else test["op"] in (">", ">=")


def misread(text: str, spec: dict[str, Any]) -> dict[str, Any] | None:
    """Set when the check seems to turn a limit of the rule around ("no bedroom under 120 sf" is not 120 or less), or to ask for one limit where the rule asks
    for all. This reading can be the wrong one too, so the AI is asked to look again, and its answer to the same "hint" stands."""
    said, flag, tests = limits_said(text), spec.get("mode") == "flag_if", [*_readable(spec)]
    who = "the project" if spec.get("applies_to") == "building" else f"a {spec.get('applies_to')}"
    def about(test: dict[str, Any]) -> list[int]: return [i for i, s in enumerate(said) if s.is_about(test)]
    def turned_around(test: dict[str, Any]) -> bool:
        if any(t["metric"] == test["metric"] and (t["metric"] in BEDS or t["value"] == test["value"]) and asks_more(t) != asks_more(test) for t in tests): return False  # "one bed or the other, but not both"
        return bool(near := [said[i] for i in about(test)]) and all(s.more_passes is not None and s.more_passes == asks_more(test) ^ (not flag) for s in near)
    if wrong := [test for test in tests if turned_around(test)]:
        less, more = ("false", "true") if wrong[0]["metric"] in BEDS else (f"below {wrong[0]['value']:g}", f"above {wrong[0]['value']:g}")
        passes, fails = (less, more) if asks_more(wrong[0]) == flag else (more, less)
        fixed, change = _turn(spec, wrong, flag), "turn that comparison around"
        if (then := misread(text, fixed)) and then["other"] and "join" in then["error"]: fixed, change = then["other"], f"{change} and {then['change']}"  # "micro bedrooms over 100 sf need 9 ft"
        return _doubt("point the wrong way", f"{who} passes when {wrong[0]['metric']} is {passes} and fails when it is {fails}", change, "which way this limit goes", who, spec, fixed)
    for group, members in groups(spec):
        one_enough = (group == "any_of") ^ flag
        places = sorted(p[0] for t in members if "metric" in t and t in tests and len(p := [i for i in about(t) if said[i].more_passes in (None, asks_more(t) ^ flag)]) == 1)
        for a, b in zip(places, places[1:]):
            if {said[i].one_enough for i in range(a + 1, b + 1)} == {not one_enough}:
                other = "any_of" if group == "all_of" else "all_of"
                return _doubt("join the limits the wrong way", f"{who} that meets one of these limits but misses another {'passes' if one_enough else 'fails'}", f"use {other} instead of {group}",
                              "whether one of these limits is enough", who, spec, {**{k: v for k, v in spec.items() if k != group}, other: spec[group]} if members == spec.get(group) else None)
    return None


# ---------- a limit that only says which rooms are meant ----------
def as_tests(spec: dict[str, Any]) -> dict[str, Any]:
    """The same check with the sizes and beds of its `only` among the tests, to compare with the rule's words: "playrooms that fit a queen need ..." lets the others pass."""
    flag, group = _group(spec)
    try: only = tidy(spec["only"]) if spec.get("only") and spec.get("applies_to") != "building" else {}
    except ValueError: return spec  # run_check says what is wrong with it
    parts = only.get("all_of", [only]) if only else []
    if not (sizes := [p for p in parts if p.get("metric") in SIZES]) or None in (others := sizes if flag else [turned(p) for p in sizes]): return spec
    rest, test = [p for p in parts if p not in sizes], {k: v for k, v in spec.items() if k in ("metric", "op", "value", "all_of", "any_of")}
    return {**{k: v for k, v in spec.items() if k not in (*test, "only")}, **({"only": tidy({"all_of": rest})} if rest else {}), group: [*others, *(test[group] if group in test else [test])]}


def about_those(text: str, spec: dict[str, Any]) -> dict[str, Any]:
    """The other way round: the same check with what the rule's words only use to say which rooms they are about in `only`. The other playrooms neither meet the rule nor miss it."""
    flag, group = _group(spec)
    if spec.get("applies_to") == "building": return spec
    if isinstance(spec.get(every := "any_of" if flag else "all_of"), list):  # each limit with the same condition beside it
        shared = {k: v for k, v in spec.items() if k != every}
        parts = [about_those(text, {**shared, **t}) for t in spec[every]]
        same = bool(parts) and all(p.get("only") == parts[0].get("only") != spec.get("only") for p in parts)
        return {**shared, "only": parts[0]["only"], every: [{k: v for k, v in p.items() if k not in (*shared, "only")} for p in parts]} if same else spec
    if not isinstance(spec.get(group), list): return spec
    said = limits_said(text)
    def picks(test: dict[str, Any]) -> bool:
        if "metric" not in test: return all(map(picks, test.get("all_of") or test.get("any_of")))
        near = [s for s in said if s.is_about(test)]
        return bool(near) and all(s.role == "picks" and s.more_passes == asks_more(test) ^ flag for s in near)
    which = [t for t in spec[group] if picks(t)]
    if not which or len(which) == len(spec[group]) or not flag and None in (which := [turned(t) for t in which]): return spec
    return bare({**spec, "only": tidy({"all_of": [*filter(None, [spec.get("only")]), *which]}), group: [t for t in spec[group] if not picks(t)]})


def _group(spec: dict[str, Any]) -> tuple[bool, str]: return (flag := spec.get("mode") == "flag_if"), "all_of" if flag else "any_of"


# ---------- what to ask about it ----------
def _turn(spec: dict[str, Any], wrong: list[dict[str, Any]], flag: bool) -> dict[str, Any]:
    """The same check with these tests turned around: "at least 130" for "at most 130", or, when it flags, "less than 130" for "more than 130"."""
    if any(spec is test for test in wrong): return {**spec, **({"value": not spec["value"]} if spec["metric"] in BEDS else {"op": ("<" if spec["op"][0] == ">" else ">") + "=" * (not flag)})}
    return {k: [_turn(t, wrong, flag) for t in v] if k in ("all_of", "any_of") else v for k, v in spec.items()}


def _doubt(problem: str, does: str, change: str, unsure: str, who: str, spec: dict[str, Any], other: dict[str, Any] | None) -> dict[str, Any]:
    when = f"{who} {'is flagged' if spec.get('mode') == 'flag_if' else 'passes'} when"
    ways = f"If {when} {clause(spec)}: [this] If {when} {clause(other)}: [other] Which did you mean?" if other else f"The way the AI read it: [this] If that is not what you meant, say it in other words."
    return {"error": f"The AI's check may {problem}, so it was not used.", "if_kept": f"I can't tell {unsure}. {ways}", "other": other, "change": change,
            "hint": f"With this check, {does}. A second reading of the rule's words says the opposite. Read the rule again and decide. If your check is right, send exactly the same one again. If not, {change}."}


def _readable(spec: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """The tests in a check whose direction can be compared with the rule's words."""
    for test in [spec, *(t for _, tests in groups(spec) for t in tests)]:
        if test.get("metric") in BEDS and test.get("op") in ("==", "!=") or "metric" in test and type(test.get("value")) in (int, float) and test.get("op") in (">=", ">", "<=", "<"): yield test
