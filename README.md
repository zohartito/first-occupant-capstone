# First Occupant

First Occupant checks a housing model against rules written in plain English. A local AI turns the rule into a check, and plain Python measures the Rhino model. Nothing goes to the cloud.

It is a capstone project for TAC 376 at USC, and it reads the saved versions of P3, a housing project from the 302A studio.

## Use it

You need Python 3.11 and a local AI server at `http://127.0.0.1:8080` that serves `mlx-community/Qwen3.8-27B-4bit`. To use another one, such as Ollama, add `--endpoint` and `--model`. The app only talks to this computer or your own Tailscale network.

```bash
python3 workbench_simple.py
```

The screen opens at `http://127.0.0.1:8778`. Pick a version, type a rule, and read the answer. The rooms that fail are red in the 3D view, and you can compare the version with an earlier one. The project's own requirements are checked as soon as a version is on screen, without the AI.

You judge each room it finds: right, wrong, I'll change it, or I accept it. A "wrong" also becomes a test that the app must not find it again. Press the same button again to take a mark back.

## What it can check

- **Bedrooms and playrooms:** floor area, the shorter and longer side, and whether a queen bed or two single beds fit. A rule can cover all of them, or only one building, floor, home size, the micro bedrooms, or the rooms of a certain size ("bedrooms over 140 sf must be 12 ft wide").
- **The project:** homes and home types, height, elevators, exit stairs, trash, mail, laundry and bike rooms, education and amenity space, open space, the longest walk to an elevator, and how many homes have a clear way to the elevator and the street.

A question works too: "Which bedrooms on level 3 are under 130 square feet?" When a sentence states no limit ("big enough"), the app asks for one. It never picks a limit itself.

It says so when it can't check something, such as windows, ceilings, noise, bathrooms or an average over many rooms.

Plain code reads every rule a second time. When its reading differs from the AI's, the AI looks at the rule again. If it keeps its check and the two give different answers, the app picks neither: it shows what each reading comes to and asks which one you mean. When a limit is left out, it says that only part of the rule was checked.

Open space is a share of the net floor area, not of the site. Sizes are measured inside the finished walls unless the rule says otherwise.

## New versions

While the screen is open, the app looks for finished models that it hasn't read, measures them in the background (about 20 seconds each) and moves to the newest. It only reads them. This needs the packages in `requirements.txt`:

```bash
pip install -r requirements.txt
```

It looks in `~/projects/Fall 2026/302A/P3/massing`, or in the folder named by `FIRST_OCCUPANT_MODELS`. Each version is a folder that ends in its number, with `rhino/P3_MODEL_V73_ZT.3dm` and `build/variants/v73/v7_input.json` inside. The measurements go to `~/.first-occupant/versions`, not into this repository, which holds v6 to v55.

## Other ways to use it

| | |
|---|---|
| Classic screen, with the AI's steps and the test boards | `python3 workbench.py` |
| Command line | `python3 -m first_occupant review --version v55 --rule "No building may be taller than 75 feet."` |
| Tools for another AI app (MCP) | `python3 mcp_server.py` |
| Rhino 8 script editor | `rhino/first_occupant_rhino.py`. Tested outside Rhino only. |

## Check the code

```bash
python3 evals/run_checks.py
```

This runs every test in a few seconds, and GitHub runs it on each pull request. `--ai` adds the one test that asks the local AI. The 88 saved questions in `evals/*pass_definitions.json` are the capstone's exam. They have since been used to improve the app, so they no longer show how it does on rules it has never seen.

## What is where

- `first_occupant/`: reading the rule, measuring, and wording the answer
- `extract/`: measuring a Rhino model
- `data/versions/`: what was measured in v6 to v55
- `evals/`: tests and the exam
- `runs/`, `reviews/`, `memo/` and the other `.md` files: the record of the capstone as handed in on December 9, 2026

The studio brief is course material, so its text is not in the current files. Only the 14 requirement lines that became checks are still quoted.
