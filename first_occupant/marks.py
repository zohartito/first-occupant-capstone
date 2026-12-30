"""R6 human-in-the-loop learning loop: locked marks store, human-only accept muting, strict regressions, counter-metric (<=250 lines)."""
from __future__ import annotations

import fcntl
import json
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .regressions import DEFAULT_REGRESSIONS_PATH, SETTINGS, SLICE_B, atomic_write_json, number_in, revise_cases, run_user_regression_suite

DEFAULT_STORE_DIR = SETTINGS.store
DEFAULT_MARKS_PATH = DEFAULT_STORE_DIR / "marks.json"
VALID_MARKS = ("right", "wrong", "change", "accept")
UNDO = "undo"  # takes back his marks on one finding of one version; what happened stays on file


@contextmanager
def _lock_file(path: Path):
    lp = Path(path).with_suffix(".lock")
    lp.parent.mkdir(parents=True, exist_ok=True)
    with lp.open("a+") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try: yield
        finally: fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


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


def standing(marks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The marks that were not taken back."""
    gone = {mark_id for m in marks for mark_id in m.get("takes_back") or ()}
    return [m for m in marks if m.get("mark") != UNDO and m.get("mark_id") not in gone]


_NEEDS = {"<": ">=", "<=": ">", ">": "<=", ">=": "<", "==": "!="}  # a rule that flags rooms under 120 needs them to be 120 or more


def _needs(finding: dict[str, Any]) -> str | None:
    return _NEEDS.get(finding.get("op")) if finding.get("mode") == "flag_if" else finding.get("op")


def _same_limit(prior: dict[str, Any], finding: dict[str, Any]) -> bool:
    """A mark saved without its limit is taken to be about this one."""
    return prior.get("op") is None or (_needs(prior) == _needs(finding) and abs(float(prior["threshold"]) - float(finding["threshold"])) <= 1e-6)


def _replaces(new: dict[str, Any], old: dict[str, Any]) -> bool:
    """Whether a mark speaks for what an earlier one of the same author judged: the same finding of the same version, at the same limit."""
    return (all(new.get(k) == old.get(k) for k in ("version", "finding_id")) and new.get("author", "human") == old.get("author", "human")
            and new.get("metric") in (None, old.get("metric")) and (old.get("op") is None if new.get("op") is None else _same_limit(old, new)))


def _save_marks(marks: list[dict[str, Any]], marks_path: Path) -> Path:
    return atomic_write_json(marks_path, {"schema_version": "slice-b.marks/1", "marks": marks, "counter_metric": compute_counter_metric_from_list(marks)})


def compute_counter_metric_from_list(marks: list[dict[str, Any]]) -> dict[str, Any]:
    """Wrong-share over latest-marked unique human findings (separating agent-authored marks)."""
    latest: list[dict[str, Any]] = []
    for m in standing(marks): latest = [old for old in latest if not _replaces(m, old)] + [m]
    cur = [m for m in latest if m.get("author", "human") == "human"]
    agent_latest = [m for m in latest if m.get("author", "human") != "human"]
    counts = {k: sum(1 for m in cur if m.get("mark") == k) for k in VALID_MARKS}
    total = len(cur)
    rate = round(100.0 * counts["wrong"] / total, 2) if total else None
    vers = len({m.get("version") for m in cur})
    extra = f" (+{len(agent_latest)} agent mark(s) excluded from human share)" if agent_latest else ""
    if total:
        status = f"{counts['wrong']}/{total} ({rate}%) unique human-marked comments marked wrong across {vers} version(s) [right={counts['right']}, wrong={counts['wrong']}, change={counts['change']}, accept={counts['accept']}]{extra}"
    elif agent_latest: status = f"0 human marks recorded ({len(agent_latest)} agent mark(s) excluded from human share)"
    else: status = "0 human marks recorded" + (" in store/marks.json (live counter-metric ready; awaiting Zohar's R3 marks)" if SETTINGS.is_p3 else "")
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
    lead = next((e for e in finding.get("evidence") or [] if e.get("metric") == finding.get("metric")), finding)
    return {**{k: finding.get(k) for k in ("metric", "op", "threshold", "value", "unit", "mode")}, **({"at_most": True} if lead.get("at_most") else {})}


def _find_context_in_store(store_dir: Path, version: str, finding_id: str, metric: str | None = None, rule_text: str | None = None) -> dict[str, Any]:
    """Locate stored review metadata (rule_text, originating spec, finding payload) matching (version, finding_id, metric): in a review of this very rule if there is one, else in the latest."""
    found: dict[str, Any] = {}
    dirs = [store_dir] + ([SLICE_B / "runs" / "r2-v55" / "store"] if SETTINGS.is_p3 and store_dir.resolve() == DEFAULT_STORE_DIR.resolve() else [])
    for d in dirs:
        if not d.exists(): continue
        for p in sorted(d.rglob(f"{version}__*.json"), reverse=True):
            try: doc = json.loads(p.read_text())
            except Exception: continue
            for rev in (doc["reviews"] if "reviews" in doc else [doc]):
                for f in rev.get("findings") or []:
                    if f.get("id") == finding_id and (metric is None or f.get("metric") == metric):
                        this = {"rule_text": rev.get("rule_text"), "spec": _spec_for_finding(rev, f), **_about(f), "source_review": str(p)}
                        if rule_text in (None, rev.get("rule_text")): return this
                        found = found or this
    return found


def _from_his_marks(marks: list[dict[str, Any]], version: str, finding_id: str, metric: str | None, author: str, rule_text: str | None) -> dict[str, Any]:
    """The finding as the last standing mark on it had it, or the last one made on this rule: for a mark that comes without a saved review."""
    mine = [m for m in standing(marks) if (m.get("version"), m.get("finding_id"), m.get("author", "human")) == (version, finding_id, author) and metric in (None, m.get("metric")) and rule_text in (None, m.get("rule_text"))]
    return {k: mine[-1].get(k) for k in ("rule_text", "spec", "metric", "op", "threshold", "value", "unit", "mode", "at_most", "source_review")} if mine else {}


def record_mark(
    *, version: str, finding_id: str, mark: str, note: str = "", rule_text: str | None = None,
    metric: str | None = None, author: str = "human", marks_path: Path = DEFAULT_MARKS_PATH,
    store_dir: Path | None = None, regressions_path: Path = DEFAULT_REGRESSIONS_PATH, context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Record a mark under flock; on 'wrong', requires real finding context (or explicit rule_text) and writes regression first.
    `context` is the finding itself, with its rule_text and spec, when it was measured without a saved review."""
    mk = mark.strip().lower()
    if mk not in (*VALID_MARKS, UNDO): raise ValueError(f"Invalid mark {mark!r}; expected one of {(*VALID_MARKS, UNDO)}")
    fid, exp_metric = _split_finding_ref(finding_id, metric)
    sdir, author = store_dir if store_dir is not None else Path(marks_path).parent, author.strip().lower() or "human"
    with _lock_file(marks_path):
        marks = load_marks(marks_path)
        next_id = max((number_in(str(m.get("mark_id", "")), "M") for m in marks), default=0) + 1
        ctx = {"rule_text": context.get("rule_text"), "spec": context.get("spec"), **_about(context)} if context else _from_his_marks(marks, version.strip(), fid, exp_metric, author, rule_text)
        if not context and (mk != UNDO or not ctx): ctx = _find_context_in_store(sdir, version.strip(), fid, exp_metric, rule_text) or ctx  # what is taken back is the mark, whatever was reviewed since
        resolved_rule = rule_text or ctx.get("rule_text")
        if mk == "wrong" and not resolved_rule:
            raise ValueError(f"Cannot record 'wrong' mark for {fid!r} on {version!r}: no matching stored finding found (pass --rule or check finding ID)")
        if mk != UNDO and not ctx and any((m.get("finding_id"), m.get("author", "human")) == (fid, author) for m in standing(marks)):  # without its limit it would show nowhere, and still count
            raise ValueError(f"Cannot record {mk!r} mark for {fid!r} on {version!r}: no matching stored finding found" + (f" for the rule {rule_text!r}" if rule_text else "") + f", and the marks on it so far are for other limits or versions (review the rule on {version} first)")
        rec = {
            "mark_id": f"M{next_id:04d}", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "author": author, "version": version.strip(), "finding_id": fid,
            "mark": mk, "note": note.strip(), "rule_text": resolved_rule, "spec": ctx.get("spec"),
            "metric": exp_metric or ctx.get("metric"), "op": ctx.get("op"), "threshold": ctx.get("threshold"),
            "value": ctx.get("value"), "unit": ctx.get("unit"), "mode": ctx.get("mode"), "source_review": ctx.get("source_review"),
            **({"at_most": True} if ctx.get("at_most") else {}),
        }
        earlier = [m for m in standing(marks) if _replaces(rec, m)]
        if mk == UNDO:
            if not earlier: raise ValueError(f"There is no mark on {fid!r} in {version!r} to take back")
            rec["takes_back"] = [m["mark_id"] for m in earlier]
        regression_case, dropped = revise_cases(regressions_path, rec if mk == "wrong" else None, [m for m in earlier if m["mark"] == "wrong"])  # a change of mind takes the old test away
        marks.append(rec)
        _save_marks(marks, marks_path)
        return {"mark": rec, "marks_path": str(marks_path), "regression_case": regression_case, "dropped_regressions": dropped, "counter_metric": compute_counter_metric_from_list(marks)}


def _accept_still_valid(prior: dict[str, Any], finding: dict[str, Any]) -> bool:
    """An 'accept' mark only mutes when the limit is the same AND measured breach has not worsened."""
    if prior.get("mark") != "accept" or prior.get("author", "human") != "human" or not _same_limit(prior, finding): return False
    pval, fth, fval, op = prior.get("value"), finding.get("threshold"), finding.get("value"), _needs(finding)
    if prior.get("op") is None or type(pval) not in (int, float): return pval == fval if pval is not None else prior.get("version") == finding.get("version")
    miss = {"<=": lambda v: v, "<": lambda v: v, ">=": lambda v: -v, ">": lambda v: -v}.get(op, lambda v: abs(v - fth))
    return miss(float(fval)) <= miss(float(pval)) + 1e-6


def _mark_on(finding: dict[str, Any], marks: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The mark that speaks for a finding: the last one at its limit, on its own version if there is one, else the last one on it at another limit."""
    mine = [m for m in marks if m.get("finding_id") == finding.get("id", "")]
    if any(m.get("metric") is not None for m in mine): mine = [m for m in mine if m.get("metric") == finding.get("metric")]
    here = lambda m: (_same_limit(m, finding), _same_limit(m, finding) and m.get("version") == finding.get("version"))
    return max(enumerate(mine), key=lambda p: (*here(p[1]), p[0]), default=(0, None))[1]


def annotate_review_with_marks(review: dict[str, Any], marks_path: Path = DEFAULT_MARKS_PATH) -> dict[str, Any]:
    """Attach earlier human marks beside matching (finding_id, metric); 'accept' mutes only while rule/severity hold, and an agent's mark never does."""
    his = [m for m in standing(load_marks(marks_path)) if m.get("author", "human") == "human"]
    active = accepted = marked = 0
    for f in review.get("findings") or []:
        if prior := _mark_on(f, his):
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
