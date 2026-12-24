"""What a rule's own words say about who it covers, so a check that ignores them is refused, not answered (<=250 lines).

The AI writes the check. This reads the rule separately, without the AI, and compares: "bedrooms on the top floor"
must not come back as an answer about every bedroom.
"""
from __future__ import annotations

import math
import re
from typing import Any, Callable, Collection, Iterator

from .comparisons import misread
from .conditions import holds, in_words, number_floors, tidy
from .limits import at_odds
from .mentions import FLOOR, HOMES, NAMED, ROOM, UNIT, mentions, plain, shorten
from .tools import run_check
from .units import amounts
from .wording import clause

_NUMBER = re.compile(r"(?<![\w@.,-])(?<!@level )(?<!@home_bedrooms )(\d[\d,]*(?:\.\d+)?)(?![\d-])|\b(?:queen|singles?|twins?)\b", re.I)
_OPPOSITE = {"==": "!=", ">=": "<", ">": "<=", "<=": ">", "<": ">="}
_REQUIRES = re.compile(rf"\b(?:must|shall|should|needs?|ha(?:s|ve)\s+to|at\s+(?:least|most)|no\s+(?:more|less|fewer|bigger|smaller)|minimum|maximum|may|fits?)\b|\d{UNIT}", re.I)
_VAGUE_FLOORS = re.compile(rf"\b(?:(?:upper|lower|middle)(?:most)?\s+{FLOOR}|(?:top|highest|bottom|lowest)\s+(?:(?:\d|two|three)\s+)?(?:floors|levels|storeys|stories))\b", re.I)
_SAID_WHICH = re.compile(r"[\s(,:=-]+(?:(?:i\.?e\.?|meaning|that\s+is|so|on|from|only|the)[\s,:]+)*@level\b", re.I)  # "upper floors (4th and up)"
_OTHER_BEDS = re.compile(r"\b(?:king|bunk|crib|cot)s?(?:[\s-]*sized?)?(?:\s+beds?)?\b|\b(?:double|full)(?:[\s-]*sized?)?\s+beds?\b|\b(?:an?|1|[3-9])\s+(?:single|twin)(?:[\s-]*sized?)?\s+beds?\b|\b[2-9]\s+queen(?:[\s-]*sized?)?(?:\s+beds?)?\b", re.I)
_NOT_SAVED = re.compile(
    rf"\bBCC\b|\b(?i:building|bldg|tower|parcel)\s+(?-i:[B-CE-Z]|A[02-9])\b|\b(?:basement|cellar|mezzanine|attic)\b|\b(?:corner|accessible|ADA|affordable|market[\s-]rate|end|(?:north|south|east|west|street|courtyard|garden|alley)(?:ern)?(?:[\s-]*(?:facing|side))?)\s+(?:[\w-]+\s+)?{ROOM}\b"
    rf"|\b{ROOM}\s+(?:that\s+)?(?:are\s+)?(?:fac(?:e|ing)|overlook(?:ing)?|next\s+to|adjacent\s+to|beside|near|(?:directly\s+)?(?:above|over|below|under)\s+the\s+(?:trash|laundry|mail|lobby|garage|parking|class|kitchen|elevator|lift|stair|street|amenity|entr))\b[\w\s]{{0,20}}", re.I)
_ODD_HOMES = re.compile(  # "bedrooms in family-size homes": a kind of home the data has no word for
    rf"\b(?:bed|play)?rooms?\s+(?:in|of|inside|within)\s+(?:(?:an?|all|every|each|any|both|the|our|its|these|those|\d+)\s+(?:of\s+)?)*(?!(?:an?|all|every|each|any|both|the|our|its|these|those|new|proposed|measured|"
    rf"remaining|finished|individual|private|residential|housing|living|dwelling|buildings?['’]?s?['’]?)\s)([a-z][\w-]*\s+{HOMES})\b", re.I)
_SOME_ROOMS = re.compile(r"(?<!every )(?<!each )(?<!all )(?<!the )(?<![\d.,])\b(?:\d+(?:\.\d+)?(?:\s*%|\s+percent)?|half|most|some|several|a\s+(?:few|third|quarter))\s+(?:of\s+)?(?:(?:the|all|those|its)\s+)*(?:bed|play)?rooms?\b"
                         r"|\b(?:averag\w+|median|combined|sum\s+of|add(?:s|ed|ing)?\s+up|in\s+total|total(?:s|l?ing)?\s+(?:at\s+least|at\s+most|\d))\b", re.I)
_EVERY_ROOM = re.compile(r"(?:^|[.!?;]\s+|\b(?:every|each|all|any|no)\s+(?:of\s+the\s+)?)(?:bed|play)rooms?\s+(?:must|shall|should|needs?|ha(?:s|ve)|may|can|is|are|with|that|under|over|smaller|larger)\b", re.I)
_TWO_WAYS = re.compile(r"\b[2-9]\s+(?:[\w-]+,?\s+){0,3}(?:ways?|routes?|paths?|exits?|means)\b", re.I)
_ONE_WAY = {"homes_with_continuous_egress_to_row", "all_units_continuous_egress_to_row"}
_BY_HOME = {"total_units", "bcc_units", "bcc_share_pct", "homes_reaching_lift", "max_door_to_lift_ft", "max_door_to_lift_turns",
            *_ONE_WAY}
_PER_BUILDING = {"min_trash_sf", "min_mail_sf", "min_laundry_sf", "max_elevators_per_building", "min_egress_routes_per_building"}  # also saved as a1_* and d_*
_PARTS = {"applies_to", "metric", "op", "value", "all_of", "any_of", "only", "mode", "assumptions", "conversion_note", "injection_warnings"}


_RULE_AT_ODDS = ("Contradictory", "Impossible", "Vacuous")
_NO_SECOND_TRY = (*_RULE_AT_ODDS[:2], "No ", "The saved data", "A total for")
_AREA = {"clear_sf": "clear floor area inside the finished walls", "free_sf": "floor area that fixed furniture leaves free", "nominal_sf": "area to the wall centerlines"}
_AREA_SAID = re.compile(r"\b(?:clear|net|inside|interior|finished|usable|free|unobstructed|furniture|wardrobes?|nominal|gross|cent(?:er|re)[\s-]?lines?|wall[\s-]to[\s-]wall)\b", re.I)


def answer(rule: str, spec: dict[str, Any], version_data: dict[str, Any], tool_call_id: str, mode: str = "pass_if", asked: Collection[str] = ()) -> dict[str, Any]:
    """Run the AI's check if it answers the rule. A refusal with a "hint" is worth sending back to the AI; without one, no other check would do.
    `asked` holds the hints it already got: when it looked again and sent the same reading, that one counts, and the reader is told."""
    if spec.get("only") in (None, {}, []): spec = {k: v for k, v in spec.items() if k != "only"}
    res, missed = run_check(spec, version_data, tool_call_id, mode=mode), overlooked(rule, {**spec, "mode": mode}, asked)
    error = res.get("error", "")
    broken = bool(error) and not error.startswith(_NO_SECOND_TRY)  # the check itself is wrong, whatever the rule says
    if missed and not error.startswith(_RULE_AT_ODDS[:2]) and not (broken and "hint" in missed): return {"tool_call_id": tool_call_id, **missed, "findings": [], "verdicts": {}}
    stated = any(_limits(spec)(m) for m in _NUMBER.finditer(shorten(rule)))
    if error.startswith("Vacuous") and stated: res["question"] = f"No {spec['applies_to']} could ever fail this: {clause(spec)}. Which number did you mean?"
    elif error.startswith(_RULE_AT_ODDS[:2]): res["question"] = at_odds([spec], version_data) or "No room or building could meet every part of this rule. Which part should change?"
    if broken:
        res["hint"] = ("Correct the check and run it again with the exact fields listed. If none of them measures this, call ask_clarification(kind='cannot_check'); "
                       "never use a field that measures something else.")
    area = next((c["metric"] for c in _clauses(spec) if c.get("metric") in _AREA), None)
    if area and not error and not _AREA_SAID.search(_about(rule, spec)): res["assumption"] = f"The rule doesn't say how to measure the area, so this used the {_AREA[area]}."
    if asked and not error and (doubt := misread(_about(rule, spec), {**spec, "mode": mode})): res["reading"] = doubt["if_kept"]
    return res


def _clauses(spec: dict[str, Any]) -> Iterator[dict[str, Any]]:
    yield spec
    for group in ("all_of", "any_of"):
        for clause in spec.get(group) or []:
            if isinstance(clause, dict): yield from _clauses(clause)


def _about(rule: str, spec: dict[str, Any]) -> str:
    """The part of the rule this check answers: the sentences that state its limit, and any that require nothing themselves."""
    sentences, mine = [shorten(s) for s in re.split(r"(?<=;)\s+|\n+|(?<=[.!?])\s+(?=[^a-z0-9])", rule)], _limits(spec)
    scope = str(spec.get("applies_to"))[:4]
    stated = [s for s in sentences if any(mine(m) for m in _NUMBER.finditer(s))] or [s for s in sentences if scope in s.lower() or "@room" in s] or sentences
    return " ".join(s for s in sentences if s in stated or not _REQUIRES.search(s))


def _limits(spec: dict[str, Any]) -> Callable[[re.Match[str]], bool]:
    """Tells whether a number (or "queen", "single") in the rule is a limit this check tests."""
    values = {float(c["value"]) for c in _clauses(spec) if type(c.get("value")) in (int, float)}
    beds = any(c.get("metric") in ("queen_fits", "two_singles_fits") for c in _clauses(spec))
    return lambda m: any(math.isclose(a, v, rel_tol=2e-4, abs_tol=1e-6) for a in amounts(m.string, m.start()) for v in values) if m[1] else beds


def _subject(text: str, spec: dict[str, Any]) -> list[tuple[int, int, str, dict[str, Any], str]]:
    """The mentions that go with this check's own limit. A rule may set several: "130 sf in Building A1 and 120 in Building D"."""
    said, mine = list(mentions(text)), _limits(spec)
    unit = rf"{UNIT}|\s+{HOMES}\b" if spec.get("applies_to") == "building" else UNIT  # "8 homes with two or more bedrooms, and 20 percent of all homes"
    stops = [(m.start(), mine(m)) for m in _NUMBER.finditer(text) if mine(m) or (m[1] and re.match(unit, text[m.end():], re.I))]
    if all(ours for _, ours in stops) or not any(ours for _, ours in stops): stops = []  # one limit, or none of the numbers is this check's
    limit_first = bool(stops and said) and stops[0][0] < said[0][0]  # "130 sf in A1" rather than "A1 needs 130 sf"
    owner = []
    for at, _, _, _, how in said:
        earlier, later = [i for i, (stop, _) in enumerate(stops) if stop < at], [i for i, (stop, _) in enumerate(stops) if stop > at]
        owner.append((later or [None])[0] if how == "but" else (earlier or later or [None])[-1 if earlier else 0] if limit_first else (later or earlier[-1:] or [None])[0])
    for i in range(len(stops) - 1, 0, -1):  # "A1 needs 130 sf and a side of 10 ft": the second limit is about the same rooms
        if i not in owner and not re.search(ROOM, text[stops[i - 1][0]:stops[i][0]], re.I): stops[i - 1] = (stops[i - 1][0], stops[i - 1][1] or stops[i][1])
    out = []
    for mention, i in zip(said, owner):
        ours = i is None or stops[i][1]
        if mention[4] == "but": out.append((*mention[:4], "only" if ours and i is not None else "not"))
        elif ours: out.append(mention)
    return out


def _but_not(test: dict[str, Any]) -> dict[str, Any]:
    if "all_of" in test: return {"any_of": [_but_not(c) for c in test["all_of"]]}
    return {**test, "op": _OPPOSITE[test["op"]]}


def _facts_in(only: dict[str, Any] | None) -> set[str]:
    return {c["metric"] for c in _clauses(only or {}) if "metric" in c}


def _needed(text: str, subject: list[tuple[int, int, str, dict[str, Any], str]]) -> dict[str, Any] | None:
    """The condition the rule's words ask for; None when it covers every room."""
    facts = list(dict.fromkeys(fact for _, _, fact, _, _ in subject))
    meant = [{"any_of": tests} for f in facts if (tests := [test for _, _, fact, test, how in subject if (fact, how) == (f, "only")])]
    left_out = [_but_not(test) for _, _, _, test, how in subject if how == "not"]
    either = any(a[2] != b[2] and re.search(r"\bor\b", text[a[1]:b[0]], re.I) for a, b in zip(subject, subject[1:]))  # "in Building D or on the top floor"
    parts = ([{"any_of": meant}] if either and meant else meant) + left_out
    return tidy({"all_of": parts}) if parts else None


def overlooked(rule: str, spec: dict[str, Any], asked: Collection[str] = ()) -> dict[str, Any] | None:
    """Why this check doesn't answer the rule it came from, as {"error", "hint"?, "only"?}; None when nothing is missing. No hint: no other check could."""
    if stray := sorted({key for c in _clauses(spec) for key in c} - _PARTS):
        return {"error": f"The check had a part the code doesn't know: {', '.join(stray)}.", "hint": "Limit rooms with `only`."}
    text, scope = _about(rule, spec), spec.get("applies_to")
    if scope != "building" and _SOME_ROOMS.search(NAMED.sub(lambda m: " bedrooms " if m[1] == "room" else " ", text)):
        return {"error": "This rule counts, adds up or averages rooms, or asks for only some of them. The code checks each room on its own, so it can't answer that."}
    if {"queen_fits", "two_singles_fits"} & {c.get("metric") for c in _clauses(spec)} and (other := _OTHER_BEDS.search(text)):
        return {"error": f"The saved data only says whether a queen bed or two single beds fit, so it can't check {plain(other[0])}."}
    return doubt if (doubt := misread(text, spec)) and doubt["hint"] not in asked else _other_rooms(rule, spec)


def _other_rooms(rule: str, spec: dict[str, Any]) -> dict[str, Any] | None:
    """Set when the check covers other rooms, or another total, than the ones the rule is about."""
    text, scope = _about(rule, spec), spec.get("applies_to")
    if isinstance(spec.get("all_of"), list) and len(spec["all_of"]) > 1:
        missed = [_other_rooms(rule, {**{k: v for k, v in spec.items() if k != "all_of"}, **c}) for c in spec["all_of"]]
        first = next(filter(None, missed), None)
        if not first or "hint" not in first or all(m == first for m in missed): return first
        return {**first, "hint": "The limits in this check are about different rooms. Send one run_check for each group of rooms, each with its own `only`."}
    subject = [m for m in _subject(text, spec) if not (m[2] == "room" and scope == "playroom")]
    if scope == "building": return _overlooked_total(text, subject, spec)
    if (vague := _VAGUE_FLOORS.search(text)) and not _SAID_WHICH.match(text, vague.end()): return {"error": f"Say which levels you mean by “{vague[0]}”, for example “levels 4 to 6”."}
    if unsaved := _NOT_SAVED.search(text): return {"error": f"The saved data doesn't say which rooms are meant by “{plain(unsaved[0])}”, so it can't check only those."}
    if odd := _ODD_HOMES.search(text): return {"error": f"The saved data doesn't say which homes are meant by “{plain(odd[1])}”, so it can't check only those."}
    try: only = tidy(spec["only"]) if "only" in spec else None
    except ValueError: return None  # run_check says what is wrong with it
    named, needed = {m[2] for m in subject}, _needed(text, subject)
    everyone = bool(_EVERY_ROOM.search(text)) and not re.search(rf"\b(?:{HOMES}|buildings?|{FLOOR})\b", text, re.I)  # "Every bedroom must ...", and no words that could single some out
    if named <= _facts_in(only) and any("any_of" in c and len(_facts_in(c)) > 1 for c in _clauses(only or {})): return None  # an "or" the AI spelled out
    sizes, homes = ({c["value"] for c in [*_clauses(only or {}), *_clauses(needed or {})] if c.get("metric") == fact} for fact in ("home_bedrooms", "home"))
    places = [(b, level, "-") for b in ("A1", "D") for level in range(1, 10)] + [(h.split("-")[0], int(h.split("-")[1][1:]), h) for h in homes]
    world = [{"building": b, "level": level, "home": home, "home_bedrooms": n, "room": r} for b, level, home in places for n in {1, 2, 3} | sizes
             for r in (("PLAYROOM",) if scope == "playroom" else ("BED", "BED2", "MICRO BEDROOM"))]
    covered, expected = ([r for r in world if all(holds(number_floors(c, world), r) for c in conditions)] for conditions in (
        [only] if only else [], ([needed] if needed else []) + ([] if everyone else [c for c in (only or {}).get("all_of", [only] if only else []) if not _facts_in(c) & named])))
    if covered != world and not everyone and _facts_in(only) - {m[2] for m in mentions(shorten(rule))}:
        return {"error": f"The rule's own words don't say {in_words(only, scope)}, so that was a guess.",
                "hint": "If those words only name a study, drawing or schedule, the rule covers them all: run it again without `only`. If they pick out rooms you can't tell for certain, ask which ones with ask_clarification."}
    if covered == expected: return None
    return {"error": f"The rule is about {in_words(needed, scope) if needed else f'every {scope}'}, but the check covered {in_words(only, scope) if only else f'every {scope}'}.",
            **({"only": needed, "hint": "Run it again limited to those rooms."} if needed else {"hint": "Run it again without `only`."})}


def _overlooked_total(text: str, subject: list[tuple[int, int, str, dict[str, Any], str]], spec: dict[str, Any]) -> dict[str, Any] | None:
    named = [(fact, test.get("value")) for _, _, fact, test, how in subject if how == "only"]
    leaves = [(c["metric"], c.get("op")) for c in _clauses(spec) if "metric" in c]
    one = {value for fact, value in named if fact == "building"}
    on_parcel = re.search(r"parcel\s+@building", text, re.I)  # "46 homes, counting Parcel D's 6" is still about the whole project
    if len(one) == 1 and any(not metric.startswith(f"{(name := next(iter(one))).lower()}_") and (metric in _PER_BUILDING or not on_parcel) for metric, _ in leaves):
        return {"error": f"The saved number is for the whole project, not for Building {name} alone.",
                "hint": f"Use a field that starts with {name.lower()}_, or ask_clarification(kind='cannot_check') if none measures this."}
    metrics = {metric for metric, _ in leaves}
    if any(m in _PER_BUILDING or m.startswith(("a1_", "d_")) for m in metrics) and re.search(r"\b(?:combined|together|sum\s+of|add(?:s|ed)?\s+up)\b", text, re.I):
        return {"error": "The saved data has this number for each building, and the code can't add the two together."}
    if metrics & _ONE_WAY and any(_TWO_WAYS.search(part) and (re.search(rf"\b(?:{HOMES}|doors?)\b", part, re.I) or "building" not in part.lower()) for part in re.split(r"\band\b|;", text)):
        return {"error": "The saved data follows one way out from each home, so it can't show two separate ones."}
    by_size = any(fact == "home_bedrooms" for fact, _ in named) and not metrics & {"bcc_2plus_br_units", "unit_type_count"}
    if metrics & _BY_HOME and (by_size or any(fact == "level" for fact, _ in named)):
        return {"error": "Homes are only counted for the whole project, not by floor or by number of bedrooms."}
    reaches = ("<", "<=", "==") if spec.get("mode") == "flag_if" else (">", ">=", "==")
    if any(metric == "max_height_ft" and op in reaches for metric, op in leaves) and not re.search(r"\b(?:tallest|highest|peak|max(?:imum)?)\b", text, re.I):
        return {"error": "The saved data has one height, the tallest building's, so it can't show that every building is that tall."}
    return None
