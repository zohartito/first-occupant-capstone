# D6 Deep Run Investigation — T2 ("Bedrooms must have at least 11 m2 of clear floor area.")

**Evidence file:** [`t2_investigation.json`](t2_investigation.json) · **Baseline trace:** [`../baseline/trace.jsonl`](../baseline/trace.jsonl) · **Nov 9 source:** `../../feasibility-2026-11-09/test-B/results_1794289292.json` (`X2`).

## 1. Historical Failure (Nov 9, 2026)
On Nov 9 (`test-B/extra.py`, `X2`), Mac `mlx-community/Qwen3.8-27B-4bit` received the exact rule:
> `"Bedrooms must have at least 11 m2 of clear floor area."`

With `prompt_tokens=399`, `completion_tokens=50`, `enable_thinking=False`, it returned after **73.0 s**:
```json
{"cannot_check": "The provided fields are in square feet (sq ft), but the rule specifies a threshold in square meters (m2). Without a defined conversion factor or a metric in square meters, the check cannot be accurately constructed."}
```

## 2. Reproduction & Ablation on Today's Local Stack (Dec 6, 2026)
We replayed the **verbatim Nov 9 prompt** and compared it against our **Slice B tool-using baseline (`capstone-baseline`, `b9d51c42`)** across 4 local models on Mac (`127.0.0.1:8080`) and PC (`desktop-zt:11434`):

| Probe | Model & Host | Mode | Latency | Prompt / Comp Tokens | Raw Outcome | T2 Verdict |
|---|---|---|---|---|---|---|
| **Nov 9 X2 (historical)** | Mac `Qwen3.8-27B-4bit` | Nov 9 JSON, no-think | **73.0 s** | 399 / 50 | `{"cannot_check": "...fields are in sq ft, rule specifies m2..."}` | **FAIL** (wrongful refusal) |
| **Probe A (Nov 9 replay)** | Mac `Qwen3.8-27B-4bit` | Nov 9 JSON, no-think | 3.36 s | 399 / 33 | `{"applies_to":"bedroom","metric":"clear_sf","op":">=","value":118.34}` | **FAIL** (wrong math `118.34`, unstated factor) |
| **Probe B (Nov 9 + think, cap 1800)** | Mac `Qwen3.8-27B-4bit` | Nov 9 JSON, thinking ON | **70.88 s** | 431 / 1800 | `content: null` (`finish_reason: length`); 5,718 chars of reasoning | **FAIL** (timeout/truncation at 70.9 s) |
| **Probe B2 (Nov 9 + think, cap 3500)** | Mac `Qwen3.8-27B-4bit` | Nov 9 JSON, thinking ON | **98.08 s** | 431 / 2559 | `{"applies_to":"bedroom","metric":"clear_sf","op":">=","value":118.40301458380694}` | **FAIL** (unstated factor; 98 s latency) |
| **Probe C (Slice B Baseline)** | Mac `Qwen3.8-27B-4bit` | Tool calling (`run_check`, no `convert_units`) | 5.92 s | 897 / 148 | `run_check(clear_sf >= 118.35)` with note `"1 m2 = 10.7639 sq ft, so 11 m2 = 118.35 sq ft"` | **FAIL** (`118.35` outside `[118.353, 118.453]`) |
| **Probe D1 (Nov 9 replay)** | PC `Qwen3.8-27B-GGUF:Q8_0` | Nov 9 JSON, no-think | **78.49 s** *(incl. cold load)* | 399 / 67 | `{"needs_clarification": "...fields in sq ft, rule specifies m2..."}` | **FAIL** (refused to compile check) |
| **Probe D2 (Nov 9 + think)** | PC `Qwen3.8-27B-GGUF:Q8_0` | Nov 9 JSON, thinking ON | **70.62 s** | 431 / 1595 | `{"applies_to":"bedroom","metric":"clear_sf","op":">=","value":118.403}` | **FAIL** (unstated factor; 70.6 s latency) |
| **Probe D3 (Nov 9 replay)** | PC `gemma4:12b-it-qat` | Nov 9 JSON, no-think | 22.89 s *(incl. load)* | 413 / 34 | `{"cannot_check": "The input data is in square feet (sq ft), but the rule specifies square meters (m2)."}` | **FAIL** (exact Nov 9 `cannot_check` reproduced) |
| **Probe D4 (Nov 9 replay)** | PC `gpt-oss:20b` | Nov 9 JSON, default | 37.14 s *(incl. load)* | 441 / 269 | `{"applies_to":"bedroom","metric":"clear_sf","op":">=","value":118.4}` | **FAIL** (unstated factor; rounded `118.4`) |

## 3. Annotated Execution Traces

### Trace 1 — Slice B Baseline (`runs/baseline/trace.jsonl`, `T2` on `v29`, `b9d51c42`)
1. **Prompt supplied (`897` prompt tokens, `871` cached):** Lists `clear_sf: floor area inside the finished wall faces (sq ft)`, includes `"Do not invent fields or thresholds"`, provides tools `[run_check, ask_clarification]` (no `convert_units` tool). Notice `run_check` has an optional `conversion_note` parameter.
2. **Raw model tool call (`5.917 s`, `148` completion tokens, `reasoning: null`):**
   ```json
   {
     "name": "run_check",
     "arguments": {
       "spec": {"applies_to": "bedroom", "metric": "clear_sf", "op": ">=", "value": 118.35},
       "assumptions": ["1 m2 = 10.7639 sq ft, so 11 m2 = 118.35 sq ft"],
       "conversion_note": "Converted 11 m2 to 118.35 sq ft (1 m2 = 10.7639 sq ft)."
     }
   }
   ```
3. **Deterministic tool execution (`run_check`):** Executed `clear_sf >= 118.35` over 58 bedrooms (`48 pass`, `10 fail`).
4. **Evidence gate (`D3`):** `PASS` (`10/10` findings joined to `tool_call_id`, `0` dropped).
5. **Eval scorer verdict:** **FAIL** — `118.35` is outside the exact tolerance window `[118.3530, 118.4530]` (`11 * 10.7639104 = 118.4030 ft²`, error = `-0.0530 ft²`). The model literally retrieved the right conversion factor (`10.7639`) and then multiplied `11 × 10.7639` incorrectly in its head!
   - *(Corroborated on `EC2` in the same baseline run: without a conversion tool, the same model converted `305 cm` to `1.000656168 ft` — off by **10×** from `10.0066 ft`!)*

### Trace 2 — Internal Reasoning Excerpt (`Probe B`, `enable_thinking=True`, `70.882 s`)
Inspecting the 5,718-character reasoning trace on the verbatim Nov 9 prompt proves **where the refusal originates**:
> *"The instruction: Do not invent fields or thresholds. But can we convert m2 to sq ft? ... 11 m2 = 118.34 sq ft approx. Is that inventing threshold? ... But maybe they expect if rule in m2 and field in sf, cannot_check because fields are in sq ft? ... Yet if exact conversion factor? 1 m2 = 10.7639 sq ft, 11 = 118.399? Let's calculate: 1 m = 3.280839895 ft, square = 10.7639104167. 11*10.7639104167 = 118.4030145837. Wait 10.7639*11 = 118.403. I earlier said 118.34. Need exact. ... 118.403 < 118.40301458 by 0.00001458... Use 118.4031 to be safe..."*

## 4. Root-Cause Diagnosis (Not "It Hallucinated")
Three distinct system layers interact to cause the failure:
1. **Prompt layer (policy contradiction):** The prompt specifies field units in `(sq ft)` and commands `"Do not invent fields or thresholds"` without stating whether standard unit conversion is permitted. Conservative models (`Nov 9 Qwen`, `Gemma 4`, `PC Qwen Q8_0`) read unit conversion as violating `"Do not invent thresholds"` and refuse (`cannot_check` / `needs_clarification`).
2. **Harness / tool layer (missing arithmetic tool):** Even when the model attempts conversion (triggered in our baseline by `conversion_note` in `run_check`'s schema), **there is no `convert_units` tool**, so the 27B LLM performs mental floating-point multiplication — producing `118.34` (Probe A), `118.35` (Baseline T2), and `1.0007 ft` for `305 cm` (Baseline EC2).
3. **Loop / compute budget layer (latency trap):** Enabling chain-of-thought (`enable_thinking=True`) lets Qwen self-correct `118.34 → 118.403`, but burns **1,595–2,559 tokens (70.6–98.1 s)** debating prompt legality and 6th-decimal rounding — and truncates at `max_tokens=1800` with `content: null`.

## 5. Experiment Plan Driven Directly by This Diagnosis
- **Experiment 1 (Prompt rule only — `capstone-exp1`):** Clarify the prompt policy (permit standard unit conversions with explicit conversion factors, separate `cannot_check` vs `ask_clarification` strictly, flag prompt injections, and detect contradictions) **without** adding `convert_units`. *Hypothesis:* Refusals on `T5/T7/EC1` and injection-flagging on `T8` will improve, **but mental arithmetic on `T2` (`11 m²`) and `EC2` (`305 cm`, `8.5 m²`) will remain fragile across local models because the LLM still does arithmetic.**
- **Experiment 2 (Harness tool `convert_units` + unknown-metric validator — `capstone-exp2`):** Register the deterministic `convert_units` tool in the agent loop (completing the 3-tool architecture: `run_check`, `convert_units`, `ask_clarification`) and enforce strict unknown-metric rejection in `run_check` (fixing the `REG-R8` silent-pass bug exposed at baseline). *Hypothesis:* `T2` passes with exact `118.403` in `< 10 s`, `EC2` eliminates the 10× error, `REG-R8` rejects invented fields cleanly, and zero regressions occur across all 13 Nov 9 rules.
