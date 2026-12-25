"""What describes the model: where its files are, its unit, and what its layers, homes and rooms are called (<=250 lines).

models/p3.json describes the model this app was made for, and is the default. FIRST_OCCUPANT_SETTINGS names another settings file; README.md,
"Another model", says how to write one. It is JSON because Rhino's own Python (3.9) has to read it too.

In a name, * stands for any text, and {home}, {room}, {building}, {number}, {version} and {date} for that part of it. The whole name has to fit, and
capitals make no difference. The name of a layer covers the layers inside it as well.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import time
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

SLICE_B = Path(__file__).resolve().parent
P3 = SLICE_B / "models" / "p3.json"
FEET = {"millimeters": 1 / 304.8, "centimeters": 1 / 30.48, "meters": 1 / 0.3048, "inches": 1 / 12, "feet": 1.0}  # feet in one unit


# ---------- names ----------
_PARTS = {"home": ".+?", "room": ".+?", "building": ".+?", "number": r"\d+", "version": r"v\d+[a-z]?", "VERSION": r"v\d+[a-z]?", "date": r"\d{4}-\d\d-\d\d", "list_folder": ".+?"}


def _expression(name: str, parts: dict[str, str], capture: bool = False) -> str:
    text, seen = "", set()
    for i, piece in enumerate(re.split(r"(\*|\{\w+\})", name)):
        part = piece.strip("{}")
        if i % 2 == 0: text += re.escape(piece)
        elif piece == "*": text += ".*"
        elif part in seen: text += f"(?P={part})"
        else:
            text += f"(?{f'P<{part}>' if capture else ':'}{parts.get(part) or _PARTS[part]})"
            if capture: seen.add(part)
    return text


@lru_cache(maxsize=None)
def _any_of(names: tuple[str, ...], inside: bool, home: str) -> re.Pattern[str]:
    parts = {"home": re.escape(home)} if home else {}
    return re.compile("|".join(f"(?:{_expression(n, parts)}{'(?:::.*)?' if inside else ''})" for n in names) or r"(?!)", re.I | re.S)


def fits(names: tuple[str, ...], text: str, home: str = "") -> bool:
    """Whether a name is one of these."""
    return _any_of(names, False, home).fullmatch(text) is not None


@lru_cache(maxsize=None)
def on_layer(names: tuple[str, ...], path: str) -> bool:
    """Whether a layer is one of these, or inside one."""
    return _any_of(names, True, "").fullmatch(path) is not None


def readings(name: str, text: str, **choices: tuple[str, ...]) -> list[dict[str, str]]:
    """The parts of a name: once, twice when it can be read two ways, or not at all. `choices` are the only names a part can have."""
    parts = {part: "|".join(_expression(c, {}) for c in names) or r"(?!)" for part, names in choices.items()}
    short, long = (re.compile(_expression(name, {**parts, "home": home}, capture=True), re.I | re.S).fullmatch(text) for home in (".+?", ".+"))
    return [] if not short else [short.groupdict()] if short.groupdict() == long.groupdict() else [short.groupdict(), long.groupdict()]


def has_home(named: str, text: str, building: str, home: str) -> bool:
    """Whether a text has this home in it where `named` puts it, before the room or behind it, whatever stands in between."""
    before, _, after = named.partition("{room}")
    first, parts = "{home}" in before, {"{building}": re.escape(building), "{home}": re.escape(home)}
    said = r"\W*".join(parts.get(piece) or (".*?" if piece[:1] in ("*", "{") else "".join(rf"(?:{word}\W*)?" for word in re.findall(r"\w+", piece)))
                       for piece in re.split(r"(\*|\{\w+\})", before if first else after))
    return re.fullmatch(rf"\W*{said}(?!\w).*" if first else rf".*(?<!\w){said}\W*", text, re.I | re.S) is not None


def _of_version(name: str, version: str, date: str | None, **parts: str) -> str:
    """The name of a file, for one version."""
    parts = {"version": version, "VERSION": version.upper(), "number": version.strip("v"), "date": date or "", **parts}
    return re.sub(r"\{(\w+)\}", lambda m: parts[m[1]], name)


# ---------- the settings file ----------
_ANY, _NAMES, _NUMBER = object(), [str], (int, float)
_GROUP = {"layers": _NAMES, "names": _NAMES}
_SHAPE: dict[str, Any] = {  # ! has to be there; "" is any name. The last lines are only for a model that comes with a list of its homes, like P3.
    "name!": str, "unit": str, "buildings!": _NAMES, "floors": {"": _NUMBER},
    "files!": {"folder": str, "version_folder": str, "model!": str, "home_list": _NAMES, "slab_edges": _NAMES, "exit_check": _NAMES},
    "rooms!": {"outlines": _NAMES, "named": str, "bedrooms!": _NAMES, "playrooms": _NAMES, "other": _NAMES, "no_home": _NAMES},
    "shared_rooms": {"in_building": {"": _NAMES}, **{kind: _NAMES for kind in ("education", "trash", "mail", "laundry", "bikes", "amenities")}},
    "walls": {**_GROUP, "square": bool}, "doors_and_windows": _GROUP, "built_in": _GROUP,
    "height": {"ground!": _NUMBER, "leave_out": _NAMES, "ignore_above": _NUMBER},
    "window_boxes": _GROUP, "floor": _GROUP, "roof": _GROUP, "structure": _GROUP, "furniture": _GROUP, "slab_edge": {**_GROUP, "set_back!": _NUMBER},
    "homes": {"own_plan": _NAMES, "depth!": _NUMBER, "plans!": {"": _ANY}, "split_room": _ANY},
    "routes": {"lift!": _NAMES, "lift_is_at!": {"": str}, "streets!": {"": {f"{k}_at_{end}": _NUMBER for k in "xy" for end in ("least", "most")}}, "not_exits": _NAMES, "stairs!": _NAMES,
               "stair_names!": _NAMES, "stair_doors_on_level_1!": {"": str}, "storey!": _NUMBER, "not_in_the_way": {"kinds": _NAMES, "names": _NAMES}},
    "shipped": {"last!": _NUMBER, "older_models": _NAMES, "also_in": {"": str}, "saved_bedrooms": _NAMES, "also_called": {"": {"is!": str, "note!": str}}, "v54_note": _ANY},
}
_KINDS = {str: "a text, in quotes", bool: "true or false", _NUMBER: "a number"}


def _wrong(value: Any, shape: Any, where: str = "") -> list[str]:
    """What is not as it should be in a setting and in those inside it."""
    if shape is _ANY: return []
    if isinstance(shape, list):
        if not isinstance(value, list): return [f"{where} must be a list, in square brackets"]
        return [w for v in value for w in _wrong(v, shape[0], f"each name in {where}")]
    if not isinstance(shape, dict):
        return [] if isinstance(value, shape) and (shape is bool or not isinstance(value, bool)) else [f"{where} must be {_KINDS[shape]}"]
    if not isinstance(value, dict): return [f"{where or 'the file'} must be a group of settings, in curly brackets"]
    inside, known, out = f" in {where}" if where else "", {k.rstrip("!"): s for k, s in shape.items()}, []
    for key, v in value.items():
        if key == "about": continue
        if key in known or "" in known: out += _wrong(v, known.get(key, known.get("")), f'"{key}"{inside}'); continue
        near = difflib.get_close_matches(key, known, 1)
        out.append(f'there is no setting "{key}"{inside}' + (f'. Did you mean "{near[0]}"?' if near else ""))
    return out + [f'"{key[:-1]}" is missing{inside}' for key in shape if key.endswith("!") and key[:-1] not in value]


def _odd(doc: dict[str, Any]) -> list[str]:
    """What is written as it should be, but can't work."""
    files, rooms, out = doc["files"], doc["rooms"], []
    parts = set(re.findall(r"\{(\w+)\}", json.dumps(doc)))
    out += [f"{{{p}}} is not a part of a name. The parts are {', '.join(f'{{{k}}}' for k in _PARTS if k not in ('VERSION', 'list_folder'))}" for p in sorted(parts - set(_PARTS))]
    if doc.get("unit", "feet") not in FEET: out.append(f'"unit" must be one of {", ".join(FEET)}')
    if "*" in files["model"]: out.append('"model" in "files" can\'t have a *: write {number} where the number of the version stands')
    if re.match(r"~[^/\\]", files.get("folder", "")): out.append('"folder" in "files" must start with ~/ when it is in your home folder')
    own = "version_folder" if "version_folder" in files else "model"  # what tells the versions apart
    if re.search(r"\*|\{date\}", files[own]) and not re.search(r"\{(?:number|version)\}", files[own], re.I): out.append(f'"{own}" in "files" needs {{number}} or {{version}} in it, to tell the versions apart')
    for key, names in files.items():
        known = {"number", "version", "VERSION", "date"} - ({"date"} if key == "model" != own and "{date}" not in files[own] else set()) | ({"list_folder"} if key in ("slab_edges", "exit_check") else set())
        out += [f'"{key}" in "files" can\'t have {{{p}}} in it' for p in _PARTS if key != "about" and f"{{{p}}}" in json.dumps(names) and (p not in known or key == "folder")]
    if not doc["buildings"]: out.append('"buildings" needs at least one name')
    for b in doc["buildings"]:
        own = " ".join(re.sub(r"\b(?:buildings?|bldg)\b\.?", " ", b, flags=re.I).split())
        if not re.search(r"[^\W_]", own): out.append(f'"{b}" in "buildings" is not a name')
        elif own != b: out.append(f'write "{own}" instead of "{b}" in "buildings": the app puts "Building" in front of it')
    if len({re.sub(r"[\W_]", "", b).lower() for b in doc["buildings"]}) < len(doc["buildings"]): out.append('two of the "buildings" have the same name')
    out += [f'"{b}" in "in_building" is not one of the "buildings"' for b in doc.get("shared_rooms", {}).get("in_building", {}) if b not in (*doc["buildings"], "about")]
    if ("home_list" in files) == ("outlines" in rooms): out.append('give either "outlines" in "rooms", the layer the rooms are drawn on, or "home_list" in "files"')
    elif "home_list" in files: out += [] if doc.get("homes", {}).get("plans") else ['"home_list" needs the "plans" of the homes, in "homes"']
    else:
        named = rooms.get("named", "")
        out += [f'"named" in "rooms" must have {{{p}}} in it' for p in ("home", "room", *(["building"] if len(doc["buildings"]) > 1 else [])) if f"{{{p}}}" not in named]
        if not doc.get("floors"): out.append('"floors" is missing: the number of each floor and its height in the model')
        out += [f'"{f}" in "floors" must be the number of a floor' for f in doc.get("floors", {}) if f != "about" and not re.fullmatch(r"\d{1,3}", f)]
        for_a_list = ["window_boxes", "floor", "roof", "structure", "furniture", "slab_edge", "homes", "routes", "shipped"]
        out += [f'"{k}" does nothing without a "home_list" in "files"' for k in for_a_list if k in doc] + (['"square" in "walls" does nothing without a "home_list" in "files"'] if "square" in doc.get("walls", {}) else [])
    return out


def _once(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    keys = [k for k, _ in pairs]
    if twice := sorted({k for k in keys if keys.count(k) > 1 and k != "about"}): raise ValueError(f'"{twice[0]}" is there twice')
    return dict(pairs)


def _fixed(value: Any) -> Any:
    if isinstance(value, dict): return {k: _fixed(v) for k, v in value.items() if k != "about"}
    return tuple(map(_fixed, value)) if isinstance(value, list) else value


class Save(NamedTuple):
    """One finished version of the model."""
    version: str
    model: Path
    folder: Path  # where its side files are looked for
    date: str | None


class Settings:
    """The settings of one model, and where the app keeps what it reads in it and what it is told about it."""

    def __init__(self, path: Path, doc: dict[str, Any]) -> None:
        self.doc, self.path, self.is_p3 = _fixed(doc), path, path == P3
        self.name, self.files, self.outlines = self.doc["name"], self.doc["files"], self.doc["rooms"].get("outlines")
        elsewhere = os.environ.get("FIRST_OCCUPANT_MODELS")
        self.folder = Path(elsewhere) if elsewhere else path.parent / Path(self.files.get("folder", ".")).expanduser()
        kept, called = Path.home() / ".first-occupant", re.sub(r"[^a-z0-9]+", "-", self.name.lower()).strip("-")
        own = kept / "models" / f"{called}-{hashlib.sha256(str(path).encode()).hexdigest()[:6]}"
        # P3's oldest versions, its marks and the tests made from them came with this repo. Nothing of another model may land in here: it is public.
        self.shipped, self.read_here, self.store = (SLICE_B / "data" / "versions", kept / "versions", SLICE_B / "store") if self.is_p3 else (own / "shipped", own / "versions", own / "store")
        self.regressions = SLICE_B / "evals" / "user_regressions.json" if self.is_p3 else own / "user_regressions.json"
        self.also_called = self.get("shipped", {}).get("also_called", {})
        plans = self.get("homes", {}).get("plans", {})
        plans = {name: plans[plan] if isinstance(plan, str) else plan for name, plan in plans.items()}
        self.plans = {name: {"notch": None, "notch_depth": 0, **plan, **{k: list(plan.get(k, {}).items()) for k in ("rooms", "usual_split")}} for name, plan in plans.items()}

    def __getitem__(self, key: str) -> Any: return self.doc[key]

    def get(self, key: str, default: Any = None) -> Any: return self.doc.get(key, default)

    def saves(self, folder: Path | None = None) -> tuple[dict[str, Save], list[str]]:
        """Every finished version in the models folder, and those that have a folder but no model in it yet."""
        folder, own, found, begun = folder or self.folder, self.files.get("version_folder"), {}, []
        inner, _, name = ("", "", own) if own else self.files["model"].rpartition("/")
        for p in sorted((folder / inner).iterdir()) if (folder / inner).is_dir() else ():
            if not (p.is_dir() if own else p.is_file()) or not (read := readings(name, p.name)): continue
            said = {k.lower(): v for k, v in read[0].items()}
            version = said.get("version", f"v{said.get('number', 1)}").lower()
            model = p / _of_version(self.files["model"], version, said.get("date")) if own else p
            if not model.is_file(): begun.append(version); continue
            found[version] = Save(version, model, p if own else p.parent, said.get("date") or time.strftime("%Y-%m-%d", time.localtime(model.stat().st_mtime)))
        return found, [v for v in begun if v not in found]

    def places(self, names: tuple[str, ...], save: Save, **parts: str) -> list[Path]:
        """Those of the places for a side file of this version where there is one."""
        named = [_of_version(n, save.version, save.date, **parts) for n in names]
        return [Path(os.path.normpath(p)) for n in named for p in (sorted(save.folder.glob(n))[-1:] if "*" in n else [save.folder / n]) if p.is_file()]

    def version_in(self, file_name: str) -> str | None:
        """The version in the name of a model, also when more has been written behind it."""
        before, part, after = re.fullmatch(r"(.*?)(?:\{(\w+)\}(.*))?", Path(self.files["model"]).name, re.S).groups()
        hit = part and re.search(f"{re.escape(before[-1:])}({_PARTS[part]}){re.escape(after[:1])}", file_name, re.I)
        return None if not hit else hit[1].lower() if part != "number" else f"v{hit[1]}"


def read_settings(path: Path) -> Settings:
    """The settings of one model. Raises ValueError with everything that is wrong in them, in plain words."""
    try: doc = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_once)
    except OSError as err: raise ValueError(f"it can't be opened ({err.strerror})")
    except json.JSONDecodeError as err: raise ValueError(f"line {err.lineno} is not written as JSON has to be ({err.msg}). Look for a missing comma or quote there or just above")
    if wrong := _wrong(doc, _SHAPE) or _odd(doc): raise ValueError("; ".join(wrong))
    return Settings(path, doc)


def _chosen() -> Settings:
    path = Path(os.environ.get("FIRST_OCCUPANT_SETTINGS") or P3).expanduser().resolve()
    try: return read_settings(path)
    except ValueError as err: raise SystemExit(f"The settings in {path} can't be used: {err}.")


SETTINGS = _chosen()
