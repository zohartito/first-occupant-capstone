"""What a rule asks for that none of the AI's checks tested, read from its own words without the AI (<=250 lines)."""
from __future__ import annotations

import math
import re
from typing import Any

from .comparisons import BEDS, COMPARED, LIMIT, NAMES_IT, NUMBER, limits_said
from .conditions import SIZES, groups, in_words, narrow, tidy
from .limits import bare
from .mentions import HOMES, NAMED, plain, shorten
from .misreadings import as_tests
from .stated import KIND, check_of, clauses, let_off, states_limit, untested
from .tools import BUILDING_METRICS
from .units import amounts
from .unplaced import strangers
from .which_rooms import readings
from .wording import clause

_STATED = re.compile(rf"{COMPARED}|\b(?:exactly|precisely)\s+(?P<exact>{NUMBER})", re.I)
_SHARE = re.compile(rf"(?<![\w.,-])(\d+)\s+(?:{HOMES}\s+(?=out\s+of\b|among\s+the\b))?(?:in|among|(?:out\s+)?of)\s+(?:(?:every|the|our|all|these|those|[a-z]+['’]s)\s+)*([1-9]\d*)\b", re.I)  # "at least 1 in 5 homes" is 20%
_SIDES = re.compile(r"\d\s*(?:ft\b|feet\b|foot\b|['’′])?\s*(?:x|×|by)\s*\d", re.I)  # "10 by 10 feet"
_QUOTED = re.compile(r"“[^”]*”|\"(?=[A-Za-z])[^\"]*\"")  # words the rule only repeats, such as an instruction planted in a schedule
_ABOUT_A_CHOICE = re.compile(r"\s+(?:(?:of\s+)?(?:(?:the|these|those|its|\d+|other)\s+)*(?:dimensions?|sides?|directions?|conditions?|tests?|limits?|requirements?|options?|layouts?|criteri(?:a|on)|following|these|those|them|measurements?|things?)\b"
                             r"|(?:must|has\s+to|is|holds?)\b|of\s+the\s+\d+\W|of\s*:)", re.I)  # "at least one of these two dimensions" counts tests, not the design
_ABOUT_BEDS = re.compile(r"\s*(?:[\w-]+\s+){0,2}(?:queen|singles?|twins?|beds?|aisles?|clearances?)\b", re.I)
ANY_ROOM = re.compile(r"(?:\b(?:every|each|all|any|no|an?|the|these|those)\s+(?:of\s+the\s+)?|(?:^|[.;:!?,]\s*|\b(?:flag|reject|otherwise|if|when|that|in)\s+))(?P<said>rooms?)\b(?!\s+(?:for|schedules?|numbers?|names?|types?|layouts?|areas?)\b)|\b(?P<said2>(?:any|every)thing)\b", re.I)
_ONE_KIND = re.compile(r"\b(?:bed|play|bd)\s?rooms?\b|\bbdrms?\b|\bbrs?\b|@room\b", re.I)


_FILLER = r"(?!(?:from|of|to|in|on|by|for|is|are|be|the|not|no|that|which|when|where|than|counting|excluding|under|over|behind|beside|near|and|or|with|without|all|must|shall|should)\b)[\w-]+"
_THING = (r"(?:windows?|skylights?|day\s?light|sun\s?light|natural\s+light|direct\s+sun|balcon(?:y|ies)|terraces?|patios?|(?:roof\s+)?decks?|porch(?:es)?|gardens?|courtyards?|yards?|closets?|wardrobes?|(?:bath|wash|rest|shower|store|storage)\s?rooms?|toilets?|showers?|sinks?"
          r"|kitchens?|kitchenettes?|pantr(?:y|ies)|ceilings?|locks?|(?:floor\s+)?drains?|sprinklers?|alarms?|detectors?|air\s+conditioning|heating|ventilation|insulation|storage|parking|garages?|lobb(?:y|ies)|gyms?|pools?|playgrounds?|cameras?|ramps?|handrails?|grab\s+bars?|views?)")
_ALSO_ASKED = re.compile(rf"(?:\b(?:and|with|plus|ha(?:s|ve)|having|includ(?:e|es|ing)|gets?|needs?|provid(?:e|es|ing)|contains?|without(?:\s+(?:steps|stairs)\s+(?:or|and))?(?=\s+(?:an?|ramps?)\b)|lacks?|lacking)\s+|[,&+]\s*)(?:all\s+)?(?:(?:must|shall|should)\s+)?(?:ha(?:s|ve)\s+)?(?P<thing>(?:{_FILLER}\s+){{0,3}}{_THING})\b"
                         r"(?!\s*(?:doors?\b|(?:(?:is|are)\s+)?(?:not\s+|n[’']t\s+)?(?:includ|count|exclud|deduct|subtract|ignor|open|closed)|(?:must|shall|should|needs?|ha(?:s|ve)\s+to)\b))", re.I)  # not "bedrooms with a window must ...", which says which ones
_ONLY_SAYS_WHY = re.compile(r"\b(?:enough|room\s+for|space\s+for|fits?|so|for|to|count\w*|exclu\w*|excl|includ(?:es|ing)|minus|besides|except|apart|from|between|after|beside|near|next|facing|measured|not)\b[^.;:]*$", re.I)  # "enough for a bed and a closet"


_ASKS = re.compile(r"\b(?:must|shall|should|needs?(?:\s+to)?|ha(?:s|ve)\s+to|ought\s+to)\b", re.I)
_BESIDE = re.compile(r"\s*(?:\b(?:and|but|plus|with)\b|[,&+])\s*(?:(?:and|but|plus|also|both)\s+)*", re.I)
_ON_ITS_OWN = re.compile(r"^(?:for|(?:in\s+order\s+)?to|else|according|based|(?:in\s+(?:line|keeping|accordance)|consistent|together|along)$)\b|\b(?:so|because|since|enough|as|per|like|which|who|that|where|when|if|unless|except|than|no|not|\w+n['’]t|never|nothing|none|nobody|without|we|i|you|they|it|this|these|there|please|thanks?|measured|counted|counting|including|excluding|exclusive|excl|net|half|quarter|eighth|inside|between|from|see|ignore|skip|flag|reject|check|otherwise|then|while|whereas|yet)\b|[?:]", re.I)  # a reason, a remark or a sentence of its own
_LOOSELY = re.compile(r"\b(?:approximately|approx|roughly|circa|give\s+or\s+take(?!\s+\d)|(?<!\bno\s)more\s+or\s+less(?!\s+than)|(?:about|around)(?=\s+\d))\b", re.I)  # a room just under the limit may be fine then
_WHAT_FOR = re.compile(r"(?<!\bspace)(?<!\broom)(?<!\bplace)\s+for\s+", re.I)  # "its aisle for overnight guests", but not "space for a desk"
_ITS_REASON = re.compile(r"\b(?:so|because|since|enough|which|that|where|if|unless|except|exclu\w+|excl|includ(?:es|ing)|minus|besides|net\s+of|count(?:s|ed|ing)?|measured|apart\s+from)\b", re.I)
_NO_FIELD = re.compile(r"[$€£]\s?\d|^(?:be\s+)?square$|^(?:be|meet|satisfy|follow|pass|comply|conform)\b[^.:\d]*\b(?:codes?|law|ordinance|regulations?)$", re.I)


def not_saved(rule: str) -> str | None:
    """Something the rule asks for beside its limits that the saved data has no field for: "120 sf and a window", "a queen bed and a desk", "quiet and at least 120 sf"."""
    text = _said(rule)
    if loosely := _LOOSELY.search(text): return plain(loosely[0])
    for m in _ALSO_ASKED.finditer(text):
        if not _ONLY_SAYS_WHY.search(re.split(r"[.;:]\s", text[:m.start("thing")])[-1]): return plain(m["thing"])
    for sentence in re.split(r"(?<=[.!?;])\s+", re.sub(r"[(\[][^)\]]*[)\]]", " ", text)):
        if not (asks := _ASKS.search(sentence)) or strangers(sentence[:asks.start()]): continue  # "the city must approve it"
        for i, part in enumerate(parts := _BESIDE.split(sentence[asks.end():].rstrip(" .!;"))):
            if _ITS_REASON.search(part) and any(LIMIT.search(p) for p in parts[:i]): break  # what follows belongs to it: "so that a bed and a desk fit"
            if _NO_FIELD.search(part): return plain(part)
            if not (_ON_ITS_OWN.search(part) or LIMIT.search(part) or len(part.split()) > 5) and (words := strangers(_WHAT_FOR.split(part)[0])):
                goes_on = re.fullmatch(r"an?\s+\S+", words) and parts[i + 1:] and not re.match(r"(?:an?|the|its|at|\d)\b", parts[i + 1])
                return plain(f"{words} and {parts[i + 1]}" if goes_on else words)  # "a safe and direct route"
    return None


def unchecked(rule: str, specs: list[dict[str, Any]], context: str | None = None, version_data: dict[str, Any] | None = None) -> str | None:
    """What the rule says and none of these checks covers, as a sentence; None when nothing is left out."""
    sent, specs = specs, [*map(as_tests, specs)]
    if words := _for_others(rule, specs): return f"The rule also says {words}."
    if words := _limit(rule, specs, context, version_data): return f"The rule also says “{words}”."
    for limit in limits_said(shorten(rule)):  # "every bedroom must be 10 ft wide, and those over 140 sf must also fit a queen"
        where = [spec for spec in sent if spec.get("applies_to") != "building" and any("metric" in c and limit.is_about(c) for c in clauses(spec))]
        if limit.some is False and limit.role == "asks" and where and all(any(p.get("metric") in SIZES for p in clauses(spec.get("only") or {})) for spec in where):
            return f"The rule asks for {limit.words or f'{limit.amounts[0]:g}'} in every {where[0]['applies_to']}, and that was only checked in some."
    others = {"bedroom", "playroom"} - {spec.get("applies_to") for spec in specs}
    text = _said(rule)
    if len(others) == 1 and not _ONE_KIND.search(text) and (any_room := ANY_ROOM.search(text)) and _exist(other := others.pop(), specs, version_data):  # "every room must be ..."
        return f"The rule says “{any_room['said'] or any_room['said2']}”, so it covers the {other}s too."
    return f"The rule also says “{words}”." if (words := not_saved(rule)) else None


_OTHER_NUMBERS = re.compile(r"(?<!@level )\b(?:(?:thir|four|fif|six|seven|eigh|nine)teen|(?:twen|thir|for|fif|six|seven|eigh|nine)ty|hundreds?|thousands?|dozens?|half|halves|thirds?|quarters?|fourths?|fifths?|sixths?|eighths?|tenths?|twice|doubled?\s+the|tripled?\s+the|pairs?|couples?|majority|most\s+of)\b", re.I)
_BED_SAID = re.compile(r"\b(?:beds?|queens?|kings?|twins?|singles?|doubles?|bunks?|mattress(?:es)?|sleeps?|sleeping|furnish\w*)\b", re.I)
_WAY_OUT_SAID = re.compile(r"\b(?:streets?|sidewalk|egress|exits?|ways?|out(?:side|doors)?|routes?|paths?|escape|evacuat\w*|leave|reach\w*|access\w*|connect\w*|walk\w*)\b", re.I)
_ONE_SAID = re.compile(r"\b(?:must|shall|should|needs?|requires?|ha(?:s|ve)|includ\w+|provid\w+|contains?|gets?|without|no|(?:is|are)\s+there|do(?:es)?)\b", re.I)  # "every building must have its own elevator"
_WANTS_TO_KNOW = re.compile(r"^\W*(?:what|which|who|whose|where|when|why|how)\b", re.I)
_WHOLE_PROJECT = re.compile(r"\b(?:every(?:one|body)?|each|all|any(?:one|body)?|no|none|nobody|entire|whole)\b", re.I)


def another_number(rule: str, spec: dict[str, Any], context: str | None = None, version_data: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """What to say when this check tests a number that isn't the rule's. When the rule states a limit, no other number will do; when it states none, only the reader can say which one is meant."""
    rounded = any(type(c.get("value")) in (int, float) and "metric" in c and not states_limit(rule, {"metric": c["metric"], "value": c["value"]}) for c in clauses(spec))
    extra = _made_up(rule, spec, context, version_data)
    if (rounded or any(type(e["value"]) in (int, float) for e in extra)) and (words := _limit(rule, [spec], context, version_data)):  # 130, for "at least 120 sf"
        if _SIDES.search(words) and any(BUILDING_METRICS.get(c.get("metric")) == "ft2" for c in clauses(spec)):  # 8 by 13 ft is more than 100 sf, and not 10 by 10
            return {"error": f"The rule says “{words}”. The saved data has only the area of this room, so it can't check its sides."}
        return {"error": f"The rule says “{words}”, but the AI's check tested another number, so it was not used.", "hint": f"The rule says “{words}”, and your check tests another number. Run it again with the number from the rule."}
    if not extra: return None
    scope = spec.get("applies_to")
    if stated := _without(spec, extra):
        return {"error": "The AI's check also tested a limit that the rule doesn't state, so the check was not used.",
                "hint": f"The rule doesn't state this limit: {' and '.join(map(clause, extra))}. Run the check again without it, or, if the rule does ask for it, send exactly the same check again.",
                "if_kept": f"The AI also looked at something I can't find in the rule: whether {' and whether '.join(map(clause, extra))}. Going by the rule's own words: [other] If you want the other limit too, add it to the rule.", "other": stated, "extra": extra}
    like = "The trash room must have at least 100 square feet" if scope == "building" else f"Every {scope} must have at least {130 if scope == 'bedroom' else 80} square feet"
    if re.search(r"\d", NAMED.sub("", _said(rule))) and not re.search(r"\b(?:the|this|that)\s+1\b", _said(rule)):  # not "bigger than the one in D"
        return {"error": "The rule doesn't state the limit that the AI's check tested, so the check was not used.", "hint": f"The rule doesn't state this limit: {' and '.join(map(clause, extra))}. Never choose one yourself. Run the check with the limit that the rule states, or call ask_clarification(kind='clarification') and ask which one is meant.",
                "if_kept": f"The AI looked at whether {' and whether '.join(map(clause, extra))}, and I can't find that limit in the rule. Say it in other words, for example “{like}.”"}
    return {"error": "The rule doesn't state the limit that the AI's check tested, so the check was not used.",
            "hint": "The rule doesn't state that limit. Never choose one yourself. If the rule does state a limit, run the check with it. If it doesn't, call ask_clarification(kind='clarification') and ask which limit is meant.",
            "if_kept": f"I only check limits, and this doesn't state one. Say what has to be true, for example “{like}.”"}


_EXACT = re.compile(rf"\b(?:exactly|precisely)\s+(?P<said>{NUMBER})(?![\d,.]*\d)(?![^.;,\d]{{0,15}}\s+or\s+(?:more|larger|bigger|less|fewer|smaller)\b)", re.I)


def not_exact(rule: str, spec: dict[str, Any]) -> dict[str, Any] | None:
    """What to say when the rule says "exactly 46 homes" and the check also lets more, or fewer, pass."""
    for m in _EXACT.finditer(text := _said(rule)):
        said = amounts(text, m.start("said"))
        tests = [c for c in clauses(spec) if type(c.get("value")) in (int, float) and any(math.isclose(a, c["value"], rel_tol=2e-4, abs_tol=1e-6) for a in said)]
        if len({c.get("op", " ")[0] for c in tests}) != 1 or tests[0]["op"][0] not in "<>": continue  # ">= 46" and "<= 46" together say it too
        words = plain(text[m.start():m.end()] + NAMES_IT.match(text, m.end())[0])
        def exactly(test: dict[str, Any]) -> dict[str, Any]:
            return {k: [exactly(c) for c in v] if k in ("all_of", "any_of") else v for k, v in test.items()} | ({"op": "=="} if test in tests else {})
        return {"error": f"The rule says “{words}”, but the AI's check only tested one side of that, so it was not used.",
                "hint": f"The rule says “{words}”, and your check lets {'more' if tests[0]['op'][0] == '>' else 'less'} than that pass. Run it again with == and that number. If the rule does allow it, send exactly the same check again.",
                "if_kept": f"I can't tell whether “{words}” is meant to the number. The way the AI read it: [this]" + ("" if spec.get("mode") == "flag_if" else " If it is meant to the number: [other]"), **({} if spec.get("mode") == "flag_if" else {"other": exactly(spec)})}
    return None


def _without(test: dict[str, Any], extra: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The check without these tests; None when nothing is left of it."""
    group = next((g for g in ("all_of", "any_of") if g in test), None)
    if not group: return None if any(test["metric"] == e["metric"] and test["op"] == e["op"] and test["value"] == e["value"] for e in extra) else test
    return bare({**test, group: kept}) if (kept := [t for c in test[group] if (t := _without(c, extra))]) else None


def homes_in_all(version_data: dict[str, Any] | None) -> set[int]:
    return {version_data.get("homes_total"), version_data.get("building", {}).get("total_units")} - {None} if version_data else set()


def _made_up(rule: str, spec: dict[str, Any], context: str | None, version_data: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The tests in this check whose number or bed nothing in the rule accounts for: "big enough" is not 120 sf."""
    text, total = f"{shorten(rule)} {shorten(context or '')}", spec.get("applies_to") == "building"
    homes = homes_in_all(version_data)
    shares = [100 * float(m[1]) / float(m[2]) for m in _SHARE.finditer(text)]
    def numbers(text: str) -> list[list[float]]: return [amounts(text, m.start()) for m in re.finditer(r"(?<![\w.-])\d|(?<=\dx)\d|(?<=['’′\"”″]x)\d", text)]
    percents, text = numbers(_SHARE.sub(lambda m: " " * len(m[0]), text)), _SHARE.sub(lambda m: m[0] if float(m[2]) in homes else " " * len(m[0]), text)  # "10 of 46 homes" is also a number of homes
    said = numbers(text)
    alone = [s[0] for s in said]
    def accounted(metric: str, value: Any) -> bool:
        if metric in BEDS: return bool(_BED_SAID.search(text.replace("_", " ")))
        if type(value) is bool: return bool(_WAY_OUT_SAID.search(text))
        if type(value) not in (int, float) or any(math.isclose(a, value, rel_tol=5e-3) for s in (percents if BUILDING_METRICS.get(metric) == "%" else said) for a in s): return True
        if BUILDING_METRICS.get(metric) == "%" and any(math.isclose(share, value, rel_tol=5e-3) for share in shares): return True
        count = total and BUILDING_METRICS.get(metric) not in ("ft", "ft2", "%")
        if value == 0 or value == 1 and count and not (shares and re.search("units|homes", metric)): return bool(_ONE_SAID.search(text)) and not _WANTS_TO_KNOW.match(rule)
        if count and (any(abs(a - value) == 1 for a in alone) or _WHOLE_PROJECT.search(text) and (not homes or value in homes)): return True  # "more than 40" is 41, and "every home" all 46
        return any(math.isclose(worked_out, value, rel_tol=5e-3) for i, a in enumerate(alone) for b in alone[i + 1:] for worked_out in
                   (a + b, abs(a - b), a * b, a * (1 + b / 100), a * (1 - b / 100), b * (1 + a / 100), b * (1 - a / 100)))  # 40 and 6 more, 120 ± 10, 10% over 5,000
    return [] if _OTHER_NUMBERS.search(text) else [{k: c.get(k) for k in ("metric", "op", "value")} for c in clauses(spec) if "metric" in c and not accounted(c["metric"], c.get("value"))]


def _said(rule: str) -> str: return _QUOTED.sub(lambda m: " " * len(m[0]), shorten(rule))


def _limit(rule: str, specs: list[dict[str, Any]], context: str | None, version_data: dict[str, Any] | None) -> str | None:
    """The words of the first limit in the rule that none of these checks tests."""
    text, homes = _said(rule), homes_in_all(version_data)
    tested = [t for spec in specs for _, tests in [*groups(spec), ("", [spec])] for t in tests if "metric" in t]
    used, beds = [t["value"] for t in tested if type(t.get("value")) in (int, float)], any(t["metric"] in BEDS for t in tested)
    numbers = [float(n.replace(",", "")) for n in re.findall(r"(?<![\w.,-])\d[\d,]*(?:\.\d+)?", f"{text} {shorten(context or '')}")]
    counts = [t["value"] for t in tested if type(t.get("value")) in (int, float) and BUILDING_METRICS.get(t["metric"]) != "%"]
    def met(said: list[float], values: list[float] = used) -> bool: return any(math.isclose(a, v, rel_tol=2e-4, abs_tol=1e-6) for a in said for v in values)
    for m in _STATED.finditer(text):
        said = amounts(text, at := m.start(next(g for g in ("number", "earlier", "exact") if m[g])))
        if share := _SHARE.match(text, at):
            if any(BUILDING_METRICS.get(t["metric"]) == "%" and math.isclose(100 * said[0] / float(share[2]), t["value"], rel_tol=5e-3) for t in tested): continue
            said = said * (float(share[2]) in homes)
        if _ABOUT_A_CHOICE.match(text, m.end()) or beds and _ABOUT_BEDS.match(text, m.end()) or met(said, counts if share else used) or m[0].lower().endswith("the 1"): continue  # "bigger than the one in D" has no number
        if any(math.isclose(a + n, v) for a in said[:1] for n in numbers if n != a for v in used): continue  # "at least 40", and 6 more elsewhere, is 46
        if said[:1] == [2] and any(t["metric"] == "bcc_2plus_br_units" for t in tested) and re.match(r"\s*bed", text[m.end():], re.I): continue  # that number counts homes with two or more bedrooms
        start = m.start() - len(re.search(r"(?:\b(?:no|not)\s+)?$", text[:m.start()])[0])
        end = (share or m).end()
        return plain(text[start:end] + NAMES_IT.match(text, end)[0])
    for limit in limits_said(text):  # "... and fit a queen", "... and 9 ft on the short side"
        if limit.words and limit.more_passes is not None and limit.bed not in {t["metric"] for t in tested} and not met(limit.amounts): return limit.words
    return let_off(text, specs)  # "... micro bedrooms may be 80 sf"


def _for_others(rule: str, specs: list[dict[str, Any]]) -> str | None:
    """A limit of the same kind that the rule sets for rooms none of these checks is about, and whose it is: "125 sf" for the bedrooms in Building A1."""
    rule, rooms = _QUOTED.sub(lambda m: " " * len(m[0]), rule), [spec for spec in specs if spec.get("applies_to") != "building"]
    kinds, covered = {KIND.get(c.get("metric")) for spec in rooms for c in clauses(spec)} - {None}, [spec.get("only") and tidy(spec["only"]) for spec in rooms]
    for text, at, _ in untested(rule, {"all_of": specs}) if rooms else ():
        only = readings(rule, check_of(text, at, rooms[0]["applies_to"]))[0][0] if at.kind in kinds else None
        if only and only not in covered: return f"“{plain(text[at.start:at.end] + NAMES_IT.match(text, at.end)[0])}” for {in_words(only, rooms[0]['applies_to'])}"
    return None


def _exist(scope: str, specs: list[dict[str, Any]], version_data: dict[str, Any] | None) -> bool:
    """Whether the rooms these checks pick out include any of this kind: two-bedroom homes have no playroom."""
    rooms = [r for r in version_data["rooms"] if r["type"] == scope] if version_data else []
    for spec in specs:
        try:
            if not version_data or narrow({**spec, "applies_to": scope}, rooms, version_data)[1]: return True
        except ValueError: continue
    return False
