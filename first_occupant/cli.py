"""Command-line interface: review, diff, timeline, mark, trace (lazy-imports matplotlib)."""
from __future__ import annotations

import argparse, json
from pathlib import Path
from .agent import DEFAULT_ENDPOINT, DEFAULT_MODEL, review_brief, review_rule
from .marks import DEFAULT_MARKS_PATH, DEFAULT_REGRESSIONS_PATH, UNDO, VALID_MARKS, annotate_review_with_marks, record_mark
from .store import DEFAULT_DATA_DIR, DEFAULT_STORE_DIR, VersionStore, build_timeline, diff_reviews, load_version_data
from .trace_view import render_trace_cli
from .wording import in_short


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="first_occupant", description="First Occupant Slice B CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_rev = sub.add_parser("review", help="Review one version against a rule or brief file")
    p_rev.add_argument("--version", required=True); p_rev.add_argument("--rule"); p_rev.add_argument("--brief-file", type=Path)
    p_rev.add_argument("--label", default="default"); p_rev.add_argument("--model", default=DEFAULT_MODEL)
    p_rev.add_argument("--endpoint", default=DEFAULT_ENDPOINT); p_rev.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    p_rev.add_argument("--store", type=Path, default=DEFAULT_STORE_DIR); p_rev.add_argument("--marks", type=Path)
    p_rev.add_argument("--out-dir", type=Path); p_rev.add_argument("--context", help="Optional companion brief context")

    p_diff = sub.add_parser("diff", help="Diff two stored versions")
    p_diff.add_argument("--from", dest="v_from", required=True); p_diff.add_argument("--to", dest="v_to", required=True)
    p_diff.add_argument("--label", default="default"); p_diff.add_argument("--store", type=Path, default=DEFAULT_STORE_DIR)
    p_diff.add_argument("--keyed-by-rule", action="store_true"); p_diff.add_argument("--out", type=Path)

    p_tl = sub.add_parser("timeline", help="Print semester timeline and North Star")
    p_tl.add_argument("--label", default="default"); p_tl.add_argument("--store", type=Path, default=DEFAULT_STORE_DIR)
    p_tl.add_argument("--marks", type=Path); p_tl.add_argument("--keyed-by-rule", action="store_true")
    p_tl.add_argument("--out-json", type=Path); p_tl.add_argument("--out-html", type=Path)

    p_mk = sub.add_parser("mark", help="Record a human mark on a finding (right|wrong|change|accept), or take it back (undo)")
    p_mk.add_argument("--version", required=True); p_mk.add_argument("--finding", required=True)
    p_mk.add_argument("--as", dest="mark", required=True, choices=(*VALID_MARKS, UNDO)); p_mk.add_argument("--note", default="")
    p_mk.add_argument("--rule"); p_mk.add_argument("--store", type=Path, default=DEFAULT_STORE_DIR)
    p_mk.add_argument("--marks", type=Path); p_mk.add_argument("--regressions", type=Path, default=DEFAULT_REGRESSIONS_PATH)

    p_tr = sub.add_parser("trace", help="Print one run trace as a readable plain-English story")
    p_tr.add_argument("run", help="Run folder under runs/, trace.jsonl, or review JSON path")
    p_tr.add_argument("--case", help="Case ID inside a trace.jsonl (e.g. T2, H17)"); p_tr.add_argument("--all", action="store_true")

    args = ap.parse_args(argv)
    if args.cmd == "trace": print(render_trace_cli(args.run, case_id=args.case, show_all=args.all)); return 0
    if args.cmd == "mark":
        mpath = args.marks or (args.store / "marks.json" if args.store != DEFAULT_STORE_DIR else DEFAULT_MARKS_PATH)
        out = record_mark(version=args.version, finding_id=args.finding, mark=args.mark, note=args.note,
                          rule_text=args.rule, marks_path=mpath, store_dir=args.store, regressions_path=args.regressions)
        print(json.dumps(out, indent=2)); return 0
    store = VersionStore(args.store)
    if args.cmd == "review":
        vdata = load_version_data(args.version, args.data_dir)
        mpath = args.marks or (args.store / "marks.json" if args.store != DEFAULT_STORE_DIR else DEFAULT_MARKS_PATH)
        if args.brief_file:
            rules = [l.strip() for l in args.brief_file.read_text().splitlines() if l.strip() and not l.strip().startswith("#")]
            rev = review_brief(rules, vdata, endpoint=args.endpoint, model=args.model)
        elif args.rule: rev = review_rule(args.rule, vdata, endpoint=args.endpoint, model=args.model, brief_context=args.context)
        else: ap.error("Provide --rule or --brief-file")
        annotate_review_with_marks(rev, mpath)
        saved, answers = store.save(rev, label=args.label), [{"rule": r["rule_text"], **in_short(r, vdata)} for r in rev.get("reviews") or [rev]]
        if args.out_dir:
            from .render import render_plan_png, write_markdown_report
            write_markdown_report(rev, args.out_dir / f"{args.version}_report.md", answers); render_plan_png(vdata, rev, args.out_dir / f"{args.version}_plan.png")
        gate_ok = rev.get("evidence_gate_all_passed") if "reviews" in rev else (rev.get("evidence_gate") or {}).get("passed")
        print(json.dumps({"version": args.version, "resolved_version": vdata["resolved_version"], "answers": answers, "findings_count": len(rev.get("findings", [])),
                          "evidence_gate_passed": gate_ok, "marks_summary": rev.get("marks_summary"), "status": rev.get("status", "brief_checked"), "saved": str(saved)}, indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "diff":
        d = diff_reviews(store.load(args.v_from, args.label), store.load(args.v_to, args.label), keyed_by_rule=args.keyed_by_rule)
        if args.out: args.out.parent.mkdir(parents=True, exist_ok=True); args.out.write_text(json.dumps(d, indent=2))
        print(json.dumps(d, indent=2)); return 0
    mpath = args.marks or (args.store / "marks.json" if args.store != DEFAULT_STORE_DIR else DEFAULT_MARKS_PATH)
    tl = build_timeline(store, label=args.label, keyed_by_rule=args.keyed_by_rule, marks_path=mpath)
    if args.out_json: args.out_json.parent.mkdir(parents=True, exist_ok=True); args.out_json.write_text(json.dumps(tl, indent=2))
    if args.out_html:
        from .render import render_html_timeline
        render_html_timeline(tl, args.out_html)
    print(json.dumps({"versions": tl["versions_count"], "north_star": tl["north_star"]}, indent=2)); return 0
