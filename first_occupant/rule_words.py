"""The double-check: what a rule's own words say against the check the AI wrote for it (<=250 lines).

The AI writes the check. This reads the rule separately, without the AI, and compares: "bedrooms on the top floor" must not come back as an answer about every
bedroom. This reading can be the wrong one too, so the AI is asked to look again. If it stands by its check, neither is certain, and the reader is asked, with what each of them comes to.
"""
from __future__ import annotations

import json
import re
from typing import Any, Collection, Iterator

from model_settings import SETTINGS

from .conditions import BUILDINGS, SIZES, in_words, tidy
from .left_out import ANY_ROOM, another_number, homes_in_all, not_exact, not_saved
from .comparisons import BED, limits_said
from .limits import at_odds
from .mentions import FLOOR, HOMES, mentions, plain, shorten
from .misreadings import about_those, as_tests, misread
from .questions import as_rule
from .stated import about, check_of, clauses, limits_in, sentences, states_limit, untested, well_formed
from .tools import run_check
from .unplaced import FOR_EACH, THEIR_HOMES, no_number_for, out_of_reach, some_homes, unknown_group, unplaced
from .which_rooms import named_by, other_rooms, readings
from .wording import clause, comes_to

_OTHER_BEDS = re.compile(r"\b(?:king|bunk|crib|cot)s?(?:[\s-]*sized?)?(?:\s+beds?)?\b|\b(?:double|full)(?:[\s-]*sized?)?\s+beds?\b|\b(?:an?|1|[3-9])\s+(?:single|twin)(?:[\s-]*sized?)?\s+beds?\b|\b[2-9]\s+queen(?:[\s-]*sized?)?(?:\s+beds?)?\b", re.I)
_TWO_WAYS = re.compile(r"\b[2-9]\s+(?:[\w-]+,?\s+){0,3}(?:ways?|routes?|paths?|exits?|means)\b", re.I)
_ONE_WAY = {"homes_with_continuous_egress_to_row", "all_units_continuous_egress_to_row"}
_BY_HOME = {"total_units", "bcc_units", "bcc_share_pct", "homes_reaching_lift", "max_door_to_lift_ft", "max_door_to_lift_turns",
            *_ONE_WAY}
_COUNTS = {"total_units": "", "bcc_units": "bcc family families go goes"}  # counts of homes, and the words that say of which ones
_PER_BUILDING = {"min_trash_sf", "min_mail_sf", "min_laundry_sf", "max_elevators_per_building", "min_egress_routes_per_building"}  # also saved as a1_* and d_*
_PARTS = {"applies_to", "metric", "op", "value", "all_of", "any_of", "only", "mode", "assumptions", "conversion_note", "injection_warnings"}


_CORRECT_IT = "Correct the check and run it again with the exact fields listed. If none of them measures this, call ask_clarification(kind='cannot_check'); never use a field that measures something else."
_RULE_AT_ODDS = ("Contradictory", "Impossible", "Vacuous")
_NO_SECOND_TRY = (*_RULE_AT_ODDS[:2], "No ", "The saved data", "A total for")
_AREA = {"clear_sf": "clear floor area inside the finished walls", "free_sf": "floor area that fixed furniture leaves free", "nominal_sf": "area to the wall centerlines"}
_AREA_SAID = re.compile(r"\b(?:clear|net|inside|interior|finished|usable|free|unobstructed|furniture|wardrobes?|nominal|gross|cent(?:er|re)[\s-]?lines?|wall[\s-]to[\s-]wall)\b", re.I)
_DENIES = re.compile(r"\b(?:no|not|nothing|never|cannot|lacks?|missing|without)\b|n[’']t\b", re.I)
_FACT_NAMED = {"level": rf"\b{FLOOR}\b", "building": r"\b(?:buildings?|parcels?|towers?)\b", "room": r"\b(?:micro|main|second|(?:kind|type)s?\s+of\s+(?:bed)?rooms?|(?:bed)?room\s+(?:kind|type)s?)\b",
               "home_bedrooms": r"\b(?:\w+[\s-]bedroom|(?:number|count)\s+of\s+bedrooms|bedroom\s+count|(?:home|unit|apartment)\s+(?:size|type)s?)\b"}
_HOME_TYPES = re.compile(rf"(?<!\bthe )(?<!\ball )(?<!\bthese )\b\d+\s+(?:[\w-]+\s+)?(?:{HOMES}\s+types?|types?\s+of\s+{HOMES})\b"
                         r"(?!\s*,?\s*(?:must|shall|should|needs?|ha(?:s|ve)|are|with|each|all|that|which|where)\b(?!\s+(?:be\s+)?(?:provided|offered|included|required|needed)\b))", re.I)  # how many, not "the 3 home types must each have a balcony"
_WIDTH = re.compile(r"^(?!.*\b(?:long\w*|sides?|dimensions?|directions?|lengths?|deep|depths?)\b).*\b(?:wide|width|narrow(?:er|est)?)\b", re.I | re.S)
_ROOM_ONLY = re.compile(r"^(?!.*\b(?:doors?|doorways?|windows?|closets?|wardrobes?|halls?|hallways?|corridors?|aisles?|paths?|openings?|walls?|stairs?|beds?|furniture|clearance|circles?|wheelchairs?)\b)(?=.*(?:\b(?:bed|play)rooms?\b|@room\b))", re.I | re.S)
_KIND_NAMED = {"bedroom": re.compile(r"\b(?:bed|bd)\s?rooms?\b|\bbdrms?\b|@room\b", re.I), "playroom": re.compile(r"\bplay\s?rooms?\b", re.I)}
_SIDES = {"min_clear_side_ft": "shorter", "max_clear_side_ft": "longer"}
_SIDE_NAMED = {"max_clear_side_ft": re.compile(r"\b(?:long(?:er|est)?|larger|largest|bigger|biggest|greater|greatest)\s+(?:side|dimension|direction|wall|edge|way)s?\b|\blengthwise\b", re.I),
               "min_clear_side_ft": re.compile(r"\b(?:short(?:er|est)?|smaller|smallest|narrow(?:er|est)?|least|min(?:imum)?)\s+(?:side|dimension|direction|wall|edge|way)s?\b", re.I)}
_ANY_SIDE = re.compile(r"\b(?:each|every|either|both|any|all|no|neither|1|one)\s+(?:of\s+(?:its|the)\s+)?(?:sides?|dimensions?|directions?|walls?|ways?)\b", re.I)
_SIDE_MEANT = {"max_clear_side_ft": re.compile(r"\b(?:long|lengths?)\b", re.I), "min_clear_side_ft": re.compile(r"\b(?:wide|widths?|narrow\w*|across)\b", re.I)}  # a room's width is its shorter side
_WHICH_RULE = re.compile(r"\b(?:which|what)\s+(?:saved\s+)?rule\b|\brule\s+text\b|\bshare\s+(?:the|your)\s+rule\b", re.I)
_SO_MANY_HOMES = re.compile(rf"(?<![\w@.,-])\d+(?=\s+(?:\w+\s+)?{HOMES}\b)", re.I)
_EVERY_HOME = re.compile(rf"\b(?:every|each|all)\s+(?:(?:single|of|the|\d+)\s+)*{HOMES}\b", re.I)
_REACHES_A_LIFT = re.compile(r"\b(?:reach\w*|routes?|access\w*|(?:get|way|connect\w*)\s+to)\b[^.;]*\b(?:lifts?|elevators?)\b", re.I)
_IF_THAT_IS_ALL = "If that was all that was missing, run the check. If something else is missing, call ask_clarification(kind='cannot_check') again."


def answer(rule: str, spec: dict[str, Any], version_data: dict[str, Any], tool_call_id: str, mode: str = "pass_if", asked: Collection[str] = (), context: str | None = None) -> dict[str, Any]:
    """Run the AI's check if it answers the rule. A refusal with a "hint" is worth sending back to the AI; without one, no other check would do.
    `asked` holds the hints it already got: when it looked again and sent the same reading, the reader gets the question. `context` is the brief's other lines."""
    if spec.get("only") in (None, {}, []): spec = {k: v for k, v in spec.items() if k != "only"}
    if not well_formed(spec) or "applies_to" not in spec: return {**(res := run_check(spec, version_data, tool_call_id, mode=mode)), "error": res.get("error") or "The check had a shape the code doesn't know.", "hint": _CORRECT_IT, "findings": [], "verdicts": {}}
    sent, spec = {**spec, "mode": mode}, as_tests({**spec, "mode": mode})
    text = " ".join(s for s, _ in about(rule, spec))
    def run(check: dict[str, Any]) -> dict[str, Any]: return run_check({k: v for k, v in about_those(text, check).items() if k != "mode"}, version_data, tool_call_id, mode=mode)
    res = run(sent)
    missed, error = overlooked(rule, spec, asked, version_data, context), res.get("error", "")
    broken = bool(error) and not error.startswith(_NO_SECOND_TRY)  # the check itself is wrong, whatever the rule says
    if missed and not error.startswith(_RULE_AT_ODDS[:2]) and not (broken and "hint" in missed):
        return {"tool_call_id": tool_call_id, **{k: v for k, v in missed.items() if k in ("error", "hint")}, "findings": [], "verdicts": {}}
    if error.startswith("Vacuous") and states_limit(rule, spec): res["question"] = f"No {spec['applies_to']} could ever fail this: {clause(spec)}. Which number did you mean?"
    elif error.startswith(_RULE_AT_ODDS[:2]): res["question"] = at_odds([spec], version_data) or "No room or building could meet every part of this rule. Which part should change?"
    if broken: res["hint"] = _CORRECT_IT + (f" Write a limit as a number: the project has {n} homes in all." if any(isinstance(c.get("value"), str) for c in clauses(spec)) and spec.get("applies_to") == "building" and (n := max(homes_in_all(version_data), default=0)) else "")
    area = next((c["metric"] for c in clauses(spec) if c.get("metric") in _AREA), None)
    if area and not error and not _AREA_SAID.search(text): res["assumption"] = f"The rule doesn't say how to measure the area, so this used the {_AREA[area]}."
    if not asked or error or not (doubt := next((said for said in objections(rule, spec, version_data, context) if "if_kept" in said), None)): return res
    other = about_those(text, doubt["other"]) if doubt.get("other") else None
    if other and (same := run(other)).get("verdicts") == res["verdicts"]: return same if "extra" in doubt else res  # whichever was meant, every room gets the same answer
    question = doubt["if_kept"].replace("[this]", comes_to(about_those(text, sent), version_data)).replace("[other]", comes_to(other, version_data) if other else "")
    return {"tool_call_id": tool_call_id, "question": question, "findings": [], "verdicts": {}}


def overlooked(rule: str, spec: dict[str, Any], asked: Collection[str] = (), version_data: dict[str, Any] | None = None, context: str | None = None) -> dict[str, Any] | None:
    """The first thing that speaks against this check and that the AI has not looked at again yet; None when nothing does."""
    return next((said for said in objections(rule, spec, version_data, context) if "if_kept" not in said or said["hint"] not in asked), None)


def objections(rule: str, spec: dict[str, Any], version_data: dict[str, Any] | None = None, context: str | None = None) -> Iterator[dict[str, Any]]:
    """What the rule's words say against this check, as {"error", "hint"?, "if_kept"?, "other"?, "extra"?}. No hint: no other check could answer the rule.
    One with "if_kept" is only a doubt. It is the question for the reader if the AI looks again and keeps its check: [this] and [other] stand for what that check and the other reading's come to."""
    if stray := sorted({key for c in clauses(spec) for key in c} - _PARTS):
        yield {"error": f"The check had a part the code doesn't know: {', '.join(stray)}.", "hint": "Limit rooms with `only`."}; return
    spec = as_tests(spec)
    if isinstance(spec.get("only"), dict) and any(c.get("metric") == size for c in clauses(spec["only"]) for size in SIZES):  # "bedrooms in Building D or over 140 sf": there is nothing in the words to hold this against
        yield {"error": "The AI's check picked rooms by their place or by their size, whichever is true, and that can't be double-checked, so it was not used.",
               "hint": "Send one run_check for each group of rooms, each with its own `only`."}; return
    if other := another_number(rule, spec, context, version_data): yield other; return  # nothing else matters then
    if other := not_exact(rule, spec): yield other
    told, scope = about(rule, spec), spec.get("applies_to")
    text = " ".join(s for s, _ in told)
    doubt = misread(text, spec)
    if scope == "building":
        if doubt: yield doubt  # first: turned around, "at least 75 ft tall" may answer the rule after all
        if wrong := _another_total(text, rule, spec): yield wrong
        if not SETTINGS.is_p3 and (place := no_number_for(text)):
            yield {"error": f"The saved numbers are for the whole project, and none is for “{place}” alone, so the check was not used.",
                   "hint": f"If “{place}” is one building, one home or a part of the project, call ask_clarification(kind='cannot_check'). If the rule is about the whole project, send exactly the same check again.",
                   "if_kept": f"The saved data has no number for “{place}” alone. If you mean the whole project: [this]"}
        if words := _homes_meant(told, spec): yield _who_is_that(words, spec)
    else:
        if why := out_of_reach(text): yield {"error": why}
        if other := _other_kind(rule, spec): yield other
        if {"queen_fits", "two_singles_fits"} & {c.get("metric") for c in clauses(spec)} and (other := _OTHER_BEDS.search(text)):
            yield {"error": f"The saved data only says whether a queen bed or two single beds fit, so it can't check {plain(other[0])}."}
        if words := unknown_group(told): yield _who_is_that(words, spec)
        if other := other_rooms(rule, spec, version_data): yield other
        if doubt: yield doubt
        if side := _other_side(text, spec): yield side
    if idle := _changes_nothing(spec): yield idle


def _other_kind(rule: str, spec: dict[str, Any]) -> dict[str, Any] | None:
    """Set when the rule names bedrooms and no playrooms, and the check is about playrooms, or the other way round."""
    text, mine = shorten(rule), spec["applies_to"]
    named = {kind for kind, words in _KIND_NAMED.items() if words.search(text)}
    if mine not in _KIND_NAMED or len(named) != 1 or (kind := named.pop()) == mine or ANY_ROOM.search(text): return None  # "every room, playrooms included"
    other = {**{k: v for k, v in spec.items() if k != "only"}, "applies_to": kind}
    only = readings(rule, other)[0][0]
    return {"error": f"The rule is about {kind}s, and the AI's check covered {mine}s, so it was not used.",
            "hint": f"The rule names {kind}s, and your check covers {mine}s. If it is about {kind}s, run the check again with applies_to {json.dumps(kind)}{f' and `only`: {json.dumps(only)}' if only else ''}. If it does mean {mine}s, send exactly the same check again.",
            "if_kept": f"The rule says {kind}s, and the AI looked at {mine}s. If you mean the {kind}s: [other] If you mean the {mine}s: [this] Which did you mean?", "other": {**other, **({"only": only} if only else {})}}


def _other_side(text: str, spec: dict[str, Any]) -> dict[str, Any] | None:
    """Set when the rule's one length is about a room's longer side and the check tests the shorter one, or the other way round."""
    lengths = [c for c in clauses(spec) if c.get("metric") in _SIDES]
    if len(lengths) != 1 or _ANY_SIDE.search(text) or not all(any("metric" in c and s.is_about(c) for c in clauses(spec)) for s in limits_said(text)): return None
    named = {side for side, words in _SIDE_NAMED.items() if words.search(text)} or {side for side, words in _SIDE_MEANT.items() if words.search(text)}
    if len(named) != 1 or (side := named.pop()) == (tested := lengths[0]["metric"]): return None
    def with_that(test: dict[str, Any]) -> dict[str, Any]: return {k: side if k == "metric" and v == tested else [*map(with_that, v)] if k in ("all_of", "any_of") else v for k, v in test.items()}
    return {"error": f"The AI's check tested a room's {_SIDES[tested]} side, and the rule seems to be about its {_SIDES[side]} side, so it was not used.",
            "hint": f"The rule seems to be about a room's {_SIDES[side]} side. That is {side}. If so, run the check with it. If {tested} is right, send exactly the same check again.",
            "if_kept": "I can't tell which side of a room this is about. If it is the shorter side: " + ("[this] If it is the longer side: [other]" if tested == "min_clear_side_ft" else "[other] If it is the longer side: [this]") + " Which did you mean?", "other": with_that(spec)}


def _changes_nothing(spec: dict[str, Any]) -> dict[str, Any] | None:
    """Set when another part of the check settles one part of it: "at least 80 sf, and either at least 80 sf or no queen fits" says no more than "at least 80 sf"."""
    for whole, inner in (("all_of", "any_of"), ("any_of", "all_of")):
        parts = spec.get(whole) or []
        for part in parts:
            if not (settled := next((c for c in part.get(inner) or [] if c in parts), None)): continue
            rest, alone = [c for c in parts if c not in (part, settled)], {k: v for k, v in spec.items() if k != whole}
            return {"error": "One part of the AI's check changes nothing, so the check may have misread the rule. It was not used.",
                    "hint": f"In your check, “{clause(part)}” changes nothing, because “{clause(settled)}” stands beside it. If the limit is only for some of them, send {json.dumps(part)} without the other part. "
                            "If it is for all of them, send only the limit.",
                    "if_kept": "I can't tell whether this limit is for all of them or only for some. [this] [other] Which did you mean?", "other": {**alone, **({whole: [part, *rest]} if rest else part)}}
    return None


def _homes_meant(told: list[tuple[str, bool]], spec: dict[str, Any]) -> str | None:
    """The words that may say which homes a count is about, when the check counts all of them."""
    for metric, known in _COUNTS.items():
        if not (counts := [c for c in clauses(spec) if c.get("metric") == metric]): continue
        found = [(text, x.start, x.end) for text, _ in told for x in limits_in(text, {"applies_to": "building", "any_of": counts}) if x.ours]
        found = found or [(text, *m.span()) for text, _ in told for m in _SO_MANY_HOMES.finditer(text)]  # the rule says 40, and the brief that 40 and 6 more make 46
        if words := next(filter(None, (some_homes(*at, known) for at in found or [(text, 0, 0) for text, _ in told])), None): return words
    if (_BY_HOME - {*_COUNTS, "bcc_share_pct"}) & {c.get("metric") for c in clauses(spec)}: return next(filter(None, (unplaced(text, THEIR_HOMES) for text, _ in told)), None)  # "every home for a BCC family must be within 100 ft of ..."
    return None


def _who_is_that(words: str, spec: dict[str, Any]) -> dict[str, Any]:
    things, covered = ("homes", "every home") if spec["applies_to"] == "building" else ("rooms", f"every {spec['applies_to']}")
    try: covered = in_words(tidy(spec["only"]), spec["applies_to"]) if "only" in spec else covered
    except ValueError: covered = "these rooms"
    return {"error": f"The saved data doesn't say which {things} “{words}” means, so the check was not used.",
            "hint": f"If “{words}” picks out some of the {things}, call ask_clarification(kind='cannot_check'). If the rule is about {covered}, send exactly the same check again.",
            "if_kept": f"The saved data can't tell which {things} “{words}” means. If you mean {covered}, leave those words out: [this]"}


def known_after_all(rule: str, reason: str, version_data: dict[str, Any] | None = None) -> str | None:
    """What to tell the AI when it says the data lacks a floor, building, kind of room, home size, bed or total that the data does have,
    or asks which side of a room is its width; None when it may be right."""
    text, scope = shorten(rule), "playroom" if re.search(r"\bplayrooms?\b", rule, re.I) else "bedroom"
    side = "The longer side is max_clear_side_ft." if _SIDE_NAMED["max_clear_side_ft"].search(text) and not _SIDE_NAMED["min_clear_side_ft"].search(text) else "A room's width is its shorter side: min_clear_side_ft." if _WIDTH.search(text) else None
    if side and limits_said(text) and _ROOM_ONLY.search(text) and re.search(r"\bwidth\b|\bshorter\b", reason, re.I) and not out_of_reach(text) and not unplaced(text):
        return f"{side} If that was all that was unclear, run the check. If something else is, call ask_clarification again."
    if _WHICH_RULE.search(reason) and limits_said(text): return "This text is all there is: there is no other rule. If it states a limit, run the check with that limit. If it doesn't, call ask_clarification again."
    if not _DENIES.search(reason): return None
    if not_saved(rule): return None  # "a queen bed and a desk"
    named = {m.fact for m in mentions(text)}
    if not (out_of_reach(text) or unplaced(text)):
        denied = " ".join(part for part in re.split(r"[.;,]\s|\b(?:but|only|just)\b", reason) if _DENIES.search(part))  # not "nightstands are not saved, only whether a queen bed fits"
        if re.search(BED, text, re.I) and re.search(BED, reason, re.I) and re.search(rf"{BED}|\bfit", denied, re.I) and not _OTHER_BEDS.search(text): return f"The saved data does have queen_fits and two_singles_fits, for every bedroom and for every playroom. {_IF_THAT_IS_ALL}"
        if as_rule(text)[1] is None and re.search(r"\b(?:count\w*|number\s+of|how\s+many|list)\b", reason, re.I): return f"run_check does answer this: with mode flag_if it lists the rooms that are so, and the code counts them. {_IF_THAT_IS_ALL}"
    if _HOME_TYPES.search(text) and re.search(r"\btypes?\b", reason, re.I) and not named & {"level", "building"} and not FOR_EACH.search(text):
        return f"The saved data does have unit_type_count, the number of different home types in the whole project. {_IF_THAT_IS_ALL}"
    if not named & {"level", "building", "home_bedrooms"} and not FOR_EACH.search(text) and not _HOME_TYPES.search(text) and re.search(r"\b(?:total\w*|whole|project|add|sum|number|count)\b", reason, re.I):
        homes = [(said, x) for said in sentences(rule) for x in limits_in(said, {"applies_to": "building"}) if x.kind == "homes"]
        if homes and not any(some_homes(said, x.start, x.end) for said, x in homes): return f"The saved data does have total_units, the number of homes in the whole project. {_IF_THAT_IS_ALL}"
        if _EVERY_HOME.search(text) and _REACHES_A_LIFT.search(text) and not unplaced(text, THEIR_HOMES) and (n := max(homes_in_all(version_data), default=0)): return f"The project has {n} homes in all, so for every home, homes_reaching_lift has to be {n}. {_IF_THAT_IS_ALL}"
    if not any(fact in named and re.search(words, reason, re.I) for fact, words in _FACT_NAMED.items()) or not re.search(r"\b(?:bed|play)?rooms?\b|@room\b", text, re.I): return None
    limit = next((check_of(said, at, scope) for said, at, _ in untested(rule, {"applies_to": scope})), None)
    if not limit or out_of_reach(text) or unplaced(text) or not (only := readings(rule, limit)[0][0]): return None
    return f"The saved data does give every room's building, level, kind and home size. With run_check, `only` picks these rooms: {json.dumps(only)}. {_IF_THAT_IS_ALL}"


def _another_total(text: str, rule: str, spec: dict[str, Any]) -> dict[str, Any] | None:
    """Set when the number saved for the whole project does not answer for the building, the floor or the homes that the rule names."""
    named = [(m.fact, m.test.get("value")) for m in named_by(rule, spec)]
    leaves = [(c["metric"], c.get("op")) for c in clauses(spec) if "metric" in c]
    one = {value for fact, value in named if fact == "building"}
    on_parcel = re.search(r"parcel\s+@building", text, re.I)  # "46 homes, counting Parcel D's 6" is still about the whole project
    if 0 < len(one) < len(BUILDINGS) and any(not metric.startswith(f"{(name := next(iter(one))).lower()}_") and (metric in _PER_BUILDING or not on_parcel) for metric, _ in leaves):
        return {"error": f"The saved number is for the whole project, not for Building{'s' if one - {name} else ''} {' and '.join(b for b in BUILDINGS if b in one)} alone.",
                "hint": f"Use a field that starts with {name.lower()}_, or ask_clarification(kind='cannot_check') if none measures this."}
    metrics = {metric for metric, _ in leaves}
    if any(m in _PER_BUILDING or m.startswith(("a1_", "d_")) for m in metrics) and re.search(r"\b(?:combined|together|sum\s+of|add(?:s|ed)?\s+up)\b", text, re.I):
        return {"error": "The saved data has this number for each building, and the code can't add the two together."}
    if metrics & _ONE_WAY and any(_TWO_WAYS.search(part) and (re.search(rf"\b(?:{HOMES}|doors?)\b", part, re.I) or "building" not in part.lower()) for part in re.split(r"\band\b|;", text)):
        return {"error": "The saved data follows one way out from each home, so it can't show two separate ones."}
    by_size = any(fact == "home_bedrooms" for fact, _ in named) and not metrics & {"bcc_2plus_br_units", "unit_type_count"}
    if metrics & _BY_HOME and (by_size or any(fact == "level" for fact, _ in named)):
        return {"error": "Homes are only counted for the whole project, not by floor or by number of bedrooms."}
    if metrics & _BY_HOME and FOR_EACH.search(text): return {"error": "Homes are only counted for the whole project, not for each floor or building."}
    reaches = ("<", "<=", "==") if spec.get("mode") == "flag_if" else (">", ">=", "==")
    if len(BUILDINGS) > 1 and any(metric == "max_height_ft" and op in reaches for metric, op in leaves) and not re.search(r"\b(?:tallest|highest|peak|max(?:imum)?)\b", text, re.I):
        return {"error": "The saved data has one height, the tallest building's, so it can't show that every building is that tall."}
    return None
