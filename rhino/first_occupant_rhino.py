#! python3
# r: numpy, rhino3dm, shapely, matplotlib
"""R5 Rhino 8 CPython entry point for First Occupant (read-only, <=250 lines).

Runs inside Rhino 8's ScriptEditor against the active document (strictly read-only:
never adds layers, objects, or selections, and never writes to the .3dm file), OR
headless via `--headless-3dm <copy.3dm>` using rhino3dm for automated parity testing.
Rhino installs the packages named in the `# r:` line the first time the script runs.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import webbrowser
from pathlib import Path
from typing import Any

SLICE_B = Path(__file__).resolve().parent.parent
if str(SLICE_B) not in sys.path:
    sys.path.insert(0, str(SLICE_B))

from extract.extract_versions import SETTINGS, Save, extract_one_version, find_canonical_sources, sources_of
from first_occupant.agent import DEFAULT_ENDPOINT, DEFAULT_MODEL, review_rule
from first_occupant.marks import DEFAULT_MARKS_PATH, annotate_review_with_marks
from first_occupant.render import render_plan_png, write_markdown_report
from first_occupant.store import VersionStore
from first_occupant.wording import in_short

REPORTS = SLICE_B / "runs" / "r2-rhino" if SETTINGS.is_p3 else SETTINGS.store.with_name("rhino")  # this repo is public: nothing of another model goes in it


def sources_for(model_path: Path, v7_input: Path | None = None, version: str | None = None) -> dict[str, Any]:
    """The model's version, date and floor data. A saved version is looked up the way the app does it; a copy of P3 needs its v7_input.json beside it."""
    mp = Path(model_path).resolve()
    named = SETTINGS.version_in(mp.name) or mp.stem
    if SETTINGS.outlines:  # the rooms are drawn in the model itself
        src = sources_of(next((s for s in SETTINGS.saves()[0].values() if s.model.resolve() == mp), Save(named, mp, mp.parent, None)))
        return {**src, "version": version or src["version"]}
    folder = mp.parent.parent if mp.parent.name == "rhino" else mp.parent
    src = find_canonical_sources(folder)
    if v7_input or not src["model_3dm"] or Path(src["model_3dm"]).resolve() != mp or not src["version"] or not src["v7_input"]:
        v7 = Path(v7_input).resolve() if v7_input else mp.parent / "v7_input.json"
        if not v7.exists():
            raise FileNotFoundError(f"Could not tell which floor data belongs to {mp.name}. Name its v7_input.json with --v7-input.")
        dated = re.match(r"\d{4}-\d\d-\d\d(?=-)", folder.name)
        src = {"version": named, "date": dated[0] if dated else None, "dir": folder.name,
               "model_3dm": str(mp), "v7_input": str(v7), "geometry_json": None, "egress_json": None, "saved_bedroom_json": None}
    return {**src, "version": version or src["version"]}


def extract_readonly_from_3dm(model_path: Path, v7_input_path: Path | None = None, *, version: str | None = None) -> dict[str, Any]:
    """Measure a saved .3dm with the app's own reader. The model is only read."""
    data = extract_one_version(sources_for(model_path, v7_input_path, version))
    data.update(requested_version=data["version"], resolved_version=data["version"], alias_note=None)
    return data


def _read_active_rhino_doc_path() -> Path:
    """Read ONLY ActiveDoc.Path inside Rhino 8 CPython (reopens the saved .3dm from disk; unsaved geometry is not read)."""
    import Rhino  # type: ignore[import-not-found]

    doc = Rhino.RhinoDoc.ActiveDoc
    if doc is None or not getattr(doc, "Path", None):
        raise RuntimeError("No saved Rhino document is active. Save a copy before running First Occupant.")
    # Strictly read-only inspection: never create, mutate, delete, select, or save document geometry.
    return Path(str(doc.Path))


def write_offline_html_report(review: dict[str, Any], plan_png: Path | None, out_html: Path, version_data: dict[str, Any]) -> Path:
    """Render a self-contained offline HTML report for browser viewing from Rhino."""
    g, said = review.get("evidence_gate") or {}, in_short(review, version_data)
    findings = review.get("findings") or []
    rows = "\n".join(
        f"<tr><td><code>{html.escape(str(f['id']))}</code></td><td><code>{html.escape(str(f['metric']))}</code></td>"
        f"<td><strong>{html.escape(str(f['value']))} {html.escape(str(f['unit']))}</strong></td>"
        f"<td><code>{html.escape(str(f['op']))} {html.escape(str(f['threshold']))}</code></td>"
        f"<td><code>{html.escape(str(f['tool_call_id']))}</code></td></tr>"
        for f in findings
    ) or "<tr><td colspan='5'><em>0 failing findings.</em></td></tr>"
    img_tag = f"<p><img src='{html.escape(plan_png.name)}' style='max-width:100%;border:1px solid #ddd;border-radius:6px'></p>" if plan_png and plan_png.exists() else ""
    doc = (
        f"<!doctype html><html lang='en'><head><meta charset='utf-8'><title>First Occupant Rhino Review</title>"
        f"<style>body{{font-family:-apple-system,sans-serif;max-width:960px;margin:24px auto;padding:0 16px;background:#fafafa;color:#1a1a1a}}"
        f".card{{background:#fff;border:1px solid #ddd;border-radius:8px;padding:16px;margin:12px 0}}table{{border-collapse:collapse;width:100%;font-size:13px}}"
        f"th,td{{border-bottom:1px solid #eee;padding:6px 8px;text-align:left}}th{{background:#f4f6f8}}</style></head><body>"
        f"<h1>First Occupant — Rhino Read-Only Review ({html.escape(str(review.get('version')))})</h1>"
        f"<div class='card'><h2>{html.escape(said['answer'])}</h2><p><strong>Rule:</strong> {html.escape(str(review.get('rule_text')))}</p>"
        + "".join(f"<p><strong>How the AI read it:</strong> {html.escape(line)}</p>" for line in said["read_as"]) +
        f"<p><strong>Status:</strong> <code>{html.escape(str(review.get('status')))}</code> · "
        f"<strong>Findings:</strong> {len(findings)} · "
        f"<strong>Evidence Gate:</strong> {'PASS' if g.get('passed') else 'FAIL'} ({g.get('dropped_unmeasured', 0)} dropped) · "
        f"<strong>Coverage:</strong> {review.get('homes_measured')}/{review.get('homes_total')} homes</p></div>"
        f"<div class='card'><h2>Findings (all values from code)</h2>"
        f"<table><thead><tr><th>Target</th><th>Metric</th><th>Measured</th><th>Rule</th><th>Tool Call ID</th></tr></thead><tbody>{rows}</tbody></table></div>"
        f"{img_tag}</body></html>"
    )
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(doc)
    return out_html


def run_rhino_review(
    *,
    rule: str,
    headless_3dm: Path | None = None,
    v7_input: Path | None = None,
    version: str | None = None,
    out_dir: Path = REPORTS,
    store_dir: Path | None = None,
    marks_path: Path | None = None,
    endpoint: str = DEFAULT_ENDPOINT,
    model: str = DEFAULT_MODEL,
    open_browser: bool = True,
) -> dict[str, Any]:
    """Extract read-only from open Rhino doc's saved .3dm (or headless copy), review, attach prior marks, save, and open HTML."""
    model_path = headless_3dm if headless_3dm is not None else _read_active_rhino_doc_path()
    vdata = extract_readonly_from_3dm(model_path, v7_input, version=version)
    version = vdata["version"]
    rev = review_rule(rule, vdata, endpoint=endpoint, model=model)
    mpath = marks_path or (store_dir / "marks.json" if store_dir is not None else DEFAULT_MARKS_PATH)
    annotate_review_with_marks(rev, mpath)
    out_dir.mkdir(parents=True, exist_ok=True)
    if store_dir is not None:
        VersionStore(store_dir).save(rev, label="rhino")
    md_path = write_markdown_report(rev, out_dir / f"{version}_rhino_report.md", [in_short(rev, vdata)])
    png_path = render_plan_png(vdata, rev, out_dir / f"{version}_rhino_plan.png")
    html_path = write_offline_html_report(rev, png_path, out_dir / f"{version}_rhino_report.html", vdata)
    (out_dir / f"{version}_extracted.json").write_text(json.dumps(vdata, indent=1))
    (out_dir / f"{version}_review.json").write_text(json.dumps(rev, indent=2))
    if open_browser:
        webbrowser.open(html_path.resolve().as_uri())
    return {
        "mode": "headless_rhino3dm" if headless_3dm is not None else "live_rhino_readonly",
        "model_path": str(model_path),
        "version": version,
        "status": rev["status"],
        "findings_count": len(rev.get("findings") or []),
        "evidence_gate_passed": rev["evidence_gate"]["passed"],
        "html_report": str(html_path),
        "md_report": str(md_path),
        "plan_png": str(png_path),
        "review": rev,
        "extracted": vdata,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="First Occupant Rhino 8 read-only entry point")
    ap.add_argument("--headless-3dm", type=Path, help="Read-only copy of .3dm (omit inside Rhino 8 ScriptEditor)")
    ap.add_argument("--v7-input", type=Path, help="Companion v7_input.json path")
    ap.add_argument("--version", help="what to call it (default: from the model's name, such as v73 for P3_MODEL_V73_ZT.3dm)")
    ap.add_argument("--rule", default="Every building must have a trash room of at least 100 square feet.")
    ap.add_argument("--out-dir", type=Path, default=REPORTS)
    ap.add_argument("--store", type=Path)
    ap.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args(argv)
    res = run_rhino_review(
        rule=args.rule, headless_3dm=args.headless_3dm, v7_input=args.v7_input,
        version=args.version, out_dir=args.out_dir, store_dir=args.store,
        endpoint=args.endpoint, model=args.model, open_browser=not args.no_browser,
    )
    print(json.dumps({k: v for k, v in res.items() if k not in ("review", "extracted")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
