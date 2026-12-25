"""What the AI is told about another model than P3 (<=250 lines).

The instructions in agent.py name P3's two buildings, its main, second and micro bedrooms, and its homes. Another model has the buildings in its settings
file. The app can't pick one home of it, or one kind of bedroom, and saves no number for one of its buildings alone.
"""
from __future__ import annotations

import json

from model_settings import SETTINGS

from .conditions import BUILDINGS

_ONE_BUILDING = (f"- The project is one building, \"{BUILDINGS[0]}\", so a limit on it is a limit on the project." if len(BUILDINGS) == 1 else
                 "- No number is saved for one building alone: a limit on one named building's height, elevators, exits, or trash, mail or laundry room is Rule 4.")
_OWN = (  # what stands in the instructions, and what stands there for this model
    ('by building ("A1"|"D"), level (number, "top" or "bottom"), home_bedrooms', f'by building ({"|".join(map(json.dumps, BUILDINGS))}), level (number, "top" or "bottom") or home_bedrooms'),
    (', room ("BED" main, "BED2" second, "MICRO BEDROOM") or home ("A1-L3-04"), with', ", with"),
    ('"Every bedroom except the micro bedrooms" -> "only": {"metric": "room", "op": "!=", "value": "MICRO BEDROOM"}', '"Every bedroom except on the top floor" -> "only": {"metric": "level", "op": "!=", "value": "top"}'),
    ("by anything else (corner,", "by anything else (one home, the main or second bedroom, corner,"),
    ("The two buildings' numbers cannot be added", "The buildings' numbers cannot be added"),
    (" (including both `a1_*` and `d_*` on `building`)", ""),
    ("Parcel D adds +6 replacement units to 40", "6 replacement homes on top of 40"),
)


def for_this_model(prompt: str) -> str:
    """The instructions with this model's own names in place of P3's."""
    if SETTINGS.is_p3: return prompt
    lines = [_ONE_BUILDING if line.startswith("- Single building (") else line for line in prompt.split("\n")]
    prompt = "\n".join(lines)
    for p3s, own in _OWN: prompt = prompt.replace(p3s, own)
    return prompt
