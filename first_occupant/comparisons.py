"""The limits in a rule, read from its own words without the AI: which way each one points, whether a room has to meet them all
or only one, and which ones no check tested (<=250 lines).

"I can't tell" (None) is always a fine answer here: the AI's reading then stands. A wrong answer would turn a good check around.
"""
from __future__ import annotations

import math
import re
from typing import Any, Iterator, NamedTuple

from .mentions import plain, shorten
from .units import amounts

# ---------- the limits: "at least 120", "120 sf or more", "a queen bed", or just "120 sf" ----------
_NUMBER = r"\d[\d,]*(?:\.\d+)?"
_NOT_A_LEVEL = r"(?<![\w@.,-])(?<!@level )(?<!@home_bedrooms )"
_THAN = r"\s+(?:th[ae]n\s+|or\s+equal\s+to\s+|of\s+|the\s+|a\s+|about\s+)*"  # "less then" and "less of" are common slips
_MORE = r"(?:more|greater|larger|bigger|wider|longer|taller|higher|deeper)"
_LESS = r"(?:less|fewer|smaller|narrower|shorter|lower|shallower|tighter)"
_OF_WHAT = rf"\b(?:\s+(?!(?:and|or|but|with|per|for|in|on)\b)[a-z][\w-]*){{0,5}}?(?:{_THAN}|\s*[:=]\s*)"  # "min dimension of 9 ft", "maximum height: 75 ft"
_PAST = rf"\b(?:(?P<up1>{_MORE}(?=\s+(?:th[ae]n|of)\b)|over|above|beyond|past|exceed(?:s|ed|ing)?)|{_LESS}(?=\s+(?:th[ae]n|of)\b)|under|below|short(?=\s+of\b))\b{_THAN}"  # going past a number
_COMPARED = (rf"(?:(?P<past>{_PAST})|(?P<up2>\b(?:at\s*least|starts?\s+at|as\s+(?:small|low|narrow|short|little)\s+as)\b{_THAN}|\bmin(?:imum)?{_OF_WHAT}|[>≥]=?\s*)"
             rf"|\b(?:within|up\s+to|at\s*most|tops?\s+out\s+at|capped\s+at|limited\s+to|as\s+(?:large|big|high|wide|long|much)\s+as)\b{_THAN}|\b(?:max(?:imum)?|cap){_OF_WHAT}|[<≤]=?\s*)(?P<number>{_NUMBER})"
             rf"|{_NOT_A_LEVEL}(?P<earlier>{_NUMBER})(?:\s*(?:sf|ft|m2|m²|m|['’′\"″])?\s*(?P<plus>\+)|\s*(?:(?!(?:and|or|but|with|an?|the|each|every|that|which|its?|at|as)\b)[^\s\d.;,]+\s+){{0,5}}?"
             rf"(?:(?:or|and)\s+(?:(?P<up3>{_MORE}|above|over|up|better)|(?:{_LESS}|below|under))|(?P<up4>min(?:imum)?)|max(?:imum)?)\b(?!\s+(?:than\s+)?[\d@]))")
_BEDS = {"queen_fits": ("queen", "a queen bed"), "two_singles_fits": ("singles", "two single beds")}
_BED = r"(?P<queen>\bqueen\b)|(?P<singles>\b(?:(?:2|pair\s+of)[\s-]+)?(?:singles|twins)\b|\b(?:2|pair\s+of)[\s-]+(?:single|twin)\b|\b(?:single|twin)(?:[\s-]*sized?)?\s+beds?\b)"
_BARE = rf"{_NOT_A_LEVEL}(?P<bare>{_NUMBER})(?=\s*-?\s*(?:sf|sq|ft|feet|foot|m2|m²|cm|mm|m\b|inch|['’′\"″]))"
_LIMIT, _STATED = re.compile(f"{_COMPARED}|{_BED}|{_BARE}", re.I), re.compile(rf"{_COMPARED}|\b(?:exactly|precisely)\s+(?P<exact>{_NUMBER})", re.I)

# ---------- the words around them ----------
_NOT = r"(?:\bnot|n[’']t|\bnever|\bcannot)"
_NOT_JUST_BEFORE = re.compile(rf"(?:{_NOT}|\bno|\bnor|\bneither|\bwithout|\black(?:s|ing)?)\s+(?:(?:be|been|have|has|is|are|measure|drop|dip|sink|shrink|fall|go|get|come|end|run|leave|to|in|up|out|any|it|them|even|ever)\s+){{0,4}}$", re.I)
_NO_ROOM_FOR = re.compile(rf"(?:(?:{_NOT}|\bno\s+(?:room|space)\s+for|\bunable\s+to|\btoo\s+(?:small|tight|narrow|short|little)\s+(?:for|to)|\bwithout|\bfails?\s+to|\black(?:s|ing)?|\bneither|\bnor)\s+"
                          r"(?:(?:be|able|to|have|has|enough|any|room|space|for|really|comfortably|even|take|fit|hold|accept|accommodate|contain|support)\s+){0,5}(?:(?:an?|the|both|either|at\s+least|1)\s+){0,2}|\bno\s+)$", re.I)
_WONT_FIT = re.compile(rf"(?:[\s-]*sized?)?(?:\s+beds?)?\s+(?:\w*{_NOT}|(?:can|will|do|does|would|could)\s+not)\s+(?:\w+\s+)?(?:fit|work|go)\b", re.I)
_ROOMS = r"(?:(?:bed|play|bd)?roo?ms?|bdrms?|brs?|homes?|units?|buildings?|spaces?(?!\s+for\b)|ones?|those|anything|everything|any|@room\s+\w+)"
_DEMANDS = re.compile(r"\b(?:must|shall|should|needs?|ha(?:s|ve)\s+to|ought|requires?|wants?)\b", re.I)
_VERB = re.compile(rf"{_DEMANDS.pattern}|\b(?:may|can(?:not|['’]t)?|could|will|won['’]t|ha(?:s|ve)|is|are|isn['’]t|aren['’]t|be|gets?|goes?|fits?|takes?|holds?|works?|pass(?:es)?|keep|give|provide|leave|make)\b", re.I)
_PROHIBITS = re.compile(r"\b(?:can(?:not|['’]t)|(?:may|must|should|shall|could|will|might)(?:\s+not|n['’]t)|won['’]t)\b", re.I)
_NEEDS = re.compile(rf"{_DEMANDS.pattern}(?:.*\b(?:be|have|clear|offer|provide|get|reach|hit|measure|either|both|an?|the|of|about|around|roughly))?\s*$", re.I)  # "needs 130 sf" means at least
_THE_MOST = re.compile(r"\b(?:longest|largest|biggest|widest|tallest|highest|deepest|farthest|furthest|walk|distance|height)\b|^[^.;\d]*\b(?:max|most|limit|cap)", re.I)  # "the longest walk must be 200 ft" does not
_NOT_THOSE = re.compile(rf"\b(?:except(?:ing)?(?:\s+for)?|exclud(?:e|ing)|other\s+than|not|outside(?:\s+of)?|besides|(?:apart|aside)\s+from|but)\s+(?:(?:the|those|any|all|an?|in|on|for|of|that|are|is|ones?|{_ROOMS})\s+)*@\w+\s+[\w-]+", re.I)  # "all bedrooms except the micro ones"
_FLAGS = re.compile(r"\b(?:flag|reject|highlight|mark|call\s+out|kick\s+out|throw\s+out|send\s+back|rule\s+out|warn)\b", re.I)
_TURNS = (_FLAGS, *(re.compile(pattern, re.I) for pattern in (  # each one makes the words after it describe what fails
    r"\b(?:fails?|avoid|prohibit|forbid|unacceptable|violat\w*|non-?compliant|disqualif\w*|inadequate|illegal|a\s+problem|too\s+(?:small|big|large|narrow|tight))\b", r"\b(?:neither|unless)\b",
    r"(?:^|[,;:]\s*|\b(?:and|but|or|be|that|ensure|sure|is|are|want|accept|allow)\s+)(?:no|none|nothing|not\s+(?:a\s+single|1))\b|\b(?:under\s+no\s+circumstances?|in\s+no\s+case)\b",
    rf"{_NOT}\s+(?:be\s+)?(?:have|contain|include|allow(?:ed)?|accept(?:able)?|permit(?:ted)?|provide|use|want|let|ok(?:ay)?|fine|compliant)\b")))
_UNCLEAR = re.compile(rf"\b(?:nor|except|otherwise|until|without|instead|list|find|show|report|identify|count|exclude|skip|ignore|which|whether|worried|tell\s+me|let\s+me\s+know|(?:check|look|watch|search|scan)(?:\s+out)?\s+for"
                      rf"|(?:is|are)\s+there|do(?:es)?\s+any|how\s+many|outside|no|none|nothing)\b|{_NOT}", re.I)
_KNOWN_START = re.compile(rf"^\W*(?:$|{_ROOMS}\b|(?:nominal|clear|net|free|floor|area|size|width|length|short\w*|long\w*|small\w*|large\w*|either|after|every|each|all|the|an?|both|only|for|in|on|at|of|with|new|micro|main|second|its?|their|there|we|i|you|they|please|make|ensure|keep|check|verify|provide|give|building|if|when|where|min|max)\b|@|\d)", re.I)
_IF = re.compile(r"\b(?:if|when(?:ever)?(?!\s+measured)|where(?:ver)?|once)\b|^\W*(?:should|were)\s+(?:an?|any|the|its?)\b", re.I)
_THE_REASON = re.compile(r"\b(?:so(?:\s+that)?|because|since|enough|sized|meant|intended|designed)\s+(?:\w+\s+){0,3}$", re.I)  # "130 sf, so that a queen bed fits"
_NOT_ASKED = re.compile(rf"(?:[\s-]*sized?)?(?:\s+beds?)?\s+(?:(?:is|are)\s+)?(?:optional\b|\w*{_NOT}\s+(?:an?\s+)?(?:alternative|needed|required|necessary|matter)\b)", re.I)
_AS_LONG_AS, _UNLESS = re.compile(r"\b(?:as|so)\s+long\s+as\b|\bprovid(?:ed|ing)\b", re.I), re.compile(r"\b(?:unless|except)\b", re.I)
_MAY_BE = re.compile(r"\b(?:may|can|could|might|(?:is|are|be)\s+(?:ok(?:ay)?|fine|allowed|acceptable))\s+(?:(?:to|be|go|have|get|drop|dip|measure|at|with)\s+){0,3}$", re.I)
_PASSES = re.compile(r"\b(?:pass(?:es)?|ok(?:ay)?|fine|acceptable|allowed|good|valid|compl(?:y|ies|iant)|meets?|counts?|works?|only|enough)\b", re.I)
_THEN_FAILS = re.compile(rf"^(?:(?!\b(?:or|otherwise|else|if|unless|except|so|less|more|smaller|larger|bigger|{_ROOMS[3:-1]})\b)[^.;\d])*?(?:{_NOT}\s+(?:be\s+|going\s+to\s+)?(?:allowed|permitted|acceptable|ok(?:ay)?|enough|good|fine|pass|work|comply|do|count|cut\s+it)"
                         r"|\bfail(?:s|ure)?|\bno[\s-]go|(?:[=:]|[-=]>|→)\s*(?:flag(?:ged)?|reject(?:ed)?|no)|\b(?:is|are|be|gets?)\s+(?:rejected|flagged|unacceptable|unusable|illegal|out|a\s+problem|a\s+(?:red\s+)?flag|too\s+(?:small|big|large|narrow|tight)))\b", re.I)
_THEN_PASSES = re.compile(r"^[^.;\d]*?\b(?:(?:is|are)\s+(?:ok(?:ay)?|fine|good|acceptable|allowed)|pass(?:es)?|qualif(?:y|ies))\b(?!\s+(?:only|if|when|as|provided))", re.I)
_FLAG_IT = re.compile(r"\b(?:flag|reject)\s+(?:it|them|that|the)\b|\b(?:it|they|that)(?:['’]s|\s+(?:is|are|gets?))?\s+(?:fails?|flagged|rejected|out)\b", re.I)
_IF_NOT = re.compile(r"\b(?:otherwise|if\s+not|or\s+else|failing\s+that|alternatively|else)\b", re.I)
_EITHER = re.compile(rf"\bor\b(?!\s+(?:{_MORE[3:-1]}|{_LESS[3:-1]}|above|over|up|below|under|so|{_ROOMS[3:-1]})\b)|\b(?:either|neither|nor|unless|except|(?:one|1|any)\s+of)\b|{_IF_NOT.pattern}", re.I)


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


def _limits_said(text: str) -> list[_Said]:
    out: list[_Said] = []
    for sentence in re.split(r"(?<=[.!?;])\s+", text):
        own = not re.match(r"\W*(?:then|it|they|these|those|in\s+(?:that|this)\s+case|if\s+so)\b", sentence, re.I) and bool(out) and out[-1].role is not None
        for i, said in enumerate(_in_sentence(sentence)):
            if not i and out: said = said._replace(link=("either" if _DEMANDS.search(sentence) else None) if _IF_NOT.search(sentence) else "all" if own else None)
            out.append(said)
    return out


def _in_sentence(sentence: str) -> list[_Said]:
    """The limits of one sentence in order, each read from the words between it and the one before."""
    everyone = re.match(r"\W*(?:does|do|is|are|has|have|can|will)\s+(?=(?:every|each|all|both)\b)", sentence, re.I)  # "does every bedroom have at least 120 sf?"
    if everyone: sentence = sentence[everyone.end():]
    found, out = [*_LIMIT.finditer(sentence)], []
    if not found: return []
    tail, end, part = sentence[found[-1].end():], 0, 0  # part: the limit this part of the sentence began with
    settled = bool(_THEN_FAILS.match(tail) or _THEN_PASSES.match(tail))
    def fail_so_far() -> None: out[part:] = [s if s.role is None else s._replace(role="fails") for s in out[part:]]  # "bedrooms under 120 sf are not allowed"
    for n, m in enumerate(found):
        lead, rest, past = sentence[end:m.start()], sentence[m.end():], bool(m["past"])
        bed = next((metric for metric, (name, _) in _BEDS.items() if m[name]), None)
        if verdict := _THEN_FAILS.match(lead) if n else None: fail_so_far(); lead = lead[verdict.end():]
        no = (_NO_ROOM_FOR if bed else _NOT_JUST_BEFORE).search(lead)
        who, negated = lead[:no.start()] if no else lead, bool(no or bed and _WONT_FIT.match(sentence, m.end()))
        stated = settled or bool(no and _PROHIBITS.search(lead) and not re.search(r"\b(?:that|which|whose|where)\b", who, re.I))  # "can't be under 9 ft wide" says it all
        ors, ands = (bool(re.search(rf"\b(?:{words})\b", lead, re.I)) for words in ("or", r"and|but|while|yet|with|plus|also|nor|that|which|having|as\s+well"))
        link = "or" if ors and not re.search(r"\band\b", lead, re.I) else "and" if (ands or re.search("[&+]", lead)) and not ors else None
        before, own = out[-1].role if out else None, bool(_DEMANDS.search(who) or any(turn.search(who) for turn in _TURNS))
        if n and _UNLESS.search(who): role, link, part = "asks", "either", n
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
                else: negated, link = True, "and" if link == "or" else "or" if role == "fails" else None
        at = m.start(next((g for g in ("number", "earlier", "bare") if m[g]), 0))
        up = bool(bed or any(m[f"up{i}"] for i in (1, 2, 3, 4)) or m["plus"])
        if m["bare"]: up = True if role == "asks" and not negated and _NEEDS.search(who) and not _THE_MOST.search(who) and not _THE_MOST.match(rest) else None
        if _THE_REASON.search(lead) or _NOT_ASKED.match(rest): role = link = None
        words = _BEDS[bed][1] if bed else plain(m[0] + _NAMES_IT.match(sentence, m.end())[0]) if m["bare"] else None
        out.append(_Said([] if bed else amounts(sentence, at), bed, up, negated, role, link, words)); end = m.end()
    if _THEN_FAILS.match(tail): fail_so_far()
    if "?" in sentence and not everyone: return [s._replace(role=None, link=None) for s in out]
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
        if _DEMANDS.match(then) or _PROHIBITS.match(then) or re.match(r"\W*(?:for|in|on|within|at)\b", who, re.I) and _DEMANDS.search(rest) or then[:1] == ":" and _LIMIT.search(then): return "picks"
        if past and _VERB.search(rest) or _VERB.match(then): return None
    return None if fails is None else "asks"


def _describes_failing(who: str, going_on: bool = False) -> bool | None:
    if (flag := _FLAGS.search(who)) and _DEMANDS.search(who, flag.end()): return None  # "flag problems: every bedroom needs ..."
    who, turns, alone = _NOT_THOSE.sub(" those ", who), 0, bool(re.search(r"\bunless\b", who, re.I))
    for turn in _TURNS:
        if turn.search(who): turns += 1; who = turn.sub(" ~ ", who)
    if alone and turns == 1 or _UNCLEAR.search(who) or not (turns or going_on or _DEMANDS.search(who) or _KNOWN_START.match(who)): return None
    return turns % 2 == 1


# ---------- comparing them with a check ----------
def misread(text: str, spec: dict[str, Any]) -> dict[str, str] | None:
    """Set when the check turns a limit of the rule around ("no bedroom under 120 sf" is not 120 or less), or asks for one limit where the rule asks for all."""
    said, flag, tests = _limits_said(text), spec.get("mode") == "flag_if", [*_readable(spec)]
    def about(test: dict[str, Any]) -> list[int]:
        if test["metric"] in _BEDS: return [i for i, s in enumerate(said) if s.bed == test["metric"]]
        return [i for i, s in enumerate(said) if any(math.isclose(a, test["value"], rel_tol=2e-4, abs_tol=1e-6) for a in s.amounts)]
    def asks_more(test: dict[str, Any]) -> bool: return bool(test["value"]) == (test["op"] == "==") if test["metric"] in _BEDS else test["op"] in (">", ">=")
    for test in tests:
        if any(t["metric"] == test["metric"] and (t["metric"] in _BEDS or t["value"] == test["value"]) and asks_more(t) != asks_more(test) for t in tests): continue  # "one bed or the other, but not both"
        near = [said[i] for i in about(test)]
        if near and all(s.more_passes is not None and s.more_passes == asks_more(test) ^ (not flag) for s in near):
            passes, fails = (("fits", "does not fit") if test["metric"] in _BEDS else ("is more than the limit", "is less than the limit"))[:: 1 if near[0].more_passes else -1]
            in_fails = near[0].role == "fails"; repeats = asks_more(test) == near[0].more_passes ^ in_fails  # it says what the rule says, but in the wrong mode
            return {"error": "The AI read this rule the wrong way round, so its check was not used.",
                    "hint": f"By the rule's words, {test['metric']} passes when it {passes} and fails when it {fails}. " +
                            (f"Keep the limits as they are, set mode to {'flag_if' if in_fails else 'pass_if'} and run it again." if repeats else "Turn that comparison around and run it again.")}
    for group, members in _groups(spec):
        one_enough = (group == "any_of") ^ flag
        places = sorted(p[0] for t in members if "metric" in t and t in tests and len(p := [i for i in about(t) if said[i].more_passes in (None, asks_more(t) ^ flag)]) == 1)
        for a, b in zip(places, places[1:]):
            if {said[i].one_enough for i in range(a + 1, b + 1)} == {not one_enough}:
                return {"error": "The AI joined the limits of this rule the wrong way, so its check was not used.",
                        "hint": f"By the rule's words, a room {'fails if it misses any one of' if one_enough else 'passes if it meets any one of'} these limits. Use {'any_of' if group == 'all_of' else 'all_of'} instead of {group} and run it again."}
    return None


def _groups(spec: dict[str, Any]) -> Iterator[tuple[str, list[dict[str, Any]]]]:
    for group in ("all_of", "any_of"):
        if isinstance(spec.get(group), list):
            yield group, [t for t in spec[group] if isinstance(t, dict)]
            for test in spec[group]:
                if isinstance(test, dict): yield from _groups(test)


def _readable(spec: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """The tests in a check whose direction can be compared with the rule's words."""
    for test in [spec, *(t for _, tests in _groups(spec) for t in tests)]:
        if test.get("metric") in _BEDS and test.get("op") in ("==", "!=") or "metric" in test and type(test.get("value")) in (int, float) and test.get("op") in (">=", ">", "<=", "<"): yield test


# ---------- limits no check tested ----------
_QUOTED = re.compile(r"“[^”]*”|\"(?=[A-Za-z])[^\"]*\"")  # words the rule only repeats, such as an instruction planted in a schedule
_ABOUT_A_CHOICE = re.compile(r"\s+(?:(?:of\s+)?(?:(?:the|these|those|its|\d+|other)\s+)*(?:dimensions?|sides?|directions?|conditions?|tests?|limits?|requirements?|options?|layouts?|criteri(?:a|on)|following|these|those|them|measurements?|things?)\b"
                             r"|(?:must|has\s+to|is|holds?)\b|of\s+the\s+\d+\W|of\s*:)", re.I)  # "at least one of these two dimensions" counts tests, not the design
_ABOUT_BEDS = re.compile(r"\s*(?:[\w-]+\s+){0,2}(?:queen|singles?|twins?|beds?|aisles?|clearances?)\b", re.I)
_NAMES_IT = re.compile(r"(?:\s+and\s+(?:an?|1|3)\s+(?:half|quarter|eighth)s?)?(?:\s*(?!(?:and|or|but|for|of|in|on|per|with|to|at|clear)\b)[^\s.,;:]+(?=[\s.,;:]|$)){0,3}", re.I)  # "exactly 3" -> "home types"


def unchecked(rule: str, specs: list[dict[str, Any]], context: str | None = None) -> str | None:
    """A limit the rule states and none of these checks tests, in the rule's words; None when nothing is left out."""
    text = _QUOTED.sub(lambda m: " " * len(m[0]), shorten(rule))
    tested = [t for spec in specs for _, tests in [*_groups(spec), ("", [spec])] for t in tests if "metric" in t]
    used, beds = [t["value"] for t in tested if type(t.get("value")) in (int, float)], any(t["metric"] in _BEDS for t in tested)
    numbers = [float(n.replace(",", "")) for n in re.findall(r"(?<![\w.,-])\d[\d,]*(?:\.\d+)?", f"{text} {shorten(context or '')}")]
    for m in _STATED.finditer(text):
        said = amounts(text, m.start(next(g for g in ("number", "earlier", "exact") if m[g])))
        if _ABOUT_A_CHOICE.match(text, m.end()) or beds and _ABOUT_BEDS.match(text, m.end()): continue
        if any(math.isclose(a, v, rel_tol=2e-4, abs_tol=1e-6) for a in said for v in used): continue
        if any(math.isclose(said[0] + n, v) for n in numbers if n != said[0] for v in used): continue  # "at least 40", and 6 more elsewhere, is 46
        start = m.start() - len(re.search(r"(?:\b(?:no|not)\s+)?$", text[:m.start()])[0])
        return plain(text[start:m.end()] + _NAMES_IT.match(text, m.end())[0])
    for s in _limits_said(text):  # "... and fit a queen", "... and 9 ft on the short side"
        if s.words and s.more_passes is not None and s.bed not in {t["metric"] for t in tested} and not any(math.isclose(a, v, rel_tol=2e-4, abs_tol=1e-6) for a in s.amounts for v in used): return s.words
    return None
