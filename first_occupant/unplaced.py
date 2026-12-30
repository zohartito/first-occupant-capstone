"""Words in a rule that pick out rooms or homes the saved data can't place (<=250 lines).

The data knows each room's building, level, kind, home and home size, and nothing else, so "bedrooms with a balcony" must not come back as an answer about every bedroom.
It has one number of homes, for the whole project, so "10 accessible homes" must not come back as an answer about all of them.
"""
from __future__ import annotations

import re

from model_settings import SETTINGS

from .comparisons import LIMIT, limits_said
from .conditions import BUILDINGS
from .mentions import FLOOR, HOMES, LIST, NAMED, NUMBERED, ROOM, UNIT, plain

# ---------- what no check can answer ----------
_VAGUE_FLOORS = re.compile(rf"\b(?:(?:upper|lower|middle)(?:most)?\s+{FLOOR}|(?:top|highest|bottom|lowest)\s+(?:(?:\d|two|three)\s+)?(?:floors|levels|storeys|stories))\b", re.I)
_SAID_WHICH = re.compile(r"[\s(,:=-]+(?:(?:i\.?e\.?|meaning|that\s+is|so|on|from|only|the)[\s,:]+)*@level\b", re.I)  # "upper floors (4th and up)"
_THAT_IS = r"(?:i\.?\s?e\.?|meaning|that\s+is|namely|a\.?k\.?a\.?|in\s+other\s+words|(?:also\s+)?(?:known\s+as|called))[\s,]+"
_NICKNAME = r"(?:(?:the|our)\s+)?(?:(?:[\w'’-]+\s+){1,2}(?:bed)?rooms?|(?:small|smaller|smallest|tiny|little|big|bigger|biggest|large|larger|largest|primary|main|master|principal|secondary|second)\s+ones)"
_PLACED = r"((?:\s+(?:in|on|of)\s+(?:the\s+)?@(?:building|level|home_bedrooms)\s+\w+(?:\s+homes?)?)*)"
_SAME_ROOMS = re.compile(rf"(@room\s+\w+)\s*(?:\(\s*(?:{_THAT_IS})?{_NICKNAME}\s*\)|(?!\s*(?:known|called)\b),?\s*{_THAT_IS}{_NICKNAME}\b)|\b{_NICKNAME}{_PLACED}\s*(?:\(\s*(?:{_THAT_IS})?|,?\s*{_THAT_IS})(?:the\s+)?(@room\s+\w+)\s*\)?", re.I)  # "micro bedrooms (the kids' rooms)", not "bedrooms known as the quiet rooms"
_THE_BUILDING = re.compile(r"(@building\s+\w+)\s*[(\[]\s*(?:(?:the|our|that|an?)\s+)?(?:(?!(?:of|in|on|at|inside|side|half|end|wing|part)\b)[\w'’-]+\s+){0,3}?(?:1|one|building|bldg|tower|parcel|block)\b(?:\s+(?:on|at|by|near|facing|next|along|beside|across|behind|with)\b[^()\[\]]*)?\s*[)\]]", re.I)  # "Building D (the one on Melrose)"
_A_SOURCE = re.compile(r"[(\[]\s*(?:(?:see|per|ref|refer\s+to|cf|from|as\s+(?:shown|noted|listed)\s+(?:on|in))\b\.?\s*)?(?:the\s+)?(?:(?!(?:ones?|those|rooms?|side|north|south|east|west)\b)[\w.'’-]+\s+){0,2}?"
                       r"(?:sheets?|drawings?|dwgs?|pages?|pp?|sections?|figures?|figs?|details?|notes?|tables?|schedules?|brief|specs?|specifications?|code|program|appendix|addendum|model)\b\.?"
                       r"(?:[\s,.&§-]*(?:and\b|pages?\b|sheets?\b|pp?\b|sections?\b|no\b|number\b|[A-Z]{0,3}-?\d[\w.-]*))*\s*[)\]]", re.I)  # "(see sheet A-201)", "(from the v55 schedule)"
_THE_SMALLEST = re.compile(rf"\b(?:the\s+)?(?:(smallest|narrowest|tightest|tiniest|shortest)|largest|biggest|widest|longest)\s+(?={ROOM}\b|@room\b)", re.I)
_ITS_NUMBER = r"(?:[1-9]|(?-i:[A-H]))"
_NUMBERED_ROOM = re.compile(rf"\b(?:(?:(?:bed|play)?room|bdrm|bed)s?\.?\s+(?:(?:no|nr)\.?\s*|number\s+|#\s*)?|brs?\s?){_ITS_NUMBER}(?:{LIST}{_ITS_NUMBER})*(?![.,]\d)(?=\s*(?:[,.;:!?)]|$)|\s+(?:in|of|on|at|must|shall|should|needs?|ha(?:s|ve)|may|can|is|are|gets?)\b)", re.I)  # "Bedroom 1 in every home", not "Bedrooms 2.7 m wide"
_NUMBER = r"(?-i:(?:[A-Z]{1,2}-?)?\d{1,4}[A-Za-z]?)"
_KIND_OF_PLACE = "|".join(["building", "bldg", "tower", "parcel", "house", "villa", "block", "wing", "phase", "lot", "plot", "hall", "pavilion", HOMES, *(re.escape(m[1]) for b in BUILDINGS if (m := NUMBERED.fullmatch(b)))])
_NO_SUCH_BUILDING = r"\b(?i:building|bldg|tower|parcel)\s+(?-i:[B-CE-Z]|A[02-9])\b" if SETTINGS.is_p3 else (  # those there are have an @ by now. In another model, one home can't be told by its number either
    rf"(?<!\beach )(?<!\bevery )(?<!\bany )(?<!\bper )(?<!\bno )(?<!\ba )(?<!\ban )\b(?:{_KIND_OF_PLACE})s?\.?\s+(?:(?:no|nr)\.?\s+|number\s+|#\s*)?(?:{_NUMBER}|(?-i:[A-HJ-Z]))\b(?![.,]?\d|{UNIT})"
    rf"|(?<=@building )\w+\s+{_NUMBER}\b(?![.,]?\d|{UNIT})"  # "Building North 101"
    rf"|\b(?:in|inside)\s+(?:(?:no|nr)\.?\s+|number\s+|#\s*)?{_NUMBER}(?=\s*(?:[,.;:!?)]|$)|\s+(?:and|or|must|needs?|ha(?:s|ve)|should|shall|may|can|is|are)\b)")
_NOT_SAVED = re.compile(
    rf"\bBCC\b|(?<!@)(?:{_NO_SUCH_BUILDING})|\b(?:basement|cellar|mezzanine|attic)\b|\b(?:corner|accessible|ADA|affordable|market[\s-]rate|end|(?:north|south|east|west|street|courtyard|garden|alley)(?:ern)?(?:[\s-]*(?:facing|side))?)\s+(?:[\w-]+\s+)?{ROOM}\b"
    rf"|\b(?:{ROOM}|ones)\s+with(?:out)?\s+an?\s+(?:[\w-]+\s+)?closet\b|\b{ROOM}\s+(?:that\s+)?(?:are\s+)?(?:fac(?:e|ing)|overlook(?:ing)?|next\s+to|adjacent\s+to|beside|near|(?:directly\s+)?(?:above|over|below|under)\s+the\s+(?:trash|laundry|mail|lobby|garage|parking|class|kitchen|elevator|lift|stair|street|amenity|entr))\b[\w\s]{{0,20}}", re.I)
_ODD_HOMES = re.compile(  # "bedrooms in family-size homes": a kind of home the data has no word for
    rf"\b(?:bed|play)?rooms?\s+(?:in|of|inside|within)\s+(?:(?:an?|all|every|each|any|both|the|our|its|these|those|\d+)\s+(?:of\s+)?)*(?!(?:an?|all|every|each|any|both|the|our|its|these|those|new|proposed|measured|"
    rf"remaining|finished|individual|private|residential|housing|living|dwelling|buildings?['’]?s?['’]?)\s)([a-z][\w-]*\s+{HOMES})\b", re.I)
_SOME_ROOMS = re.compile(r"(?<!every )(?<!each )(?<!all )(?<!the )(?<![\d.,])\b(?:\d+(?:\.\d+)?(?:\s*%|\s+percent)?|half|most|some|several|a\s+(?:few|third|quarter))\s+(?:of\s+)?(?:(?:the|all|those|its)\s+)*(?:bed|play)?rooms?\b"
                         r"|\b(?:averag\w+|median|combined|sum\s+of|add(?:s|ed|ing)?\s+up|in\s+total|total(?:s|l?ing)?\s+(?:at\s+least|at\s+most|\d))\b", re.I)


def out_of_reach(text: str) -> str | None:
    """Why no check of single rooms could answer this rule; None when one could."""
    if _SOME_ROOMS.search(NAMED.sub(lambda m: " bedrooms " if m[1] == "room" else " ", text)):
        return "This rule counts, adds up or averages rooms, or asks for only some of them. The code checks each room on its own, so it can't answer that."
    if (vague := _VAGUE_FLOORS.search(text)) and not _SAID_WHICH.match(text, vague.end()): return f"Say which levels you mean by “{vague[0]}”, for example “levels 4 to 6”."
    if unsaved := _NOT_SAVED.search(text): return f"The saved data doesn't say which rooms are meant by “{plain(unsaved[0])}”, so it can't check only those."
    if odd := _ODD_HOMES.search(text): return f"The saved data doesn't say which homes are meant by “{plain(odd[1])}”, so it can't check only those."
    return None


# ---------- words that may pick out some rooms, for the AI to look at again ----------
def _words(text: str) -> frozenset[str]: return frozenset(text.split())


_NOUNS = _words("bedroom bedrooms room rooms playroom playrooms")
_OTHER_ROOMS = _words("living dining bath class activity trash mail package laundry amenity elevator common store storage utility community meeting rest wash bin")  # "a living room" is not a bedroom
_SIZES = _words("small smaller large larger big bigger long longer short shorter wide wider narrow narrower tight tighter")
_VERBS = _words("must shall should need needs require requires has have had is are was were be may can cannot could will would won do does did get gets hold holds take takes fit fits measure measures offer offers provide provides include includes "
                "contain contains included exempt exempted excluded pass passes fail fails come comes meet meets ought want wants fall falls drop drops go goes work works count counts qualify qualifies deserve deserves exceed exceeds accept accepts keep keeps carry carries lack lacks miss misses "
                "and or but while whereas yet so because unless except if when whenever than then as per to")
_DEMANDS = _words("must shall should need needs require requires may ought")  # "bedrooms that face the street must ...": the first verb is not the main one
_HARMLESS = _SIZES | _NOUNS | _VERBS | _words(
    "a an the this that these those each every all any both no none neither nor either our your its their it they them we us you i one ones own such same entire whole other only just even also still not more less fewer too very really strictly exactly "
    "there thats whos whose where who which in on at of for from with without within into by over under above below between across through throughout around about up down out off after before once inside outside interior "
    "been being having let end ends turn turns measured measuring counted counting calculated taken drawn shown listed noted planned finished modeled modelled saved complete completed proposed deducted deducting subtracting true "
    "clear floor floors area areas space spaces size sizes sized side sides width widths length lengths dimension dimensions direction directions way ways square foot feet footage sf ft net gross nominal usable free unobstructed open "
    "smallest largest shortest longest narrowest widest span spans wall-to-wall wall walls surface surfaces centerline centerlines furniture storage casework fixed wardrobe wardrobes closet closets bed beds minimum maximum minimums maximums min max least most total overall "
    "residential individual private finished proposed project scheme design designs building buildings home homes house houses housing complex development unit units apartment apartments flat flats dwelling dwellings residence residences plan plans layout layouts drawing drawings model models "
    "version versions proposal scope level levels storey storeys story stories kind kinds type types sort sorts shape hill location locations place position matter regardless anywhere everywhere wherever whatever answer question result time times yes "
    "belong belongs belonging resident residents tenant tenants occupant occupants everyone everybody anyone exception exceptions otherwise possible feasible required necessary applicable allowed acceptable enough comfortable comfort livable liveable habitable "
    "brief code rule rules requirement requirements limit limits condition conditions test tests option options standard standards course program schedule guideline guidelines spec specs specification says said states review compliance")
_BEFORE = (_HARMLESS - _SIZES - _words("smallest largest shortest longest narrowest widest interior inside outside open free least most")) | _words(  # "Guest bedrooms", but not "Flag bedrooms" or "private bedrooms"
    "what how many non not exempting exempt excluding ignoring ignore skipping skip omitting omit disregarding disregard leaving besides me flag reject mark highlight check make sure give want ensure verify see list find show allow size design plan draw build set leave leaves call report confirm permit avoid prohibit "
    "remove drop scrap toss discard decline deny dismiss refuse redo veto block ban bar return bounce disallow circle tag kick throw send hand push knock weed rule cross strike "
    "like prefer expect new individual typical regular normal residential private decent sleeping legal actual given conforming compliant proper good remaining respective")
_LEADS = _words("in on at along for near by under over above below behind beside inside outside within facing next off with without")
_AFTER = _LEADS | _words("of from to between through that which whose where who upstairs downstairs adjacent close opposite")  # what can follow a noun to say which ones; "bedroom schedule" is another thing
_CONDITIONS = _words("if when whenever where wherever unless except excluding")
_PLACES = _words("north south east west northern southern eastern western street courtyard garden alley corner wing tower podium attic basement cellar mezzanine roof rooftop phase corridor hallway lobby elevator stair stairs balcony terrace "
                 "children kids seniors elderly guests students families couples parents teenagers adults visitors")
_TYPES = _words("studio studios penthouse penthouses townhouse townhouses townhome townhomes loft lofts duplex duplexes triplex triplexes maisonette maisonettes dorm dorms")
_ABBREVIATED = _words("br brs bdr bdrs typ approx")
_RELATIVE = _words("that which whose where who")
_JOINING = _LEADS | _words("a an the their its own only one that which whose where who to of end used shared")

_REASON = re.compile(r"\b(?:so(?:\s+that)?|because|since|in\s+order\s+(?:to|that)|per|according\s+to|based\s+on|(?<!known\s)(?<!such\s)(?<!to\s)as\s+(?:the|required|stated|noted|shown|it)|(?:under|in|by)\s+(?:the\s+)?(?:[\w-]+\s+){0,2}(?:code|law|ordinance|standards?)"
                     r"|measur(?:ed|ing)|taken|counted|calculated)\b[^,.;:#]*", re.I)
_NARROWS_NOTHING = re.compile(  # "including the ones on level 3", "(also called nurseries)"
    r"\b(?:including|even|not\s+(?:just|only|merely))\s+(?=[^,.;:()#]*(?:§|\b(?:bedrooms|rooms|ones|those)\b))(?:(?!\b(?:must|shall|should|needs?|requires?|may|ought)\b)[^,.;:()#])*|(?<=[(,])\s*(?:also\s+(?:known\s+as|called)|a\.?k\.?a\.?)\s[^,.;:()#]*(?=[),])", re.I)
_AFTERTHOUGHT = re.compile(r"(#[^.;]*?)\b(?:to\s+[a-z]+|which\s+(?:is|means|makes))\b[^,.;:#]*", re.I)  # "130 sf clear to be livable"
_TO_FLAG = re.compile(r"\W*(?:please\s+)?(?:flag|mark|send|list|report|reject|highlight|call)\b", re.I)  # "flag a bedroom for review"


_CHECK_ALL = re.compile(r"^\W*(?:please\s+)?(?:check|review|test|measure|verify|compare|include|appl(?:y|ies))\b[^.]*\b(?:every|each|all)\s+(?:of\s+the\s+)?(?:bed|play)?rooms?\b", re.I)


def unknown_group(told: list[tuple[str, bool]]) -> str | None:
    """The first words of that sort in the sentences that state a limit, unless another sentence asks to check every room. `told` is from stated.about."""
    if any(_CHECK_ALL.search(text) for text, states_it in told if not states_it): return None
    return next(filter(None, (unplaced(text) for text, states_it in told if states_it)), None)


def _split(text: str) -> tuple[list[str], list[str]]:
    """The words and marks of a sentence, as written and in the form the lists above use."""
    said = re.findall(r"[\w'’/+-]+|[^\w\s]", text)
    return said, [re.sub(r"['’](?:s|re)?$|-$|^\w+n['’]t$", lambda m: "not" if m[0][-1:] == "t" else "", w.lower()) for w in said]


_ASKED_OF = _words("project site development building buildings elevator elevators lift lifts trash mail laundry bike bikes bicycle bicycles rack racks amenity amenities education classroom classrooms class classes exit exits stair stairs stairway stairways "
                   "height tall taller tallest high higher low lower walk walks distance door doors street streets route routes egress path paths bcc family families percent share shares away reach reachable reaches connected continuous separate different "
                   "single twin queen singles twins sleep sleeping people person aisle aisles closed shut two-bedroom three-bedroom one-bedroom enough big good nice proper decent spacious roomy generous adequate suitable reasonable ideally preferably roughly about least number numbers usual period finish finishes final always sharp flat simple simply ok okay obviously clearly certainly definitely absolutely truly generally normally usually")


def strangers(part: str) -> str | None:
    """The part of a sentence from its first word that none of these lists knows; None when they know them all."""
    said, low = _split(NAMED.sub(" ", part))
    odd = next((i for i, w in enumerate(low) if w[:1].isalpha() and w not in _HARMLESS | _BEFORE | _ASKED_OF), None)
    if odd is None: return None
    while odd and low[odd - 1] not in _VERBS: odd -= 1
    return " ".join(said[odd:])


def unplaced(text: str, whose: frozenset[str] = _NOUNS) -> str | None:
    """The words of one sentence that may pick out rooms the data can't place, such as "with a balcony"; None when there are none. The same for homes, with THEIR_HOMES as `whose`."""
    if whose is _NOUNS and (one := _NUMBERED_ROOM.search(text)): return one[0]
    text = _THE_BUILDING.sub(r"\1", _A_SOURCE.sub(" ", text))
    if (which := _THE_SMALLEST.search(text)) and (limits := limits_said(text)) and all(limit.more_passes is bool(which[1]) for limit in limits): text = _THE_SMALLEST.sub("every ", text)  # it has 122 sf when they all do
    text = re.sub(r"\btoo-(?=small|big|large|narrow|tight|short)", "too ", text)
    text = _SAME_ROOMS.sub(lambda m: m[1] or m[3] + m[2], _VAGUE_FLOORS.sub(lambda m: " " if _SAID_WHICH.match(m.string, m.end()) else m[0], text))  # "the upper floors, levels 3 to 5"
    text = LIMIT.sub(" # ", NAMED.sub(lambda m: " bedrooms " if m[1] == "room" else " § ", text))
    text = _NARROWS_NOTHING.sub(", ", text)
    text = _AFTERTHOUGHT.sub(r"\1", _REASON.sub(" ", re.sub(rf"#{UNIT}(?:uare)?(?:\.?\s*(?:ft|feet|foot|m(?:et(?:er|re)s?)?)\b\.?)?", "#", text)))
    said, low = _split(text)
    def is_word(i: int) -> bool: return 0 <= i < len(low) and low[i][:1].isalpha()
    def until(i: int, stops: frozenset[str]) -> int:
        while i < len(low) and low[i] not in stops and low[i] != "not" and (low[i] == "§" or low[i][:1].isalnum()): i += 1
        return i
    def quote(start: int, end: int) -> str | None:
        """The words from the first one that is not harmless, with the "with a" before it."""
        odd = next((i for i in range(start, end) if is_word(i) and low[i] not in _HARMLESS), None)
        if odd is None: return None
        while odd > start and (low[odd - 1] in _JOINING or low[odd - 1].isdigit()): odd -= 1
        return " ".join(w for w in said[odd:end] if w != "§")

    nouns = [i for i, w in enumerate(low) if w in whose | {"ones", "those"} and not (i and low[i - 1] in _OTHER_ROOMS)]
    for i in nouns:
        after, at = low[i + 1] if i + 1 < len(low) else ".", i
        modified = after in _AFTER or is_word(i + 1) and after.endswith(("ing", "ed")) and after not in _HARMLESS
        if not modified and is_word(i + 1) and after not in _HARMLESS: continue  # "the bedroom schedule"
        while is_word(at - 1) and i - at < 3 and low[at - 1] not in _BEFORE: at -= 1
        named_size = low[at:i] and set(low[at:i]) <= _SIZES and low.count("#") > 1  # "small bedrooms (under 100 sf) have to be at least 9 ft wide"
        if at < i and not named_size and not (at and low[at - 1] == "too") and not (low[at:i] == ["single"] and at and (low[at - 1] in ("every", "each", "no") or low[max(0, at - 2):at] == ["not", "a"])):
            if not (set(low[at:i]) <= {"kids", "children", "kid", "child"} and low[i].startswith("play")): return " ".join(said[at:i + 1])  # "Guest bedrooms"
        relative = after in _RELATIVE
        end = until(i + 1, _DEMANDS if relative else _VERBS)
        if modified and not (after == "for" and _TO_FLAG.match(text)) and (found := quote(i + 1, end)): return found  # "with a balcony"
    group = _NOUNS | whose | _HOMES | {"§"}
    for i, word in enumerate(low):
        if i and word in ("(", "["):  # "Bedrooms in Building D (street side)", "130 sf clear (street side only)"
            end = next((j for j in range(i, len(low)) if low[j] in (")", "]")), len(low))
            if any(is_word(j) and (low[j] not in _HARMLESS | _BEFORE | _ABBREVIATED if low[i - 1] in group else low[j] in _PLACES) for j in range(i, end)): return " ".join(w for w in said[i + 1:end] if w != "§")
        if word in _RELATIVE and i > 1 and (low[i - 1] == "§" or low[i - 1] == "," and low[i - 2] in group) and (found := quote(i, until(i + 1, _DEMANDS))): return found  # "on level 3 that get sun"
        if word in _CONDITIONS and quote(i + 1, end := until(i + 1, frozenset())): return " ".join(said[i:end])  # "if they face the street"
        if word in _TYPES: return quote(max(0, i - 2), i + 1)
    if low and low[0] in _LEADS and nouns and (end := until(0, frozenset())) < nouns[0] and low[end] in (",", ":") and (found := quote(0, end)): return found  # "On the north side, bedrooms ..."
    for i in (i for i, word in enumerate(low) if word in _LEADS and "#" in low[:i]):  # "130 sf clear on the north side"
        if any(w in _PLACES for w in low[i:until(i + 1, _VERBS)]): return " ".join(said[i:until(i + 1, _VERBS)])
    return None


# ---------- a number of homes ----------
_PLACE = rf"(?:{FLOOR}|buildings?|bldgs?|towers?|parcels?|elevators?|lifts?|corridors?|hallways?|stairs?|stairways?|cores?|wings?|blocks?)"
_COUNT = rf"\b\d+\s+(?:[\w-]+\s+)?{HOMES}"
FOR_EACH = re.compile(rf"{_COUNT}\s+(?:(?:on|in|at|to|for|off)\s+)?(?:(?:per|each|every|any|1|any\s+1|any\s+single|the\s+same)\s+{_PLACE}|an?\s+(?:{FLOOR}|corridor|hallway|elevator|lift)|each|apiece)\b"
                      rf"|\b(?:each|every|no|any)\s+{_PLACE}\b(?:(?!\band\b)[^.;,])*?{_COUNT}\b", re.I)  # "12 homes per floor", "each floor may have at most 12 homes"
_NEXT_DEMAND = re.compile(r"(?:,|\band\b|\bplus\b)\s*(?:(?:and|also)\s+)*(?=(?:at\s+(?:least|most)|(?:no|not)\s+(?:more|fewer|less)|up\s+to|exactly|an?|the|every(?!\s+1)|\d+)\b)|;", re.I)  # "40 homes and two amenity rooms"
_COUNTED_TOO = re.compile(r"\b(?:including|counting)\s+(?!only\b)[^,.;:#]*|(?:,|\b(?:when|once|if|with)\b)[^,.;:#]*\b(?:included|counted)\b", re.I)
_NAMED_FIRST = re.compile(rf"\b{HOMES}\b(?!\s+(?:schedule|mix|count|total|numbers?|plans?|types?|layouts?)\b)", re.I)  # "Accessible homes: at least 10"
_HOMES = _words("home homes house houses unit units apartment apartments flat flats dwelling dwellings household households residence residences")
THEIR_HOMES = _HOMES | _words("family families resident residents tenant tenants")
_ABOUT_HOMES = _HARMLESS | _BEFORE | _HOMES | _words("new number sum altogether together combined both site lot parcel parcels hill program client owner developer city county zoning zone ask asks asked promise promised agree agreed allows permits "
                                                     "provided delivered built making having please pls among roughly approximately approx circa")
_WITH = _JOINING | _words("have has having be private")


_ONE_PLACE = re.compile(rf"(?<!@)(?:{_NO_SUCH_BUILDING})", re.I)
_DIRECTIONS = _words("north south east west northern southern eastern western northeast northwest southeast southwest wing phase podium")
_IN_IT = _ABOUT_HOMES | _ASKED_OF | _OTHER_ROOMS | _words("bins stores garbage rubbish refuse recycling waste rooms lounge gym lobby entry courtyard garden roof zoning")


def no_number_for(text: str) -> str | None:
    """The building, home or part of the project that a rule about the whole of another model names, though the data has no number for it alone."""
    if hit := _ONE_PLACE.search(text): return plain(hit[0])
    said, low = _split(NAMED.sub(" § ", text))
    for i, word in enumerate(low):
        name = said[i][:1].isupper() and not said[i].isupper() and word not in _IN_IT
        placed = i and low[i - 1 - (low[i - 1] == "the")] in ("in", "of", "for", "at", "inside", "within")
        first = (not i or low[i - 1] in (".", ";", "the")) and not word.endswith("s") and i + 1 < len(low) and low[i + 1] in _DEMANDS | {"has", "can", ":"}
        if word in _DIRECTIONS or name and (placed or first): return " ".join(said[i:i + 1 + (i + 1 < len(low) and low[i + 1] in _DIRECTIONS)])
    return None


def some_homes(text: str, start: int, end: int, known: str = "") -> str | None:
    """The words around a count (from `start` to `end`) that may pick out only some of the homes, such as "with a balcony"; None when there are none. `known` words are what the count is of."""
    lead, tail = _NEXT_DEMAND.split(text[:start])[-1], _NEXT_DEMAND.split(text[end:])[0].split(":")[0]
    part = f"{lead if _NAMED_FIRST.search(lead) else ''} # {tail}"
    said, low = _split(_COUNTED_TOO.sub(" ", _REASON.sub(" ", NAMED.sub(" § ", part))))
    first = next((i for i, w in enumerate(low) if w[:1].isalpha() and w not in _ABOUT_HOMES and w not in known.split()), None)
    if first is None: return None
    last = first + 1
    while last < len(low) and low[last][:1].isalnum() and low[last] not in _DEMANDS and low[last - 1] not in _HOMES: last += 1
    while first and (low[first - 1] in _WITH or low[first - 1].isdigit()): first -= 1
    return " ".join(said[first + (low[first] == "be"):last])
