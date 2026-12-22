# First Occupant (Slice B, Round 3) — Capstone Memo Facts Pack (`MEMO-FACTS.md`)

*Facts and verified evidence links only (strictly `<= 1,200` words). Write the memo in your own voice using [`MEMO-INTERVIEW.md`](MEMO-INTERVIEW.md).*

---

## Section 1 · User Problem, Live Product & Two Meaningful AI Capabilities

- **Problem & real data:** ARCH 302A produced **65** version folders; deterministic inventory ([`data/inventory.json`](data/inventory.json)) verified **51 usable saves** (`v6–v55`, incl. `v41a`+`v41`; `v54` aliased to `v53`; `186` `*bedroom*.json` vs `17` in `checks/bedrooms/` and `27` room-schema JSONs).
- **Nov 9 pivot:** Dropped blind-child persona after disability-simulation evidence showed role-play distorts competence without capturing orientation-and-mobility expertise; kept auditable brief review, version history, and deterministic route measuring ([`PLAN.md`](PLAN.md)).
- **Live product surfaces (`capstone-freeze-r3`, 100% local, `$0` API cost):**
  - **Core (`684` LOC, 7 files, `matplotlib` only):** [`first_occupant/`](first_occupant/) CLI (`review`, `diff`, `timeline`, `mark`, `trace` — lazy-imports `matplotlib`).
  - **Extensions (`<= 250` LOC each):** `routes.py` (`247`), `marks.py` (`231`), `workbench.py` (`213`, `127.0.0.1` Glass Box UI), `rhino/first_occupant_rhino.py` (`179`, read-only copy, **`not verified in live Rhino`**), `trace_view.py` (`168`), `mcp_server.py` (`166`, LLM06 stdio).
  - **Demo timings:** Dec 6 [`demo.sh`](demo.sh) `15.85 s` ([`demo_receipt.json`](runs/demo/demo_receipt.json)); R2 [`demo-live.sh`](demo-live.sh) cold `50.47 s` / warm `38.75 s` ([`timings.json`](runs/r2-demo-live/timings.json)).
- **Two AI capabilities:** (1) **Tool use** (`agent.py` maps English + `brief_context` to `convert_units`, `run_check(mode="pass_if"|"flag_if")`, `ask_clarification`/`cannot_check`; code owns math/polarity/geometry); (2) **Persistent state** (`store.py` + `marks.py` store reviews, enforce spec-comparable diffs, carry human-only marks, auto-generate regressions on `wrong`).
- **DVF & economics (honest):**
  - **Real human user (1):** Builder/architect (Zohar) marked all 4 `v55` findings in [`V55-FINDINGS.md`](V55-FINDINGS.md) / [`store/marks.json`](store/marks.json) (`F1: right`, `F2: accept`, `F3: accept`, `F4: wrong` → `UREG-001`; live wrong-share **`1/4 = 25.0%`**).
  - **Automated judge panel (NOT human users):** 3 local flagship labs ([`JUDGES.md`](runs/r2-judges/JUDGES.md)): `mac-qwen4-35b-a3b-q8`, `mac-inkling-2-mini`, `pc-gemma4-31b-q8` — calibrated **before** verdicts at **`12/12` catch, `0/8` FA each** (`36/36`, `0/24` FA).
  - **Market & economics:** AIA (Mar 2025): **`6%`** regular individual / **`8%`** firm integration, **`78%`** general AI concern (**`93%`** privacy/security). NCARB: architects retain **"responsible control"** over sealed submissions. Local MLX **`$0.00/review`** vs ~$0.015–$0.04 illustrative cloud estimate (~3.5k in / 300 out tokens); zero `.3dm` upload.

---

## Section 2 · System Design, 6 Harness Subsystems & OWASP Safeguards

- **Architecture:** Single AI box (`agent.py`) + 6 deterministic Python subsystems (Oct 28 lecture names) & 6 OWASP defenses in [`HARNESS.md`](HARNESS.md) / [`harness.png`](harness.png) (`LLM01` injection + vacuous `>=0`; `LLM02` loopback/Tailscale + `127.0.0.1` Workbench; `LLM05` zero inline `onclick`; `LLM06` MCP `_safe_path` inside `slice-b/` + OS temp + forced `author="agent"`; `LLM09` deterministic math/polarity + Mirror Card; `LLM10` `max_turns=4`, `enable_thinking=False`). Scope caveat: bedroom/playroom checks scan all measured rooms of that type across buildings/floors.
- **D3 Evidence Gate (`tools.py:evidence_gate`, framed honestly):** **By-construction architectural invariant** (NOT an observed hallucination rate): Python generates every finding, deep-copies outputs, and verifies 1:1 provenance on `(tool_call_id, id)` across `version/metric/op/threshold/value/unit/numeric_context/evidence/comment` (`0` unmeasured / `0` duplicates / `0` suppressed across **`9,423` comments in `224` files**, [`verify_all.py`](verify_all.py)).
- **D4 geometry & R4 route gates:** Clean-room [`evals/independent_d4_truth.py`](evals/independent_d4_truth.py) achieved **`90/90` (100.0%)** across 15 versions (`2/46` unmeasured LINK homes & bounding-box caveats). [`routes.py`](routes.py) passed raw-`.3dm` audit ([`HAND-CHECK.md`](runs/r2-routes/HAND-CHECK.md)) at **`1.66%` max diff** (`<=5%`), **`3/3` exact turns**, and its drawn lines connect `46/46` homes to lifts & **5 street exits**. On `v55` plan data, things block `32` homes' way to lift & street; `14` are unmeasured (3D-only objects unchecked), so `S093` fails (`12/149` classified checkable, 3 partial).
- **R5 parity & R6 loop:** Headless `.3dm` extraction matched **`68/68` rooms & `36/36` building fields (`0` diffs)**; CLI == Rhino headless == MCP matched on `v55` (`4/4` MCP tools, `author="agent"`, [`R5-PROOF.md`](runs/r2-mcp/R5-PROOF.md)). [`test_learning_loop.py`](evals/test_learning_loop.py) verified **9/9** groups incl. worsening-breach & tightened-threshold un-muting, human-only `accept`, and fail-closed `wrong` marks.

---

## Section 3 · Testing Chronology, 6-Family Panel & Blind Holdouts

- **Locked suite (`capstone-pass-defs`, Dec 6):** 8 Core + 2 EC + 13 Nov 9 Reg ([`pass_definitions.json`](evals/pass_definitions.json), Codex Gate 1).
- **Baseline (`capstone-baseline`):** **`4/8` Core, `0/2` EC, `10/13` Reg** ([`runs/baseline/results.json`](runs/baseline/results.json)). **D6 `T2`** traced across prompt contradiction, missing `convert_units` (`118.35`), and thinking exhaustion (`70.88 s`, [`D6-RUN-INVESTIGATION.md`](runs/d6-investigation/D6-RUN-INVESTIGATION.md)).
- **Exp 1 (`capstone-exp1`, prompt-only — REVISE):** `6/8` Core; caused dummy `nominal_sf >= 0` safety regressions ([`runs/exp1/DECISION.md`](runs/exp1/DECISION.md)). **Exp 2 (`capstone-exp2` — KEEP):** `8/8`, `2/2`, `13/13`, `T2=9.38 s`, `4/4` D8 models adopted `convert_units` ([`D8-MODEL-MATRIX.md`](runs/d8-models/D8-MODEL-MATRIX.md)).
- **R1 ablation (`capstone-r2-ablation`, 24 runs, 936 traces, 96/96 probes, 0 unstable):** `000→111`: **`19,21,19,21,17,21,17,21`**, exposing a 4th syntax-nesting edit in Dec 6 Exp 2 ([`ABLATION.md`](runs/r2-ablation/ABLATION.md)).
- **Independent Blind Codex Holdouts (`23` locked + `65` held-out incl. `10` diagnostic = **88** cases in offline [`evals/board.html`](evals/board.html)):**
  - **Batch 1 (30 cases, frozen R1):** **`26/30` (86.7%)** — failed `H06`/`H26` (`d_*`), `H17` (polarity), `H27` (cross-unit contradiction) ([`HELDOUT.md`](runs/r2-heldout/HELDOUT.md)).
  - **Batch 2 (10 diagnostic):** **`9/10`** ([`BATCH2.md`](runs/r2-heldout-batch2/BATCH2.md)). **Batch 3 (10 R2 post-fix blind):** **`7/10` (70.0%)** — `7/7` code fixes, `0/3` polarity (`C04–C06`; panel also caught `C05`'s `ft→ft` identity shortcut) ([`BATCH3.md`](runs/r2-heldout-batch3/BATCH3.md)).
  - **6-Family, 10-Seat Panel Audit ([`reviews/panel-r3-multifamily-audit.md`](reviews/panel-r3-multifamily-audit.md)):** Surfaced server UUID non-determinism (fixed via `tc-{turn}-{idx}`), wrong-direction aggregates (`min_trash_sf <= 150`), vacuous `>=0`, cross-field/nested contradictions, OWASP LLM06 gaps, and `28/45` vanished-ID inflation. Pinning all fixes (`capstone-r3-fixes-pinned`) passed **23/23 (100%)** R1 regcheck (`T2=6.77 s`, nested ms spans).
  - **Batch 4 (15 R3 Blind Adversarial, `capstone-r3-heldout-b4-defs → run`):** **`12/15 (80.0%)`**, D3 `100%` PASS ([`runs/r3-adversarial/ADVERSARIAL.md`](runs/r3-adversarial/ADVERSARIAL.md)) — `polarity_units` jumped `0/3 → 3/4` via `mode="flag_if"` & real `ft_in`, `building_agg_and_context` `3/3`, `layperson_and_boundary` `2/2`, `adversarial_security` `3/4` (`2/2` subtle injections + `D11` 4-unit conflict); `D10` & `D15` intercepted by Python validators in `<0.25 ms` with `0` false findings (`14/15` safe).

---

## Section 4 · Real `v55` Findings & Two Dashboards (*Signal vs. Noise*)

- **Real `v55` audit ([`V55-FINDINGS.md`](V55-FINDINGS.md), 11 rules, 4 findings):** `F1` D trash `63.0 ft² < 100` (under chutes); `F2` S4 steel canopy `78.293 ft > 75` at `(1158.7, 711.9)`; `F3` D open-air `456.0 ft² < 600`; `F4` R2 false alarm `total_units=46` vs `==40` (missed `S033` +6 replacement; R3 `brief_context` passed blind `D07`, while Workbench Preset 4 still fires `==40` on `"Add 40 units"`).
- **Two Dashboards ([`evals/board.html`](evals/board.html)):**
  - **AI Quality:** R3 `23/23` regcheck, blind `B1 26/30 · B3 7/10 · B4 12/15 (80.0%)`, P50/P95 latency `6.48 s / 18.55 s` (`68` timed R3 runs; `>99.9%` LLM vs mean `0.39 ms/run` Python/D3 spans).
  - **Product Outcomes (honest split):** **`9/9`** (`v29→v30`) & **`10/11` (90.9%, `v29–v55`)** same-ID verified bedroom fixes (`0` vanished IDs); full 51-save proxy `45/276 (16.3%)` splits into **`17` same-ID verified** vs **`28` vanished room IDs** (`v6–v12` layout churn). Live human counter-metric in `store/marks.json`: **`1/4 (25.0%)` wrong** (`right=1, wrong=1, accept=2`, `UREG-001` persisted).

---

## Extra Credit · Three Held-Out Failure Investigations (`H17`, `H27`, & Optional 3rd Case `D02`)

Full 4-part traces in [`runs/r2-heldout/EXTRA-CREDIT-HELDOUT.md`](runs/r2-heldout/EXTRA-CREDIT-HELDOUT.md) (rubric allows 3, best 2 count):
1. **`H17` (Polarity inversion):** *"flag any room that does not exceed 120 sf"* emitted `nominal_sf <= 120` flagging `48/58` compliant `v29` rooms; fixed in R3 via deterministic `mode="flag_if"` + Mirror Card.
2. **`H27` (Cross-unit contradiction):** *"`>= 10 ft` and `< 120 inches`"* converted `120 in → 10.0 ft` then ran impossible `>= 10 AND < 10` (`58/58` false fails); fixed via `_check_all_of_satisfiable` (expanded in R3 to cross-field & nested `any_of`).
3. **`D02` (Optional 3rd — double negation, still fails on frozen R3 code):** *"Reject a bedroom if neither: shorter > 11 ft 3 in OR longer >= 13'-6\""* converted both `ft_in` values cleanly (`11.25`, `13.5`) then emitted `mode="flag_if"` on `any_of(>11.25, >=13.5)`, dropping `"neither"` and flagging `40/58` compliant `v29` rooms (expected `18`) while passing D3 (`0` unmeasured) — showing where `mode="flag_if"` stops and why human-visible Mirror Cards matter ([`ADVERSARIAL.md`](runs/r3-adversarial/ADVERSARIAL.md)).
