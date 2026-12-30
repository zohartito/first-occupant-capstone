"""Questions and requests, put as rules so that the limits in them can be read the same way (<=250 lines)."""
from __future__ import annotations

import re

_EVERYONE = re.compile(r"\W*(?:(?:does|do|is|are|has|have|can|will|would|could)|(?:please\s+)?(?:check|see|find\s+out|tell\s+me|let\s+me\s+know)\s+(?:if|whether|that))\s+(?=(?:every|each|all|both)\b)", re.I)  # "does every bedroom have at least 120 sf?"
_WHICH = re.compile(  # "which bedrooms are under 125 sf?", "are there any bedrooms under 125 sf?", "list the bedrooms under 125 sf"
    r"\W*(?:(?:so|and|but|ok(?:ay)?|hey|hi|please|also|now|(?:(?:just\s+)?an?\s+)?quick\s+(?:q|question|one|check)|q|question)\b[\s,:-]*)*(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?)?"
    r"(?:(?:check|see|tell\s+me|let\s+me\s+know|(?:warn|alert|notify)\s+me)\s+(?:if|when(?:ever)?|whether)(?:\s+there\s+(?:is|are))?|(?:(?:tell|show)\s+me\s+|check\s+|see\s+|find\s+out\s+|let\s+me\s+know\s+)?(?:which|what|how\s+many)|(?:is|are)\s+there(?:\s+still)?|(?:is|are|do|does|has|have)(?=\s+(?:any|some)\b)"
    r"|list|find|show(?:\s+me)?|identify|count|name|give\s+me\s+a\s+list\s+of|locate|point\s+out|report|return|display|look\s+for|search\s+for)\s+(?:(?:all|any|some|every|each|the|of|these|those|our|an?|1)\s+)*"
    r"(?=(?:(?!(?:that|how|whether|if|homes?|units?|apartments?|buildings?)\b)[\w-]+\s+){0,2}?(?:(?:bed|play)?rooms?|bdrms?|brs?|@room\s+\w+)\b)", re.I)
_DEMANDS = re.compile(r"\b(?:must|shall|should|needs?|ha(?:s|ve)\s+to|ought|requires?|supposed)\b", re.I)


def as_rule(sentence: str) -> tuple[str, bool | None]:
    """The sentence as a rule, and whether its limits can be trusted to point the way they read: True; False for a question that can't be put as a rule;
    None when it asks for the rooms that are so. Only a limit that describes what is wrong is clear then ("under 125 sf"): "at least 130 sf" may be what passes or what to list."""
    if everyone := _EVERYONE.match(sentence): return sentence[everyone.end():], True
    if (which := _WHICH.match(sentence)) and not _DEMANDS.search(sentence): return f"flag {sentence[which.end():]}", None
    return sentence, "?" not in sentence
