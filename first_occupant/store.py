"""Persistent JSON version store, spec-comparable cross-version diff, and North Star history computation."""
from __future__ import annotations

import json, re, time
from pathlib import Path
from typing import Any
from .marks import DEFAULT_MARKS_PATH, compute_counter_metric

SLICE_B = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR, DEFAULT_STORE_DIR = SLICE_B / "data" / "versions", SLICE_B / "store"
READ_HERE = Path.home() / ".first-occupant" / "versions"  # models newer than the shipped versions, read on this computer (library.py)


def version_sort_key(ver: str) -> tuple[int, str]:
    m = re.match(r"v(\d+)(.*)", ver)
    return (int(m.group(1)), m.group(2)) if m else (9999, ver)


def load_version_data(version: str, data_dir: Path = DEFAULT_DATA_DIR) -> dict[str, Any]:
    """Load an extracted version JSON; sanitizes path and aliases v29-final -> v29, v54 -> v53."""
    req, resolved, alias_note = version.strip(), version.strip(), None
    if not re.fullmatch(r"[A-Za-z0-9._-]+", req) or ".." in req: raise ValueError(f"Invalid version identifier: {version!r}")
    if req == "v29-final": resolved, alias_note = "v29", "v29-final resolves to canonical v29 (P3_MODEL_V29_ZT.3dm)."
    elif req == "v54": resolved, alias_note = "v53", "v54 has no .3dm change; per 2026-11-23-v54/README.md, v53 (P3_MODEL_V53_ZT.3dm) stands."
    base = Path(data_dir).resolve(); path = (base / f"{resolved}.json").resolve()
    if base == DEFAULT_DATA_DIR.resolve() and not path.exists(): base = READ_HERE.resolve(); path = (base / f"{resolved}.json").resolve()
    if path.parent != base or not path.exists(): raise FileNotFoundError(f"Version data not found: {path}")
    data = json.loads(path.read_text()); data.update({"requested_version": req, "resolved_version": resolved, "alias_note": alias_note})
    return data


def _holds(finding_id: str, rev: dict[str, Any]) -> bool:
    """Whether a finding that is gone from this review was fixed: the rule was checked again, and the room is still there and passes."""
    verdicts = {k: ok for step in rev.get("tool_trace") or [] for k, ok in ((step.get("result") or {}).get("verdicts") or {}).items()}
    return rev.get("status", "checked") == "checked" and (not verdicts or finding_id.startswith("building:") or verdicts.get(finding_id) is not None)


def diff_reviews(old_rev: dict[str, Any], new_rev: dict[str, Any], *, keyed_by_rule: bool = False) -> dict[str, Any]:
    """Compare two saved reviews; enforces checked status AND matching compiled specs_run before reporting fixes."""
    meta = {"from_version": old_rev.get("requested_version", old_rev.get("version")), "from_resolved_version": old_rev.get("version"),
            "to_version": new_rev.get("requested_version", new_rev.get("version")), "to_resolved_version": new_rev.get("version")}
    def _uncomp(msg: str) -> dict[str, Any]:
        return {**meta, "comparable": False, "warning": msg, "fixed_count": 0, "new_count": 0, "unchanged_count": 0,
                "gone_count": 0, "gone_ids": [], "fixed_ids": [], "new_ids": [], "unchanged_ids": [], "fixed_details": [], "new_details": [], "unchanged_details": []}
    if not all(("reviews" in r or r.get("status") == "checked") for r in (old_rev, new_rev)):
        return _uncomp("Non-comparable review status (cannot treat non-checked review as fixes).")
    if "reviews" not in old_rev and "reviews" not in new_rev:
        ospecs, nspecs = old_rev.get("specs_run"), new_rev.get("specs_run")
        if ospecs and nspecs and ospecs != nspecs:
            return _uncomp(f"Non-comparable compiled specs across versions ({ospecs} != {nspecs}).")
    use_rk = keyed_by_rule or ("reviews" in old_rev and "reviews" in new_rev)
    def _collect(rev: dict[str, Any]) -> dict[str, dict[str, Any]]:
        if "reviews" in rev and use_rk:
            return {f"{r.get('rule_id') or f'R{i+1}'}::{f['id']}": f for i, r in enumerate(rev["reviews"]) for f in r.get("findings", [])}
        return {f["id"]: f for f in rev.get("findings", [])}
    old_map, new_map, again = _collect(old_rev), _collect(new_rev), {r.get("rule_id") or f"R{i+1}": r for i, r in enumerate(new_rev.get("reviews") or [])}
    left, added, unchanged = sorted(set(old_map) - set(new_map)), sorted(set(new_map) - set(old_map)), sorted(set(old_map) & set(new_map))
    gone = [k for k in left if not _holds(old_map[k]["id"], again.get(k.split("::")[0], {"status": "not asked"}) if use_rk and again else new_rev)]
    fixed = [k for k in left if k not in gone]
    return {**meta, "comparable": True, "fixed_count": len(fixed), "new_count": len(added), "unchanged_count": len(unchanged),
            "fixed_ids": fixed, "new_ids": added, "unchanged_ids": unchanged, "gone_count": len(gone), "gone_ids": gone,
            "fixed_details": [{"id": k, "old_value": old_map[k]["value"], "unit": old_map[k]["unit"]} for k in fixed],
            "new_details": [{"id": k, "new_value": new_map[k]["value"], "unit": new_map[k]["unit"]} for k in added],
            "unchanged_details": [{"id": k, "old_value": old_map[k]["value"], "new_value": new_map[k]["value"], "unit": old_map[k]["unit"]} for k in unchanged]}


class VersionStore:
    """File-backed JSON store persisting checks, measurements, comments, and traces per version."""
    def __init__(self, root: Path = DEFAULT_STORE_DIR) -> None:
        self.root = Path(root); self.root.mkdir(parents=True, exist_ok=True)
    def _path(self, version: str, label: str = "default") -> Path:
        return self.root / f"{re.sub(r'[^A-Za-z0-9._-]+', '_', f'{version}__{label}')}.json"
    def save(self, review: dict[str, Any], label: str = "default") -> Path:
        p = self._path(review.get("requested_version") or review.get("version") or "unknown", label)
        p.write_text(json.dumps({"saved_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "label": label, **review}, indent=2)); return p
    def load(self, version: str, label: str = "default") -> dict[str, Any]:
        p = self._path(version, label)
        if not p.exists(): raise FileNotFoundError(f"No stored review for version={version!r}, label={label!r} at {p}")
        return json.loads(p.read_text())
    def list_versions(self, label: str = "default") -> list[str]:
        suffix = f"__{re.sub(r'[^A-Za-z0-9._-]+', '_', label)}.json"
        return sorted([p.name[: -len(suffix)] for p in self.root.glob(f"*{suffix}")], key=version_sort_key)


def build_timeline(store: VersionStore, label: str = "default", *, keyed_by_rule: bool = False, marks_path: Path = DEFAULT_MARKS_PATH) -> dict[str, Any]:
    """Compute chronological version history, North Star proxy, and live R6 counter-metric."""
    vers, rows, transitions, prev_rev = store.list_versions(label=label), [], [], None
    total_prior = total_fixed = total_new = 0
    for v in vers:
        rev = store.load(v, label=label)
        row = {"version": v, "resolved_version": rev.get("version"), "findings_count": len(rev.get("findings", [])), "fixed_from_prev": 0, "gone_from_prev": 0, "new_from_prev": 0, "unchanged_from_prev": 0}
        if prev_rev is not None:
            d = diff_reviews(prev_rev, rev, keyed_by_rule=keyed_by_rule)
            row.update({"fixed_from_prev": d["fixed_count"], "gone_from_prev": d["gone_count"], "new_from_prev": d["new_count"], "unchanged_from_prev": d["unchanged_count"]})
            total_prior += len(prev_rev.get("findings", [])); total_fixed += d["fixed_count"]; total_new += d["new_count"]; transitions.append(d)
        rows.append(row); prev_rev = rev
    cm = compute_counter_metric(marks_path)
    return {"label": label, "versions_count": len(vers), "versions": rows, "transitions": transitions,
            "north_star": {"metric_name": "Findings fixed in the next version (retrospective proxy)", "is_proxy": True,
                           "honesty_note": "Retrospective history proves a measured finding disappeared between N and N+1, NOT that it disappeared because of a comment.",
                           "total_prior_finding_opportunities": total_prior, "total_fixed_in_next_version": total_fixed, "total_new_findings_introduced": total_new,
                           "next_version_fix_rate_pct": round(100.0 * total_fixed / total_prior, 2) if total_prior else 0.0,
                           "counter_metric_name": "Share of comments marked wrong by a human reviewer", "counter_metric_status": cm["status"], "counter_metric": cm}}
