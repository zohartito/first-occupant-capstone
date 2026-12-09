# First Occupant Harness — Architecture, 6 Subsystems & OWASP Defenses (`HARNESS.md`)

In plain English: **only one box in this entire system is an AI model** (`agent.py` calling local `Qwen3.8-27B-4bit`). Its only job is translating your English sentence into structured tool calls. **Deterministic Python code owns every unit conversion (`SI` + `ft_in`), polarity mode (`pass_if` | `flag_if`), semantic guard, measurement, D3 evidence join, span timer, diff, and stored mark.**

![First Occupant Harness Architecture](harness.png)

*(Vector SVG: [`harness.svg`](harness.svg) · High-DPI PNG: [`harness.png`](harness.png))*

## 1. Parts of the System (File & Line Count)

| Part | What It Does (One Sentence) | File | Lines |
|---|---|---|---:|
| 1. Local Model, Spans & Loop *(MODEL + CODE)* | Translates plain English + optional `brief_context` into 3 tool calls on local `Qwen3.8-27B-4bit`, assigns deterministic `tc-{turn}-{idx}` IDs, logs ms spans, and deep-copies findings. | `first_occupant/agent.py` | 202 |
| 2. Tools, Semantic Guards & D3 Gate *(CODE)* | Runs `convert_units` (SI + compound `ft_in`), validates specs (no `NaN`, vacuous `>=0`, wrong-direction aggregates, cross-field/nested contradictions), evaluates `mode='pass_if'|'flag_if'`, and enforces 1:1 D3 `evidence_gate`. | `first_occupant/tools.py` | 214 |
| 3. Version Store & Spec-Comparable Diffs *(CODE)* | Loads 51 saves (path-sanitized, aliasing `v29-final→v29`, `v54→v53`), requires matching `specs_run` before reporting diffs, and computes timelines. | `first_occupant/store.py` | 93 |
| 4. Reports, Plans & Offline HTML *(CODE)* | Writes Markdown reports (with per-rule brief status & prior marks), scaled Matplotlib plan PNGs (with building banner), and offline HTML timelines. | `first_occupant/render.py` | 89 |
| 5. Command-Line Entry Point *(CODE)* | Lazy-imports `matplotlib` so `trace`/`mark` work even in bare `python3`; supports `--context` for cross-sentence clauses. | `first_occupant/cli.py` | 77 |
| 6. Package Exports & Runner *(CODE)* | Exposes the public Python API and `python3 -m first_occupant` entry point. | `first_occupant/__init__.py`, `__main__.py` | 9 |
| 7. Human Marks & Learning Loop *(CODE, R6)* | File-locked `marks.json`, human-only `accept` muting (un-mutes if breach worsens or threshold tightens), strict regression oracle on `wrong`, live counter-metric. | `first_occupant/marks.py` | 231 |
| 8. Trace Story, Spans & Mirror Card *(CODE, R8)* | Renders nested ms span waterfalls, deterministic plain-English spec cards (`explain_spec_plain`), and opposite-reading mirror counts (`compute_mirror_summary`). | `first_occupant/trace_view.py` | 168 |
| 9. Route & Wayfinding Measurer *(CODE, R4)* | Measures exact door-to-lift length (`1.66%` max diff), turns (`3/3` exact), uncued stretches, and all 5 exterior Melrose/Madison street-ROW exits. | `routes.py` | 248 |
| 10. Rhino 8 Read-Only Entry Point *(CODE, R5)* | Reads a `.3dm` copy strictly read-only (`0` mutating AST calls), runs identical reviews, and opens offline HTML (`not verified in live Rhino`). | `rhino/first_occupant_rhino.py` | 179 |
| 11. Hardened MCP Server *(CODE, R5)* | 4 stdio tools with OWASP LLM06 path confinement inside `slice-b/` and OS temp dir (`tempfile.gettempdir()`), plus server-side hardcoded `author='agent'`. | `mcp_server.py` | 166 |
| 12. Local Glass Box Workbench *(CODE, R3)* | Loopback-only (`127.0.0.1`) stdlib web UI to test any of the 51 saves live, watch span waterfalls + floor plans, diff versions, and record real marks. | `workbench.py` + `workbench_ui.html` | 213 |

- **Core total (rows 1–6):** **`684` lines** (`< 700` budget, 1 third-party package: `matplotlib`).
- **Extension modules (rows 7–12):** **every single Python module `<= 250` lines**.

## 2. Mapping to TAC 376's 6 Harness Engineering Subsystems

*(Named to match the Oct 28 Harness Engineering lecture: `TAC 376/notion/2026-10-28-harness-engineering.md`.)*

| TAC 376 Subsystem | Concrete Implementation in First Occupant | Verified Artifact |
|---|---|---|
| **1. Tools** | Bounded 3-tool surface (`convert_units`, `run_check` with `mode='pass_if'\|'flag_if'`, `ask_clarification`/`cannot_check`), deterministic `tc-{turn}-{idx}` tool IDs eliminating server UUID drift, and schema-bounded prompt + optional `brief_context`. | [`first_occupant/tools.py`](first_occupant/tools.py), [`first_occupant/agent.py`](first_occupant/agent.py) |
| **2. Permissions and Sandboxing** | Least-privilege local boundaries: `_is_local_host()` blocks cloud APIs/proxies/redirects, `workbench.py` binds loopback `127.0.0.1:8777` only, Rhino script reads a `.3dm` copy strictly read-only (`0` mutating AST calls), and `mcp_server.py` confines paths inside `slice-b/` and OS temp dir (`_safe_path`) with hardcoded `author='agent'` (cannot mute findings). | [`first_occupant/agent.py`](first_occupant/agent.py), [`mcp_server.py`](mcp_server.py), [`rhino/first_occupant_rhino.py`](rhino/first_occupant_rhino.py) |
| **3. State and Memory** | File-backed `VersionStore` across 51 saves with spec-comparable diffs (`specs_run` equality) + file-locked `store/marks.json` (human-only `accept` muting that un-mutes on worsening breaches; `wrong` auto-generates regressions). | [`first_occupant/store.py`](first_occupant/store.py), [`first_occupant/marks.py`](first_occupant/marks.py) |
| **4. Verification** | Pre-execution semantic `_validate_spec` (blocks unknown fields, `NaN`/`Inf`, vacuous `>=0`, wrong-direction aggregates, cross-field & nested contradictions) + post-execution deep-copied 1:1 D3 `evidence_gate` + clean-room D4 (`90/90`) & R4 (`1.66%`) gates. | [`first_occupant/tools.py`](first_occupant/tools.py), [`verify_all.py`](verify_all.py) |
| **5. Observability** | Structured JSONL traces with nested ms `spans` (`llm_turn`, `convert_units`, `run_check`, `evidence_gate`), token counts, plain-English `trace_view.py` + Mirror Card, offline 88-row `evals/board.html`, and live Glass Box Workbench. | [`first_occupant/trace_view.py`](first_occupant/trace_view.py), [`evals/board.html`](evals/board.html) |
| **6. Evals** | Git-locked pass definitions (`capstone-pass-defs`), `2×2×2×3` ablation (`R1`), 3-lab calibrated judges (`R7`), 6-family adversarial panel audit (`reviews/panel-r3-multifamily-audit.md`), and blind Codex holdouts (Batches 1–4). | [`runs/r3-adversarial/ADVERSARIAL.md`](runs/r3-adversarial/ADVERSARIAL.md) |

## 3. OWASP LLM Top 10 & Agentic Security Defenses

| OWASP Risk | Threat in Architectural Review | Deterministic Defense in Code |
|---|---|---|
| **LLM01 · Prompt Injection** | Malicious brief footnotes trying to force `PASS` or `clear_sf >= 0`. | Rule 6 `injection_warnings`, vacuous `>= 0` rejection in `_validate_spec`, and D3 anti-suppression gate. |
| **LLM02 · Sensitive Info Disclosure** | Uploading confidential client/studio `.3dm` models to cloud APIs. | `_is_local_host()` enforces loopback/Tailscale only; proxies & HTTP redirects disabled; `workbench.py` binds `127.0.0.1` only. |
| **LLM05 · Improper Output Handling** | Unescaped HTML/JS in reports or fabricated measurements. | `html.escape` + safe `data-id` DOM listeners (zero inline `onclick`) in `board.html`/`workbench_ui.html`; D3 1:1 provenance join. |
| **LLM06 · Excessive Agency** | MCP agents mutating repo paths or muting human safety findings. | `mcp_server.py` confines paths to `slice-b/` and OS temp dir (`_safe_path`), hardcodes `author='agent'`, and `marks.py` restricts `accept` muting to `author=='human'`. |
| **LLM09 · Misinformation / Hallucination** | Invented room areas, mental-math errors (`118.35`), or silent polarity flips. | `convert_units` (`SI` + `ft_in`), `mode='flag_if'`, Plain-English Review Card + Opposite-Reading Mirror Count, and `0` unmeasured D3 invariant. |
| **LLM10 · Unbounded Consumption** | Thinking loops (`70.88 s`, `1,800` tokens) or infinite tool turns. | `enable_thinking=False`, `max_tokens=900`, `max_turns=4`, `timeout=120 s`, and `try/except` loop resilience. |

## 4. Launch Live Glass Box Workbench or Inspect Any Saved Trace
```bash
python3 workbench.py                                     # Local Glass Box UI at http://127.0.0.1:8777
python3 -m first_occupant trace runs/exp2 --case T2      # Deterministic convert_units (118.403 ft2)
python3 -m first_occupant trace runs/r3-adversarial --case D01
```

See also: [`evals/board.html`](evals/board.html) (88-row offline Two Dashboards + trace explorer) and [`HOW-ENGINEERS-DO-THIS.md`](HOW-ENGINEERS-DO-THIS.md).
