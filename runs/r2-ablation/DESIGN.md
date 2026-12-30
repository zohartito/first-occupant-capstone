# R1 Ablation Design (Pre-Run Specification for Codex Audit #1)

## Goal
Separate the three changes that were bundled into Experiment 2 on Dec 6 (`capstone-exp2`) so every one of the 23 locked test cases (8 Core + 2 Extra Credit + 13 Nov 9 Regressions) is attributed to the smallest subset of changes that makes it pass (backed by 3/3 repeats on Mac `mlx-community/Qwen3.8-27B-4bit`, `temperature=0`), or flagged as unstable with its pass rate.

## Starting State (`000`)
Exact Experiment 1 (`capstone-exp1`) prompt, tool schema (`run_check`, `ask_clarification` without `kind`), and executor (`run_check(..., validate=False)` without `_validate_spec` or the all-`None` error).

## Three Orthogonal Switches
1. **`convert_units` (`CU`)**:
   - Registers the `convert_units(value, from_unit, to_unit)` tool schema and handler.
   - Replaces **only** Rule 2 in `SYSTEM_PROMPT` (mental-math conversion with hardcoded factors → mandatory `convert_units` tool call first).
2. **`validator` (`Val`)**:
   - Pure code switch (`validate=True` in `first_occupant/tools.py:run_check`): enables `_validate_spec` (rejecting unknown metrics, invalid operators, bad threshold types) and the all-`None` target error.
   - Zero prompt or tool-schema change.
3. **`cannot_check` (`CC`)**:
   - Adds `kind: enum["clarification", "cannot_check"]` to `ask_clarification` schema and routes `kind="cannot_check"` to `status="cannot_check"` in `agent.py`.
   - Replaces **only** Rules 3–5 channel wording (`ask_clarification` → `ask_clarification(kind="clarification")` and bare-JSON `{"cannot_check": ...}` → `ask_clarification(kind="cannot_check", ...)`).

## Experimental Matrix
- All $2^3 = 8$ combinations: `000`, `100`, `010`, `001`, `110`, `101`, `011`, `111`.
- 3 full repeats per combination (24 runs × 23 cases, exact same locked `evals/pass_definitions.json` scorer).
- Note on `T6`: `run_t6_state_and_diff` forwards the active `review_kwargs` (`system_prompt`, `tools`, `validate`, `allow_cannot_check_tool`) to every `review_rule` call.
- Secondary observability metric: for uncheckable cases (`T5`, `T7`, `REG-R8`, `REG-X4`), record both strict locked pass (`run_check_calls == 0`) AND whether `validator` prevented a silent false certification (`status == "checked"` with 0 findings), so the safety-net role of `_validate_spec` is visible even when `run_check_calls == 1` fails the strict pass definition.
- Note on `111` vs Dec 6 `capstone-exp2`: `111` preserves Exp 1's field descriptions and Rule 1 wording to avoid prompt-compression confounds across the 8 cells (so only the 3 isolated switches vary). Any difference between `111` and Dec 6 `capstone-exp2` (which also compressed prompt phrasing) will be explicitly noted in `ABLATION.md`.
