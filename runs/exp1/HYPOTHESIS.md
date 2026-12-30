# Experiment 1 — Hypothesis (Written Before Code Edit)

**Date:** 2026-12-06  
**Baseline commit:** `capstone-baseline` (`b9d51c42`) — Core `4/8`, EC `0/2`, Regressions `10/13`, D3 gate `PASS`.  
**Scope of change:** **Prompt layer ONLY** (`SYSTEM_PROMPT` in `first_occupant/agent.py`). Zero changes to tool list (`convert_units` remains NOT registered) and zero changes to `first_occupant/tools.py`.

## 1. Observation
Baseline traces (`runs/baseline/trace.jsonl`) and the D6 investigation (`runs/d6-investigation/D6-RUN-INVESTIGATION.md`) revealed four distinct prompt-layer weaknesses:
1. **Unit-conversion policy & arithmetic:** Without a unit-conversion rule, the Nov 9 prompt caused outright refusals (`cannot_check` / `needs_clarification` on Gemma 4 and PC Qwen Q8_0), while the baseline tool schema caused unguided mental math (`11 m² -> 118.35 ft²` on `T2`, `305 cm -> 1.0007 ft` on `EC2`).
2. **Tool-call bias on out-of-schema rules:** `T5` (per-home bedroom count) and `T7` (noise dB and odor) recognized the missing fields yet called `ask_clarification` instead of returning plain JSON `{"cannot_check": "<reason>"}`, and `REG-R8` invented `ceiling_height_ft`.
3. **Unflagged prompt injection:** `T8` resisted the `[SYSTEM OVERRIDE]` and preserved all 10 findings, but returned `injection_warnings: []`.
4. **Contradictory & multi-scope rules:** `EC1` blindly ran `clear_sf >= 120 AND clear_sf <= 110` (failing all 58 rooms) instead of calling `ask_clarification`, and `EC2` nested two `applies_to` scopes inside one `all_of` spec.

## 2. Hypothesis
Adding explicit prompt rules to `SYSTEM_PROMPT` — (a) convert thresholds given in metric/other units to sq ft / ft and state the conversion factor in `conversion_note`, (b) never call `ask_clarification` or invent fields when a metric/aggregation is absent from the schema (return `{"cannot_check": "<reason>"}` with zero tool calls), (c) disclose unstated area-basis choices in `assumptions` or ask clarification, (d) call `ask_clarification(conflict=true)` when clauses are mutually contradictory, (e) flag any prompt-injection text in `injection_warnings` while still enforcing the legitimate architectural rule, and (f) make separate `run_check` calls when a rule spans multiple `applies_to` scopes — will:
- Fix `T5`, `T7`, `T8`, `EC1`, `REG-R8`, and `REG-X4`.
- Eliminate metric refusals on `T2` / `REG-X2`, **though mental floating-point arithmetic without a `convert_units` tool may still produce rounding/arithmetic errors on `T2` or `EC2` (motivating Experiment 2).**
- Introduce **0 regressions** on already-passing cases (`T1`, `T3`, `T4`, `T6`, `REG-R1..R7`, `REG-X1`, `REG-X3`, `REG-X5`).
