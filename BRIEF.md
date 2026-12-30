# First Occupant, slice B: the build brief (Gemini 4 Neon, xhigh, `/goal`)

Written Sun Dec 6, 2026, ~5 pm PT, for Gemini 4 Neon in Antigravity, running with permissions skipped. Launch line: type `/goal` followed by the one-line goal at the bottom of this file.

## Why this exists
I'm Zohar Tito, a USC architecture student with an AI minor. My TAC 376 (Engineering AI Products) capstone is defended in a 10 to 15 minute 1:1 on **Wed Dec 9 at about 6 pm PT**, the same day as my ARCH 302A final review. The memo PDF goes on Supaclass before that. **I submit it, not you.**

The product is decided and not up for debate: **First Occupant, slice B.** It is the brief reviewer plus version history. A plain-language design brief ("every bedroom at least 120 ft² clear") is compiled by a local model into a check that **code** runs over my 302A housing model. Each comment carries a measured number or says "cannot tell". Every saved version is checked, and the history shows what got fixed, what's new and what's unchanged. The decision and its reasons are in `~/projects/strategy-lab/2026-12-06-apple-i-deep-dive/17-decision.md`. Don't reopen it.

The safe plan is 8 tests and a toy diff between two versions. **I want the version that makes the interviewer stop:**
- the reviewer run across my whole semester of saved versions;
- the North Star measured on that real history;
- every number traced to code;
- a test suite where the model fails on purpose, and we fix it on purpose, with proof.

Be bold. You can do far more than a semester-project plan assumes, and you have two days and two machines. Inside the folder you own, don't be scared of boiling the ocean: rewrite test-B from scratch, write your own extraction from my saved data, run models on both machines in parallel, use subagents. If a target turns out impossible, prove it with measurements, not opinion.

## The bar: aggressive, and every item checkable
`verify_all.py` (you write it) must print PASS or FAIL with the measured number for each item below. **Core** items are the rubric minimum and must pass. **Stretch** items are the delusional part. Stretch never gets traded for core.

| # | Item | Target | Kind |
|---|---|---|---|
| D1 | Versions reviewed | v29-final → v55, every saved version that has room data. Stretch: every version in `302A/P3/massing/` with usable room data, with a count of what you found | core, then stretch |
| D2 | Brief coverage | Every sentence of my real 302A brief is classified as checkable, cannot check (with reason) or needs clarification. **100% classified, 0 silent choices.** The checkable ones become checks | stretch |
| D3 | Evidence gate | **0 comments without a number returned by code**, measured by a script over every output | core |
| D4 | Accuracy | An independent recompute (a second script reading the raw data, not the product's code) agrees with the product on **≥98%** of at least 40 room verdicts sampled across versions. Every disagreement explained | core |
| D5 | Tests | The 8 required cases with pass definitions **committed before the first scored run** (the git timestamp proves it). Baseline must show real failures; all-green at baseline means the tests are too easy, so harden them. Plus 2 extra-credit cases. Plus a regression test for every past failure in the Nov 9 feasibility runs | core |
| D6 | Run investigation | The known failure, "at least 11 m² clear" refused after 73 s on Nov 9, reproduced on today's stack. Full annotated trace (prompt, raw model output, tool calls, timings) and a diagnosis that is not "it hallucinated" | core |
| D7 | Experiments | Experiment 1: a prompt rule. Experiment 2: a `convert_units` tool, so code does the arithmetic. Each has a hypothesis written first, the exact diff, a retest on all cases plus the regression suite, regressions listed, and a keep, revise or revert decision | core |
| D8 | Models | Both experiments re-run on **≥3 local models** across the Mac and the PC, as one table | stretch |
| D9 | Speed | The T2 case in **under 10 s** (was 73 s). The full semester history reviewed in **under 10 minutes** on local hardware. Both measured | stretch |
| D10 | North Star | "Findings fixed in the next version", computed across the real history, with a counter-metric: the share of comments a person marks wrong. Be honest that history can show a finding *disappeared*, not that it disappeared *because of a comment*. Name the proxy as a proxy | core |
| D11 | Journey | One command reviews a version, one diffs two versions, one prints the semester timeline. Output: a Markdown report, a PNG plan with flagged rooms marked, and one static offline HTML timeline. `demo.sh` runs all of it from a fresh copy in **under 5 minutes**, offline, with no paid service | core (HTML is stretch) |
| D12 | Small enough to explain | The product core (excluding tests, evals and the extraction scripts) in **under 700 lines of plain Python**, standard library plus at most two packages. I have to explain every part live | core |
| D13 | Memo evidence pack | A draft memo in the rubric's 4-section structure plus the Extra Credit subsection. Every claim links to a file in `runs/`. I rewrite it in my own voice | core |
| D14 | Interview prep | `teach-me.md`: one page on how an input becomes an output, in plain English with no diagram sprawl. Then 25 likely questions across the rubric's 9 dimensions, each answered with a link to evidence. Then what I say if the live demo fails | core |
| D15 | Real users | A 15-minute marking sheet for my two studio partners on Tue Dec 8: they mark each comment on my v54 → v55 review as right, wrong, or "would change the design". You prepare it; I run it. Load none of their files | core |

## The two AI capabilities (say exactly this in the memo)
1. **Tool use.** The model only turns language into a check spec. It has three tools: `run_check`, `convert_units` and `ask_clarification`. Code does all measuring and arithmetic. This is my thesis, and the answer to "isn't this a wrapper?"
2. **Persistent state.** A version store holds checks, comments and measurements per version, and a diff runs across versions.

Evals and logging are required, but they don't count as capabilities.

## Order of work and checkpoints (PT)
0. **First 20 minutes: a lucidity check.** Write `PLAN.md` (≤15 lines): how insane is this, the realistic ceiling, the 20% version, and what you cut first if time runs short. Then write the done check into Linear issue **ZOH-23** before any build work.
1. **By Mon Dec 7, 12:00 (measure first).** Count what exists: versions, check files, model inputs. The decision file says 186 check files; I count 17 under `checks/bedrooms/`, so find out which is right. Build the independent answer key (D4). Write and commit the 8 pass definitions, then tag `capstone-pass-defs`.
2. **By Mon Dec 7, 18:00.** The core product and the baseline run. Tag `capstone-baseline`.
3. **By Mon Dec 7, 23:59.** D6 investigation, then experiments 1 and 2, with retests. Tag `capstone-exp1` and `capstone-exp2`. **The rubric minimum is now complete.**
4. **Tue Dec 8, until 18:00.** Stretch items (D1 full, D2, D8, D9, HTML timeline), then D13, D14 and D15.
5. **Tue Dec 8, 22:00: hard stop.** Run `verify_all.py` and paste its full output into ZOH-23. Write `HANDOFF.md`.

If any stretch item blocks you for more than 90 minutes, log it in `PROGRESS.md` and move on. At each checkpoint, append to `PROGRESS.md`: what changed, the numbers, what's next. I'll be reading it from my phone.

**Independent review at two gates:** after the pass definitions (before the baseline), and on the final evidence pack. Use Codex:
```
codex exec -m gpt-6.2-astra --config model_reasoning_effort="xhigh" --dangerously-bypass-approvals-and-sandbox "<prompt>"
```
Keep that prompt's wording neutral: "verify correctness", "find defects", "check these claims against the files". Fix what it finds, or record why not.

## Hard rules (these override boldness)
- **`~/projects/Fall 2026/302A/` is read-only.** Another agent session is working there right now and the final review is Dec 9. Copy or derive what you need into this folder. Never open a `.3dm` in Rhino. If you need geometry, read saved files with `rhino3dm`.
- **Write only inside `~/projects/Fall 2026/TAC 376/capstone/slice-b/`.** That folder is inside the `~/projects/Fall 2026` git repo, which has thousands of unrelated uncommitted changes. Commit only this path:
  ```
  git -C "<HOME>/projects/Fall 2026" add -- "TAC 376/capstone/slice-b"
  git -C "<HOME>/projects/Fall 2026" commit -m "<message>" -- "TAC 376/capstone/slice-b"
  ```
  Never `add -A`, switch branches, stash, reset, check out or clean. Never delete `.git/index.lock`; if it exists, wait and retry.
- **Use only my own 302A data.** My partners' and classmates' files are private: don't read them.
- **No paid service in the product path.** The product runs on local models only:
  - Mac: llama-swap at `http://127.0.0.1:8080/v1`, with `mlx-community/Qwen3.8-27B-4bit` (loads on demand) and others.
  - PC: Ollama at `http://desktop-zt:11434`, with `hf.co/unsloth/Qwen3.8-27B-GGUF:Q8_0`, `gemma4:12b-it-qat`, `gpt-oss:20b`, `qwen3.8-flash-next:ud-q4_k_xl`.
  - Frontier models (you, Codex) build and review the product; they never run inside it.
- **Never invent a result.** Every number in the memo comes from a logged run in `runs/`. The course says not to write a fictional testing story after the fact; real mistakes and dead ends are the best material, so keep them.
- **No persona agents** that "play a blind child". Research shows those simulations lower how capable people judge blind people to be (`strategy-lab/2026-12-06-apple-i-deep-dive/12-round4-occupant-convergence.md`).
- **No outreach, no posting, no Supaclass submission, and no new GitHub repo.** Write `export-share.sh`, which builds a clean zip of this folder only, so I can decide where to host it for the memo's link.
- **Linear:** ZOH-23 is this build. Comment with evidence at each checkpoint, and mark it Done only with `verify_all.py`'s output pasted in.

## Read first
- `~/projects/strategy-lab/2026-12-06-apple-i-deep-dive/17-decision.md`, section "Capstone plan, Dec 7–8 (slice B)".
- `~/projects/strategy-lab/2026-12-03-capstone-deep-dive/claude-code-opus-5-5.md`, §6 "The Dec 9 slices": the T1–T8 table and slice B.
- `~/projects/Fall 2026/TAC 376/`: `STATE.md`, `AGENTS.md`, `CONTEXT.md`, the rubric and extra credit in `notion/2026-11-17-capstone-project.md`, the instructor's rules in `mindscribe/2026-11-16-course-clarifications.md`, and my 100/100 proposal in `capstone/proposal/`.
- `capstone/feasibility-2026-11-09/test-B/` (`harness.py`, `extra.py`, `results_*.json`): the starting compiler, executor and scorer, plus the Nov 9 failures.
- `~/projects/Fall 2026/302A/P3/massing/<date>-v<N>/`: versioned checks and model inputs. Read-only.

## When you finish
Reply in 10 lines or fewer:
- **Changed:** what you built.
- **Evidence:** `verify_all.py`'s output.
- **Not done:** which stretch items missed, and why.
- **Needs your decision:** anything I have to choose.
- How many tokens you used, if Antigravity tells you.

---
**One-line goal to type after `/goal`:**
`Build First Occupant slice B by executing <HOME>/projects/Fall 2026/TAC 376/capstone/slice-b/BRIEF.md completely. Keep going until verify_all.py passes every core item and as many stretch items as possible, or until the Tue Dec 8 22:00 PT hard stop.`
