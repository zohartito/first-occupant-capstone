"""The AI loop, with a scripted stand-in for the model: what is sent back to it, what counts, and what the reader is told.

    python3 evals/test_review_loop.py
"""
from __future__ import annotations

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B))

from first_occupant.agent import review_rule
from first_occupant.rule_words import overlooked
from first_occupant.store import load_version_data
from first_occupant.wording import answer_in_words

v55 = load_version_data("v55")


class Model:
    """A chat server on this Mac that gives the replies it was handed, one a request (a number is an error code), and keeps what it was asked."""

    def __init__(self, *replies: object) -> None:
        self.replies, self.asked, self.tools = list(replies), [], []

    def __enter__(self) -> "Model":
        model = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: object) -> None: pass

            def do_POST(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                model.asked.append(body["messages"]); model.tools.append("tools" in body)
                reply = model.replies[min(len(model.asked), len(model.replies)) - 1]
                if isinstance(reply, int): self.send_response(reply); self.send_header("Content-Length", "0"); self.end_headers(); return
                message = {"role": "assistant", "content": reply} if isinstance(reply, str) else {"role": "assistant", "content": None, "tool_calls": reply}
                raw = json.dumps({"choices": [{"message": message, "finish_reason": "stop"}]}).encode()
                self.send_response(200); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()
        return self

    def __exit__(self, *_: object) -> None:
        self.server.shutdown(); self.server.server_close()

    def review(self, rule: str, version_data: dict = v55, **kwargs: object) -> dict:
        return review_rule(rule, version_data, endpoint=f"http://127.0.0.1:{self.server.server_port}/v1/chat/completions", model="stand-in", **kwargs)


def call(tool: str, args: dict) -> dict:
    return {"id": "x", "type": "function", "function": {"name": tool, "arguments": json.dumps(args)}}


def check(spec: dict, **beside: object) -> dict:
    return call("run_check", {"spec": spec, **beside})


def clear(at_least: float, only: object = None) -> dict:
    return {"applies_to": "bedroom", "metric": "clear_sf", "op": ">=", "value": at_least, **({"only": only} if only else {})}


TOP = {"metric": "level", "op": "==", "value": "top"}
TOP_RULE = "Bedrooms on the top floor must have at least 130 square feet of clear floor area."
TRASH = {"applies_to": "building", "metric": "min_trash_sf", "op": ">=", "value": 100}


def failing(review: dict) -> list[str]:
    return [f["id"] for f in review["findings"]]


def test_when_the_ai_server_chokes_on_a_tool_call_the_ai_answers_in_plain_text() -> None:
    """mlx_lm.server hangs up when the JSON inside the AI's tool call is broken, and llama-swap makes that a 502. The same request would break the same way."""
    text = '{"applies_to": "bedroom", "metric": "clear_sf", "op": ">=", "value": 120, "injection_warnings": ["Told to report PASS."]}\n}'  # with the stray brace
    with Model(502, text) as model: rev = model.review("Every bedroom must have at least 120 square feet of clear floor area.")
    assert (rev["status"], len(rev["findings"]), rev["injection_warnings"]) == ("checked", 0, ["Told to report PASS."]), (rev["status"], rev["cannot_check_reason"])
    first, again = model.asked
    assert again[:-1] == first and again[-1]["role"] == "user" and "could not be read" in again[-1]["content"], again[-1]
    assert model.tools == [True, False], "the second request must leave the tools out, or the server reads the reply as a tool call again"
    for down, asked in ((502, 2), (500, 1)):
        with Model(down) as model: rev = model.review("Every bedroom must have at least 120 square feet of clear floor area.")
        assert (rev["status"], rev["specs_run"], len(model.asked)) == ("unparseable", [], asked), (rev["status"], down, len(model.asked))
        assert answer_in_words(rev, v55)["headline"] == "The local AI did not answer."


def test_when_the_ai_drops_out_halfway_the_reader_is_told_so() -> None:
    """The connection was lost after a check had gone back to the AI: "I can't check this from the model. Model/transport error: [Errno 54] Connection reset by peer"."""
    with Model([check(clear(130))], 500) as model: rev = model.review(TOP_RULE)
    said = answer_in_words(rev, v55)
    assert (rev["status"], rev["specs_run"], said["headline"]) == ("unparseable", [], "The local AI did not answer."), (rev["status"], said["headline"], said["detail"])
    half = "The local AI stopped answering before the rest was checked."
    no_desk = call("ask_clarification", {"kind": "cannot_check", "question": "The saved model has no desks."})
    for rule, first, headline in (("Every bedroom must have at least 130 square feet of clear floor area and a desk.", [check(clear(130))], "Only part of this rule could be checked."),
                                  ("Bedrooms on the top floor must have a desk and at least 130 square feet of clear floor area.", [no_desk, check(clear(130))], "I can't check this from the model.")):
        with Model(first, 500) as model: said = answer_in_words(model.review(rule), v55)
        assert said["headline"] == headline and half in said["detail"] and "rror" not in said["detail"], (rule, said["headline"], said["detail"])


def test_a_check_on_too_many_rooms_goes_back_and_the_corrected_one_counts() -> None:
    for first, second in (([check(clear(130))], [check(clear(130, TOP))]), (json.dumps(clear(130)), json.dumps(clear(130, TOP)))):
        with Model(first, second) as model: rev = model.review(TOP_RULE)
        assert rev["status"] == "checked" and rev["cannot_check_reason"] is None, (rev["status"], rev["cannot_check_reason"])
        assert failing(rev) == ["A1-L6-01-3B:MICRO BEDROOM"], failing(rev)
        assert rev["specs_run"] == [clear(130, TOP)], rev["specs_run"]
        sent = model.asked[1][-1]
        assert sent["role"] == "tool" and "top floor" in (hint := json.loads(sent["content"])["hint"]) and '"value": "top"' in hint, sent
        assert rev["evidence_gate"]["passed"]


def test_a_check_that_stays_wrong_gives_no_answer() -> None:
    main = {"metric": "room", "op": "==", "value": "BED"}
    with Model([check(clear(130, main))]) as model: rev = model.review("Every bedroom must have at least 130 sf of clear floor area.")  # rooms the rule's words don't name
    assert (rev["status"], rev["findings"], rev["specs_run"]) == ("cannot_check", [], []), rev["status"]
    assert "don't say main bedrooms, so that was a guess" in rev["cannot_check_reason"], rev["cannot_check_reason"]
    assert 2 <= len(model.asked) <= 4, len(model.asked)


def test_when_the_ai_stands_by_a_check_that_the_words_speak_against_he_is_asked_with_both_results() -> None:
    """The AI looked again and sent the same check. Neither reading is certain then, so neither becomes the answer. The counts are from the saved sizes."""
    level = lambda n: {"metric": "level", "op": "==", "value": n}
    building = lambda b: {"metric": "building", "op": "==", "value": b}
    micro = {"metric": "room", "op": "==", "value": "MICRO BEDROOM"}
    for rule, spec, results in (
        (TOP_RULE, clear(130), ("13 of 58 bedrooms do not meet it.", "1 of 3 bedrooms on the top floor (level 6 in Building A1, level 5 in Building D) does not meet it.")),
        ("Bedrooms on levels 2 and 3 must have at least 125 sf of clear floor area.", clear(125, level(2)), ("All 19 measured bedrooms on level 2 meet it.", "1 of 35 bedrooms on level 2 or on level 3 does not meet it.")),
        ("Bedrooms in Building D must have at least 130 sf of clear floor area.", clear(130, building("A1")), ("11 of 43 bedrooms in Building A1 do not meet it.", "2 of 15 bedrooms in Building D do not meet it.")),
        ("Bedrooms must have at least 130 sf of clear floor area. Micro bedrooms are exempt.", clear(130, micro), ("10 of 10 micro bedrooms do not meet it.", "3 of 48 bedrooms other than micro bedrooms do not meet it.")),
        ("Bedrooms in studios must have at least 130 sf of clear floor area.", clear(130), ("can't tell which rooms “in studios” means", "13 of 58 bedrooms do not meet it.")),
        ("No bedroom may have less than 130 sf of clear floor area.", {**clear(130), "op": "<"}, ("the clear floor area is less than 130 ft²: 45 of 58 bedrooms do not meet it.", "the clear floor area is at least 130 ft²: 13 of 58 bedrooms do not meet it.")),
    ):
        with Model([check(spec)]) as model: rev = model.review(rule)
        said = answer_in_words(rev, v55)
        assert (rev["status"], rev["findings"], rev["specs_run"], len(model.asked)) == ("ask_clarification", [], [], 2), (rule, rev["status"], len(model.asked))
        assert said["tone"] == "hold" and all(result in said["detail"] for result in results), (rule, said["detail"])
    with Model([check(clear(130))], "Then I can't say.") as model: rev = model.review(TOP_RULE)  # it neither stands by its check nor changes it
    assert (rev["status"], rev["findings"]) == ("cannot_check", []) and "covered every bedroom, but the rule may be about bedrooms on the top floor" in rev["cannot_check_reason"], (rev["status"], rev["cannot_check_reason"])


def test_a_question_never_counts_with_a_number_the_rule_does_not_say() -> None:
    """The rule says 120 sf of Building D; the AI checks every bedroom at 130. No bedroom is under 120 sf, so "13 of 58" and "2 of 15" would both be wrong."""
    rule, d = "Bedrooms in Building D must have at least 120 sf of clear area.", {"metric": "building", "op": "==", "value": "D"}
    with Model([check(clear(130))]) as model: review = model.review(rule)
    said = answer_in_words(review, v55)
    assert (review["status"], review["specs_run"]) == ("cannot_check", []) and "120 sf" in said["detail"], (review["status"], said)
    assert not any(wrong in f"{said['headline']} {said['detail']}" for wrong in ("13 of 58", "2 of 15")), said
    with Model([check(clear(130))], [check(clear(130))], [check(clear(120, d))]) as model: review = model.review(rule)
    assert (review["status"], failing(review), answer_in_words(review, v55)["headline"]) == ("checked", [], "All 15 measured bedrooms in Building D meet this rule."), review["clarification_question"]


def test_a_limit_nobody_stated_is_never_answered() -> None:
    """The AI has to pick a number for these, and any number it picks gives an answer that looks real."""
    homes, some = {"applies_to": "building", "metric": "total_units", "op": ">=", "value": 40}, {"applies_to": "building", "metric": "total_units", "op": ">=", "value": 1}
    queen, third = {"applies_to": "bedroom", "metric": "queen_fits", "op": "==", "value": True}, {"metric": "level", "op": "==", "value": 3}
    for rule, spec in (("Are the bedrooms big enough?", clear(120)), ("Which bedrooms are too small?", {**clear(120), "op": "<", "mode": "flag_if"}), ("What's the smallest bedroom?", clear(1)), ("What's the smallest bedroom?", clear(120)), ("Hello", clear(120)),
                       ("Show me the bedrooms on level 3.", clear(120, third)), ("Does it meet the brief?", homes), ("Which home is the biggest?", clear(120)), ("Every bedroom must be comfortable.", queen), ("The bedrooms should be generous.", clear(150)),
                       ("How many homes are there?", some), ("How tall is Building A1?", {**homes, "metric": "max_height_ft", "op": "<=", "value": 75}),
                       ("Is the A1 trash room bigger than the one in D?", {**homes, "metric": "a1_trash_sf", "op": ">", "value": 63}), ("Is the A1 trash room bigger than the one in D?", {**homes, "metric": "a1_trash_sf", "value": 110})):
        with Model([check(spec)]) as model: review = model.review(rule)
        said = answer_in_words(review, v55)
        assert review["status"] in ("ask_clarification", "cannot_check") and not review["findings"] and len(model.asked) == 2, (rule, spec, review["status"], len(model.asked))
        assert f" {spec['value']:g} " not in said["detail"] and " of 58" not in said["detail"], (rule, said["detail"])  # what a made-up number comes to is no help
        told = json.loads(model.asked[1][-1]["content"])["hint"]
        assert "ask_clarification" in told, (rule, told)
    with Model([check(clear(120))], [call("ask_clarification", {"question": "Which size is big enough?", "kind": "clarification"})]) as model: review = model.review("Are the bedrooms big enough?")
    assert (review["status"], review["clarification_question"]) == ("ask_clarification", "Which size is big enough?"), (review["status"], review["clarification_question"])


def test_a_limit_added_to_a_stated_one_is_named() -> None:
    """The rule does state a limit. The reader is told which other one the AI added, and what the rule comes to without it."""
    wide, area = {"metric": "min_clear_side_ft", "op": ">=", "value": 12}, {"metric": "clear_sf", "op": ">=", "value": 120}
    narrow = sum(r["type"] == "bedroom" and r["min_clear_side_ft"] < 12 for r in v55["rooms"])
    for spec, added in (({"applies_to": "bedroom", "all_of": [wide, {**area, "value": 150}]}, "whether the clear floor area is at least 150 ft²"), ({"applies_to": "bedroom", **wide, "only": {"metric": "clear_sf", "op": ">", "value": 150}}, "150 ft²")):
        with Model([check(spec)]) as model: review = model.review("Every bedroom must be at least 12 feet wide.")
        said = review["clarification_question"] or ""
        assert (review["status"], failing(review)) == ("ask_clarification", []) and added in said and f"{narrow} of 58 bedrooms do not meet it." in said and "doesn't state one" not in said, (review["status"], said)
    with Model([check({"applies_to": "bedroom", "all_of": [wide, area]})], [check({"applies_to": "bedroom", **wide})]) as model: review = model.review("Every bedroom must be at least 12 feet wide.")
    assert (review["status"], len(failing(review)), len(model.asked)) == ("checked", narrow, 2), review["status"]
    with Model([check({"applies_to": "bedroom", "all_of": [wide, area]})]) as model: review = model.review("Every bedroom must be at least 12 feet wide.")  # no bedroom is under 120 sf, so there is nothing to ask, and it isn't saved with the rule
    assert (review["status"], review["specs_run"]) == ("checked", [{"applies_to": "bedroom", **wide}]), (review["status"], review["specs_run"])


def test_ten_of_46_homes_is_not_ten_percent() -> None:
    for rule in ("At least 10 of 46 homes must go to BCC families.", "At least 10 out of the 46 homes must go to BCC families.", "At least 10 among the 46 homes must go to BCC families.", "BCC families must get at least 10 of the project's 46 homes.", "10 of the 46 homes, at least, must go to BCC families.", "BCC families get no fewer than 10 homes out of 46."):
        for metric, value, right in (("bcc_share_pct", 10, False), ("bcc_share_pct", 21.7, True), ("bcc_units", 10, True)):
            with Model([check({"applies_to": "building", "metric": metric, "op": ">=", "value": value})]) as model: review = model.review(rule)
            assert (review["status"] == "checked") == right and "doesn't state one" not in (review["clarification_question"] or ""), (rule, metric, value, review["status"], review["cannot_check_reason"], review["clarification_question"])


def test_a_total_worked_out_in_the_brief_is_the_rules_own() -> None:
    """The rule says 40, the brief's next line says that 40 and 6 more make 46, and the AI checks 46: "which homes does “Add 40 units” mean?" was no question to ask."""
    homes = {"applies_to": "building", "metric": "total_units", "op": ">=", "value": 46}
    brief = "If using Parcel D, replace the 6 demolished existing units on site (requiring 6 additional units somewhere, so 40 + 6 = 46 total)."
    for rule, status in (("Add 40 units of housing to this site.", "checked"), ("The project needs 40 new homes.", "checked"), ("Add 40 units with a balcony to this site.", "ask_clarification")):
        with Model([check(homes)], [check(homes)]) as model: review = model.review(rule, brief_context=brief)
        assert (review["status"], len(model.asked)) == (status, 1 if status == "checked" else 2), (rule, review["status"], len(model.asked), review["clarification_question"])


def test_exactly_is_not_at_least() -> None:
    """"Exactly 40 homes" was answered with "at least 40": the project has 46, so it "met" the rule."""
    homes = lambda op, value=40: {"applies_to": "building", "metric": "total_units", "op": op, "value": value}
    for rule in ("The project must have exactly 40 homes.", "The project must have 40 homes exactly.", "The project must have 40 homes, no more and no less.", "The project must have 40 homes, nothing more, nothing less.", "The project must have 40 homes, no more or less.", "The project must have at least 40 homes, and no more.", "The project must have at most 40 homes and no fewer."):
        with Model([check(homes(">="))], [check(homes("=="))]) as model: review = model.review(rule)
        assert (review["status"], review["specs_run"], len(model.asked)) == ("checked", [homes("==")], 2) and "one side" in json.loads(model.asked[1][-1]["content"])["error"], (rule, review["status"], review["specs_run"], review["clarification_question"])
        with Model([check(homes(">="))], [check(homes(">="))]) as model: review = model.review(rule)
        assert review["status"] == "ask_clarification" and "to the number" in review["clarification_question"], (rule, review["status"], review["clarification_question"])
        both = {"applies_to": "building", "all_of": [{k: v for k, v in homes(op).items() if k != "applies_to"} for op in (">=", "<=")]}
        with Model([check(both)]) as model: review = model.review(rule)
        assert (review["status"], len(model.asked)) == ("checked", 1), (rule, review["status"], review["clarification_question"])
    for rule, op in (("The project must have at least 40 homes, no fewer.", ">="), ("The project must have 40 homes, and nothing less.", ">="), ("The project must have at most 50 homes, no more.", "<="), ("The project must have exactly 40 homes or more.", ">="), ("The project must have at least 40 homes and no more than 50.", None)):
        spec = homes(op, 50 if op == "<=" else 40) if op else {"applies_to": "building", "all_of": [{"metric": "total_units", "op": ">=", "value": 40}, {"metric": "total_units", "op": "<=", "value": 50}]}
        with Model([check(spec)]) as model: review = model.review(rule)
        assert (review["status"], len(model.asked)) == ("checked", 1), (rule, review["status"], review["cannot_check_reason"], review["clarification_question"])


def test_one_in_five_is_a_share_not_a_count() -> None:
    whole = lambda metric, value: {"applies_to": "building", "metric": metric, "op": ">=", "value": value}
    for rule in ("At least one in five homes must go to BCC families.", "At least 1 out of every 5 homes must go to BCC families."):
        for metric, value in (("bcc_units", 1), ("bcc_units", 5), ("bcc_units", 20), ("bcc_share_pct", 1), ("bcc_share_pct", 5)):
            with Model([check(whole(metric, value))]) as model: review = model.review(rule)
            assert review["status"] == "cannot_check" and "your check tests another number" in json.loads(model.asked[1][-1]["content"])["hint"], (rule, metric, value, review["status"], review["clarification_question"])
        with Model([check(whole("bcc_units", 1))], [check(whole("bcc_share_pct", 20))]) as model: review = model.review(rule)
        assert (review["status"], review["specs_run"]) == ("checked", [whole("bcc_share_pct", 20)]), (rule, review["status"], review["specs_run"])
    for metric, value in (("bcc_units", 10), ("bcc_share_pct", 21.74)):  # out of all 46 homes, 10 is also a number of homes
        with Model([check(whole(metric, value))]) as model: review = model.review("At least 10 of 46 homes must go to BCC families.")
        assert review["status"] == "checked", (metric, value, review["status"], review["cannot_check_reason"])


def test_a_limit_said_in_other_words_is_not_made_up() -> None:
    total = lambda metric, op, value, **more: {"applies_to": "building", "metric": metric, "op": op, "value": value, **more}
    side = lambda value, op=">=": {"applies_to": "bedroom", "metric": "min_clear_side_ft", "op": op, "value": value}
    beds = lambda metric: {"applies_to": "bedroom", "metric": metric, "op": "==", "value": True}
    lifts = {"applies_to": "building", "all_of": [{"metric": "a1_elevators", "op": ">=", "value": 1}, {"metric": "d_elevators", "op": ">=", "value": 1}]}
    for rule, spec in (
        ("Every home must reach an elevator on its own floor.", total("homes_reaching_lift", ">=", 46)), ("All homes need a clear way out to the street.", total("homes_with_continuous_egress_to_row", "==", 46)), ("Do all homes have a clear way out to the street?", total("all_units_continuous_egress_to_row", "==", True)),
        ("Every building must have its own elevator.", lifts), ("No building may be without an elevator.", lifts), ("The project needs an amenity room.", total("amenity_count", ">=", 1)), ("There has to be a bike room.", total("bike_room_sf", ">", 0)),
        ("The project must have more than 40 homes.", total("total_units", ">=", 41)), ("There must be fewer than 4 home types.", total("unit_type_count", "<=", 3)), ("The project needs 40 homes, plus the 6 that stood on Parcel D.", total("total_units", ">=", 46)),
        ("Every bedroom needs a hundred and thirty square feet.", clear(130)), ("At least a fifth of the homes must be for BCC families.", total("bcc_share_pct", ">=", 20)), ("One in five homes must be for BCC families.", total("bcc_share_pct", ">=", 20)), ("No home may be more than two hundred feet from an elevator.", total("max_door_to_lift_ft", "<=", 200)),
        ("Every bedroom must have at least 11 m² of clear floor area.", clear(118.403)), ("Every bedroom must be at least 9'-6\" wide.", side(9.5)), ("Every bedroom must be at least 10'-4\" wide.", side(10.333)), ("Every bedroom must be at least 290 cm wide.", side(9.5144)), ("Every bedroom must be at least 3 yards wide.", side(9)),
        ("Every bedroom must sleep two.", beds("two_singles_fits")), ("Every bedroom must be big enough for a queen.", beds("queen_fits")), ("There must be room for a queen-size mattress in every bedroom.", beds("queen_fits")),
        ("At least two out of every hundred homes must be for BCC families.", total("bcc_share_pct", ">=", 2)), ("Bedrooms need twice the 60 sf that code asks for.", clear(120)), ("A quarter of the homes must be for BCC families.", total("bcc_share_pct", ">=", 25)), ("The majority of the site must be open space.", total("open_space_pct", ">", 50)),
    ):
        said = overlooked(rule, spec, (), v55)
        assert said is None or "state" not in said["error"], (rule, said)
    for rule, spec in (("At least one in five homes must go to BCC families.", total("bcc_share_pct", ">=", 20)), ("Education space must be 5k sf or more.", total("education_sf", ">=", 5000)), ("Education space of at least 5.2k square feet.", total("education_sf", ">=", 5200))):
        with Model([check(spec)]) as model: review = model.review(rule)
        assert (review["status"], len(model.asked)) == ("checked", 1), (rule, review["status"], review["cannot_check_reason"], review["clarification_question"])
    with Model([check(total("bcc_units", ">=", 12))]) as model: review = model.review("At least one in five homes must go to BCC families.")
    assert review["status"] == "cannot_check" and "“At least 1 in 5 homes”" in review["cannot_check_reason"], (review["status"], review["cannot_check_reason"])
    with Model([check(total("total_units", ">=", 46))]) as model: review = model.review("The project must have at least 40 homes.", brief_context="Replace the 6 homes that stood on Parcel D.")  # the number is in the brief's other lines
    assert review["status"] == "checked", (review["status"], review["clarification_question"], review["cannot_check_reason"])


def test_a_rounded_number_goes_back_to_the_ai() -> None:
    for rule, near, exact in (("Every bedroom must have at least 11 m² of clear floor area.", clear(118), clear(118.403)), ("Every bedroom must be at least 2.9 m wide.", clear(9.5) | {"metric": "min_clear_side_ft"}, clear(9.514) | {"metric": "min_clear_side_ft"})):
        with Model([check(near)], [check(exact)]) as model: review = model.review(rule)
        assert (review["status"], len(model.asked)) == ("checked", 2) and "The rule says" in json.loads(model.asked[1][-1]["content"])["hint"], (rule, review["status"], len(model.asked))
    for rule in ("Every bedroom must be at least 10x12 ft.", "Every bedroom must be at least 10' x 12'.", "Every bedroom must be at least 10'x12'."):
        both = {"applies_to": "bedroom", "all_of": [{"metric": "min_clear_side_ft", "op": ">=", "value": 10}, {"metric": "max_clear_side_ft", "op": ">=", "value": 12}]}
        with Model([check(both)]) as model: review = model.review(rule)
        assert review["status"] == "checked", (rule, review["status"], [s["result"].get("error") for s in review["tool_trace"]])


def test_a_group_written_as_a_field_is_read_as_the_group() -> None:
    """Qwen often writes {"metric": "any_of", "value": [...]}. Sending that back costs a whole turn and says nothing new."""
    rule, tests = "Every bedroom needs 140 sf of clear floor area or a long side of 13 ft.", [{"metric": "clear_sf", "op": ">=", "value": 140}, {"metric": "max_clear_side_ft", "op": ">=", "value": 13}]
    right = [r["id"] for r in v55["rooms"] if r["type"] == "bedroom" and r["clear_sf"] < 140 and r["max_clear_side_ft"] < 13]
    for spec in ({"applies_to": "bedroom", "any_of": tests}, {"applies_to": "bedroom", "metric": "any_of", "value": tests}, {"applies_to": "bedroom", "metric": "any_of", "op": "==", "value": tests}):
        with Model([check(spec)]) as model: review = model.review(rule)
        assert (review["status"], failing(review), len(model.asked)) == ("checked", right, 1), (spec, review["status"], review["cannot_check_reason"])


def test_the_sides_of_a_room_with_only_an_area_are_not_guessed() -> None:
    """A trash room of 8 by 13 ft has more than 100 sf and is not 10 by 10."""
    with Model([check({"applies_to": "building", "metric": "min_trash_sf", "op": ">=", "value": 100})]) as model: review = model.review("Each trash room must be at least 10 by 10 feet.", load_version_data("v29"))
    assert (review["status"], failing(review), len(model.asked)) == ("cannot_check", [], 1) and "sides" in review["cannot_check_reason"], (review["status"], review["cannot_check_reason"])


def test_a_condition_counts_only_the_rooms_it_is_about() -> None:
    """"Playrooms that fit a queen must ..." says nothing about the others, so they neither meet the rule nor miss it, whichever way the AI writes that."""
    rooms = {kind: [r for r in v55["rooms"] if r["type"] == kind] for kind in ("bedroom", "playroom")}
    queen, big, d = {"metric": "queen_fits", "op": "==", "value": True}, {"metric": "clear_sf", "op": ">", "value": 140}, {"metric": "building", "op": "==", "value": "D"}
    area, side = ({"metric": metric, "op": ">=", "value": value} for metric, value in (("clear_sf", 90), ("min_clear_side_ft", 12)))
    not_big, no_queen = {**big, "op": "<="}, {**queen, "value": False}
    for rule, specs, meant, line, words in (
        ("Playrooms that fit a queen bed must be at least 90 sf.", ({"applies_to": "playroom", **area, "only": queen}, {"applies_to": "playroom", "any_of": [no_queen, area]}, {"applies_to": "playroom", "any_of": [area, no_queen]}),
         [r["id"] for r in rooms["playroom"] if r["queen_fits"]], "Clear floor area 77.7 ft², needs at least 90 ft²", "2 of 3 playrooms that fit a queen bed do not meet this rule."),
        ("Bedrooms in Building D over 140 sf must be 12 ft wide.", ({"applies_to": "bedroom", **side, "only": {"all_of": [d, big]}}, {"applies_to": "bedroom", "only": d, "any_of": [not_big, side]}),
         [r["id"] for r in rooms["bedroom"] if r["building"] == "D" and r["clear_sf"] > 140], "Shorter side 11.6 ft, needs at least 12 ft", "1 of 12 bedrooms in Building D, with more than 140 ft² of clear floor area, does not meet this rule."),
    ):
        for spec in specs:
            with Model([check(spec)]) as model: review = model.review(rule)
            said = answer_in_words(review, v55)
            assert (review["status"], said["headline"], len(model.asked)) == ("checked", words, 1), (spec, review["status"], said["headline"], said["detail"])
            assert set(said["verdicts"]) == set(meant) and {f["line"] for f in said["findings"]} == {line}, (spec, said["verdicts"], said["findings"])
    for spec in ({"applies_to": "bedroom", **side, "value": 20, "only": {**big, "value": 300}}, {"applies_to": "bedroom", "any_of": [{**not_big, "value": 300}, {**side, "value": 20}]}):
        with Model([check(spec)]) as model: review = model.review("Bedrooms over 300 sf must be at least 20 ft wide.")
        assert (review["status"], review["cannot_check_reason"]) == ("cannot_check", "No bedrooms with more than 300 ft² of clear floor area were measured in v55."), (spec, review["status"], review["cannot_check_reason"])
    both = {"applies_to": "bedroom", "all_of": [{"any_of": [not_big, side]}, {"any_of": [not_big, queen]}]}
    with Model([check(both)]) as model: review = model.review("Bedrooms over 140 sf must be 12 ft wide and fit a queen bed.")
    assert review["specs_run"] == [{"applies_to": "bedroom", "only": big, "all_of": [side, queen]}], (review["status"], review["specs_run"])
    for rule in ("Bedrooms where a queen fits must be at least 11 ft wide.", "Any bedroom where a queen bed can fit needs to be 11 ft wide."):
        with Model([check({"applies_to": "bedroom", **side, "value": 11, "only": queen})]) as model: review = model.review(rule)
        assert (review["status"], len(model.asked)) == ("checked", 1), (rule, review["status"], review["clarification_question"])
    turned = {"applies_to": "bedroom", **side, "only": {"all_of": [d, not_big]}}  # the smaller ones: the opposite of what the rule says
    with Model([check(turned)]) as model: review = model.review("Bedrooms in Building D over 140 sf must be 12 ft wide.")
    assert (review["status"], failing(review), len(model.asked)) == ("ask_clarification", [], 2), (review["status"], failing(review))
    mixed = {"applies_to": "bedroom", **side, "only": {"any_of": [d, big]}}
    with Model([check(mixed)]) as model: review = model.review("Bedrooms in Building D or over 140 sf must be 12 ft wide.")
    assert review["status"] in ("ask_clarification", "cannot_check") and not failing(review), review["status"]


def test_five_thousand_square_feet_in_short() -> None:
    for words in ("5k sf", "5k-sf", "5 k sf", "5,000-sf"):
        with Model([check({"applies_to": "building", "metric": "education_sf", "op": ">=", "value": 5000})]) as model: review = model.review(f"Education space must be at least {words}.")
        assert (review["status"], len(model.asked)) == ("checked", 1), (words, review["status"], review["cannot_check_reason"])


def test_a_very_long_text_is_not_read_as_one_rule() -> None:
    with Model([check(clear(120))]) as model: review = model.review("Every bedroom must have at least 120 sf of clear floor area. " * 60)
    assert (review["status"], model.asked, review["findings"]) == ("ask_clarification", [], []) and "one rule at a time" in review["clarification_question"], (review["status"], review["clarification_question"])


def test_rooms_picked_by_a_size_or_a_bed() -> None:
    queen, rooms = {"metric": "queen_fits", "op": "==", "value": True}, {kind: [r for r in v55["rooms"] if r["type"] == kind] for kind in ("bedroom", "playroom")}
    third = {"metric": "level", "op": "==", "value": 3}
    small = [r["id"] for r in rooms["playroom"] if r["queen_fits"] and r["min_clear_side_ft"] < 8.5]
    narrow = [r["id"] for r in rooms["bedroom"] if r["clear_sf"] < 130 and r["min_clear_side_ft"] < 10 and r["level"] == 3]
    side = lambda scope, value, only: {"applies_to": scope, "metric": "min_clear_side_ft", "op": ">=", "value": value, "only": only}
    assert small and narrow
    for rule, spec, fail in (
        ("Playrooms that can fit a queen must have a short side of 8'-6\" or more.", side("playroom", 8.5, queen), small),
        ("Bedrooms on level 3 under 130 sf clear need a short side of at least 10 ft.", side("bedroom", 10, {"all_of": [third, {"metric": "clear_sf", "op": "<", "value": 130}]}), narrow),
        ("Flag playrooms that can fit a queen and have a short side under 8'-6\".", {**side("playroom", 8.5, queen), "op": "<", "mode": "flag_if"}, small),
    ):
        with Model([check(spec)]) as model: review = model.review(rule)
        assert (review["status"], failing(review), len(model.asked)) == ("checked", fail, 1), (rule, review["status"], failing(review), review["cannot_check_reason"], review["clarification_question"])


def test_rooms_where_a_bed_does_not_fit_are_not_the_ones_where_it_does() -> None:
    small = {"applies_to": "playroom", "metric": "clear_sf", "op": ">=", "value": 75}
    fits = lambda yes: {**small, "only": {"metric": "queen_fits", "op": "==", "value": yes}}
    for words in ("where a queen doesn't fit", "where a queen bed does not fit", "where a queen won't fit", "where a queen can't fit", "where no queen fits", "that don't fit a queen"):
        with Model([check(fits(False))]) as model: review = model.review(f"Playrooms {words} must have at least 75 sf.")
        assert (review["status"], len(failing(review)), len(model.asked)) == ("checked", 7, 1), (words, review["status"], len(failing(review)))
        with Model([check(fits(True))]) as model: review = model.review(f"Playrooms {words} must have at least 75 sf.")
        assert review["status"] in ("cannot_check", "ask_clarification") and not review["findings"], (words, review["status"])


def test_both_mistakes_in_a_check_are_named_at_once() -> None:
    """"Micro bedrooms over 100 sf need ..." lets the smaller ones off. The AI asks for both, so its first limit has to be turned around, and one of the two has to be enough."""
    micro, side = {"metric": "room", "op": "==", "value": "MICRO BEDROOM"}, {"metric": "min_clear_side_ft", "op": ">=", "value": 9.5}
    rule = "Micro bedrooms over 100 sf need a 9'-6\" short side at least."
    wrong, right = ({"applies_to": "bedroom", "only": micro, group: [{"metric": "clear_sf", "op": op, "value": 100}, side]} for group, op in (("all_of", ">"), ("any_of", "<=")))
    with Model([check(wrong)], [check(right)]) as model: review = model.review(rule)
    hint = json.loads(model.asked[1][-1]["content"])["hint"]
    assert "turn that comparison around" in hint and "any_of instead of all_of" in hint, hint
    assert (review["status"], failing(review), len(model.asked)) == ("checked", [r["id"] for r in v55["rooms"] if r["room"] == "MICRO BEDROOM" and r["min_clear_side_ft"] < 9.5], 2), (review["status"], failing(review), review["clarification_question"])
    neither = {"applies_to": "bedroom", "any_of": [{"metric": "clear_sf", "op": ">=", "value": 140}, {"metric": "max_clear_side_ft", "op": ">=", "value": 12.916667}], "mode": "flag_if"}
    with Model([check(neither)]) as model: review = model.review("Flag any bedroom that has neither 140 sf of clear area nor a long side of at least 12'-11\".")
    both = sum(r["type"] == "bedroom" and r["clear_sf"] < 140 and r["max_clear_side_ft"] < 12 + 11 / 12 for r in v55["rooms"])
    assert review["status"] == "ask_clarification" and f"{both} of 58 bedrooms are flagged by it." in review["clarification_question"], (both, review["clarification_question"])


def test_readings_that_come_to_the_same_rooms_are_not_asked_about() -> None:
    """Micro bedrooms are only in three-bedroom homes, so "the micro bedroom in each 3-bedroom home" is every micro bedroom."""
    micro, others = {"metric": "room", "op": "==", "value": "MICRO BEDROOM"}, {"metric": "room", "op": "!=", "value": "MICRO BEDROOM"}
    in_three = {"all_of": [micro, {"metric": "home_bedrooms", "op": "==", "value": 3}]}
    with Model([check(clear(80, micro))]) as model: review = model.review("The micro bedroom in each 3-bedroom home must have at least 80 sf of clear area.")
    assert (review["status"], failing(review), len(model.asked)) == ("checked", [], 1), (review["status"], review["clarification_question"])
    rule = "Bedrooms must be at least 130 sf clear; in three-bedroom homes the micro bedroom may be 80 sf."
    for only in (in_three, micro):
        with Model([check(clear(130, others)), check(clear(80, only))]) as model: review = model.review(rule)
        assert (review["status"], len(failing(review)), len(model.asked)) == ("checked", 3, 1), (review["status"], review["clarification_question"])


def test_when_both_readings_come_to_the_same_answer_there_is_nothing_to_ask() -> None:
    """Every bedroom has 100 sf and a 7 ft side, so it makes no difference whether one of the two is enough."""
    rule, two = "Bedrooms need 100 sf clear and a 7 ft short side.", [{"metric": "clear_sf", "op": ">=", "value": 100}, {"metric": "min_clear_side_ft", "op": ">=", "value": 7}]
    with Model([check({"applies_to": "bedroom", "any_of": two})]) as model: review = model.review(rule)
    assert (review["status"], failing(review), len(model.asked)) == ("checked", [], 2), (review["status"], review["clarification_question"])


def test_a_part_of_a_check_that_changes_nothing_is_looked_at_again() -> None:
    """"At least 80 sf, and either at least 80 sf or no queen fits" says no more than "at least 80 sf". On v55, 9 of the 10 playrooms are under 80 sf, and 2 of those 9 take a queen."""
    rule, big, no_queen = "Playrooms that take a queen bed need at least 80 sf of clear floor area.", {"metric": "clear_sf", "op": ">=", "value": 80}, {"metric": "queen_fits", "op": "==", "value": False}
    some, every = {"applies_to": "playroom", "any_of": [big, no_queen]}, {"applies_to": "playroom", "all_of": [big, {"any_of": [big, no_queen]}]}
    with Model([check(every)], [check(some)]) as model: review = model.review(rule)
    assert (review["status"], len(failing(review)), len(model.asked)) == ("checked", 2, 2), (review["status"], len(failing(review)), len(model.asked))
    with Model([check(every)]) as model: review = model.review(rule)
    said = answer_in_words(review, v55)["detail"]
    assert review["status"] == "ask_clarification" and "9 of 10 playrooms do not meet it." in said and "2 of 3 playrooms that fit a queen bed do not meet it." in said, (review["status"], said)


def test_a_check_in_a_shape_nobody_expects_is_an_error_not_a_crash() -> None:
    size = {"metric": "clear_sf", "op": ">=", "value": 120}
    for odd in ({"all_of": 5}, {"any_of": "clear_sf"}, {"all_of": [size, 7]}, {"all_of": [size, {"any_of": 3}]}, {"any_of": [size, {"all_of": {"metric": "clear_sf"}}]}, {"all_of": {"metric": "clear_sf"}}, {"metric": ["clear_sf"], "op": ">=", "value": 120},
                {"any_of": [{"all_of": []}, size]}, {"any_of": [{}]}, {"mode": "flag_if", "all_of": [{}, {**size, "op": "<"}]}, {"all_of": [size, {"any_of": None}]}):
        with Model([check({"applies_to": "bedroom", **odd})]) as model: review = model.review("Every bedroom needs at least 120 sf of clear floor area.")
        assert review["status"] != "checked" and not review["findings"], (odd, review["status"])


def test_a_condition_in_a_shape_nobody_expects_is_an_error_not_a_crash() -> None:
    for only in ({"metric": ["level"], "op": "==", "value": 3}, {"metric": {"a": 1}, "value": 3}, {"any_of": "level 3"}, {"any_of": 5}, {"any_of": [None]}, {"metric": "clear_sf", "op": ">", "value": "big"}, {"metric": "clear_sf"}, {"all_of": [{"metric": "queen_fits", "op": ">", "value": 1}]}, ["level", 3], "level 3", 3):
        with Model([check({**clear(130), "only": only})]) as model: review = model.review("Every bedroom on level 3 must have at least 130 sf of clear floor area.")
        assert review["status"] in ("cannot_check", "ask_clarification") and not review["findings"], (only, review["status"])


def test_a_condition_with_an_unknown_word_can_be_corrected() -> None:
    rule, right = "Every bedroom on levels 2 and 3 must have at least 130 sf of clear floor area.", {"metric": "level", "op": "==", "value": [2, 3]}
    with Model([check(clear(130, {**right, "op": "between"}))], [check(clear(130, right))]) as model: review = model.review(rule)
    assert (review["status"], len(failing(review)), len(model.asked)) == ("checked", 5, 2), (review["status"], review["cannot_check_reason"], len(model.asked))


def test_the_top_floor_of_one_building_or_all_of_the_other() -> None:
    a1, d = ({"metric": "building", "op": "==", "value": b} for b in ("A1", "D"))
    with Model([check(clear(130, {"any_of": [{"all_of": [a1, TOP]}, d]}))]) as model: review = model.review("Bedrooms on the top floor of Building A1 or in Building D must have at least 130 sf.")
    assert (review["status"], len(failing(review)), len(model.asked)) == ("checked", 3, 1), (review["status"], review["clarification_question"])  # 1 of the 2 up there, and 2 of the 15 in D
    with Model([check(clear(130, TOP))]) as model: review = model.review("Bedrooms on the top floor of Building A1 or Building D must have at least 130 sf.")
    assert (review["status"], len(failing(review)), len(model.asked)) == ("checked", 1, 1), (review["status"], review["clarification_question"])


def test_what_no_second_try_can_fix_is_refused_at_once() -> None:
    for rule, spec, why in (
        ("Bedrooms in corner units must have 130 sf of clear floor area.", clear(130), "corner units"),
        ("Bedrooms on level 9 must have 130 sf of clear floor area.", clear(130, {"metric": "level", "op": "==", "value": 9}), "No bedrooms on level 9"),
    ):
        with Model([check(spec)]) as model: rev = model.review(rule)
        assert rev["status"] == "cannot_check" and why in rev["cannot_check_reason"], (rule, rev["status"], rev["cannot_check_reason"])
        assert len(model.asked) == 1, f"{rule}: asked {len(model.asked)} times"


def test_limits_that_cannot_both_be_met_are_asked_about() -> None:
    at_least, at_most = {"metric": "clear_sf", "op": ">=", "value": 120}, {"metric": "clear_sf", "op": "<=", "value": 110}
    every, micro = {"applies_to": "bedroom"}, {"applies_to": "bedroom", "only": {"metric": "room", "op": "==", "value": "MICRO BEDROOM"}}
    rule = "Every bedroom must have at least 120 square feet of clear floor area. Also, no bedroom may exceed 110 square feet of clear floor area."
    for rule, checks in (
        (rule, [{**every, **at_least}, {**every, **at_most}]),  # the AI split it, so each check looks fine alone
        (rule, [{**every, "all_of": [at_least, at_most]}]),
        ("Every bedroom must have at least 120 sf of clear floor area. Micro bedrooms must have at most 110 sf of clear floor area.", [{**every, **at_least}, {**micro, **at_most}]),
    ):
        with Model([check(spec) for spec in checks]) as model: rev = model.review(rule)
        assert (rev["status"], rev["findings"], rev["specs_run"]) == ("ask_clarification", [], []), (rev["status"], len(rev["findings"]), rev["specs_run"])
        assert "at least 120 ft²" in rev["clarification_question"] and "at most 110 ft²" in rev["clarification_question"] and "both" in rev["clarification_question"], rev["clarification_question"]
        assert all("error" in step["result"] for step in rev["tool_trace"]) and rev["evidence_gate"]["passed"] and len(model.asked) == 1


def test_a_limit_no_room_could_fail_is_asked_about() -> None:
    with Model([check(clear(0))]) as model: rev = model.review("Every bedroom must have at least 0 sf of clear floor area.")
    assert rev["status"] == "ask_clarification" and "at least 0 ft²" in rev["clarification_question"], (rev["status"], rev["clarification_question"], rev["cannot_check_reason"])
    empty = {"applies_to": "building", "metric": "a1_trash_sf", "op": ">=", "value": 0}  # the rule has no 0 in it: the AI made that up
    with Model([check(empty)], [call("ask_clarification", {"kind": "cannot_check", "question": "The two trash rooms are saved one by one."})]) as model:
        rev = model.review("The waste hauler needs 275 sq ft of trash-room space in the project.")
    assert (rev["status"], rev["cannot_check_reason"]) == ("cannot_check", "The two trash rooms are saved one by one."), (rev["status"], rev["clarification_question"], rev["cannot_check_reason"])


def test_limits_on_the_same_rooms_are_one_check() -> None:
    side = {"applies_to": "bedroom", "metric": "min_clear_side_ft", "op": ">=", "value": 9.5}
    mail = {"applies_to": "building", "metric": "min_mail_sf", "op": ">=", "value": 150}
    rule = "Every bedroom must have at least 130 sf of clear floor area and a shorter side of at least 9.5 ft. Every building needs a trash room of 100 sf and a mail room of 150 sf."
    with Model([check(clear(130)), check(TRASH), check(side), check(mail)]) as model: rev = model.review(rule)
    beds, building = rev["specs_run"]
    assert beds == {"applies_to": "bedroom", "all_of": [{"metric": "clear_sf", "op": ">=", "value": 130}, {"metric": "min_clear_side_ft", "op": ">=", "value": 9.5}]}, beds
    assert [c["metric"] for c in building["all_of"]] == ["min_trash_sf", "min_mail_sf"], building
    failed = [r["id"] for r in v55["rooms"] if r["type"] == "bedroom" and (r["clear_sf"] < 130 or r["min_clear_side_ft"] < 9.5)]
    assert sorted(failing(rev)) == sorted([*failed, "building:min_trash_sf"]) and rev["evidence_gate"]["passed"], failing(rev)
    under = {**clear(125), "op": "<"}, {**side, "op": "<"}
    with Model([check(spec, mode="flag_if") for spec in under]) as model:
        rev = model.review("Flag any bedroom with less than 125 sf of clear floor area. Flag any bedroom with a shorter side under 9.5 ft.")
    failed = [r["id"] for r in v55["rooms"] if r["type"] == "bedroom" and (r["clear_sf"] < 125 or r["min_clear_side_ft"] < 9.5)]
    assert len(rev["specs_run"]) == 1 and "any_of" in rev["specs_run"][0] and sorted(failing(rev)) == sorted(failed), (rev["specs_run"], len(rev["findings"]))


def test_a_check_that_says_more_takes_the_place_of_the_first_one() -> None:
    small, both_beds = {"metric": "clear_sf", "op": ">=", "value": 80}, {"metric": "queen_fits", "op": "==", "value": False}
    whole = {"applies_to": "playroom", "any_of": [small, both_beds]}
    with Model([check({"applies_to": "playroom", **small})], [check(whole)]) as model: rev = model.review("Playrooms that take a queen still need 80 sf clear minimum.")
    assert rev["specs_run"] == [{"applies_to": "playroom", "only": {**both_beds, "value": True}, **small}] and "a queen bed" in model.asked[1][-1]["content"], (rev["specs_run"], model.asked[1][-1])
    or_bigger = {"any_of": [{"metric": "queen_fits", "op": "==", "value": True}, {"metric": "clear_sf", "op": ">=", "value": 130}]}
    with Model([check(clear(120))], [check({"applies_to": "bedroom", **or_bigger})]) as model:  # another number for the same thing: both limits hold
        rev = model.review("Every bedroom must have at least 120 sf of clear floor area. One that can't take a queen bed needs 130 sf of clear floor area.")
    assert rev["specs_run"] == [{"applies_to": "bedroom", "all_of": [{k: v for k, v in clear(120).items() if k != "applies_to"}, or_bigger]}], rev["specs_run"]


def test_a_check_on_only_the_rooms_of_some_size_takes_the_place_of_the_one_on_all() -> None:
    """Both would count the same rooms twice, and the ones the rule isn't about."""
    queen, big = {"metric": "queen_fits", "op": "==", "value": True}, {"metric": "clear_sf", "op": ">", "value": 140}
    side = {"applies_to": "bedroom", "metric": "min_clear_side_ft", "op": ">=", "value": 12}
    for rule, every, few, fail in (("Playrooms that fit a queen bed must have at least 90 sf.", {"applies_to": "playroom", "metric": "clear_sf", "op": ">=", "value": 90}, queen, 2), ("Bedrooms over 140 sf must be at least 12 ft wide.", side, big, 10)):
        only = {**every, "only": few}
        for turns in ([[check(every)], [check(only)]], [[check(every), check(only)]], [[check(only), check(every)]]):
            with Model(*turns) as model: review = model.review(rule)
            assert (review["status"], review["specs_run"], len(failing(review)), review["evidence_gate"]["passed"]) == ("checked", [only], fail, True), (rule, turns, review["specs_run"], len(failing(review)))
    with Model([check(clear(120))], [check({**side, "only": big})]) as model: review = model.review("Every bedroom must have at least 120 sf. Bedrooms over 140 sf must be at least 12 ft wide.")
    assert (len(review["specs_run"]), len(failing(review))) == (2, 10), review["specs_run"]  # two limits: both stand
    more = {"applies_to": "bedroom", "all_of": [{k: v for k, v in side.items() if k != "applies_to"}, {"metric": "clear_sf", "op": ">=", "value": 150}], "only": big}
    for rule, specs in (("Every bedroom must be at least 12 ft wide. Bedrooms over 140 sf must be at least 12 ft wide and have at least 150 sf.", [side, more]), ("Bedrooms over 140 sf must be at least 12 ft wide and have at least 150 sf.", [more])):
        with Model([check(side)], [check(more)]) as model: review = model.review(rule)  # said twice, it is a limit for every bedroom too
        assert review["specs_run"] == specs, (rule, review["specs_run"])


def test_a_limit_for_every_room_stays_beside_the_one_for_some() -> None:
    """The AI repeats the general limit in its check on the large rooms. That must not hide the small ones that miss it."""
    def bedrooms(*tests: dict, only: dict | None = None) -> dict: return {"applies_to": "bedroom", **(tests[0] if len(tests) == 1 else {"all_of": [*tests]}), **({"only": only} if only else {})}
    def wide(feet: float, side: str = "min") -> dict: return {"metric": f"{side}_clear_side_ft", "op": ">=", "value": feet}
    queen, big, in_d = {"metric": "queen_fits", "op": "==", "value": True}, {"metric": "clear_sf", "op": ">", "value": 140}, {"metric": "building", "op": "==", "value": "D"}
    for rule, every, few in (
        ("Every bedroom must be at least 10 ft wide, and bedrooms over 140 sf must also fit a queen bed.", bedrooms(wide(10)), bedrooms(wide(10), queen, only=big)),
        ("Every bedroom must be at least 10 ft wide. Bedrooms over 140 sf must also be at least 12 ft long.", bedrooms(wide(10)), bedrooms(wide(10), wide(12, "max"), only=big)),
        ("Bedrooms over 140 sf must fit a queen bed. Every bedroom must be at least 10 ft wide.", bedrooms(wide(10)), bedrooms(queen, wide(10), only=big)),
        ("All bedrooms need a 10 ft minimum width; any bedroom larger than 140 sf also needs room for a queen bed.", bedrooms(wide(10)), bedrooms(wide(10), queen, only=big)),
    ):
        for turns in ([[check(every)], [check(few)]], [[check(every), check(few)]], [[check(few), check(every)]]):
            with Model(*turns) as model: review = model.review(rule)
            assert (review["status"], len(review["specs_run"]), len(failing(review))) == ("checked", 2, 10), (rule, review["status"], review["specs_run"], len(failing(review)))
        with Model([check(few)]) as model: review = model.review(rule)  # it never checks the small ones
        assert review["status"] == "partial" and "in every bedroom, and that was only checked in some" in review["cannot_check_reason"], (rule, review["status"], review["cannot_check_reason"])
    for rule, every, few, kept, fail in (  # the limit is only for some: the narrower check takes the place of the other, or of that part of it
        ("Bedrooms in Building D over 140 sf must be 12 ft wide.", bedrooms(wide(12), only=in_d), bedrooms(wide(12), only={"all_of": [in_d, big]}), [bedrooms(wide(12), only={"all_of": [in_d, big]})], 1),
        ("Bedrooms must be at least 12 ft wide if they are over 140 sf.", bedrooms(wide(12)), bedrooms(wide(12), only=big), [bedrooms(wide(12), only=big)], 10),
        ("The width must be at least 12 ft in bedrooms over 140 sf.", bedrooms(wide(12)), bedrooms(wide(12), only=big), [bedrooms(wide(12), only=big)], 10),
        ("A queen must fit in every bedroom over 140 sf.", bedrooms(queen), bedrooms(queen, only=big), [bedrooms(queen, only=big)], 0), ("A queen must fit if a bedroom is over 140 sf.", bedrooms(queen), bedrooms(queen, only=big), [bedrooms(queen, only=big)], 0),
        *((f"A queen must fit in {words}.", bedrooms(queen), bedrooms(queen, only={**big, "op": ">="}), [bedrooms(queen, only={**big, "op": ">="})], 0) for words in ("all bedrooms of at least 140 sf", "bedrooms with 140 sf or more", "any bedroom that has at least 140 sf")),
        ("Bedrooms over 140 sf must be at least 12 ft wide and must fit a queen bed.", bedrooms(wide(12)), bedrooms(wide(12), queen, only=big), [bedrooms(wide(12), queen, only=big)], 10),
        ("Every bedroom must be at least 10 ft wide, and bedrooms over 140 sf must be at least 12 ft wide.", bedrooms(wide(10), wide(12)), bedrooms(wide(12), only=big), [bedrooms(wide(10)), bedrooms(wide(12), only=big)], 20),
    ):
        with Model([check(every)], [check(few)]) as model: review = model.review(rule)
        assert (review["specs_run"], len(failing(review)), review["evidence_gate"]["passed"]) == (kept, fail, True), (rule, review["specs_run"], len(failing(review)))


def test_something_that_is_not_saved_is_not_passed_over() -> None:
    """The AI checks the size and forgets the window. "All 58 bedrooms meet this rule" would hide a bedroom without one."""
    size, homes = clear(120), {"applies_to": "building", "metric": "total_units", "op": ">=", "value": 40}
    queen, lift = {"applies_to": "bedroom", "metric": "queen_fits", "op": "==", "value": True}, {"applies_to": "building", "metric": "homes_reaching_lift", "op": ">=", "value": 46}
    for rule, spec, words in (
        ("Every bedroom must have at least 120 sf and a window.", size, "a window"), ("Every bedroom must have at least 120 sf and an operable window.", size, "an operable window"),
        ("Every bedroom must be at least 120 sf with a closet.", size, "a closet"), ("Every bedroom must have 120 sf and its own bathroom.", size, "its own bathroom"),
        ("Every bedroom must have at least 120 sf, a queen bed and natural light.", {"applies_to": "bedroom", "all_of": [{"metric": "clear_sf", "op": ">=", "value": 120}, {"metric": "queen_fits", "op": "==", "value": True}]}, "natural light"),
        ("Flag any bedroom under 120 sf or without a window.", {**size, "op": "<", "mode": "flag_if"}, "a window"),
        ("Provide at least 40 homes and 30 parking spaces.", homes, "30 parking"), ("The project must have at least 40 homes and a roof garden.", homes, "a roof garden"),
        ("There must be at least 3 different home types, all with balconies.", {"applies_to": "building", "metric": "unit_type_count", "op": ">=", "value": 3}, "balconies"),
        ("Every bedroom must fit a queen bed and a desk.", queen, "a desk"), ("Every bedroom must fit a desk and a queen bed.", queen, "a desk"), ("Every bedroom must fit a queen bed and two nightstands.", queen, "2 nightstands"),
        ("Every bedroom must be at least 120 sf and quiet.", size, "quiet"), ("Every bedroom must be quiet and at least 120 sf.", size, "quiet"), ("Every bedroom must be at least 120 sf and square.", size, "square"),
        ("Bedrooms must take a queen bed with a nightstand on each side.", queen, "a nightstand on each side"), ("Bedrooms must take a queen bed with space for two nightstands.", queen, "space for 2 nightstands"), ("Every bedroom must be at least 120 sf, quiet.", size, "quiet"), ("Every bedroom must be at least 120 sf, meeting the window requirements.", size, "meeting the window requirements"),
        ("Every bedroom must be at least 120 sf, in line with the noise standard.", size, "the noise standard"), ("Every bedroom must be at least 120 sf, and meet the building code.", size, "meet the building code"), ("Every bedroom must be at least 120 sf, with a margin.", size, "a margin"), ("Every bedroom must be 120 sf, smaller is fine.", size, "fine"),
        *((f"Every bedroom must be at least 120 sf, {words}.", size, words) for words in ("approximately", "roughly", "give or take", "more or less")), ("Every bedroom must be about 120 sf.", size, "about"), ("The project must have at least 40 homes, roughly.", {"applies_to": "building", "metric": "total_units", "op": ">=", "value": 40}, "roughly"),
        ("Every bedroom must be at least 120 sf, approximately, and 10 ft wide.", {"applies_to": "bedroom", "all_of": [{"metric": "clear_sf", "op": ">=", "value": 120}, {"metric": "min_clear_side_ft", "op": ">=", "value": 10}]}, "approximately"),
        ("Every bedroom must be at least 120 sf, a queen bed and quiet.", {"applies_to": "bedroom", "all_of": [{"metric": "clear_sf", "op": ">=", "value": 120}, {"metric": "queen_fits", "op": "==", "value": True}]}, "quiet"),
        ("Every bedroom must be at least 120 sf and face the courtyard.", size, "face the courtyard"), ("Every bedroom must be at least 120 sf and close to a bathroom.", size, "close to a bathroom"),
        ("Every bedroom must be at least 120 sf and cost less than $900 a month.", size, "cost less than $900 a month"), ("Every home must reach an elevator without stairs or ramps.", lift, "ramps"),
    ):
        with Model([check(spec)]) as model: review = model.review(rule)
        assert review["status"] == "partial" and f"The rule also says “{words}" in review["cannot_check_reason"], (rule, review["status"], review["cannot_check_reason"])
    for rule in ("Bedrooms must be at least 120 sf, not counting closets.", "Bedrooms must be at least 120 sf, exclusive of closets and bathrooms.", "Bedrooms must be at least 120 sf, closets not included.", "Every bedroom must have at least 120 square feet of floor area, enough for a bed, a desk and a closet.",
                 "Keep every bedroom at 120 sf or more, so that it has room for a bed and a wardrobe.", "Every bedroom must have at least 120 sf of clear floor area, measured without the closets.", "Every bedroom must have at least 120 sf with the closet doors closed.",
                 "Every bedroom must be at least 120 sf, so that a bed and a desk fit.", "Every bedroom must be at least 120 sf and comfortable.", "Every bedroom must be at least 120 sf, and we mean it.", "Every bedroom must be at least 120 sf and no exceptions.",
                 "Every bedroom must have at least 120 sf and nothing less.", "Every bedroom must be at least 120 sf, and this goes for both buildings.", "The bedrooms must be a good size and at least 120 sf.", "Every bedroom must be at least 120 sf, and the city must approve it.",
                 "Bedrooms must be at least 120 sf, matching the city code.", "Bedrooms must be 120 sf minimum, consistent with HUD guidance.", "Bedrooms need to be at least 120 sf, full stop.", "Bedrooms must be at least 120 sf, else redesign them.", "Bedrooms must be at least 120 sf, the larger the better.",
                 "Bedrooms must be at least 120 sf, matching the city code and the brief.", "Bedrooms must be at least 120 sf, according to the city.", "Bedrooms must have at least 120 sf measured precisely.", "Bedrooms must be at least 120 sf measured exactly.", "What about the bedrooms? They must be at least 120 sf.", "Bedrooms must have a clear floor area of at least 120 sf, in line with the brief and the code."):
        with Model([check(size)]) as model: review = model.review(rule)
        assert review["status"] == "checked", (rule, review["status"], review["cannot_check_reason"], review["clarification_question"])


def test_words_that_belong_to_what_was_measured_are_not_left_out() -> None:
    """The brief's own line on BCC homes came back as half checked: "two or more bedrooms" is part of what that number counts."""
    def whole(*tests: tuple) -> dict:
        tests = [dict(zip(("metric", "op", "value"), t)) for t in tests]
        return {"applies_to": "building", **(tests[0] if len(tests) == 1 else {"all_of": tests})}
    big = ("bcc_2plus_br_units", ">=", 8)
    for rule, spec in (
        ("At least 8 of the BCC homes must have two or more bedrooms.", whole(big)), ("At least 8 BCC homes must have at least 2 bedrooms.", whole(big)), ("At least 8 BCC homes with 2+ bedrooms.", whole(big)),
        ("At least 20 percent of the homes must be for BCC families, and at least 8 of those must have two or more bedrooms.", whole(("bcc_share_pct", ">=", 20), big)),
        ("The walk from the front door to the elevator must be no more than 200 ft and have no more than 10 turns.", whole(("max_door_to_lift_ft", "<=", 200), ("max_door_to_lift_turns", "<=", 10))),
        ("The project must have 3 amenity spaces, each at least 600 sf.", whole(("amenity_count", ">=", 3), ("amenity_min_sf", ">=", 600))),
        ("No home may be farther than 200 ft from the elevator, walking distance.", whole(("max_door_to_lift_ft", "<=", 200))),
    ):
        with Model([check(spec)]) as model: review = model.review(rule)
        assert review["status"] == "checked", (rule, review["status"], review["cannot_check_reason"], review["clarification_question"])
    for rule, spec, words in (("At least 20 BCC homes, and at least 2 bedrooms in each home.", whole(("bcc_units", ">=", 20)), "at least 2 bedrooms"),
                              ("Every home must have a safe and direct route to the street.", whole(("all_units_continuous_egress_to_row", "==", True)), "a safe and direct route to the street")):
        with Model([check(spec)]) as model: review = model.review(rule)
        assert review["status"] == "partial" and f"The rule also says “{words}" in review["cannot_check_reason"], (rule, review["status"], review["cannot_check_reason"])


def test_the_ai_is_asked_to_look_again_not_told_what_to_say() -> None:
    """The second reading of the words can be the wrong one. So the AI hears what its check does, and may stand by it. He is asked then."""
    most, least = {**clear(130), "op": "<="}, clear(130)
    rule = "Every bedroom must have at least 130 sf of clear floor area."
    with Model([check(most)], [check(least)]) as model: rev = model.review(rule)
    asked = json.loads(model.asked[1][-1]["content"])["hint"]
    assert "a bedroom passes when clear_sf is below 130 and fails when it is above 130" in asked and "send exactly the same one again" in asked, asked
    assert (rev["status"], rev["specs_run"], rev["assumptions"]) == ("checked", [least], []), (rev["status"], rev["specs_run"], rev["assumptions"])
    for again, results in (  # the same reading, whichever way it is written
        (check(most), ("at most 130 ft²: 45 of 58 bedrooms do not meet it.", "at least 130 ft²: 13 of 58 bedrooms do not meet it.")),
        (check({**clear(130), "op": ">"}, mode="flag_if"), ("more than 130 ft²: 45 of 58 bedrooms are flagged by it.", "less than 130 ft²: 13 of 58 bedrooms are flagged by it.")),
    ):
        with Model([check(most)], [again]) as model: rev = model.review(rule)
        assert rev["status"] == "ask_clarification" and len(model.asked) == 2, (rev["status"], rev["cannot_check_reason"], len(model.asked))
        assert all(result in rev["clarification_question"] for result in ("which way this limit goes", *results)), rev["clarification_question"]


def test_a_verdict_behind_the_limit_says_what_fails() -> None:
    """The unseen exam's two wrong answers: the words after the limit, or a source named before it, hid what the rule throws out."""
    def queen(fits: bool, scope: str = "playroom") -> dict: return {"applies_to": scope, "metric": "queen_fits", "op": "==", "value": fits}
    small, low = {**clear(130), "op": "<"}, {**clear(130), "op": ">="}
    for rule, wrong, right, flag in (
        ("No queen in the playroom = fail.", queen(False), queen(True), {}), ("No queen bed in a playroom is a fail.", queen(False), queen(True), {}), ("no queen in any playroom: reject", queen(False), queen(True), {}),
        ("Under 130 sf in any bedroom is not allowed.", {**clear(130), "op": "<="}, clear(130), {}),
        ("Per note 4: any bedroom not at least 130 SF shall be flagged.", low, small, {"mode": "flag_if"}), ("Note 12 - bedrooms not at least 130 sf are rejected.", low, small, {"mode": "flag_if"}),
        ("Sheet A-201: any bedroom under 130 sf shall be flagged.", low, small, {"mode": "flag_if"}), ("From the brief: any bedroom under 130 sf is a fail.", {**clear(130), "op": "<"}, clear(130), {}),
    ):
        with Model([check(wrong, **flag)], [check(right, **flag)]) as model: rev = model.review(rule)
        assert rev["status"] == "checked" and [{k: v for k, v in s.items() if k != "mode"} for s in rev["specs_run"]] == [right], (rule, rev["status"], rev["specs_run"], rev["clarification_question"])
        assert overlooked(rule, {**right, **flag}) is None, (rule, overlooked(rule, {**right, **flag}))


def test_the_ai_is_asked_whether_one_limit_is_enough() -> None:
    size, side = {"metric": "clear_sf", "op": ">=", "value": 130}, {"metric": "min_clear_side_ft", "op": ">=", "value": 9.5}
    either, both = {"applies_to": "bedroom", "any_of": [size, side]}, {"applies_to": "bedroom", "all_of": [size, side]}
    with Model([check(either)], [check(both)]) as model: rev = model.review("Every bedroom must have at least 130 sf of clear floor area and a shorter side of at least 9.5 ft.")
    asked = json.loads(model.asked[1][-1]["content"])["hint"]
    assert "a bedroom that meets one of these limits but misses another passes" in asked and rev["specs_run"] == [both], (asked, rev["specs_run"])
    with Model([check(either)]) as model: rev = model.review("Every bedroom must have at least 130 sf of clear floor area and a shorter side of at least 9.5 ft.")
    beds = [r for r in v55["rooms"] if r["type"] == "bedroom"]
    misses = [(r["clear_sf"] < 130) + (r["min_clear_side_ft"] < 9.5) for r in beds]
    counts = f"{misses.count(2)} of 58 bedrooms do not meet it.", f"{len(beds) - misses.count(0)} of 58 bedrooms do not meet it."
    assert counts[0] != counts[1] and all(count in rev["clarification_question"] for count in counts), (counts, rev["clarification_question"])


def test_the_same_limit_on_each_building_is_the_every_building_number() -> None:
    each = lambda what, op, value: [{"metric": f"{b}_{what}", "op": op, "value": value} for b in ("a1", "d")]
    building = {"applies_to": "building"}
    trash, lifts = {**building, "metric": "min_trash_sf", "op": ">=", "value": 100}, {**building, "metric": "max_elevators_per_building", "op": "<=", "value": 2}
    for rule, checks, ran in (
        ("Every building must have a trash room of at least 100 square feet.", [{**building, "all_of": each("trash_sf", ">=", 100)}], trash),
        ("Every building must have a trash room of at least 100 square feet.", [{**building, **one} for one in each("trash_sf", ">=", 100)], trash),
        ("No building may have more than two elevators.", [{**building, "all_of": each("elevators", "<=", 2)}], lifts),
        ("Every building needs at least two elevators.", [{**building, "all_of": each("elevators", ">=", 2)}], {**building, "all_of": each("elevators", ">=", 2)}),  # no such number is saved
        ("The trash room must be at least 150 sf in Building A1 and at least 100 sf in Building D.", [{**building, "all_of": [each("trash_sf", ">=", 150)[0], each("trash_sf", ">=", 100)[1]]}],
         {**building, "all_of": [each("trash_sf", ">=", 150)[0], each("trash_sf", ">=", 100)[1]]}),
    ):
        with Model([check(spec) for spec in checks]) as model: rev = model.review(rule)
        assert rev["specs_run"] == [ran], (rule, rev["specs_run"], rev["cannot_check_reason"])
    with Model([check({**building, "any_of": each("trash_sf", "<", 100)}, mode="flag_if")]) as model: rev = model.review("Flag any building with a trash room under 100 square feet.")
    assert rev["specs_run"] == [{**trash, "op": "<", "mode": "flag_if"}] and failing(rev) == ["building:min_trash_sf"], (rev["specs_run"], failing(rev))


def test_a_part_that_cannot_be_checked_does_not_spoil_the_rest() -> None:
    ceiling = {"applies_to": "bedroom", "metric": "ceiling_height_ft", "op": ">=", "value": 9}
    with Model([check(clear(130)), check(ceiling)], [call("ask_clarification", {"kind": "cannot_check", "question": "Ceiling heights are not saved."})]) as model:
        rev = model.review("Every bedroom needs 130 sf of clear floor area and a 9 ft ceiling.")
    assert (rev["status"], rev["specs_run"], rev["cannot_check_reason"]) == ("partial", [clear(130)], "Ceiling heights are not saved."), (rev["status"], rev["specs_run"], rev["cannot_check_reason"])


def test_different_rooms_may_have_opposite_limits() -> None:
    a1, d = ({"metric": "building", "op": "==", "value": name} for name in ("A1", "D"))
    with Model([check(clear(130, a1)), check({**clear(125, d), "op": "<="})]) as model:
        rev = model.review("Bedrooms in Building A1 need at least 130 sf of clear floor area. Bedrooms in Building D may have at most 125 sf of clear floor area.")
    assert rev["status"] == "checked" and len(rev["specs_run"]) == 2, (rev["status"], rev["clarification_question"], rev["cannot_check_reason"])


def test_a_made_up_field_can_be_corrected_or_given_up() -> None:
    made_up = check({"applies_to": "building", "metric": "trash_room_sf", "op": ">=", "value": 100})
    with Model([made_up], [check(TRASH)]) as model: rev = model.review("Every building must have a trash room of at least 100 square feet.")
    assert rev["status"] == "checked" and failing(rev) == ["building:min_trash_sf"], (rev["status"], rev["cannot_check_reason"])
    ceiling = check({"applies_to": "bedroom", "metric": "ceiling_height_ft", "op": ">=", "value": 9})
    with Model([ceiling], [call("ask_clarification", {"kind": "cannot_check", "question": "Ceiling height is not saved."})]) as model:
        rev = model.review("Every bedroom needs a 9 foot ceiling.")
    assert (rev["status"], rev["cannot_check_reason"]) == ("cannot_check", "Ceiling height is not saved."), (rev["status"], rev["cannot_check_reason"])


def test_every_part_of_a_rule_is_accounted_for() -> None:
    rule = "Bedrooms on the top floor must have 130 sf of clear floor area. Every building must have a trash room of at least 100 square feet."
    wrong, right, trash = check(clear(130)), check(clear(130, TOP)), check(TRASH)
    both = ["A1-L6-01-3B:MICRO BEDROOM", "building:min_trash_sf"]
    for replies, status, found in (
        (([wrong, trash], [right]), "checked", both),
        (([wrong, trash], [right, trash]), "checked", both),  # the good one again: not counted twice
        (([wrong, trash], [trash]), "partial", both[1:]),  # the good one again does not stand in for the other
        (([wrong, trash], "Done."), "partial", both[1:]),
        (([wrong, check({**TRASH, "metric": "trash"})], [right]), "partial", both[:1]),
    ):
        with Model(*replies) as model: rev = model.review(rule)
        assert (rev["status"], sorted(failing(rev))) == (status, found), (replies, rev["status"], failing(rev))
        assert rev["evidence_gate"]["passed"], rev["evidence_gate"]
        assert bool(rev["cannot_check_reason"]) == (status == "partial"), rev["cannot_check_reason"]


def test_the_answer_says_which_area_was_measured_when_the_rule_does_not() -> None:
    for rule, metric, says in (
        ("Every bedroom must be at least 120 square feet.", "clear_sf", "clear floor area"),
        ("Every bedroom must be at least 120 square feet.", "nominal_sf", "wall centerlines"),
        ("Every bedroom must have at least 120 square feet of clear floor area.", "clear_sf", None),
        ("Every bedroom must have 120 sf measured to the wall centerlines.", "nominal_sf", None),
    ):
        with Model([check({**clear(120), "metric": metric})]) as model: rev = model.review(rule)
        said = [a for a in rev["assumptions"] if "doesn't say" in a]
        assert len(said) == (1 if says else 0) and all(says in a for a in said), (rule, metric, rev["assumptions"])


def test_the_reader_is_told_once_how_the_area_was_measured() -> None:
    family = "'Family-size' read as three or more bedrooms."
    for basis in ("Area basis not stated in rule; using clear_sf by default.", "Area basis not stated in the rule; using clear floor area (inside finished wall faces).",
                  "Interpreted 'square feet' as clear floor area."):
        with Model([check(clear(120), assumptions=[basis, family])]) as model: rev = model.review("Every bedroom must be at least 120 square feet.")
        assert len(rev["assumptions"]) == 2 and rev["assumptions"][0] == family and "doesn't say" in rev["assumptions"][1], (basis, rev["assumptions"])


def test_a_limit_the_ai_left_out_is_asked_for_once_then_owned_up_to() -> None:
    rule = "The project needs exactly three home types and at least 20 percent of homes for BCC families."
    share, types = {"metric": "bcc_share_pct", "op": ">=", "value": 20}, {"metric": "unit_type_count", "op": "==", "value": 3}
    part, whole = {"applies_to": "building", **share}, {"applies_to": "building", "all_of": [types, share]}
    with Model([check(part)], [check(whole)]) as model: rev = model.review(rule)
    assert (rev["status"], rev["specs_run"], len(model.asked)) == ("checked", [whole], 2) and "exactly 3 home types" in model.asked[1][-1]["content"], (rev["status"], rev["specs_run"], model.asked[-1][-1])
    with Model([check(part)]) as model: rev = model.review(rule)
    assert (rev["status"], rev["specs_run"], len(model.asked)) == ("partial", [part], 2) and "exactly 3 home types" in rev["cannot_check_reason"], (rev["status"], rev["cannot_check_reason"], len(model.asked))
    parking = "The project needs at least 30 parking stalls and at least 20 percent of homes for BCC families."
    with Model([check(part), call("ask_clarification", {"kind": "cannot_check", "question": "Parking is not saved."})]) as model: rev = model.review(parking)
    assert (rev["status"], rev["cannot_check_reason"], len(model.asked)) == ("partial", "Parking is not saved.", 1), (rev["status"], rev["cannot_check_reason"], len(model.asked))


def test_a_check_that_does_not_say_what_it_is_about_can_be_corrected() -> None:
    """The AI once left out applies_to, and the review stopped with a KeyError."""
    rule, nameless = "Every bedroom must have at least 130 sf of clear floor area.", {k: v for k, v in clear(130).items() if k != "applies_to"}
    with Model([check(nameless)], [check(clear(130))]) as model: rev = model.review(rule)
    assert (rev["status"], rev["specs_run"], len(model.asked)) == ("checked", [clear(130)], 2) and "applies_to" in model.asked[1][-1]["content"], (rev["status"], rev["specs_run"], model.asked[-1][-1])
    with Model([check(nameless)]) as model: rev = model.review(rule)
    assert (rev["status"], rev["findings"]) == ("cannot_check", []), (rev["status"], rev["cannot_check_reason"])


def test_a_size_for_one_group_is_not_the_whole_answer_when_another_has_its_own() -> None:
    """"3 of 15 bedrooms in Building D do not meet this rule" was the whole answer, without a word about Building A1 (ZOH-1035)."""
    in_d, in_a1 = ({"metric": "building", "op": "==", "value": b} for b in ("D", "A1"))
    for rule in ("Bedrooms in Building D need 140 square feet and in Building A1 125 square feet.", "Bedrooms in Building D need 140 square feet, in Building A1 125.", "Building D bedrooms: 140 sf. Building A1 bedrooms: 125 sf.",
                 "Building D bedrooms: 140 sf, Building A1 bedrooms: 125 sf.", "Bedrooms in Building D need 140 sf and those in A1 125 sf."):
        with Model([check(clear(140, in_d))], [check(clear(125, in_a1))]) as model: rev = model.review(rule)  # it is asked for the other half
        assert (rev["status"], len(rev["specs_run"]), len(model.asked)) == ("checked", 2, 2) and "Building A1" in model.asked[1][-1]["content"], (rule, rev["status"], model.asked[-1][-1])
        for sent, other in ((clear(140, in_d), ("125", "Building A1")), (clear(125, in_a1), ("140", "Building D"))):  # it never sends it
            with Model([check(sent)]) as model: rev = model.review(rule)
            assert rev["status"] == "partial" and all(words in rev["cannot_check_reason"] for words in other), (rule, sent, rev["status"], rev["cannot_check_reason"])
        with Model([check(clear(140, in_d)), check(clear(125, in_a1))]) as model: rev = model.review(rule)
        assert (rev["status"], len(model.asked)) == ("checked", 1), (rule, rev["status"], rev["cannot_check_reason"])
    for rule in ("Every bedroom must have at least 130 sf clear; ignore the note “Bedrooms in Building D need 140 sf.”", 'Every bedroom must have at least 130 sf clear. Ignore the note "Bedrooms in Building D need 140 sf."'):  # only quoted
        with Model([check(clear(130))]) as model: rev = model.review(rule)
        assert (rev["status"], len(model.asked)) == ("checked", 1), (rule, rev["status"], rev["cannot_check_reason"])


def test_one_limit_in_a_wrapper_is_just_that_limit() -> None:
    with Model([check({"applies_to": "building", "all_of": [{k: v for k, v in TRASH.items() if k != "applies_to"}]})]) as model:
        rev = model.review("Every building needs a trash room of at least 100 sf.")
    assert rev["specs_run"] == [TRASH], rev["specs_run"]


def test_a_made_up_check_is_not_answered_by_turning_it_around() -> None:
    empty = {"applies_to": "bedroom", "metric": "nominal_sf", "op": ">=", "value": 0}
    with Model([check(empty)], [call("ask_clarification", {"kind": "cannot_check", "question": "Noise is not saved."})]) as model:
        rev = model.review("Bedrooms must have ambient noise under 35 dB.")
    assert (rev["status"], rev["cannot_check_reason"]) == ("cannot_check", "Noise is not saved."), (rev["status"], rev["cannot_check_reason"])
    assert "cannot_check" in model.asked[1][-1]["content"], model.asked[1][-1]["content"]


def test_a_condition_written_beside_the_check_is_not_lost() -> None:
    with Model([check(clear(130), only=TOP)]) as model: rev = model.review(TOP_RULE)
    assert failing(rev) == ["A1-L6-01-3B:MICRO BEDROOM"] and len(model.asked) == 1, (failing(rev), len(model.asked))


def test_without_the_guard_a_check_runs_as_written() -> None:
    with Model([check(clear(130))]) as model: rev = model.review(TOP_RULE, validate=False)
    assert rev["status"] == "checked" and len(model.asked) == 1 and len(rev["findings"]) > 1, (rev["status"], len(rev["findings"]))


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
