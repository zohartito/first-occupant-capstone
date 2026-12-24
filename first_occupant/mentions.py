"""The rooms, homes, floors and buildings a rule names, read from its own words without the AI (<=250 lines)."""
from __future__ import annotations

import re
from typing import Any, Iterator

from .conditions import numbers, tidy

FLOOR = r"(?:floors?|levels?|storeys?|stor(?:y|ies))"
HOMES = r"(?:homes?|units?|apartments?|flats?|dwellings?)"
ROOM = r"(?:(?:bed|play)?rooms?|" + HOMES[3:]
_BED = r"[\s-]*(?:bed(?:room)?s?|br|b)\b"
LIST = r"\s*(?:,|and\b|or\b|to\b|through\b|&|/|-)+\s*(?:the\s+)?"
_ORDINAL = r"(?:\d{1,2}(?:st|nd|rd|th)|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|ground|top|highest|bottom|lowest)"
UNIT = r"\s*(?:sf|sq|square|ft|feet|foot|m2|m²|m\b|cm|mm|in\b|inch|%|percent|['’′\"″])"
_AMOUNT = r"(\d[\d,]*(?:\.\d+)?)\s*(sf\b|sq(?:uare)?\.?\s*(?:ft|feet|foot|m(?:et(?:er|re)s?)?)\b|ft\b|feet\b|m2\b|m²|cm\b|mm\b|m\b|in(?:ch(?:es)?)?\b|%|percent\b)"
_SHORTER = [(re.compile(pattern, re.I), short) for pattern, short in (  # "the third floor" -> "the @level third", "two-bedroom homes" -> "@home_bedrooms 2 homes"
    (r"[–—]", "-"),
    (r"\bw/o\b", "without"), (r"\bw/\s*", "with "),
    (r"\b(does|do|did|is|are|was|were|has|have|had|could|would|should|must|ca|wo)nt\b", r"\1n't"),
    (rf"(\d),(\d{{1,2}})(?={UNIT})", r"\1.\2"),  # "2,9 m"
    (r"\b(min|max)\.(?=\s+(?-i:[a-z0-9]))", r"\1"),
    (rf"\b(?:(?:between|from|within|of)\s+)?(?<![\w@.,-])(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)(?={UNIT})(\s*[^\s\d.,;:)]+)",  # "110-170 sf"
     lambda m: f"at least {m[1]}{m[3]} and at most {m[2]}{m[3]}" if float(m[1]) < float(m[2]) else m[0]),
    (rf"(?<![\w@.,-])(\d+(?:\.\d+)?)(?={UNIT})(\s*[^\s\d.,;:)]+)\s+to\s+(\d+(?:\.\d+)?)(?={UNIT})(\s*[^\s\d.,;:)]+)",  # "2.7 m to 3.6 m"
     lambda m: f"at least {m[1]}{m[2]} and at most {m[3]}{m[4]}" if float(m[1]) < float(m[3]) else m[0]),
    (rf"\b(?:between|from|within)\s+{_AMOUNT[:-1]})?\s+(?:and|to)\s+{_AMOUNT}", lambda m: f"at least {m[1]} {m[2] or m[4]} and at most {m[3]} {m[4]}"),
    (r"\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b", lambda m: str(numbers[m[1].lower()])),
    (r"\b(?:home\s+)?((?:A1|D)-L\d+-\d+)(?:-\d+B)?\b", r"@home \1"),
    (r"\bmicro(?:[\s-]*(?:bed)?rooms?|s)?\b", "@room micro"),
    (r"\b(?:main|primary|master|principal)\s+bed(?:room)?s?\b", "@room main"),
    (r"\b(?:second|secondary|2nd)\s+bed(?:room)?s?\b", "@room second"),
    (rf"\b({_ORDINAL})(?=(?:{LIST}{_ORDINAL})*[\s-]+{FLOOR}\b)(?:[\s-]+{FLOOR}\b)?", r"@level \1"),
    (rf"(?<!@level )\b({_ORDINAL})(?=\s+(?:and|or)\s+(?:up|above|higher|over|below|lower|down|under)\b)", r"@level \1"),  # "4th and up"
    (rf"(?<![\w-])(?:{FLOOR}|L)[\s-]*(\d{{1,2}})\b(?![.,]?\d|{UNIT})", r"@level \1"),
    (rf"\b([1-5])-?BR?(?=(?:{LIST}[1-5]-?BR?)*[\s-]+(?:bed|play)?rooms?\b)", r"@home_bedrooms \1"),  # "2B bedrooms", "in the 2Bs", "in a 3B"
    (r"\b([1-5])-?BR?['’]?s\b", r"@home_bedrooms \1"),
    (rf"\b((?:in|of|for|inside|within)\s+(?:(?:an?|the|any|all|every|each)\s+)?)([1-5])-?BR?\b(?!\s*\+|{LIST}|[\s-]+(?:{HOMES}|or\b|and\b))", r"\1@home_bedrooms \2"),
    (rf"\b([1-5])(?:\s*\+{_BED}|[\s-]+or[\s-]+more{_BED}|{_BED}(?:\s*\+|[\s-]+(?:or|and)[\s-]+(?:larger|bigger|more|up)\b))(?=[\s-]+{HOMES}\b)", r"@home_bedrooms \1+"),
    (rf"\b([1-5]){_BED}(?=(?:{LIST}[1-5]{_BED})*[\s-]+{HOMES}\b)", r"@home_bedrooms \1"),
    (rf"\b([1-5])-?(?=(?:{LIST}[1-5]-?)*{LIST}(?:@home_bedrooms\s|[1-5]{_BED}))", r"@home_bedrooms \1"),
    (rf"\b{HOMES}\s+(?:with|having|of|that\s+have)\s+((?:at least|at most|more than|fewer than|less than|up to)\s+)?(?:only\s+|exactly\s+|just\s+)?([1-5])(\s*\+|\s+or\s+(?:more|fewer))?((?:{LIST}[1-5])*)\s+bed(?:room)?s?\b",
     lambda m: f"homes {m[1] or ''}@home_bedrooms {m[2]}{m[3] or ''}{m[4]}"),
    (r"\b(?:(?:building|bldg|tower)s?\s+)?A\.?1\b(?!-L\d)", "@building A1"),
    (r"\b(?:(?:building|bldg|tower)|(parcel))s?\s+D\b", lambda m: f"{m[1] or ''} @building D"),
)]
_BARE_D = re.compile(r"\b((?:[Ii]n|[Aa]t|[Ff]or|[Ii]nside|[Ww]ithin|of|and|or|not)\s+)D\b(?!-L\d)|(?<!@building )\bD(?=['’]s\b|\s+(?:only|building|" + ROOM[3:] + r"\b)")
_NEXT_IN_LIST = re.compile(rf"(@(level|home_bedrooms) \w+(?:\s*(?:,|and\b|or\b|&|/)+\s*(?:the\s+)?))(\d{{1,2}})\b(?![.,]?\d|{UNIT}|{_BED})")
NAMED = re.compile(r"@(home_bedrooms|home|level|building|room) ((?<=@home )[\w-]+|\w+)(?:\s*(?:to|through|-)\s*(?:the\s+)?(?:@\1\s+|L)?(\d{1,2}(?:st|nd|rd|th)?|top)\b)?")
_BEFORE = (("more than|above|over|beyond|higher than|larger than", ">"), ("fewer than|less than|below|under|lower than|smaller than", "<"),
           ("at least|from|starting (?:at|on|from)", ">="), ("at most|up to|no higher than", "<="))
_AFTER = re.compile(rf"(?:\s*\+|(?:[\s-]*(?:{FLOOR}|{ROOM}))?,?\s*(?:and|or)\s+(?:(up|above|higher|over|more|larger|bigger)|below|lower|down|under|fewer|smaller)\b(?!\s+(?:the\s+)?\d))", re.I)
_NOT = re.compile(r"\b(?:except(?:ing)?(?:\s+for)?|exclud(?:e|ing)|other\s+than|not|outside(?:\s+of)?|besides|(?:apart|aside)\s+from|without|(but))\s+"
                  rf"(?:(?:the|those|any|all|an?|in|on|for|of|that|are|is|ones?|parcel|{ROOM})\s+)*$", re.I)
_TOO = re.compile(r"\b(?:including|even|plus|as\s+well\s+as|whether|both)\s+(?:(?:the|those|any|all|in|on)\s+)*$|rooms?\s*(?:,|and|or|&)+\s*(?:the\s+|all\s+)?$", re.I)


def shorten(text: str) -> str:
    for pattern, short in _SHORTER: text = pattern.sub(short, text)
    text = _BARE_D.sub(lambda m: f"{m[1] or ''}@building D", text)
    while (longer := _NEXT_IN_LIST.sub(r"\1@\2 \3", text)) != text: text = longer  # "@level 3, 4 and 5"
    return text


def mentions(text: str) -> Iterator[tuple[int, int, str, dict[str, Any], str]]:
    """Every fact the text names: where, which, the condition it sets, and whether it is meant ("only"), left out ("not", or
    "but" when it may have a limit of its own) or just mentioned as included ("too")."""
    fact, end, how = "", 0, ""
    for m in NAMED.finditer(text):
        try: value = tidy({"metric": m[1], "value": m[2]})["value"]
        except ValueError: continue  # someone typed "@level x"
        lead, tail, op = text[:m.start()], text[m.end():], "=="
        for words, sign in _BEFORE:
            if m[1] in ("level", "home_bedrooms") and (said := re.search(rf"\b(?:{words})\s+(?:the\s+)?$", lead, re.I)): lead, op = lead[:said.start()], sign
        if op == "==" and m[1] in ("level", "home_bedrooms") and (said := _AFTER.match(tail)): op = ">=" if said[1] or "+" in said[0] else "<="
        if not (m[1] == fact and re.fullmatch(LIST, text[end:m.start()])):  # the next one in a list is meant like the one before
            how = "too" if _TOO.search(lead) else "only" if not (no := _NOT.search(lead)) else "but" if no[1] else "not"
        fact, end = m[1], m.end()
        test = {"metric": fact, "op": op, "value": value}
        if m[3]: test = {"all_of": [{**test, "op": ">="}, {"metric": fact, "op": "<=", "value": tidy({"metric": fact, "value": m[3]})["value"]}]}
        yield m.start(), end, fact, test, how


def plain(text: str) -> str:
    return re.sub(r"@\w+ ", "", text).strip()
