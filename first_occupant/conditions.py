"""Rules about only some rooms: a home size, the micro bedrooms, a floor, a building, "all except", those over 140 sf (<=250 lines).

A room check may carry `only`, which picks the rooms the rule covers. It is written like the rule itself
(metric/op/value, all_of, any_of) but tests facts about the room and its home, and may also use "!=".
"""
from __future__ import annotations

import math
import operator
import re
from typing import Any, Iterator

from model_settings import SETTINGS

from .names import HOW_MUCH, NAMES

_COMPARE = {">=": operator.ge, ">": operator.gt, "<=": operator.le, "<": operator.lt, "==": operator.eq, "!=": operator.ne}
_OPPOSITE = {"==": "!=", "!=": "==", ">=": "<", ">": "<=", "<=": ">", "<": ">="}
numbers = {word: n for n, words in enumerate(("one first ground", "two second", "three third", "four fourth", "five fifth", "six sixth", "seven seventh", "eight eighth",
                                                 "nine ninth", "ten tenth", "eleven eleventh", "twelve twelfth"), 1)
            for word in words.split()}
BUILDINGS: tuple[str, ...] = SETTINGS["buildings"]
EACH_ALONE = "use a1_*/d_*" if SETTINGS.is_p3 else "no number is saved for one alone"
_ROOMS = {"BED": "main bedrooms", "BED2": "second bedrooms", "MICRO BEDROOM": "micro bedrooms", "PLAYROOM": "playrooms"}
_MEASURES = {"clear_sf": "ft²", "free_sf": "ft²", "nominal_sf": "ft²", "min_clear_side_ft": "ft", "max_clear_side_ft": "ft"}
_BEDS = {"queen_fits": "a queen bed", "two_singles_fits": "two single beds"}
SIZES = {*_MEASURES, *_BEDS}  # a condition may also name a size or a bed: "bedrooms over 140 sf", "playrooms that fit a queen"
_SAY_WHICH = 'A condition must say which rooms it covers, for example "only": {"metric": "level", "op": "==", "value": 3}.'


# ---------- one spelling for a condition ----------
def _number(text: str) -> int | None:
    digits = re.fullmatch(r"(?:l|level|floor)?\s*(\d+)(?:\.0)?(?:st|nd|rd|th|b|br)?(?:[\s-]*(?:bed(?:room)?s?|floor|level))?", text)
    return int(digits.group(1)) if digits else numbers.get(re.sub(r"[\s-]*(?:bed(?:room)?s?|floor|level)$", "", text))


def _level(text: str) -> int | str | None:
    end = re.fullmatch(r"(?:the\s+)?(top|highest|bottom|lowest)(?:\s+(?:floor|level))?", text)
    return {"highest": "top", "lowest": "bottom"}.get(end.group(1), end.group(1)) if end else _number(text)


def one_word(name: str) -> str: return re.sub(r"[\W_]+", "", name)  # "Tower East" as "TowerEast"


_BY_WORD = {one_word(b).lower(): b for b in BUILDINGS}


def _building(text: str) -> str | None:
    return _BY_WORD.get(one_word(text)) or _BY_WORD.get(one_word(re.sub(r"^(?:building|bldg|parcel)", "", text)))


def _room(text: str) -> str | None:
    return next((name for name, words in _ROOMS.items() if text in (name.lower(), words, words[:-1], words.split()[0])), None)


def _home(text: str) -> str | None:
    name = re.fullmatch(r"(?:home\s*)?((?:a1|d)-l\d+-\d+)(?:-\d+b)?", text)
    return name.group(1).upper() if name else None


_FACTS = {"building": _building, "level": _level, "home_bedrooms": _number, "room": _room, "home": _home}


def tidy(only: Any) -> dict[str, Any]:
    """The same condition always spelled the same way. Raises ValueError, in plain words, when it can't be applied."""
    if isinstance(only, list): only = {"all_of": only}
    if not isinstance(only, dict) or not only: raise ValueError(_SAY_WHICH)
    if not {"metric", "field", "all_of", "any_of"} & set(only):  # {"building": "D", "level": 4}
        only = {"all_of": [{"metric": fact, "value": value} for fact, value in only.items()]}
    for group in ("all_of", "any_of"):
        if group in only:
            if len(only) > 1 or not isinstance(only[group], list) or not only[group]: raise ValueError(_SAY_WHICH)
            parts = [p for part in only[group] for p in (tidy(part).get(group) or [tidy(part)])]
            return parts[0] if len(parts) == 1 else {group: parts}
    fact, value = only.get("metric", only.get("field")), only.get("value")
    op = {"=": "==", "in": "==", "any_of": "==", "not in": "!=", "not_in": "!="}.get(said_op := str(only.get("op", "==")), said_op)
    if isinstance(value, list):
        if op not in ("==", "!="): raise ValueError(f"Rooms can't be picked by {fact} with {op!r} and {value!r}.")
        return tidy({"any_of" if op == "==" else "all_of": [{"metric": fact, "op": op, "value": v} for v in value]})
    if not isinstance(fact, str) or fact not in {*_FACTS, *SIZES}: raise ValueError(f"The saved data can't pick rooms by {fact!r}, only by {', '.join(_FACTS)}.")
    if fact in _BEDS and op in ("==", "!=") and type(value) is bool: return {"metric": fact, "op": "==", "value": value == (op == "==")}
    if fact in _MEASURES and op in _COMPARE and type(value) in (int, float) and math.isfinite(value): return {"metric": fact, "op": op, "value": value}
    if fact in SIZES: raise ValueError(f"Rooms can't be picked by {fact} with {op!r} and {value!r}.")
    said = str(value).strip().lower()
    if fact == "home" and re.fullmatch(r"\w+[\s-]*(?:b|br|bed(?:room)?s?)", said): fact = "home_bedrooms"  # "1B" is a size, not a home's name
    known = _FACTS[fact](said)
    if known is None: raise ValueError(f"The saved data has no {fact} {value!r} to pick rooms by.")
    if op not in _COMPARE or (fact in ("building", "room", "home") and op not in ("==", "!=")):
        raise ValueError(f"Rooms can't be picked by {fact} with {op!r}.")
    return {"metric": fact, "op": op, "value": known}


# ---------- which rooms it covers ----------
def facts_of(room: dict[str, Any]) -> dict[str, Any]:
    return {**room, "home_bedrooms": _number(str(room.get("kind")).lower()), "home": _home(str(room.get("home")).lower())}


def holds(only: dict[str, Any], facts: dict[str, Any]) -> bool:
    if "all_of" in only: return all(holds(c, facts) for c in only["all_of"])
    if "any_of" in only: return any(holds(c, facts) for c in only["any_of"])
    if facts.get(only["metric"]) is None: raise ValueError(f"The saved data doesn't give the {only['metric']} of every room.")
    value = only["value"]
    if isinstance(value, dict): value = value.get(facts["building"])  # each building has its own top floor
    return value is not None and _COMPARE[only["op"]](facts[only["metric"]], value)


def number_floors(only: dict[str, Any], rooms: list[dict[str, Any]]) -> dict[str, Any]:
    """Level numbers in place of "top" and "bottom": each building's own, or only that of the building the condition names."""
    if "any_of" in only:
        inside = [r for r in rooms if not any(holds(c, r) for c in only["any_of"] if (c.get("metric"), c.get("op")) == ("building", "!="))]  # "all but the top floor of Building D"
        return {"any_of": [number_floors(c, inside) for c in only["any_of"]]}
    if "all_of" in only:
        inside = [r for r in rooms if all(holds(c, r) for c in only["all_of"] if c.get("metric") == "building")]
        return {"all_of": [number_floors(c, inside) for c in only["all_of"]]}
    if only["value"] not in ("top", "bottom"): return only
    end = max if only["value"] == "top" else min
    return {**only, "value": {b: end(r["level"] for r in rooms if r["building"] == b) for b in sorted({r["building"] for r in rooms})}, "said": only["value"]}


def but_not(only: dict[str, Any]) -> dict[str, Any]:
    """The condition for all the other rooms."""
    for group, other in (("all_of", "any_of"), ("any_of", "all_of")):
        if group in only: return {other: [but_not(c) for c in only[group]]}
    return {**only, "value": not only["value"]} if only["metric"] in _BEDS else {**only, "op": _OPPOSITE[only["op"]]}


def _phrases(parts: list[dict[str, Any]], scope: str) -> str:
    low, high = (next((p for p in parts if (p.get("metric"), p.get("op")) == ("level", op)), None) for op in (">=", "<="))
    if not (low and high): return ", ".join(_phrase(p, scope) for p in parts)
    span = f"on levels {low['value']} to {'the top' if 'top' in (high['value'], high.get('said')) else high['value']}"  # not "level 3 or higher, level 5 or lower"
    return ", ".join(span if p is low else _phrase(p, scope) for p in parts if p is not high)


def _levels(ends: Any) -> str:
    """Which level "the top floor" is, as in " (level 6 in Building A1, level 5 in Building D)"."""
    if not isinstance(ends, dict): return ""
    return f" (level {next(iter(ends.values()))})" if len(set(ends.values())) == 1 else f" ({', '.join(f'level {n} in Building {b}' for b, n in ends.items())})"


def _phrase(only: dict[str, Any], scope: str) -> str:
    if "all_of" in only: return _phrases(only["all_of"], scope)
    if "any_of" in only and any(c.get("op") == "!=" for c in only["any_of"]): return f"other than {in_words(but_not(only), scope)}"  # not "other than micro bedrooms or not in Building D"
    if "any_of" in only: return " or ".join(_phrase(c, scope) for c in only["any_of"])
    fact, op, value = only["metric"], only["op"], only["value"]
    if fact in _BEDS: return f"that {'' if value else 'don’t '}fit {_BEDS[fact]}".replace("’", "'")
    if fact in _MEASURES:
        much = f"{HOW_MUCH[op]} {round(value, 2):,g} {_MEASURES[fact]}"
        return f"with a {NAMES[fact]} of {much}" if _MEASURES[fact] == "ft" else f"with {much} of {NAMES[fact]}"
    if fact == "room": return f"{'other than' if op == '!=' else 'that are'} {_ROOMS[value]}"
    if fact == "home_bedrooms" and op not in ("==", "!="):
        return "in homes with " + {">=": "{} or more bedrooms", ">": "more than {} bedrooms", "<=": "{} or fewer bedrooms", "<": "fewer than {} bedrooms"}[op].format(value)
    if fact == "level":
        named = only.get("said") or (value if value in ("top", "bottom") else None)
        where = f"the {named} floor{_levels(value)}" if named else f"level {value}"
        return {"==": "on {}", "!=": "not on {}", ">=": "on {} or higher", ">": "above {}", "<=": "on {} or lower", "<": "below {}"}[op].format(where)
    where = {"building": f"Building {value}", "home": f"home {value}", "home_bedrooms": f"{value}-bedroom homes"}[fact]
    return f"{'not in' if op == '!=' else 'in'} {where}"


def in_words(only: dict[str, Any], scope: str) -> str:
    """The rooms a condition covers, as in "bedrooms in 2-bedroom homes" or "micro bedrooms on level 3"."""
    parts = only.get("all_of", [only])
    named = next((p for p in parts if p.get("metric") == "room" and p["op"] == "=="), None)
    return " ".join([_ROOMS[named["value"]] if named else f"{scope}s", _phrases([p for p in parts if p is not named], scope)]).strip()


def narrow(spec: dict[str, Any], targets: list[dict[str, Any]], version_data: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    """Apply a check's `only`: the check with a tidy condition, the rooms it covers, and how to say so in the result."""
    if any("only" in clause for clause in _inner_clauses(spec)): raise ValueError("Write `only` beside applies_to, not inside a clause.")
    if "only" not in spec: return spec, targets, {}
    scope = spec["applies_to"]
    if scope == "building": raise ValueError("A total for the whole project can't be limited to some rooms or homes.")
    only = tidy(spec["only"])
    numbered = number_floors(only, [facts_of(r) for r in version_data["rooms"]])
    covered = [r for r in targets if holds(numbered, facts_of(r))]
    words = in_words(numbered, scope)
    if not covered: raise ValueError(f"No {words} were measured in {version_data.get('version')}.")
    return {**spec, "only": only}, covered, {"covers": words, "covers_out_of": len(targets)}


def could_cover(only: dict[str, Any] | None, scope: str, home: str, version_data: dict[str, Any]) -> bool:
    """Whether a home that was not measured may hold a room the condition covers, going by its name ("A1-L3-LINK1-2B") and by the measured homes of its size."""
    rooms, said = [facts_of(r) for r in version_data["rooms"]], re.fullmatch(r"(A1|D)-L(\d+)-.+-(\d)B", home)
    alike = [r for r in rooms if said and r["home_bedrooms"] == int(said[3])]
    if not alike: return True
    picked, place = number_floors(places, rooms) if only and (places := without_sizes(only)) else None, {"building": said[1], "level": int(said[2]), "home": home}
    return any(r["type"] == scope and (not picked or holds(picked, {**r, **place})) for r in alike)


def without_sizes(only: dict[str, Any]) -> dict[str, Any] | None:
    """The condition without its sizes and beds: nobody knows those in a home that was not measured."""
    if "any_of" in only: return None if None in (parts := [without_sizes(c) for c in only["any_of"]]) else {"any_of": parts}
    if "all_of" in only: return {"all_of": parts} if (parts := [p for c in only["all_of"] if (p := without_sizes(c))]) else None
    return None if only["metric"] in SIZES else only


def groups(spec: dict[str, Any]) -> Iterator[tuple[str, list[dict[str, Any]]]]:
    """Every all_of and any_of in a check, with the tests in it."""
    for group in ("all_of", "any_of"):
        if isinstance(spec.get(group), list):
            yield group, [t for t in spec[group] if isinstance(t, dict)]
            for test in spec[group]:
                if isinstance(test, dict): yield from groups(test)


def metrics_in(spec: dict[str, Any]) -> list[str]:
    return list(dict.fromkeys(c["metric"] for c in [spec, *_inner_clauses(spec)] if "metric" in c))


def _inner_clauses(clause: dict[str, Any]) -> list[dict[str, Any]]:
    inner = [c for group in ("all_of", "any_of") for c in clause.get(group) or [] if isinstance(c, dict)]
    return inner + [deeper for c in inner for deeper in _inner_clauses(c)]
