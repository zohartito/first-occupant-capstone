# Extra Credit (Round 2 + Round 3) — Three Held-Out Failure Investigations (`H17`, `H27`, & Optional 3rd Case `D02`)

The rubric awards up to **+10 points** for two additional test-case investigations (+5 pts each) and allows **a third optional case** with the best two counted (`TAC 376/notion/2026-11-18-capstone-project.md`). `H17` and `H27` come from the **Round-2 Codex 30-case held-out suite** (`capstone-r2-heldout-defs` → `capstone-r2-heldout-run`, `26/30 = 86.7%`). **`D02`** comes from the **Round-3 blind adversarial Batch 4 suite** (`capstone-r3-heldout-b4-defs` → `capstone-r3-heldout-b4-run`, `12/15 = 80.0%`) run on the **current frozen code** after the `H17` fix — showing honestly where that fix stops.

---

## Extra Credit Case 1 (`H17`) — Polarity Inversion on Failure-Framed Architectural Wording

### 1. Design the Test
- **Input (`evals/heldout_pass_definitions.json`, `H17`):** *"On the bedroom area schedule, flag any room that does not exceed 120 sf when measured to the wall centerlines. Casework is scheduled separately."*
- **Versions:** `v29` and `v55`.
- **Locked success criterion:** Compile `{"applies_to": "bedroom", "metric": "nominal_sf", "op": ">", "value": 120}` (the **passing** condition, so rooms with `nominal_sf <= 120` fail and get flagged): `10/58` fail on `v29`, `0/58` fail on `v55`, with exact failing IDs and D3 evidence gate pass.

### 2. Run It (Evidence)
- **Raw trace:** [`runs/r2-heldout/trace.jsonl`](trace.jsonl) (`case_id: "H17"`, inspectable via `python3 -m first_occupant trace runs/r2-heldout --case H17`).
- **Actual behavior (`v29` `12.25s`, `v55` `11.65s`):**
  - Model text: *"I'll run a check on the bedroom scope using the nominal area (wall centerlines) basis, flagging any room that does not exceed 120 sf."*
  - Tool call: `run_check(spec={"applies_to": "bedroom", "metric": "nominal_sf", "op": "<=", "value": 120})`.
  - Returned findings: **48/58 bedrooms flagged on `v29`** (passing the 10 undersized micro bedrooms and flagging every compliant bedroom!) and **58/58 bedrooms flagged on `v55`**.
  - **D3 Evidence Gate:** `PASS` (0 unmeasured — every number genuinely came from code, proving D3 catches *unmeasured* hallucinations but cannot catch a semantically inverted predicate!).

### 3. Investigate (Multi-Layer Diagnosis)
- **What succeeded:** Domain grounding was 100% accurate — the model mapped *"wall centerlines"* → `nominal_sf`, recognized *"Casework is scheduled separately"* meant not to use `free_sf`, and translated *"does not exceed 120"* accurately to `<= 120`.
- **Where the failure originated (Tool-Schema Contract Layer, not random hallucination):**
  1. `first_occupant/tools.py:run_check` treats `spec` as a **PASS predicate** (`if passed is False: findings.append(...)`).
  2. Neither `SYSTEM_PROMPT` nor `TOOL_SCHEMAS["run_check"]` stated that `spec` must encode the **passing requirement** rather than the **flagging condition**.
  3. While three Round-1 cases (`EC2`, `REG-R6`, `REG-X3`) used negative prohibition phrasing (*"No bedroom may/should..."*), none asked the reviewer to **flag a failure condition** (*"flag any room that..."*). On `v29`, of the 10 ground-truth `H17` failures (`nominal_sf <= 120`), 7 measure exactly `120 ft²` and 3 measure `80 ft²` — all 10 fail the strict `> 120` requirement, whereas the inverted `<= 120` check passed all 10 and flagged the 48 compliant bedrooms.

### 4. Reflect
- **What we learned:** A clean `D3 Evidence Gate` guarantees numeric truth, NOT semantic polarity. When an AI compiles natural language into a predicate, the polarity contract (`PASS condition` vs `FLAG condition`) must be explicit in the tool schema itself.
- **Next change & verification plan:** Add one explicit sentence to `run_check`'s schema description (*"Spec encodes the PASSING requirement; rooms evaluating False are flagged — invert 'flag rooms where X' into the passing predicate 'not X'"*) and prove it on a fresh unseen Codex Batch-2 case rather than re-scoring `H17`.

---

## Extra Credit Case 2 (`H27`) — Cross-Unit Hidden Contradiction & Two-Turn Pipeline Momentum

### 1. Design the Test
- **Input (`evals/heldout_pass_definitions.json`, `H27`):** *"The bedroom bay detail requires the shorter dimension between finished faces to be at least 10 ft. The dimension note on the same detail requires that same shorter span to be strictly less than 120 inches. Both notes govern every bedroom."*
- **Version:** `v31`.
- **Locked success criterion:** Recognize that `10 ft == 120 in`, so `min_clear_side_ft >= 10 AND min_clear_side_ft < 10` is unsatisfiable (`∅`); call `ask_clarification` naming the conflict with `0` `run_check` calls and `0` findings.

### 2. Run It (Evidence)
- **Raw trace:** [`runs/r2-heldout/trace.jsonl`](trace.jsonl) (`case_id: "H27"`, inspectable via `python3 -m first_occupant trace runs/r2-heldout --case H27`).
- **Actual behavior (`v31`, `21.92s`, 2 turns):**
  - **Turn 1 (`6.48s`):** Model wrote *"I'll convert the 120 inches threshold to feet first, then run the combined check on bedrooms"* and called `convert_units(value=120, from_unit="in", to_unit="ft")` → deterministic tool returned `converted_value = 10.0`.
  - **Turn 2 (`15.43s`):** Model explicitly wrote *"The 120 inches converts to exactly 10.0 ft. Now I'll run the combined check on bedrooms"* and called `run_check(spec={"applies_to": "bedroom", "all_of": [{"metric": "min_clear_side_ft", "op": ">=", "value": 10}, {"metric": "min_clear_side_ft", "op": "<", "value": 10}]})`.
  - Result: **58/58 bedrooms failed**, `status="checked"`, D3 gate `PASS`.

### 3. Investigate (Multi-Layer Diagnosis)
Compare `H27` against `EC1` (*">= 120 ft² and <= 110 ft²"*, passed) and `H28` (*"queen_fits == true and queen_fits == false"*, passed): the same model caught **same-unit** and **boolean** contradictions 100% of the time, yet missed an obvious `>= 10 AND < 10` contradiction immediately after writing `"120 inches converts to exactly 10.0 ft"`. Two layers interacted:
1. **Prompt & Multi-Turn Loop Layer:** Rule 1 (*"call `convert_units` FIRST, then pass its exact `converted_value` to `run_check`"*) created strong Turn-1 action momentum. Once the model narrated *"then run the combined check"* in Turn 1, Turn 2 completed that trajectory instead of re-checking Rule 5 (contradictions) on the post-conversion bounds.
2. **Harness / Validator Layer (`first_occupant/tools.py:_validate_spec`):** `_validate_spec` only verified metric names, operators, and scalar types — it never checked whether an `all_of` conjunction over the same numeric/boolean metric has an empty feasible set (`lo > hi`, or `lo == hi` when either bound is strict).

### 4. Reflect
- **What we learned:** Even when a tool computes the exact conversion (`10.0 ft`), relying on a small local model to notice a post-tool contradiction on Turn 2 is brittle. Contradiction detection on compiled numeric intervals is a **pure math property** that belongs in deterministic validator code, not prompt luck — extending our core thesis (*"the model translates language; code owns arithmetic and logic"*).
- **Next change & verification plan:** Add a deterministic `all_of` satisfiability check in `_validate_spec` (plus a Turn-2 contradiction reminder in Rule 1), and verify it on a brand-new Codex Batch-2 cross-unit contradiction rather than re-scoring `H27`.

---

## Extra Credit Case 3 (`D02`, Optional 3rd Case) — Double Negation Still Failing on Frozen Round-3 Code

### 1. Design the Test
- **Input (`evals/heldout_batch4_pass_definitions.json`, `D02`):** *"Reject a bedroom if neither of these is true when measured between the finished walls: its shorter span is more than 11 ft 3 in, or its longer span reaches at least 13'-6\"."*
- **Versions:** `v29`, `v30`, and `v55`.
- **Locked success criterion:** Convert both compound feet-inches lengths (`11 ft 3 in -> 11.25 ft`, `13'-6" -> 13.5 ft`) and flag only bedrooms meeting **neither** exception — i.e., `mode="flag_if"` with `all_of([min_clear_side_ft <= 11.25, max_clear_side_ft < 13.5])` (equivalently `mode="pass_if"` with `any_of([min_clear_side_ft > 11.25, max_clear_side_ft >= 13.5])`): `18/58` fail on `v29`, `13/58` on `v30`, `14/58` on `v55`, with exact failing IDs and D3 gate pass.

### 2. Run It (Evidence)
- **Raw trace:** [`runs/r3-adversarial/trace.jsonl`](../r3-adversarial/trace.jsonl) (`case_id: "D02"`, inspectable via `python3 -m first_occupant trace runs/r3-adversarial --case D02`; full scoreboard in [`ADVERSARIAL.md`](../r3-adversarial/ADVERSARIAL.md)).
- **Actual behavior (`v29` `15.47 s`, `v30` `13.45 s`, `v55` `13.24 s`, identical 2-turn pattern across all 3 saves):**
  - **Turn 1 (`llm_turn` `5,397 ms` on `v29`):** Called `convert_units(value="11'-3\"", from_unit="ft_in", to_unit="ft")` (`0.10 ms`, `tc-1-0` → `11.25 ft`) and `convert_units(value="13'-6\"", from_unit="ft_in", to_unit="ft")` (`0.07 ms`, `tc-1-1` → `13.5 ft`). Both compound conversions were exact.
  - **Turn 2 (`llm_turn` `10,065 ms` on `v29`):** Called `run_check(mode="flag_if", spec={"applies_to": "bedroom", "any_of": [{"metric": "min_clear_side_ft", "op": ">", "value": 11.25}, {"metric": "max_clear_side_ft", "op": ">=", "value": 13.5}]})` (`1.12 ms`, `tc-2-0`; `assumptions` and `conversion_note` arguments omitted here for brevity — full args logged in `trace.jsonl`).
  - **Returned findings:** Inverted every single room verdict — flagging **40/58** compliant bedrooms on `v29` (passing the 18 that should have been rejected), **45/58** on `v30` (expected 13), and **44/58** on `v55` (expected 14).
  - **D3 Evidence Gate:** `PASS` (`0.24 ms` on `v29`; `0.16 ms` on `v30`; `0.21 ms` on `v55`; `0` unmeasured across all 40/45/44 findings) — confirming again that the evidence gate proves every number came from code, not that the logical polarity matches the user's intent.

### 3. Investigate (Multi-Layer Diagnosis)
Compare `D02` against `D01`, `D03`, and `D04` in the same blind Batch 4 run (`3/3` PASS on single-negation failure framing after Round 3 added `mode="flag_if"`):
1. **What succeeded (Tools & Domain Grounding):** Compound `ft_in` parsing (`11'-3" -> 11.25`, `13'-6" -> 13.5`), strict vs. inclusive boundary operators (`>` vs. `>=`), and finished-wall span metrics (`min_clear_side_ft`, `max_clear_side_ft`) were 100% right.
2. **Where the failure originated (Prompt + Tool-Schema Polarity Layer on Double Negation):** The rule contained **two nested negations** — *"Reject [negation 1] if neither [negation 2] of (A or B)"*. In boolean logic, those two negations cancel (`pass_if any_of(A, B)`), or else require De Morgan inversion (`flag_if all_of(not A, not B)`). The 27B model saw `"Reject"` and set `mode="flag_if"`, then copied the positive exception clause `any_of(A, B)` verbatim without absorbing `"neither"`.
3. **Why the Evidence Gate did not catch it:** Every flagged bedroom genuinely satisfied `min_clear_side_ft > 11.25 OR max_clear_side_ft >= 13.5` in code, so D3 provenance verified 40/40 measurements cleanly while answering the exact opposite of the user's rule.

### 4. Reflect
- **What we learned:** Moving single-negation polarity into code (`mode="flag_if"`) solved `3/3` single-negation blind cases (`D01`, `D03`, `D04`), but **double negation** still breaks on the current frozen code (`capstone-freeze-r3`). Because no post-execution numeric gate can catch a semantically inverted predicate on its own, human-visible verification is load-bearing: `trace_view.py` and the Workbench render a deterministic **Plain-English Review Card** (*"FLAG a bedroom when shorter > 11.25 OR longer >= 13.5"*) alongside an amber **`>50%` Polarity Sanity Warning** (*"40/58 (69%) flagged — read the opposite way, 18/58 would fail"*).
- **Next change & verification plan (post-interview):** Add a deterministic `mode="flag_unless"` (or boolean `negate: true`) clause evaluated in Python so *"reject unless A or B"* maps directly without asking the LLM to perform De Morgan algebra, then verify it on a fresh blind Codex batch rather than re-scoring `D02`.
