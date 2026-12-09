# First Occupant (Slice B) — Round 3 Final Handoff (`HANDOFF.md`)

**Frozen:** Tue Dec 8, 2026 (`capstone-freeze-r3`) · **For:** Zohar Tito · **1:1 Defense:** Wed Dec 9, 2026 (~6:00 pm PT)  
**Status:** **R1 17/17 PASS + R2 9/9 PASS (`26/26` total)** — `verify_all.py` exit 0, strictly read-only, audited by **4 Codex gates + a 6-family, 10-seat adversarial panel** ([`reviews/panel-r3-multifamily-audit.md`](reviews/panel-r3-multifamily-audit.md)).

---

## 1. Launch Your Live Glass Box Workbench (Test It Yourself!)

```bash
cd "<REPO_ROOT>/TAC 376/capstone/slice-b"
<HOME>/.pyenv/shims/python3 workbench.py
# Opens http://127.0.0.1:8777 (strictly loopback-only, 100% local Qwen3.8-27B-4bit, $0 API cost)
```

- **Simpler screen (added Dec 8, late):** `python3 workbench_simple.py` → `http://127.0.0.1:8778`. One screen, three moves (pick a save, say the rule, judge the answer), with the building drawn in 3D and failing rooms in red. It is a separate launcher (`workbench_simple.py`, `workbench_simple.html`) on top of the same workbench API; `workbench.py` and `workbench_ui.html` are unchanged, and the original screen is also at `http://127.0.0.1:8778/classic`.
- **Tab 1 · Live Glass Box Reviewer:** Pick any of the **51 saves** (`v6–v55`), type a plain-English rule (note: bedroom/playroom checks scan all measured rooms of that type across buildings/floors; building-level rules support A1/D fields) or click one-click presets, see the **Plain-English Review Card + Opposite-Reading Mirror Count**, watch the live **AI vs. Code nested span waterfall (`ms`)**, inspect the scaled **L2–L6 floor plan**, and click **Right / Wrong / Change / Accept** to save real marks directly to `store/marks.json`.
- **Tab 2 · Visual Version Diff:** Compare `v29 → v30` (or any two saves) side-by-side with guaranteed spec comparability.
- **Tab 3 · v55 Studio Audit & Marks:** Mark all 4 real `v55` findings (`F1–F4`) in 1 click and inspect live auto-regressions.
- **Tab 4 · Two Dashboards (*Signal vs. Noise*):** AI Quality + Product Outcomes side by side.

---

## 2. Where Everything Lives (`TAC 376/capstone/slice-b/`)

| Deliverable | Path | Verified Evidence |
|---|---|---|
| **Core (`684` LOC, 7 files)** | [`first_occupant/`](first_occupant/) | Local-only 3-tool compiler (`mode="pass_if"|"flag_if"`, compound `ft_in`, `brief_context`, `tc-{turn}-{idx}` deterministic IDs, nested ms spans, semantic validator guards, deep-copied D3 gate, spec-comparable diffs, lazy `matplotlib`). |
| **Glass Box Workbench (`213` LOC)** | [`workbench.py`](workbench.py) + [`workbench_ui.html`](workbench_ui.html) | Loopback-only (`127.0.0.1:8777`) interactive studio UI: live review, Mirror Card, span waterfall, floor plan, visual version diff, 1-click marks to `store/marks.json`. |
| **Offline Eval Board (88 cases)** | [`evals/board.html`](evals/board.html) | Studio-grade non-architect dashboard: Verdict Legend, Two Dashboards (AI Quality w/ P50/P95 & span split + Product Outcomes w/ honest `17` verified vs `28` vanished split), 88-row clickable trace explorer, verified `0` console errors & `0` network requests in headless Chrome. |
| **6-Family Panel Audit** | [`reviews/panel-r3-multifamily-audit.md`](reviews/panel-r3-multifamily-audit.md) | 10 independent seats across 6 labs (Anthropic, OpenAI/Codex, Google, xAI, Alibaba, Muse); verified Round-2 defects remediated & pinned at `capstone-r3-fixes-pinned` (`23/23` R1 regcheck PASS; remaining known limits — Preset 4, `D02`, room-scope filters — explicitly disclosed in [`reviews/codex-gate4-r3-final.md`](reviews/codex-gate4-r3-final.md)). |
| **R3 Blind Adversarial B4 (15)** | [`runs/r3-adversarial/ADVERSARIAL.md`](runs/r3-adversarial/ADVERSARIAL.md) | Codex workspace-sandboxed `D01–D15` locked at `capstone-r3-heldout-b4-defs`, run ONCE (`12/15 (80.0%)`, D3 PASS), zero post-run tweaking (`capstone-r3-heldout-b4-run`). |
| **R1–R9 Round-2 Pack** | [`ABLATION.md`](runs/r2-ablation/ABLATION.md), [`HELDOUT.md`](runs/r2-heldout/HELDOUT.md), [`BATCH3.md`](runs/r2-heldout-batch3/BATCH3.md), [`V55-FINDINGS.md`](V55-FINDINGS.md), [`routes.py`](routes.py), [`R5-PROOF.md`](runs/r2-mcp/R5-PROOF.md), [`JUDGES.md`](runs/r2-judges/JUDGES.md) | R1 `24/24` ablation, B1 `26/30`, B3 `7/10`, R4 `1.66%` route gate (5 exterior exits, `12/149`), R5 3-way parity (`not verified in live Rhino`, OWASP LLM06 MCP), R6 `9/9` learning loop, R7 3-lab judges (`12/12` catch, `0/8` FA). |
| **TAC 376 Mastery & Prep Pack** | [`HARNESS.md`](HARNESS.md), [`harness.png`](harness.png), [`RUN-OF-SHOW.md`](RUN-OF-SHOW.md), [`MEMO-FACTS.md`](MEMO-FACTS.md), [`MEMO-INTERVIEW.md`](MEMO-INTERVIEW.md), [`teach-me.md`](teach-me.md) | All 6 Harness Engineering subsystems, 6 OWASP LLM Top 10 defenses, Two Dashboards, DVF/Economics, `<= 1,200`-word facts pack, 26 linked Q&As, `./demo-live.sh`, `./export-share.sh`. |

---

## 3. Your Checklist Before Wed Dec 9 (~6:00 pm PT)

1. **~~Test & Mark Your Own `v55` Model~~ (DONE Dec 8):** Recorded all 4 real User #1 marks in `store/marks.json` via `http://127.0.0.1:8777` Tab 3 (`F1: right`, `F2: accept`, `F3: accept`, `F4: wrong` → auto-generated `UREG-001` in `evals/user_regressions.json`; live counter-metric `1/4 = 25.0%` wrong).
2. **Record Memo in Your Own Voice (20 min):** Answer [`MEMO-INTERVIEW.md`](MEMO-INTERVIEW.md) aloud using [`MEMO-FACTS.md`](MEMO-FACTS.md), embed screenshots (`harness.png`, `v55_findings_plan.png`, `evals/board.html`), run `./export-share.sh`, and submit your PDF to Supaclass.
3. **10 Minutes Before 1:1 (5:50 pm PT):** Start `workbench.py`, open `http://127.0.0.1:8777` + `evals/board.html` + `harness.png`, warm Mac `:8080` with Preset 1, and follow [`RUN-OF-SHOW.md`](RUN-OF-SHOW.md).

**Tag chain:** `capstone-pass-defs` → `capstone-baseline` → `capstone-exp1` → `capstone-exp2` → `capstone-r2-ablation` → `capstone-r2-heldout-defs` → `capstone-r2-heldout-run` → `capstone-r2-heldout-b2-defs` → `capstone-r2-heldout-b2-run` → `capstone-r2-fixes-pinned` → `capstone-r2-heldout-b3-defs` → `capstone-r2-heldout-b3-run` → `capstone-freeze` → **`capstone-r3-fixes-pinned`** → **`capstone-r3-heldout-b4-defs`** → **`capstone-r3-heldout-b4-run`** → **`capstone-freeze-r3`**.
