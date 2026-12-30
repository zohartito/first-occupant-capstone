"""The app's own tests, made from findings marked "wrong": a rule that must never bring that finding back (<=250 lines)."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from model_settings import SETTINGS

SLICE_B = Path(__file__).resolve().parent.parent
DEFAULT_REGRESSIONS_PATH = SETTINGS.regressions


def atomic_write_json(path: Path, payload: dict[str, Any]) -> Path:
    p = Path(path)
    if p.exists() and p.is_dir(): raise IsADirectoryError(f"Cannot write JSON to directory: {p}")
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.{time.time_ns()}.tmp")
    tmp.write_text(json.dumps(payload, indent=2)); tmp.replace(p); return p


def number_in(val: str, prefix: str) -> int:
    s = str(val)
    return int(s[len(prefix):]) if s.startswith(prefix) and s[len(prefix):].isdigit() else 0


def _case(mark: dict[str, Any], number: int) -> dict[str, Any]:
    return {
        "id": f"UREG-{number:03d}", "source_mark_id": mark["mark_id"], "author": mark.get("author", "human"),
        "created_at": mark["timestamp"], "version": mark["version"],
        "forbidden_finding_id": mark["finding_id"], "forbidden_metric": mark.get("metric"),
        "rule_text": mark["rule_text"], "flagged_spec": mark.get("spec"), "human_note": mark.get("note", ""),
        "pass_definition": (
            f"Reviewer ({mark.get('author', 'human')}) marked '{mark['finding_id']}' (metric={mark.get('metric')}) "
            f"on {mark['version']} WRONG (note: {mark.get('note') or 'none'}). Passes only if a fresh review returns "
            f"status='checked' with passing D3 gate and does NOT emit that false finding under any spec."
        ),
    }


def revise_cases(regressions_path: Path, wrong: dict[str, Any] | None, taken_back: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, list[str]]:
    """In one write, add the case for a finding marked wrong and remove the cases of the marks that no longer hold. Returns the new case and the ids removed."""
    p = Path(regressions_path)
    if not wrong and not (taken_back and p.is_file()): return None, []
    doc = json.loads(p.read_text()) if p.exists() else {"schema_version": "slice-b.user-regressions/1", "cases": []}
    cases, theirs = doc.setdefault("cases", []), [(m["mark_id"], m["timestamp"], m["version"], m["finding_id"]) for m in taken_back]
    dropped = [c["id"] for c in cases if tuple(c.get(k) for k in ("source_mark_id", "created_at", "version", "forbidden_finding_id")) in theirs]
    case = _case(wrong, 1 + max((number_in(str(c.get("id", "")), "UREG-") for c in cases), default=0)) if wrong else None
    if case or dropped: atomic_write_json(p, {**doc, "cases": [c for c in cases if c["id"] not in dropped] + ([case] if case else [])})
    return case, dropped


def run_user_regression_suite(regressions_path: Path = DEFAULT_REGRESSIONS_PATH, *, reviewer_fn: Any = None, data_dir: Path | None = None) -> dict[str, Any]:
    """Execute user regression cases; requires status=='checked', passing D3 gate, and zero repeat of forbidden (id, metric) under ANY spec."""
    from .agent import review_rule
    from .store import DEFAULT_DATA_DIR, load_version_data

    p = Path(regressions_path)
    if not p.exists(): return {"suite_path": str(p), "total": 0, "passed": 0, "failed": 0, "cases": []}
    doc = json.loads(p.read_text())
    fn, ddir = reviewer_fn or review_rule, data_dir or DEFAULT_DATA_DIR
    rows = []
    for c in doc.get("cases", []):
        vdata = load_version_data(c["version"], ddir)
        rev = fn(c["rule_text"], vdata)
        status, findings, emitted_specs = rev.get("status"), rev.get("findings") or [], rev.get("specs_run") or []
        fmet = c.get("forbidden_metric")
        repeated = any(f.get("id") == c["forbidden_finding_id"] and (fmet is None or f.get("metric") == fmet) for f in findings)
        status_ok = (status == "checked") and bool(emitted_specs)
        gate_ok = bool((rev.get("evidence_gate") or {}).get("passed"))
        passed = status_ok and gate_ok and not repeated
        rows.append({
            "id": c["id"], "source_mark_id": c["source_mark_id"], "version": c["version"],
            "forbidden_finding_id": c["forbidden_finding_id"], "forbidden_metric": fmet,
            "passed": passed, "status_valid": status_ok, "repeated_wrong_finding": repeated,
            "emitted_finding_ids": [f.get("id") for f in findings], "status": status, "evidence_gate_passed": gate_ok,
        })
    return {"suite_path": str(p), "total": len(rows), "passed": sum(r["passed"] for r in rows), "failed": sum(not r["passed"] for r in rows), "cases": rows}
