"""Run every check of the project at the same time: the evals/test_*.py files and verify_all.py.

python3 evals/run_checks.py        everything that needs neither the local AI nor the P3 models (about half a minute)
python3 evals/run_checks.py --ai   also the one that asks the local AI about a real model (about a minute)
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NEEDS_AI = "test_r5_parity_and_mcp.py"
FOR_P3 = {k: v for k, v in os.environ.items() if k != "FIRST_OCCUPANT_SETTINGS"}  # the tests are about P3, whatever model this window was set up for
KEEPS_RECEIPTS = ("test_learning_loop.py", NEEDS_AI)  # without the flag these two write their result into runs/


def run(script: Path) -> tuple[Path, int, float, list[str]]:
    start = time.time()
    done = subprocess.run([sys.executable, str(script), *(["--no-write-receipt"] if script.name in KEEPS_RECEIPTS else [])], cwd=ROOT, env=FOR_P3, capture_output=True, text=True)
    return script, done.returncode, time.time() - start, (done.stdout + done.stderr).strip().splitlines()


def main() -> int:
    scripts = [p for p in [*sorted((ROOT / "evals").glob("test_*.py")), ROOT / "verify_all.py"] if p.name != NEEDS_AI or "--ai" in sys.argv]
    with ThreadPoolExecutor(len(scripts)) as pool: results = list(pool.map(run, scripts))
    for script, code, seconds, lines in results:
        print(f"{'FAIL' if code else 'ok  '} {script.name:28} {seconds:5.1f} s")
        if code: print("\n".join(f"       {line}" for line in lines[-40:]))
    failed = sum(code != 0 for _, code, _, _ in results)
    print(f"{len(results) - failed} of {len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
