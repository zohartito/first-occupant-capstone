"""Markdown report (with per-rule brief status), matplotlib plan PNG, and offline HTML timeline."""
from __future__ import annotations

import html
from pathlib import Path
from typing import Any
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MplPoly
from .regressions import SETTINGS


def write_markdown_report(review: dict[str, Any], out_md: Path, answers: list[dict[str, Any]] | None = None) -> Path:
    """Write an evidence-linked Markdown review report (including per-rule status for brief runs), with each rule's answer in words when given."""
    lines = [f"# First Occupant Review — {review.get('requested_version', review.get('version'))}", "",
             f"- **Resolved model:** `{review.get('version')}`" + (f" ({review['alias_note']})" if review.get("alias_note") else ""),
             f"- **Coverage:** {review.get('homes_measured')}/{review.get('homes_total')} homes measured; unmeasured: `{', '.join(review.get('unmeasured_homes') or ['none'])}`"]
    if "reviews" in review:
        lines += [f"- **Rules:** {review['rules_count']} · **Findings:** {review['findings_count']} · **Evidence gate:** {'PASS' if review.get('evidence_gate_all_passed') else 'FAIL'}",
                  "", "## Per-Rule Status", "| Rule | Status | Findings | Gate | Answer |", "|---|---|---:|---|---|"]
        for i, r in enumerate(review["reviews"], 1):
            lines.append(f"| `{r.get('rule_id', f'R{i:02d}')}` | `{r.get('status')}` | {len(r.get('findings') or [])} | {'PASS' if (r.get('evidence_gate') or {}).get('passed') else 'FAIL'} | {answers[i - 1]['answer'] if answers else ''} |")
    else:
        g = review.get("evidence_gate", {})
        lines += [f"- **Rule:** {review.get('rule_text')}", f"- **Status:** `{review.get('status')}` · **Findings:** {len(review.get('findings', []))} · **Evidence gate:** {'PASS' if g.get('passed') else 'FAIL'} ({g.get('dropped_unmeasured', 0)} dropped)"]
        for a in answers or []: lines += [f"- **Answer:** {a['answer']}", *(f"- **Read as:** {said}" for said in a["read_as"])]
        for lbl, key in (("Assumptions", "assumptions"), ("Unit conversions", "conversion_notes"), ("Injection warnings", "injection_warnings")):
            if review.get(key): lines.append(f"- **{lbl}:** {'; '.join(review[key])}")
        if review.get("clarification_question"): lines.append(f"- **Clarification needed:** {review['clarification_question']}")
        if review.get("cannot_check_reason"): lines.append(f"- **Cannot check:** {review['cannot_check_reason']}")
    findings, ms = review.get("findings", []), review.get("marks_summary") or {}
    if ms.get("matched_findings"):
        lines.append(f"- **Prior marks:** {ms['matched_findings']} matched · **Active:** {ms['active_nag_findings']} · **Accepted (muted):** {ms['accepted_muted_findings']}")
    lines += ["", "## Findings (every number returned by code)", ""]
    if not findings: lines.append("_0 failing findings._")
    else:
        lines += ["| Target | Metric | Measured | Rule | Prior Mark | Tool Call ID |", "|---|---|---|---|---|---|"]
        for f in findings:
            extra = f" (clear={f['numeric_context'].get('clear_sf')} ft2)" if f.get("unit") == "bool" and f.get("numeric_context") else ""
            pm = f.get("prior_mark")
            pm_txt = (f"ACCEPTED (muted, {pm['version']}): {pm.get('note','')}" if f.get("accepted") else f"{pm['mark'].upper()} ({pm['version']}): {pm.get('note','')}") if pm else "—"
            lines.append(f"| `{f['id']}` | `{f['metric']}` | **{f['value']} {f['unit']}**{extra} | `{f['op']} {f['threshold']}` | {pm_txt} | `{f['tool_call_id']}` |")
    out_md.parent.mkdir(parents=True, exist_ok=True); out_md.write_text("\n".join(lines) + "\n"); return out_md


def render_plan_png(version_data: dict[str, Any], review: dict[str, Any], out_png: Path) -> Path:
    """Render scaled level plans (L2-L6) highlighting failing rooms (plus building-finding banner if present)."""
    failing = {f["id"]: f for f in review.get("findings", []) if f.get("target_type") in ("bedroom", "playroom")}
    bldg_f = [f for f in review.get("findings", []) if f.get("target_type") == "building"]
    rooms = version_data.get("rooms", [])
    levels = sorted({int(r["level"]) for r in rooms if r.get("world_poly_ft")}) or [2]
    cols, rows_n = min(3, len(levels)), (len(levels) + min(3, len(levels)) - 1) // min(3, len(levels))
    fig, axes = plt.subplots(rows_n, cols, figsize=(5.2 * cols, 4.6 * rows_n), dpi=150)
    axes_list = list(axes.flat) if hasattr(axes, "flat") else [axes]
    for ax, lvl in zip(axes_list, levels):
        lrooms = [r for r in rooms if int(r["level"]) == lvl and r.get("world_poly_ft")]
        xs, ys = [], []
        for r in lrooms:
            pts = r["world_poly_ft"]; xs.extend(p[0] for p in pts); ys.extend(p[1] for p in pts)
            is_fail = r["id"] in failing
            fc = "#d94141" if is_fail else ("#8fb996" if r["type"] == "bedroom" else "#c9d6df")
            ax.add_patch(MplPoly(pts, closed=True, facecolor=fc, edgecolor="#222", linewidth=0.8, alpha=0.85))
            if is_fail: ax.text(sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts), str(failing[r["id"]]["value"]), fontsize=5.5, color="white", weight="bold", ha="center", va="center")
        if xs and ys:
            ax.set_xlim(min(xs) - 12, max(xs) + 12); ax.set_ylim(min(ys) - 12, max(ys) + 12)
            ax.plot([min(xs), min(xs) + 20], [min(ys) - 7, min(ys) - 7], color="#111", linewidth=2)
            ax.text(min(xs) + 10, min(ys) - 10, "20 ft", fontsize=6, ha="center", va="top")
            if SETTINGS.is_p3: ax.annotate("N", xy=(max(xs) + 4, max(ys) + 5), xytext=(max(xs) + 4, max(ys) - 4), arrowprops={"arrowstyle": "->", "lw": 1.0}, fontsize=7, ha="center")
        ax.set_aspect("equal"); ax.set_title(f"Level {lvl} ({sum(1 for r in lrooms if r['id'] in failing)} flagged)", fontsize=9, weight="bold"); ax.axis("off")
    for ax in axes_list[len(levels):]: ax.axis("off")
    ver = review.get("requested_version", version_data.get("version"))
    bnote = (" | Building: " + ", ".join(f"{f['metric']}={f['value']}" for f in bldg_f[:3])) if bldg_f else ""
    fig.suptitle(f"First Occupant — {ver} ({len(failing)} room findings; {version_data.get('homes_measured')}/{version_data.get('homes_total')} homes{bnote})", fontsize=10.5, weight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.95)); out_png.parent.mkdir(parents=True, exist_ok=True); fig.savefig(out_png, bbox_inches="tight"); plt.close(fig); return out_png


def render_html_timeline(timeline: dict[str, Any], out_html: Path) -> Path:
    """Write a single self-contained offline HTML timeline (inline SVG chart + filterable table)."""
    rows, ns = timeline.get("versions", []), timeline.get("north_star", {})
    max_f, w, h, pad = (max((r["findings_count"] for r in rows), default=1) or 1), max(720, 22 * len(rows) + 80), 200, 32
    bars = [f'<rect x="{pad + i * ((w - 2 * pad) / max(len(rows), 1)):.1f}" y="{h - pad - (r["findings_count"] / max_f) * (h - 2 * pad):.1f}" width="12" height="{max((r["findings_count"] / max_f) * (h - 2 * pad), 2):.1f}" fill="{"#d94141" if r["findings_count"] else "#2e7d32"}"><title>{html.escape(r["version"])}: {r["findings_count"]} findings</title></rect><text x="{pad + i * ((w - 2 * pad) / max(len(rows), 1)) + 6:.1f}" y="{h - 10}" font-size="8" text-anchor="middle" fill="#444">{html.escape(r["version"])}</text>' for i, r in enumerate(rows)]
    trows = "\n".join(f"<tr><td><strong>{html.escape(r['version'])}</strong></td><td>{r['findings_count']}</td><td class='fix'>{r['fixed_from_prev']}</td><td>{r['gone_from_prev']}</td><td class='new'>{r['new_from_prev']}</td><td>{r['unchanged_from_prev']}</td></tr>" for r in rows)
    doc = (f"<!doctype html><html lang='en'><head><meta charset='utf-8'><title>First Occupant Timeline</title>"
           f"<style>body{{font-family:-apple-system,sans-serif;max-width:1080px;margin:24px auto;padding:0 16px;background:#fafafa;color:#1a1a1a}}.card{{background:#fff;border:1px solid #ddd;border-radius:8px;padding:16px;margin:14px 0}}table{{border-collapse:collapse;width:100%;font-size:13px}}th,td{{border-bottom:1px solid #eee;padding:6px 8px;text-align:left}}th{{background:#f4f6f8}}.fix{{color:#2e7d32;font-weight:600}}.new{{color:#c62828;font-weight:600}}.note{{font-size:12px;color:#555}}input{{padding:6px 10px;border:1px solid #ccc;border-radius:4px;margin-bottom:8px;width:240px}}</style></head><body>"
           f"<h1>First Occupant — {html.escape(SETTINGS.name)}{' Semester' if SETTINGS.is_p3 else ''} Timeline ({timeline.get('versions_count')} versions)</h1>"
           f"<div class='card'><strong>North Star (Proxy):</strong> {ns.get('total_fixed_in_next_version')} findings fixed in next version / {ns.get('total_prior_finding_opportunities')} prior findings ({ns.get('next_version_fix_rate_pct')}%)."
           f"<p class='note'>{html.escape(ns.get('honesty_note', ''))}<br><strong>Counter-metric:</strong> {html.escape(ns.get('counter_metric_name', ''))} — {html.escape(ns.get('counter_metric_status', ''))}</p></div>"
           f"<div class='card'><svg viewBox='0 0 {w} {h}' width='100%'>{''.join(bars)}</svg></div>"
           f"<div class='card'><input id='q' placeholder='Filter version...' oninput='flt()'><table id='t'><thead><tr><th>Version</th><th>Findings</th><th>Fixed</th><th>Gone</th><th>New</th><th>Unchanged</th></tr></thead><tbody>{trows}</tbody></table></div>"
           f"<script>function flt(){{const v=document.getElementById('q').value.toLowerCase();for(const r of document.querySelectorAll('#t tbody tr'))r.style.display=r.cells[0].innerText.toLowerCase().includes(v)?'':'none';}}</script></body></html>")
    out_html.parent.mkdir(parents=True, exist_ok=True); out_html.write_text(doc); return out_html
