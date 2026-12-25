"""The two local screens' server: what a review and a comparison send to the page, with a scripted stand-in for the AI.

    python3 evals/test_workbench.py
"""
from __future__ import annotations

import json
import os
import socket
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B)); sys.path.insert(0, str(SLICE_B / "evals"))

from first_occupant.store import DEFAULT_DATA_DIR, load_version_data
from first_occupant.wording import answer_in_words
from test_review_loop import Model, check, clear
from workbench_simple import code_mark, make_simple_handler


class Screen:
    """The simple screen's server on a free port, with marks and saved reviews in a throwaway folder."""

    def __init__(self, *replies: object, data_dir: Path = DEFAULT_DATA_DIR) -> None:
        self.model, self.data_dir = Model(*replies or ["(not asked)"]), data_dir

    def __enter__(self) -> "Screen":
        self.model.__enter__(); self.folder = tempfile.TemporaryDirectory(); root = Path(self.folder.name)
        self.cfg = {"endpoint": f"http://127.0.0.1:{self.model.server.server_port}/v1/chat/completions", "model": "stand-in", "data_dir": self.data_dir,
                    "store_dir": root / "store", "marks_path": root / "marks.json", "regressions_path": root / "regressions.json", "verbose": False}
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_simple_handler(self.cfg)); self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()
        return self

    def __exit__(self, *_: object) -> None:
        self.server.shutdown(); self.server.server_close(); self.folder.cleanup(); self.model.__exit__()

    def send(self, path: str, body: dict | None = None, **headers: str) -> tuple[int, dict]:
        req = urllib.request.Request(self.url + path, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json", **headers})
        try:
            with urllib.request.urlopen(req, timeout=60) as reply: return reply.status, json.loads(reply.read())
        except urllib.error.HTTPError as err: return err.code, json.loads(err.read())


TWO_BED = {"metric": "home_bedrooms", "op": "==", "value": 2}
TWO_BED_RULE = "Every bedroom in a two-bedroom home must have at least 130 square feet of clear floor area."


def test_a_review_says_which_rooms_it_covered() -> None:
    with Screen([check(clear(130, TWO_BED))]) as screen: _, out = screen.send("/api/review", {"version": "v55", "rule": TWO_BED_RULE})
    mirror = out["mirror"]
    assert (mirror["covers"], mirror["measured_count"], mirror["covers_out_of"], mirror["flagged_count"]) == ("bedrooms in 2-bedroom homes", 8, 58, 3), mirror
    assert mirror["plain_english"].endswith("(flag when violated). Covers only bedrooms in 2-bedroom homes."), mirror["plain_english"]
    assert out["answer"] == answer_in_words(out["review"], load_version_data("v55")) and out["answer"]["headline"] == "3 of 8 bedrooms in 2-bedroom homes do not meet this rule.", out["answer"]
    assert len(out["answer"]["findings"]) == len(out["review"]["findings"]) == 3


def test_the_rooms_of_a_requirement_come_from_its_own_check_and_not_from_the_ai() -> None:
    """The card says how many rooms miss it, so its button must show those very rooms, whatever the AI would make of the sentence."""
    with Screen() as screen:
        card = next(row for row in screen.send("/api/requirements?version=v29")[1]["rows"] if row["id"] == "bedrooms")
        code, out = screen.send("/api/review", {"version": "v29", "rule": card["rule"], "requirement": "bedrooms", "pictures": False})
        assert code == 200 and not screen.model.asked, (code, out.get("error"), len(screen.model.asked))
        review, said = out["review"], out["answer"]
        assert said["headline"] == "10 of 58 bedrooms do not meet this rule." and len(review["findings"]) == 10, (said["headline"], len(review["findings"]))
        assert [f["id"] for f in review["findings"]] == [f["id"] for f in card["findings"]] and review["evidence_gate"]["passed"], review["evidence_gate"]
        assert (review["rule_text"], review["requirement"], bool(said["reading"])) == (card["rule"], "bedrooms", True), (review["rule_text"], review["requirement"])
        room = review["findings"][0]
        _, marked = screen.send("/api/mark", {"version": "v29", "finding_id": room["id"], "metric": room["metric"], "mark": "change", "rule_text": review["rule_text"]})
        assert (marked["mark"]["threshold"], marked["mark"]["value"], marked["marked"]) == (120, room["value"], "change"), marked["mark"]
        _, out = screen.send("/api/review", {"version": "v29", "rule": "Any.", "requirement": "gardens"})
        assert "no requirement called 'gardens'" in out["error"], out


def test_the_classic_screen_knows_which_mark_can_be_taken_back() -> None:
    with Screen() as screen:
        row = screen.send("/api/bootstrap")[1]["v55_findings"][0]
        assert row["marked"] is None, row["marked"]
        send = {"version": "v55", "finding_id": row["finding"]["id"], "metric": row["finding"]["metric"], "rule_text": row["rule_text"], "note": ""}
        for mark, shown in (("right", "right"), ("undo", None)):
            _, out = screen.send("/api/mark", {**send, "mark": mark})
            assert out["v55_findings"][0]["marked"] == shown, (mark, out["v55_findings"][0]["marked"])


def test_a_screen_that_shows_no_plan_does_not_wait_for_one() -> None:
    with Screen([check(clear(130, TWO_BED))]) as screen:
        _, review = screen.send("/api/review", {"version": "v55", "rule": TWO_BED_RULE, "pictures": False})
        _, diff = screen.send("/api/diff", {"from_version": "v29", "to_version": "v55", "rule": "any", "specs": [clear(120)], "pictures": False})
        _, with_plans = screen.send("/api/diff", {"from_version": "v29", "to_version": "v55", "rule": "any", "specs": [clear(120)]})
    assert not [k for k in (*review, *diff) if "png" in k], (list(review), list(diff))
    assert with_plans["from_png_b64"].startswith("data:image/png;base64,") and with_plans["to_png_b64"] != with_plans["from_png_b64"]
    assert "reviews" not in diff and "reviews" not in with_plans


def _rooms(version: str, covers: object, passes: object) -> dict[str, bool]:
    return {r["id"]: passes(r) for r in load_version_data(version)["rooms"] if r["type"] == "bedroom" and covers(r)}


def test_a_comparison_reruns_the_same_check_without_the_ai() -> None:
    for spec, covers, needs in ((clear(120), lambda r: True, 120), (clear(130, TWO_BED), lambda r: r["kind"] == "2B", 130)):
        with Screen() as screen: _, out = screen.send("/api/diff", {"from_version": "v29", "to_version": "v55", "rule": "any", "specs": [spec]})
        old, new = (_rooms(v, covers, lambda r: r["clear_sf"] >= needs) for v in ("v29", "v55"))
        failed = {i for i, ok in old.items() if not ok}
        diff = out["diff"]
        assert set(diff["fixed_ids"]) == {i for i in failed if new.get(i) is True}, (diff["fixed_ids"], needs)
        assert set(diff["gone_ids"]) == {i for i in failed if i not in new}, (diff["gone_ids"], needs)
        assert set(diff["unchanged_ids"]) == {i for i in failed if new.get(i) is False}
        assert set(diff["new_ids"]) == {i for i, ok in new.items() if not ok and i not in failed}
        assert out["from_verdicts"] == old and out["to_verdicts"] == new
        moved = [f"{len(diff[key])} {words}" for key, words in (("fixed_ids", "fixed"), ("gone_ids", "not in v55"), ("new_ids", "new")) if diff[key]]
        assert out["answer"]["headline"].endswith(f"v29: {len(failed)} of {len(old)} failed → v55: {list(new.values()).count(False)} of {len(new)} failed ({', '.join(moved)})"), out["answer"]
        assert screen.model.asked == [], "the AI was asked again"


def test_a_number_the_other_version_never_measured_is_not_a_fix() -> None:
    lift = {"applies_to": "building", "metric": "homes_reaching_lift", "op": ">=", "value": 40}
    for asked in ({"specs": [lift]}, {}):
        with Screen([check(lift)]) as screen:
            _, out = screen.send("/api/diff", {"from_version": "v55", "to_version": "v12", "rule": "At least 40 homes must be able to reach an elevator on their own floor.", **asked})
        assert out.get("comparable") is False and "v12" in out["warning"] and "diff" not in out, out


def test_a_rule_that_needed_several_checks_is_compared_on_all_of_them() -> None:
    a1, d = {"metric": "building", "op": "==", "value": "A1"}, {"metric": "building", "op": "==", "value": "D"}
    with Screen() as screen:
        _, out = screen.send("/api/diff", {"from_version": "v29", "to_version": "v55", "rule": "any", "specs": [clear(130, a1), clear(120, d)]})
        _, both = screen.send("/api/diff", {"from_version": "v29", "to_version": "v55", "rule": "any", "specs": [clear(130), {**clear(8), "metric": "min_clear_side_ft"}]})
    meets = lambda r: r["clear_sf"] >= (130 if r["building"] == "A1" else 120)
    assert out["to_verdicts"] == _rooms("v55", lambda r: True, meets) and out["from_verdicts"] == _rooms("v29", lambda r: True, meets)
    assert out["from_count"] == list(out["from_verdicts"].values()).count(False) and out["to_count"] == list(out["to_verdicts"].values()).count(False)
    assert len(out["plain_specs"]) == 2, out["plain_specs"]
    assert both["to_verdicts"] == _rooms("v55", lambda r: True, lambda r: r["clear_sf"] >= 130 and r["min_clear_side_ft"] >= 8), "a room passes only if it passes every check"


def test_the_requirements_of_a_version_come_with_what_changed_and_his_marks() -> None:
    with Screen() as screen:
        status, out = screen.send("/api/requirements?version=v55")
        assert status == 200 and out["headline"] == "v55 meets 10 of the 14 requirements this app can measure." and out["previous"] == "v53", (status, out.get("headline"), out.get("previous"))
        trash = next(r for r in out["rows"] if r["id"] == "trash")
        assert trash["was"] == "In v53 the smallest trash room was 117 ft²." and trash["findings"][0]["id"] == "building:min_trash_sf", trash
        status, marked = screen.send("/api/mark", {"version": "v55", "finding_id": "building:min_trash_sf", "metric": "min_trash_sf", "mark": "accept", "note": "a chute", "requirement": "trash"})
        assert status == 200 and {k: marked["mark"][k] for k in ("op", "threshold", "value", "note", "rule_text")} == {"op": ">=", "threshold": 100, "value": 63.0, "note": "a chute", "rule_text": trash["rule"]}, marked
        _, out = screen.send("/api/requirements?version=v55")
        assert next(r for r in out["rows"] if r["id"] == "trash")["accepted"] and "You accepted 1 of them." in out["detail"], out["detail"]
        assert screen.send("/api/requirements?version=v999")[0] == 400 and screen.model.asked == []


def test_a_mark_on_a_requirement_the_version_meets_is_refused() -> None:
    with Screen() as screen:
        status, out = screen.send("/api/mark", {"version": "v55", "finding_id": "building:min_mail_sf", "metric": "min_mail_sf", "mark": "wrong", "requirement": "mail"})
        assert status == 400 and "building:min_mail_sf" in out["error"], (status, out)


def test_the_browser_keeps_a_page_from_reaching_anything_outside_the_app() -> None:
    with Screen() as screen:
        for path in ("/", "/classic", "/api/versions"):
            with urllib.request.urlopen(screen.url + path, timeout=60) as reply: headers = reply.headers
            may = dict(rule.split(" ", 1) for rule in (headers["Content-Security-Policy"] or "default-src *").split("; "))
            assert (may["default-src"], may.get("connect-src")) == ("'none'", "'self'"), (path, may)
            assert not [rule for rule in may.values() if "http" in rule or "*" in rule], (path, may)
            assert headers["X-Content-Type-Options"] == "nosniff", path


def test_a_mark_can_be_taken_back_from_the_page() -> None:
    height = {"finding_id": "building:max_height_ft", "metric": "max_height_ft", "requirement": "height"}
    with Screen([check(clear(130, TWO_BED))]) as screen:
        mark = lambda how, **about: screen.send("/api/mark", {"mark": how, **about})
        assert mark("accept", version="v53", **height)[1]["marked"] == "accept"
        _, wrong = mark("wrong", version="v55", **height)
        assert (wrong["marked"], wrong["earlier"], len(wrong["user_regressions"])) == ("wrong", "", 1), wrong
        _, back = mark("undo", version="v55", **height)
        assert (back["marked"], back["earlier"]) == (None, "You accepted this in v53 at 78.25 ft. It is worse now, so it counts again."), (back["marked"], back["earlier"])
        assert back["dropped_regressions"] == [wrong["regression_case"]["id"]] and back["user_regressions"] == [] and [(m["version"], m["mark"]) for m in back["marks"]] == [("v53", "accept")], back["marks"]
        status, out = mark("undo", version="v55", **height)
        assert status == 400 and "no mark" in out["error"], (status, out)
        _, rev = screen.send("/api/review", {"version": "v55", "rule": TWO_BED_RULE})
        room = {"version": "v55", "finding_id": rev["review"]["findings"][0]["id"], "metric": "clear_sf", "rule_text": TWO_BED_RULE}
        assert mark("change", note="move the wall", **room)[1]["marked"] == "change" and mark("undo", **room)[1]["marked"] is None


def test_a_room_has_the_same_name_in_the_3d_view_as_in_the_answer() -> None:
    with Screen([check(clear(500))]) as screen:
        _, rooms = screen.send("/api/rooms?version=v55")
        _, out = screen.send("/api/review", {"version": "v55", "rule": "Every bedroom must have at least 500 square feet of clear floor area.", "pictures": False})
    called = {r["id"]: r["called"] for r in rooms["rooms"]}
    assert len(out["answer"]["findings"]) == 58 and {f["id"]: f["room"] for f in out["answer"]["findings"]} == {i: name for i, name in called.items() if name != "playroom"}
    assert set(called.values()) == {"main bedroom", "second bedroom", "micro bedroom", "playroom"}, set(called.values())


def test_the_recorded_v55_findings_say_which_rule_they_broke() -> None:
    with Screen() as screen: _, out = screen.send("/api/bootstrap")
    rows = out["v55_findings"]
    assert [(r["rule_id"], r["finding"]["id"]) for r in rows] == [("S036", "building:total_units"), ("S060", "building:amenity_min_sf"), ("S064", "building:min_trash_sf"), ("S089", "building:max_height_ft")], rows
    assert all(r["rule_text"] for r in rows), [r["rule_text"] for r in rows]


def test_the_page_can_ask_which_versions_there_are() -> None:
    with Screen() as screen:
        _, out = screen.send("/api/versions")
        assert [v["version"] for v in out["versions"]][:2] == ["v6", "v7"] and out["reading"] is None and out["waiting"] == [] and out["notes"] == [], out
        screen.cfg["library"] = type("Reading", (), {"status": lambda self: {"reading": "v74", "waiting": ["v73"], "notes": ["v72 could not be read: why."]}})()
        _, out = screen.send("/api/versions")
        assert (out["reading"], out["waiting"], out["notes"]) == ("v74", ["v73"], ["v72 could not be read: why."]), out


def test_another_website_cannot_use_the_app() -> None:
    mark = {"version": "v55", "finding_id": "building:min_trash_sf", "metric": "min_trash_sf", "mark": "accept", "requirement": "trash"}
    with Screen() as screen:
        port = screen.server.server_port
        for headers in ({"Origin": "https://example.com"}, {"Origin": "null"}, {"Origin": "http://127.0.0.1:9"}, {"Host": f"example.com:{port}"}, {"Host": f"127.0.0.1.example.com:{port}"}):
            for path, body in (("/api/mark", mark), ("/api/review", {"version": "v55", "rule": "Every bedroom needs 120 sf."}), ("/api/bootstrap", None)):
                if body is None and "Origin" in headers: continue  # a page elsewhere cannot read a reply without permission, and a plain link carries no Origin
                status, out = screen.send(path, body, **headers)
                assert status == 403, (headers, path, status, out)
        assert not screen.cfg["marks_path"].exists() and screen.model.asked == []
        for headers in ({"Origin": f"http://127.0.0.1:{port}"}, {"Origin": f"http://localhost:{port}", "Host": f"localhost:{port}"}, {}):
            assert screen.send("/api/mark", mark, **headers)[0] == 200, headers


def test_a_request_that_lies_about_its_length_gets_its_answer_at_once() -> None:
    with Screen() as screen, socket.create_connection(("127.0.0.1", screen.server.server_port), timeout=2) as line:
        line.sendall(b"POST /api/mark HTTP/1.1\r\nHost: example.com\r\nContent-Length: -1\r\n\r\n")  # and the line stays open
        assert b" 403 " in line.recv(100)


def test_an_old_copy_of_the_app_can_be_told_from_a_new_one() -> None:
    with Screen() as screen: _, out = screen.send("/api/about")
    assert out["app"] == "first-occupant" and out["pid"] == os.getpid() and out["code"] == code_mark() and len(out["code"]) == 12, out


def main() -> int:
    failed = 0
    for name, test in [(n, t) for n, t in globals().items() if n.startswith("test_")]:
        try: test()
        except Exception as err: failed += 1; print(f"FAIL {name}: {type(err).__name__} {str(err)[:400]}")
        else: print(f"PASS {name}")
    print(f"{'PASS' if not failed else 'FAIL'}: {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
