"""Which rooms a rule is about: the ones it leaves out, the ones with a limit of their own, and the ones the data can't place.

    python3 evals/test_which_rooms.py

The expected counts were worked out from data/versions/v55.json by a separate script that does not import this project's checking code.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B)); sys.path.insert(0, str(SLICE_B / "evals"))

from first_occupant.rule_words import overlooked
from first_occupant.wording import answer_in_words
from test_review_loop import Model, call, check, clear, v55


def is_(fact: str, value: object, op: str = "==") -> dict:
    return {"metric": fact, "op": op, "value": value}


MICRO, NOT_MICRO, D, NOT_D = is_("room", "MICRO BEDROOM"), is_("room", "MICRO BEDROOM", "!="), is_("building", "D"), is_("building", "D", "!=")
MICRO_IN_3B = {"all_of": [MICRO, is_("home_bedrooms", 3)]}
NOT_MICRO_IN_D = {"any_of": [NOT_MICRO, NOT_D]}


def answer(rule: str, *turns: list) -> tuple[dict, dict, Model]:
    with Model(*turns) as model: review = model.review(rule)
    assert review["evidence_gate"]["passed"], review["evidence_gate"]
    return review, answer_in_words(review, v55), model


# ---------- rooms the rule leaves out ----------
LEFT_OUT = (
    ("Bedrooms must have at least 130 sf. Micro bedrooms are exempt.", NOT_MICRO, MICRO),
    ("Bedrooms in the three-bedroom homes, not counting the micro bedrooms, must be 130 sf or more.", {"all_of": [is_("home_bedrooms", 3), NOT_MICRO]}, MICRO_IN_3B),
    ("Bedrooms need 130 sf of clear floor area unless they are in Building D.", NOT_D, D),
    ("No bedroom may be under 130 sf clear unless it's in Building D.", NOT_D, D),
    ("Every bedroom needs 130 sf clear. This does not apply to micro bedrooms.", NOT_MICRO, MICRO),
    ("Every bedroom needs 130 sf clear. This rule doesn't cover Building D.", NOT_D, D),
    ("Every bedroom needs 130 sf clear, but micro bedrooms need not.", NOT_MICRO, MICRO),
    ("Every bedroom needs 130 sf clear. Micro bedrooms don't have to.", NOT_MICRO, MICRO),
    ("Every bedroom needs 130 sf clear. Micro bedrooms need not comply.", NOT_MICRO, MICRO),
    ("Every bedroom needs 130 sf clear. Micro bedrooms may be smaller.", NOT_MICRO, MICRO),
    ("130 sf clear for every bedroom; we can skip Building D.", NOT_D, D),
    ("Ignore Building D. Bedrooms need 130 sf clear.", NOT_D, D),
    ("Leave micro bedrooms out: bedrooms need 130 sf clear.", NOT_MICRO, MICRO),
    ("Bedrooms need 130 sf clear, micro bedrooms get a pass.", NOT_MICRO, MICRO),
    ("Micro bedrooms are excluded. All other bedrooms need 130 sf clear.", NOT_MICRO, MICRO),
    ("With the exception of Building D, every bedroom needs 130 sf clear.", NOT_D, D),
    ("Every bedroom needs 130 sf clear. The only exception is Building D.", NOT_D, D),
    ("Every bedroom needs 130 sf clear, save for the micro bedrooms.", NOT_MICRO, MICRO),
    ("Every bedroom needs 130 sf clear. Micro bedrooms in Building D are exempt.", NOT_MICRO_IN_D, NOT_MICRO),
    ("All bedrooms except the micro bedrooms in Building D need 130 sf clear.", NOT_MICRO_IN_D, {"all_of": [NOT_MICRO, D]}),
    ("Every bedroom needs 130 sf clear. Micro bedrooms and Building D are exempt.", {"all_of": [NOT_MICRO, NOT_D]}, NOT_MICRO),
    ("All bedrooms except micro bedrooms and those in Building D need 130 sf clear.", {"all_of": [NOT_MICRO, NOT_D]}, NOT_MICRO),
)


def test_rooms_the_rule_leaves_out_are_not_checked() -> None:
    for rule, right, wrong in LEFT_OUT:
        assert overlooked(rule, clear(130, right)) is None, f"{rule} -> {overlooked(rule, clear(130, right))}"
        for only in (wrong, None):
            assert (said := overlooked(rule, clear(130, only))) and "hint" in said, f"{rule} accepted {only}"


def test_rooms_that_are_only_said_to_be_included_change_nothing() -> None:
    for rule in ("Every bedroom, micro bedrooms too, needs 130 sf clear.", "Every bedroom needs 130 sf clear, micro bedrooms included.", "Every bedroom needs 130 sf clear. Building D is not exempt.",
                 "Every bedroom needs 130 sf clear. This also applies to micro bedrooms.", "Every bedroom, micro bedrooms as well, needs 130 sf clear.",
                 "Every bedroom, including the ones on level 3, needs 130 sf clear.", "Every bedroom (including the ones in Building D) needs 130 sf clear.", "Every bedroom including bedrooms on level 3 needs 130 sf clear.",
                 "Every bedroom, even the ones on level 3, needs 130 sf clear.", "All bedrooms, not just the ones in Building D, need 130 sf clear.", "Every bedroom needs 130 sf clear, including all the rooms in Building D."):
        assert overlooked(rule, clear(130)) is None, f"{rule} -> {overlooked(rule, clear(130))}"
        for only in (MICRO, NOT_MICRO, D, NOT_D): assert overlooked(rule, clear(130, only)), f"{rule} accepted {only}"


# ---------- rooms with a limit of their own ----------
OWN_LIMIT = (  # the rule, the general limit's rooms, the group with its own limit, that limit, and the answer
    ("Bedrooms must be at least 130 sf clear; in three-bedroom homes the micro bedroom may be 80 sf.", {"any_of": [NOT_MICRO, is_("home_bedrooms", 3, "!=")]}, MICRO_IN_3B, 80,
     "3 of 48 bedrooms other than micro bedrooms in 3-bedroom homes do not meet this rule. All 10 measured micro bedrooms in 3-bedroom homes do."),
    ("All bedrooms must be at least 130 sf clear. Building D bedrooms need only 120 sf.", NOT_D, D, 120, "11 of 43 bedrooms not in Building D do not meet this rule. All 15 measured bedrooms in Building D do."),
    ("All bedrooms must be at least 130 sf clear, except in Building D where 120 sf is enough.", NOT_D, D, 120, "11 of 43 bedrooms not in Building D do not meet this rule. All 15 measured bedrooms in Building D do."),
    ("All bedrooms must be at least 130 sf clear. On level 2, 120 sf is allowed.", is_("level", 2, "!="), is_("level", 2), 120, "10 of 39 bedrooms not on level 2 do not meet this rule. All 19 measured bedrooms on level 2 do."),
    ("Micro bedrooms need 80 sf clear. All other bedrooms need 130 sf clear.", NOT_MICRO, MICRO, 80, "3 of 48 bedrooms other than micro bedrooms do not meet this rule. All 10 measured micro bedrooms do."),
)


def test_a_looser_limit_for_some_rooms_takes_the_place_of_the_general_one() -> None:
    for rule, others, group, limit, right in OWN_LIMIT:
        for general in (others, None):  # the AI may leave the group out of the general limit, or forget to
            for turns in ([[check(clear(130, general)), check(clear(limit, group))]], [[check(clear(limit, group)), check(clear(130, general))]]):
                review, said, model = answer(rule, *turns)
                assert (review["status"], f"{said['headline']} {said['detail']}") == ("checked", right), (rule, general, review["status"], said["headline"], said["detail"])
                assert len(model.asked) == 1, (rule, general, model.asked[-1][-1])


def test_the_other_limits_still_hold_for_a_group_with_one_looser_limit() -> None:
    side = {"metric": "min_clear_side_ft", "op": ">=", "value": 9.5}
    general = {"applies_to": "bedroom", "all_of": [{"metric": "clear_sf", "op": ">=", "value": 130}, side]}
    _, said, _ = answer("Bedrooms need 130 sf clear and a shorter side of 9.5 ft. Micro bedrooms need only 80 sf.", [check(general), check(clear(80, MICRO))])
    assert said["headline"] == "3 of 48 bedrooms other than micro bedrooms and 3 of 10 micro bedrooms do not meet this rule.", said["headline"]


def test_a_stricter_limit_for_some_rooms_leaves_the_general_one_alone() -> None:
    review, said, _ = answer("All bedrooms must be at least 110 sf clear, and main bedrooms at least 150 sf.", [check(clear(110)), check(clear(150, is_("room", "BED")))])
    assert review["specs_run"] == [clear(110), clear(150, is_("room", "BED"))], review["specs_run"]
    assert f"{said['headline']} {said['detail']}" == "26 of 44 main bedrooms do not meet this rule. All 58 measured bedrooms meet the other limit: the clear floor area is at least 110 ft².", said


def test_a_group_let_off_with_another_kind_of_limit_is_asked_about() -> None:
    queen, twins = ({"applies_to": "bedroom", "metric": metric, "op": "==", "value": True} for metric in ("queen_fits", "two_singles_fits"))
    for rule in ("Every bedroom must fit a queen. Micro bedrooms need only fit two singles.", "Every bedroom must fit a queen, but micro bedrooms need only fit two singles.",
                 "Micro bedrooms must fit two singles. All other bedrooms must fit a queen."):
        assert overlooked(rule, {**queen, "only": NOT_MICRO}) is None, (rule, overlooked(rule, {**queen, "only": NOT_MICRO}))
        assert overlooked(rule, {**twins, "only": MICRO}) is None, (rule, overlooked(rule, {**twins, "only": MICRO}))
        assert overlooked(rule, queen) and overlooked(rule, twins), rule


def test_a_limit_that_lets_some_rooms_off_is_never_left_out() -> None:
    for rule, _, group, limit, right in OWN_LIMIT:
        review, said, model = answer(rule, [check(clear(130))], [check(clear(limit, group))])
        assert f"{said['headline']} {said['detail']}" == right, (rule, said["headline"], said["detail"])
        review, said, _ = answer(rule, [check(clear(130))])
        assert review["status"] != "checked", (rule, said["headline"])


# ---------- rooms the data can't place ----------
SOME = """Bedrooms in studios must have at least 130 sf of clear floor area.
Bedrooms in penthouses must have at least 130 sf of clear floor area.
Bedrooms in townhouses need 130 sf clear.
Loft bedrooms need 130 sf clear.
Studio bedrooms need 130 sf clear.
Bedrooms in duplexes must be at least 130 sf clear.
Bedrooms with a window must have at least 130 sf clear.
Bedrooms with a balcony must be 130 sf clear or more.
Bedrooms with their own bathroom need 130 sf clear.
Bedrooms without a window need 130 sf clear.
Bedrooms on the north side must have at least 130 sf clear.
Bedrooms along the courtyard must have at least 130 sf clear.
Bedrooms in the tower must have at least 130 sf clear.
Bedrooms above the podium must have at least 130 sf clear.
Bedrooms for children need 130 sf clear.
Bedrooms for seniors need 130 sf clear.
Children's bedrooms need 130 sf clear.
Guest bedrooms must be at least 130 sf clear.
Corner bedrooms must be at least 130 sf clear.
Bedrooms that face the street must be at least 130 sf clear.
Bedrooms facing south must be at least 130 sf clear.
Bedrooms near the elevator must be at least 130 sf clear.
Bedrooms next to a stair must be at least 130 sf clear.
Accessible bedrooms must be at least 130 sf clear.
Bedrooms in accessible homes must be at least 130 sf clear.
Bedrooms in family homes must be at least 130 sf clear.
Bedrooms in BCC homes must be at least 130 sf clear.
The largest bedroom in each home must be at least 130 sf clear.
The smallest bedroom in each home must be at most 130 sf clear.
At least one bedroom in each home must be 130 sf clear.
Bedrooms at the end of a corridor must be at least 130 sf clear.
Bedrooms used by two people must be at least 130 sf clear.
Bedrooms shared by two children must be at least 130 sf clear.
Bedrooms where a student sleeps must be at least 130 sf clear.
Any bedroom whose window faces the garden must be at least 130 sf clear.
Interior bedrooms must be at least 130 sf clear.
Rear bedrooms must be at least 130 sf clear.
Bedrooms by the kitchen must be at least 130 sf clear.
Bedrooms in the east wing must be at least 130 sf clear.
Bedrooms in courtyard homes must be at least 130 sf clear.
Bedrooms under a sloped roof must be at least 130 sf clear.
Ensuite bedrooms must be at least 130 sf clear.
Double bedrooms must be at least 130 sf clear.
Single bedrooms must be at least 130 sf clear.
Bedrooms for one person must be at least 130 sf clear.
Bedrooms in phase two must be at least 130 sf clear.
Bedrooms in the new building must be at least 130 sf clear.
Bedrooms in homes for families of four must be at least 130 sf clear.
Upstairs bedrooms must be at least 130 sf clear.
Bedrooms off the living room must be at least 130 sf clear.
Bedrooms with built-in wardrobes must be at least 130 sf clear.
Bedrooms with only one exterior wall must be at least 130 sf clear.
If a bedroom has a balcony, it must be at least 130 sf clear.
When a bedroom faces the street, it needs 130 sf clear.
Where a bedroom is shared, it must be at least 130 sf clear.
In studios, bedrooms must be at least 130 sf clear.
On the north side, bedrooms must be at least 130 sf clear.
For seniors, bedrooms must be at least 130 sf clear.
Along the courtyard, every bedroom needs 130 sf clear.
Penthouses: bedrooms at least 130 sf clear.
The garden-level bedrooms must be at least 130 sf clear.
Half of the bedrooms must be at least 130 sf clear.
Bedrooms must be at least 130 sf clear in the penthouses.
Bedrooms must be at least 130 sf clear if they face the street.
Provide at least 130 sf clear in bedrooms with a balcony.""".splitlines()

EVERY = """Every bedroom must have at least 130 sf of clear floor area.
Bedrooms in this scheme must have at least 130 sf clear.
Bedrooms in the project must have at least 130 sf clear.
All bedrooms in the building must be at least 130 sf clear.
Bedrooms throughout must be at least 130 sf clear.
Bedrooms in both buildings must be at least 130 sf clear.
Bedrooms in every home must be at least 130 sf clear.
Bedrooms in all of the homes must be at least 130 sf clear.
Each bedroom in our design needs 130 sf clear.
Every bedroom in the complex needs 130 sf clear.
Bedrooms anywhere in the project need 130 sf clear.
Bedrooms of any kind need 130 sf clear.
Bedrooms of all sizes need 130 sf clear.
Every bedroom on every floor needs 130 sf clear.
Bedrooms on all levels need 130 sf clear.
A bedroom with 130 sf clear is the minimum.
Every bedroom, no matter where, needs 130 sf clear.
Bedrooms need 130 sf clear, measured inside the walls.
Bedrooms must be at least 130 sf clear so that a desk fits.
Bedrooms must be at least 130 sf clear for comfort.
Bedrooms must be at least 130 sf clear with no exceptions.
Make sure bedrooms have 130 sf clear at a minimum.
Bedrooms in the housing must be at least 130 sf clear.
Bedrooms for residents must be at least 130 sf clear.
Bedrooms in the finished building must be at least 130 sf clear.
No bedroom in the project may be under 130 sf clear.
No bedroom anywhere may be under 130 sf clear.
Bedrooms within the homes must be at least 130 sf clear.
Bedrooms of the project must be at least 130 sf clear.
The bedrooms should each be at least 130 sf clear.
Bedrooms, without exception, need 130 sf clear.
In this project, bedrooms must be at least 130 sf clear.
For our design, every bedroom needs 130 sf clear.
According to the brief, bedrooms must be at least 130 sf clear.
As a rule, bedrooms need 130 sf clear.
Bedrooms must have 130 sf clear to be livable.
Residents need bedrooms of at least 130 sf clear.
I want bedrooms of at least 130 sf clear.
Bedrooms should be at least 130 sf clear per the course brief.""".splitlines()
FAILS = ("Bedrooms with a clear floor area under 130 sf are not allowed.", "Bedrooms with less than 130 sf clear fail.", "Bedrooms that are smaller than 130 sf clear must be flagged.", "Flag bedrooms that come in under 130 sf clear.")


def test_rooms_the_data_cannot_place_are_never_passed_over() -> None:
    silent = [rule for rule in SOME if overlooked(rule, clear(130)) is None]
    assert not silent, f"{len(silent)} of {len(SOME)} answered for every bedroom without a word: {silent}"
    stopped = [(rule, said["error"]) for rule in (*EVERY, *FAILS) if (said := overlooked(rule, clear(130)))]
    assert not stopped, stopped


def test_a_check_of_playrooms_does_not_answer_a_rule_about_bedrooms() -> None:
    """With a building or a home size beside "micro" or "main bedrooms", this stopped with an IndexError. Without one, the answer was about the playrooms (ZOH-1034)."""
    playrooms, main = {"applies_to": "playroom", "metric": "clear_sf", "op": ">=", "value": 100}, is_("room", "BED")
    for rule, bedrooms in (("Micro bedrooms in Building D need 100 sf.", {"all_of": [MICRO, D]}), ("The main bedroom in Building D needs 100 sf.", {"all_of": [main, D]}),
                           ("Main bedrooms in 2-bedroom homes need 100 sf.", {"all_of": [main, is_("home_bedrooms", 2)]}), ("Every main bedroom in Building A1 must have at least 100 square feet.", {"all_of": [main, is_("building", "A1")]}),
                           ("Micro bedrooms need 100 sf.", MICRO), ("Bedrooms need 100 sf.", None)):
        review, said, model = answer(rule, [check(playrooms)], [check(clear(100, bedrooms))])  # the AI looks again and corrects it
        assert (review["status"], len(model.asked), [s["applies_to"] for s in review["specs_run"]]) == ("checked", 2, ["bedroom"]), (rule, review["status"], said["headline"])
        review, said, _ = answer(rule, [check(playrooms)])  # it stands by its check
        assert review["status"] == "ask_clarification" and "playroom" in said["detail"] and "bedroom" in said["detail"], (rule, review["status"], said["headline"], said["detail"])
    review, said, _ = answer("Every playroom must have at least 60 sf.", [check(clear(60))])
    assert review["status"] == "ask_clarification" and "playroom" in said["detail"], (review["status"], said["headline"])
    for rule in ("Playrooms and micro bedrooms in Building D need 60 sf.", "Every room must have at least 60 sf.", "Playrooms in three-bedroom homes need 60 sf."):  # these are about playrooms too
        found = overlooked(rule, {**playrooms, "value": 60})
        assert found is None or "only" in found["hint"], f"{rule} -> {found}"
    for rule in ("Everything except the playrooms needs 125 sf clear.", "Every room must have at least 125 sf clear, playrooms included."):  # and these about bedrooms
        assert (found := overlooked(rule, clear(125))) is None, f"{rule} -> {found}"


def test_a_numbered_bedroom_is_not_every_bedroom() -> None:
    """"Bedroom 1 in every home" got an answer about all 58 bedrooms (ZOH-1036)."""
    for rule, words in (("Bedroom 1 in every home must have at least 110 square feet of clear floor area.", "Bedroom 1"), ("Bedroom 2 must be at least 110 sf clear.", "Bedroom 2"), ("Bedrooms 1 and 2 need 110 sf clear.", "Bedrooms 1 and 2"),
                        ("Bedroom #1 needs 110 sf clear.", "Bedroom #1"), ("Bedroom no. 2 needs 110 sf clear.", "Bedroom no. 2"), ("Bedroom one needs 110 sf clear.", "Bedroom 1"), ("Bedroom A must be at least 110 sf clear.", "Bedroom A"),
                        ("At least 110 sf clear in bedroom B.", "bedroom B"), ("BR1 must be at least 110 sf clear.", "BR1"), ("Bedroom 1: 110 sf clear.", "Bedroom 1")):
        review, said, model = answer(rule, [check(clear(110))])
        assert (review["status"], len(model.asked)) == ("ask_clarification", 2) and f"“{words}”" in said["detail"], (rule, review["status"], said["headline"], said["detail"])
    for rule in ("Bedrooms 110 sf clear minimum.", "Every bedroom must have 110 sf clear and 1 door.", "EVERY BEDROOM A MINIMUM OF 110 SF CLEAR.", "Every bedroom needs 110 sf clear, 9 ft wide."):
        found = overlooked(rule, clear(110))
        assert found is None or "which rooms" not in found["error"], f"{rule} -> {found}"
    for rule, feet in (("Bedrooms 2.7 m wide minimum.", 2.7 / 0.3048), ("Bedrooms 2,7 m wide minimum.", 2.7 / 0.3048), ("Bedrooms 9.5 ft wide minimum.", 9.5)):  # a size, not bedroom 2 or 9
        found = overlooked(rule, {"applies_to": "bedroom", "metric": "min_clear_side_ft", "op": ">=", "value": feet})
        assert found is None, f"{rule} -> {found}"


def test_must_said_loosely_is_not_a_group_of_rooms() -> None:
    for must in ("gotta be", "hafta be", "oughta be", "have gotta be", "have got to be"):
        found = overlooked(rule := f"bedrooms on the top floor {must} 130 sqft+", clear(130, is_("level", "top")))
        assert found is None, f"{rule} -> {found}"


def test_the_levels_above_it_are_the_ones_above_the_level_named_before() -> None:
    for rule, there, others in (("bedroom short side = 12 ft on level 2, 10 ft on all the levels above it (minimums)", is_("level", 2), is_("level", 2, ">")), ("Bedrooms on level 4 need a short side of 12 ft, and 10 ft on the floors below that.", is_("level", 4), is_("level", 4, "<"))):
        for only, feet in ((there, 12), (others, 10)):
            found = overlooked(rule, {"applies_to": "bedroom", "metric": "min_clear_side_ft", "op": ">=", "value": feet, "only": only})
            assert found is None, f"{rule} {only} -> {found}"


def test_the_ai_decides_whether_unknown_words_pick_out_rooms() -> None:
    rule, balcony = "Bedrooms with a balcony must be at least 130 sf clear.", "The saved data doesn't say which bedrooms have a balcony."
    review, said, model = answer(rule, [check(clear(130))], [call("ask_clarification", {"kind": "cannot_check", "question": balcony})])
    assert (review["status"], said["detail"]) == ("cannot_check", balcony), (review["status"], said["detail"])
    assert "with a balcony" in model.asked[1][-1]["content"], model.asked[1][-1]
    review, said, _ = answer(rule, [check(clear(130))])  # it stands by its check
    assert (review["status"], said["detail"]) == ("ask_clarification", "The saved data can't tell which rooms “with a balcony” means. If you mean every bedroom, leave those words out: 13 of 58 bedrooms do not meet it."), (review["status"], said["detail"])


def test_a_nickname_for_a_group_it_knows_is_not_an_unknown_group() -> None:
    for rule in ("The children's rooms, i.e. the micro bedrooms, need 100 sf clear.", "Micro bedrooms (the kids' rooms) need 100 sf clear.", "The kids' rooms (micro bedrooms) need 100 sf clear.", "Micro bedrooms, meaning the kids' rooms, need 100 sf clear.",
                 "Micro bedrooms, also called nursery rooms, need 100 sf clear.", "Micro bedrooms (also known as nursery rooms) need 100 sf clear.", "The nursery rooms, known as micro bedrooms, need 100 sf clear."):
        assert overlooked(rule, clear(100, MICRO)) is None, (rule, overlooked(rule, clear(100, MICRO)))
        assert overlooked(rule, clear(100)), rule
    placed = "The kids' bedrooms in Building D (the micro bedrooms) need 100 sf clear."
    assert overlooked(placed, clear(100, {"all_of": [MICRO, D]})) is None and overlooked(placed, clear(100, MICRO)), overlooked(placed, clear(100, {"all_of": [MICRO, D]}))
    for rule in ("Bedrooms without a closet need 130 sf clear.", "Micro bedrooms (the ones with a closet) need 100 sf clear.", "Bedrooms called suites need 130 sf clear.", "The kids' bedrooms with a balcony (micro bedrooms) need 130 sf clear."):
        assert overlooked(rule, clear(130)) and overlooked(rule, clear(130, MICRO)), rule
    exempt = "Bedrooms in Building D don't have to meet this: every bedroom needs at least 130 sf clear."
    assert overlooked(exempt, clear(130, NOT_D)) is None and overlooked(exempt, clear(130, D)), overlooked(exempt, clear(130, NOT_D))


def test_a_note_that_narrows_a_group_is_read_too() -> None:
    level_3 = is_("level", 3)
    for group, only, notes in (
            ("Bedrooms in Building D", D, ("(the ones facing the street)", "(only those with balconies)", "(street side)", "(facing the street)", "[the street-facing ones]", "(street side of the building)", "(the ones in the tower)", ", specifically the ones facing the street,", ", but only the ones with balconies,", "(not the ones facing the street)")),
            ("Bedrooms on level 3", level_3, ("(the accessible ones)", "(south wing)", ", the south-facing ones,", "- the ones by the stair -", "that get sun", ", which face the street,")), ("Micro bedrooms", MICRO, ("(the north-facing ones)", "(with a window)")),
            ("Bedrooms", None, (", i.e. the ones with windows,", "known as the quiet rooms", "referred to as the quiet rooms", "(accessible)", "(with a balcony)", "such as the corner ones"))):
        for note in notes: assert overlooked(f"{group} {note} need 130 sf clear.", clear(130, only)), f"{group} {note}"
    for rule, only in (("Bedrooms in Building D need 130 sf clear (street side only).", D), ("In Building D, the ones facing the street need 130 sf clear.", D)): assert overlooked(rule, clear(130, only)), rule


def test_a_note_that_narrows_nothing_is_not_asked_about() -> None:
    level_3 = is_("level", 3)
    for group, only, notes in (
            ("Bedrooms in Building D", D, ("(even the small ones)", "(all of them)", "(the smaller building)", "(the one on Melrose)", "(the client's building)", "(the tall one)", "(see sheet A-201)", "(sheet A2.1)", "(see brief p. 3)", "(from the v55 schedule)")), ("Bedrooms on level 3", level_3, ("(all of those in the plan)", "(third floor)")), ("Micro bedrooms", MICRO, ("(the smallest ones)", "(the small ones)", "(also called nurseries)", "(see sheet A-201)")), ("Main bedrooms", is_("room", "BED"), ("(the primary ones)", "(the big ones)", "(the primary bedrooms)")),
            ("Every bedroom", None, ("(main, second and micro)", "(main, second or micro)", "(micro, main and second)", "(see sheets A-201 and A-202)")),
            ("All bedrooms", None, ("(including the ones on level 3)", "(small or large)", "(yes, all of them)", ", including those facing the street,", ", even the ones in the corner,")), ("Bedrooms", D, ("(only the ones in Building D)",))):
        for note in notes: assert overlooked(f"{group} {note} need 130 sf clear.", clear(130, only)) is None, (group, note, overlooked(f"{group} {note} need 130 sf clear.", clear(130, only)))
    for more in ("(the usual minimum)", "(flag those that don't)", "; list the ones that fail", "(mark the ones that fail)", ", no matter which ones", ", as the code says", ". Show me the ones that don't"):
        assert overlooked(f"Every bedroom needs 130 sf clear{more if more[0] in ',;.' else ' ' + more}.", clear(130)) is None, more


# ---------- homes the data can't tell apart ----------
SOME_HOMES = ("At least 10 accessible homes.", "Provide at least 10 affordable homes.", "At least 5 homes must be wheelchair accessible.", "At least 8 homes must have a balcony.", "At least 12 homes should face the courtyard.",
              "At least 4 of the homes must be for seniors.", "Include at least 5 studios.", "At least 6 live/work units.", "No fewer than 10 homes with two exits.", "The project needs 12 family homes or more.",
              "At least 10 homes must have their own front door on the street.", "Accessible homes: at least 10.", "The project needs at least 10 accessible homes and two amenity rooms.")
FOR_EACH = ("There should be no more than 8 homes per corridor.", "No more than 12 homes per floor.", "Each floor may have at most 12 homes.", "At least 10 homes on every level.", "Every building needs at least 20 homes.",
            "No building may have more than 30 homes.", "At most 12 homes on one floor.", "Both buildings need at least 20 homes each.")
EVERY_HOME = ("At least 40 homes.", "The project must have at least 40 homes.", "At least 40 dwelling units in total.", "The two buildings together must hold at least 40 homes.", "At least 40 homes, counting both parcels.",
              "Fit at least 40 apartments on the hill.", "At least 40 new homes.", "We promised the client at least 40 homes.", "The project must have at least 40 homes: 34 new ones, and 6 for the homes that used to stand on Parcel D.",
              "At least 40 homes and a laundry room in every building.", "Every building must have two exits and the project at least 40 homes.", "At least 40 homes, two amenity rooms and a bike room.")


def test_a_count_of_some_homes_is_not_answered_with_all_of_them() -> None:
    def homes(rule: str) -> dict:
        most, number = any(words in rule for words in ("no more", "No more", "at most", "At most", "may have more")), next(int(word) for word in rule.replace(".", " ").split() if word.isdigit())
        return {"applies_to": "building", "metric": "total_units", "op": "<=" if most else ">=", "value": number}
    silent = [rule for rule in SOME_HOMES if not (said := overlooked(rule, homes(rule))) or "if_kept" not in said]
    assert not silent, f"answered for every home without a word: {silent}"
    counted = [rule for rule in FOR_EACH if not (said := overlooked(rule, homes(rule))) or "hint" in said]
    assert not counted, f"one number for the whole project can't answer these: {counted}"
    stopped = [(rule, said["error"]) for rule in EVERY_HOME if (said := overlooked(rule, homes(rule)))]
    assert not stopped, stopped


def test_a_remark_behind_the_rule_is_not_asked_about() -> None:
    """"At least 40 homes, as discussed" was asked about as if "discussed" were a kind of home."""
    homes = {"applies_to": "building", "metric": "total_units", "op": ">=", "value": 40}
    remarks = (", as discussed", ", as we agreed", ", thank you", ", ok?", ", which is generous", ", bigger is better", ", the larger the better", ", following Tuesday's review", ", in line with the code", ", following the code and the brief", ", meeting the city standard", ", under any circumstances", ", no matter what",
               ", without fail", ", and nothing smaller", ", and more is welcome", ", and I mean every one", ", and tell me which ones fail", ", and this is non-negotiable", " and preferably more", " (this is the main rule)", " — no exceptions", ", for comfort and dignity", ", as discussed, thanks")
    for more in remarks:
        for rule, spec in ((f"Every bedroom must be at least 120 sf{more}.", clear(120)), (f"The project must have at least 40 homes{more}.", homes)):
            review, said, model = answer(rule, [check(spec)])
            assert (review["status"], len(model.asked)) == ("checked", 1), (rule, review["status"], said["detail"])
    for rule in ("At least 40 homes, following the courtyard.", "At least 40 homes, as large as the ones on level 2.", "At least 40 homes, which is by the street.", "At least 40 homes, for families."):  # these may pick out some
        assert answer(rule, [check(homes)])[0]["status"] != "checked", rule
    assert overlooked("Every bedroom must be at least 120 sf, and that includes the micro ones.", clear(120), version_data=v55) is None


def test_a_limit_for_some_homes_is_not_answered_with_the_whole_project() -> None:
    """The saved walks are the longest of all homes, and nothing says which homes are for BCC families."""
    walk, turns = ({"applies_to": "building", "metric": metric, "op": "<=", "value": value} for metric, value in (("max_door_to_lift_ft", 100), ("max_door_to_lift_turns", 4)))
    lift, out = ({"applies_to": "building", "metric": metric, "op": ">=", "value": 10} for metric in ("homes_reaching_lift", "homes_with_continuous_egress_to_row"))
    for rule, spec, words in (("Every home for a BCC family must be within 100 feet of the elevator.", walk, "for a BCC family"), ("Each BCC home must be within 100 feet of the elevator.", walk, "BCC home"), ("BCC units: max 100 ft to the elevator.", walk, "BCC units"),
                              ("BCC families must not walk more than 100 ft to an elevator.", walk, "BCC families"), ("Every home reserved for BCC must have at most 4 turns to the elevator.", turns, "reserved for BCC"), ("Every accessible home must be within 100 ft of the elevator.", walk, "accessible home"),
                              ("The homes for visually impaired children must be within 100 ft of the elevator.", walk, "for visually impaired children")):
        review, said, model = answer(rule, [check(spec)])
        assert review["status"] == "ask_clarification" and not review["findings"] and f"which homes “{words}” means" in said["detail"], (rule, review["status"], said["detail"])
    for rule, spec in (("All 10 BCC homes must be able to reach an elevator on their own floor.", lift), ("At least 10 BCC homes must have a way out to the street.", out)): assert "“BCC homes”" in overlooked(rule, spec, (), v55)["error"], rule
    for rule, spec in (("Every home must be within 100 feet of the elevator.", walk), ("Every family must be within 100 feet of the elevator.", walk), ("Every home, BCC or not, must be within 100 ft of the elevator.", walk), ("No one may need more than 4 turns to reach an elevator.", turns),
                       ("At least 20% of homes must go to BCC families, and no home may be more than 100 ft from an elevator.", walk), ("At least 8 BCC homes need two or more bedrooms. The walk to the elevator must be at most 100 ft for every home.", walk)):
        assert overlooked(rule, spec, (), v55) is None, (rule, overlooked(rule, spec, (), v55))


# ---------- when the AI and the double-check read a rule differently ----------
def test_the_ai_is_asked_who_the_rule_is_about_not_told() -> None:
    rule = "Bedrooms need 130 sf clear; micro bedrooms live by other standards."  # words the double-check doesn't know
    review, said, model = answer(rule, [check(clear(130, NOT_MICRO))])
    assert review["status"] == "ask_clarification" and all(result in said["detail"] for result in ("3 of 48 bedrooms other than micro bedrooms do not meet it.", "10 of 10 micro bedrooms do not meet it.")), (review["status"], said["detail"])
    asked = model.asked[1][-1]["content"]
    assert "every bedroom" not in asked and "bedrooms other than micro bedrooms" in asked and "Read the rule again" in asked and "exactly the same" in asked, asked


# ---------- when the AI says the data lacks something it has ----------
def test_a_wrong_no_about_what_is_saved_is_questioned_once() -> None:
    rule, no = "Micro bedrooms on floor 5 and above need at least 130 square feet of clear floor area.", "The saved model data does not include the floor number for each room."
    refusal, high = call("ask_clarification", {"kind": "cannot_check", "question": no}), {"all_of": [MICRO, is_("level", 5, ">=")]}
    review, said, model = answer(rule, [refusal], [check(clear(130, high))])
    assert (review["status"], said["headline"]) == ("checked", "3 of 3 micro bedrooms on level 5 or higher do not meet this rule."), (review["status"], said["headline"])
    told = json.loads(model.asked[1][-1]["content"])["hint"]
    assert "level" in told and '"value": 5' in told, told
    review, said, model = answer(rule, [refusal])
    assert (review["status"], said["detail"], len(model.asked)) == ("cannot_check", no, 2), (review["status"], said["detail"], len(model.asked))
    size, count = "no 2B bedroom with less than 130 sf clear, i dont want that", "The model has no field for a bedroom's bedroom count (1B/2B/3B). How should I identify the bedrooms you mean?"
    review, said, model = answer(size, [call("ask_clarification", {"kind": "clarification", "question": count})], [check(clear(130, is_("home_bedrooms", 2)))])  # the same wrong no, put as a question
    assert (review["status"], said["headline"]) == ("checked", "3 of 8 bedrooms in 2-bedroom homes do not meet this rule."), (review["status"], said["headline"])
    which = "Do you mean bedrooms in two-bedroom homes, or the second bedrooms?"
    review, said, model = answer(size, [call("ask_clarification", {"kind": "clarification", "question": which})])  # a real question goes to him at once
    assert (review["status"], said["detail"], len(model.asked)) == ("ask_clarification", which, 1), (review["status"], said["detail"], len(model.asked))
    for rule, why in (("Bedrooms on level 3 must have ceilings of at least 9 ft.", "The saved data has no ceiling heights."), ("Bedrooms with a balcony on level 3 need 130 sf clear.", "The saved data doesn't say which bedrooms on level 3 have a balcony.")):
        review, said, model = answer(rule, [call("ask_clarification", {"kind": "cannot_check", "question": why})])
        assert (said["detail"], len(model.asked)) == (why, 1), (rule, said["detail"], len(model.asked))


def test_a_wrong_no_about_beds_counts_and_totals_is_questioned_too() -> None:
    """The unseen exam: the AI said no field had it, and one had."""
    def no(why: str, kind: str = "cannot_check") -> dict: return call("ask_clarification", {"kind": kind, "question": why})
    queen, all_homes = {"applies_to": "playroom", "metric": "queen_fits", "op": "==", "value": True}, {"applies_to": "building", "metric": "homes_reaching_lift", "op": ">=", "value": 46}
    big, few = {"applies_to": "bedroom", "metric": "clear_sf", "op": ">", "value": 170}, {"applies_to": "building", "metric": "total_units", "op": "<", "value": 50}
    for rule, why, told, spec, mode, headline in (
        ("How many of the playrooms can actually take a queen bed?", "The saved model records whether a queen bed fits in each bedroom, but it has no equivalent fit flag for playrooms.", "queen_fits", {**queen}, "flag_if", None),
        ("Every playroom must fit a queen bed.", "The saved model has no field measuring whether a queen bed fits in a playroom.", "queen_fits", queen, "pass_if", "7 of 10 playrooms do not meet this rule."),
        ("Quick q - how many bedrooms are over 170 sf", "The saved model doesn't include a count of bedrooms above a given size; each bedroom can only be tested individually.", "flag_if", big, "flag_if", None),
        ("Fewer than 50 homes in the whole project. Is that right?", "The saved model only records the unit count for each building separately, and I can't add the two buildings together to get a project-wide total.", "total_units", few, "pass_if", "The project meets this rule."),
        ("Every single home has to have a route to the lift.", "The model records how many homes can reach an elevator on their own floor, but it can't compare that count to the total number of homes in one check.", "46", all_homes, "pass_if", "The project does not meet this rule."),
        ("Does it still work if the minimum bedroom is 123.5 sf?", "Which rule are you asking about? I don't have a saved rule to test against a 123.5 sf minimum bedroom.", "no other rule", clear(123.5), "pass_if", "4 of 58 bedrooms do not meet this rule."),
    ):
        review, said, model = answer(rule, [no(why, "clarification" if "Which rule" in why else "cannot_check")], [check(spec, mode=mode)])
        assert review["status"] == "checked" and headline in (None, said["headline"]), (rule, review["status"], said["headline"], said["detail"])
        assert told in json.loads(model.asked[1][-1]["content"])["hint"], (rule, model.asked[1][-1])
        review, said, model = answer(rule, [no(why)])  # it may be right after all
        assert (review["status"], len(model.asked)) == ("cannot_check", 2), (rule, review["status"], len(model.asked))
    for rule, why in (  # these it doesn't have
        ("Every playroom must fit a king bed.", "The saved data has no field for whether a king bed fits in a playroom."), ("Every playroom must fit a queen bed and have a window.", "The saved data has no windows for playrooms."),
        ("At least ten bedrooms must be over 170 sf.", "The saved data has no count of bedrooms above a size."), ("How many bedrooms with a balcony are over 130 sf?", "The saved data doesn't count bedrooms with a balcony."),
        ("Fewer than 10 homes on every floor.", "The saved data has no number of homes for each floor, only for the whole project."), ("Building D may have at most 20 homes.", "The saved data has no total for one building."),
        ("At least 5 homes must have a balcony.", "The saved data has no total of homes with a balcony."), ("Every home must have a route to the roof garden.", "The model has no count of homes that reach a roof garden."),
        ("Is every home close to the lift?", "What distance do you mean? The data has no limit for how many homes are close enough."),
        ("Every bedroom must fit a queen bed and a desk.", "Desks are not saved; the data only says whether a queen bed fits."), ("Every playroom must fit two single beds and a play table.", "Play tables are not saved; the data only says whether two single beds fit."),
        ("Bedrooms must take a queen bed with a nightstand on each side.", "Nightstands are not saved, only whether a queen bed fits."), ("Bedrooms must take a queen bed and leave the window reachable.", "Window positions are not saved, but whether a queen bed fits is."),
        ("Every home must reach an elevator without stairs or ramps.", "The saved data doesn't count the homes that reach an elevator without stairs or ramps."),
    ):
        review, said, model = answer(rule, [no(why)])
        assert (review["status"], said["detail"], len(model.asked)) == ("cannot_check", why, 1), (rule, review["status"], said["detail"], len(model.asked))


def test_the_total_number_of_homes_written_as_a_word_can_be_corrected() -> None:
    lift = {"applies_to": "building", "metric": "homes_reaching_lift", "op": "==", "value": "total_units"}
    review, said, model = answer("Every single home has to have a route to the lift.", [check(lift)], [check({**lift, "op": ">=", "value": 46})])
    assert (review["status"], said["headline"]) == ("checked", "The project does not meet this rule."), (review["status"], said["headline"])
    assert "46 homes" in json.loads(model.asked[1][-1]["content"])["hint"], model.asked[1][-1]


def test_homes_and_kinds_of_rooms_said_in_other_ways() -> None:
    """From the unseen exam. The expected counts are its author's or were counted from v55 by hand."""
    in_2b, in_3b, d_level_2 = is_("home_bedrooms", 2), is_("home_bedrooms", 3), {"all_of": [D, is_("level", 2), is_("home_bedrooms", 1)]}
    for rule, only, others in (
        ("If a bedroom belongs to a 2B home, it needs at least 130 sf clear.", in_2b, in_3b), ("If the home is a 3B then every bedroom in it needs 130 sf clear.", in_3b, in_2b),
        ("When a unit is a 2BR, its bedrooms need 130 sf clear.", in_2b, None), ("Second bedrooms in the 2B units (BED2) - check theyre 130 sf clear.", {"all_of": [in_2b, is_("room", "BED2")]}, in_3b),
        ("BED2 needs 130 sf clear.", is_("room", "BED2"), None), ("Bldg D, level 2, the 1B bedrooms (skip A1): need 130 sf clear.", d_level_2, {"all_of": [D, is_("home_bedrooms", 2)]}),
        ("On levels 2 and 3, 1B bedrooms need 130 sf clear.", {"all_of": [is_("home_bedrooms", 1), {"any_of": [is_("level", 2), is_("level", 3)]}]}, {"all_of": [is_("home_bedrooms", 1), is_("level", 2)]}),
        ("Bedrooms in 2- and 3-bedroom homes on level 2 need 130 sf clear.", {"all_of": [{"any_of": [in_2b, in_3b]}, is_("level", 2)]}, {"all_of": [in_3b, is_("level", 2)]}),
    ):
        assert overlooked(rule, clear(130, only), version_data=v55) is None, (rule, overlooked(rule, clear(130, only), version_data=v55))
        assert overlooked(rule, clear(130, others), version_data=v55) is not None, rule


def test_the_ai_is_told_which_side_is_the_width() -> None:
    rule, main = "Every main bedroom must be at least 11 feet wide.", is_("room", "BED")
    which = "The saved room data records each bedroom's shorter and longer side, but not which side is the \"width\". Should the 11 ft minimum apply to the shorter side or the longer side?"
    ask = lambda why: call("ask_clarification", {"kind": "clarification", "question": why})
    review, said, model = answer(rule, [ask(which)], [check({"applies_to": "bedroom", "metric": "min_clear_side_ft", "op": ">=", "value": 11, "only": main})])
    assert (review["status"], said["headline"]) == ("checked", "2 of 44 main bedrooms do not meet this rule."), (review["status"], said["headline"])
    assert "min_clear_side_ft" in json.loads(model.asked[1][-1]["content"])["hint"], model.asked[1][-1]
    review, said, model = answer(rule, [ask(which)])  # it may have a reason to ask
    assert (review["status"], said["detail"], len(model.asked)) == ("ask_clarification", which, 2), (review["status"], said["detail"], len(model.asked))
    for rule, why in (("Every bedroom door must be at least 3 feet wide.", "The saved data has no door widths."), ("Every bedroom window must be at least 4 feet wide.", "The width of a window isn't saved. Do you mean the shorter side of the room?"),
                      ("The hallway beside every bedroom must be at least 5 feet wide.", "Hallway widths are not saved."), ("One side of every bedroom must be at least 11 feet.", "Do you mean the shorter side or the longer side?"), ("Is the micro bedroom wide enough for a kid?", "Which width should it have?"),
                      ("Every bedroom must fit a wheelchair turning circle 5 feet wide.", "Turning circles aren't saved. Do you mean the shorter side?"), ("The trash room must be at least 8 feet wide.", "The width of the trash room isn't saved.")):
        review, said, model = answer(rule, [ask(why)])
        assert (said["detail"], len(model.asked)) == (why, 1), (rule, said["detail"], len(model.asked))


def test_the_shorter_side_is_not_the_longer_one() -> None:
    def side(which: str, feet: float) -> dict: return {"applies_to": "bedroom", "metric": f"{which}_clear_side_ft", "op": ">=", "value": feet}
    for rule, right, wrong in (("Every bedroom must be at least 14 ft wide along its longer side.", side("max", 14), side("min", 14)), ("The longest side of every bedroom must be at least 14 ft wide.", side("max", 14), side("min", 14)),
                               ("Every bedroom must be at least 14 ft long.", side("max", 14), side("min", 14)), ("Every bedroom must be at least 10 ft wide.", side("min", 10), side("max", 10)),
                               ("No bedroom may be narrower than 10 ft.", side("min", 10), side("max", 10)), ("The shorter side of every bedroom must be at least 10 ft.", side("min", 10), side("max", 10))):
        assert overlooked(rule, right) is None, (rule, overlooked(rule, right))
        review, said, model = answer(rule, [check(wrong)], [check(right)])
        assert (review["status"], review["specs_run"]) == ("checked", [right]), (rule, review["status"], review["specs_run"])
        if "side" in rule:  # it asks which side, and the rule says which
            review, said, model = answer(rule, [call("ask_clarification", {"kind": "clarification", "question": "Which side is the width: the shorter or the longer one?"})], [check(right)])
            assert (review["status"], review["specs_run"], len(model.asked)) == (("checked", [right], 2) if "long" in rule else ("ask_clarification", [], 1)), (rule, review["status"], review["specs_run"])
        review, said, model = answer(rule, [check(wrong)])  # it stands by its check: he is asked, with what each side comes to
        assert review["status"] == "ask_clarification" and "shorter side" in said["detail"] and "longer side" in said["detail"], (rule, review["status"], said["detail"])
    for rule in ("Every bedroom must be at least 10 ft in every direction.", "Every bedroom must be 10 ft clear.", "Every bedroom must be at least 10 ft on its narrowest side.", "A bedroom must not be narrower than 10 ft, nor shorter than 12 ft on its long side."): assert overlooked(rule, side("min", 10)) is None, (rule, overlooked(rule, side("min", 10)))
    assert overlooked("No side of a bedroom may be longer than 18 ft.", {**side("max", 18), "op": "<="}) is None


def test_a_wrong_no_about_the_number_of_home_types_is_questioned_too() -> None:
    share, types = {"metric": "bcc_share_pct", "op": ">=", "value": 20}, {"metric": "unit_type_count", "op": "==", "value": 3}
    part, whole = {"applies_to": "building", **share}, {"applies_to": "building", "all_of": [types, share]}
    for named in ("dwelling types", "different home types", "types of apartments"):
        rule, no = f"The project needs exactly three {named}, and at least 20 percent of homes for BCC families.", f"The saved model does not record the number of {named} in the scheme."
        refusal = call("ask_clarification", {"kind": "cannot_check", "question": no})
        review, said, model = answer(rule, [check(part)], [refusal], [check(whole)])
        assert (review["status"], review["specs_run"]) == ("checked", [whole]), (rule, review["status"], review["cannot_check_reason"])
        assert "unit_type_count" in json.loads(model.asked[2][-1]["content"])["hint"], model.asked[2][-1]
        review, said, model = answer(rule, [check(part)], [refusal])  # it may be right after all
        assert (review["status"], review["cannot_check_reason"], len(model.asked)) == ("partial", no, 3), (review["status"], review["cannot_check_reason"], len(model.asked))
    for rule, why in (("Every floor must have at least three unit types.", "The saved data doesn't give the number of unit types on each floor."), ("Building D must have at least two home types.", "Home types are not saved for one building."),
                      ("The project must have at least three types of amenity spaces.", "The saved data doesn't name the types of amenity spaces."), ("At least two home types must have a balcony.", "The saved data has no balconies."),
                      ("The 3 home types must each have a balcony.", "Balconies by home type are not saved."), ("Provide at least 3 home types, each with a balcony.", "Balconies by home type are not saved."), ("Each of the three unit types needs a storage closet.", "Closets are not saved for the unit types."),
                      ("Provide 3 home types: studios, 2-bedroom and 3-bedroom, all with balconies.", "Balconies by home type aren't saved.")):
        review, said, model = answer(rule, [call("ask_clarification", {"kind": "cannot_check", "question": why})])
        assert (review["status"], said["detail"], len(model.asked)) == ("cannot_check", why, 1), (rule, review["status"], said["detail"], len(model.asked))


def main() -> int:
    failed = 0
    for name, test in [(n, f) for n, f in globals().items() if n.startswith("test_")]:
        try: test(); print(f"PASS {name}")
        except Exception as err: failed += 1; print(f"FAIL {name}: {type(err).__name__} {err}")
    print(f"{'FAIL' if failed else 'PASS'}: {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
