"""What a rule asks for that none of the AI's checks tested, read from its own words without the AI (<=250 lines)."""
from __future__ import annotations

import math
import re
from typing import Any

from .comparisons import BEDS, COMPARED, NAMES_IT, NUMBER, groups, limits_said
from .conditions import narrow
from .mentions import plain, shorten
from .stated import clauses, let_off, states_limit
from .units import amounts

_STATED = re.compile(rf"{COMPARED}|\b(?:exactly|precisely)\s+(?P<exact>{NUMBER})", re.I)
_QUOTED = re.compile(r"“[^”]*”|\"(?=[A-Za-z])[^\"]*\"")  # words the rule only repeats, such as an instruction planted in a schedule
_ABOUT_A_CHOICE = re.compile(r"\s+(?:(?:of\s+)?(?:(?:the|these|those|its|\d+|other)\s+)*(?:dimensions?|sides?|directions?|conditions?|tests?|limits?|requirements?|options?|layouts?|criteri(?:a|on)|following|these|those|them|measurements?|things?)\b"
                             r"|(?:must|has\s+to|is|holds?)\b|of\s+the\s+\d+\W|of\s*:)", re.I)  # "at least one of these two dimensions" counts tests, not the design
_ABOUT_BEDS = re.compile(r"\s*(?:[\w-]+\s+){0,2}(?:queen|singles?|twins?|beds?|aisles?|clearances?)\b", re.I)
_ANY_ROOM = re.compile(r"(?:\b(?:every|each|all|any|no|an?|the|these|those)\s+(?:of\s+the\s+)?|(?:^|[.;:!?,]\s*|\b(?:flag|reject|otherwise|if|when|that|in)\s+))(?P<said>rooms?)\b(?!\s+(?:for|schedules?|numbers?|names?|types?|layouts?|areas?)\b)|\b(?P<said2>(?:any|every)thing)\b", re.I)
_ONE_KIND = re.compile(r"\b(?:bed|play|bd)\s?rooms?\b|\bbdrms?\b|\bbrs?\b|@room\b", re.I)


def unchecked(rule: str, specs: list[dict[str, Any]], context: str | None = None, version_data: dict[str, Any] | None = None) -> str | None:
    """What the rule says and none of these checks covers, as a sentence; None when nothing is left out."""
    if words := _limit(rule, specs, context): return f"The rule also says “{words}”."
    others = {"bedroom", "playroom"} - {spec.get("applies_to") for spec in specs}
    text = _said(rule)
    if len(others) == 1 and not _ONE_KIND.search(text) and (any_room := _ANY_ROOM.search(text)) and _exist(other := others.pop(), specs, version_data):  # "every room must be ..."
        return f"The rule says “{any_room['said'] or any_room['said2']}”, so it covers the {other}s too."
    return None


def its_own_number(rule: str, spec: dict[str, Any]) -> str | None:
    """The limit in the rule's words, when this check tests a number that the rule doesn't have in its place: 130, for "at least 120 sf"."""
    made_up = [c for c in clauses(spec) if type(c.get("value")) in (int, float) and not states_limit(rule, {"metric": c["metric"], "value": c["value"]})]
    return _limit(rule, [spec], None) if made_up else None


def _said(rule: str) -> str: return _QUOTED.sub(lambda m: " " * len(m[0]), shorten(rule))


def _limit(rule: str, specs: list[dict[str, Any]], context: str | None) -> str | None:
    """The words of the first limit in the rule that none of these checks tests."""
    text = _said(rule)
    tested = [t for spec in specs for _, tests in [*groups(spec), ("", [spec])] for t in tests if "metric" in t]
    used, beds = [t["value"] for t in tested if type(t.get("value")) in (int, float)], any(t["metric"] in BEDS for t in tested)
    numbers = [float(n.replace(",", "")) for n in re.findall(r"(?<![\w.,-])\d[\d,]*(?:\.\d+)?", f"{text} {shorten(context or '')}")]
    def met(said: list[float]) -> bool: return any(math.isclose(a, v, rel_tol=2e-4, abs_tol=1e-6) for a in said for v in used)
    for m in _STATED.finditer(text):
        said = amounts(text, m.start(next(g for g in ("number", "earlier", "exact") if m[g])))
        if _ABOUT_A_CHOICE.match(text, m.end()) or beds and _ABOUT_BEDS.match(text, m.end()) or met(said): continue
        if any(math.isclose(said[0] + n, v) for n in numbers if n != said[0] for v in used): continue  # "at least 40", and 6 more elsewhere, is 46
        start = m.start() - len(re.search(r"(?:\b(?:no|not)\s+)?$", text[:m.start()])[0])
        return plain(text[start:m.end()] + NAMES_IT.match(text, m.end())[0])
    for limit in limits_said(text):  # "... and fit a queen", "... and 9 ft on the short side"
        if limit.words and limit.more_passes is not None and limit.bed not in {t["metric"] for t in tested} and not met(limit.amounts): return limit.words
    return let_off(text, specs)  # "... micro bedrooms may be 80 sf"


def _exist(scope: str, specs: list[dict[str, Any]], version_data: dict[str, Any] | None) -> bool:
    """Whether the rooms these checks pick out include any of this kind: two-bedroom homes have no playroom."""
    rooms = [r for r in version_data["rooms"] if r["type"] == scope] if version_data else []
    for spec in specs:
        try:
            if not version_data or narrow({**spec, "applies_to": scope}, rooms, version_data)[1]: return True
        except ValueError: continue
    return False
