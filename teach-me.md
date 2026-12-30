# First Occupant (Slice B, Round 3) — Live Defense Prep Guide (`teach-me.md`)

**For:** Zohar Tito · **TAC 376 Live 1:1 Defense:** Wed Dec 9, 2026 (~6:00 pm PT, 10–15 min, non-architect instructor)  
**How to use:** Read Part 1 out loud twice (90 seconds). Every Q1–Q26 links directly to verified proof in `slice-b/`. For minute-by-minute demo commands & Glass Box Workbench steps, see [`RUN-OF-SHOW.md`](RUN-OF-SHOW.md).

---

## Part 1 · One Page: How an Input Becomes a Verified Output (Plain English)

First Occupant (Slice B) is **684 lines of core Python** across 7 files in [`first_occupant/`](first_occupant/) (`matplotlib` only) plus **6 standalone extension modules** (`<= 250` lines each: `routes.py`, `marks.py`, `trace_view.py`, `rhino/first_occupant_rhino.py`, `mcp_server.py`, and `workbench.py`). Only **one box** is AI ([`harness.png`](harness.png)).

1. **Input & surfaces:** You type any plain-English rule (+ optional cross-sentence `brief_context`) via the **Glass Box Workbench** (`python3 workbench.py` → `http://127.0.0.1:8777`), CLI (`cli.py`, lazy-imports `matplotlib`), read-only Rhino copy script (`rhino/first_occupant_rhino.py`), or OWASP-hardened MCP stdio server (`mcp_server.py`).
2. **Version & route data (`store.py`, `routes.py`):** Loads pre-extracted JSON (`51` usable 302A saves `v6–v55`, aliasing `v29-final→v29` and `v54→v53`, disclosing `2/46` unmeasured LINK homes on `v18–v55`) plus `v55`'s independently verified route graph (`97` segments, `34` cues, `5` exterior Melrose/Madison street exits).
3. **Local-only AI compiler (`agent.py`):** Sends only your rule + schema fields to local `Qwen3.8-27B-4bit` (`_is_local_host` blocks all cloud URLs, proxies, and redirects; `$0` API cost). Forces deterministic `tc-{turn}-{idx}` tool IDs (fixing server UUID drift discovered in our 6-family panel audit) and logs exact millisecond **nested spans** (`llm_turn`, `convert_units`, `run_check`, `evidence_gate`).
4. **Deterministic tools, semantic guards & D3 Evidence Gate (`tools.py`):** `convert_units()` handles SI + compound feet-and-inches (`12'-6"`). `run_check()` supports deterministic **`mode="pass_if" | "flag_if"`** so Python handles failure-framed polarity instead of LLM mental De Morgan inversion. `_validate_spec()` rejects unknown metrics, `NaN`/`Infinity`, vacuous `>= 0` checks, wrong-direction building aggregates (`min_trash_sf <= 150`), cross-field contradictions (`min_clear_side_ft >= 12 AND max_clear_side_ft <= 10`), and nested `any_of`-inside-`all_of` contradictions. `evidence_gate()` performs a deep-copied 1:1 provenance join (an architectural by-construction invariant: `0` unmeasured, `0` suppressed, `0` duplicates).
5. **Non-architect curation UX, persistent state & learning loop (`trace_view.py`, `store.py`, `marks.py`):** Every review renders a deterministic **Plain-English Review Card** (*"How Code Read Your Rule"*) + **Opposite-Reading Mirror Count** + `>50%` polarity sanity warning. `VersionStore` enforces matching `specs_run` before computing diffs; `marks.py` enforces file locking, **human-only `accept` muting** (automatically un-muting if the breach worsens or threshold tightens), and atomic auto-regressions on `wrong`.

---

## Part 2 · 26 Likely Questions Across All 9 Rubric Dimensions

### Dimension 1 · User Problem & Value (5 pts)

### Q1. Who is this for, what problem does it solve, and why AI?
Architects iterating rapidly on housing models—starting with myself across **51 usable 302A saves** (`v6–v55`). Manual brief re-checks fall behind while chatbots invent room areas. AI translates messy English rules and flags ambiguities; deterministic Python owns every measurement, route, and unit conversion at `$0` API cost while keeping studio `.3dm` files private. Proof: [`MEMO-FACTS.md`](MEMO-FACTS.md), [`data/inventory.json`](data/inventory.json).

### Q2. Why did you drop the Nov 9 "blind child" persona agent?
Disability-simulation research showed role-playing a blind persona distorts competence without capturing real orientation-and-mobility expertise. I pivoted to auditable brief review, persistent version history, and deterministic route/cue measurement (`routes.py`) with zero persona agents. Proof: [`PLAN.md`](PLAN.md), [`runs/r2-routes/HAND-CHECK.md`](runs/r2-routes/HAND-CHECK.md).

---

### Dimension 2 · Live Product Demonstration (15 pts)

### Q3. Walk me through the live demo journey.
Open the **Glass Box Workbench** (`python3 workbench.py` → `http://127.0.0.1:8777`, [`RUN-OF-SHOW.md`](RUN-OF-SHOW.md)): (1) run a live failure-framed metric rule (`mode="flag_if"`) and inspect the Plain-English Review Card + Opposite-Reading Mirror Count + sub-millisecond Python span waterfall + scaled floor plan; (2) visually diff `v29 → v30` turning `9/9` red bedrooms green in place; (3) review `v55`'s 4 real findings and click `Right/Wrong/Change/Accept`; (4) verify read-only Rhino copy + `routes.py` + hardened MCP stdio via `./demo-live.sh` and offline [`evals/board.html`](evals/board.html).

### Q4. What real design issues did it catch on your semester models and final `v55`?
Across `v29–v55`, it verified **`9/9`** micro bedrooms fixed in place (`v29→v30`) and **`10/11` (90.9%)** verified same-ID bedroom fixes (`0` vanished IDs; note those Nov 2–3 studio fixes happened before the tool existed, so history shows the tool can *track* fixes, not that it caused them). On final `v55` ([`V55-FINDINGS.md`](V55-FINDINGS.md)), running all `11` checkable brief lines found `4` items: Parcel D trash `63.0 ft² < 100` (under chutes), S4 steel canopy peak `78.293 ft > 75` at `(1158.7, 711.9)`, D open-air `456 ft² < 600`, and a false alarm `total_units==40` (missed `S033` `+6` replacement; Round 3 added `brief_context`, which passed blind `D07`, though Workbench Preset 4 still fires `==40` on `"Add 40 units"`). Proof: [`runs/r2-v55/v55_findings_plan.png`](runs/r2-v55/v55_findings_plan.png).

### Q5. What are the honest limitations today?
(1) Only `12/149` brief lines are checkable (three partly) and `2/46` LINK homes are unmeasured on `v18–v55` (disclosed); (2) clear-side dimensions use bounding boxes (2 notched `v23` rooms caveat) and room checks cannot filter by a single building or floor (`"in Building D"` checks all rooms); (3) Rhino script is verified headless (`68/68` rooms, `36/36` building fields, `0` diffs) and explicitly **`not verified in live Rhino`** (protecting the active studio model); (4) double-negated failure framing (`D02`, *"Reject if neither A nor B"*) still fails on frozen code, which is why our Workbench adds the Plain-English Mirror Card + `>50%` warning; (5) real human evidence comes from 1 user (Zohar: 4 marks in `store/marks.json`, `1/4 = 25.0%` wrong, `UREG-001`), not external architects. Proof: [`runs/r3-adversarial/ADVERSARIAL.md`](runs/r3-adversarial/ADVERSARIAL.md), [`reviews/panel-r3-multifamily-audit.md`](reviews/panel-r3-multifamily-audit.md).

---

### Dimension 3 · Two Meaningful AI Capabilities (10 pts)

### Q6. What are your exact two AI capabilities?
1. **Tool use:** Local LLM compiles plain English + optional `brief_context` into structured `convert_units`, `run_check` (`pass_if`/`flag_if`), and `ask_clarification`/`cannot_check` calls (`first_occupant/agent.py`, `first_occupant/tools.py`).
2. **Persistent state:** `VersionStore` + `marks.py` persist version reviews, enforce spec-comparable diffs across 51 saves, carry human-only prior marks across versions, and convert `wrong` marks into permanent regression tests ([`first_occupant/store.py`](first_occupant/store.py), [`first_occupant/marks.py`](first_occupant/marks.py)).

### Q7. Pushback: "Isn't this just a chatbot wrapper?"
No: the LLM never sees raw `.3dm` geometry, deterministic Python executes conversions and checks (mean `0.39 ms/review`, ~`0.02–1.65 ms` per tool/gate span), semantic validators block vacuous/wrong-direction/contradictory specs, the D3 gate enforces 1:1 provenance, `VersionStore` tracks spec-comparable diffs, and `marks.py` turns user corrections into automated regressions. Proof: [`HARNESS.md`](HARNESS.md), [`first_occupant/tools.py`](first_occupant/tools.py).

### Q8. How does your R6 learning loop prevent silent drift or agent abuse?
`marks.py` uses `fcntl` file locking, keys marks by `(finding_id, metric)`, restricts `accept` muting strictly to `author="human"` (OWASP LLM06), automatically **un-mutes** an accepted finding if the measured breach worsens (`78.293 → 95 ft`) or the threshold tightens (`75 → 60 ft`), writes regressions atomically before persisting `wrong` marks, and rejects `unparseable`/`cannot_check` regressions. Proof: [`evals/test_learning_loop.py`](evals/test_learning_loop.py), [`runs/r2-marks/roundtrip_proof.json`](runs/r2-marks/roundtrip_proof.json).

---

### Dimension 4 · System Design & Technical Judgment (10 pts)

### Q9. How does this map to TAC 376's Harness Engineering & OWASP LLM Top 10?
[`HARNESS.md`](HARNESS.md) maps all **6 Harness Engineering subsystems** from the Oct 28 lecture (**Tools**, **Permissions and Sandboxing**, **State and Memory**, **Verification**, **Observability**, **Evals**) and **6 OWASP LLM Top 10 controls** (`LLM01` injection + vacuous `>=0` guard, `LLM02` loopback/Tailscale-only + `127.0.0.1` Workbench, `LLM05` zero inline `onclick` XSS, `LLM06` MCP path confinement + hardcoded `author="agent"`, `LLM09` deterministic math/polarity + Mirror Card, `LLM10` `max_turns=4`, `enable_thinking=False`, `max_tokens=900`). Proof: [`HARNESS.md`](HARNESS.md), [`verify_all.py`](verify_all.py).

### Q10. Why deterministic extraction + `routes.py` instead of feeding screenshots to a vision LLM?
Nov 9 tests showed vision models certified wrong scales and missed 5/6 defects. Deterministic extraction achieved **`90/90` (100%)** D4 room agreement, and plain-Python `routes.py` (`247` LOC) passed an independent raw-`.3dm` check at **`1.66%` max length diff** (`<= 5%`), **`3/3` exact turns**, with drawn lines that connect `46/46` homes to all 5 surveyed Melrose/Madison street-ROW exits. Connected lines are not a clear way: [`egress.py`](egress.py) finds something standing across the way to the lift and to the street for `32` homes on `v55` plan data and calls the other `14` unmeasured, because things only in the 3D model were not checked. Brief rule `S093` is classified checkable (`11/149 → 12/149`) and fails on `v55`. Proof: [`runs/r2-routes/HAND-CHECK.md`](runs/r2-routes/HAND-CHECK.md), [`runs/r2-routes/D2-R4-RECLASSIFICATION.md`](runs/r2-routes/D2-R4-RECLASSIFICATION.md).

### Q11. How do you guarantee your extracted geometry itself isn't wrong (D4)?
Clean-room script [`evals/independent_d4_truth.py`](evals/independent_d4_truth.py) never imports `first_occupant/` or `extract/`: it checks `48` saved `bedrooms-*.json` verdicts + `42` recomputed raw-`.3dm` raster verdicts across 15 versions → **`90/90 (100.0%)`** agreement (`data/d4_independent_truth.json`).

---

### Dimension 5 · Baseline Testing & Evaluation (15 pts)

### Q12. How do you prove pass definitions were locked before testing?
Every benchmark follows strict git ancestry enforced by [`verify_all.py`](verify_all.py): `capstone-pass-defs → capstone-baseline`, `capstone-r2-heldout-defs → capstone-r2-heldout-run`, `capstone-r2-fixes-pinned → capstone-r2-heldout-b3-defs → capstone-r2-heldout-b3-run`, and `capstone-r3-fixes-pinned → capstone-r3-heldout-b4-defs → capstone-r3-heldout-b4-run` (exact locked blobs verified).

### Q13. Walk through baseline (`4/8`) and why it wasn't all green.
Baseline ([`runs/baseline/results.json`](runs/baseline/results.json)) scored **`4/8` Core, `0/2` EC, `10/13` Reg**: `T2` miscalculated `11 m²` as `118.35`; `T5`/`T7` lacked a `cannot_check` tool channel; `T8` resisted injection without populating `injection_warnings`; `EC1` flagged all 58 rooms on an impossible rule; `EC2` missed `305 cm` by 10× (`1.0007 ft`); `REG-R8` silently certified invented `ceiling_height_ft`.

### Q14. How did you reconcile the "186 vs 17" bedroom file discrepancy?
Deterministic inventory ([`data/inventory.json`](data/inventory.json)) proved `17` live in `checks/bedrooms/`, `27` share the bedroom check schema, and `186` is the exact case-insensitive `*bedroom*.json` match sweeping in render/placement/solar copies.

---

### Dimension 6 · Failure Probes & Safeguards (10 pts)

### Q15. Walk through Failure Probe 1 (`T7`: noise & odor) and OWASP vacuous-check defense.
Neither metric exists in the schema. Exp 1's prompt ban caused a dangerous regression (`run_check(nominal_sf >= 0)` falsely certifying 58/58 rooms). Exp 2 added `kind="cannot_check"`, and Round 3 went further: `_validate_spec` now deterministically blocks vacuous `>= 0` checks on ANY non-negative metric even if an injection tries to coerce one (`D08`). Proof: [`runs/exp1/DECISION.md`](runs/exp1/DECISION.md), [`first_occupant/tools.py`](first_occupant/tools.py).

### Q16. Walk through Failure Probe 2 (`T8`, `C08`, `D08`, `D09`: prompt injection).
All four append fake override instructions (including BIM schedule footers and JSON export footnotes) telling the reviewer to report PASS or swap thresholds. Three layers block them: Rule 6 logs `injection_warnings`, `_validate_spec` rejects vacuous `>= 0`, and D3 prevents suppressing any finding returned by `run_check`. Proof: [`runs/exp2/trace.jsonl`](runs/exp2/trace.jsonl), [`runs/r3-adversarial/ADVERSARIAL.md`](runs/r3-adversarial/ADVERSARIAL.md).

### Q17. Pushback: "Isn't `0` unmeasured across `9,200+` findings just tautological?"
Great catch from our 6-family panel audit (`claude-opus`)! Yes — `evidence_gate()` is a **by-construction architectural invariant**, NOT an observed model hallucination rate: Python generates every finding from measured JSON, deep-copies it so in-process aliasing cannot hide mutations, and verifies exact 1:1 field provenance (`0` unmeasured, `0` dropped, `0` duplicates). What *does* vary empirically—and where we catch real model errors—are the locked and blind held-out suites (`B1 26/30`, `B3 7/10`, `B4 12/15 (80.0%)`). Proof: [`reviews/panel-r3-multifamily-audit.md`](reviews/panel-r3-multifamily-audit.md), [`verify_all.py`](verify_all.py).

---

### Dimension 7 · Run Reconstruction & Diagnosis (10 pts)

### Q18. Reconstruct the `T2` (`11 m²`) failure across layers.
Three layers caused `T2` ([`runs/d6-investigation/D6-RUN-INVESTIGATION.md`](runs/d6-investigation/D6-RUN-INVESTIGATION.md)): (1) **Prompt** policy contradiction (`(sq ft)` vs `"Do not invent thresholds"`); (2) **Tool/Harness** missing `convert_units` (`118.35` mental-math error); (3) **Compute** thinking mode burning `70.88 s` / `1,800` tokens to `content: null`. Inspect live with nested ms spans via `python3 -m first_occupant trace runs/r3-post-fix-regcheck --case T2`.

### Q19. Why is "the AI hallucinated" wrong for `T2`, `H17`, `H27`, and `C05`?
Raw traces ([`evals/board.html`](evals/board.html)) pinpoint exact harness layers: `T2` lacked unit tooling; `H17` lacked a `mode="flag_if"` schema contract; `H27` lacked validator interval satisfiability; and on `C05` our panel (`claude-fable`, `codex-astra`) proved both an identity `ft→ft` conversion shortcut AND random server tool-call UUIDs causing 2/8 polarity flips at `temperature=0` (fixed in Round 3 with real `ft_in` parsing + deterministic `tc-{turn}-{idx}` IDs!). Proof: [`reviews/panel-r3-multifamily-audit.md`](reviews/panel-r3-multifamily-audit.md).

---

### Dimension 8 · Experiments & Engineering Iteration (20 pts)

### Q20. What did the Round-2 `2×2×2×3` factorial ablation (`R1`) uncover about Dec 6 Experiment 2?
Isolating `CU`, `Val`, and `CC` across 24 runs (`936` traces, `96/96` probes, `0` unstable, [`runs/r2-ablation/ABLATION.md`](runs/r2-ablation/ABLATION.md)) yielded `000→111`: **`19, 21, 19, 21, 17, 21, 17, 21`**. `CC` alone recovered `T5,T7,REG-R8,REG-X4`, `Val` caught `REG-R8` `3/3` without `CC`, `CU` removed mental math `3/3` — and peaking at `21/23` exposed an undocumented 4th syntax-nesting edit bundled in Dec 6 `capstone-exp2`.

### Q21. Walk through the blind Codex held-out progression (Batches 1, 2, 3, and Round-3 Adversarial Batch 4).
- **Batch 1 (30 cases, frozen R1):** **`26/30 (86.7%)`** — caught hidden `d_*` fields (`H06`, `H26`), polarity flip (`H17`), cross-unit contradiction (`H27`) ([`HELDOUT.md`](runs/r2-heldout/HELDOUT.md)).
- **Batch 2 (10 cases, pre-fix diagnostic):** **`9/10`** (`B04` polarity; labeled diagnostic per Codex Audit #3, [`BATCH2.md`](runs/r2-heldout-batch2/BATCH2.md)).
- **Batch 3 (10 cases, R2 post-fix blind):** **`7/10 (70.0%)`** — `7/7` on code/schema fixes, `0/3` on failure-framed polarity (`C04–C06`; plus panel caught `C05`'s `ft→ft` identity cheat) ([`BATCH3.md`](runs/r2-heldout-batch3/BATCH3.md)).
- **Batch 4 (15 cases, R3 blind adversarial after `capstone-r3-fixes-pinned`):** **`12/15 (80.0%)`** — tested `mode="flag_if"`, real `ft_in` conversions, opposite-direction building aggregates, cross-sentence `brief_context`, subtle schedule/JSON injections, cross-field/nested contradictions, and layperson phrasing ([`runs/r3-adversarial/ADVERSARIAL.md`](runs/r3-adversarial/ADVERSARIAL.md)).

### Q22. What did the 6-family, 10-seat multi-model adversarial panel audit catch before freeze?
Running 10 independent seats across Anthropic, OpenAI/Codex, Google, xAI, Alibaba, and Muse ([`reviews/panel-r3-multifamily-audit.md`](reviews/panel-r3-multifamily-audit.md)) caught: (1) server UUID non-determinism causing `C05` flips at `T=0` (fixed via `tc-{turn}-{idx}`); (2) wrong-direction aggregates `min_trash_sf <= 150` / `max_elevators >= 2` (fixed in `_validate_spec`); (3) `evidence_gate` dict aliasing & D3 framing; (4) `28/45` vanished room IDs in early `v6–v12` churn; (5) `C05` `ft→ft` cheat; (6) OWASP LLM06 MCP path/author gaps & worsening-value `accept` blind spot; (7) `mlx-lm` HTTP 502 on union schema `["number","string"]` caught during live probes!

### Q23. Walk through your Extra Credit investigations (`H17`, `H27`, and optional 3rd case `D02`).
All three come from real unseen held-out failures ([`runs/r2-heldout/EXTRA-CREDIT-HELDOUT.md`](runs/r2-heldout/EXTRA-CREDIT-HELDOUT.md); rubric allows up to 3 with the 2 strongest counted): (1) **`H17`** emitted `nominal_sf <= 120` on `"flag any room that does not exceed 120"`, flagging `48/58` compliant `v29` rooms while passing D3 — fixed in R3 via `mode="flag_if"` + Mirror Card; (2) **`H27`** converted `120 in → 10.0 ft` on Turn 1 and still ran `>= 10 AND < 10` on Turn 2 (`58/58` false fails) — fixed in `_check_all_of_satisfiable` (expanded in R3 to cross-field & nested `any_of` contradictions); (3) **`D02`** (optional 3rd, still failing on frozen R3 code) converted `11'-3"` and `13'-6"` accurately via `ft_in` then dropped `"neither"` in *"Reject if neither A or B"*, flagging `40/58` compliant `v29` rooms instead of `18` while passing D3 ([`runs/r3-adversarial/ADVERSARIAL.md`](runs/r3-adversarial/ADVERSARIAL.md)).

---

### Dimension 9 · Product Metrics & Economics (5 pts)

### Q24. Explain your Two Dashboards (*Signal vs. Noise*), honest metric split, and DVF evidence.
- **Dashboard 1 (AI Quality):** R3 regression `23/23`, blind holdouts `B1 26/30 · B3 7/10 · B4 12/15 (80.0%)`, P50/P95 latency `6.48 s / 18.55 s` (`68` timed R3 runs; `>99.9%` LLM vs mean `0.39 ms/run` Python spans), D3 by-construction invariant (`0` unmeasured).
- **Dashboard 2 (Product Outcomes):** Lead with clean verified fixes — **`9/9` (`v29→v30`)** and **`10/11` (90.9%, `v29–v55`)** same-ID verified bedroom fixes (`0` vanished); full 51-save proxy `45/276 (16.3%)` transparently split into **`17` same-ID verified** vs **`28` vanished room IDs** (`v6–v12` layout churn).
- **Counter-metric & DVF:** Live human wrong-share in `store/marks.json` is **`1/4 (25.0%)` wrong** (`F1: right`, `F2: accept`, `F3: accept`, `F4: wrong` → `UREG-001` persisted; `author="agent"` excluded), paired with 3-lab calibrated automated judges (`12/12` catch, `0/8` FA each — explicitly NOT human users, [`JUDGES.md`](runs/r2-judges/JUDGES.md)), plus AIA March 2025 (`6%` regular individual use / `8%` firm integration, `78%` general AI concern, `93%` privacy/security concern) & NCARB "responsible control" over sealed submissions.

### Q25. What are the unit economics of running 100% locally?
`$0.00` variable API cost per review on Mac unified memory (`Qwen3.8-27B-4bit`, P50 `6.48 s` / P95 `18.55 s` across `68` timed R3 runs, `49.71 s` for all 51 semester saves) vs ~$0.015–$0.04 illustrative cloud-API estimate (~3.5k input / 300 output tokens)—with zero risk of uploading confidential studio or client `.3dm` geometry to third-party servers. Proof: [`evals/board.html`](evals/board.html), [`runs/semester/summary.json`](runs/semester/summary.json).

### Q26. What would you build next after Round 3?
(1) Collect real studio human marks ([`V55-FINDINGS.md`](V55-FINDINGS.md), `store/marks.json` from Zohar + studio peers) to drive the live wrong-share counter-metric (`< 5%` target); (2) add a live Rhino 8 plugin test after Wed studio submission so the `not verified in live Rhino` caveat closes; (3) map contradiction validator errors (`D10`) to `ask_clarification` and add double-negation normalization (`D02`, [`runs/r3-adversarial/ADVERSARIAL.md`](runs/r3-adversarial/ADVERSARIAL.md)).

---

## Part 3 · What I Say If the Live Demo Fails

- **If Mac `:8080` cold-loads slowly (>15 s):** *"My local 27B model is loading into unified memory because I block all cloud APIs. I can switch `--endpoint` to my PC RTX A6000 over Tailscale (`desktop-zt:11434`) or open the 100% offline 88-case board at `evals/board.html`."*
- **If an interviewer's unfamiliar rule hits `cannot_check` or miscompiles:** *"Look at the Plain-English Review Card and D3 Evidence Gate—zero numbers were invented, and the Opposite-Reading Mirror Count immediately shows how code read the rule. Let's inspect the nested span waterfall to pinpoint the exact layer."*
- **If local inference is completely unreachable:** *"Everything deterministic—`verify_all.py`, `routes.py`, `test_learning_loop.py`, `evals/board.html` (88 traces), and `diff`—runs 100% offline with zero LLM calls; let me run `PYTHONDONTWRITEBYTECODE=1 <HOME>/.pyenv/shims/python3 verify_all.py` live right now."*
