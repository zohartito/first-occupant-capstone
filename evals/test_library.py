"""New model saves are found and read by themselves. A stand-in does the reading, so no model is opened here.

    python3 evals/test_library.py
"""
from __future__ import annotations

import ast
import fcntl
import json
import os
import sys
import tempfile
import time
from importlib.util import find_spec
from pathlib import Path

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B))

from first_occupant import store
from first_occupant.library import READER, Library, all_versions, read_model
from first_occupant.store import DEFAULT_DATA_DIR, load_version_data


class Shelf:
    """A massing folder and a home folder for one test, and a reader that copies v55's numbers under the new name."""

    def __init__(self, *versions: str, settle_s: float = 0) -> None:
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
        self.models, self.home, self.settle_s, self.read, self.broken, self.during = self.root / "massing", self.root / "home" / "versions", settle_s, [], {}, None
        self.models.mkdir()
        for v in versions: self.save(v)

    def __enter__(self) -> "Shelf":
        self.kept, store.READ_HERE = store.READ_HERE, self.home; return self

    def __exit__(self, *_: object) -> None:
        store.READ_HERE = self.kept; self.tmp.cleanup()

    def save(self, version: str, text: str = "a model", folder: str | None = None, name: str | None = None) -> Path:
        d = self.models / (folder or f"2026-12-20-{version}")
        for sub in ("rhino", f"build/variants/{version}"): (d / sub).mkdir(parents=True, exist_ok=True)
        (d / f"build/variants/{version}/v7_input.json").write_text("{}")
        model = d / "rhino" / (name or f"P3_MODEL_{version.upper()}_ZT.3dm"); model.write_text(text)
        return model

    def library(self) -> Library:
        def reader(version: str, out: Path) -> None:
            self.read.append(version)
            if self.during: self.during()
            if version in self.broken: raise RuntimeError(self.broken[version])
            data = json.loads((DEFAULT_DATA_DIR / "v55.json").read_text()); data.update(version=version, date="2026-12-20")
            out.write_text(json.dumps(data))
        return Library(self.home, self.models, reader=reader, settle_s=self.settle_s)


def names() -> list[str]: return [row["version"] for row in all_versions()]


def test_every_version_newer_than_the_shipped_ones_is_read_newest_first() -> None:
    with Shelf("v12", "v55", "v56", "v73", "v60") as shelf:
        shelf.save("v73", folder="2026-12-23-v73-studies"); shelf.save("v61", name="P3_MODEL_V61_OPTION_B_ZT.3dm"); (shelf.models / "notes").mkdir()
        lib = shelf.library(); lib.check()
        assert shelf.read == ["v73", "v60", "v56"], shelf.read
        assert names()[-4:] == ["v55", "v56", "v60", "v73"] and len(names()) == len(set(names())) == 54, names()[-6:]
        assert load_version_data("v73")["version"] == "v73" and all_versions()[-1]["date"] == "2026-12-20" and all_versions()[-1]["bedrooms_count"] == 58
        assert lib.status() == {"reading": None, "waiting": [], "notes": []}, lib.status()


def test_a_version_is_read_again_only_when_it_changed() -> None:
    with Shelf("v72", "v73") as shelf:
        shelf.library().check(); shelf.library().check()
        assert shelf.read == ["v73", "v72"], shelf.read
        shelf.save("v72", "a longer model"); shelf.library().check()
        assert shelf.read == ["v73", "v72", "v72"], shelf.read
        later = shelf.library(); later.reader_mark = "a new way of measuring"; later.check()
        assert shelf.read[3:] == ["v73", "v72"], shelf.read


def test_a_change_in_any_file_that_measures_reads_the_models_again() -> None:
    """The mark on a saved version is made from the reader's files. Each file of this app that the reader loads has to be one of them."""
    needed, left = set(), {SLICE_B / "extract" / "extract_versions.py"}
    while left:
        needed.add(path := left.pop())
        named = {n for node in ast.walk(ast.parse(path.read_text())) for n in ([a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) else [])}
        left |= {p for n in named if (p := SLICE_B / (n.replace(".", "/") + ".py")).is_file()} - needed
    assert needed == set(READER), {p.name for p in needed ^ set(READER)}


def test_two_open_copies_that_measure_differently_do_not_take_turns_for_ever() -> None:
    with Shelf("v72", "v73") as shelf:
        old, new = shelf.library(), shelf.library(); new.reader_mark = "another way of measuring"
        for _ in range(3): old.check(); new.check()
        assert shelf.read == ["v73", "v72"] * 2, shelf.read
        shelf.save("v73", "a longer model")
        for _ in range(3): old.check(); new.check()
        assert shelf.read == ["v73", "v72"] * 2 + ["v73"] * 2, shelf.read


def test_a_model_still_being_saved_is_left_alone() -> None:
    with Shelf("v72", "v73", settle_s=120) as shelf:
        old = time.time() - 600
        for f in shelf.models.rglob("2026-12-20-v72/**/*.*"): os.utime(f, (old, old))
        for f in (shelf.models / "2026-12-20-v72").rglob("*"): os.utime(f, (old, old))
        lib = shelf.library(); lib.check()
        assert shelf.read == ["v72"], shelf.read
        assert lib.status()["waiting"] == ["v73"] and lib.status()["notes"] == ["v73 was saved a moment ago. It is read once it has not changed for 2 minutes."], lib.status()


def test_a_model_that_changes_while_it_is_read_is_read_again() -> None:
    with Shelf("v73") as shelf:
        shelf.during = lambda: shelf.save("v73", "a much longer model than before") if len(shelf.read) == 1 else None
        lib = shelf.library(); lib.check()
        assert "v73" not in names() and lib.status()["waiting"] == ["v73"], lib.status()
        lib.check(); assert "v73" in names() and shelf.read == ["v73", "v73"]


def test_one_that_cannot_be_read_is_named_and_does_not_stop_the_others() -> None:
    with Shelf("v71", "v72", "v73") as shelf:
        shelf.broken["v72"] = "it has no saved floor data"
        lib = shelf.library(); lib.check(); lib.check()
        assert shelf.read == ["v73", "v72", "v71"] and names()[-2:] == ["v71", "v73"], (shelf.read, names()[-3:])
        assert lib.status()["notes"] == ["v72 could not be read: it has no saved floor data."] and lib.status()["waiting"] == [], lib.status()
        shelf.broken.clear(); shelf.save("v72", "mended"); lib.check()
        assert lib.status()["notes"] == [] and names()[-3:] == ["v71", "v72", "v73"], lib.status()


def test_a_damaged_model_is_called_damaged() -> None:
    if missing := [m for m in ("numpy", "rhino3dm", "shapely") if find_spec(m) is None]: return print(f"     (skipped: this Python has no {', '.join(missing)})")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "2026-12-25-v98"
        for name, text in (("rhino/P3_MODEL_V98_ZT.3dm", "not a model"), ("build/v7_input.json", '{"homes": []}')):
            (folder / name).parent.mkdir(parents=True); (folder / name).write_text(text)
        try: read_model("v98", Path(tmp) / "v98.json", Path(tmp))
        except RuntimeError as err: assert str(err) == "its model file is damaged, or was not saved completely", err
        else: raise AssertionError("a damaged model was read")


def test_a_newer_folder_without_a_model_is_mentioned() -> None:
    with Shelf("v73") as shelf:
        for v in ("v68", "v74"): (shelf.models / f"2026-12-24-{v}" / "rhino").mkdir(parents=True)
        lib = shelf.library(); lib.check()
        assert lib.status()["notes"] == ["v74 has a folder but no finished model yet."], lib.status()


def test_a_computer_without_the_models_is_left_as_it_is() -> None:
    with Shelf() as shelf:
        lib = Library(shelf.home, shelf.root / "nowhere", reader=lambda *_: None); lib.start(every_s=0.01); time.sleep(0.05); lib.stop()
        assert not shelf.home.parent.exists() and lib.status() == {"reading": None, "waiting": [], "notes": []}, lib.status()
        assert names()[-1] == "v55" and len(names()) == 51


def test_two_open_apps_do_not_read_the_same_model() -> None:
    with Shelf("v73") as shelf:
        shelf.home.mkdir(parents=True)
        with (shelf.home / "reading.lock").open("w") as other:
            fcntl.flock(other, fcntl.LOCK_EX)
            lib = shelf.library(); lib.check(); assert shelf.read == [] and lib.status()["waiting"] == ["v73"], (shelf.read, lib.status())
        lib.check(); assert shelf.read == ["v73"]


def test_it_works_in_the_background_and_says_what_it_is_doing() -> None:
    with Shelf("v72", "v73") as shelf:
        seen: list[dict] = []; lib = shelf.library(); shelf.during = lambda: seen.append(lib.status())
        lib.start(every_s=0.01)
        for _ in range(200):
            if names()[-2:] == ["v72", "v73"]: break
            time.sleep(0.01)
        lib.stop()
        assert [(s["reading"], s["waiting"]) for s in seen] == [("v73", ["v72"]), ("v72", [])], seen


def test_a_shipped_version_wins_over_a_copy_at_home() -> None:
    with Shelf() as shelf:
        shelf.home.mkdir(parents=True); (shelf.home / "v55.json").write_text(json.dumps({"version": "v55", "rooms": []}))
        assert len(load_version_data("v55")["rooms"]) == 68
        try: load_version_data("v73")
        except FileNotFoundError as err: assert "v73" in str(err)
        else: raise AssertionError("a version nobody has was loaded")


def test_a_folder_that_cannot_be_opened_is_said_and_nothing_breaks() -> None:
    with Shelf("v73") as shelf:
        lib = shelf.library(); shelf.models.chmod(0)
        try:
            lib.start(every_s=0.01); time.sleep(0.1)
            assert lib.status() == {"reading": None, "waiting": [], "notes": ["The folder with your models could not be looked at: Permission denied."]}, lib.status()
        finally: shelf.models.chmod(0o755)
        until = time.time() + 5
        while names()[-1] != "v73" and time.time() < until: time.sleep(0.02)
        lib.stop()
        assert names()[-1] == "v73" and lib.status()["notes"] == [], lib.status()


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
