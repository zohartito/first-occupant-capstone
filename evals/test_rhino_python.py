"""Rhino 8 runs scripts with its own Python 3.9, so what the Rhino script imports must not need a newer one.

    python3 evals/test_rhino_python.py

On a Mac where Rhino has installed the script's packages, the script is also started with that Python.
"""
from __future__ import annotations

import ast
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "rhino" / "first_occupant_rhino.py"
IMPORTED = [SCRIPT, ROOT / "model_settings.py", ROOT / "routes.py", ROOT / "egress.py", *sorted((ROOT / "first_occupant").glob("*.py")), *sorted((ROOT / "extract").glob("*.py"))]
sys.path.insert(0, str(ROOT))


def _or_none(tree: ast.AST) -> list[int]:
    """The lines with "X | None" in code that runs. In an annotation it is only text, because of `from __future__ import annotations`."""
    notes = {id(part) for node in ast.walk(tree) for note in (getattr(node, "annotation", None), getattr(node, "returns", None)) if note for part in ast.walk(note)}
    return [node.lineno for node in ast.walk(tree) if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr) and id(node) not in notes
            and any(isinstance(side, ast.Constant) and side.value is None for side in (node.left, node.right))]


def test_nothing_needs_a_newer_python() -> None:
    for path in IMPORTED:
        tree = ast.parse(text := path.read_text(), feature_version=(3, 9))
        assert "def " not in text or "from __future__ import annotations" in text, path.name
        assert not (lines := _or_none(tree)), f"{path.name}, line {lines}: Python 3.9 stops at \"X | None\" outside an annotation"


def test_the_script_starts_with_rhinos_own_python() -> None:
    rhinos = Path.home() / ".rhinocode" / "py39-rh8"
    packages = next((p for p in rhinos.glob("site-envs/default-*") if (p / "shapely").exists() and (p / "rhino3dm").exists()), None)
    if not packages: print("     (Rhino 8 hasn't installed the script's packages here, so it was not started)"); return
    done = subprocess.run([str(rhinos / "python3.9"), "-B", str(SCRIPT), "--help"], capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(packages)})
    assert done.returncode == 0 and "--headless-3dm" in done.stdout, done.stderr[-600:]


def test_reports_stay_out_of_this_public_repo() -> None:
    from rhino.first_occupant_rhino import REPORTS
    assert ROOT not in REPORTS.resolve().parents, REPORTS


def main() -> int:
    failed = 0
    for name, test in [(n, f) for n, f in globals().items() if n.startswith("test_")]:
        try: test(); print(f"PASS {name}")
        except Exception as err: failed += 1; print(f"FAIL {name}: {type(err).__name__} {err}")
    print(f"{'FAIL' if failed else 'PASS'}: {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
