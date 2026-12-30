"""The rooms, homes, floors and buildings a rule names, read from its own words without the AI (<=250 lines)."""
from __future__ import annotations

import re
from typing import Any, Iterator, NamedTuple

from model_settings import SETTINGS

from .conditions import BUILDINGS, numbers, one_word, tidy

FLOOR = r"(?:floors?|levels?|storeys?|stor(?:y|ies)|lvls?|flrs?)"
HOMES = r"(?:homes?|units?|apartments?|flats?|dwellings?)"
ROOM = r"(?:(?:bed|play)?rooms?|" + HOMES[3:]
_BED = r"[\s-]*(?:bed(?:room)?s?|br|b)\b"
LIST = r"\s*(?:(?:,|and\b|n?or\b|to\b|through\b|&|/|-)\s*)+(?:the\s+)?"
_ORDINAL = r"(?:\d{1,2}(?:st|nd|rd|th)|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|ground|top|highest|bottom|lowest)"
INCHES = (r"in\b(?!\s+(?:(?:the|an?|each|every|all|any|both|either|those|these|this|that|our|my|its|their|total|buildings?|bldgs?|towers?|parcels?|A\.?1|D|levels?|floors?|homes?|units?|apartments?|micro|main|second|one|two|three|four|five)\b|@|\d-?\s*B))")
UNIT = rf"\s*(?:sf|sq|square|ft|feet|foot|m2|m²|m\b|cm|mm|{INCHES}|inch|%|percent|['’′\"″])"  # "level 2 in Building D" has no inches
_AMOUNT = r"(\d[\d,]*(?:\.\d+)?)\s*(sf\b|sq(?:uare)?\.?\s*(?:ft|feet|foot|m(?:et(?:er|re)s?)?)\b|ft\b|feet\b|m2\b|m²|cm\b|mm\b|m\b|in(?:ch(?:es)?)?\b|%|percent\b)"
_SOURCE = (r"(?:(?:the|our|your|my|his|her|their|[a-z]+['’]s)\s+)?(?:(?:city|county|state|local|building|zoning|housing|planning|design|project|studio|course|client|original|current|usual|official|written|last|HUD|IBC|CBC|USC)\s+){0,2}"
           r"(?:codes?|brief|program|standards?|guidelines?|guidance|rules?|law|zoning|ordinance|requirements?|review|crit)")  # not "the window requirements"
_REMARK = (r"(?:[,;(]|\s-|\s(?=(?:and|but)\b))\s*(?:(?:and|but)\s+)?(?:(?:as|like)\s+(?:we\s+|you\s+)?(?:always|usual|before|discussed|agreed|promised|planned|requested|mentioned|said)(?:\s+(?:before|earlier|in\s+class|last\s+(?:time|week)))?"
           r"|thank\s+you|thanks|please|ok(?:ay)?|period|full\s+stop|end\s+of\s+story|no\s+excuses|without\s+(?:fail|exceptions?)|with\s+no\s+exceptions?|no\s+exceptions?|at\s+all\s+times|(?:under|in)\s+(?:any|all)\s+circumstances?|in\s+(?:any|every)\s+case|no\s+matter\s+what"
           r"|which\s+is\s+(?:generous|plenty|fine|ok(?:ay)?|good|enough|reasonable|fair|a\s+lot)|(?:the\s+)?(?:bigger|larger|more|wider)\s+(?:(?:is|are)\s+(?:even\s+)?(?:better|welcome|fine|ok(?:ay)?|good|great)|the\s+better)"
           rf"|(?:matching|meeting|following|consistent\s+with|in\s+(?:line|keeping|accordance)\s+with)\s+{_SOURCE}(?:\s+(?:and|or)\s+{_SOURCE})?"
           r"|(?:preferably|ideally|hopefully)\s+(?:more|bigger|larger|wider)|(?:I|we)\s+mean\s+(?:it|that|every(?:\s+single)?\s+one|all\s+of\s+them)|(?:tell|show)\s+me\s+which\s+(?:ones\s+)?fail"
           r"|(?:this|that|it)(?:\s+is|['’]s)\s+(?:non-?negotiable|final|important|that|a\s+must|the\s+(?:(?:main|basic|key|whole)\s+)?(?:rule|point|goal))|for\s+(?:comfort|dignity|safety|privacy|health)(?:\s+and\s+(?:comfort|dignity|safety|privacy|health))?)"
           r"\s*\)?(?=\s*(?:[,.;:!?)]|$))")  # "at least 40 homes, as discussed": says nothing about which homes, or how many
_NO_MORE, _NO_LESS = r"(?:no|nothing)\s+(?:more|larger|bigger|greater|wider|longer|taller|higher)", r"(?:no|nothing)\s+(?:less|fewer|smaller|narrower|shorter|lower)"
_BOTH_ENDS = re.compile(rf"(?P<how>\b(?:at\s+least|at\s+most|up\s+to|no\s+(?:more|less|fewer)\s+than|min(?:imum)?|max(?:imum)?)\s+(?:of\s+)?)?(?P<what>(?<![\w@.,-])\d[\d,]*(?:\.\d+)?(?:(?!\b(?:and|n?or|but)\b)[^.;:,\d]){{0,40}}?)"
                        rf"(?P<ends>(?:(?:\s*,\s*|\s+)(?:(?:and|n?or|but)\s+)?(?:{_NO_MORE}(?:\s+n?or\s+(?:less|fewer|smaller))?|{_NO_LESS}))+)(?=\s*(?:[,.;:!?)]|$))", re.I)


def _both_ends(m: re.Match[str]) -> str:
    """"46 homes, no more and no less" is exactly 46, and "at most 46, and no fewer" too."""
    how = m["how"] or ""
    most, least = re.search(_NO_MORE, m["ends"], re.I) or re.search(r"most|up|more|max", how, re.I), re.search(rf"{_NO_LESS}|\bn?or\s+(?:less|fewer|smaller)\b", m["ends"], re.I) or re.search(r"least|less|fewer|min", how, re.I)
    return f"{'exactly' if most and least else 'at most' if most else 'at least'} {m['what']}"


NUMBERED = re.compile(r"(.*[^\W\d_]{2})\W+([^\W\d_]|\d{1,3}[^\W\d_]?)")  # a building's name such as "House 1"


def _buildings() -> Iterator[tuple[str, Any]]:
    """How a rule may name the buildings: "Building D", "the North building", "Towers 1, 2 and 3". The name alone does when it can't be anything else, as in "A1"."""
    if SETTINGS.is_p3:
        yield r"\b(?:(?:building|bldg|tower)s?\.?\s+)?A\.?1\b(?!-L\d)", "@building A1"
        yield r"\b(?:(?:building|bldg|tower)|(parcel))s?\.?\s+D\b", lambda m: f"{m[1] or ''} @building D"
        return
    def one_of(names: list[str]) -> str: return "|".join(f"(?-i:{re.escape(n)})" if len(n) == 1 else re.escape(n) for n in names) or "(?!)"
    names, kind = sorted(BUILDINGS, key=len, reverse=True), r"(?:building|bldg|tower)"
    known, words, alone, plain_words = (one_of([n for n in names if re.search(such, n)]) for such in ("", r"[^\W\d_]{2}", r"\s|[^\W\d_]\d|\d[^\W\d_]", r"^[^\W\d_]{2}[^\W\d_]*$"))
    def marked(text: str) -> str: return re.sub(rf"\b(?:{known})\b", lambda m: f"@building {one_word(m[0])}", text, flags=re.I)
    yield (rf"\b((?:an?|each|every|any|per|1)\s+)?{kind}s?\.?\s+((?:{known})(?:{LIST}(?:{known}))*)\b(?:(?<!\d)|(?=['’]s\b)|(?![.,]?\d|{UNIT}))",
           lambda m: m[0] if m[1] and m[2][0].isdigit() else f"{m[1] or ''}{marked(m[2])}")  # but "each building 2 exits"
    yield rf"\b(?:({words})\s+{kind}|((?:{words})(?:{LIST}(?:{words}))+)\s+{kind}s)\b", lambda m: marked(m[1] or m[2])  # but "the north side", and "a building" when one is called A
    for noun in {m[1].lower() for n in names if (m := NUMBERED.fullmatch(n))}:  # "houses 1 and 2", which are called House 1 and House 2
        its = one_of([m[2] for n in names if (m := NUMBERED.fullmatch(n)) and m[1].lower() == noun])
        yield rf"\b{re.escape(noun)}s?\s+((?:{its})(?:{LIST}(?:{its}))+)\b(?![.,]?\d|{UNIT})", lambda m, noun=noun, its=its: re.sub(rf"\b(?:{its})\b", lambda end: f"@building {one_word(noun + end[0])}", m[1], flags=re.I)
    yield rf"(?<!@building )\b(?:{alone})\b", lambda m: marked(m[0])
    # a word like North is a building where nothing else can be meant: "in North.", "North must", but not "the north side", "North bedrooms" or "facing North must"
    row = rf"(?-i:{plain_words})(?:{LIST}(?-i:{plain_words}))*"
    verb = r"(?:(?:both|each|together|combined|alone|only)\s+)*(?:must|needs?|ha(?:s|ve|d)|should|shall|may|can(?:not)?|will|is|are|gets?|requires?|contains?|offers?|provides?)\b"
    yield rf"\b((?:in|of|at|for|inside|within)\s+(?:the\s+)?)({row})(?=\s*(?:[,.;:!?)]|$)|['’]s\b|\s+(?:and|or|but|only|alone|together|combined)\b|\s+{verb}|\s+\d[\d,.]*{UNIT})", lambda m: m[1] + marked(m[2])  # "in South 110 sf", but not "in South 101"
    yield rf"(\b(?:fac(?:e|es|ing)|towards?|to|on|from|due|along|by|near|side)\s+(?:the\s+)?)?(?<!@building )\b({row})(?=['’]s\b|\s*:|\s+{verb})", lambda m: m[0] if m[1] else marked(m[2])
    yield rf"(?<=\()({row})(?=\))", lambda m: marked(m[1])


_KINDS = re.compile(r"\b(?:(main|primary|master|principal)|second|secondary|2nd)(?:\s+(?:bedrooms|ones))?\b", re.I)
_A_LEVEL = re.compile(rf"@level (?:\d{{1,2}}{LIST})*$", re.I)
_SHORTER = [(re.compile(pattern, re.I), short) for pattern, short in (  # "the third floor" -> "the @level third", "two-bedroom homes" -> "@home_bedrooms 2 homes"
    (r"[–—]", "-"), *(() if SETTINGS.is_p3 else ((r"(\b(?:building|bldg|tower)\.?\s+\d+)\s+-\s+(?=\d)", r"\1: "),)),  # "Building 1 - 120 sf": not from 1 to 120
    (_BOTH_ENDS.pattern, _both_ends), (r"(?<![\w@.,-])(\d[\d,]*(?:\.\d+)?(?:(?!\b(?:measured|counted|calculated|taken|drawn)\b)[^.;:,\d]){0,25}?)(?<!measured)(?<!counted)(?<!calculated)(?<!taken)(?<!drawn)\s+(?:exactly|precisely)(?=\s*(?:[,.;:!?)]|$))", r"exactly \1"), (_REMARK, ""), (r"@(?=\s)", "at"),  # "125 sf min @ all bedrooms"; "@level 3" below is a mark of this file's own
    (r"\bw/o\b", "without"), (r"\bw/\s*", "with "),
    (r"\b(does|do|did|is|are|was|were|has|have|had|could|would|should|must|ca|wo)nt\b", r"\1n't"),
    (r"\b(?:(?:ha(?:s|ve)|\w+['’](?:s|ve))\s+)?(?:gotta|hafta|oughta|got\s+to)\b", "must"),
    (rf"(\d),(\d{{1,2}})(?={UNIT})", r"\1.\2"),  # "2,9 m"
    (rf"(?<![\w.,-])(\d+(?:\.\d+)?)\s?k(?=-?{UNIT})", lambda m: f"{float(m[1]) * 1000:.0f}"),  # "5k sf"
    (r"\bnon[\s-]+(?=(?:micro|main|primary|master|principal|second|secondary|building|bldg|parcel)\b)", "not "),
    (r"\b(min|max)\.(?=\s+(?-i:[a-z0-9]))", r"\1"),
    (rf"\b(?:(?:between|from|within|of)\s+)?(?<![\w@.,-])(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)(?={UNIT})(\s*[^\s\d.,;:)]+)",  # "110-170 sf"
     lambda m: f"at least {m[1]}{m[3]} and at most {m[2]}{m[3]}" if float(m[1]) < float(m[2]) else m[0]),
    (rf"(?<![\w@.,-])(\d+(?:\.\d+)?)(?={UNIT})(\s*[^\s\d.,;:)]+)\s+to\s+(\d+(?:\.\d+)?)(?={UNIT})(\s*[^\s\d.,;:)]+)",  # "2.7 m to 3.6 m"
     lambda m: f"at least {m[1]}{m[2]} and at most {m[3]}{m[4]}" if float(m[1]) < float(m[3]) else m[0]),
    (rf"\b(?:between|from|within)\s+{_AMOUNT[:-1]})?\s+(?:and|to)\s+{_AMOUNT}", lambda m: f"at least {m[1]} {m[2] or m[4]} and at most {m[3]} {m[4]}"),
    (r"\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b", lambda m: str(numbers[m[1].lower()])),
    (r"\b(?:home\s+)?((?:A1|D)-L\d+-\d+)(?:-\d+B)?\b", r"@home \1"),
    (r"\((?:\s*(?:both|all|the|main|primary|master|principal|second|secondary|2nd|micro|and|or|bedrooms|ones|[,&/]))+\s*\)", lambda m: _KINDS.sub(lambda k: f"@room {'main' if k[1] else 'second'}", m[0])),  # "every bedroom (main, second and micro)"
    (rf"\b(?:main|primary|master|principal)(?=(?:{LIST}(?:second|secondary|2nd|micro))+\s+bed(?:room)?s?\b)", "@room main"),  # "main and second bedrooms"
    (rf"\b(?:second|secondary|2nd)(?=(?:{LIST}(?:main|primary|master|principal|micro))+\s+bed(?:room)?s?\b)", "@room second"),
    (r"\bmicro(?:[\s-]*(?:bed)?rooms?|s)?\b", "@room micro"), (r"\bbed2s?(?:\s+(?:bed)?rooms?)?\b", "@room second"),  # the name in the saved data
    (r"\b(?:main|primary|master|principal)\s+bed(?:room)?s?\b", "@room main"),
    (r"\b(?:second|secondary|2nd)\s+bed(?:room)?s?\b", "@room second"),
    (rf"\b({_ORDINAL})(?=(?:{LIST}{_ORDINAL})*[\s-]+{FLOOR}\b)(?:[\s-]+{FLOOR}\b)?", r"@level \1"),
    (rf"(?<!@level )\b({_ORDINAL})(?=\s+(?:and|or)\s+(?:up|above|higher|over|below|lower|down|under)\b)", r"@level \1"),  # "4th and up"
    (rf"(\b{FLOOR}\b[^.;]{{0,30}}?\bthe\s+)({_ORDINAL})\s+(?:ones?|1)\b", r"\1@level \2"),  # "any floor but the top one"
    (rf"(?<![\w-])(?:{FLOOR}|L)[\s-]*(\d{{1,2}})\b(?![.,]?\d|{UNIT})", r"@level \1"),
    (rf"\b([1-5])-?BR?(?=(?:{LIST}[1-5]-?BR?)*[\s-]+(?:bed|play)?rooms?\b)", r"@home_bedrooms \1"),  # "2B bedrooms", "in the 2Bs", "in a 3B", "2B: 130 sf"
    (r"\b([1-5])-?BR?\b(?=\s*[:=]|\s+\d)", r"@home_bedrooms \1 homes"),
    (r"\b([1-5])-?BR?['’]?s\b", r"@home_bedrooms \1"),
    (rf"\b((?:in|of|for|inside|within|is|are|be|it['’]s)\s+(?:(?:an?|the|any|all|every|each)\s+)?)([1-5])-?BR?\b(?!\s*\+|{LIST}(?:[1-5]|@|{HOMES})|[\s-]+(?:{HOMES}|or\b|and\b))", r"\1@home_bedrooms \2"),  # "in a 3B", "if the home is a 3B"
    (rf"\b([1-5])(?:\s*\+{_BED}|[\s-]+or[\s-]+more{_BED}|{_BED}(?:\s*\+|[\s-]+(?:or|and)[\s-]+(?:larger|bigger|more|up)\b))(?=[\s-]+{HOMES}\b)", r"@home_bedrooms \1+"),
    (rf"\b([1-5]){_BED}(?=(?:{LIST}[1-5]{_BED})*[\s-]+{HOMES}\b)", r"@home_bedrooms \1"),
    (rf"\b([1-5])-?(?=(?:{LIST}[1-5]-?)*{LIST}(?:@home_bedrooms\s|[1-5]{_BED}))", lambda m: m[0] if _A_LEVEL.search(m.string, 0, m.start()) else f"@home_bedrooms {m[1]}"),  # but not "level 2, the 1B bedrooms"
    (rf"\b{HOMES}\s+(?:with|having|of|that\s+have)\s+((?:at least|at most|more than|fewer than|less than|up to)\s+)?(?:only\s+|exactly\s+|just\s+)?([1-5])(\s*\+|\s+or\s+(?:more|fewer))?((?:{LIST}[1-5])*)\s+bed(?:room)?s?\b",
     lambda m: f"homes {m[1] or ''}@home_bedrooms {m[2]}{m[3] or ''}{m[4]}"),
    *_buildings(),
    (rf"(@level (\w+)\b[^.]*?\b{FLOOR}\s+(?:above|below))\s+(?:it|that|this)\b", r"\1 @level \2"),  # "12 ft on level 2, 10 ft on the levels above it"
    (rf"(@level (\w+)\b[^.]*?\b)(lower|higher|upper)\s+({FLOOR})\b", lambda m: f"{m[1]}{m[4]} {'below' if m[3].lower() == 'lower' else 'above'} @level {m[2]}"),  # "level 6 needs 140 sf, all lower floors 130 sf"
)]
_LETTERS = "".join(b for b in BUILDINGS if re.fullmatch("[A-HJ-Z]", b)) or "\0"  # buildings called A, B, C; for P3, D
_BARE = re.compile(rf"\b((?:[Ii]n|[Aa]t|[Ff]or|[Ii]nside|[Ww]ithin|of|and|or|not)\s+)([{_LETTERS}])\b(?!-L\d)|(?<!@building )\b(?!A)([{_LETTERS}])(?=['’]s\b|\s+(?:only|building|is|needs?|must|may|can|ha[sd]|gets?|should|" + ROOM[3:] + r"\b)")
_NEXT_IN_LIST = re.compile(rf"(@(level|home_bedrooms) \w+(?:\s*(?:,|and\b|or\b|&|/)+\s*(?:the\s+)?))(\d{{1,2}})\b(?![.,]?\d|{UNIT}|{_BED})")
NAMED = re.compile(r"@(home_bedrooms|home|level|building|room) ((?<=@home )[\w-]+|\w+)(?:\s*(?:to|through|-)\s*(?:the\s+)?(?:@\1\s+|L)?(\d{1,2}(?:st|nd|rd|th)?|" + _ORDINAL[len(r"(?:\d{1,2}(?:st|nd|rd|th)|"):-1] + r")\b)?", re.I)
_BEFORE = (("more than|above|over|beyond|higher than|larger than", ">"), ("fewer than|less than|below|under|lower than|smaller than", "<"),
           ("at least|from|starting (?:at|on|from)", ">="), ("at most|up to|no higher than", "<="))
_AFTER = re.compile(rf"(?:\s*\+|(?:[\s-]*(?:{FLOOR}|{ROOM}))?,?\s*(?:and|or)\s+(?:(up|above|higher|over|more|larger|bigger)|below|lower|down|under|fewer|smaller)\b(?!\s+(?:the\s+)?\d))", re.I)
_FILL = rf"(?:(?:the|those|any|all|an?|in|on|for|of|to|that|are|is|ones?|parcel|they|it|it['’]s|they['’]re|{ROOM})\s+)*"
_PASS_OVER = r"(?:(?:be\s+)?(?:count|includ|cover|appl|consider|check|affect|concern)\w*|need\s+to\s+(?:cover|include|check|apply))(?:\s+(?:to|for))?"  # "not counting", "doesn't apply to"
_SMALLER = r"(?:(?:a\s+(?:bit|little)|slightly|somewhat|even|much)\s+)?(?:smaller|less|tighter|narrower|shorter|lower|larger|bigger|longer|wider)"
_NOT = re.compile(rf"\b(?:except(?:ing)?(?:\s+for)?|exceptions?(?:\s+(?:is|are|being|of|for))?\s*[:(]?|exclud(?:e|es|ing)|exempt(?:s|ing)?|other\s+than|outside(?:\s+of)?|besides|(?:apart|aside)\s+from|without|unless"
                  rf"|(?:can|may)\s+be\s+{_SMALLER}|{_SMALLER}\s+(?:{ROOM}\s+)?(?:is|are)\s+(?:fine|ok(?:ay)?|allowed|acceptable|permitted)|skip(?:s|ping)?|ignor(?:e|es|ing)|omit(?:s|ting)?|disregard(?:ing)?|leav(?:e|es|ing)(?:\s+out)?|save\s+for|never\s+mind|forget(?:\s+about)?|(?:not|\w*n['’]t|never)\s+(?:care|worry|worried|bother(?:ed)?|concerned?|interested|look(?:ing)?)\s+(?:about|with|in|at)|not(?:\s+{_PASS_OVER})?|(?:is|are)n['’]t|(?:\w+n['’]t|cannot)\s+{_PASS_OVER}|(but))\s+{_FILL}$", re.I)
_PAST = r"(?:under|below|beneath|over|above|beyond|(?:less|smaller|narrower|shorter|lower|more|larger|bigger|longer|wider|taller|higher)\s+than)"
_ALLOWED_IN = re.compile(rf"\b{_PAST}\s+\d[^.;]*?\b(?:is|are)\s+(?:only\s+|just\s+)?(?:allowed|permitted|acceptable|tolerated|ok(?:ay)?|fine)\s+(?:only\s+)?{_FILL}$", re.I)  # "bedrooms under 130 sf are only allowed in Building D"
_FORBIDS = re.compile(r"\b(?:no|not|none|never|neither|nor)\b|n['’]t\b", re.I)
_TOO = re.compile(r"\b(?:no\s+(?:exceptions?|exemptions?)\s+(?:for|in|on)|(?:do\s+not|don['’]t|never|(?:must|may|should|can)(?:\s+not|n['’]t)|cannot|not)\s+(?:to\s+)?(?:be\s+)?(?:skip|ignor|exempt|exclud|omit|leav|forget|except)\w*(?:\s+out)?|not\s+(?:just|only|merely)|including|(?:that|this|it|which)\s+includes|even|plus|as\s+well\s+as|whether|also\s+(?:appl(?:y|ies)|covers?|includes?|goes|holds?|counts?)(?:\s+(?:to|for))?)\s+(?:(?:the|those|any|all|of|ones|(?:bed|play)?rooms|in|on)\s+)*$|(?:^|[.;,])[^\d.;,]*rooms?\s*(?:,|and|or|&)+\s*(?:the\s+|all\s+)?$", re.I)
_LET_OFF = (r"(?:exempt(?:ed)?|excluded|excused|waived|omitted|ignored|skipped|excepted|left\s+out|(?:an?|the|our)\s+(?:only\s+)?exceptions?|not\s+(?:covered|included|subject|affected|counted|bound|part|held|considered))\b")
EXEMPT = re.compile(  # after the group: "... are exempt", "... need not", "... may be smaller"
    rf"(?:\s+{ROOM}\b)?\s*,?\s*(?:which\s+)?(?:(?:(?:is|are|be|being|remains?|stays?)|(?:can|may|should|will|shall)\s+be)\s+(?:(?:all|both|also|still)\s+)?{_LET_OFF}|(?:is|are)n['’]t\s+(?:covered|included|subject|affected|counted|bound|part|held|considered)\b"
    rf"|need(?:\s+not|n['’]t)\b|do(?:es)?(?:\s+not|n['’]t)\s+(?:need\s+(?:to|it|this|that)|have\s+to|count|apply|matter)\b|gets?\s+(?:a\s+(?:free\s+)?pass|an?\s+(?:exemption|exception|waiver))\b"
    rf"|(?:can|may)\s+(?:skip|ignore|miss|bypass|fall\s+short\s+of)\b|(?:can|may)\s+(?:be|go|drop|dip|fall|measure|have)\s+(?:{_PAST})\s+\d"
    rf"|(?:can|may)\s+be\s+(?:{_SMALLER}|(?:of\s+)?any\s+(?:size|width|area|shape))\b|(?:ha(?:s|ve)|with)\s+no\s+(?:minimum|limit|requirement|such\s+(?:limit|rule|requirement))s?\b|(?:exempt(?:ed)?|excluded|excepted|aside|out|slide|off\s+the\s+hook|not\s+(?:included|counted))\b)", re.I)
_INCLUDED = re.compile(rf"(?:\s+{ROOM}\b)?\s*,?\s*(?:(?:is|are)\s+)?(?:(?:(?:also\s+)?included|too(?!\s+(?:\w+ly\s+)?(?:small|tight|narrow|short|little|big|large|long|wide|tall|high|low|far|few|many|much|close)\b)|as\s+well|alike|likewise)\b|(?:(?:must|may|shall|should|can)\s+not|cannot|\w*n['’]t|not)\s+(?:be\s+)?{_LET_OFF})(?!\s+as\b)", re.I)
_LIKE_THE_REST = re.compile(r"[^.;]*?\b(?:(?:just\s+)?like|as\s+well\s+as|(?:along|together)\s+with|same\b[^.;]*?\bas)\s+(?:(?:every|all|any)\s+(?:the\s+|of\s+the\s+)?|the\s+)(?:others?|rest)\b", re.I)  # "micro bedrooms, like every other bedroom, need ..."
_INSIDE = re.compile(rf"(?:\s+{ROOM}\b)?(?:['’]s?)?,?\s+(?:(?:that|which)\s+(?:are|is)\s+)?(?:(?:in|on|of|at|inside|within|from)\s+)?(?:(?:the|an?|any|every|each|all|those)\s+)*(?:(?:in|on)\s+(?:the\s+)?)?", re.I)  # "micro bedrooms in Building D"


class Mention(NamedTuple):
    """A fact the rule names and the condition it sets."""
    start: int
    end: int
    fact: str
    test: dict[str, Any]
    how: str  # it picks rooms ("only"), leaves them out ("not", or "but" when they may have a limit of their own), or is only said to be included ("too")
    link: str  # to the one before: a "list" ("A1 and D"), the same rooms narrowed further ("inside": "micro bedrooms in D"), or ""


def shorten(text: str) -> str:
    for pattern, short in _SHORTER: text = pattern.sub(short, text)
    text = _BARE.sub(lambda m: f"{m[1] or ''}@building {m[2] or m[3]}", text)
    while (longer := _NEXT_IN_LIST.sub(r"\1@\2 \3", text)) != text: text = longer  # "@level 3, 4 and 5"
    return text


def mentions(text: str) -> list[Mention]:
    """Every fact the text names, in order."""
    chains: list[list[Mention]] = []  # groups named in one breath are meant alike: "except micro bedrooms and Building D"
    for m in NAMED.finditer(text):
        try: value = tidy({"metric": m[1], "value": m[2]})["value"]
        except ValueError: continue  # someone typed "@level x"
        lead, tail, op = text[:m.start()], text[m.end():], "=="
        for words, sign in _BEFORE:
            if m[1] in ("level", "home_bedrooms") and (said := re.search(rf"\b(?:{words})\s+(?:the\s+)?$", lead, re.I)): lead, op = lead[:said.start()], sign
        if op == "==" and m[1] in ("level", "home_bedrooms") and (said := _AFTER.match(tail)): op = ">=" if said[1] or "+" in said[0] else "<="
        test = {"metric": m[1], "op": op, "value": value}
        if m[3] and m[1] in ("level", "home_bedrooms"): test = {"all_of": [{**test, "op": ">="}, {"metric": m[1], "op": "<=", "value": tidy({"metric": m[1], "value": m[3]})["value"]}]}
        before = chains[-1][-1] if chains else None
        between, link = lead[before.end:] if before else "", ""
        if before and re.fullmatch(rf"(?:\s+{ROOM}\b)?{LIST}(?:(?:the|all|any|every|those|ones|also|even|{ROOM})\s+)*(?:(?:in|on)\s+(?:the\s+)?)?", between, re.I) and (m[1] == before.fact or re.search(r"\b(?:and|or)\b|&", between, re.I)): link = "list"
        elif before and _INSIDE.fullmatch(between): link = "inside"
        how = before.how if link else "too" if _TOO.search(lead) else "not" if _ALLOWED_IN.search(lead) else "only" if not (no := _NOT.search(lead)) or no[1] and not lead[:no.start()].strip() else "but" if no[1] else "not"
        mention = Mention(m.start(), m.end(), m[1], test, how, link)
        if link: chains[-1].append(mention)
        else: chains.append([mention])
    for chain in chains:
        off, start = EXEMPT.match(text, chain[-1].end), max(text.rfind(mark, 0, chain[0].start) for mark in ".;") + 1
        if off and re.search(rf"\b{_PAST}\s+\d$", off[0], re.I) and _FORBIDS.search(text, start, chain[0].start): off = None  # "no micro bedroom may be under 110 sf"
        later = "not" if off else "too" if _INCLUDED.match(text, chain[-1].end) or _LIKE_THE_REST.match(text, chain[-1].end) else None
        if later and chain[0].how in ("only", "but"): chain[:] = [m._replace(how=later) for m in chain]
    return [m for chain in chains for m in chain]


def plain(text: str) -> str:
    return re.sub(r"@\w+ ", "", text).strip()
