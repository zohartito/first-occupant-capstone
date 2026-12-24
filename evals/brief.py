"""The studio brief is the course's text, so this repo does not carry it.

The scripts that need it read a copy in the home folder, which extract/extract_versions.py writes there from the PDF. What they save here quotes only
the lines that became checks, and names the page for the rest.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterable

BRIEF_TXT = Path.home() / ".first-occupant" / "brief_302a_verbatim.txt"
QUOTE = 8  # this many of the brief's words in a row are a quote


def brief_text() -> str:
    if not BRIEF_TXT.exists():
        raise SystemExit(f"This needs the text of the studio brief in {BRIEF_TXT}. It is the course's, so it is not in this repo: extract/extract_versions.py writes it there on a computer that has the PDF.")
    return BRIEF_TXT.read_text()


def _words(text: str) -> list[tuple[str, int, int]]: return [(m.group().lower(), *m.span()) for m in re.finditer(r"[^\W_]+", text)]


def _runs(text: str) -> set[tuple[str, ...]]:
    words = [w for w, *_ in _words(re.sub(r"--- PAGE \d+ ---", " ", text))]
    return {tuple(words[i:i + QUOTE]) for i in range(len(words) - QUOTE + 1)}


def without_the_brief(record: Any, brief: str, keep: Iterable[str] = ()) -> Any:
    """The same record with every longer quote from the brief cut to […], but for the lines in `keep`."""
    quotes = _runs(brief).difference(*(_runs(line) for line in keep))

    def cut(text: str) -> str:
        words, out, end = _words(text), "", 0
        said = [w for w, *_ in words]
        hit = {j for i in range(len(words)) if tuple(said[i:i + QUOTE]) in quotes for j in range(i, i + QUOTE)}
        for i in sorted(hit):
            if i - 1 not in hit: out += text[end:words[i][1]] + "[…]"
            end = words[i][2]
        return out + text[end:]

    def walk(x: Any) -> Any:
        if isinstance(x, str): return cut(x)
        if isinstance(x, list): return [walk(v) for v in x]
        if isinstance(x, dict): return {k: walk(v) for k, v in x.items()}
        return x
    return walk(record)


def as_saved(doc: dict[str, Any], trace: list[dict[str, Any]], sentences: list[dict[str, Any]], brief: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """A report on the brief and its trace as this repo keeps them: the page in place of every sentence that became no check, and no longer quotes."""
    page = {s["id"]: f"(page {s['page']} of the brief, not copied here)" for s in sentences}
    lines = {r["id"]: r["text"] for r in doc["sentences"] if r["classification"] == "checkable"}
    doc = {**doc, "sentences": [{**r, "text": lines.get(r["id"]) or page[r["id"]]} for r in doc["sentences"]]}
    trace = [{**t, "review": {**t["review"], "rule_text": lines.get(t["case_id"]) or page[t["case_id"]]}} for t in trace]
    return without_the_brief(doc, brief, lines.values()), without_the_brief(trace, brief, lines.values())
