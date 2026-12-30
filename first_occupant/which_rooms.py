"""Which rooms a limit in a rule is about, read from the rule's own words without the AI (<=250 lines).

The rooms the AI's check covers are compared with this reading. Either one can be wrong, so when they differ the AI is asked to look again, not told.
"""
from __future__ import annotations

import json
import re
from itertools import combinations
from typing import Any, NamedTuple, Optional

from model_settings import SETTINGS

from .conditions import BUILDINGS, but_not, facts_of, holds, in_words, number_floors, tidy
from .limits import must_meet
from .mentions import FLOOR, HOMES, ROOM, Mention, mentions, shorten
from .stated import KIND, about, check_of, clauses, joined, limits_in, untested

Only = Optional[dict[str, Any]]  # the condition that picks the rooms; None: every room. Rhino 8 has Python 3.9, which stops at "dict[str, Any] | None" here
Chain = list[Mention]  # groups named in one breath, as in "micro bedrooms in Building D"
_BREAK = re.compile(r"[,;(]|\b(?:and|but|while|whereas|yet)\b", re.I)
_FROM_THE_START = re.compile(rf"\W*(?:(?:in|on|for|at|within|inside|{ROOM})\s+)*(?:(?:the|all|every|each|any)\s+)*$", re.I)  # "In Building D, bedrooms need ... and micro bedrooms ..."
_WHERE = re.compile(r"\W*(?:where|which|there|they|it|these|those|at|with|whose|who)\b|\s*[(:=-]?\s*$", re.I)  # "except in Building D, where 120 sf is enough"
_NEEDS = re.compile(r"\W*(?:needs?|may|can|must|should|ha(?:s|ve)|gets?|is|are|only|just)\b", re.I)
_THE_OTHERS = re.compile(rf"\bother(?!\s+than)\s+(?:[\w-]+\s+)?{ROOM}\b|\b(?:others|the\s+rest|remaining|(?:every(?:thing|where)|all)\s+else|elsewhere)\b", re.I)
_EVERY_ROOM = re.compile(r"(?:^|[.!?;]\s+|\b(?:every|each|all|any|no)\s+(?:of\s+the\s+)?)(?:bed|play)rooms?\s+(?:must|shall|should|needs?|ha(?:s|ve)|may|can|is|are|with|that|under|over|smaller|larger)\b", re.I)


# ---------- the rooms that go with them ----------
def _chains(text: str, scope: Any) -> list[Chain]:
    out: list[Chain] = []
    for m in mentions(text):
        if m.link: out[-1].append(m)
        else: out.append([m])
    out = [[m for m in chain if not (m.fact == "room" and scope == "playroom")] for chain in out]
    return [[chain[0]._replace(link=""), *chain[1:]] for chain in out if chain]


def _who(text: str, spec: dict[str, Any]) -> tuple[list[Chain], list[Chain], set[str]]:
    """The groups that go with this check's limit in one sentence: the ones it picks, the ones it leaves out, and the facts it names."""
    named, limits = _chains(text, spec.get("applies_to")), joined(text, limits_in(text, spec))
    if all(x.ours for x in limits) or not any(x.ours for x in limits): limits = []  # one limit, or none of the numbers is this check's
    picked, left_out, start, limit_first = [], [], [], bool(limits and named) and limits[0].start < named[0][0].start  # "130 sf in A1" rather than "A1 needs 130 sf"
    kinds, facts = {kind for x in limits if x.ours for kind in x.kind.split()}, set()
    for chain in named:
        at, end, how = chain[0].start, chain[-1].end, chain[0].how
        before, after = [x for x in limits if x.start < at], [x for x in limits if x.start >= end]
        gap = text[end:after[0].start] if after else ""
        own = bool(after) and how in ("not", "but") and not re.search(rf"\b{ROOM}\b|@", gap, re.I) and bool(_WHERE.match(gap) or before and _NEEDS.match(gap))
        if not limits: ours = True
        elif own and after[0].ours: ours, how = True, "only"
        elif own: ours = how == "not" and not kinds & {*after[0].kind.split()}  # "except in Building D, where 120 sf is enough": the same kind of limit is for `readings` to weigh
        elif len(limits) > 1 and not before and _FROM_THE_START.match(text[:at]) and re.match(rf"(?:\s+{ROOM}\b)?\s*[,:]", text[end:], re.I): start.append(chain); continue
        elif not before or not after: ours = (before[-1:] or after[:1])[0].ours
        else:
            cut, cut_after = bool(_BREAK.search(text[before[-1].end:at])), bool(_BREAK.search(gap)) and not re.match(rf"(?:\s+{ROOM}\b)?\s*[:=]", gap, re.I)
            ours = (before[-1] if (cut_after if cut != cut_after else limit_first or how == "not") else after[0]).ours
        if ours and how == "only" and after and after[0].ours and _THE_OTHERS.search(gap): how = "not"  # "micro bedrooms are a special case, and all the others need 130 sf"
        if ours: facts |= {m.fact for m in chain}; (picked if how == "only" else left_out if how in ("not", "but") else []).append(chain)
    for chain in start:  # it holds for the whole sentence, except where the sentence names another
        if chain[0].how != "only" or not facts & {m.fact for m in chain}: facts |= {m.fact for m in chain}; (picked if chain[0].how == "only" else left_out).append(chain)
    return picked, left_out, facts


def _condition(chain: Chain, text: str, other_way: bool) -> dict[str, Any]:
    """What a chain sets. "In Building D and on the top floor" may mean the rooms that are in both or in either one; `other_way` gives the less likely of the two."""
    terms: list[list[Chain]] = []
    for before, m in zip([None, *chain], chain):
        if m.link and terms[-1][-1][-1].fact == m.fact and not _apart(text, terms[-1], before, m): terms[-1][-1].append(m)  # "levels 3 and 4"
        elif m.link == "inside": terms[-1].append([m])
        else: terms.append([[m]])
    gaps = [text[a[-1][-1].end:b[0][0].start] for a, b in zip(terms, terms[1:])]
    facts = [m.fact for term in terms for fact in {m.fact: m for group in term for m in group}.values() for m in [fact]]
    both = bool(gaps) and len(set(facts)) == len(facts) and all(re.fullmatch(r"\s*(?:,|and\b|&|\s)+(?:in|on)\s+(?:the\s+)?", gap, re.I) for gap in gaps)
    whole = "all_of" if both and (chain[0].how == "only") != other_way else "any_of"
    return tidy({whole: [{"all_of": [{"any_of": [m.test for m in group]} for group in term]} for term in terms]})


def _apart(text: str, term: list[Chain], before: Mention, m: Mention) -> bool:
    """Whether a building stands on its own in "the top floor of Building A1 or in Building D", unlike "the top floor of A1 or D"."""
    if len(term) < 2: return False
    inside, beside = (re.findall(r"\b(?:in|on|of|at|for|within|inside)\b", gap, re.I) for gap in (text[term[-2][-1].end:term[-1][0].start], text[before.end:m.start]))
    return bool(beside) and beside[-1:] != inside[-1:]


def facts_in(only: Only) -> set[str]: return {c["metric"] for c in clauses(only or {}) if "metric" in c}


def _all(parts: list[Only]) -> Only: return tidy({"all_of": kept}) if (kept := [p for p in parts if p]) else None


def _meet(parts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Groups named by the same fact add up ("in A1, and so do the ones in D"); by different facts, they narrow each other."""
    out: list[dict[str, Any]] = []
    for part in parts:
        same = [p for p in out if facts_in(p) & facts_in(part)]
        out = [p for p in out if p not in same] + [{"any_of": [*same, part]} if same else part]
    return out


def _read(rule: str, spec: dict[str, Any], other_way: bool = False) -> tuple[list[Only], set[str]]:
    """The rooms this check's limit is about, the likeliest reading first, without looking at the rule's other limits."""
    picks, context, left_out, facts, everyone = [], [], [], set(), False
    told = about(rule, spec)
    the_others = any(stated and _THE_OTHERS.search(text) for text, stated in told)  # "Micro bedrooms are a special case. All the others need 130 sf."
    for text, stated in told:
        picked, out, named = _who(text, spec)
        chosen, others = _meet([_condition(c, text, other_way) for c in picked]), [but_not(_condition(c, text, other_way)) for c in out]
        facts |= named
        if stated and chosen: picks.append(_all([*chosen, *others])); continue
        if the_others and not stated and chosen: chosen, others = [], [but_not(_all(chosen)), *others]
        context += chosen; left_out += others
        everyone = everyone or stated and bool(re.search(r"\b(?:bed|play)?rooms?\b", text, re.I))
    context = [c for c in _meet(context) if not any(facts_in(c) & facts_in(p) for p in picks)]
    return [_all([base, *context, *left_out]) for base in ([{"any_of": picks}] if picks else []) + ([None] if everyone or not picks else [])], facts


class _Group(NamedTuple):
    kind: str
    only: Only
    let_off: bool


def readings(rule: str, spec: dict[str, Any]) -> tuple[list[Only], set[str]]:
    """Every fair reading of which rooms this check is about, the likeliest first, and the facts that the rule's words settle."""
    (found, facts), (more, _) = _read(rule, spec), _read(rule, spec, other_way=True)
    found += [r for r in more if r not in found]
    others = [_Group(limit.kind, _read(rule, check_of(text, limit, spec["applies_to"]))[0][0], off) for text, limit, off in untested(rule, spec)]
    kinds, alone = ({KIND.get(c.get("metric")) for c in tests} for tests in (clauses(spec), must_meet(spec) or []))
    general = {g.kind for g in others if not g.only}
    rest = any(stated and _THE_OTHERS.search(text) for text, stated in about(rule, spec))
    groups = [g for g in others if g.only and g.only not in found]
    may = [g.only for g in groups if g.kind in alone]  # "130 sf; micro bedrooms may be 80 sf": with or without them, since limits.apart separates the two
    must = [g.only for g in groups if g.only not in may and (g.kind in kinds or rest or g.let_off and g.kind not in general)]  # "a queen; micro bedrooms need only fit two singles"
    out = [_all([r, *map(but_not, must), *map(but_not, some)]) for r in found for n in range(len(may) + 1) for some in combinations(may, n)]
    return out, facts.union(*map(facts_in, may + must))


# ---------- compared with the check ----------
def other_rooms(rule: str, spec: dict[str, Any], version_data: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """What to ask the AI when its check covers other rooms than the rule's words seem to name; None when it covers the same ones."""
    scope = spec["applies_to"]
    if isinstance(spec.get("all_of"), list) and len(spec["all_of"]) > 1:
        each = [other_rooms(rule, {**spec, "all_of": [c]}, version_data) for c in spec["all_of"]]
        if not any(each) or all(said == each[0] for said in each): return each[0]
        if guess := next((said for said in each if said and "if_kept" not in said), None): return guess
        return {"error": "The limits in the AI's check may be about different rooms, so it was not used.", "if_kept": "I can't tell whether these limits are about the same rooms. If they are: [this] If not, write a rule for each group of rooms.",
                "hint": "With this check, every limit covers the same rooms. A second reading of the rule's words says the limits are about different rooms. Read the rule again and decide. "
                        "If your check is right, send exactly the same one again. If not, send one run_check for each group of rooms, each with its own `only`."}
    try: only = tidy(spec["only"]) if "only" in spec else None
    except ValueError: return None  # run_check says what is wrong with it
    (fair, named), text = readings(rule, spec), " ".join(s for s, _ in about(rule, spec))
    world = _world(scope, [only, *fair], version_data)
    def rooms(*conditions: Only) -> set[int]: return {i for i, r in enumerate(world) if all(holds(number_floors(c, world), r) for c in conditions if c)}
    covered, a = rooms(only), in_words(only, scope) if only else f"every {scope}"
    if any(covered == rooms(r) for r in fair): return None  # however it is put: "the top floor of A1 or of D" for "each building's top floor"
    if len(covered) < len(world) and facts_in(only) - {m.fact for m in mentions(shorten(rule))}:
        return {"error": f"The rule's own words don't say {a}, so that was a guess.",
                "hint": "If those words only name a study, drawing or schedule, the rule covers them all: run it again without `only`. If they pick out rooms you can't tell for certain, ask which ones with ask_clarification."}
    everyone = _EVERY_ROOM.search(text) and not re.search(rf"\b(?:{HOMES}|buildings?|{FLOOR})\b", text, re.I)  # "Every bedroom must ...", and no words that could single some out
    extra = [] if everyone else [c for c in (only or {}).get("all_of", [only] if only else []) if not facts_in(c) & named]  # named in the rule, but not beside this limit
    if any(covered == rooms(r, *extra) for r in fair) or not rooms(fair[0]): return None
    b = in_words(fair[0], scope) if fair[0] else f"every {scope}"
    return {"error": f"The AI's check covered {a}, but the rule may be about {b}, so the check was not used.", "if_kept": f"I can't tell which {scope}s this rule is about. [this] [other] Which did you mean?",
            "other": {**{k: v for k, v in spec.items() if k != "only"}, **({"only": fair[0]} if fair[0] else {})},
            "hint": f"With this check, the rule covers {a}. A second reading of the rule's words says {b}. Read the rule again and decide. If your check is right, send exactly the same one again. "
                    f"If not, {f'use `only`: {json.dumps(fair[0])}' if fair[0] else 'leave out `only`'}."}


def _world(scope: str, conditions: list[Only], version_data: dict[str, Any] | None) -> list[dict[str, Any]]:
    """One room of every sort that these conditions could tell apart. A kind of room that this version never has in homes of some size is left out: "micro bedrooms in three-bedroom homes" are all of them."""
    has = {(r["home_bedrooms"], r["room"]) for r in map(facts_of, version_data["rooms"])} if version_data and SETTINGS.is_p3 else set()
    sizes, homes = ({c["value"] for only in conditions for c in clauses(only or {}) if c.get("metric") == fact} for fact in ("home_bedrooms", "home"))
    places = [(b, level, "-") for b in BUILDINGS for level in [int(f) for f in SETTINGS.get("floors", {})] or range(1, 10)] + [(h.split("-")[0], int(h.split("-")[1][1:]), h) for h in homes]
    kinds = ("PLAYROOM",) if scope == "playroom" else ("BED", "BED2", "MICRO BEDROOM")
    return [{"building": b, "level": level, "home": home, "home_bedrooms": n, "room": r} for b, level, home in places for n in {1, 2, 3} | sizes for r in kinds if (n, r) in has or n not in dict(has)]


def named_by(rule: str, spec: dict[str, Any]) -> list[Mention]:
    """The groups this check's limit picks, for a check of the whole project."""
    return [m for text, _ in about(rule, spec) for chain in _who(text, spec)[0] for m in chain]
