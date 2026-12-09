# Bonus Cross-Model Comparison · Smarter Model (`Qwen4-35B-A3B:q8`) vs. Better Harness (`Qwen3.8-27B-4bit`)

- **Date:** 2026-12-07T21:34:49-0800 · **Hardware:** MacBook Pro M4 Max (`64 GB` unified RAM, zero paid APIs)
- **New Model Tested:** `jetelain/Qwen4-35B-A3B:q8` (`Unsloth Dynamic v3.1 UD-Q8_K_XL`, `~40.5 GB` core + `21.8 GB` SSD-mapped Engram via Mac Ollama `v0.40.21`; cold load `27.94 s`)
- **Scope & Comparison Caveat (Codex Audit #3 B2 / M3):** R1 ablation and R2 Batch 1/2/3 stay on `mlx-community/Qwen3.8-27B-4bit` for primary continuity with Dec 6. This bonus run is a **descriptive cross-model comparison** on the reused benchmark sets — not a second frozen-code holdout and not a single-variable model-only ablation — because `evals/run_qwen4_bonus.py` pairs the tagged frozen Batch-1 prompt with the **current** `tools.py` validator/data loader and switches serving stack from MLX (`llama-swap :8080`) to Ollama (`:11434`).

## Side-by-Side Comparison (Mac Local Models — Descriptive)

| Benchmark | `Qwen3.8-27B-4bit` (Primary, `:8080` MLX) | `Qwen4-35B-A3B:q8` (Bonus, `:11434` Ollama Q8) | Takeaway |
|---|---|---|---|
| **Round-1 Suite (23 cases, post-fix harness)** | **23/23 (100%)** (`T2` `8.27s`, `cu=Yes`) | **22/23** (Core 8/8, EC 1/2, Reg 13/13; `T2` `4.133s`, `cu=True`) | Failed IDs: `['EC1']` (intercepted by `_check_all_of_satisfiable`) |
| **Held-Out Batch 1 (30 cases, frozen R1 prompt + current validator)** | **26/30 (86.7%)** (failed `H06, H17, H26, H27`) | **27/30 (90.0%)** (failed `H06, H23, H26`) | Descriptive reuse: still failed `H06`/`H26` hidden fields |
| **Held-Out Batch 2 (10 diagnostic cases, post-fix harness)** | **9/10 (90.0%)** (failed `B04`) | **8/10 (80.0%)** (failed `B04, B06`) | Polarity flips persisted on `B04` and `B06` |
| **D3 Evidence Gate (0 unmeasured)** | **100% PASS** | **100% PASS** | Deterministic code boundary held across both model families |

## Key Engineering Takeaways (Observed Patterns, Not Causal Proof of Unimplemented APIs)
1. **Case-specific speed & local viability:** On `T2`, `Qwen4-35B-A3B:q8` (`~3B` active params on Ollama) ran in **`4.133 s`** vs `Qwen3.8-27B-4bit`'s **`8.274 s`** on MLX (case-specific comparison across two serving stacks; all `63` bonus cases finished in `8.6 min` inside `64 GB` Mac unified RAM alongside Rhino 9).
2. **A stronger model did not overcome hidden schema fields:** On the reused Batch 1 prompt (`30` cases), `Qwen4-35B-A3B:q8` passed `H17` and `H27` (`27/30 = 90.0%`), yet **still failed `H06` and `H26`** because `d_trash_sf`/`d_mail_sf` were absent from the frozen prompt.
3. **Polarity traps (`B04`, `B06`) persisted across both models:** `Qwen4-35B-A3B:q8` also emitted the *violation* predicate instead of the *passing* predicate on `B04` (`clear_sf < 129`) and `B06` (`all_of([nominal_sf > 146.2, clear_sf < 144.2])`), scoring `8/10` on Batch 2 vs `Qwen3.8-27B-4bit`'s `9/10`. Because neither arm implements an explicit `"mode": "pass_if" | "flag_if"` parameter, these failures do not prove that API wins — rather, they **motivate testing** an explicit polarity switch in `tools.py` in a future iteration.
4. **Defense-in-depth validator caught `EC1`:** On `EC1` (`>= 120` AND `<= 110`), `Qwen4-35B-A3B:q8` attempted `run_check` with contradictory bounds, and our deterministic `_check_all_of_satisfiable` validator in `tools.py` intercepted it (`status="cannot_check"`, `0` false findings, D3 `PASS`).

*(Editorial note: the Takeaways section above was hand-authored on top of `evals/run_qwen4_bonus.py`'s generated numeric receipt `qwen4_bonus_summary.json`.)*

## Reproducibility
```bash
PYTHONDONTWRITEBYTECODE=1 python3 evals/run_qwen4_bonus.py
```
