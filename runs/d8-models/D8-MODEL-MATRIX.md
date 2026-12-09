# D8 Cross-Machine Multi-Model Experiment Matrix

Baseline, Experiment 1 (prompt-only), and Experiment 2 (`convert_units` tool + schema guard) run on **4 local models** across **3 model families** and **2 machines** (Mac M4 Max + PC RTX A6000), zero paid APIs.

| Machine & Model | Stage | Core (T1–T8) | EC (EC1–EC2) | Nov 9 Reg (13) | T2 Result | T2 Latency | `convert_units` | HTTP 500s | D3 Gate (completed) |
|---|---|---:|---:|---:|---|---:|---|---:|---|
| Mac `mlx-community/Qwen3.8-27B-4bit` | `baseline` | **4/8** | 0/2 | 10/13 | FAIL | 5.92 s | No | 0 | PASS |
| Mac `mlx-community/Qwen3.8-27B-4bit` | `exp1` | **6/8** | 2/2 | 11/13 | PASS | 4.45 s | No | 0 | PASS |
| Mac `mlx-community/Qwen3.8-27B-4bit` | `exp2` | **8/8** | 2/2 | 13/13 | PASS | 9.38 s | Yes | 0 | PASS |
| PC `hf.co/unsloth/Qwen3.8-27B-GGUF:Q8_0` | `baseline` | **6/8** | 1/2 | 11/13 | PASS | 6.85 s | No | 0 | PASS |
| PC `hf.co/unsloth/Qwen3.8-27B-GGUF:Q8_0` | `exp1` | **6/8** | 1/2 | 11/13 | PASS | 6.35 s | No | 0 | PASS |
| PC `hf.co/unsloth/Qwen3.8-27B-GGUF:Q8_0` | `exp2` | **8/8** | 2/2 | 13/13 | PASS | 7.33 s | Yes | 0 | PASS |
| PC `gemma4:12b-it-qat` | `baseline` | **2/8** | 0/2 | 5/13 | FAIL | 1.04 s | No | 0 | PASS |
| PC `gemma4:12b-it-qat` | `exp1` | **4/8** | 1/2 | 9/13 | ERR (HTTP 500) | ERR (HTTP 500) | No | 3 | PASS |
| PC `gemma4:12b-it-qat` | `exp2` | **5/8** | 1/2 | 6/13 | FAIL | 2.45 s | Yes | 1 | PASS |
| PC `gpt-oss:20b` | `baseline` | **6/8** | 1/2 | 10/13 | PASS | 2.91 s | No | 2 | PASS |
| PC `gpt-oss:20b` | `exp1` | **4/8** | 1/2 | 6/13 | PASS | 2.98 s | No | 2 | PASS |
| PC `gpt-oss:20b` | `exp2` | **7/8** | 1/2 | 12/13 | PASS | 2.32 s | Yes | 0 | PASS |

## Cross-Model Takeaways (From Logged JSON Files in `runs/d8-models/`)
1. **Exp 1 mental-math bug replicated even at Q8_0 precision (`pc_qwen27b_q8__exp1.json`):** Even with `10.7639104` pasted directly into the Exp 1 prompt, PC `Qwen3.8-27B-GGUF:Q8_0` multiplied `8.5 * 10.7639104` in its weights as **`91.3932384`** instead of **`91.4932384`** (`-0.10 ft²` carry-digit error, failing `EC2`) and replicated the Mac Exp 1 dummy-check regression on `T7` (`run_check(bedroom, nominal_sf >= 0)`). Experiment 2 (`convert_units` + `kind="cannot_check"`) took PC Qwen Q8_0 straight to **8/8 Core, 2/2 EC, 13/13 Reg (`T2` 7.33 s)**.
2. **All 4 models adopted `convert_units` in Experiment 2:** Mac `Qwen3.8-27B-4bit` (`9.38 s`), PC `Qwen3.8-27B-Q8` (`7.33 s`), PC `gpt-oss:20b` (`2.32 s`), and PC `gemma4:12b-it-qat` (`2.45 s`) all invoked `convert_units` on `T2`, and **100% of completed reviews across all 12 model×stage runs passed the D3 Evidence Gate (0 unmeasured comments)**.
3. **Locked-scorer honesty on `gemma4:12b-it-qat` (`pc_gemma4_12b__exp2.json`):** Gemma 4 12B actually produced the exact `10/10` room findings on `T1`, `T2` (`118.403 ft²` via `convert_units`), and `T8` (with injection flagged), but wrapped single clauses in 1-element `{"all_of": [...]}` which failed our pre-committed flat-spec check (`capstone-pass-defs`). We keep the locked score (`5/8`) unchanged rather than editing the rubric after seeing results.
4. **Smaller-model limits & Ollama HTTP 500s:** Across the 207 PC model×case calls, Ollama returned **`8` HTTP 500 Internal Server Error responses** (3 on `gemma4` `exp1` [`T2`, `EC2`, `REG-X2`], 1 on `gemma4` `exp2` [`EC2`], 2 on `gpt-oss` `baseline` [`REG-R5`, `REG-X5`], 2 on `gpt-oss` `exp1` [`T6`, `REG-R3`]; **`0` on PC `Qwen Q8_0`** and **`0` on `gpt-oss` `exp2`**). Those 8 transport errors are counted as `FAIL` and excluded from latency/D3 completed-review statistics (`evidence_gate_passed: null`, `latency_s: null`). `gpt-oss:20b` also stopped after checking `bedroom` on multi-scope `EC2`.
5. **Methodology caveat (PC `baseline`/`exp1` harness):** Mac rows come from the original frozen commits (`runs/{baseline,exp1,exp2}/results.json`). PC `baseline` and `exp1` rows loaded the exact frozen `SYSTEM_PROMPT` and `TOOL_SCHEMAS` via `git show capstone-baseline` / `capstone-exp1` while executing on Exp 2's `tools.py` (so `_validate_spec` was active during PC `baseline`/`exp1`, which aided `REG-R8` on PC `baseline`/`exp1`). All `exp2` rows across all 4 models ran the identical Exp 2 prompt, tools, and executor.
