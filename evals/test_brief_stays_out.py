"""What stays out of this public repo: the studio brief, which is the course's text, and where things are on somebody's computer.

Run: python3 evals/test_brief_stays_out.py
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B))

from evals.brief import BRIEF_TXT, without_the_brief

BRIEF = "--- PAGE 1 ---\nThe garden should feel like a room that belongs to every family on the hill.\n* Every home needs one door wide enough for a stroller and a wheelchair.\nThe end."

LEDGERS = (("runs/d2-brief/brief_classification.json", 11), ("runs/r2-routes/d2_reclassification.json", 12))  # each with how many lines became checks
TITLE = "A Village at the Blind Children's Center"


def saved_files() -> list[Path]:
    listed = subprocess.run(["git", "ls-files", "-z"], cwd=SLICE_B, capture_output=True, text=True)
    return [p for name in listed.stdout.split("\0") if name and (p := SLICE_B / name).is_file()]  # none in a copy without git


def test_the_brief_is_not_in_the_repo() -> None:
    assert not (SLICE_B / "data/brief_302a_verbatim.txt").exists()
    kept = subprocess.run(["git", "check-ignore", "-q", "data/brief_302a_verbatim.txt"], cwd=SLICE_B)
    assert kept.returncode in (0, 128), "git would take the brief in again"  # 128: a copy without git


def test_the_saved_ledgers_name_the_page_in_place_of_the_sentence() -> None:
    for path, lines in LEDGERS:
        sentences = json.loads((SLICE_B / path).read_text())["sentences"]
        left_out = [s for s in sentences if s["text"].startswith("(page ")]
        assert (len(sentences), len(sentences) - len(left_out)) == (149, lines), (path, len(sentences), len(left_out))
        assert not [s["id"] for s in left_out if s["classification"] == "checkable"], path


def test_no_file_quotes_the_brief_beyond_its_title_and_the_lines_that_became_checks() -> None:
    if not BRIEF_TXT.exists(): return print("     (skipped: the brief's text is not on this computer)")
    keep = [TITLE, *(s["text"] for path, _ in LEDGERS for s in json.loads((SLICE_B / path).read_text())["sentences"] if s["classification"] == "checkable")]
    said = {}
    for path in saved_files():
        try: text = path.read_text()
        except UnicodeDecodeError: continue  # a picture
        said[str(path.relative_to(SLICE_B))] = html.unescape(re.sub(r"\\+u([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), text)).replace("\\n", " ")
    without = without_the_brief(said, BRIEF_TXT.read_text(), keep)
    assert not (quoting := [name for name in said if without[name] != said[name]]), quoting


def test_longer_quotes_are_cut_wherever_they_were_repeated() -> None:
    record = {"rule_text": "The garden should feel like a room that belongs to every family on the hill.",
              "trace": [{"question": 'What does "feel like a room that belongs to every family" ask for? The end.', "turn": 1, "passed": True, "value": None}]}
    assert without_the_brief(record, BRIEF) == {"rule_text": "[…].", "trace": [{"question": 'What does "[…]" ask for? The end.', "turn": 1, "passed": True, "value": None}]}


def test_a_line_that_became_a_check_stays() -> None:
    line = "* Every home needs one door wide enough for a stroller and a wheelchair."
    assert without_the_brief([line], BRIEF, keep=[line]) == [line]
    assert without_the_brief([line], BRIEF) == ["* […]."]


def test_reading_every_model_keeps_the_brief_out_of_the_repo() -> None:
    if missing := [m for m in ("numpy", "rhino3dm", "shapely") if find_spec(m) is None]: return print(f"     (skipped: this Python has no {', '.join(missing)})")
    from extract import extract_versions as reader
    with TemporaryDirectory() as tmp:
        out = Path(tmp) / "home" / "brief.txt"
        assert reader.extract_brief_verbatim(Path(tmp) / "no-such.pdf", out) is None and not out.exists()
        if find_spec("pypdf") is None: return
        import pypdf
        page = pypdf.PdfWriter(); page.add_blank_page(100, 100); page.write(str(Path(tmp) / "brief.pdf"))
        said = reader.extract_brief_verbatim(Path(tmp) / "brief.pdf", out)
        assert out.read_text().startswith("--- PAGE 1 ---") and said["pages"] == 1, said
        assert "output_txt" not in said and len(said["sha256"]) == 64, said


def test_reading_every_model_leaves_out_whose_computer_it_was() -> None:
    if missing := [m for m in ("numpy", "rhino3dm", "shapely") if find_spec(m) is None]: return print(f"     (skipped: this Python has no {', '.join(missing)})")
    from extract import extract_versions as reader
    with TemporaryDirectory() as tmp:
        out = Path(tmp) / "inventory.json"
        reader.save(out, {"v73": {"model_3dm": str(Path.home() / "models" / "v73.3dm")}})
        assert json.loads(out.read_text()) == {"v73": {"model_3dm": "<HOME>/models/v73.3dm"}}, out.read_text()


def test_no_file_says_whose_computer_it_came_from() -> None:
    home = re.compile(rb"/(?:Users|home)/\w|[A-Z]:\\{1,2}Users\\{1,2}\w")
    assert not (named := [str(p.relative_to(SLICE_B)) for p in saved_files() if home.search(p.read_bytes())]), named


if __name__ == "__main__":
    failed = 0
    for name, test in [(k, v) for k, v in vars().copy().items() if k.startswith("test_")]:
        try: test(); print(f"ok   {name}")
        except Exception as err: failed += 1; print(f"FAIL {name}: {type(err).__name__} {err}")
    print(f"{'FAIL' if failed else 'PASS'}: {failed} failed"); sys.exit(1 if failed else 0)
