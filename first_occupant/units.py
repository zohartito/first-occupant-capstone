"""Unit conversion in code, so the AI never does arithmetic: metric, yards, and feet with inches (<=250 lines)."""
from __future__ import annotations

import math
import re
from typing import Any

_LENGTH_TO_FT = {"ft": 1.0, "feet": 1.0, "foot": 1.0, "'": 1.0, "in": 1 / 12, "inch": 1 / 12, "inches": 1 / 12, "yd": 3.0, "yard": 3.0, "yards": 3.0,
                 "m": 1 / 0.3048, "meter": 1 / 0.3048, "meters": 1 / 0.3048, "metre": 1 / 0.3048, "metres": 1 / 0.3048,
                 "cm": 1 / 30.48, "centimeter": 1 / 30.48, "centimeters": 1 / 30.48, "centimetre": 1 / 30.48, "centimetres": 1 / 30.48,
                 "mm": 1 / 304.8, "millimeter": 1 / 304.8, "millimeters": 1 / 304.8, "millimetre": 1 / 304.8, "millimetres": 1 / 304.8}
_AREA_TO_FT2 = {"ft2": 1.0, "sf": 1.0, "sqft": 1.0, "sq_ft": 1.0, "ft^2": 1.0, "ft²": 1.0, "sq ft": 1.0, "square foot": 1.0, "square feet": 1.0,
                **{k: 10.763910416709722 for k in ("m2", "sqm", "sq_m", "m^2", "m²", "sq m", "square meter", "square meters", "square metre", "square metres")}}
_FRACS = {"¼": 0.25, "½": 0.5, "¾": 0.75, "⅛": 0.125, "⅜": 0.375, "⅝": 0.625, "⅞": 0.875}


def _parse_feet_inches(text: str) -> float | None:
    s = text.strip().replace("′", "'").replace("″", '"').replace("’", "'").replace("”", '"')
    for ch, val in _FRACS.items():
        s = re.sub(rf"(\d)\s*{ch}", lambda m, v=val: str(float(m.group(1)) + v), s).replace(ch, str(val))
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*(?:'|ft|feet|foot)\s*[-\s]*(\d+(?:\.\d+)?)(?:\s+(\d+)/(\d+))?\s*(?:\"|in|inch|inches)?\s*$", s, re.I)
    return (float(m.group(1)) + (float(m.group(2)) + (float(m.group(3)) / float(m.group(4)) if m.group(3) else 0.0)) / 12.0) if m else None


_WRITTEN = re.compile(r"""(\d[\d,]*(?:\.\d+)?)\s*(?:(?P<feet_inches>(?:['’′]|ft\.?|feet|foot)\s*-?\s*\d+(?:\.\d+)?(?:\s*[¼½¾⅛⅜⅝⅞]|\s+\d/\d+)?\s*(?:["”″]|in\b|inch(?:es)?\b))
    |-?\s*(?P<unit>m²|m2\b|sq(?:uare)?\.?\s*(?:m\b|met(?:er|re)s?\b)|(?:milli|centi)?met(?:er|re)s?\b|[cm]?m\b|yards?\b|yd\b|in\b|inch(?:es)?\b|["”″]))?""", re.I | re.X)


_AND_A_PART = re.compile(r"(\d[\d,]*)(?:\s*([¼½¾⅛⅜⅝⅞])|\s+(\d)/(\d+)\b|\s+and\s+(an?|1|3)\s+(half|quarter|eighth)s?\b)", re.I)


def amounts(text: str, at: int = 0) -> list[float]:
    """The quantity written there, as a plain number and in the feet or square feet that checks use: "12′-6″" is 12 and 12.5."""
    if part := _AND_A_PART.match(text, at):  # "213 and a quarter", "115½"
        whole = float(part[1].replace(",", ""))
        rest = _FRACS[part[2]] if part[2] else int(part[3]) / int(part[4]) if part[3] else (3 if part[5] == "3" else 1) / {"half": 2, "quarter": 4, "eighth": 8}[part[6].lower()]
        return [whole, *amounts(f"{whole + rest}{text[part.end():part.end() + 30]}")]
    m = _WRITTEN.match(text, at)
    if not m: return []
    plain, unit = float(m[1].replace(",", "")), re.sub(r"[\s.]+", " ", (m["unit"] or "").lower())
    if m["feet_inches"]: return [plain, *filter(None, [_parse_feet_inches(re.sub(r"ft\.", "ft", m[0]))])]
    if not unit: return [plain]
    area = unit.startswith("sq") or unit in ("m²", "m2")
    return [plain, convert_units(plain, "m2" if area else "in" if unit in ('"', "”", "″") else unit, "ft2" if area else "ft").get("converted_value", plain)]


def convert_units(value: Any, from_unit: str, to_unit: str, tool_call_id: str = "cu-0") -> dict[str, Any]:
    """Deterministic unit arithmetic (including compound feet-inches strings); code owns every factor."""
    fu, tu = str(from_unit).strip().lower(), str(to_unit).strip().lower()
    if isinstance(value, str):
        if (ft_val := _parse_feet_inches(value)) is not None and tu in _LENGTH_TO_FT:
            out = round(ft_val / _LENGTH_TO_FT[tu], 6)
            return {"tool_call_id": tool_call_id, "value": value, "from_unit": "ft_in", "to_unit": tu,
                    "factor": round(1.0 / _LENGTH_TO_FT[tu], 7), "converted_value": out, "formula": f"{value} = {out} {tu}"}
        try: num = float(value.replace(",", ""))
        except ValueError: return {"tool_call_id": tool_call_id, "error": f"Non-numeric value {value!r} for convert_units"}
    elif type(value) in (int, float) and math.isfinite(float(value)):
        num = float(value)
    else:
        return {"tool_call_id": tool_call_id, "error": f"Invalid numeric value {value!r} for convert_units"}
    for table in (_AREA_TO_FT2, _LENGTH_TO_FT):
        if fu in table and tu in table:
            factor = table[fu] / table[tu]; out = round(num * factor, 4)
            return {"tool_call_id": tool_call_id, "value": num, "from_unit": fu, "to_unit": tu, "factor": round(factor, 7), "converted_value": out, "formula": f"{num:g} {fu} * {factor:.7f} = {out} {tu}"}
    return {"tool_call_id": tool_call_id, "error": f"Unsupported unit conversion: {from_unit} -> {to_unit}"}
