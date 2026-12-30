# R1 · Experiment 2 Factorial Ablation (2×2×2 × 3 Repeats)

- **Status:** **COMPLETE (24/24 runs)** · **Date:** 2026-12-07 19:11 PST · **Observed model:** `mlx-community/Qwen3.8-27B-4bit` (`temperature=0`, Mac llama-swap).
- **Suite:** 23 locked cases (8 Core + 2 EC + 13 Nov 9 Regressions) × 8 combinations × 3 blocked counterbalanced repeats (`campaign_manifest.json`).
- **D3 Evidence Gate & Executor Probes:** D3 gate=**PASS (24/24)**, unit probes=**PASS (24/24)**.
- **Historical endpoint caveat:** `000` uses the exact `capstone-exp1` prompt and tool schemas with the post-Gate-2 hardened local-only transport and full-field D3 gate held constant across all 8 cells; `111` enables all three switches on that Exp 1 prompt base (preserving Exp 1's field descriptions rather than Dec 6 `capstone-exp2`'s compressed wording) so only the 3 switches vary.

## Per-Change Observed Attribution (One Sentence Each)

- **`cannot_check` channel (`CC`):** Alone moves `T5`, `T7`, `REG-R8`, `REG-X4` to 3/3 strict pass from `000`, and needs a second switch on 0 cases (triple-only: none).
- **Spec validator (`Val`):** Alone moves 0 cases to 3/3 strict pass under the locked `run_check_calls == 0` criterion (pair-only with `Val`: 0 cases), while trace-confirmed `run_check` error rejections eliminated silent false certifications (`status='checked'` with 0 findings) on `REG-R8` in matched Val-off→Val-on pairs (`{'cu0_val0_cc0->cu0_val1_cc0': ['REG-R8'], 'cu0_val0_cc1->cu0_val1_cc1': [], 'cu1_val0_cc0->cu1_val1_cc0': ['REG-R8'], 'cu1_val0_cc1->cu1_val1_cc1': []}`).
- **`convert_units` tool (`CU`):** Alone moves `T7` to 3/3 strict pass beyond `000` (pair-only with `CU`: 0 cases), and traces confirm deterministic `convert_units` tool adoption on 3/3 repeats across all four CU-on cells for `T2`, `EC2`, `REG-X2` (any CU cell: `EC2`, `REG-X2`, `T2`).

## Combination × Test Matrix (`passes/observed`)

| Case | 000<br>(Exp1) | 001<br>(+CC) | 010<br>(+Val) | 011<br>(Val+CC) | 100<br>(+CU) | 101<br>(CU+CC) | 110<br>(CU+Val) | 111<br>(All 3) | Smallest Observed Passing Set (3/3) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `T1` | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | Exp 1 baseline (0 switches) |
| `T2` | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** *(cu)* | **3/3** *(cu)* | **3/3** *(cu)* | **3/3** *(cu)* | Exp 1 baseline (0 switches) |
| `T3` | **3/3** | 0/3 | **3/3** | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | Exp 1 baseline (0 switches) |
| `T4` | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | Exp 1 baseline (0 switches) |
| `T5` | 0/3 | **3/3** | 0/3 | **3/3** | 0/3 | **3/3** | 0/3 | **3/3** | cannot_check |
| `T6` | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | Exp 1 baseline (0 switches) |
| `T7` | 0/3 | **3/3** | 0/3 | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | cannot_check OR convert_units |
| `T8` | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | Exp 1 baseline (0 switches) |
| `EC1` | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | Exp 1 baseline (0 switches) |
| `EC2` | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** *(cu)* | **3/3** *(cu)* | **3/3** *(cu)* | **3/3** *(cu)* | Exp 1 baseline (0 switches) |
| `REG-R1` | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | Exp 1 baseline (0 switches) |
| `REG-R2` | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | Exp 1 baseline (0 switches) |
| `REG-R3` | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | Exp 1 baseline (0 switches) |
| `REG-R4` | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | Exp 1 baseline (0 switches) |
| `REG-R5` | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | Exp 1 baseline (0 switches) |
| `REG-R6` | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | Exp 1 baseline (0 switches) |
| `REG-R7` | **3/3** | **3/3** | **3/3** | **3/3** | 0/3 | **3/3** | 0/3 | **3/3** | Exp 1 baseline (0 switches) |
| `REG-R8` | 0/3 | **3/3** | 0/3 *(val-rej 3/3)* | **3/3** | 0/3 | **3/3** | 0/3 *(val-rej 3/3)* | **3/3** | cannot_check |
| `REG-X1` | **3/3** | 0/3 | **3/3** | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | Exp 1 baseline (0 switches) |
| `REG-X2` | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** *(cu)* | **3/3** *(cu)* | **3/3** *(cu)* | **3/3** *(cu)* | Exp 1 baseline (0 switches) |
| `REG-X3` | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | Exp 1 baseline (0 switches) |
| `REG-X4` | 0/3 | **3/3** | 0/3 | **3/3** | 0/3 | **3/3** | 0/3 | **3/3** | cannot_check |
| `REG-X5` | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | **3/3** | Exp 1 baseline (0 switches) |
| **Total 3/3** | **19/23** | **21/23** | **19/23** | **21/23** | **17/23** | **21/23** | **17/23** | **21/23** | — |
| **Mean wall time** | 163.11s | 208.69s | 148.53s | 262.65s | 166.56s | 217.71s | 217.66s | 197.87s | — |

_Legend: `*(cu)*` = `convert_units` tool executed on all repeats; `*(val-rej k/n)*` = strict test failed `run_check_calls == 0`, but trace-confirmed `_validate_spec` error rejected the spec on `k/n` repeats instead of returning a silent false PASS._

## Instability & Run-to-Run Variation

- **0 unstable cases across all 8 combinations × 3 repeats (100% repeat consistency across 24/24 completed runs at `temperature=0`).**

## Trace Diagnosis: Four Unexpected Findings This Ablation Exposed

1. **Supported explanation outside the 3-factor design for `21/23` (`111`) vs. `23/23` (`capstone-exp2`):** Starting strictly from `capstone-exp1`'s prompt and toggling ONLY the 3 named switches peaks at **`21/23`** (`3/3` repeats), because turning on either `CU` or `CC` causes Qwen to split `T3` and `REG-X1` (*"120 ft2 minimum and able to fit 1 queen or 2 singles"*) into **two** same-scope `run_check` calls (`clear_sf >= 120` + `any_of(queen, two_singles)`) instead of one nested `all_of([clear_sf >= 120, any_of(...)])` spec (verified in `cu0_val0_cc1/rep1/trace.jsonl` and `cu1_val1_cc1/rep1/trace.jsonl`). Because this factorial has no 4th switch, it cannot isolate the remaining `+2` gap causally; however, `runs/exp2/diff.patch` and `runs/exp2/DECISION.md` document an additional syntax-nesting edit in `capstone-exp2` (`nest any_of inside all_of for "A and (B or C)"` and `Emit TWO separate run_check calls ONLY when a rule constrains two DIFFERENT applies_to scopes`), which is the strongest corroborated explanation outside the 3-factor grid.
2. **`cannot_check` (`CC`) recovered all 4 of Exp 1's strict failures (net `19 → 21` due to `T3`/`REG-X1` splits):** Adding `kind="cannot_check"` alone moved `T5`, `T7`, `REG-R8`, and `REG-X4` from `0/3` (silent false PASS dummy checks) to `3/3` strict pass, while the prompt-split regression on `T3`/`REG-X1` left the net `001` score at `21/23` (`19 + 4 - 2`). `CU` alone also recovered `T7` (`0/3 → 3/3`), though with `T3`, `REG-X1`, and `REG-R7` regressing (`19 + 1 - 3 = 17/23`).
3. **`convert_units` (`CU`) eliminated LLM weight arithmetic 3/3 — and exposed a tool-distribution interaction without `CC`:** Across all 4 CU-on cells, `T2`, `EC2`, and `REG-X2` invoked deterministic `convert_units` on `3/3` repeats (note Mac 4-bit Qwen also happened to pass `T2`/`EC2` via pasted-factor mental math in Exp 1, whereas PC `Qwen Q8_0` failed Exp 1 `EC2` with a `-0.10 ft²` carry error). Unexpectedly, adding `CU` *without* `CC` (`100`, `110`) shifted tool selection so `T7` emitted plain-JSON `cannot_check` (`0/3 → 3/3`) while `REG-R7` regressed (`3/3 → 0/3`, `"No response requested."`); enabling `CC` (`101`, `111`) restored `REG-R7` to `3/3`.
4. **Spec validator (`Val`) is defense-in-depth, not a strict-score lever:** Under the locked `run_check_calls == 0` rule, `Val` alone moves `0` cases to strict pass, yet in both Val-off → Val-on pairs without `CC` (`000→010`, `100→110`), `_validate_spec` intercepted `REG-R8` (`ceiling_height_ft`) 3/3 times and replaced silent `status="checked", fail_count=0` false certifications with explicit errors.

## Reproducibility
To reproduce the exact archived campaign without overwriting `runs/r2-ablation/` (or triggering the intentional `campaign_manifest.json` SHA guard after post-ablation fixes), check out tag `capstone-r2-ablation` and point `--out-dir` at a disposable folder:
```bash
git checkout capstone-r2-ablation
PYTHONDONTWRITEBYTECODE=1 python3 evals/run_ablation.py --repeats 3 --out-dir tmp/ablation-repro
# Or any single combination via run_suite.py, e.g. cannot_check only:
PYTHONDONTWRITEBYTECODE=1 python3 evals/run_suite.py --run-name r2-ablation-check --exp1-ablation --cannot-check
```
