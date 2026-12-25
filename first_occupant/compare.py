"""The same checks on two versions: what was fixed, what still fails, what is new, and the words for it (<=250 lines).

No AI is asked here, so both versions are held to exactly the same rule.
"""
from __future__ import annotations

from typing import Any

from .conditions import in_words, tidy
from .names import NAMES, YES_NO
from .store import diff_reviews
from .tools import BUILDING_METRICS, ROOM_METRICS, eval_clause, evidence_gate, run_check
from .trace_view import explain_spec_plain
from .wording import against, finding_in_words, first_up, gap, measured, plainly

_WORST = (False, None, True)


def compare(specs: list[dict[str, Any]], rule: str, old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """{"comparable": False, "warning"} when one version can't answer. Otherwise the difference, each room's verdict, both reviews, and `answer`.

    A failing room counts as fixed only if the other version has it and it passes there."""
    limits, reviews, verdicts = [limit for spec in specs for limit in _apart(spec)], [], []
    for vd in (old, new):
        ran = [run_check(spec, vd, tool_call_id=f"diff-rc-{i}") for i, spec in enumerate(limits)]
        if error := next((res["error"] for res in ran if "error" in res), None): return {"comparable": False, "warning": plainly(error)}
        by_id: dict[str, bool | None] = {}
        for tid, ok in (item for res in ran for item in res["verdicts"].items()): by_id[tid] = min(by_id.get(tid, True), ok, key=_WORST.index)
        verdicts.append(by_id)
        reviews.append({"version": vd["version"], "requested_version": vd["requested_version"], "rule_text": rule, "status": "checked", "specs_run": limits,
                        "findings": [f for res in ran for f in res["findings"]], "tool_trace": [{"turn": 1, "tool": "run_check", "args": {"spec": s}, "result": res} for s, res in zip(limits, ran)]})
        evidence_gate(reviews[-1])
    diff, (was, now) = diff_reviews(*reviews), verdicts
    plain = [explain_spec_plain(s) for s in specs]
    return {"diff": diff, "plain_spec": " ".join(plain), "plain_specs": plain, "from_verdicts": was, "to_verdicts": now, "from_count": list(was.values()).count(False),
            "to_count": list(now.values()).count(False), "reviews": reviews, "answer": _answer(limits, reviews, diff, was, now, old, new)}


def _apart(spec: dict[str, Any]) -> list[dict[str, Any]]:
    """Each limit on the project as a check of its own, so that one can be fixed while another still fails."""
    if spec.get("applies_to") != "building" or not isinstance(spec.get("all_of"), list) or spec.get("mode") == "flag_if": return [spec]
    shared = {k: v for k, v in spec.items() if k != "all_of"}
    return [limit for c in spec["all_of"] for limit in _apart({**shared, **c})]


# ---------- in words ----------
def _answer(limits: list[dict[str, Any]], reviews: list[dict[str, Any]], diff: dict[str, Any], was: dict[str, Any], now: dict[str, Any], old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Tone, headline, detail and facts like any other answer. Told from the old version: `states` says what became of each finding, and `new` lists the new
    problems. Told from the new one: `before` says how each finding was, and `no_longer` lists the problems that went away."""
    a, b = old["requested_version"], new["requested_version"]
    rooms, totals = [s for s in limits if s["applies_to"] != "building"], [s for s in limits if s["applies_to"] == "building"]
    flags = {f["id"]: f["mode"] == "flag_if" for review in reviews for f in review["findings"]}
    found, find = ({f["id"]: f for f in review["findings"]} for review in reviews)
    left = {i: _absent(i, now, new) for i in diff["gone_ids"]}
    states = {i: {"state": "gone", "words": words} for i, words in left.items()}
    states |= {i: {"state": "fixed", "words": f"{'no longer flagged' if flags[i] else 'fixed'} in {b}{_number(found[i], new)}"} for i in diff["fixed_ids"]}
    states |= {i: {"state": "still", "words": f"still {'flagged' if flags[i] else 'failing'} in {b}{_number(found[i], new, find[i])}"} for i in diff["unchanged_ids"]}
    before = {i: {"state": "still", "words": f"already {'flagged' if flags[i] else 'failing'} in {a}{_number(find[i], old, found[i])}"} for i in diff["unchanged_ids"]}
    before |= {i: {"state": "new", "words": f"{'not flagged' if flags[i] else 'met this rule'} in {a}{_number(find[i], old)}" if was.get(i) else _absent(i, was, old)} for i in diff["new_ids"]}
    parts = sorted(([_totals(totals, a, b, old, new)] if totals else []) + ([_rooms(rooms, a, b, was, now, diff, left)] if rooms else []), key=lambda p: ("fail", "hold", "pass").index(p["tone"]))
    first, rest = parts[0], parts[1:]
    return {"tone": first["tone"], "headline": first["headline"], "detail": " ".join([f"{p['headline']}." for p in rest] + [p["detail"] for p in parts if p["detail"]]),
            "facts": [{"text": text, "tone": tone} for text, tone in [(f"{a} → {b}", ""), *(fact for p in parts for fact in p["facts"])]], "states": states, "before": before,
            "new": [finding_in_words(f, new["building"]) for f in reviews[1]["findings"] if f["id"] in diff["new_ids"]],
            "no_longer": [{**finding_in_words(f, old["building"]), "words": states[f["id"]]["words"]} for f in reviews[0]["findings"] if f["id"] not in diff["unchanged_ids"]]}


def _number(f: dict[str, Any], other: dict[str, Any], there: dict[str, Any] | None = None) -> str:
    """What the other version measured, as in " (131.4 ft²)": for a finding that fails there too, the number that fails; else this one, if it now passes."""
    if (there or f)["metric"] in YES_NO: return ""
    if there: return f" ({'' if there['metric'] == f['metric'] else NAMES[there['metric']] + ' '}{measured(there['evidence'][0])})"
    place = other["building"] if f["target_type"] == "building" else next(r for r in other["rooms"] if r["id"] == f["id"])
    now = eval_clause({"metric": f["metric"], "op": f["op"], "value": f["threshold"]}, place, {**ROOM_METRICS, **BUILDING_METRICS})[1]
    return f" ({measured(now[0])})" if now and now[0]["passed"] is not f["evidence"][0]["passed"] else ""


def _absent(room: str, verdicts: dict[str, Any], vd: dict[str, Any]) -> str:
    """Why a room has no verdict in a version."""
    v = vd["requested_version"]
    return f"not in {v}" if room not in {r["id"] for r in vd["rooms"]} else f"not measured in {v}" if room in verdicts else f"not covered by this rule in {v}"


def _rooms(specs: list[dict[str, Any]], a: str, b: str, was: dict[str, Any], now: dict[str, Any], diff: dict[str, Any], left: dict[str, str]) -> dict[str, Any]:
    flag = all(s.get("mode") == "flag_if" for s in specs)
    old, new = ({i: ok for i, ok in side.items() if not i.startswith("building:")} for side in (was, now))
    count = lambda ids: sum(not i.startswith("building:") for i in ids)
    fixed, still, fresh = count(diff["fixed_ids"]), count(diff["unchanged_ids"]), count(diff["new_ids"])
    away = [f"{list(left.values()).count(why)} {why}" for why in dict.fromkeys(left.values())]
    moves = ([f"{fixed} {'no longer flagged' if flag else 'fixed'}"] if fixed else []) + away + ([f"{fresh} new"] if fresh else [])
    sides = [f"{v}: {list(side.values()).count(False)} of {len(side)} {'flagged' if flag else 'failed'}" for v, side in ((a, old), (b, new))]
    covered = {in_words(tidy(s["only"]), s["applies_to"]) if "only" in s else "" for s in specs}
    who = f"{first_up(words)} · " if len(covered) == 1 and (words := covered.pop()) else ""
    tone = "fail" if False in new.values() else "hold" if None in new.values() or (left and not fixed) else "pass"
    return {"tone": tone, "headline": f"{who}{' → '.join(sides)} ({', '.join(moves) or 'no change'})",
            "detail": f"A failing room counts as fixed only if {b} has the same room and it passes there." if left else "",
            "facts": [(f"{fixed} {'no longer flagged' if flag else 'fixed'}", "good" if fixed else ""), *((words, "") for words in away),
                      (f"{still} still {'flagged' if flag else 'failing'}", "bad" if still else ""), (f"{fresh} {'newly flagged' if flag else 'new'}", "bad" if fresh else "")]}


def _totals(specs: list[dict[str, Any]], a: str, b: str, old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    flag = all(s.get("mode") == "flag_if" for s in specs)
    before, after = (all(False not in run_check(s, vd)["verdicts"].values() for s in specs) for vd in (old, new))
    change = ({(False, True): "no longer flagged", (False, False): "still flagged", (True, True): "still not flagged", (True, False): "now flagged"} if flag else
              {(False, True): "now meets this rule", (False, False): "still does not meet this rule", (True, True): "still meets this rule", (True, False): "no longer meets this rule"})[before, after]
    leaves = [leaf for s in specs for leaf in _leaves(s)]
    shown = []
    for leaf in leaves:
        (ea, eb), metric = ((eval_clause(leaf, vd["building"], BUILDING_METRICS)[1] or [None])[0] for vd in (old, new)), leaf["metric"]
        was, now = ("not measured" if e is None else YES_NO[metric][not e["value"]] if metric in YES_NO else measured(e) for e in (ea, eb))
        tone = "" if eb is None else "good" if eb["passed"] is not flag else "bad"
        limit = [] if metric in YES_NO else [(against({**(eb or ea or leaf), "threshold": leaf["value"]}, flag), "")]
        shown.append((metric, was, now, tone, limit, gap(eb) if eb and not flag and metric not in YES_NO else None))
    if len({metric for metric, *_ in shown}) > 1:
        facts = [fact for metric, was, now, tone, limit, _ in shown for fact in ((f"{first_up(NAMES[metric])}: {was} → {now}", tone), *limit)]
        return {"tone": "pass" if after else "fail", "headline": f"{a} → {b}: the project {'is ' * flag}{change}", "detail": "", "facts": facts}
    metric, was, now, tone, *_ = shown[0]
    name = "" if metric in YES_NO else f"{first_up(NAMES[metric])} · "
    return {"tone": "pass" if after else "fail", "headline": f"{name}{a}: {was} → {b}: {now} ({change})", "detail": "",
            "facts": [fact for _, _, _, tone, limit, by in shown for fact in (*limit, *([(f"{by} in {b}", tone)] if by else []))]}


def _leaves(spec: dict[str, Any]) -> list[dict[str, Any]]:
    inner = [leaf for group in ("all_of", "any_of") for c in spec.get(group) or [] for leaf in _leaves(c)]
    return inner or [{k: spec[k] for k in ("metric", "op", "value")}]
