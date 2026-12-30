"""What each measurement and each kind of room is called on the screens (<=250 lines)."""
from __future__ import annotations

from typing import Any

NAMES = {
    "nominal_sf": "floor area to the wall centerlines", "clear_sf": "clear floor area", "free_sf": "floor area free of fixed furniture",
    "min_clear_side_ft": "shorter side", "max_clear_side_ft": "longer side", "queen_fits": "queen bed fit", "two_singles_fits": "fit of two single beds",
    "total_units": "number of homes", "unit_type_count": "number of home types", "bcc_units": "number of BCC homes",
    "bcc_2plus_br_units": "number of BCC homes with two or more bedrooms", "bcc_share_pct": "share of homes for BCC families", "max_height_ft": "building height",
    "a1_elevators": "number of elevators in Building A1", "d_elevators": "number of elevators in Building D", "max_elevators_per_building": "largest number of elevators in one building",
    "a1_egress_stairs": "number of exit stairs in Building A1", "d_egress_stairs": "number of exit stairs in Building D",
    "min_egress_routes_per_building": "smallest number of exit routes in one building", "education_sf": "education space", "amenity_count": "number of amenity spaces",
    "amenity_min_sf": "smallest amenity space", "a1_trash_sf": "Building A1 trash room", "d_trash_sf": "Building D trash room", "min_trash_sf": "smallest trash room",
    "a1_mail_sf": "Building A1 mail room", "d_mail_sf": "Building D mail room", "min_mail_sf": "smallest mail room", "a1_laundry_sf": "Building A1 laundry room",
    "d_laundry_sf": "Building D laundry room", "min_laundry_sf": "smallest laundry room", "bike_room_sf": "bike room", "open_space_sf": "open outdoor space",
    "open_space_pct": "open space share of net floor area", "homes_reaching_lift": "number of homes that can reach an elevator",
    "max_door_to_lift_ft": "longest walk from a door to the elevator", "max_door_to_lift_turns": "largest number of turns on the way to the elevator",
    "max_uncued_route_stretch_ft": "longest stretch of corridor without a cue", "homes_with_continuous_egress_to_row": "number of homes with an unbroken way to the street",
    "all_units_continuous_egress_to_row": "unbroken way from every home to the street",
}
HOW_MUCH = {">=": "at least", ">": "more than", "<=": "at most", "<": "less than", "==": "exactly", "!=": "other than"}
YES_NO = {"queen_fits": ("a queen bed fits", "no queen bed fits"), "two_singles_fits": ("two single beds fit", "two single beds do not fit"),
           "all_units_continuous_egress_to_row": ("every home has an unbroken way to the street", "not every home has an unbroken way to the street")}
_ROOM = {"BED": "main bedroom", "BED2": "second bedroom", "MICRO BEDROOM": "micro bedroom", "PLAYROOM": "playroom"}


def room_name(r: dict[str, Any]) -> str | None:
    """What a room is called, from its record or from a finding about it."""
    return _ROOM.get(r.get("room") or "", r.get("room"))
