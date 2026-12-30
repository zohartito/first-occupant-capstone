"""The P3 project's own requirements as fixed checks, in plain words and without the AI, so any version can be read against them (<=250 lines).

They come from P3's brief, so another model has none.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from .marks import DEFAULT_MARKS_PATH, SETTINGS, annotate_review_with_marks
from .tools import evidence_gate, run_check
from .names import NAMES
from .wording import answer_in_words, measured


def _total(metric: str, op: str, value: Any) -> dict[str, Any]: return {"metric": metric, "op": op, "value": value}


EVERY_HOME = "every home"  # as many as this version has
_BUILDING = {"applies_to": "building"}
REQUIREMENTS: tuple[dict[str, Any], ...] = () if not SETTINGS.is_p3 else (
    {"id": "homes", "title": "Homes", "rule": "The project must have at least 46 homes: 40 new ones, and 6 for the homes that used to stand on Parcel D.", "spec": {**_BUILDING, **_total("total_units", ">=", 46)}},
    {"id": "types", "title": "Home types", "rule": "The project must have at least two home types.", "spec": {**_BUILDING, **_total("unit_type_count", ">=", 2)}},
    {"id": "bcc", "title": "BCC homes", "rule": "At least 20 percent of the homes must go to BCC families, and at least 8 of those must have two or more bedrooms.",
     "spec": {**_BUILDING, "all_of": [_total("bcc_share_pct", ">=", 20), _total("bcc_2plus_br_units", ">=", 8)]}},
    {"id": "amenity", "title": "Amenity rooms", "rule": "The project must have at least two amenity spaces of about 600 square feet or more each.",
     "spec": {**_BUILDING, "all_of": [_total("amenity_min_sf", ">=", 600), _total("amenity_count", ">=", 2)]}},
    {"id": "education", "title": "Education space", "rule": "The project must have at least 5,000 square feet of education space.", "spec": {**_BUILDING, **_total("education_sf", ">=", 5000)}},
    {"id": "trash", "title": "Trash rooms", "rule": "Every building must have a trash room of at least 100 square feet.", "spec": {**_BUILDING, **_total("min_trash_sf", ">=", 100)}},
    {"id": "mail", "title": "Mail rooms", "rule": "Every building must have a mail and package room of at least 100 square feet.", "spec": {**_BUILDING, **_total("min_mail_sf", ">=", 100)}},
    {"id": "laundry", "title": "Laundry rooms", "rule": "Every building must have a laundry room of at least 100 square feet.", "spec": {**_BUILDING, **_total("min_laundry_sf", ">=", 100)}},
    {"id": "open", "title": "Open space", "rule": "Open outdoor space must be at least 15 percent of the net floor area.", "spec": {**_BUILDING, **_total("open_space_pct", ">=", 15)}},
    {"id": "height", "title": "Building height", "rule": "No building may be taller than 75 feet.", "spec": {**_BUILDING, **_total("max_height_ft", "<=", 75)}},
    {"id": "exits", "title": "Exit routes", "rule": "Every building must have at least two exit routes.", "spec": {**_BUILDING, **_total("min_egress_routes_per_building", ">=", 2)}},
    {"id": "street", "title": "Way to the street", "rule": "Every home must have an unbroken way from its door to the street.", "spec": {**_BUILDING, **_total("homes_with_continuous_egress_to_row", ">=", EVERY_HOME)}},
    {"id": "elevators", "title": "Elevators", "rule": "No building may have more than two elevators.", "spec": {**_BUILDING, **_total("max_elevators_per_building", "<=", 2)}},
    {"id": "bedrooms", "title": "Bedrooms", "rule": "Every bedroom must have at least 120 square feet of clear floor area and fit a queen bed or two single beds.",
     "spec": {"applies_to": "bedroom", "all_of": [_total("clear_sf", ">=", 120), {"any_of": [_total("queen_fits", "==", True), _total("two_singles_fits", "==", True)]}]}},
)
CANNOT = () if not SETTINGS.is_p3 else (
    "Every part of each building is wheelchair accessible.", "Each home has an accessible bathroom.", "There is one bike rack for every bedroom.",
    "Main entries and mailboxes face the street.", "Homes are entered separately from the school rooms.", "Nothing is built below 15 feet over the fire lane on the school's lot.",
    "Eight new trees are planted and the street trees stay.", "There are two short-term parking stalls and two van-accessible ones.",
)


def _spec(req: dict[str, Any], version_data: dict[str, Any]) -> dict[str, Any]:
    spec = req["spec"]
    return {**spec, "value": version_data.get("building", {}).get("total_units")} if spec.get("value") == EVERY_HOME else spec


def _shown(test: dict[str, Any], building: dict[str, Any]) -> str | None:
    value, most = building.get(test["metric"]), building.get(f"{test['metric']}_at_most")
    return None if value is None and most is None else measured({"metric": test["metric"], "value": most if value is None else value, "threshold": test["value"], "at_most": value is None})


def _was(req: dict[str, Any], now: dict[str, Any], before: dict[str, Any], result: dict[str, Any], earlier: dict[str, Any]) -> str:
    """What the number was one version ago, when it was different."""
    name = before.get("requested_version") or before["version"]
    if req["spec"]["applies_to"] == "building":
        said = []
        for test in _spec(req, before).get("all_of") or [_spec(req, before)]:
            new, old = (_shown(test, b["building"]) for b in (now, before))
            if old is None and new: return f"It could not be measured in {name}."
            if new != old: said.append(f"the {NAMES[test['metric']]} was {old}")
        return f"In {name} {' and '.join(said)}." if said else ""
    if "error" in earlier: return f"They could not be measured in {name}."
    if result.get("fail_count") == earlier["fail_count"]: return ""
    return f"In {name}, {earlier['fail_count']} of {earlier['measured_count']} did not." if earlier["fail_count"] else f"In {name} they all did."


def review_requirement(name: str, version_data: dict[str, Any]) -> dict[str, Any]:
    """One requirement as a review like any other, but made by its own check: there is no sentence for the AI to read."""
    req = next((r for r in REQUIREMENTS if r["id"] == name), None)
    if not req: raise ValueError(f"There is no requirement called {name!r}")
    start, spec = time.perf_counter(), _spec(req, version_data)
    result = run_check(spec, version_data, name)
    failed, took = "error" in result, time.perf_counter() - start
    review = {"version": version_data["version"], "requested_version": version_data.get("requested_version") or version_data["version"], "rule_text": req["rule"], "requirement": name,
              "status": "cannot_check" if failed else "checked", "cannot_check_reason": result.get("error"), "clarification_question": None, "specs_run": [] if failed else [spec],
              "assumptions": [], "conversion_notes": [], "injection_warnings": [], **{k: version_data.get(k) for k in ("homes_measured", "homes_total", "unmeasured_homes")},
              "findings": [{**f, "rule_text": req["rule"], "spec": spec} for f in result["findings"]], "tool_trace": [{"turn": 1, "tool": "run_check", "args": {"spec": spec}, "result": result}],
              "spans": [{"name": "run_check", "turn": 1, "duration_ms": round(took * 1000, 2), "status": "error" if failed else "ok"}], "latency_s": round(took, 3)}
    evidence_gate(review)
    return review


def _checked(req: dict[str, Any], version_data: dict[str, Any], marks_path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """One requirement on one version, in the same words a typed rule gets, with any earlier mark beside each miss."""
    review = review_requirement(req["id"], version_data)
    result, failed = review["tool_trace"][0]["result"], review["status"] != "checked"
    said = answer_in_words(annotate_review_with_marks(review, marks_path), version_data)
    numbers = [said["detail"]] if failed else [fact["text"] for fact in said["facts"][1:]]
    return result, {"id": req["id"], "title": req["title"], "rule": req["rule"], "tone": said["tone"], "numbers": numbers, "was": "", "findings": review["findings"], "lines": said["findings"],
                    "accepted": bool(review["findings"]) and all(f["accepted"] for f in review["findings"]), "verdicts": said["verdicts"]}


def missed(requirement: str, finding_id: str, version_data: dict[str, Any]) -> dict[str, Any]:
    """The miss itself, measured again, so that a mark on it is kept with the number and the rule it was about."""
    req = next((r for r in REQUIREMENTS if r["id"] == requirement), None)
    found = _checked(req, version_data, Path("no marks"))[1]["findings"] if req else []
    if hit := next((f for f in found if f["id"] == finding_id), None): return hit
    raise ValueError(f"{version_data['version']} has no miss called {finding_id!r} for the requirement {requirement!r}")


def _list(names: list[str]) -> str:
    low = [n if n[:2].isupper() else n[:1].lower() + n[1:] for n in names]
    return " and ".join(filter(None, (", ".join(low[:-1]), low[-1])))


def check_requirements(version_data: dict[str, Any], previous: dict[str, Any] | None = None, *, marks_path: Path = DEFAULT_MARKS_PATH) -> dict[str, Any]:
    """Every requirement on this version, what it misses first; `previous` adds what each number was before."""
    rows, name = [], version_data.get("requested_version") or version_data["version"]
    for req in REQUIREMENTS:
        result, row = _checked(req, version_data, marks_path)
        if previous: row["was"] = _was(req, version_data, previous, result, run_check(_spec(req, previous), previous))
        rows.append(row)
    rows.sort(key=lambda r: ("fail", "hold", "pass").index(r["tone"]))
    met, missed, unknown = ([r for r in rows if r["tone"] == tone] for tone in ("pass", "fail", "hold"))
    fine, detail = sum(r["accepted"] for r in missed), []
    if missed: detail.append(f"It misses {len(missed)}: {_list([r['title'] for r in missed])}.")
    if fine: detail.append("You accepted it." if fine == len(missed) == 1 else "You accepted both." if fine == len(missed) == 2 else f"You accepted all {fine}." if fine == len(missed) else f"You accepted {fine} of them.")
    if unknown: detail.append(f"{len(unknown)} could not be measured in {name}.")
    count = f"all {len(rows)}" if len(met) == len(rows) else f"{len(met)} of the {len(rows)}"
    return {"version": name, "previous": previous and (previous.get("requested_version") or previous["version"]), "tone": "fail" if len(missed) > fine else "hold" if missed or unknown else "pass",
            "headline": f"{name} meets {count} requirements this app can measure.", "detail": " ".join(detail), "met": len(met), "of": len(rows), "rows": rows, "cannot": list(CANNOT)}
