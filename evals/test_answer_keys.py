"""The frozen answer keys differ from today's measurements only for the rooms listed in remeasured_rooms.json.

Run: python3 evals/test_answer_keys.py
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B))

from evals.remeasured import ROOMS, failing, key_today, room_keys
from first_occupant.store import load_version_data

FILES = [SLICE_B / "evals/pass_definitions.json", *sorted((SLICE_B / "evals").glob("heldout*_pass_definitions.json"))]
KEYS = [(path.name, *key) for path in FILES for key in room_keys(json.loads(path.read_text()))]


def test_every_listed_size_is_what_the_version_holds_today() -> None:
    for version, rooms in ROOMS.items():
        now = {r["id"]: r for r in load_version_data(version)["rooms"]}
        for room, sizes in rooms.items():
            for metric, (_, today) in sizes.items(): assert now[room][metric] == today, (version, room, metric, now[room][metric], today)


def test_with_the_old_sizes_put_back_every_key_is_exactly_as_written() -> None:
    before = {}
    for version in {v for _, v, *_ in KEYS}:
        data = copy.deepcopy(load_version_data(version))
        for r in data["rooms"]: r.update({metric: then for metric, (then, _) in ROOMS.get(version, {}).get(r["id"], {}).items()})
        before[version] = data
    for name, version, spec, truth in KEYS:
        assert failing(spec, before[version]) == set(truth["failing_ids"]), (name, version, spec)


def test_the_exam_scores_against_todays_sizes() -> None:
    moved = 0
    for name, version, spec, truth in KEYS:
        today = key_today(truth, version, spec)
        assert set(today["failing_ids"]) == failing(spec, load_version_data(version)) and today["fail"] == len(today["failing_ids"]), (name, version, spec)
        moved += today["failing_ids"] != sorted(truth["failing_ids"])
    assert 0 < moved < len(KEYS), (len(KEYS), moved)


def main() -> int:
    failed = 0
    for name, test in [(n, t) for n, t in globals().items() if n.startswith("test_")]:
        try: test()
        except Exception as err: failed += 1; print(f"FAIL {name}: {type(err).__name__} {str(err)[:600]}")
        else: print(f"PASS {name}")
    print(f"{'PASS' if not failed else 'FAIL'}: {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
