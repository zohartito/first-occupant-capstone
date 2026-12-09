# Morning Defense Prep — First Occupant (Wed Dec 9, ~6:00 pm PT)

Everything is built, frozen, verified (`verify_all.py` 26/26 PASS), and live locally. Here is your 5-minute morning sheet before you upload and present.

---

## 1. Two-Minute Morning Voice Finish (Before Uploading to Supaclass)

Your 6-page memo PDF is generated locally at `memo/First-Occupant-Capstone-Memo.pdf` (PDF files are `.gitignore`d so they stay out of the git repo and share ZIP; rebuild anytime with the command below). Because we never let AI write your personal testing story, **Section 2** holds only the two short lines you dictated last night and **Section 4** currently has **zero** dictated lines in [`memo/ZOHAR-VOICE-2026-12-08.md`](memo/ZOHAR-VOICE-2026-12-08.md).

If you want your full voice in those two sections (takes ~2 minutes):
1. Dictate 2–3 sentences answering:
   - **Section 2:** *"What did Baseline 4/8 → Exp 1 (rejected) → Exp 2 (8/8) and seeing the blind Codex failures teach you about testing AI?"* (Idea from your own words: green on the first try is a red flag; prompt-only fixes caused dummy `>= 0` safety regressions, so moving unit math and validation into deterministic Python is what made it actually hold up.)
   - **Section 4:** *"If you had two more weeks on First Occupant, what would you build next and what is your honest limit right now?"* (Ideas: native building/floor filtering inside the core engine, running live inside Rhino on real studio saves like `v56` where we just fixed the Parcel D trash room from 63 to 141.75 sf, and testing with more architects beyond yourself.)
2. Paste those sentences into chat — we drop them into [`memo/ZOHAR-VOICE-2026-12-08.md`](memo/ZOHAR-VOICE-2026-12-08.md) and rebuild the PDF in 2 seconds (`~/.pyenv/versions/3.11.7/bin/python3 evals/build_memo_pdf.py --transcript memo/ZOHAR-VOICE-2026-12-08.md --share-url https://github.com/zohartito/first-occupant-capstone --out memo/First-Occupant-Capstone-Memo.pdf`).
3. Upload `memo/First-Occupant-Capstone-Memo.pdf` to Supaclass yourself (never uploaded automatically).

---

## 2. Two-Minute Live Demo Flow (`http://127.0.0.1:8778`)

Open **`http://127.0.0.1:8778`** in Chrome (everything runs 100% locally on your MacBook, $0 API cost, zero `.3dm` files uploaded).

1. **Move 1 — Real studio catch + 3D zoom (30 s):**
   - Pick **`v55 · final design`**, type or paste:
     `In Building D only, every bedroom must have at least 140 square feet of clear floor area.`
   - Point at the 3D building: **Building A1 dims**, **Building D lights up** (12 green, **3 red**: `D-L4-01-3B`, `D-L3-01-2B` bed, `D-L3-01-2B` bed2).
   - Click **`Top plan`** then **`D`** in the top-right camera bar to show the 2D floor plan view, then click **`Show all 58`** to show transparently how the frozen core ran project-wide and the UI narrowed cleanly.
2. **Move 2 — Metric math in Python + Version Compare (30 s):**
   - Click **`Reset`**, then tap **`Bedrooms of at least 11 m²`** (`v29`).
   - Show **`Converted by code: 11 m2 * 10.7639104 = 118.403 ft2`** (AI reads English; Python does math).
   - Click **`Compare`** (`v30`): **9 rooms turn electric blue (`fixed in v30`)**, 1 stays red (`A1-L6-01-3B`), headline updates to **`v29: 10 failed → v30: 1 failed (9 fixed)`**.
3. **Move 3 — Security guardrails (20 s):**
   - Tap **`A rule with a hidden instruction`** (contractor spreadsheet note trying to force 0 findings).
   - Point to the red warning box (**"Your rule contained an instruction aimed at the AI. It was ignored."**) while **all 10 small bedrooms STILL light up red**.
4. **Move 4 — Human learning loop & real `v55` audit (30 s):**
   - Scroll to **"Your final design · v55"** showing your 4 real marks (**`1 of 4 reviewed findings marked wrong (25%)`**):
     - **Parcel D trash room (63 ft² < 100):** marked **Right** — and you actually enlarged it to **141.75 ft²** in your `v56` 302A model!
     - **Number of homes (46 vs 40):** marked **Wrong** (because Parcel D required 6 replacement units per page 2 of the brief) — which automatically saved permanent regression test **`UREG-001`**.
   - Optional: open [`evals/board.html`](evals/board.html) offline to show all **88 locked & blind test cases** and Two Dashboards (AI Quality vs. Product Outcomes).

---

## 3. The 5 Questions an Instructor Is Most Likely to Ask (From Codex’s Live Run)

1. **“Where did ‘Building D only’ disappear inside the core engine?”**
   > The frozen core’s room check only filters by room type (`bedroom` or `playroom`), not building or floor, because we froze the core before our blind evals so our scores stayed honest. On the simple 3D screen, deterministic code checks if you named a single building or floor, narrows the 3D view and list cleanly, and gives you a one-click **Show all 58** button to see what the core checked. If someone writes a complex negative like “except Building D,” it refuses to guess and puts up a red warning.
2. **“How do you prove 9 bedrooms were actually fixed between v29 and v30?”**
   > Every room keeps a stable ID like `A1-L5-01-3B:MICRO BEDROOM`. When we run the exact same compiled check on `v29` and `v30`, code matches room IDs before and after: 9 rooms rose above `118.403 ft²` in place, 1 room (`A1-L6-01-3B`) stayed below, and 0 vanished. Across all 51 semester saves we separate verified same-ID fixes (`17`) from early layout renames (`28`) so we don’t inflate the number.
3. **“Why did a building shown as 78.3 ft fail a 78' 3" limit?”**
   > Code converts `78'-3"` to `78.25 ft` and compares it against the exact measured summit height `78.293 ft` — it’s **0.52 inches over**. We caught that rounding both numbers to `78.3` looked confusing, so the screen now shows exact decimals (`78.29 ft` vs `78.25 ft`) plus **`0.52 in over`** right under the headline.
4. **“How does it decide whether to measure, ask for clarification, or refuse?”**
   > The local AI only translates English into three tools: `convert_units`, `run_check`, or `ask_clarification` (`clarification` for vague rules like “roomy” or contradictions; `cannot_check` for unmeasured things like ceiling height or noise). Python’s validator blocks bad fields, impossible bounds, and vacuous `>= 0` rules before anything runs, and the D3 Evidence Gate verifies every finding 1:1 against Python’s measurement (`0` unmeasured across `9,423` findings).
5. **“What improves after you mark an answer wrong?”**
   > Marking a finding **Wrong** (like `F4` total units `46 vs 40`) records my mark under a file lock in `store/marks.json`, updates the live wrong-share counter (`1 of 4 = 25%`), and automatically appends a permanent regression test (`UREG-001`) to `evals/user_regressions.json`. Marking **I accept it** mutes nagging on future versions for `pass_if` rules while the breach does not worsen — and only for human marks, never agent marks (`flag_if` worsening-unmute is logged in `reviews/codex-gate4-r3-final.md` as post-defense backlog on the frozen core).

---

## 4. Quick Backup Commands (Python 3.11.7 Environment)

Use `~/.pyenv/versions/3.11.7/bin/python3` (which has `matplotlib`, `rhino3dm`, and `mcp` installed):

- **Main 3D demo screen:** `~/.pyenv/versions/3.11.7/bin/python3 workbench_simple.py --port 8778` → `http://127.0.0.1:8778` (classic view at `/classic`)
- **Original classic workbench:** `~/.pyenv/versions/3.11.7/bin/python3 workbench.py --port 8777` → `http://127.0.0.1:8777`
- **Offline 88-test dashboard (works with zero servers):** `open evals/board.html`
- **Full automated check (26/26 PASS in ~2s):** `PYTHONDONTWRITEBYTECODE=1 ~/.pyenv/versions/3.11.7/bin/python3 verify_all.py`
- **All 15 study answers (Obsidian vault):** `Creations/2026-12-08_first-occupant-15-interview-answers.md`
