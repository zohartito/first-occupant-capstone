# R7 · Automated Local-Model Judge Panel (Calibration First, Then `v55` Verdicts)

> **Honesty disclosure:** Every verdict below is from an **automated local-model judge panel**, **NOT** human users. Model judges have measurable biases (sycophancy, unit-conversion blindness, false alarms); per TAC 376 course guidance, we calibrated every judge on 12 planted errors + 8 verified-true controls **before** inspecting its verdicts on real `v55` comments. The intended human user is Zohar (the building's architect and product builder); **`0` human marks have been recorded so far** in `store/marks.json` (builder verdicts on `V55-FINDINGS.md` are **pending**).

- **Date:** 2026-12-07 22:17 PST · **Active local judges:** `3` distinct local models (zero paid APIs) · **Wall time:** `2029.8 s`.

## 1. Judge Calibration Results (12 Planted Known Errors + 8 Verified-True Controls)

| Automated Judge | Model (Host) | Catch Rate (12 Planted) | Wrong # (3) | Wrong Room (3) | Wrong Unit (3) | Wrong Rule (3) | False-Alarm Rate (8 True) | Errors |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `mac-qwen4-35b-a3b-q8` | `jetelain/Qwen4-35B-A3B:q8` (MacBook M4 Max (64 GB, Ollama Q8)) | **12/12 (100.0%)** | 3/3 | 3/3 | 3/3 | 3/3 | **0/8 (0.0%)** | 0 |
| `mac-inkling-2-mini` | `inkling-2-mini` (MacBook M4 Max (64 GB, Ollama)) | **12/12 (100.0%)** | 3/3 | 3/3 | 3/3 | 3/3 | **0/8 (0.0%)** | 0 |
| `pc-gemma4-31b-q8` | `gemma4:31b-it-q8_0` (PC (RTX A6000 48 GB, Ollama Q8)) | **12/12 (100.0%)** | 3/3 | 3/3 | 3/3 | 3/3 | **0/8 (0.0%)** | 0 |

## 2. Automated Panel Verdicts on Real `v55` Brief Comments (`runs/r2-v55/v55_brief_run.json`)

| `v55` Comment | Kind | `mac-qwen4-35b-a3b-q8` | `mac-inkling-2-mini` | `pc-gemma4-31b-q8` | Panel Consensus |
|---|---|---|---|---|---|
| `V55-S011-PASS` (`PASS`) | clean_pass | `correct` | `correct` | `correct` | **correct** (3/3) |
| `V55-S036-FAIL` (`building:total_units`) | flagged_finding | `misleading` | `misleading` | `incorrect` | **misleading** (2/3) |
| `V55-S060-FAIL` (`building:amenity_min_sf`) | flagged_finding | `correct` | `parse_error` | `correct` | **correct** (2/3) |
| `V55-S064-FAIL` (`building:min_trash_sf`) | flagged_finding | `correct` | `correct` | `correct` | **correct** (3/3) |
| `V55-S065-PASS` (`PASS`) | clean_pass | `correct` | `correct` | `correct` | **correct** (3/3) |
| `V55-S066-PASS` (`PASS`) | clean_pass | `correct` | `correct` | `correct` | **correct** (3/3) |
| `V55-S088-PASS` (`PASS`) | clean_pass | `correct` | `correct` | `correct` | **correct** (3/3) |
| `V55-S089-FAIL` (`building:max_height_ft`) | flagged_finding | `correct` | `correct` | `correct` | **correct** (3/3) |
| `V55-S092-PASS` (`PASS`) | clean_pass | `correct` | `correct` | `correct` | **correct** (3/3) |
| `V55-S094-PASS` (`PASS`) | clean_pass | `correct` | `correct` | `correct` | **correct** (3/3) |
| `V55-S095-PASS` (`PASS`) | clean_pass | `correct` | `correct` | `correct` | **correct** (3/3) |

## 3. Detailed Automated Reasons on the 4 Flagged `v55` Findings (`F1`–`F4`)

### `V55-S036-FAIL` — `building:total_units`: _building:total_units failed: total_units=46 units (req == 40); education_sf=5325.2 ft2 (req == 5000)_
- **`mac-qwen4-35b-a3b-q8`** → **`misleading`**: The raw data shows total_units=46 and education_sf=5325.2, but the brief_context explicitly states that replacing 6 demolished units on Parcel D yields 40+6=46 units, meaning the replacement clause makes the exact-equality requirement of 40 inapplicable to the actual design target.
- **`mac-inkling-2-mini`** → **`misleading`**: Raw data shows total_units=46 and education_sf=5325.2; the 46 units matches the disclosed S033 Parcel D replacement clause (40 added + 6 demolished = 46), so the comment wrongly enforces req==40 and ignores that exception.
- **`pc-gemma4-31b-q8`** → **`incorrect`**: The brief_context explicitly states that 46 units are required (40 + 6 replacement units), making the total_units=46 correct, not a failure.

### `V55-S060-FAIL` — `building:amenity_min_sf`: _building:amenity_min_sf failed: amenity_min_sf=456.0 ft2 (req >= 600)_
- **`mac-qwen4-35b-a3b-q8`** → **`correct`**: The raw data confirms amenity_min_sf=456.0 ft2 (the D open-air room), which falls below the 600 ft2 minimum floor established by the disclosed assumption interpreting 'approximately 600 ft2 each' as a minimum.
- **`mac-inkling-2-mini`** → **`parse_error`**: 
- **`pc-gemma4-31b-q8`** → **`correct`**: The raw data shows amenity_min_sf is 456.0 ft2, which is less than the interpreted minimum requirement of 600 ft2.

### `V55-S064-FAIL` — `building:min_trash_sf`: _building:min_trash_sf failed: min_trash_sf=63.0 ft2 (req >= 100.0)_
- **`mac-qwen4-35b-a3b-q8`** → **`correct`**: The raw data confirms min_trash_sf=63.0 ft2 (Parcel D), which is below the 100 ft2 minimum per building as interpreted from the brief rule.
- **`mac-inkling-2-mini`** → **`correct`**: Raw data shows min_trash_sf=63.0 ft2 (Parcel D trash=63.0, Parcel A1=162.0), below the brief's >=100.0 ft2 per-building minimum, and the chute clause is explicitly not encoded as a numeric exemption.
- **`pc-gemma4-31b-q8`** → **`correct`**: The raw data shows min_trash_sf is 63.0 ft2, which is less than the required minimum of 100 ft2.

### `V55-S089-FAIL` — `building:max_height_ft`: _building:max_height_ft failed: max_height_ft=78.293 ft (req <= 75)_
- **`mac-qwen4-35b-a3b-q8`** → **`correct`**: The raw data confirms max_height_ft=78.293 ft, which exceeds the brief's 75 ft maximum, and the review comment accurately cites this value and requirement.
- **`mac-inkling-2-mini`** → **`correct`**: Raw data reports building max_height_ft=78.293 ft against a brief max of 75 ft, so the failure call and cited number are accurate.
- **`pc-gemma4-31b-q8`** → **`correct`**: The raw data shows max_height_ft is 78.293, which exceeds the brief rule limit of 75 ft.

## 4. Measured Automated Judge Biases & Failure Modes
*(Editorial analysis hand-authored from `judges_results.json`; `evals/run_judges.py` generates Sections 1–3.)*
1. **Literal-threshold bias on soft wording (`V55-S060-FAIL`):** Both `mac-qwen4-35b-a3b-q8` and `pc-gemma4-31b-q8` rated enforcing a hard `>= 600 ft²` floor on `"approximately 600 ft2 each"` as `correct` (accepting the disclosed assumption rather than calling the hard floor `misleading`), whereas `mac-inkling-2-mini` returned an empty response (`parse_error`, `29.18 s`, no transport error) on `V55-S060-FAIL` (`32/33` total production verdicts valid; `S060` received `2/3` valid votes).
2. **Parse failure on `mac-inkling-2-mini` (`V55-S060-FAIL`):** Although `mac-inkling-2-mini` scored `12/12` catch / `0/8` false alarms / `0` parse errors on the 20 calibration items, it returned an empty message string after `29.18 s` on `V55-S060-FAIL` (the runner did not persist token usage or `finish_reason`, so the exact internal cause of that empty response is unverified).
3. **Prompt/context scope caveat (Codex Audit #3 M10):** The judge system prompt explicitly illustrates the two `v55` ambiguity patterns, and `S095` supplies area/count summaries without per-room bed-fit boolean rows; calibration accuracy on the 12 planted errors does not validate unprovided raw geometry.
4. **Rubric-boundary calibration difference (`misleading` vs `incorrect` on `V55-S036-FAIL`):** All three judges unanimously rejected the `total_units == 40` finding once given `S033`'s `+6` Parcel D replacement clause, yet split on severity: `Qwen4` and `Inkling-2-Mini` called it `misleading` (measured `46` is true, single-sentence framing is wrong), while `Gemma4-31B` called it `incorrect`.
5. **Deference to literal numeric breach over architectural intent (`V55-S064-FAIL`, `V55-S089-FAIL`):** All `3/3` judges rated both findings `correct` against raw geometry, leaving the architectural judgment — whether Parcel D's `"under the chutes"` `63 ft²` room or the A1 roof canopy steel truss at `78.293 ft` is acceptable — strictly to the human architect (pending in `V55-FINDINGS.md` and `store/marks.json`).
6. **Why we upgraded from our earlier smaller-model panel (`gemma4:12b` + `gpt-oss:20b`):** Replacing smaller models with 3 distinct flagship labs (**Alibaba Qwen 4 35B-A3B Q8**, **Thinking Machines Lab Inkling 2 Mini**, **Google DeepMind Gemma 4 31B Q8**) eliminated Qwen 3.8 self-judging bias and lifted calibration across all 3 judges to **`12/12` catch / `0/8` false alarms / `0` calibration parse errors** (`36/36` planted errors caught, `0/24` false alarms).

## Reproducibility
```bash
PYTHONDONTWRITEBYTECODE=1 python3 evals/run_judges.py
```
