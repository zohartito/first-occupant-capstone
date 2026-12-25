"""New saves of the model, read by themselves (<=250 lines).

Whatever the folder with the models holds that is newer than the versions shipped with this repo is measured by extract/extract_versions.py in a process
of its own, one model at a time and newest first, and kept in the home folder. The models are only read, never changed. model_settings.py knows how
their files are called.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from importlib.util import find_spec
from pathlib import Path
from typing import Any, Callable

from model_settings import SETTINGS

from . import store
from .regressions import atomic_write_json
from .store import DEFAULT_DATA_DIR, version_sort_key

SLICE_B = Path(__file__).resolve().parent.parent
MODELS = SETTINGS.folder
READER = (SLICE_B / "extract" / "extract_versions.py", SLICE_B / "model_settings.py", SLICE_B / "routes.py", SLICE_B / "egress.py")


def _rows(folder: Path) -> list[dict[str, Any]]:
    index = folder / "index.json"
    return json.loads(index.read_text()).get("versions", []) if index.exists() else [{"version": p.stem} for p in folder.glob("v*.json")]


def all_versions(data_dir: Path = DEFAULT_DATA_DIR) -> list[dict[str, Any]]:
    """The shipped versions and the ones read on this computer, oldest first."""
    rows = _rows(data_dir)
    if data_dir == DEFAULT_DATA_DIR: rows += [r for r in _rows(store.READ_HERE) if r["version"] not in {s["version"] for s in rows}]
    return sorted(rows, key=lambda r: version_sort_key(r["version"]))


def read_model(version: str, out: Path, models: Path = MODELS) -> None:
    """Measure one saved model into `out`. Raises with the reason, in plain words."""
    if missing := [name for name in ("rhino3dm", "shapely", "numpy") if find_spec(name) is None]:
        raise RuntimeError(f"this Python is missing {' and '.join(missing)}")
    run = subprocess.run([sys.executable, str(READER[0]), "--only", version, "--out", str(out)], capture_output=True, text=True, timeout=600,
                         env={**os.environ, "FIRST_OCCUPANT_MODELS": str(models), "FIRST_OCCUPANT_SETTINGS": str(SETTINGS.path)})
    if run.returncode: raise RuntimeError((run.stderr.strip().splitlines() or ["the reader stopped without a reason"])[-1])


class Library:
    """Looks for new models while the app is open. `status()` is what the screen shows about it."""

    def __init__(self, folder: Path | None = None, models: Path = MODELS, *, reader: Callable[[str, Path], None] | None = None, settle_s: float = 120) -> None:
        self.folder, self.models, self.settle_s = folder or store.READ_HERE, models, settle_s
        self.reader = reader or (lambda version, out: read_model(version, out, models))
        self.reader_mark = hashlib.sha256(b"".join(p.read_bytes() for p in (*READER, SETTINGS.path))).hexdigest()[:12]  # other settings measure differently too
        self.reading: str | None = None
        self.failed: dict[str, tuple[str, str]] = {}  # version: (the save that failed, why)
        self._read_here: set[tuple[str, str]] = set()  # an open copy that measures differently may write over one: the two must not take turns for ever
        self._stop = threading.Event()

    # ---------- what is on disk ----------
    def _found(self) -> tuple[dict[str, tuple[Path, ...]], str | None]:
        """Each finished model newer than the shipped versions with the list of its homes, if it has one, and a newer folder that has no model yet."""
        shipped = max((version_sort_key(r["version"]) for r in _rows(DEFAULT_DATA_DIR)), default=(-1, ""))
        saves, begun = SETTINGS.saves(self.models)
        models = {v: (s.model, *SETTINGS.places(SETTINGS.files.get("home_list", ()), s)) for v, s in saves.items() if version_sort_key(v) > shipped}
        newest = max((v for v in (*models, *begun) if version_sort_key(v) > shipped), key=version_sort_key, default=None)
        return models, newest if newest not in models else None

    def _stamp(self, files: tuple[Path, ...]) -> str:
        return " ".join([self.reader_mark, *(f"{s.st_size}-{s.st_mtime_ns}" for s in (p.stat() for p in files))])

    def _todo(self) -> tuple[list[tuple[str, tuple[Path, ...], str]], list[str], str | None]:
        """The models to read, newest first, those saved too recently to touch, and a folder still without a model."""
        found, unfinished = self._found()
        have = {r["version"]: r.get("stamp") for r in _rows(self.folder)}
        ready, fresh = [], []
        for version in sorted(found, key=version_sort_key, reverse=True):
            stamp = self._stamp(found[version])
            if stamp in (have.get(version), self.failed.get(version, ("",))[0]) or (version, stamp) in self._read_here: continue
            if time.time() - max(p.stat().st_mtime for p in found[version]) < self.settle_s: fresh.append(version)
            else: ready.append((version, found[version], stamp))
        return ready, fresh, unfinished

    # ---------- reading ----------
    def check(self) -> None:
        """Read everything new, unless another open app is already doing that."""
        if not self._todo()[0]: return
        self.folder.mkdir(parents=True, exist_ok=True)
        with (self.folder / "reading.lock").open("w") as lock:
            try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError: return
            tried: set[str] = set()
            while not self._stop.is_set() and (left := [t for t in self._todo()[0] if t[0] not in tried]):
                tried.add(left[0][0]); self._read(*left[0])

    def _read(self, version: str, files: tuple[Path, ...], stamp: str) -> None:
        part = self.folder / f".{version}.part"
        self.reading = version
        try:
            self.reader(version, part)
            data = json.loads(part.read_text())
            if self._stamp(files) != stamp: return  # saved again meanwhile, so the next look reads that one
            row = {k: data.get(k) for k in ("version", "date", "source_dir", "source_model", "bedrooms_count", "playrooms_count", "bedrooms_under_120_clear")}
            part.replace(self.folder / f"{version}.json")
            rows = [r for r in _rows(self.folder) if r["version"] != version] + [{**row, "max_height_ft": data["building"].get("max_height_ft"), "d_trash_sf": data["building"].get("d_trash_sf"), "stamp": stamp}]
            atomic_write_json(self.folder / "index.json", {"versions": sorted(rows, key=lambda r: version_sort_key(r["version"]))})
            self.failed.pop(version, None); self._read_here.add((version, stamp))
        except Exception as err: self.failed[version] = (stamp, str(err).rstrip(".") or type(err).__name__)
        finally: self.reading = None; part.unlink(missing_ok=True)

    # ---------- while the app is open ----------
    def start(self, every_s: float = 30) -> None:
        def look() -> None:
            while not self._stop.is_set():
                try: self.check()
                except OSError: pass  # the folder moved while it was being looked at: look again next time
                self._stop.wait(every_s)
        threading.Thread(target=look, daemon=True).start()

    def stop(self) -> None: self._stop.set()

    def status(self) -> dict[str, Any]:
        try: return self._status()
        except OSError as err: return {"reading": self.reading, "waiting": [], "notes": [f"The folder with your models could not be looked at: {err.strerror or err}."]}

    def _status(self) -> dict[str, Any]:
        ready, fresh, unfinished = self._todo()
        notes = [f"{v} was saved a moment ago. It is read once it has not changed for {self.settle_s / 60:g} minutes." for v in fresh]
        found = self._found()[0]
        notes += [f"{v} could not be read: {why}." for v, (stamp, why) in sorted(self.failed.items(), key=lambda kv: version_sort_key(kv[0])) if v in found and self._stamp(found[v]) == stamp]
        if unfinished: notes.append(f"{unfinished} has a folder but no finished model yet.")
        elif not found and not all_versions(): notes.append(f"There is no model called {'/'.join(filter(None, map(SETTINGS.files.get, ('version_folder', 'model'))))} in {self.models}.")
        return {"reading": self.reading, "waiting": [v for v, *_ in ready if v != self.reading] + fresh, "notes": notes}
