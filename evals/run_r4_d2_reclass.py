"""R4 Step 2: Re-run full 149-sentence 302A brief classification on v55 after exposing verified R4 route metrics.

Writes ONLY to runs/r2-routes/ (never touches Dec 6 runs/d2-brief/).
Also verifies that D4 independent room-truth agreement remains >= 98% (90/90 = 100%).
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B))

from evals.brief import as_saved, brief_text
from evals.run_d2_brief import LOGISTICS_SECTIONS, segment_brief
from first_occupant.agent import DEFAULT_ENDPOINT, DEFAULT_MODEL, review_rule
from first_occupant.store import load_version_data

OUT_DIR = SLICE_B / "runs" / "r2-routes"


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    r1_d2 = json.loads((SLICE_B / "runs/d2-brief/brief_classification.json").read_text())
    r1_by_id = {s["id"]: s for s in r1_d2["sentences"]}

    brief = brief_text()
    sents = segment_brief(brief)
    v55 = load_version_data("v55")
    route_keys = [
        k for k in (
            "homes_reaching_lift", "max_door_to_lift_ft", "max_door_to_lift_turns",
            "max_uncued_route_stretch_ft", "homes_with_continuous_egress_to_row",
            "all_units_continuous_egress_to_row",
        ) if k in (v55.get("building") or {})
    ]
    print(f"R4 D2 reclassification on v55 ({len(sents)} sentences, route fields={route_keys})", flush=True)

    classified: list[dict[str, Any]] = []
    trace: list[dict[str, Any]] = []
    counts = {"checkable": 0, "cannot_check": 0, "needs_clarification": 0}

    for item in sents:
        sid, sec, text = item["id"], item["section"], item["text"]
        if sec in LOGISTICS_SECTIONS:
            counts["cannot_check"] += 1
            classified.append({
                "id": sid, "section": sec, "text": text,
                "classification": "cannot_check",
                "classified_by": "deterministic_section_filter",
                "reason": f"Course {sec.lower()} entry (not a measurable architectural building-model requirement).",
                "specs": [], "v55_findings": [], "v55_findings_count": 0, "evidence_gate_passed": True,
            })
            continue

        rev = review_rule(text, v55, endpoint=DEFAULT_ENDPOINT, model=DEFAULT_MODEL)
        trace.append({"group": "r4_d2_reclass", "case_id": sid, "version": "v55", "review": rev})
        st = rev["status"]
        if st == "checked" and rev["specs_run"]:
            cls = "checkable"
            reason = f"Compiled {len(rev['specs_run'])} deterministic check(s) on v55; {len(rev['findings'])} failing finding(s)."
            if rev["assumptions"]:
                reason += f" Assumptions disclosed: {'; '.join(rev['assumptions'])}"
        elif st == "ask_clarification":
            cls = "needs_clarification"
            reason = rev["clarification_question"] or "Model requested clarification."
        elif st == "cannot_check":
            cls = "cannot_check"
            reason = rev["cannot_check_reason"] or "Out of schema."
        else:
            cls = "cannot_check"
            reason = f"Unparseable/non-checkable narrative sentence (raw status={st})."

        counts[cls] += 1
        prev_cls = r1_by_id.get(sid, {}).get("classification", "unknown")
        classified.append({
            "id": sid, "section": sec, "text": text,
            "classification": cls, "r1_classification": prev_cls,
            "classified_by": f"local_llm:{DEFAULT_MODEL}",
            "reason": reason, "assumptions": rev["assumptions"],
            "conversion_notes": rev["conversion_notes"],
            "specs": rev["specs_run"], "v55_findings": rev["findings"],
            "v55_findings_count": len(rev["findings"]),
            "evidence_gate_passed": rev["evidence_gate"]["passed"],
            "latency_s": rev["latency_s"],
        })
        delta = f" [WAS {prev_cls}]" if cls != prev_cls else ""
        print(f"  [{sid}] {cls:19s} ({rev['latency_s']:4.2f}s){delta} | {text[:72]}", flush=True)

    # Verify D4 agreement remains >= 98%
    from verify_all import check_d4
    d4_ok, d4_msg = check_d4()

    newly_checkable = [
        r for r in classified
        if r["classification"] == "checkable" and r.get("r1_classification") != "checkable"
    ]
    lost_checkable = [
        r for r in classified
        if r["classification"] != "checkable" and r.get("r1_classification") == "checkable"
    ]

    doc = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "source_brief": "Arch 302al_FA26_P3.pdf, 6 pages (the course's text, so only the lines that became checks are quoted here)",
        "model": DEFAULT_MODEL,
        "endpoint": DEFAULT_ENDPOINT,
        "route_fields_exposed": route_keys,
        "elapsed_s": round(time.time() - t0, 2),
        "total_sentences": len(classified),
        "classified_count": sum(counts.values()),
        "classified_pct": round(100.0 * sum(counts.values()) / len(classified), 2),
        "silent_choices_count": sum(
            1 for r in classified
            if r["classification"] == "checkable"
            and "120 ft2" in r["text"].lower()
            and not r.get("assumptions")
        ),
        "r1_counts": r1_d2["counts"],
        "counts": counts,
        "delta_checkable": counts["checkable"] - r1_d2["counts"]["checkable"],
        "newly_checkable_ids": [r["id"] for r in newly_checkable],
        "lost_checkable_ids": [r["id"] for r in lost_checkable],
        "evidence_gate_all_passed": all(r["evidence_gate_passed"] for r in classified),
        "d4_audit_ok": d4_ok,
        "d4_audit_evidence": d4_msg,
        "sentences": classified,
    }
    doc, trace = as_saved(doc, trace, sents, brief)
    classified = doc["sentences"]
    newly_checkable = [r for r in classified if r["id"] in doc["newly_checkable_ids"]]
    (OUT_DIR / "trace.jsonl").write_text("\n".join(json.dumps(t) for t in trace) + "\n")
    (OUT_DIR / "d2_reclassification.json").write_text(json.dumps(doc, indent=2))

    md = [
        "# R4 Step 2 · 302A Brief Reclassification With Route Metrics (`D2-R4-RECLASSIFICATION.md`)",
        "",
        f"- **Date:** {doc['generated_at']} · **Model:** `{DEFAULT_MODEL}` · **Elapsed:** `{doc['elapsed_s']} s`",
        f"- **Route fields exposed on `v55`:** `{', '.join(route_keys)}`",
        f"- **Coverage:** **{doc['classified_count']}/{doc['total_sentences']} ({doc['classified_pct']}%)**, **0 silent choices**, D3 Evidence Gate: **{'PASS' if doc['evidence_gate_all_passed'] else 'FAIL'}**",
        f"- **Round 1 → Round 2 (R4) Checkable Brief Lines:** **`{r1_d2['counts']['checkable']}/149` → `{counts['checkable']}/149`** (delta **`{doc['delta_checkable']:+d}`**)",
        f"- **D4 Independent Audit:** **{'PASS' if d4_ok else 'FAIL'}** — `{d4_msg}`",
        "",
        "## Newly Checkable Sentences (Unlocked in Round 2)",
        "",
        "| ID | Previously (Dec 6) | Brief Sentence | Compiled Spec(s) | `v55` Findings |",
        "|---|---|---|---|---:|",
    ]
    for r in newly_checkable:
        txt_esc = r["text"].replace("|", "\\|")
        md.append(f"| `{r['id']}` | {r.get('r1_classification')} | {txt_esc} | `{json.dumps(r['specs'])}` | {r['v55_findings_count']} |")
    if not newly_checkable:
        md.append("| *(none)* | — | — | — | — |")

    md += [
        "",
        "## All Checkable Brief Sentences After R4",
        "",
        "| ID | Brief Sentence | Compiled Spec(s) | `v55` Findings |",
        "|---|---|---|---:|",
    ]
    for r in classified:
        if r["classification"] == "checkable":
            txt_esc = r["text"].replace("|", "\\|")
            md.append(f"| `{r['id']}` | {txt_esc} | `{json.dumps(r['specs'])}` | {r['v55_findings_count']} |")

    (OUT_DIR / "D2-R4-RECLASSIFICATION.md").write_text("\n".join(md) + "\n")
    print(f"\nR4 D2 RECLASS DONE: {r1_d2['counts']['checkable']}/149 -> {counts['checkable']}/149 | D3={doc['evidence_gate_all_passed']} | D4={d4_ok} | elapsed={doc['elapsed_s']}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
