"""R6 human-in-the-loop learning loop: locked marks store, human-only accept muting, strict regressions, counter-metric (<=250 lines)."""
from __future__ import annotations

import fcntl
import json
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

SLICE_B = Path(__file__).resolve().parent.parent
DEFAULT_STORE_DIR = SLICE_B / "store"
DEFAULT_MARKS_PATH = DEFAULT_STORE_DIR / "marks.json"
DEFAULT_REGRESSIONS_PATH = SLICE_B / "evals" / "user_regressions.json"
VALID_MARKS = ("right", "wrong", "change", "accept")


@contextmanager
def _lock_file(path: Path):
    lp = Path(path).with_suffix(".lock")
    lp.parent.mkdir(parents=True, exist_ok=True)
    with lp.open("a+") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try: yield
        finally: fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> Path:
    p = Path(path)
    if p.exists() and p.is_dir(): raise IsADirectoryError(f"Cannot write JSON to directory: {p}")
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.{time.time_ns()}.tmp")
    tmp.write_text(json.dumps(payload, indent=2)); tmp.replace(p); return p


def _split_finding_ref(finding_id: str, metric: str | None = None) -> tuple[str, str | None]:
    fid = finding_id.strip()
    if metric: return fid, metric.strip()
    if "@" in fid:
        base, m = fid.rsplit("@", 1); return base.strip(), m.strip() or None
    return fid, None


def load_marks(marks_path: Path = DEFAULT_MARKS_PATH) -> list[dict[str, Any]]:
    p = Path(marks_path)
    if not p.exists(): return []
    data = json.loads(p.read_text())
    return data.get("marks", []) if isinstance(data, dict) else list(data)


def _save_marks(marks: list[dict[str, Any]], marks_path: Path) -> Path:
    return _atomic_write_json(marks_path, {"schema_version": "slice-b.marks/1", "marks": marks, "counter_metric": compute_counter_metric_from_list(marks)})


def compute_counter_metric_from_list(marks: list[dict[str, Any]]) -> dict[str, Any]:
    """Wrong-share over latest-marked unique human findings (separating agent-authored marks)."""
    human_latest: dict[tuple[str, str, str | None], dict[str, Any]] = {}
    agent_latest: dict[tuple[str, str, str | None], dict[str, Any]] = {}
    for m in marks:
        key = (str(m.get("version", "")), str(m.get("finding_id", "")), m.get("metric"))
        (human_latest if m.get("author", "human") == "human" else agent_latest)[key] = m
    cur = list(human_latest.values())
    counts = {k: sum(1 for m in cur if m.get("mark") == k) for k in VALID_MARKS}
    total = len(cur)
    rate = round(100.0 * counts["wrong"] / total, 2) if total else None
    vers = len({m.get("version") for m in cur})
    extra = f" (+{len(agent_latest)} agent mark(s) excluded from human share)" if agent_latest else ""
    if total:
        status = f"{counts['wrong']}/{total} ({rate}%) unique human-marked comments marked wrong across {vers} version(s) [right={counts['right']}, wrong={counts['wrong']}, change={counts['change']}, accept={counts['accept']}]{extra}"
    elif agent_latest: status = f"0 human marks recorded ({len(agent_latest)} agent mark(s) excluded from human share)"
    else: status = "0 human marks recorded in store/marks.json (live counter-metric ready; awaiting Zohar's R3 marks)"
    return {"total_marks": total, "total_events": len(marks), "human_marks": total, "agent_marks": len(agent_latest),
            "denominator": "latest_unique_human_findings", "counts": counts, "wrong_share_pct": rate, "status": status}


def compute_counter_metric(marks_path: Path = DEFAULT_MARKS_PATH) -> dict[str, Any]:
    return compute_counter_metric_from_list(load_marks(marks_path))


def _spec_for_finding(rev: dict[str, Any], finding: dict[str, Any]) -> Any:
    cid = finding.get("tool_call_id")
    for st in rev.get("tool_trace") or []:
        res = st.get("result")
        if st.get("tool") == "run_check" and isinstance(res, dict) and cid and res.get("tool_call_id") == cid and res.get("spec") is not None:
            return res["spec"]
    specs = rev.get("specs_run") or []
    return specs[0] if specs else None


def _about(finding: dict[str, Any]) -> dict[str, Any]:
    return {k: finding.get(k) for k in ("metric", "op", "threshold", "value", "unit", "mode")}


def _find_context_in_store(store_dir: Path, version: str, finding_id: str, metric: str | None = None) -> dict[str, Any]:
    """Locate stored review metadata (rule_text, originating spec, finding payload) matching (version, finding_id, metric)."""
    dirs = [store_dir] + ([SLICE_B / "runs" / "r2-v55" / "store"] if store_dir.resolve() == DEFAULT_STORE_DIR.resolve() else [])
    for d in dirs:
        if not d.exists(): continue
        for p in sorted(d.rglob(f"{version}__*.json"), reverse=True):
            try: doc = json.loads(p.read_text())
            except Exception: continue
            for rev in (doc["reviews"] if "reviews" in doc else [doc]):
                for f in rev.get("findings") or []:
                    if f.get("id") == finding_id and (metric is None or f.get("metric") == metric):
                        return {"rule_text": rev.get("rule_text"), "spec": _spec_for_finding(rev, f), **_about(f), "source_review": str(p)}
    return {}


def _parse_int_suffix(val: str, prefix: str) -> int:
    s = str(val)
    return int(s[len(prefix):]) if s.startswith(prefix) and s[len(prefix):].isdigit() else 0


def _append_wrong_regression(mark_rec: dict[str, Any], regressions_path: Path = DEFAULT_REGRESSIONS_PATH) -> dict[str, Any]:
    """Atomically append a regression test case whenever a reviewer marks a finding 'wrong'."""
    p = Path(regressions_path)
    if p.exists() and p.is_dir(): raise IsADirectoryError(f"Regressions path is a directory: {p}")
    doc = json.loads(p.read_text()) if p.exists() else {"schema_version": "slice-b.user-regressions/1", "cases": []}
    cases = doc.setdefault("cases", [])
    next_n = max((_parse_int_suffix(str(c.get("id", "")), "UREG-") for c in cases), default=0) + 1
    case = {
        "id": f"UREG-{next_n:03d}", "source_mark_id": mark_rec["mark_id"], "author": mark_rec.get("author", "human"),
        "created_at": mark_rec["timestamp"], "version": mark_rec["version"],
        "forbidden_finding_id": mark_rec["finding_id"], "forbidden_metric": mark_rec.get("metric"),
        "rule_text": mark_rec["rule_text"], "flagged_spec": mark_rec.get("spec"), "human_note": mark_rec.get("note", ""),
        "pass_definition": (
            f"Reviewer ({mark_rec.get('author', 'human')}) marked '{mark_rec['finding_id']}' (metric={mark_rec.get('metric')}) "
            f"on {mark_rec['version']} WRONG (note: {mark_rec.get('note') or 'none'}). Passes only if a fresh review returns "
            f"status='checked' with passing D3 gate and does NOT emit that false finding under any spec."
        ),
    }
    cases.append(case); _atomic_write_json(p, doc); return case


def record_mark(
    *, version: str, finding_id: str, mark: str, note: str = "", rule_text: str | None = None,
    metric: str | None = None, author: str = "human", marks_path: Path = DEFAULT_MARKS_PATH,
    store_dir: Path | None = None, regressions_path: Path = DEFAULT_REGRESSIONS_PATH, context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Record a mark under flock; on 'wrong', requires real finding context (or explicit rule_text) and writes regression first.
    `context` is the finding itself, with its rule_text and spec, when it was measured without a saved review."""
    mk = mark.strip().lower()
    if mk not in VALID_MARKS: raise ValueError(f"Invalid mark {mark!r}; expected one of {VALID_MARKS}")
    fid, exp_metric = _split_finding_ref(finding_id, metric)
    sdir = store_dir if store_dir is not None else Path(marks_path).parent
    with _lock_file(marks_path):
        marks = load_marks(marks_path)
        next_id = max((_parse_int_suffix(str(m.get("mark_id", "")), "M") for m in marks), default=0) + 1
        ctx = {"rule_text": context.get("rule_text"), "spec": context.get("spec"), **_about(context)} if context else _find_context_in_store(sdir, version.strip(), fid, exp_metric)
        resolved_rule = rule_text or ctx.get("rule_text")
        if mk == "wrong" and not resolved_rule:
            raise ValueError(f"Cannot record 'wrong' mark for {fid!r} on {version!r}: no matching stored finding found (pass --rule or check finding ID)")
        rec = {
            "mark_id": f"M{next_id:04d}", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "author": author.strip().lower() or "human", "version": version.strip(), "finding_id": fid,
            "mark": mk, "note": note.strip(), "rule_text": resolved_rule, "spec": ctx.get("spec"),
            "metric": exp_metric or ctx.get("metric"), "op": ctx.get("op"), "threshold": ctx.get("threshold"),
            "value": ctx.get("value"), "unit": ctx.get("unit"), "mode": ctx.get("mode"), "source_review": ctx.get("source_review"),
        }
        regression_case = _append_wrong_regression(rec, regressions_path) if mk == "wrong" else None
        marks.append(rec)
        _save_marks(marks, marks_path)
        return {"mark": rec, "marks_path": str(marks_path), "regression_case": regression_case, "counter_metric": compute_counter_metric_from_list(marks)}


def latest_marks_by_finding(marks_path: Path = DEFAULT_MARKS_PATH, *, human_only: bool = True) -> dict[tuple[str, str | None], dict[str, Any]]:
    """Latest mark per (finding_id, metric); defaults to human_only=True so agent marks never mute human reviews."""
    out: dict[tuple[str, str | None], dict[str, Any]] = {}
    for m in load_marks(marks_path):
        if human_only and m.get("author", "human") != "human": continue
        if m.get("finding_id"): out[(m["finding_id"], m.get("metric"))] = m
    return out


_NEEDS = {"<": ">=", "<=": ">", ">": "<=", ">=": "<", "==": "!="}  # a rule that flags rooms under 120 needs them to be 120 or more


def _needs(finding: dict[str, Any]) -> str | None:
    return _NEEDS.get(finding.get("op")) if finding.get("mode") == "flag_if" else finding.get("op")


def _same_limit(prior: dict[str, Any], finding: dict[str, Any]) -> bool:
    """A mark saved without its limit is taken to be about this one."""
    return prior.get("op") is None or (_needs(prior) == _needs(finding) and abs(float(prior["threshold"]) - float(finding["threshold"])) <= 1e-6)


def _accept_still_valid(prior: dict[str, Any], finding: dict[str, Any]) -> bool:
    """An 'accept' mark only mutes when the limit is the same AND measured breach has not worsened."""
    if prior.get("mark") != "accept" or prior.get("author", "human") != "human" or not _same_limit(prior, finding): return False
    pval, fth, fval, op = prior.get("value"), finding.get("threshold"), finding.get("value"), _needs(finding)
    if prior.get("op") is None or type(pval) not in (int, float): return pval == fval if pval is not None else prior.get("version") == finding.get("version")
    miss = {"<=": lambda v: v, "<": lambda v: v, ">=": lambda v: -v, ">": lambda v: -v}.get(op, lambda v: abs(v - fth))
    return miss(float(fval)) <= miss(float(pval)) + 1e-6


def annotate_review_with_marks(review: dict[str, Any], marks_path: Path = DEFAULT_MARKS_PATH) -> dict[str, Any]:
    """Attach earlier human marks beside matching (finding_id, metric); 'accept' mutes only while rule/severity hold."""
    by_key = latest_marks_by_finding(marks_path, human_only=True)
    active = accepted = marked = 0
    for f in review.get("findings") or []:
        fid, fmet = f.get("id", ""), f.get("metric")
        prior = by_key.get((fid, fmet)) or (by_key.get((fid, None)) if not any(k[0] == fid and k[1] is not None for k in by_key) else None)
        if prior:
            marked += 1
            is_acc = _accept_still_valid(prior, f)
            f["prior_mark"] = {**_about(prior), "mark_id": prior["mark_id"], "mark": prior["mark"], "author": prior.get("author", "human"), "version": prior["version"], "note": prior.get("note", ""),
                               "timestamp": prior["timestamp"], "same_limit": _same_limit(prior, f), "stale_accept": prior["mark"] == "accept" and not is_acc}
            f["accepted"], f["nag"] = is_acc, not is_acc
            accepted += int(is_acc); active += int(not is_acc)
        else:
            f["accepted"], f["nag"] = False, True; active += 1
    review["marks_summary"] = {"marks_path": str(marks_path), "matched_findings": marked, "active_nag_findings": active,
                               "accepted_muted_findings": accepted, "counter_metric": compute_counter_metric(marks_path)}
    return review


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
