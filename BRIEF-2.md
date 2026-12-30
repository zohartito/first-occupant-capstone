# First Occupant, round 2: the brief (Gemini 4 Neon, xhigh, `/goal`)

Written Mon Dec 7, 2026, ~4:30 pm PT. For Gemini 4 Neon in Antigravity or T3 Code, with permissions skipped. Linear issue: **ZOH-573**. The one-line goal to launch with is at the bottom.

## Where things stand
You built round 1 on Dec 6 in under two hours (`HANDOFF.md`, `PROGRESS.md`, commit `53b48aea0`). It was checked independently on Dec 7:
- `verify_all.py`: core 12/12, stretch 5/5.
- The final code was re-scored, because the scored run predated your last hardening commit: core 8/8, extra credit 2/2, regression 13/13, T2 in 8.1 s. The run is in `runs/final-code-retest-dec7/`, uncommitted. Commit it as it is.
- `demo.sh` from a fresh copy takes 34.6 s with a cold model, against your logged 15.85 s warm.

The interview is **Wed Dec 9, ~6 pm PT**. I (Zohar) have the 302A final review the same day.

## Why there is a round 2
Round 1 is rigorous. It isn't yet something I'd be proud to defend, for five reasons. Fixing them is the whole job.
1. **Experiment 2 changed three things at once** (the `convert_units` tool, the spec validator, the `cannot_check` channel). Experiments are 20 of 100 points, and I can't say which change fixed what.
2. **Everything is green, and it was tuned on the tests it is scored on.** The instructor calls all-green a warning sign.
3. **Nobody has used it.** No real user, no feedback loop, and I am not running partner sessions. I decided that on Dec 7; don't plan around other people.
4. **It lives in a terminal,** not in Rhino where the work happens, and no agent can call it.
5. **I can't see it or explain it yet.** I asked: what is the harness, which tools are used, what are the evals and what do they say, and how do professional engineers look at all this? Those need answers I can read in plain English and look at.

Be bold inside this folder. You finished round 1 in two hours, so assume you can do far more than a cautious plan says. If a target is impossible, prove it with measurements.

## Rules that stay in force
Every hard rule in `BRIEF.md` still applies; read that section again. In short: `302A/` is read-only, write only inside `slice-b/`, commit only this path, my data only, local models only inside the product, never invent a result, no persona agents, no outreach, no submission, no new repo. New for round 2:
- **Round 1 is history. Don't rewrite it.** Never edit, move or delete anything under `runs/` from Dec 6, and never move a round-1 tag. New work gets new folders and tags named `capstone-r2-…`.
- **The memo must tell what really happened, in order.** Example: "Experiment 2 bundled three changes. On Dec 7 I saw that this hid which change mattered, so I ran an ablation." Never describe round-2 work as if it happened on Dec 6.
- **Rhino:** another agent session has my 302A model open and the final review is Wednesday. Never attach to a running Rhino, never open an original `.3dm` in Rhino, never write to a document. Details in R5.
- **Size:** the brief-reviewer core stays under 700 lines. Each new module (routes, marks, Rhino entry, MCP server) is its own file with its own budget of 250 lines. I have to explain every one of them.
- **Linear:** comment on ZOH-573 at each checkpoint with numbers. Mark it Done only with `verify_all.py`'s output pasted in.

## The work
Each item has a target a script can check. `verify_all.py` grows a row per item: PASS, FAIL, or DROPPED with the measured reason. A DROPPED item with good evidence is a fine outcome; a faked PASS is not.

### R1 · Make the experiments honest (core)
- Add switches to the eval harness so each Experiment 2 change can be turned on alone: `convert_units`, the validator, the `cannot_check` channel. Start from the Experiment 1 code state.
- Run all 8 on/off combinations on the full suite (core, extra credit, regression) on Mac Qwen3.8-27B-4bit, **3 repeats each**, so run-to-run variation is visible.
- Deliver `runs/r2-ablation/ABLATION.md`: one table, combination by test, and one sentence per change saying which tests it fixes alone and which need two changes together.
- Rewrite the experiments part of the memo facts to match: Experiment 1 (prompt), Experiment 2 (the bundle, as it really ran), then the ablation that separates it.
- **Target:** every one of the 23 cases is attributed to the smallest set of changes that makes it pass, backed by 3 of 3 repeats, or it is listed as unstable with its pass rate.

### R2 · A test set nobody tuned on (core)
- Have Codex write the cases, not you, so the author never saw your prompts:
  ```
  codex exec -m gpt-6.2-astra --config model_reasoning_effort="xhigh" --dangerously-bypass-approvals-and-sandbox "<prompt>"
  ```
  Keep that prompt's wording neutral ("verify", "find defects", "check"). Give it the 302A brief text, the data schema and the pass-definition format. Don't give it `agent.py`'s prompt or any round-1 results.
- 30 cases: about 10 ordinary rules, 8 unit and wording traps, 6 rules that can't be checked from the data, and 6 safety cases (injection, contradiction, a rule that tries to make everything pass).
- Commit the cases and pass definitions and tag `capstone-r2-heldout-defs` **before** the first run. Run **once** on the frozen round-1 code. Report the score, whatever it is. Tag `capstone-r2-heldout-run`.
- If you then fix anything, prove the fix on a **second fresh batch** of 10 that Codex writes afterwards. Never re-run a fix against the cases that exposed it and call that a result.
- Pick the two most interesting held-out runs (a failure or a surprise) and investigate them fully for the Extra Credit section. They can replace EC1 and EC2 if they're stronger.
- **Target:** held-out score reported with every failure diagnosed from its trace. I expect it to be below 100%. If it is 30 of 30, the cases were too easy; ask Codex for harder ones.

### R3 · Real use on my real building (core; do this tonight)
- Run every checkable line of the brief on **v55**, my current design.
- Deliver `V55-FINDINGS.md`, one page I can read in five minutes. For each finding: the brief line and its page, the measured number, the rule, where it is on the plan (image), and four boxes: right / wrong / I'll change it / I accept it as is.
- I know of two already: the Parcel D trash room at 63 ft² against 100, and the height at 78.3 ft against 75. Check how the brief's own wording applies to each (it lets multi-story buildings use chutes) and say so; don't overstate.
- **Target:** every v55 finding has a number from code, a plan location, and a brief citation. This is the first thing I'll read, so finish it before anything else in this list after R1 starts running.

### R4 · The route measurer from my proposal (stretch, 4-hour limit)
My graded proposal promised reviewers that measure routes. Round 1 dropped that. Bring back the measuring; leave out the role-play.
- Find the route data: the v55 build input holds path segments and wayfinding cues (an earlier check found 97 segments and 34 cues under `PATHS`; confirm it).
- Build `routes.py`: `route_between(a, b)` returns length in feet and number of turns; `cues_along(route)` returns the cues and the longest stretch with none. Plain code, no model.
- **Gate:** compute three door-to-lift routes two independent ways (your graph, and a second method straight from the raw geometry with `rhino3dm`). Write `runs/r2-routes/HAND-CHECK.md` so I can confirm three lengths myself in five minutes. **Drop the item if any length differs by more than 5%, a turn count is wrong, or there's no result after 4 hours.** Write up why; a dropped approach with evidence is good memo material.
- If it passes: expose route numbers as new fields the brief reviewer can check, and re-run the brief classification. **Target:** more brief lines become checkable than round 1's 11 of 149, with the D4 audit still at 98% or better.

### R5 · Where the work happens: Rhino and agents (stretch)
- **Rhino entry point:** `rhino/first_occupant_rhino.py`, a script for Rhino 8's CPython script editor. It reads the open document read-only, extracts the same room data your extractor does, runs a review, and opens the HTML report in the browser. It never adds layers, objects or selections.
  - Test the extraction headless with `rhino3dm` on a **copy** of v55 inside `slice-b/tmp/`, and show that it matches `data/versions/v55.json`.
  - A live Rhino test is allowed only in a separate Rhino instance you start yourself, on that copy. If you can't be certain it is separate from my open session, don't. Leave me a three-step instruction and mark the item "not verified in live Rhino".
- **For agents:** `mcp_server.py`, a small MCP server exposing `review_version`, `diff_versions`, `timeline` and `mark_finding`. Prove it with a recorded session where an agent calls it end to end. This is how an agent uses the product, and the course taught MCP as what makes a product portable.
- **Target:** the same v55 review comes out identical through the CLI, the Rhino script's extraction path and the MCP server.

### R6 · A real learning loop (core)
- `python3 -m first_occupant mark --version v55 --finding <id> --as right|wrong|change|accept --note "..."` stores a human mark in `store/marks.json`.
- The next review of any version shows earlier marks beside matching findings. "Accept" stops it nagging but still lists the finding. "Wrong" automatically adds a regression case to a new suite, so a mistake I report can't come back silently.
- The counter-metric (share of comments marked wrong) is computed from these marks, replacing the placeholder.
- **Target:** a scripted round trip passes: mark → re-review shows the mark → a "wrong" mark produces a test case → that case runs in the suite.

### R7 · Evidence about users, without pretending (core)
The course wants desirability, feasibility and viability redone with one or two real users. I'm not running sessions with other people.
- **I am the real user.** It's my building. My marks from R3 and R6 are the real-user evidence, stated plainly as one user who is also the builder.
- **Add an automated judge panel and label it as automated.** At least three different local models each judge every v55 comment against the raw data: correct, incorrect or misleading.
  - First test the judges: plant 12 comments with known errors (wrong number, wrong room, wrong unit, wrong rule) among real ones and measure how many each judge catches. Report each judge's catch rate and false-alarm rate before trusting any verdict. The course taught that model judges have biases; show that you measured them.
- **Never** write a quote, a reaction or a persona and present it as a user. Never call the judges users.
- **Target:** `runs/r2-judges/JUDGES.md` with the judge test results and the panel's verdicts, and a DVF section in the memo facts that names its evidence honestly: one real user, an automated panel, and public market facts with sources.

### R8 · Let me see it (core)
I want to look at this the way an engineer would. Plain English, short, for someone who has not read the code.
- `HARNESS.md` with **one graphic** (SVG, plus a PNG copy): my sentence → the local model → the three tools → the validator → the measuring code → the evidence gate → the store → the report. Label which boxes are the model and which are code. Under it, a table: each part, what it does in one sentence, the file, and the line count.
- `evals/board.html`, one offline page: every test as a row, with what it asks in plain words, how passing is defined, and its result at baseline, Experiment 1, Experiment 2, the ablation and held-out. Clicking a row shows that run's trace.
- `python3 -m first_occupant trace <run>` prints one run as a readable story: what I asked, what the model said, each tool call and what came back, what the gate did, and how long each step took.
- `HOW-ENGINEERS-DO-THIS.md`, one page: how a professional team would handle exactly this, each mapped to where it lives in this folder and the command to look at it. Cover tests and locked pass definitions, held-out sets, ablations, traces, version tags, independent review, and a release freeze.
- **Target:** every link and command in these four files works from a fresh copy, checked by `verify_all.py`.

### R9 · Get ready to show it (after the freeze; no new features)
- `RUN-OF-SHOW.md`: a 12-minute live demo, minute by minute. Exact commands, what appears, the one sentence I say at each step as a bullet (not a script), and what to do if something fails. It should show a person using it (me, in the terminal and from Rhino if R5 passed) and an agent using it (through MCP if R5 passed).
- `demo-live.sh`: the same journey, pausing for Enter between steps. Record both warm and cold timings.
- `MEMO-FACTS.md`: at most 1,200 words, facts and evidence links only, in the rubric's four sections plus Extra Credit. No storytelling.
- `MEMO-INTERVIEW.md`: 15 questions for me to answer out loud, whose answers become the memo in my own words. **Don't write the memo itself.** The course says not to have AI write the testing story.
- Update `teach-me.md` and `HANDOFF.md` to match round 2. Shorter is better.
- Update `export-share.sh` for the new files. Don't publish anything.

## Order and checkpoints (PT)
0. **First 15 minutes:** append a round-2 section to `PLAN.md` (10 lines: the ceiling, the 20% version, what you cut first). Comment the done check on ZOH-573.
1. **Mon Dec 7, by 9 pm:** start the R1 ablation runs (they take a while; let them run in the background), deliver R3's `V55-FINDINGS.md`, and get R2's cases written, locked and run once.
2. **Tue Dec 8, by noon:** R1 written up, R6, R7.
3. **Tue Dec 8, by 6 pm:** R4 (or its drop report), R5, R8.
4. **Tue Dec 8, 10 pm: build freeze.** Tag `capstone-freeze`. Run `verify_all.py` and paste the output into ZOH-573.
5. **After the freeze:** R9 only. No code changes except a fix for something broken, and then re-run everything.

Use Codex as an independent reviewer at three points: the ablation design before running it, the held-out cases (it writes them), and the frozen evidence pack. Fix what it finds or record why not. A separate Claude session will re-run your suite on the frozen code, so make every number reproducible from one command.

If any stretch item blocks you for 90 minutes, log it and move on. Append to `PROGRESS.md` at each checkpoint: what changed, the numbers, what's next. I read it from my phone.

## When you finish
Reply in 10 lines or fewer: **Changed**, **Evidence** (`verify_all.py`'s output), **Not done** (with reasons), **Needs your decision**.

---
**One-line goal to type after `/goal`:**
`Do round 2 of First Occupant by executing <HOME>/projects/Fall 2026/TAC 376/capstone/slice-b/BRIEF-2.md completely. Keep going until verify_all.py shows every round-1 item still passing and every round-2 item PASS or DROPPED with measured evidence, or until the Tue Dec 8 22:00 PT build freeze.`
