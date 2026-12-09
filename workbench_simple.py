"""Simple three-move screen for First Occupant (pick a save, say a rule, judge the answer).

Adds routes on top of the frozen Glass Box Workbench without editing it:
  /            the simple screen (workbench_simple.html)
  /classic     the original workbench screen, unchanged
  /api/rooms   room outlines for the 3D view of one saved version
Every other /api/* route is the workbench's own. Loopback only, same local model, no new logic.
Run: python3 workbench_simple.py   ->   http://127.0.0.1:8778
"""
from __future__ import annotations

import argparse
import threading
import webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from first_occupant.agent import DEFAULT_ENDPOINT, DEFAULT_MODEL
from first_occupant.marks import DEFAULT_MARKS_PATH, DEFAULT_REGRESSIONS_PATH
from first_occupant.store import DEFAULT_DATA_DIR, DEFAULT_STORE_DIR, load_version_data
from workbench import make_handler

SIMPLE_HTML_PATH = Path(__file__).resolve().parent / "workbench_simple.html"


def _rooms_payload(version: str, data_dir: Path) -> dict:
    vd = load_version_data(version, data_dir)
    rooms = [{"id": r["id"], "home": r.get("home"), "room": r.get("room"), "type": r.get("type"), "building": r.get("building"), "level": r.get("level"),
              "clear_sf": r.get("clear_sf"), "nominal_sf": r.get("nominal_sf"), "free_sf": r.get("free_sf"), "min_clear_side_ft": r.get("min_clear_side_ft"), "max_clear_side_ft": r.get("max_clear_side_ft"), "poly": r.get("world_poly_ft")}
             for r in vd.get("rooms", []) if r.get("world_poly_ft")]
    return {"version": vd.get("version"), "date": vd.get("date"), "rooms": rooms, "building": vd.get("building") or {},
            "homes_measured": vd.get("homes_measured"), "homes_total": vd.get("homes_total"), "unmeasured_homes": vd.get("unmeasured_homes")}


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
            if u.path == "/classic":
                self.path = "/"
                super().do_GET(); return
            if u.path == "/api/rooms":
                ver = (parse_qs(u.query).get("version") or ["v55"])[0]
                try: self._send_json(200, _rooms_payload(ver, cfg["data_dir"]))
                except Exception as exc: self._send_json(400, {"error": str(exc)})
                return
            super().do_GET()

    return SimpleHandler


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="First Occupant simple screen (127.0.0.1 only)")
    ap.add_argument("--host", default="127.0.0.1"); ap.add_argument("--port", type=int, default=8778)
    ap.add_argument("--endpoint", default=DEFAULT_ENDPOINT); ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR); ap.add_argument("--store", type=Path, default=DEFAULT_STORE_DIR)
    ap.add_argument("--marks", type=Path, default=DEFAULT_MARKS_PATH); ap.add_argument("--regressions", type=Path, default=DEFAULT_REGRESSIONS_PATH)
    ap.add_argument("--no-browser", action="store_true"); ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)
    if args.host not in ("127.0.0.1", "localhost"):
        raise SystemExit(f"Refusing non-loopback host {args.host!r}: this screen is strictly local-only.")
    cfg = {"endpoint": args.endpoint, "model": args.model, "data_dir": args.data_dir, "store_dir": args.store,
           "marks_path": args.marks, "regressions_path": args.regressions, "verbose": args.verbose}
    srv = ThreadingHTTPServer((args.host, args.port), make_simple_handler(cfg))
    url = f"http://{args.host}:{args.port}/"
    print(f"First Occupant simple screen listening on {url} (local-only; classic view at {url}classic; Ctrl+C to stop)", flush=True)
    if not args.no_browser: threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try: srv.serve_forever()
    except KeyboardInterrupt: pass
    finally: srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
