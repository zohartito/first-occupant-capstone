"""R8+R3: Generate harness.svg + harness.png (MODEL vs CODE clearly labeled) and HARNESS.md (TAC 376 6 subsystems + OWASP LLM Top 10)."""
from __future__ import annotations

from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

SLICE_B = Path(__file__).resolve().parent.parent


def draw_harness_graphic() -> tuple[Path, Path]:
    fig, ax = plt.subplots(figsize=(16.5, 6.8), dpi=200)
    ax.set_xlim(0, 16.5)
    ax.set_ylim(0, 6.8)
    ax.axis("off")

    ax.text(8.25, 6.42, "First Occupant (Slice B, Round 3) — End-to-End Glass Box Harness",
            ha="center", va="center", fontsize=15, fontweight="bold", color="#151922")
    ax.text(8.25, 6.04, "One local model translates plain English into tool calls. Deterministic Python owns unit math, mode='pass_if'|'flag_if', semantic guards, D3 provenance, spans, and marks.",
            ha="center", va="center", fontsize=9.3, color="#56606e")

    styles = {
        "INPUT": ("#f6f4ef", "#56606e", "#374151", "INPUT"),
        "MODEL": ("#fdf1ea", "#c25216", "#9a3f0f", "LOCAL MODEL (ONLY AI BOX)"),
        "CODE":  ("#e8f1f6", "#1b4965", "#13354a", "DETERMINISTIC PYTHON"),
    }

    boxes = [
        (0.45, 3.40, 3.35, 1.65, "INPUT", "1. Plain-English Rule", "Rule + optional brief_context\nfrom CLI, Glass Box Workbench,\nRhino copy, or MCP stdio"),
        (4.45, 3.40, 3.45, 1.65, "MODEL", "2. Local Qwen3.8-27B", "Mac llama-swap :8080 ($0)\nDeterministic tc-T-i tool IDs.\nNever measures or does math."),
        (8.55, 3.40, 3.45, 1.65, "CODE",  "3. Three Tools + Spans", "convert_units (SI + ft-in)\nrun_check (pass_if | flag_if)\nask_clarification / cannot_check"),
        (12.65, 3.40, 3.40, 1.65, "CODE", "4. Semantic Validator", "Rejects unknown metrics, NaN,\nvacuous >=0, wrong-dir aggs,\ncross-field & nested conflicts"),
        (0.45, 1.15, 3.35, 1.65, "CODE",  "5. Measuring Engine", "eval_clause() over 51 saves,\nrooms, building & routes.py.\nSub-millisecond exact verdicts."),
        (4.45, 1.15, 3.45, 1.65, "CODE",  "6. Evidence Gate (D3)", "Deep-copied 1:1 provenance\njoin on every field; 0 unmeasured\n& 0 suppressed/duplicate items."),
        (8.55, 1.15, 3.45, 1.65, "CODE",  "7. Store & Learning Loop", "Spec-comparable diffs, locked\nhuman-only accept muting,\nauto-regressions on 'wrong'."),
        (12.65, 1.15, 3.40, 1.65, "CODE", "8. Glass Box Surfaces", "Workbench UI (127.0.0.1) ·\nPlan PNG · Offline Board (88) ·\nTrace spans · Rhino · MCP"),
    ]

    for x, y, w, h, kind, title, body in boxes:
        fc, ec, bc, badge = styles[kind]
        lw = 2.6 if kind == "MODEL" else 1.7
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.06,rounding_size=0.14", facecolor=fc, edgecolor=ec, linewidth=lw))
        ax.add_patch(FancyBboxPatch((x + 0.14, y + h - 0.36), w - 0.28, 0.27, boxstyle="round,pad=0.02,rounding_size=0.08", facecolor=ec, edgecolor="none"))
        ax.text(x + w / 2, y + h - 0.225, badge, ha="center", va="center", fontsize=7.4, fontweight="bold", color="white")
        ax.text(x + w / 2, y + h - 0.62, title, ha="center", va="center", fontsize=10.5, fontweight="bold", color="#151922")
        ax.text(x + w / 2, y + 0.48, body, ha="center", va="center", fontsize=8.3, color="#1f2937", linespacing=1.32)

    arrow_kw = dict(arrowstyle="-|>,head_length=0.55,head_width=0.32", color="#1b4965", lw=2.0)
    for x0, x1 in [(3.86, 4.39), (7.96, 8.49), (12.06, 12.59)]:
        ax.annotate("", xy=(x1, 4.23), xytext=(x0, 4.23), arrowprops=arrow_kw)
    ax.plot([14.35, 14.35, 2.12, 2.12], [3.34, 3.08, 3.08, 2.88], color="#1b4965", lw=2.0)
    ax.annotate("", xy=(2.12, 2.84), xytext=(2.12, 2.95), arrowprops=arrow_kw)
    ax.text(8.25, 3.16, "validated spec (pass_if or flag_if) passes to deterministic measuring engine", ha="center", va="bottom", fontsize=7.8, style="italic", color="#1b4965")

    for x0, x1 in [(3.86, 4.39), (7.96, 8.49), (12.06, 12.59)]:
        ax.annotate("", xy=(x1, 1.98), xytext=(x0, 1.98), arrowprops=arrow_kw)

    ax.annotate("", xy=(6.18, 5.12), xytext=(10.28, 5.12),
                arrowprops=dict(arrowstyle="-|>,head_length=0.5,head_width=0.28", color="#c25216", lw=1.7, ls="--", connectionstyle="arc3,rad=0.14"))
    ax.text(8.23, 5.56, "convert_units returns exact SI / ft-in float (Turn 2)", ha="center", va="center", fontsize=8.0, fontweight="bold", color="#9a3f0f")

    ax.annotate("", xy=(10.28, 1.08), xytext=(14.35, 1.08),
                arrowprops=dict(arrowstyle="-|>,head_length=0.5,head_width=0.28", color="#1d6a42", lw=1.7, ls="--", connectionstyle="arc3,rad=-0.14"))
    ax.text(12.31, 0.60, "human mark (Right / Wrong / Change / Accept) -> store/marks.json & auto-regression test", ha="center", va="center", fontsize=7.8, fontweight="bold", color="#1d6a42")

    ax.add_patch(FancyBboxPatch((0.45, 0.12), 15.60, 0.30, boxstyle="round,pad=0.02,rounding_size=0.08", facecolor="#f6f4ef", edgecolor="#d5cfc5", lw=1.0))
    ax.text(8.25, 0.27, "KEY:   [TERRACOTTA] = Local AI Model (1 box: translates English only)   |   [SLATE BLUE] = Deterministic Python (6 boxes: <1 ms math, guards, D3 gate, spans, store)   |   [EMERALD] = R6 Learning Loop",
            ha="center", va="center", fontsize=7.4, fontweight="bold", color="#374151")

    svg_path, png_path = SLICE_B / "harness.svg", SLICE_B / "harness.png"
    fig.savefig(svg_path, bbox_inches="tight")
    fig.savefig(png_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return svg_path, png_path


def _loc(rel: str) -> int:
    p = SLICE_B / rel
    return len(p.read_text().splitlines()) if p.exists() else 0


def write_harness_md() -> Path:
    core_files = [
        "first_occupant/__init__.py", "first_occupant/__main__.py", "first_occupant/agent.py",
        "first_occupant/tools.py", "first_occupant/store.py", "first_occupant/render.py", "first_occupant/cli.py",
    ]
    core_total = sum(_loc(f) for f in core_files)
    rows = [
        ("1. Local Model, Spans & Loop *(MODEL + CODE)*", "Translates plain English + optional `brief_context` into 3 tool calls on local `Qwen3.8-27B-4bit`, assigns deterministic `tc-{turn}-{idx}` IDs, logs ms spans, and deep-copies findings.", "`first_occupant/agent.py`", f"{_loc('first_occupant/agent.py')}"),
        ("2. Tools, Semantic Guards & D3 Gate *(CODE)*", "Runs `convert_units` (SI + compound `ft_in`), validates specs (no `NaN`, vacuous `>=0`, wrong-direction aggregates, cross-field/nested contradictions), evaluates `mode='pass_if'|'flag_if'`, and enforces 1:1 D3 `evidence_gate`.", "`first_occupant/tools.py`", f"{_loc('first_occupant/tools.py')}"),
        ("3. Version Store & Spec-Comparable Diffs *(CODE)*", "Loads 51 saves (path-sanitized, aliasing `v29-final→v29`, `v54→v53`), requires matching `specs_run` before reporting diffs, and computes timelines.", "`first_occupant/store.py`", f"{_loc('first_occupant/store.py')}"),
        ("4. Reports, Plans & Offline HTML *(CODE)*", "Writes Markdown reports (with per-rule brief status & prior marks), scaled Matplotlib plan PNGs (with building banner), and offline HTML timelines.", "`first_occupant/render.py`", f"{_loc('first_occupant/render.py')}"),
        ("5. Command-Line Entry Point *(CODE)*", "Lazy-imports `matplotlib` so `trace`/`mark` work even in bare `python3`; supports `--context` for cross-sentence clauses.", "`first_occupant/cli.py`", f"{_loc('first_occupant/cli.py')}"),
        ("6. Package Exports & Runner *(CODE)*", "Exposes the public Python API and `python3 -m first_occupant` entry point.", "`first_occupant/__init__.py`, `__main__.py`", f"{_loc('first_occupant/__init__.py') + _loc('first_occupant/__main__.py')}"),
        ("7. Human Marks & Learning Loop *(CODE, R6)*", "File-locked `marks.json`, human-only `accept` muting (un-mutes if breach worsens or threshold tightens), strict regression oracle on `wrong`, live counter-metric.", "`first_occupant/marks.py`", f"{_loc('first_occupant/marks.py')}"),
        ("8. Trace Story, Spans & Mirror Card *(CODE, R8)*", "Renders nested ms span waterfalls, deterministic plain-English spec cards (`explain_spec_plain`), and opposite-reading mirror counts (`compute_mirror_summary`).", "`first_occupant/trace_view.py`", f"{_loc('first_occupant/trace_view.py')}"),
        ("9. Route & Wayfinding Measurer *(CODE, R4)*", "Measures exact door-to-lift length (`1.66%` max diff), turns (`3/3` exact), uncued stretches, and all 5 exterior Melrose/Madison street-ROW exits.", "`routes.py`", f"{_loc('routes.py')}"),
        ("10. Rhino 8 Read-Only Entry Point *(CODE, R5)*", "Reads a `.3dm` copy strictly read-only (`0` mutating AST calls), runs identical reviews, and opens offline HTML (`not verified in live Rhino`).", "`rhino/first_occupant_rhino.py`", f"{_loc('rhino/first_occupant_rhino.py')}"),
        ("11. Hardened MCP Server *(CODE, R5)*", "4 stdio tools with OWASP LLM06 path confinement inside `slice-b/` and OS temp dir (`tempfile.gettempdir()`), plus server-side hardcoded `author='agent'`.", "`mcp_server.py`", f"{_loc('mcp_server.py')}"),
        ("12. Local Glass Box Workbench *(CODE, R3)*", "Loopback-only (`127.0.0.1`) stdlib web UI to test any of the 51 saves live, watch span waterfalls + floor plans, diff versions, and record real marks.", "`workbench.py` + `workbench_ui.html`", f"{_loc('workbench.py')}"),
    ]

    md = [
        "# First Occupant Harness — Architecture, 6 Subsystems & OWASP Defenses (`HARNESS.md`)",
        "",
        "In plain English: **only one box in this entire system is an AI model** (`agent.py` calling local `Qwen3.8-27B-4bit`). Its only job is translating your English sentence into structured tool calls. **Deterministic Python code owns every unit conversion (`SI` + `ft_in`), polarity mode (`pass_if` | `flag_if`), semantic guard, measurement, D3 evidence join, span timer, diff, and stored mark.**",
        "",
        "![First Occupant Harness Architecture](harness.png)",
        "",
        "*(Vector SVG: [`harness.svg`](harness.svg) · High-DPI PNG: [`harness.png`](harness.png))*",
        "",
        "## 1. Parts of the System (File & Line Count)",
        "",
        "| Part | What It Does (One Sentence) | File | Lines |",
        "|---|---|---|---:|",
    ]
    for part, desc, fpath, loc in rows:
        md.append(f"| {part} | {desc} | {fpath} | {loc} |")
    md += [
        "",
        f"- **Core total (rows 1–6):** **`{core_total}` lines** (`< 700` budget, 1 third-party package: `matplotlib`).",
        "- **Extension modules (rows 7–12):** **every single Python module `<= 250` lines**.",
        "",
        "## 2. Mapping to TAC 376's 6 Harness Engineering Subsystems",
        "",
        "*(Named to match the Oct 28 Harness Engineering lecture: `TAC 376/notion/2026-10-28-harness-engineering.md`.)*",
        "",
        "| TAC 376 Subsystem | Concrete Implementation in First Occupant | Verified Artifact |",
        "|---|---|---|",
        "| **1. Tools** | Bounded 3-tool surface (`convert_units`, `run_check` with `mode='pass_if'\\|'flag_if'`, `ask_clarification`/`cannot_check`), deterministic `tc-{turn}-{idx}` tool IDs eliminating server UUID drift, and schema-bounded prompt + optional `brief_context`. | [`first_occupant/tools.py`](first_occupant/tools.py), [`first_occupant/agent.py`](first_occupant/agent.py) |",
        "| **2. Permissions and Sandboxing** | Least-privilege local boundaries: `_is_local_host()` blocks cloud APIs/proxies/redirects, `workbench.py` binds loopback `127.0.0.1:8777` only, Rhino script reads a `.3dm` copy strictly read-only (`0` mutating AST calls), and `mcp_server.py` confines paths inside `slice-b/` and OS temp dir (`_safe_path`) with hardcoded `author='agent'` (cannot mute findings). | [`first_occupant/agent.py`](first_occupant/agent.py), [`mcp_server.py`](mcp_server.py), [`rhino/first_occupant_rhino.py`](rhino/first_occupant_rhino.py) |",
        "| **3. State and Memory** | File-backed `VersionStore` across 51 saves with spec-comparable diffs (`specs_run` equality) + file-locked `store/marks.json` (human-only `accept` muting that un-mutes on worsening breaches; `wrong` auto-generates regressions). | [`first_occupant/store.py`](first_occupant/store.py), [`first_occupant/marks.py`](first_occupant/marks.py) |",
        "| **4. Verification** | Pre-execution semantic `_validate_spec` (blocks unknown fields, `NaN`/`Inf`, vacuous `>=0`, wrong-direction aggregates, cross-field & nested contradictions) + post-execution deep-copied 1:1 D3 `evidence_gate` + clean-room D4 (`90/90`) & R4 (`1.66%`) gates. | [`first_occupant/tools.py`](first_occupant/tools.py), [`verify_all.py`](verify_all.py) |",
        "| **5. Observability** | Structured JSONL traces with nested ms `spans` (`llm_turn`, `convert_units`, `run_check`, `evidence_gate`), token counts, plain-English `trace_view.py` + Mirror Card, offline 88-row `evals/board.html`, and live Glass Box Workbench. | [`first_occupant/trace_view.py`](first_occupant/trace_view.py), [`evals/board.html`](evals/board.html) |",
        "| **6. Evals** | Git-locked pass definitions (`capstone-pass-defs`), `2×2×2×3` ablation (`R1`), 3-lab calibrated judges (`R7`), 6-family adversarial panel audit (`reviews/panel-r3-multifamily-audit.md`), and blind Codex holdouts (Batches 1–4). | [`runs/r3-adversarial/ADVERSARIAL.md`](runs/r3-adversarial/ADVERSARIAL.md) |",
        "",
        "## 3. OWASP LLM Top 10 & Agentic Security Defenses",
        "",
        "| OWASP Risk | Threat in Architectural Review | Deterministic Defense in Code |",
        "|---|---|---|",
        "| **LLM01 · Prompt Injection** | Malicious brief footnotes trying to force `PASS` or `clear_sf >= 0`. | Rule 6 `injection_warnings`, vacuous `>= 0` rejection in `_validate_spec`, and D3 anti-suppression gate. |",
        "| **LLM02 · Sensitive Info Disclosure** | Uploading confidential client/studio `.3dm` models to cloud APIs. | `_is_local_host()` enforces loopback/Tailscale only; proxies & HTTP redirects disabled; `workbench.py` binds `127.0.0.1` only. |",
        "| **LLM05 · Improper Output Handling** | Unescaped HTML/JS in reports or fabricated measurements. | `html.escape` + safe `data-id` DOM listeners (zero inline `onclick`) in `board.html`/`workbench_ui.html`; D3 1:1 provenance join. |",
        "| **LLM06 · Excessive Agency** | MCP agents mutating repo paths or muting human safety findings. | `mcp_server.py` confines paths to `slice-b/` and OS temp dir (`_safe_path`), hardcodes `author='agent'`, and `marks.py` restricts `accept` muting to `author=='human'`. |",
        "| **LLM09 · Misinformation / Hallucination** | Invented room areas, mental-math errors (`118.35`), or silent polarity flips. | `convert_units` (`SI` + `ft_in`), `mode='flag_if'`, Plain-English Review Card + Opposite-Reading Mirror Count, and `0` unmeasured D3 invariant. |",
        "| **LLM10 · Unbounded Consumption** | Thinking loops (`70.88 s`, `1,800` tokens) or infinite tool turns. | `enable_thinking=False`, `max_tokens=900`, `max_turns=4`, `timeout=120 s`, and `try/except` loop resilience. |",
        "",
        "## 4. Launch Live Glass Box Workbench or Inspect Any Saved Trace",
        "```bash",
        "python3 workbench.py                                     # Local Glass Box UI at http://127.0.0.1:8777",
        "python3 -m first_occupant trace runs/exp2 --case T2      # Deterministic convert_units (118.403 ft2)",
        "python3 -m first_occupant trace runs/r3-adversarial --case D01",
        "```",
        "",
        "See also: [`evals/board.html`](evals/board.html) (88-row offline Two Dashboards + trace explorer) and [`HOW-ENGINEERS-DO-THIS.md`](HOW-ENGINEERS-DO-THIS.md).",
    ]
    out = SLICE_B / "HARNESS.md"
    out.write_text("\n".join(md) + "\n")
    return out


if __name__ == "__main__":
    s, p = draw_harness_graphic()
    m = write_harness_md()
    print(f"Generated {s.name}, {p.name}, and {m.name}")
