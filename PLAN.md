# Slice B Lucidity Plan (2026-12-06 17:08 PT)
- **Insanity check:** Bold, not crazy. Mac llama-swap (`Qwen3.8-27B-4bit`, `gemma4:12b-it-qat`, `gpt-oss:20b`) and PC Ollama (`Qwen3.8-27B Q8_0`, `gemma4`, `gpt-oss`, `qwen3.8-flash-next`) are both live, and `302A/P3/massing/` has 65 version dirs (160 `*bedroom*.json`, 615 `*input*.json`). Main risks: schema drift across early versions and inconsistent native tool-calling across smaller local models.
- **Realistic ceiling:** 100% of Core (D1 core, D3–D7, D10–D15) plus all Stretch targets (D1 full history, D2 full 302A brief classification, D8 ≥3 local models across Mac+PC, D9 T2 <10s & full history <10m, D11 offline HTML timeline).
- **The 20% version (rubric floor):** <700-LOC Python reviewer (`run_check`, `convert_units`, `ask_clarification`) + JSON version store/diff across v29-final→v55 + independent D4 truth check + locked T1–T8/EC/Nov-9 suite + D6 T2 trace + Exp 1 (prompt) + Exp 2 (`convert_units`) + North Star + Markdown/PNG + D13–D15 docs + `verify_all.py`.
- **Cut order if time runs short (stretch only, never core):**
  1. Cut extra D8 models beyond 3 (keep Mac Qwen 27B 4bit, PC Qwen 27B Q8_0, and 1 non-Qwen model).
  2. Cut D11 HTML visual polish (keep single-file offline table/timeline).
  3. Cut D2 beyond the verbatim housing brief rules if brief text is scattered across PDFs.
  4. Cut pre-v29 versions in D1 if geometry extraction requires bespoke rhino3dm parsing per version.
- **Gates:** Codex (`gpt-6.2-astra`, xhigh, neutral wording) reviews after pass definitions (before baseline) and on the final evidence pack.
- **Hard guardrails:** `302A/` read-only, Zohar's files only, writes/commits confined to `TAC 376/capstone/slice-b/`, local models only in product path, no persona agents, no outreach/submission.
- **Checkpoints:** CP1 (data inventory + D4 truth + `capstone-pass-defs` + Gate 1) → CP2 (core <700 LOC + `capstone-baseline`) → CP3 (D6 + Exp1/2 + tags) → CP4 (stretch + D13–D15 + `verify_all.py`) → CP5 (Gate 2 + `HANDOFF.md` + ZOH-23).

# Round 2 Lucidity Plan (2026-12-07 17:25 PT · ZOH-573)
- **Ceiling:** All 7 core items (R1 8×3 ablation, R2 Codex 30-case held-out + EC upgrade, R3 `V55-FINDINGS.md`, R6 learning loop, R7 3-model calibrated judge panel, R8 harness graphic/board/trace/guide, R9 demo+memo facts+interview Qs) PLUS both stretch items (R4 route measurer gated at ≤5% error vs raw `rhino3dm`, R5 headless Rhino extraction + MCP server).
- **The 20% version (minimum bar):** R1 honest 8×3 ablation + R2 locked Codex 30-case held-out run + R3 `V55-FINDINGS.md` + R6 marks/regression loop + R7 calibrated 3-model judge panel + R8 visual harness/board/trace + R9 `RUN-OF-SHOW.md`/`MEMO-FACTS.md`/`MEMO-INTERVIEW.md` + `capstone-freeze` passing `verify_all.py`.
- **Cut order if blocked (90-min stretch cap; never cut core):**
  1. Cut live Rhino UI execution in R5 (keep headless `rhino3dm` parity proof + 3-step live guide, marked "not verified in live Rhino") rather than risking Zohar's open 302A session.
  2. Drop R4 route measurer cleanly with measured evidence if >5% length mismatch vs independent `rhino3dm` check, turn-count error, or >4h elapsed.
  3. Cut extra R2 Batch-2 fixes if frozen held-out reveals only minor prompt tweaks better documented as honest limitations.
- **Sequencing:** CP0 setup + commit Dec 7 retest → run v55 R3 check → Codex audit #1 + launch R1 8×3 ablation in background → deliver R3 `V55-FINDINGS.md` + Codex R2 30-case generation & lock → R6 + R4 + R5 in parallel with ablation → R2 frozen run + R7 judges → R8 visuals → Codex audit #3 + `capstone-freeze` → R9 post-freeze pack.
- **Guardrails:** Dec 6 `runs/` and round-1 tags immutable; core `first_occupant/` <700 LOC; each new module ≤250 LOC; `302A/` read-only; never attach to running Rhino; commits strictly inside `TAC 376/capstone/slice-b/`.

