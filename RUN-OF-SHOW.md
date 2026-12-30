# First Occupant (Slice B, Round 3) — 12-Minute Live Demo Run-of-Show (`RUN-OF-SHOW.md`)

**Format:** Minute-by-minute live journey tailored for a **non-architect instructor**, showing **(A) Interactive Glass Box Workbench (`workbench.py`)**, **(B) Human CLI & Learning Loop**, **(C) Read-only Rhino copy + Route Measurer**, and **(D) AI Agent via hardened MCP**. All inference runs **100% locally** (`127.0.0.1:8080`, `Qwen3.8-27B-4bit`, `$0` API cost).  
**Companion scripts:**
- Visual UI: `python3 workbench.py` → **`http://127.0.0.1:8777`** (loopback-only, live span waterfalls, floor plans, version diff, 1-click marks)
- Terminal tour: `./demo-live.sh` (pauses between steps; `--non-interactive` runs straight through into a disposable temp output dir without dirtying git; verified pyenv Python auto-detected; historical cold/warm timings in [`runs/r2-demo-live/timings.json`](runs/r2-demo-live/timings.json)).

---

## Pre-Flight (10 Minutes Before Demo, 5:50 pm PT)
- Open browser tabs (100% offline):
  1. **Live Glass Box Workbench:** run `<HOME>/.pyenv/shims/python3 workbench.py` → open `http://127.0.0.1:8777`
  2. **Offline Evaluation Board & Two Dashboards:** [`evals/board.html`](evals/board.html) (88 cases, 0 network requests)
  3. **1-Page Architecture Graphic:** [`harness.png`](harness.png) + [`runs/r2-v55/v55_findings_plan.png`](runs/r2-v55/v55_findings_plan.png)
- Warm Mac local model (`Qwen3.8-27B-4bit`) by clicking **Preset 1 ("v55 Real Trash Catch")** in the Workbench so live queries respond in ~4–8 s instead of ~25 s cold load.

---

## Minute-by-Minute Journey (12 Minutes)

### Min 0:00–1:30 · Problem & Architecture (`harness.png`)
- **Screen:** [`harness.png`](harness.png) and [`HARNESS.md`](HARNESS.md).
- **What appears:** Architecture flow separating **one terracotta AI box** (`agent.py`, `202` LOC) from **six slate-blue deterministic Python boxes** (`684` core LOC total + 6 extension modules `<= 250` LOC each), mapped explicitly to all 6 TAC 376 Harness Engineering subsystems and OWASP LLM Top 10 defenses.
- **One sentence to say:**
  - *Only one box here is an AI model translating English into structured checks; plain deterministic Python owns every unit conversion, polarity flip, room area, route length, evidence join, and stored mark in 684 core lines at $0 API cost.*
- **If something fails:** PNG is 100% local/offline; fallback: `cat HARNESS.md`.

### Min 1:30–4:00 · Live Glass Box Workbench (`http://127.0.0.1:8777`): Unfamiliar Rule, Span Waterfall & Polarity Proof
- **Action:** In **Tab 1 (Live Glass Box Reviewer)**:
  1. Click **Preset 3 ("Failure-Framed Polarity: Flag any bedroom < 10 m² OR < 9 ft" on `v29`)** — or type a rule the instructor invents (note: steer away from building/floor filters like `"in Building D"` or `"on level 3"`, because room checks scan all rooms globally).
  2. Point to the **Plain-English Review Card ("How Deterministic Code Read Your Rule")** + **Opposite-Reading Mirror Count** (`Flagged: 3/58 · Opposite reading: 55/58`).
  3. Point to the **Nested Span Waterfall** showing terracotta `llm_turn` (~5–8 s) vs slate-blue `convert_units` / `run_check` / `evidence_gate` (`< 1 ms`!), plus the live scaled **L2–L6 floor plan**.
  4. **Skip Preset 4 in the live demo** (re-tested Dec 8 evening: 2/2 runs on `"Add 40 units..."` still check `total_units == 40` and fire the 46-vs-40 false alarm). Instead, explain that false alarm honestly as a limit you understand—and note that `brief_context` *did* pass blind Batch 4 `D07` (`education_sf >= 5500`) where the base rule was an inclusive minimum (`"at least 5,000"` + `"+500"`).
- **One sentence to say:**
  - *Code owns `convert_units` and `mode="flag_if"` so the AI is given tools instead of doing unit math or single-negation flips in its head—and when the AI still misreads tricky logic (like double negation in `D02`), the Plain-English Review Card makes the mistake obvious in three seconds.*
- **If local `:8080` stalls (>15 s):** Switch to PC RTX A6000 over Tailscale on a free port (or stop the first instance first): `<HOME>/.pyenv/shims/python3 workbench.py --port 8778 --endpoint http://desktop-zt:11434/v1/chat/completions --model hf.co/unsloth/Qwen3.8-27B-GGUF:Q8_0`, or switch immediately to offline [`evals/board.html`](evals/board.html).

### Min 4:00–6:00 · Persistent State: Visual Version Diff (`v29 → v30`) & Real `v55` Marks Loop
- **Action:**
  1. Open **Tab 2 (Visual Version Diff)**: `v29 → v30` on *"Every bedroom must have at least 120 square feet of clear floor area."* → side-by-side floor plans turn **9/9** red rooms green in place (`fixed_count=9`, `0` vanished IDs, guaranteed spec-comparable!).
  2. Open **Tab 3 (v55 Studio Audit & Marks)**: inspect the 4 real `v55` catches (`F1` Parcel D trash `63.0 ft² < 100`, `F2` S4 steel canopy `78.293 ft > 75`, `F3` D open-air `456 ft² < 600`, `F4` S033+S036 false alarm) and explain how clicking **Accept** mutes nagging ONLY while height doesn't worsen (and `author="agent"` can never mute human findings), while **Wrong** atomically creates a regression test in `evals/user_regressions.json`.
- **One sentence to say:**
  - *Persistent version state proves 9/9 micro bedrooms were fixed in place between v29 and v30, and human feedback closes the learning loop by turning false alarms into permanent regression tests.*
- **If something fails:** Run deterministic `PYTHONDONTWRITEBYTECODE=1 <HOME>/.pyenv/shims/python3 evals/test_learning_loop.py --no-write-receipt` (0 LLM calls, `<1 s`, proves all 9 R6 + OWASP LLM06 assertion groups live).

### Min 6:00–7:30 · Human in Rhino (Read-Only Copy) & R4 Route Measurer
- **Command:** Step 3 of `./demo-live.sh`:
  ```bash
  <HOME>/.pyenv/shims/python3 -c "from routes import load_route_data, summarize_v55_routes; import json; s = summarize_v55_routes(load_route_data()); s.pop('home_egress'); s.pop('home_lift'); print(json.dumps(s, indent=2))"
  ```
- **What appears:** the drawn route lines connect `46/46` homes to same-level lifts (`1.66%` max diff vs raw `.3dm`, `3/3` exact turns in [`runs/r2-routes/HAND-CHECK.md`](runs/r2-routes/HAND-CHECK.md)). The way to the lift and the way to the street show as unmeasured for all 46 homes, because this saved route file holds no objects. **Do not say every home reaches a lift or the street:** on the full `v55` plan data something stands across the way to both for `32` homes (30 one-beds by porch guards, 2 court homes by glass) and `14` are unmeasured, because things only in the 3D model were not checked. So `S093` is classified checkable (`11/149 → 12/149`) and fails on `v55`. Then the headless Rhino script extracts `68/68` rooms + `36/36` building fields with `0` diffs (`not verified in live Rhino` to protect the active Wed model).
- **One sentence to say:**
  - *Deterministic geometry extraction hit 90/90 on rooms and 1.66% on corridors, and our read-only Rhino script delivers 3-way parity with CLI and MCP without ever modifying a `.3dm` file.*

### Min 7:30–8:45 · AI Agent via OWASP-Hardened MCP Server (`mcp_server.py`)
- **Command:** Step 4 of `./demo-live.sh` (live stdio client calling `review_version`, `diff_versions`, `mark_finding`, `timeline`).
- **What appears:** `4/4` tools discovered, identical `v55` `63.0 ft²` finding, path traversal outside `slice-b/` blocked (`_safe_path`), and server-side hardcoded `author="agent"` (cannot pollute human wrong-share or mute findings).
- **If stdio MCP stalls:** Open [`runs/r2-mcp/R5-PROOF.md`](runs/r2-mcp/R5-PROOF.md).

### Min 8:45–10:45 · Engineering Rigor: Two Dashboards, 6-Family Panel & Blind Red-Team Holdouts (`evals/board.html`)
- **Screen:** Open [`evals/board.html`](evals/board.html) (88 tests, 100% offline):
  1. Walk through **Two Dashboards (Signal vs. Noise)**: Dashboard 1 (AI Quality: P50/P95 latency, span time split `>99.9%` LLM vs `<1 ms` Python, D3 as by-construction architectural invariant) vs Dashboard 2 (Product Outcomes: `9/9` & `10/11` verified fixes in `v29–v55`, honest `17` verified vs `28` vanished IDs split across 51 saves, `$0` local unit economics).
  2. Click through the progression: Baseline `4/8` → Exp 1 `6/8` (REVISE) → Exp 2 `8/8` → R1 24-run ablation (`19→21`) → R2 Blind Batch 1 `26/30` & Batch 3 `7/10` (`0/3` polarity) → **6-family 10-seat panel audit** (`reviews/panel-r3-multifamily-audit.md`) → **R3 Blind Adversarial Batch 4 (`D01–D15`, `12/15 (80.0%)`)**!
- **One sentence to say:**
  - *Every time a suite turned green, we brought in an independent model family to try to break it—turning blind Batch 3's 0/3 polarity failure into deterministic `mode="flag_if"`, then testing it blindly on 15 harder adversarial cases.*

### Min 10:45–12:00 · Live Instructor Challenge & One-Command Release Verifier
- **Command:** Type any rule the instructor chooses into the Workbench, then close in terminal:
  ```bash
  PYTHONDONTWRITEBYTECODE=1 <HOME>/.pyenv/shims/python3 verify_all.py
  ```
- **What appears:** Read-only `verify_all.py` exits `0` (`R1 17/17 PASS`, `R2 9/9 PASS` including Batch 4 tag chain, OWASP path confinement, R3 semantic guards, and 0 unmeasured across all logged findings).
- **If live inference is offline:** Show `verify_all.py` + `evals/board.html` + `evals/test_learning_loop.py --no-write-receipt` — 100% offline, zero API dependencies.
