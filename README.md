# First Occupant

First Occupant checks a housing model against rules written in plain English. A local AI turns the rule into a check, and plain Python measures the Rhino model. Nothing goes to the cloud.

It is a capstone project for TAC 376 at USC, and it reads the saved versions of P3, a housing project from the 302A studio. With a settings file it reads [another model](#another-model).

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

## Another model

Another Rhino model needs a settings file and no change to the code. `models/example.json` is one for a made-up model, with a note at each setting. P3's own is `models/p3.json`.

1. **Copy the example** next to your model and change it: what the model's file is called, the buildings, the height of each floor (the ground floor is 1), and the names of your layers. Leave out what your model doesn't have.
2. **Outline the rooms in Rhino.** Draw one closed curve per room, at the height of its floor and along the inner faces of its walls, all on the layer you named under `rooms`. It may be a little larger than the room, up to the middle of the walls, but never smaller. The curve's name says the home and the room, such as `North 101 - Bedroom`.
3. **Save the model** with the layers of the building switched on, and start the app:

```bash
FIRST_OCCUPANT_SETTINGS=path/to/settings.json python3 workbench_simple.py --port 8779
```

This needs the packages in `requirements.txt` as well. The app names what is wrong in a settings file when it starts. Start it again after you change the file.

- **Sizes come from the walls, not from your outline.** What walls, doors and windows take of it, 4 ft above the floor, is not counted. A wall or column on a layer that the settings don't name isn't seen, so name them all. A doorway or a window bay counts when your outline goes into it. A room is measured only when nearly all of its outline has a wall, a door or a window beside it. A door that is drawn standing open takes nothing away.
- **Draw walls and fixed furniture as solids, and furniture closed.** Where one is only a line, the room or its free floor area is not measured. A wardrobe needs its doors, or a closed box around it. When one is drawn as boards with an open front, the free floor area is not measured, and neither is whether a bed fits.
- **What the model or its settings lack is not measured, and never passes a rule.** The reason is under the version on the screen. A home without a single outline is unknown to the app, so compare the number of homes with yours.
- **An outline that can't be told apart stops the reading**, for example one without a name, two with the same name, or a laundry that could be a home's own or the shared one. The screen says which.
- **The height** goes from `ground` up to the highest solid thing the model shows, and the screen says what that is. Name the layers of trees, neighbors and people under `leave_out`. When a line, something hidden or a bent roof without its mesh may be higher, the height is not measured.
- **A rule can name a building, a floor or a home size.** Write a building's name as the settings do: "in North", "the North building" or "North must". "North bedrooms" could also mean the side they face, so the app asks. A rule can't name one home or the main bedroom, and there is no total for one building alone. Elevators, exits, open space and ways to the street are measured in P3 only.

What the app measures in another model, and how you judge it, is kept in `~/.first-occupant/models`. Git ignores all other settings files in `models/`, because this repository is public.

## Other ways to use it

| | |
|---|---|
| Classic screen, with the AI's steps and the test boards | `python3 workbench.py` |
| Command line | `python3 -m first_occupant review --version v55 --rule "No building may be taller than 75 feet."` |
| Tools for another AI app (MCP) | `python3 mcp_server.py` |
| Inside Rhino 8 | Run `rhino/first_occupant_rhino.py` in the script editor. It checks the open model as it was last saved and never changes it. The first run installs its packages, and the reports go to `~/.first-occupant/rhino`. |

## Check the code

```bash
python3 evals/run_checks.py
```

This runs every test in about half a minute, and GitHub runs it on each pull request. `--ai` adds the one test that asks the local AI. The 88 saved questions in `evals/*pass_definitions.json` are the capstone's exam. They have since been used to improve the app, so they no longer show how it does on rules it has never seen.

## What is where

- `first_occupant/`: reading the rule, measuring, and wording the answer
- `extract/`: measuring a Rhino model
- `models/` and `model_settings.py`: what describes a model, in one settings file for each
- `data/versions/`: what was measured in v6 to v55
- `evals/`: tests and the exam
- `runs/`, `reviews/`, `memo/` and the other `.md` files: the record of the capstone as handed in on December 9, 2026

The studio brief is course material, so its text is not in the current files. Only the 14 requirement lines that became checks are still quoted.
