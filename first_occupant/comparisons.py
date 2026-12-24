"""The limits in a rule, read from its own words without the AI: which way each one points, and whether a room has to meet them
all or only one (<=250 lines).

"I can't tell" (None) is always a fine answer here: the AI's reading then stands. A wrong answer would turn a good check around.
"""
from __future__ import annotations

import math
import re
from typing import Any, Iterator, NamedTuple

from .conditions import groups
from .mentions import plain
from .questions import as_rule
from .units import amounts
from .wording import clause

# ---------- the limits: "at least 120", "120 sf or more", "a queen bed", or just "120 sf" ----------
NUMBER = r"\d[\d,]*(?:\.\d+)?"
_NOT_A_LEVEL = r"(?<![\w@.,-])(?<!@level )(?<!@home_bedrooms )"
_THAN = r"\s+(?:th[ae]n\s+|or\s+equal\s+to\s+|of\s+|the\s+|a\s+|about\s+)*"  # "less then" and "less of" are common slips
_MORE = r"(?:more|greater|larger|bigger|wider|longer|taller|higher|deeper|further|farther)"
_LESS = r"(?:less|fewer|smaller|narrower|shorter|lower|shallower|tighter)"
_OF_WHAT = rf"\b(?:\s+(?!(?:and|or|but|with|per|for|in|on)\b)[a-z][\w-]*){{0,5}}?(?:{_THAN}|\s*[:=]\s*)"  # "min dimension of 9 ft", "maximum height: 75 ft"
_INCHES = r"(?:(?:['’′]|\s*(?:ft|feet|foot)\b\.?)\s*-?\s*\d+(?:\s*[¼½¾⅛⅜⅝⅞]|\s+\d/\d+)?\s*(?:[\"”″]|in\b|inch(?:es)?\b))?"  # the rest of 10'-6"
_PAST = rf"\b(?:(?P<up1>{_MORE}(?=\s+(?:th[ae]n|of)\b)|over|above|beyond|past|exceed(?:s|ed|ing)?)|{_LESS}(?=\s+(?:th[ae]n|of)\b)|under|below|short(?=\s+of\b))\b{_THAN}"  # going past a number
COMPARED = (rf"(?:(?P<past>{_PAST})|(?P<up2>\b(?:at\s*least|starts?\s+at|(?:can|may|could)\s+(?:go|be|get|drop|come|shrink)\s+down\s+to|as\s+(?:small|low|narrow|short|little)\s+as)\b{_THAN}|\bmin(?:imum)?{_OF_WHAT}|[>≥]=?\s*)"
             rf"|\b(?:within|up\s+to|at\s*most|tops?\s+out\s+at|capped\s+at|limited\s+to|as\s+(?:large|big|high|wide|long|much)\s+as)\b{_THAN}|\b(?:max(?:imum)?|cap|(?<!the )(?<!a )limit(?=\s+(?:the|every|each|all|any)\b)(?:\s+[a-z][\w-]*){{0,4}}?){_OF_WHAT}|[<≤]=?\s*)(?P<number>{NUMBER})"
             rf"|{_NOT_A_LEVEL}(?P<earlier>{NUMBER}){_INCHES}(?:\s*(?:sf|ft|m2|m²|m|['’′\"″])?\s*(?P<plus>\+)|\s*(?:(?!(?:and|or|but|with|an?|the|each|every|that|which|its?|at|as)\b)[^\s\d.;,]+\s+){{0,5}}?"
             rf"(?:(?:or|and)\s+(?:(?P<up3>{_MORE}|above|over|up|better)|(?:{_LESS}|below|under))|(?P<up4>min(?:imum)?)|max(?:imum)?)\b(?!\s+(?:than\s+)?[\d@]))")
BEDS = {"queen_fits": ("queen", "a queen bed"), "two_singles_fits": ("singles", "two single beds")}
BED = r"(?P<queen>\bqueen\b)|(?P<singles>\b(?:(?:2|pair\s+of)[\s-]+)?(?:singles|twins)\b|\b(?:2|pair\s+of)[\s-]+(?:single|twin)\b|\b(?:single|twin)(?:[\s-]*sized?)?\s+beds?\b)"
_BARE = rf"{_NOT_A_LEVEL}(?<!\d['’′])(?<!\d['’′] )(?<!\dft )(?<!\d ft )(?<!\d feet )(?<!\d foot )(?P<bare>{NUMBER})(?=\s*-?\s*(?:sf|sq|ft|feet|foot|m2|m²|cm|mm|m\b|inch|['’′\"″]))"
LIMIT = re.compile(f"{COMPARED}|{BED}|{_BARE}", re.I)

# ---------- the words around them ----------
_NOT = r"(?:\bnot|n[’']t|\bnever|\bcannot)"
_NOT_JUST_BEFORE = re.compile(rf"(?:{_NOT}|\bno|\bnor|\bneither|\bwithout|\black(?:s|ing)?|\bmiss(?:es|ing)?)\s+(?:(?:be|been|have|has|is|are|measure|drop|dip|sink|shrink|fall|go|get|come|end|run|leave|reach|hit|meet|offer|provide|give|to|in|up|out|any|it|them|even|ever|an?|the|its|full)\s+){{0,4}}$", re.I)
_NO_ROOM_FOR = re.compile(rf"(?:(?:{_NOT}|\bno\s+(?:room|space)\s+for|\bunable\s+to|\btoo\s+(?:small|tight|narrow|short|little)\s+(?:for|to)|\bwithout|\bfails?\s+to|\black(?:s|ing)?|\bneither|\bnor)\s+"
                          r"(?:(?:be|able|to|have|has|enough|any|room|space|for|really|comfortably|even|take|fit|hold|accept|accommodate|contain|support)\s+){0,5}(?:(?:an?|the|both|either|at\s+least|1)\s+){0,2}|\bno\s+)$", re.I)
_WONT_FIT = re.compile(rf"(?:[\s-]*sized?)?(?:\s+beds?)?\s+(?:\w*{_NOT}|(?:can|will|do|does|would|could)\s+not)\s+(?:\w+\s+)?(?:fit|work|go)\b", re.I)
_ROOMS = r"(?:(?:bed|play|bd)?roo?ms?|bdrms?|brs?|homes?|units?|buildings?|spaces?(?!\s+for\b)|ones?|1(?=\s+(?:that|which|whose|where)\b)|those|anything|everything|any|@room\s+\w+)"
_DEMANDS = re.compile(r"\b(?:must|shall|should|needs?|ha(?:s|ve)\s+to|ought|requires?|wants?|supposed)\b", re.I)
_VERB = re.compile(rf"{_DEMANDS.pattern}|\b(?:may|can(?:not|['’]t)?|could|will|won['’]t|ha(?:s|ve)|is|are|isn['’]t|aren['’]t|be|gets?|goes?|fits?|takes?|holds?|works?|pass(?:es)?|keep|give|provide|leave|make)\b", re.I)
_PROHIBITS = re.compile(r"\b(?:can(?:not|['’]t)|(?:may|must|should|shall|could|will|might)(?:\s+not|n['’]t)|won['’]t)\b", re.I)
_NEEDS = re.compile(rf"{_DEMANDS.pattern}(?:.*\b(?:be|have|clear|offer|provide|get|reach|hit|measure|either|both|an?|the|of|about|around|roughly))?\s*$|^\W*(?:please\s+)?(?:provide|ensure|maintain)\s+$", re.I)  # "needs 130 sf" means at least
_THE_MOST = re.compile(r"\b(?:longest|largest|biggest|widest|tallest|highest|deepest|farthest|furthest|walk|distance|height)\b|^[^.;\d]*\b(?:max|most|limit|cap)", re.I)  # "the longest walk must be 200 ft" does not
_NOT_THOSE = re.compile(rf"\b(?:except(?:ing)?(?:\s+for)?|exclud(?:e|ing)|other\s+than|not|outside(?:\s+of)?|besides|(?:apart|aside)\s+from|but)\s+(?:(?:the|those|any|all|an?|in|on|for|of|that|are|is|ones?|{_ROOMS})\s+)*@\w+\s+[\w-]+", re.I)  # "all bedrooms except the micro ones"
_FLAGS = re.compile(r"\b(?:flag|reject|highlight|mark|warn|call\s+out|kick\s+out|throw\s+out|send\s+back|rule\s+out)\b|(?:\b(?:(?:kick|throw|toss|send|hand|push|knock|bounce|turn|weed|cross|strike|filter)\s+(?:out|back|away|down|off)"  # these only
                    r"|refuse|remove|drop|scrap|toss|discard|decline|deny|dismiss|redo|veto|ban|disallow)|^\W*(?:please\s+)?(?:block|bar|bounce|circle|tag))"  # with rooms after them: "drop the minimum" and "the refuse room" throw nothing out
                    r"(?=\s+(?:(?:any|all|every|each|of|the|these|those|our|an?|new|small\w*|tiny|narrow\w*|tight|undersized)\s+)*(?:(?:bed|play|bd)rooms?|(?<!refuse )rooms?|bdrms?|brs?|homes?|units?|ones?|1|those|(?:any|every)thing|@room\s+\w+)\b)", re.I)
_TURNS = (_FLAGS, *(re.compile(pattern, re.I) for pattern in (  # each one makes the words after it describe what fails
    r"\b(?:fails?|avoid|prohibit|forbid|violat\w*|disqualif\w*)\b", r"\b(?:neither|unless)\b",
    r"(?:^|[,;:]\s*|@\w+\s+[\w-]+\s+|\b(?:and|but|or|be|that|ensure|sure|is|are|want|accept|allow)\s+)(?:no|none|nothing|nobody|not\s+(?:a\s+single|1))\b|\b(?:under\s+no\s+circumstances?|in\s+no\s+case)\b",
    rf"{_NOT}\s+(?:be\s+)?(?:have|contain|include|allow(?:ed)?|accept(?:able)?|permit(?:ted)?|provide|use|want|let|ok(?:ay)?|fine|compliant)\b")))
_TOO_SMALL = re.compile(r"\b(?:unacceptable|non-?compliant|inadequate|illegal|a\s+problem|too\s+(?:small|big|large|narrow|tight))\b", re.I)  # "flag the ones that are too small (under 120 sf)" says it once
_LACKS = re.compile(r"(?:\b(?:miss(?:es|ing)?|(?<!under )(?<!below )(?<!above )(?<!over )(?<!than )(?<!least )(?<!most )neither|(?P<nor>nor)|without|lack(?:s|ing)?|ha(?:s|ve)\s+no)|(?:\bdo(?:es)?\s+not|\bdo(?:es)?n['’]t)\s+(?:even\s+)?(?:have|get|reach|meet|offer|provide|hit|give))\s+(?:(?:an?|the|its|even|full)\s+)*$", re.I)  # "has neither 140 sf nor ..."
_UNCLEAR = re.compile(rf"\b(?:nor|except|otherwise|until|without|instead|list|find|show|report|identify|count|exclude|skip|ignore|which|whether|worried|tell\s+me|let\s+me\s+know|(?:check|look|watch|search|scan)(?:\s+out)?\s+for"
                      rf"|(?:is|are)\s+there|do(?:es)?\s+any|how\s+many|outside|no|none|nothing)\b|{_NOT}", re.I)
_KNOWN_START = re.compile(rf"^\W*(?:$|(?:set|raise|lower|drop|increase|reduce|change|relax|move)\s+(?:the|our|its)\s+$|{_ROOMS}\b|(?:nominal|clear|net|free|floor|area|size|width|length|short\w*|long\w*|small\w*|large\w*|either|after|every|each|all|the|an?|both|only|for|in|on|at|of|with|new|micro|main|second|its?|their|there|we|i|you|they|please|make|ensure|keep|check|verify|provide|give|building|if|when|where|min|max)\b|@|\d)", re.I)
_IF = re.compile(r"\b(?:if|when(?:ever)?(?!\s+measured)|where(?:ver)?|once)\b|^\W*(?:should|were)\s+(?:an?|any|the|its?)\b", re.I)
_THE_REASON = re.compile(r"\b(?:so(?:\s+that)?|because|since|enough|sized|meant|intended|designed)\s+(?:\w+\s+){0,3}$", re.I)  # "130 sf, so that a queen bed fits"
_NOT_ASKED = re.compile(rf"(?:[\s-]*sized?)?(?:\s+beds?)?\s+(?:(?:is|are)\s+)?(?:optional\b|\w*{_NOT}\s+(?:an?\s+)?(?:alternative|needed|required|necessary|matter)\b)", re.I)
_AS_LONG_AS, _UNLESS = re.compile(r"\b(?:as|so)\s+long\s+as\b|\bprovid(?:ed|ing)\b", re.I), re.compile(r"\b(?:unless|except)\b", re.I)
_MAY_BE = re.compile(r"\b(?:may|can|could|might|(?:is|are|be)\s+(?:ok(?:ay)?|fine|allowed|acceptable))\s+(?:(?:to|be|go|have|get|drop|dip|measure|at|with)\s+){0,3}$", re.I)
_PASSES = re.compile(r"\b(?:pass(?:es)?|ok(?:ay)?|fine|acceptable|allowed|good|valid|compl(?:y|ies|iant)|meets?|counts?|works?|only|enough)\b", re.I)
_THEN_FAILS = re.compile(rf"^(?:(?!\b(?:or|otherwise|else|if|unless|except|so|less|more|smaller|larger|bigger|{_ROOMS[3:-1]})\b)[^.;\d])*?(?:{_NOT}\s+(?:be\s+|going\s+to\s+)?(?:allowed|permitted|acceptable|ok(?:ay)?|enough|good|fine|pass|work|comply|do|count|cut\s+it)"
                         r"|\bfail(?:s|ure)?|\bno[\s-]go|(?:[=:]|[-=]>|→)\s*(?:flag(?:ged)?|reject(?:ed)?|no)|\b(?:is|are|be|gets?)\s+(?:rejected|flagged|unacceptable|unusable|illegal|out|a\s+problem|a\s+(?:red\s+)?flag|too\s+(?:small|big|large|narrow|tight)))\b", re.I)
_THEN_PASSES = re.compile(r"^[^.;\d]*?\b(?:(?:is|are)\s+(?:ok(?:ay)?|fine|good|acceptable|allowed)|pass(?:es)?|qualif(?:y|ies))\b(?!\s+(?:only|if|when|as|provided))", re.I)
_FLAG_IT = re.compile(r"\b(?:flag|reject)\s+(?:it|them|that|the)\b|\b(?:it|they|that)(?:['’]s|\s+(?:is|are|gets?))?\s+(?:fails?|flagged|rejected|out)\b|\b(?:tell|warn|alert|notify)\s+me\b|\blet\s+me\s+know\b", re.I)
_IF_NOT = re.compile(r"\b(?:otherwise|if\s+not|or\s+else|failing\s+that|alternatively|else)\b", re.I)
_EITHER = re.compile(rf"\bor\b(?!\s+(?:{_MORE[3:-1]}|{_LESS[3:-1]}|above|over|up|below|under|so|{_ROOMS[3:-1]})\b)|\b(?:either|neither|nor|unless|except|(?:one|1|any)\s+of)\b|{_IF_NOT.pattern}", re.I)

NAMES_IT = re.compile(r"(?:\s+and\s+(?:an?|1|3)\s+(?:half|quarter|eighth)s?)?(?:\s*(?!(?:and|or|but|for|of|in|on|per|with|to|at|clear)\b)[^\s.,;:]+(?=[\s.,;:]|$)){0,3}", re.I)  # "exactly 3" -> "home types"


class _Said(NamedTuple):
    """One limit, as the rule's words put it."""
    amounts: list[float]
    bed: str | None  # the field, when it is about a bed instead of a number
    up: bool | None  # "at least", "over", "fits"; None for a bare "120 sf"
    negated: bool  # "not under 120", "can't fit a queen"
    role: str | None  # it "asks" for something, describes a room that "fails", or only "picks" which rooms the rest is about
    link: str | None  # to the limit before it: "and", "or", "all" (each stands on its own) or "either"
    words: str | None  # a bed, or a bare "120 sf", as the rule says it

    @property
    def more_passes(self) -> bool | None:
        """Whether a bigger room, or one where the bed fits, is the one that passes. Rooms that aren't picked pass too."""
        return None if self.up is None or self.role is None else self.up ^ self.negated ^ (self.role != "asks")

    @property
    def one_enough(self) -> bool | None:
        """Whether a room that meets only one of the two passes. Flagging "A and B" lets through a room that avoids either."""
        if self.link in ("all", "either"): return self.link == "either"
        return None if self.link is None or self.role is None else (self.link == "or") ^ (self.role != "asks")


def limits_said(text: str) -> list[_Said]:
    out: list[_Said] = []
    for sentence in re.split(r"(?<=[.!?;])\s+", text):
        own = not re.match(r"\W*(?:then|it|they|these|those|in\s+(?:that|this)\s+case|if\s+so)\b", sentence, re.I) and bool(out) and out[-1].role is not None
        for i, said in enumerate(_in_sentence(sentence)):
            if not i and out: said = said._replace(link=("either" if _DEMANDS.search(sentence) else None) if _IF_NOT.search(sentence) else "all" if own else None)
            out.append(said)
    return out


_LET_OFF = re.compile(r"\b(?:do(?:es)?(?:n[’']t|\s+not)\s+(?:have|need)|need(?:n[’']t|\s+not))\s+(?:to\s+)?(?:meet|follow|satisfy|pass|obey|comply\s+with)\s+(?:this|that|it|the\s+(?:rule|limit|minimum|requirement))\b", re.I)


def _in_sentence(sentence: str) -> list[_Said]:
    """The limits of one sentence in order, each read from the words between it and the one before."""
    sentence, trusted = as_rule(_LET_OFF.sub(" ", sentence))  # who is let off is for which_rooms; it doesn't turn the limit around
    found, out = [*LIMIT.finditer(sentence)], []
    if not found: return []
    tail, end, part = sentence[found[-1].end():], 0, 0  # part: the limit this part of the sentence began with
    settled = bool(_THEN_FAILS.match(tail) or _THEN_PASSES.match(tail))
    def fail_so_far() -> None: out[part:] = [s if s.role is None else s._replace(role="fails") for s in out[part:]]  # "bedrooms under 120 sf are not allowed"
    for n, m in enumerate(found):
        lead, rest, past = sentence[end:m.start()], sentence[m.end():], bool(m["past"])
        bed = next((metric for metric, (name, _) in BEDS.items() if m[name]), None)
        if verdict := _THEN_FAILS.match(lead) if n else None: fail_so_far(); lead = lead[verdict.end():]
        no = (_NO_ROOM_FOR if bed else _NOT_JUST_BEFORE).search(lead)
        who, negated = lead[:no.start()] if no else lead, bool(no or bed and _WONT_FIT.match(sentence, m.end()))
        stated = settled or bool(no and _PROHIBITS.search(lead) and not re.search(r"\b(?:that|which|whose|where)\b", who, re.I))  # "can't be under 9 ft wide" says it all
        ors, ands = (bool(re.search(rf"\b(?:{words})\b", lead, re.I)) for words in ("or", r"and|but|while|yet|with|plus|also|nor|that|which|having|as\s+well"))
        link = "or" if ors and not re.search(r"\band\b", lead, re.I) else "and" if (ands or re.search("[&+]", lead)) and not ors else None
        before, own = out[-1].role if out else None, bool(_DEMANDS.search(who) or any(turn.search(who) for turn in _TURNS))
        if n and re.search(r"\bnor\b", lead, re.I):  # "no bedroom under A, nor over B": the second is meant like the first
            role, negated = before, out[-1].negated if not bed or no and no[0][:3].lower() == "nor" else negated
            link = None if role is None else "and" if out[-1].negated else "or" if role == "fails" else "either"
        elif n and _UNLESS.search(who): role, link, part = "asks", "either", n
        elif not n or verdict: role, link, part = _opening(who, rest, past, bed, negated, stated), "all" if n and before else None, n
        elif before == "picks" and (own or _PROHIBITS.search(lead) and not re.search(r"\b(?:and|or|that|which|where)\b", lead, re.I) or _IF.search(who) or _AS_LONG_AS.search(who) or re.search(r"[,:]|\bthen\b", lead) and not ((past or negated) and _DEMANDS.search(rest))):
            role, link, part = "fails" if (fails := _describes_failing(who, True)) else None if fails is None else "asks", "either", n  # "bedrooms under 120 sf must fit two singles"
            if role != "asks": link = None
        elif before == "fails" and _IF.search(who): role, link = "fails", None if own else link or "and"
        elif before == "asks" and _AS_LONG_AS.search(who): role, link = "asks", "and"
        elif before == "asks" and _IF.search(who) and not _IF_NOT.search(who): role, link = ("picks", "either") if n == 1 == len(found) - 1 and _DEMANDS.search(sentence[:end]) and not ors else (None, None)  # "must fit two singles if it is under 120 sf"
        elif own:  # a demand of its own: "... and must fit a queen", "... and flag any under 9 ft"
            fails = _describes_failing(_IF_NOT.sub(" ", who), True); role, part = None if fails is None else "fails" if fails else "asks", n
            link = None if None in (before, role) else "either" if role == before == "asks" and (_IF_NOT.search(who) or link == "or") else "all"
        elif re.search(rf"\b{_ROOMS}\b", who, re.I):  # "flag bedrooms under 120 sf and any under 9 ft wide"
            if before == "fails": role, link = before, "all"
            else: role, link, part = _opening(who, rest, past, bed, negated, stated), "or" if link == "or" else "all" if before else None, n
        elif before is None or _UNCLEAR.search(who): role = link = None
        else:
            role = before
            if re.search(r"[,;]\s*(?:but|while|whereas)\b", lead, re.I) and _VERB.search(sentence[:end]): part = n  # "needs 115 sf, but one under 8 ft wide fails"
            if out[-1].negated and not no and link and not re.search(r"\b(?:is|are|has|fits|takes|needs|measures)\b", lead, re.I):  # one "not" for both: "must not be under 120 or over 200"
                if re.search(r"\b(?:have|fit|take|hold)\b", lead, re.I) and not _PROHIBITS.search(sentence[:end]): role = link = None  # "that don't fit a queen or have under 120 sf"
                else: negated, link = True, None if re.search(r"\b(?:lack|miss)", sentence[:end], re.I) else "and" if link == "or" else "or" if role == "fails" else None  # "that lack A or B": one of them, or both?
        at = m.start(next((g for g in ("number", "earlier", "bare") if m[g]), 0))
        up = bool(bed or any(m[f"up{i}"] for i in (1, 2, 3, 4)) or m["plus"])
        short = _LACKS.search(lead) if negated else None
        if m["bare"]: up = True if (short and (not short["nor"] or n and out[-1].up) if negated else role == "asks" and _NEEDS.search(who)) and not _THE_MOST.search(who) and not _THE_MOST.match(rest) else None
        if _THE_REASON.search(lead) or _NOT_ASKED.match(rest): role = link = None
        words = BEDS[bed][1] if bed else plain(m[0] + NAMES_IT.match(sentence, m.end())[0]) if m["bare"] else None
        out.append(_Said([] if bed else amounts(sentence, at), bed, up, negated, role, link, words)); end = m.end()
    if _THEN_FAILS.match(tail): fail_so_far()
    if not trusted: out = [s if trusted is None and (s.role == "asks" or bool(found[i]["past"] or s.up is False) != s.negated) else s._replace(role=None, link=None) for i, s in enumerate(out)]
    for i in range(len(out) - 1, 0, -1):  # "A, B or C": the last word joins them all
        if (out[i - 1].role, out[i].role) == ("asks", "fails"): out[i] = out[i]._replace(link="all")  # "needs 115 sf, but one under 8 ft wide fails"
        if out[i].link is None and out[i].role is not None:
            later = out[i + 1].link if i + 1 < len(out) else None
            every = re.search(r"\b(?:all|both)\b", sentence[:found[0].start()], re.I)  # "flag it when all three are true: ..."
            alone = None if _EITHER.search(sentence) else "all" if out[i].role == "asks" else "and" if every else None
            out[i] = out[i]._replace(link=later if later in ("and", "or") else alone)
    for i in range(1, len(out)):  # "at least 130 sf and 10 ft on the short side" asks for at least 10 ft too
        if found[i]["bare"] and out[i].up is None and out[i].role == "asks" == out[i - 1].role and out[i - 1].more_passes and out[i].link in ("and", "or", "all") and not _THE_MOST.search(sentence[found[i - 1].end():found[i].start()]) and not _THE_MOST.match(sentence[found[i].end():]):
            out[i] = out[i]._replace(up=True)
    return out


def _opening(who: str, rest: str, past: bool, bed: str | None, negated: bool, settled: bool) -> str | None:
    """What the first limit of a sentence describes, or the first one in a new part of it. Settled: the sentence ends by saying what passes or fails."""
    fails = _describes_failing(who)
    if fails or _FLAGS.search(who): return None if fails is None else "fails" if fails else "asks"
    if _IF.search(who) and not re.search(rf"\b{_ROOMS}\s+where\b", who, re.I):
        return "asks" if _PASSES.search(who) and fails is not None else "fails" if _FLAG_IT.search(rest) or _THEN_FAILS.match(rest) else "picks" if _DEMANDS.search(rest) else None
    if re.search(r"\bunless\b", who, re.I): return "asks" if fails is False or _FLAG_IT.search(rest) else None  # "unless it is over 120 sf, flag it"
    if past and not negated and _MAY_BE.search(who): return "picks" if (_IF.search(rest) or _AS_LONG_AS.search(rest)) and not _UNCLEAR.search(who) else None  # "may be under 120 sf as long as it fits a queen"
    beside_rooms = re.search(rf"\b{_ROOMS}\b[^,;:]*$", who, re.I) and not _VERB.search(who) or re.search(rf"\b{_ROOMS}\s+(?:that|which|whose|where)\b[^,;:]*$", who, re.I)
    named_first = bed and not negated and re.search(rf"\b{_ROOMS}\s*$", who, re.I)  # "in every bedroom a queen must fit"
    if beside_rooms and not named_first and not settled:  # "bedrooms under 120 sf ...", "a bedroom that fits a queen ..."
        then = rest[re.match(rf"(?:(?!{_VERB.pattern})[^,;:])*", rest, re.I).end():]  # from the first verb, comma or colon on
        if _DEMANDS.match(then) or _PROHIBITS.match(then) or re.match(r"\W*(?:for|in|on|within|at)\b", who, re.I) and _DEMANDS.search(rest) or then[:1] == ":" and LIMIT.search(then): return "picks"
        if past and _VERB.search(rest) or _VERB.match(then): return None
    return None if fails is None else "asks"


def _describes_failing(who: str, going_on: bool = False) -> bool | None:
    if (flag := _FLAGS.search(who)) and _DEMANDS.search(who, flag.end()): return None  # "flag problems: every bedroom needs ..."
    who, turns, alone = _NOT_THOSE.sub(" those ", who), 0, bool(re.search(r"\bunless\b", who, re.I))
    for turn in _TURNS:
        if turn.search(who): turns += 1; who = turn.sub(" ~ ", who)
    if not turns and _TOO_SMALL.search(who): turns, who = 1, _TOO_SMALL.sub(" ~ ", who)
    if alone and turns == 1 or _UNCLEAR.search(who) or not (turns or going_on or _DEMANDS.search(who) or _KNOWN_START.match(who)): return None
    return turns % 2 == 1


# ---------- comparing them with a check ----------
def misread(text: str, spec: dict[str, Any]) -> dict[str, Any] | None:
    """Set when the check seems to turn a limit of the rule around ("no bedroom under 120 sf" is not 120 or less), or to ask for one limit where the rule asks
    for all. This reading can be the wrong one too, so the AI is asked to look again, and its answer to the same "hint" stands."""
    said, flag, tests = limits_said(text), spec.get("mode") == "flag_if", [*_readable(spec)]
    who = "the project" if spec.get("applies_to") == "building" else f"a {spec.get('applies_to')}"
    def about(test: dict[str, Any]) -> list[int]:
        if test["metric"] in BEDS: return [i for i, s in enumerate(said) if s.bed == test["metric"]]
        return [i for i, s in enumerate(said) if any(math.isclose(a, test["value"], rel_tol=2e-4, abs_tol=1e-6) for a in s.amounts)]
    def asks_more(test: dict[str, Any]) -> bool: return bool(test["value"]) == (test["op"] == "==") if test["metric"] in BEDS else test["op"] in (">", ">=")
    def turned_around(test: dict[str, Any]) -> bool:
        if any(t["metric"] == test["metric"] and (t["metric"] in BEDS or t["value"] == test["value"]) and asks_more(t) != asks_more(test) for t in tests): return False  # "one bed or the other, but not both"
        return bool(near := [said[i] for i in about(test)]) and all(s.more_passes is not None and s.more_passes == asks_more(test) ^ (not flag) for s in near)
    if wrong := [test for test in tests if turned_around(test)]:
        less, more = ("false", "true") if wrong[0]["metric"] in BEDS else (f"below {wrong[0]['value']:g}", f"above {wrong[0]['value']:g}")
        passes, fails = (less, more) if asks_more(wrong[0]) == flag else (more, less)
        fixed, change = _turn(spec, wrong, flag), "turn that comparison around"
        if (then := misread(text, fixed)) and then["other"] and "join" in then["error"]: fixed, change = then["other"], f"{change} and {then['change']}"  # "micro bedrooms over 100 sf need 9 ft"
        return _doubt("point the wrong way", f"{who} passes when {wrong[0]['metric']} is {passes} and fails when it is {fails}", change, "which way this limit goes", who, spec, fixed)
    for group, members in groups(spec):
        one_enough = (group == "any_of") ^ flag
        places = sorted(p[0] for t in members if "metric" in t and t in tests and len(p := [i for i in about(t) if said[i].more_passes in (None, asks_more(t) ^ flag)]) == 1)
        for a, b in zip(places, places[1:]):
            if {said[i].one_enough for i in range(a + 1, b + 1)} == {not one_enough}:
                other = "any_of" if group == "all_of" else "all_of"
                return _doubt("join the limits the wrong way", f"{who} that meets one of these limits but misses another {'passes' if one_enough else 'fails'}", f"use {other} instead of {group}",
                              "whether one of these limits is enough", who, spec, {**{k: v for k, v in spec.items() if k != group}, other: spec[group]} if members == spec.get(group) else None)
    return None


def _turn(spec: dict[str, Any], wrong: list[dict[str, Any]], flag: bool) -> dict[str, Any]:
    """The same check with these tests turned around: "at least 130" for "at most 130", or, when it flags, "less than 130" for "more than 130"."""
    if any(spec is test for test in wrong): return {**spec, **({"value": not spec["value"]} if spec["metric"] in BEDS else {"op": ("<" if spec["op"][0] == ">" else ">") + "=" * (not flag)})}
    return {k: [_turn(t, wrong, flag) for t in v] if k in ("all_of", "any_of") else v for k, v in spec.items()}


def _doubt(problem: str, does: str, change: str, unsure: str, who: str, spec: dict[str, Any], other: dict[str, Any] | None) -> dict[str, Any]:
    when = f"{who} {'is flagged' if spec.get('mode') == 'flag_if' else 'passes'} when"
    ways = f"If {when} {clause(spec)}: [this] If {when} {clause(other)}: [other] Which did you mean?" if other else f"The way the AI read it: [this] If that is not what you meant, say it in other words."
    return {"error": f"The AI's check may {problem}, so it was not used.", "if_kept": f"I can't tell {unsure}. {ways}", "other": other, "change": change,
            "hint": f"With this check, {does}. A second reading of the rule's words says the opposite. Read the rule again and decide. If your check is right, send exactly the same one again. If not, {change}."}


def _readable(spec: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """The tests in a check whose direction can be compared with the rule's words."""
    for test in [spec, *(t for _, tests in groups(spec) for t in tests)]:
        if test.get("metric") in BEDS and test.get("op") in ("==", "!=") or "metric" in test and type(test.get("value")) in (int, float) and test.get("op") in (">=", ">", "<=", "<"): yield test
