"""First Occupant's screen: pick a save, say a rule, judge the answer. New saves of the model are read while it is open.

  /                   the screen (workbench_simple.html)
  /classic            the original workbench screen, for P3 only
  /api/rooms          room outlines of one version, for the 3D view
  /api/requirements   the project's own requirements on one version, checked by code
  /api/versions       every version there is, and what is being read right now
  /api/about          which copy of the code this server runs, so that an old one is not mistaken for the new
Every other /api/* route is the workbench's own. Loopback only, same local model.
Run: python3 workbench_simple.py   ->   http://127.0.0.1:8778
"""
from __future__ import annotations

import argparse
import hashlib
import os
import threading
import webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from first_occupant.agent import DEFAULT_ENDPOINT, DEFAULT_MODEL
from first_occupant.library import Library, all_versions
from first_occupant.marks import DEFAULT_MARKS_PATH, DEFAULT_REGRESSIONS_PATH
from first_occupant.requirements import check_requirements
from first_occupant.store import DEFAULT_DATA_DIR, DEFAULT_STORE_DIR, load_version_data
from first_occupant.names import room_name
from model_settings import SETTINGS
from workbench import make_handler

ROOT = Path(__file__).resolve().parent
SIMPLE_HTML_PATH = ROOT / "workbench_simple.html"


def code_mark() -> str:
    """Changes whenever the app's code or the settings of the model do."""
    files = sorted(p for pattern in ("*.py", "*.html", "first_occupant/*.py", "extract/*.py") for p in ROOT.glob(pattern))
    return hashlib.sha256(b"".join(p.read_bytes() for p in (*files, SETTINGS.path))).hexdigest()[:12]


CODE = code_mark()


def _rooms_payload(version: str, data_dir: Path) -> dict:
    vd = load_version_data(version, data_dir)
    rooms = [{"id": r["id"], "home": r.get("home"), "called": room_name(r), "type": r.get("type"), "building": r.get("building"), "level": r.get("level"),
              "clear_sf": r.get("clear_sf"), "nominal_sf": r.get("nominal_sf"), "free_sf": r.get("free_sf"), "min_clear_side_ft": r.get("min_clear_side_ft"), "max_clear_side_ft": r.get("max_clear_side_ft"), "poly": r.get("world_poly_ft")}
             for r in vd.get("rooms", []) if r.get("world_poly_ft")]
    return {"version": vd.get("version"), "date": vd.get("date"), "rooms": rooms, "building": vd.get("building") or {},
            "homes_measured": vd.get("homes_measured"), "homes_total": vd.get("homes_total"), "unmeasured_homes": vd.get("unmeasured_homes"), "notes": vd.get("notes") or []}


def _requirements_payload(version: str, cfg: dict) -> dict:
    vd = load_version_data(version, cfg["data_dir"])
    names = [row["version"] for row in all_versions(cfg["data_dir"])]
    before = names[: names.index(vd["version"])] if vd["version"] in names else []
    return check_requirements(vd, load_version_data(before[-1], cfg["data_dir"]) if before else None, marks_path=cfg["marks_path"])


def make_simple_handler(cfg: dict) -> type:
    base = make_handler(cfg)

    class SimpleHandler(base):
        def do_GET(self) -> None:
            u = urlparse(self.path)
            if u.path in ("/", "/index.html", "/simple"):
                raw = SIMPLE_HTML_PATH.read_bytes()
                self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw))); self.send_header("Cache-Control", "no-store")
                self.end_headers(); self.wfile.write(raw); return
            if u.path == "/classic" and SETTINGS.is_p3:
                self.path = "/"
                super().do_GET(); return
            if u.path in ("/api/rooms", "/api/requirements"):
                ver = (parse_qs(u.query).get("version") or ["v55"])[0]
                try: self._send_json(200, _rooms_payload(ver, cfg["data_dir"]) if u.path == "/api/rooms" else _requirements_payload(ver, cfg))
                except Exception as exc: self._send_json(400, {"error": str(exc)})
                return
            if u.path == "/api/versions":
                state = cfg["library"].status() if cfg.get("library") else {"reading": None, "waiting": [], "notes": []}
                self._send_json(200, {"versions": all_versions(cfg["data_dir"]), **state}); return
            if u.path == "/api/about":
                self._send_json(200, {"app": "first-occupant", "code": CODE, "pid": os.getpid()}); return
            super().do_GET()

    return SimpleHandler


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="First Occupant's screen (127.0.0.1 only)")
    ap.add_argument("--host", default="127.0.0.1"); ap.add_argument("--port", type=int, default=8778)
    ap.add_argument("--endpoint", default=DEFAULT_ENDPOINT); ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--data-dir", type=Path, help="show only the versions in this folder, and read no new ones"); ap.add_argument("--store", type=Path, default=DEFAULT_STORE_DIR)
    ap.add_argument("--marks", type=Path, default=DEFAULT_MARKS_PATH); ap.add_argument("--regressions", type=Path, default=DEFAULT_REGRESSIONS_PATH)
    ap.add_argument("--no-browser", action="store_true"); ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--code", action="store_true", help="print which copy of the code this is, as /api/about does, and stop")
    args = ap.parse_args(argv)
    if args.code: print(CODE); return 0
    if args.host not in ("127.0.0.1", "localhost"):
        raise SystemExit(f"Refusing non-loopback host {args.host!r}: this screen is strictly local-only.")
    cfg = {"endpoint": args.endpoint, "model": args.model, "data_dir": args.data_dir or DEFAULT_DATA_DIR, "store_dir": args.store,
           "marks_path": args.marks, "regressions_path": args.regressions, "verbose": args.verbose, "library": None if args.data_dir else Library()}
    srv = ThreadingHTTPServer((args.host, args.port), make_simple_handler(cfg))
    if cfg["library"]: cfg["library"].start()
    url = f"http://{args.host}:{args.port}/"
    print(f"First Occupant simple screen listening on {url} (local-only; {f'classic view at {url}classic; ' if SETTINGS.is_p3 else ''}Ctrl+C to stop)", flush=True)
    if not args.no_browser: threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try: srv.serve_forever()
    except KeyboardInterrupt: pass
    finally: srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
