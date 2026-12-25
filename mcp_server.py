"""R5 MCP server exposing First Occupant tools over stdio (<=250 lines, OWASP LLM06 hardened).

Hardened after multi-family panel audit:
  - Server enforces author='agent' on every mark_finding call (agents can NEVER spoof human marks).
  - All storage paths are strictly confined inside slice-b/ or the OS temp directory (no arbitrary file overwrite).
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

SLICE_B = Path(__file__).resolve().parent
if str(SLICE_B) not in sys.path:
    sys.path.insert(0, str(SLICE_B))

from first_occupant.agent import DEFAULT_ENDPOINT, DEFAULT_MODEL, review_rule
from first_occupant.marks import (
    DEFAULT_MARKS_PATH,
    DEFAULT_REGRESSIONS_PATH,
    annotate_review_with_marks,
    compute_counter_metric,
    record_mark,
)
from first_occupant.store import (
    DEFAULT_DATA_DIR,
    DEFAULT_STORE_DIR,
    VersionStore,
    build_timeline,
    diff_reviews,
    load_version_data,
)
from first_occupant.wording import in_short

mcp = FastMCP("first-occupant")
_ALLOWED_ROOTS = (SLICE_B.resolve(), Path(tempfile.gettempdir()).resolve())


def _safe_path(raw: str | None, default: Path) -> Path:
    """Confine caller-provided paths strictly within slice-b/ or tempdir (OWASP LLM06 path guard)."""
    if not raw:
        return default
    cand = Path(raw).expanduser().resolve()
    if any(cand == r or r in cand.parents for r in _ALLOWED_ROOTS):
        return cand
    raise ValueError(f"Path outside allowed workspace/temp roots blocked by OWASP LLM06 guard: {raw}")


def _store_path(store_dir: str | None) -> Path:
    env_d = os.environ.get("FIRST_OCCUPANT_STORE")
    return _safe_path(store_dir or env_d, DEFAULT_STORE_DIR)


def _marks_path(store_dir: str | None, marks_file: str | None = None) -> Path:
    if marks_file:
        return _safe_path(marks_file, DEFAULT_MARKS_PATH)
    if store_dir:
        return _store_path(store_dir) / "marks.json"
    return _safe_path(os.environ.get("FIRST_OCCUPANT_MARKS"), DEFAULT_MARKS_PATH)


@mcp.tool()
def review_version(
    version: str,
    rule: str,
    label: str = "mcp",
    store_dir: str = "",
    marks_file: str = "",
    endpoint: str = "",
    model: str = "",
) -> dict[str, Any]:
    """Review a saved version of the building against a plain-language rule using the local-only agent."""
    sdir = _store_path(store_dir or None)
    mpath = _marks_path(store_dir or None, marks_file or None)
    ep = endpoint or os.environ.get("FIRST_OCCUPANT_ENDPOINT", DEFAULT_ENDPOINT)
    mdl = model or os.environ.get("FIRST_OCCUPANT_MODEL", DEFAULT_MODEL)
    vdata = load_version_data(version, DEFAULT_DATA_DIR)
    rev = review_rule(rule, vdata, endpoint=ep, model=mdl)
    annotate_review_with_marks(rev, mpath)
    saved = VersionStore(sdir).save(rev, label=label)
    return {
        "version": rev["requested_version"],
        "resolved_version": rev["version"],
        "status": rev["status"],
        **in_short(rev, vdata),
        "specs_run": rev["specs_run"],
        "findings_count": len(rev.get("findings") or []),
        "findings": rev.get("findings") or [],
        "evidence_gate": rev["evidence_gate"],
        "marks_summary": rev.get("marks_summary"),
        "spans": rev.get("spans"),
        "homes_measured": rev.get("homes_measured"),
        "homes_total": rev.get("homes_total"),
        "unmeasured_homes": rev.get("unmeasured_homes"),
        "assumptions": rev.get("assumptions"),
        "conversion_notes": rev.get("conversion_notes"),
        "injection_warnings": rev.get("injection_warnings"),
        "cannot_check_reason": rev.get("cannot_check_reason"),
        "clarification_question": rev.get("clarification_question"),
        "latency_s": rev.get("latency_s"),
        "saved": str(saved),
    }


@mcp.tool()
def diff_versions(
    from_version: str,
    to_version: str,
    label: str = "mcp",
    store_dir: str = "",
    keyed_by_rule: bool = False,
) -> dict[str, Any]:
    """Diff two previously saved version reviews (enforces matching specs_run and checked status). `gone_ids` are rooms no longer in the version: not fixed."""
    store = VersionStore(_store_path(store_dir or None))
    return diff_reviews(store.load(from_version, label), store.load(to_version, label), keyed_by_rule=keyed_by_rule)


@mcp.tool()
def timeline(
    label: str = "mcp",
    store_dir: str = "",
    marks_file: str = "",
    keyed_by_rule: bool = False,
) -> dict[str, Any]:
    """Return the version timeline, North Star proxy fix rate, and live human-mark counter-metric."""
    sdir = _store_path(store_dir or None)
    mpath = _marks_path(store_dir or None, marks_file or None)
    tl = build_timeline(VersionStore(sdir), label=label, keyed_by_rule=keyed_by_rule)
    cm = compute_counter_metric(mpath)
    tl["north_star"]["counter_metric_status"] = cm["status"]
    tl["north_star"]["counter_metric"] = cm
    return tl


@mcp.tool()
def mark_finding(
    version: str,
    finding_id: str,
    mark: str,
    note: str = "",
    rule_text: str = "",
    store_dir: str = "",
    marks_file: str = "",
    regressions_file: str = "",
) -> dict[str, Any]:
    """Record an agent-authored mark (right|wrong|change|accept), or take back the agent's own with undo; server hardcodes author='agent' and confines file paths."""
    sdir = _store_path(store_dir or None)
    mpath = _marks_path(store_dir or None, marks_file or None)
    rpath = _safe_path(regressions_file, sdir / "user_regressions.json" if store_dir else DEFAULT_REGRESSIONS_PATH)
    return record_mark(
        version=version,
        finding_id=finding_id,
        mark=mark,
        note=note,
        rule_text=rule_text or None,
        author="agent",  # Hardcoded server-side (OWASP LLM06: caller cannot spoof author='human')
        marks_path=mpath,
        store_dir=sdir,
        regressions_path=rpath,
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")
