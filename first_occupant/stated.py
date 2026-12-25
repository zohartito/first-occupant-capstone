"""The limits a rule states and where: which sentences a check answers, and which numbers and beds in them it tests (<=250 lines)."""
from __future__ import annotations

import math
import re
from typing import Any, Callable, Iterator, NamedTuple

from .comparisons import BED, NAMES_IT
from .mentions import EXEMPT, HOMES, INCHES, ROOM, UNIT, plain, shorten
from .units import amounts

_NUMBER = re.compile(rf"(?<![\w@.,-])(?<!@level )(?<!@home_bedrooms )(?P<number>\d[\d,]*(?:\.\d+)?)(?!\d|-(?!{UNIT}))|{BED}", re.I)
_KINDS = {"area": r"-?\s*(?:sf|sq|m2|m²)", "length": r"-?\s*(?:ft|feet|foot|m\b|cm|mm|" + INCHES + r"|inch|['’′\"″])", "share": r"\s*(?:%|percent)"}
KIND = {"clear_sf": "area", "free_sf": "area", "nominal_sf": "area", "min_clear_side_ft": "length", "max_clear_side_ft": "length", "queen_fits": "queen_fits", "two_singles_fits": "two_singles_fits"}
_METRIC = {kind: metric for metric, kind in reversed(KIND.items())}  # one check of each kind, to read who another limit is about
_NO_UNIT = re.compile(r"\s*(?:$|[.,;)]|(?:in|on|for|at)\b)", re.I)  # "130 sf in Building A1 and 120 in Building D"
_AT_MOST = re.compile(r"\b(?:at\s+most|up\s+to|no\s+(?:more|bigger|larger|over|wider|longer)(?:\s+than)?|max(?:imum)?(?:\s+of)?|under|below|over|above|exceed(?:ing)?|(?:less|more|smaller|larger)\s+than)\s+$", re.I)
_REQUIRES = re.compile(rf"\b(?:must|shall|should|needs?|ha(?:s|ve)\s+to|at\s+(?:least|most)|no\s+(?:more|less|fewer|bigger|smaller)|minimum|maximum|may|fits?)\b|\d{UNIT}", re.I)
_OF_THE_ONE_BEFORE = re.compile(r"\W*(?:they|these|those|it|them|both|each\s+(?:one|of\s+(?:them|these|those)))\b", re.I)  # "Micro bedrooms are small. They need 110 sf."
_LETS_OFF = re.compile(r"\b(?:needs?\s+only|only\s+(?:needs?|ha(?:s|ve))|may|can(?!['’]t)|(?:is|are|be|do)\s+enough|enough\s*[.,;]|allowed|permitted|fine|ok(?:ay)?|acceptable|instead|suffic\w+|just)|^[^\d@.;]*,\s*or\b", re.I)  # "a queen, or two singles if it's a micro bedroom"


# ---------- the part of the rule a check answers ----------
def well_formed(spec: Any) -> bool:
    """Whether the AI's check has the shape that the rest of the code walks through: every group a list of checks, each with a limit in it."""
    return (isinstance(spec, dict) and all(isinstance(spec.get(field, ""), str) for field in ("metric", "op", "applies_to"))
            and all(isinstance(spec[group], list) and all(well_formed(t) and ("metric" in t or t.get("all_of") or t.get("any_of")) for t in spec[group]) for group in ("all_of", "any_of") if spec.get(group)))


def clauses(spec: dict[str, Any]) -> Iterator[dict[str, Any]]:
    yield spec
    for group in ("all_of", "any_of"):
        for clause in spec[group] if isinstance(spec.get(group), list) else ():
            if isinstance(clause, dict): yield from clauses(clause)


def _tested_by(spec: dict[str, Any]) -> Callable[[re.Match[str]], bool]:
    """Tells whether a number or a bed in the rule is a limit this check tests."""
    values = {float(c["value"]) for c in clauses(spec) if type(c.get("value")) in (int, float)}
    fields = {c.get("metric") for c in clauses(spec)}
    return lambda m: any(math.isclose(a, v, rel_tol=2e-4, abs_tol=1e-6) for a in amounts(m.string, m.start()) for v in values) if m["number"] else _bed(m) in fields


def _bed(m: re.Match[str]) -> str: return "queen_fits" if m["queen"] else "two_singles_fits"


def sentences(rule: str) -> list[str]:
    rule = re.sub(r"\b(bldgs?|e\.g|i\.e|approx|incl)\.", r"\1", rule, flags=re.I)  # "Bldg. D" is not the end of a sentence
    return [shorten(s) for s in re.split(r"(?<=;)\s+|\n+|(?<=[.!?])\s+(?=[^a-z0-9])", rule)]


def about(rule: str, spec: dict[str, Any]) -> list[tuple[str, bool]]:
    """The sentences this check answers, and whether each states its limit. The others require nothing themselves: they say who is meant, or let someone off."""
    said, mine, scope = sentences(rule), _tested_by(spec), str(spec.get("applies_to"))[:4]
    stated = [any(mine(m) for m in _NUMBER.finditer(s)) for s in said]
    if not any(stated): stated = [scope in s.lower() or "@room" in s for s in said]
    if not any(stated): stated = [True] * len(said)
    return [(s, own) for i, (s, own) in enumerate(zip(said, stated))
            if own or not _REQUIRES.search(EXEMPT.sub(" ", s)) or i + 1 < len(said) and stated[i + 1] and _OF_THE_ONE_BEFORE.match(said[i + 1])]


def states_limit(rule: str, spec: dict[str, Any]) -> bool:
    mine = _tested_by(spec)
    return any(mine(m) for m in _NUMBER.finditer(shorten(rule)))


# ---------- the limits in a sentence ----------
class Limit(NamedTuple):
    start: int
    end: int
    kind: str  # area, length, share, homes, a bed's field, or "" for a number this check tests without a unit
    at_most: bool
    ours: bool


def limits_in(text: str, spec: dict[str, Any]) -> list[Limit]:
    mine, out = _tested_by(spec), []
    kinds = {**_KINDS, "homes": rf"\s+{HOMES}\b"} if spec.get("applies_to") == "building" else _KINDS  # "8 homes with two or more bedrooms, and 20 percent of all homes"
    for m in _NUMBER.finditer(text):
        kind = _bed(m) if not m["number"] else next((k for k, unit in kinds.items() if re.match(unit, text[m.end():], re.I)), "")
        if kind or mine(m) or out and out[-1].kind and _NO_UNIT.match(text, m.end()): out.append(Limit(m.start(), m.end(), kind or (out[-1].kind if out else ""), bool(_AT_MOST.search(text[:m.start()])), mine(m)))
    return out


def joined(text: str, limits: list[Limit]) -> list[Limit]:
    """Limits said together are about the same rooms: "Building A1 needs 130 sf and a side of 10 ft". Two of one kind are not, unless they make a range."""
    out: list[Limit] = []
    for limit in limits:
        last = out[-1] if out else None
        if last and not re.search(rf"\b{ROOM}\b|@|[;.]|\b(?:but|while|whereas)\b|,\s*or\b", text[last.end:limit.start], re.I) and (limit.kind not in last.kind.split() or limit.at_most != last.at_most):
            out[-1] = Limit(last.start, limit.end, f"{last.kind} {limit.kind}", limit.at_most, last.ours or limit.ours)
        else: out.append(limit)
    return out


def untested(rule: str, spec: dict[str, Any]) -> Iterator[tuple[str, Limit, bool]]:
    """The rule's limits for single rooms that this check doesn't test, each with its sentence and whether it lets rooms off: "may be 80 sf", "need only fit two singles"."""
    for text in sentences(rule):
        limits = limits_in(text, spec)
        for i, limit in enumerate(limits):
            near = text[limits[i - 1].end if i else 0:limits[i + 1].start if i + 1 < len(limits) else None]
            if not limit.ours and limit.kind in _METRIC: yield text, limit, bool(_LETS_OFF.search(near))


def check_of(text: str, limit: Limit, scope: str) -> dict[str, Any]:
    """A check that tests this limit, whichever way it points."""
    return {"applies_to": scope, "metric": _METRIC[limit.kind], "op": ">=", "value": amounts(text, limit.start)[0] if limit.kind in ("area", "length") else True}


def let_off(rule: str, specs: list[dict[str, Any]]) -> str | None:
    """A looser limit for some rooms that none of these checks tests, in the rule's words: "80 sf"."""
    return next((plain(text[at.start:at.end] + NAMES_IT.match(text, at.end)[0]) for text, at, off in untested(rule, {"all_of": specs}) if off), None)
