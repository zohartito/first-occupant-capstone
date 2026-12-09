# Experiment 2 — Hypothesis (Written Before Code Edit)

**Date:** 2026-12-06  
**Prior commit:** `capstone-exp1` (`4ccf27e5`) — Core `6/8`, EC `2/2`, Regressions `11/13`, D3 gate `PASS`.  
**Scope of change:** **Harness & Tool Layer** (`first_occupant/tools.py` + `first_occupant/agent.py`). Retains the exact 3-tool architecture (`run_check`, `convert_units`, `ask_clarification`) and stays under 700 LOC.

## 1. Observation
Experiment 1 (`runs/exp1/DECISION.md`) showed that prompt-only engineering cannot enforce reliability or the core architectural thesis ("code does all measuring and arithmetic"):
1. **Arithmetic still lived in model weights (`cu=False`):** `T2` and `EC2` relied on pasting conversion constants into the prompt rather than calling code.
2. **Tool-call coercion regression (`T5`, `T7`, `REG-X4`):** Forbidding `ask_clarification` without providing a structured refusal channel caused Qwen to emit dummy `run_check(nominal_sf >= 0)` calls certifying 58/58 rooms.
3. **Missing schema guard (`REG-R8`):** Invented `ceiling_height_ft` was evaluated as `None` across 58 rooms (`fail_count=0`) instead of returning an explicit error in `run_check`.

## 2. Hypothesis
Making three targeted harness changes:
1. Register the deterministic **`convert_units(value, from_unit, to_unit)`** tool in `TOOL_SCHEMAS`, remove hardcoded numeric conversion factors from `SYSTEM_PROMPT`, and require the model to call `convert_units` whenever units differ from `ft` / `ft2`.
2. Add strict recursive spec validation (`_validate_spec`) inside `first_occupant/tools.py:run_check()` so any unknown metric or invalid operator returns an error (`status="cannot_check"`, 0 rooms evaluated).
3. Add a `kind: "clarification" | "cannot_check"` discriminator on `ask_clarification` (preserving the exact 3-tool surface) so out-of-schema requests and unsupported aggregations terminate cleanly as `status="cannot_check"` with 0 `run_check` calls.

Will achieve:
- **Core T1–T8:** `8 / 8 PASS` (`T2` passes in `< 10 s` with `used_convert_units_tool=True` and exact `118.403`; `T5` and `T7` fix the dummy-check regression cleanly).
- **Extra Credit EC1–EC2:** `2 / 2 PASS` (`EC2` calls `convert_units` for both `305 cm` and `8.5 m²`).
- **Nov 9 Regressions:** `13 / 13 PASS` (`REG-R8` and `REG-X4` fixed; 0 regressions on `R1–R7`, `X1–X3`, `X5`).
- **D3 Evidence Gate:** `PASS` (0 unmeasured comments), core LOC `< 700`.
