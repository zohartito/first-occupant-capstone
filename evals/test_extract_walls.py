"""Checks that rooms are measured from the walls a model SHOWS, whatever type they are and whatever they are called.

Since v45 the P3 models keep replaced walls as hidden solids: v45-v49 joined walls across homes, v50 joined each building's
walls and slabs into "one skin" meshes, and v57 rebuilt the two L4 link homes as meshes. This builds small .3dm files with
the same layers and names in a temporary folder and runs the real extractor on them (no 302A files, no model, no network).

Run: python3 evals/test_extract_walls.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

import rhino3dm as r3

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B))

from extract.extract_versions import PLANS, local_to_world_poly
from rhino.first_occupant_rhino import extract_readonly_from_3dm

Box = tuple[float, float, float, float, float, float]  # x0, y0, z0, x1, y1, z1
Point = tuple[float, float]
Corner = tuple[float, float, float]

WALLS = "Homes::Walls and floors"
SKIN = "Every fix (V50)::Body - one skin, the wall runs over the slab edge (S1)"
REBUILT = "Every change (V57)::The two L4 link homes - walls, floor and roof (library plans)"
WINDOW_BOXES = "Homes::Window boxes (Melrose and the link)"
GLASS = "Glass and doors::Windows and doors"
FURNITURE = "Homes::Furniture (off)"
ONE_BED = {"name": "A1-L2-01-1B", "kind": "1B", "plan": "1B", "building": "A1", "level": 2, "z": 16.0,
           "origin": [1100.0, 700.0], "angle": 0, "mirror": False}
THREE_BED = {"name": "A1-L4-07-3B", "kind": "3B", "plan": "3B_END", "building": "A1", "level": 4, "z": 36.0,
             "origin": [1132.5, 906.7], "angle": -90, "mirror": True}


def one_bed_boxes(bedroom_wall_x: float) -> tuple[list[Box], Box]:
    """Walls and floor of the 1B plan: 0.5 ft outer walls, 0.5 ft inner walls centred on y 12 and on bedroom_wall_x."""
    x, z = bedroom_wall_x, 0.0
    walls = [(0, 0, z, 22.5, .5, 9), (0, 26.5, z, 22.5, 27, 9), (0, 0, z, .5, 27, 9), (22, 0, z, 22.5, 27, 9),
             (0, 11.75, z, 22.5, 12.25, 9), (x - .25, 12, z, x + .25, 27, 9)]
    return walls, (0, 0, -1, 22.5, 27, 0)


BEDROOM_SF = round((12.75 - .5) * (26.5 - 12.25), 1)       # bedroom_wall_x = 13, the plan's own line
SMALL_BEDROOM_SF = round((8.75 - .5) * (26.5 - 12.25), 1)  # bedroom_wall_x = 9, where the replaced wall stood


def three_bed_boxes() -> tuple[list[Box], Box]:
    """Outer walls of the 3B_END plan and the walls round its bedroom, bath and back room; nothing divides the back room."""
    return [(0, 0, 0, 30, .5, 9), (0, 26.5, 0, 45, 27, 9), (0, 0, 0, .5, 27, 9), (44.5, 12, 0, 45, 27, 9), (30, 0, 0, 30.5, 12, 9),
            (30, 11.5, 0, 45, 12, 9), (0, 14.75, 0, 13.5, 15.25, 9), (13.25, 15, 0, 13.75, 27, 9), (13.5, 16.75, 0, 45, 17.25, 9),
            (20.75, 17, 0, 21.25, 27, 9)], (0, 0, -1, 45, 27, 0)


class Model:
    """A .3dm under construction: boxes given in a home's own plan coordinates, placed as the extractor expects."""

    def __init__(self) -> None:
        self.file, self.layers = r3.File3dm(), {}

    def layer(self, path: str, on: bool = True) -> int:
        """Index of a nested layer, created with its parents; on=False switches the last one off."""
        parent = None
        for depth in range(1, path.count("::") + 2):
            full = "::".join(path.split("::")[:depth])
            if full not in self.layers:
                layer = r3.Layer()
                layer.Name = full.split("::")[-1]
                if parent is not None:
                    layer.ParentLayerId = self.file.Layers[parent].Id
                self.layers[full] = self.file.Layers.Add(layer)
            parent = self.layers[full]
        self.file.Layers[parent].Visible = on
        return parent

    def add(self, geometry: Any, name: str, layer: int, shown: bool = True) -> None:
        attributes = r3.ObjectAttributes()
        attributes.Name, attributes.LayerIndex, attributes.Visible = name, layer, shown
        self.file.Objects.Add(geometry, attributes)

    def solid(self, box: Box, home: dict[str, Any], name: str, layer: int, shown: bool = True) -> None:
        z0, z1 = home["z"] + box[2], home["z"] + box[5]
        ring = r3.Polyline([r3.Point3d(x, y, z0) for x, y in placed(box, home)]).ToPolylineCurve()
        solid = r3.Extrusion.Create(ring, z1 - z0, True)
        bounds = solid.GetBoundingBox()
        assert abs(bounds.Min.Z - z0) < 1e-6 and abs(bounds.Max.Z - z1) < 1e-6, (name, bounds.Min.Z, bounds.Max.Z)
        self.add(solid, name, layer, shown)

    def sideways(self, box: Box, home: dict[str, Any], name: str, layer: int, opening: Box | None = None) -> None:
        """A wall drawn in elevation and extruded through its thickness, as the joined walls are; `opening` is a hole in it.

        For a home that is neither turned nor mirrored.
        """
        x0, y0, z0, x1, y1, z1 = box
        along_x = x1 - x0 > y1 - y0
        corner = [home["origin"][0] + x0, home["origin"][1] + (y1 if along_x else y0), home["z"] + z0]
        through = [corner[0], home["origin"][1] + y0, corner[2]] if along_x else [home["origin"][0] + x1, corner[1], corner[2]]
        solid = r3.Extrusion()
        assert solid.SetPathAndUp(r3.Point3d(*corner), r3.Point3d(*through), r3.Vector3d(0, 0, 1))
        for part in (box, opening) if opening else (box,):
            a, b = (part[0] - x0, part[3] - x0) if along_x else (part[1] - y0, part[4] - y0)
            low, high = part[2] - z0, part[5] - z0
            ring = r3.Polyline([r3.Point3d(u, v, 0) for u, v in ((a, low), (b, low), (b, high), (a, high), (a, low))]).ToPolylineCurve()
            assert solid.SetOuterProfile(ring, True) if part is box else solid.AddInnerProfile(ring)
        bounds = solid.GetBoundingBox()
        for got, wanted in zip((bounds.Min, bounds.Max), (box[:3], box[3:])):
            at = (got.X - home["origin"][0], got.Y - home["origin"][1], got.Z - home["z"])
            assert max(abs(g - w) for g, w in zip(at, wanted)) < 1e-6, (name, at, wanted)
        self.add(solid, name, layer)

    def mesh(self, boxes: list[Box], home: dict[str, Any], name: str, layer: int, open_side: tuple[Point, Point] | None = None) -> None:
        """One mesh made of closed boxes that may touch or overlap; `open_side` names, in plan, one upright face to leave out."""
        mesh, left_out = r3.Mesh(), 0
        for box in boxes:
            at, ring = len(mesh.Vertices), placed(box, home)[:4]
            for z in (home["z"] + box[2], home["z"] + box[5]):
                for x, y in ring:
                    mesh.Vertices.Add(x, y, z)
            for quad in ((3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
                side = {ring[corner % 4] for corner in quad}
                if open_side and side == {(home["origin"][0] + x, home["origin"][1] + y) for x, y in open_side}:
                    left_out += 1
                else:
                    mesh.Faces.AddFace(*(at + corner for corner in quad))
        assert left_out == (1 if open_side else 0), f"{left_out} faces left out"
        self.add(mesh, name, layer)

    def read(self, *homes: dict[str, Any]) -> dict[str, Any]:
        """Save the model with its plan data and run the app's own read-only extraction on it."""
        with tempfile.TemporaryDirectory(prefix="fo_walls_") as tmp:
            model, plan = Path(tmp) / "model.3dm", Path(tmp) / "v7_input.json"
            assert self.file.Write(str(model), 8)
            plan.write_text(json.dumps({"homes": list(homes)}))
            return extract_readonly_from_3dm(model, plan, version="test")


def placed(box: Box, home: dict[str, Any]) -> list[Point]:
    """A box's plan corners in the model's coordinates, counter-clockwise and closed."""
    ring = [tuple(p) for p in local_to_world_poly((box[0], box[1], box[3], box[4]), home, PLANS[home["plan"]]["w"])]
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))
    ring = ring if area > 0 else ring[::-1]
    return ring + ring[:1]


def sizes(data: dict[str, Any]) -> dict[str, float]:
    return {room["id"].split(":")[1]: room["clear_sf"] for room in data["rooms"]}


def expect(got: float | None, wanted: float, what: str) -> None:
    assert got is not None and abs(got - wanted) <= 0.15, f"{what}: measured {got} sf, should be {wanted} sf"


def check_shown_solid_walls() -> None:
    """v29-v44: walls are shown solids named for their home."""
    m, name = Model(), ONE_BED["name"]
    walls, floor = one_bed_boxes(13)
    for box in walls:
        m.solid(box, ONE_BED, f"{name} walls", m.layer(WALLS))
    m.solid(floor, ONE_BED, f"{name} floor", m.layer(WALLS))
    expect(sizes(m.read(ONE_BED)).get("BED"), BEDROOM_SF, "shown solids")


def with_replaced_walls(m: Model) -> str:
    """The walls and floor a later version replaced: still in the file, hidden, with the bedroom wall 4 ft further in."""
    walls, floor = one_bed_boxes(9)
    for box in walls:
        m.solid(box, ONE_BED, f"{ONE_BED['name']} walls", m.layer(WALLS), shown=False)
    m.solid(floor, ONE_BED, f"{ONE_BED['name']} floor", m.layer(WALLS), shown=False)
    return ONE_BED["name"]


def check_walls_joined_across_homes() -> None:
    """v45-v49: shown solids on the wall layer that no longer start with the home's name."""
    m = Model()
    name = with_replaced_walls(m)
    walls, floor = one_bed_boxes(13)
    for box in walls:
        m.solid(box, ONE_BED, f"rest of {name} walls (V45: its other walls joined their planes)", m.layer(WALLS))
    m.solid(floor, ONE_BED, "A1-L2-1 - one piece (V45, 9 pieces merged)", m.layer(WALLS))
    expect(sizes(m.read(ONE_BED)).get("BED"), BEDROOM_SF, "joined solids")


def check_walls_built_sideways() -> None:
    """v45-v49: many joined walls are drawn in elevation, with their openings, and extruded through their thickness."""
    m, joined = Model(), "A1-L2-0 - one piece (V45, 23 pieces merged)"
    walls, floor = one_bed_boxes(13)
    back, bedroom_wall = walls.pop(1), walls.pop()
    for box in walls:
        m.solid(box, ONE_BED, joined, m.layer(WALLS))
    m.solid(floor, ONE_BED, joined, m.layer(WALLS))
    m.sideways(back, ONE_BED, joined, m.layer(WALLS), opening=(3, 26.5, 3, 9, 27, 8))
    m.sideways(bedroom_wall, ONE_BED, joined, m.layer(WALLS), opening=(12.75, 20, 7, 13.25, 23, 8))  # above the cut: solid at 4 ft
    expect(sizes(m.read(ONE_BED)).get("BED"), round((12.75 - .5) * (26.5 - 12.25) + 6 * .5, 1), "sideways walls, one with a window opening")


def check_floor_split_between_pieces() -> None:
    """v44-v49: the piece named for the home stops short, and a joined piece carries the rest of the slab."""
    m, name = Model(), ONE_BED["name"]
    walls, _ = one_bed_boxes(13)
    for box in walls:
        m.solid(box, ONE_BED, f"{name} walls", m.layer(WALLS))
    m.solid((0, 0, -1, 22.5, 25, 0), ONE_BED, f"{name} floor", m.layer(WALLS))
    m.solid((0, 25, -1, 22.5, 27, 0), ONE_BED, "A1-L2-0 - one piece (V45, 6 pieces merged)", m.layer(WALLS))
    expect(sizes(m.read(ONE_BED)).get("BED"), BEDROOM_SF, "floor in two pieces")


def check_one_skin_body() -> None:
    """v50 on: one mesh per building holds the walls and the slab, and is not named for any home."""
    m = Model()
    with_replaced_walls(m)
    walls, floor = one_bed_boxes(13)
    m.mesh([*walls, floor], ONE_BED, "A.1 body - one skin over the slab edges (S1, part 1)", m.layer(SKIN))
    expect(sizes(m.read(ONE_BED)).get("BED"), BEDROOM_SF, "one-skin mesh")


def check_one_skin_with_a_missing_sliver() -> None:
    """The real skins lack a few thin faces: the wall behind one is still solid."""
    m = Model()
    with_replaced_walls(m)
    walls, floor = one_bed_boxes(13)
    walls[5] = (12.75, 12, 0, 13.25, 24, 9)       # the bedroom wall stops at a 2.5 ft opening, and its free end has no face
    m.mesh([*walls, floor], ONE_BED, "A.1 body - one skin over the slab edges (S1, part 1)", m.layer(SKIN), open_side=((12.75, 24), (13.25, 24)))
    expect(sizes(m.read(ONE_BED)).get("BED"), round((12.75 - .5) * (26.5 - 12.25) + .25 * 2.5, 1), "one-skin mesh, the bedroom wall's end face missing")


def skin_with_damage(upright: list[Point], instead: list[tuple[Corner, Corner, Corner]]) -> dict[str, float]:
    """The one-bed plan as a skin whose bedroom walls stand only along `upright`, with damaged faces `instead` of the rest."""
    m = Model()
    with_replaced_walls(m)
    outside = [(0, 0), (22.5, 0), (22.5, 27), (0, 27), (0, 0)]
    living, bath = ([(x0, y0), (x0, y1), (x1, y1), (x1, y0), (x0, y0)] for x0, y0, x1, y1 in ((.5, .5, 22, 11.75), (13.25, 12.25, 22, 26.5)))
    faces = [face for ring in (outside, living, bath, upright) for a, b in zip(ring, ring[1:])
             for face in (((*a, 0), (*b, 0), (*b, 9)), ((*a, 0), (*b, 9), (*a, 9)))]
    mesh, (x0, y0) = r3.Mesh(), ONE_BED["origin"]
    for face in [*faces, *instead]:
        mesh.Faces.AddFace(*(mesh.Vertices.Add(x0 + x, y0 + y, ONE_BED["z"] + z) for x, y, z in face))
    m.add(mesh, "A.1 body - one skin over the slab edges (S1, part 1)", m.layer(SKIN))
    m.solid(one_bed_boxes(13)[1], ONE_BED, f"{ONE_BED['name']} floor", m.layer(WALLS))
    return sizes(m.read(ONE_BED))


def check_one_skin_with_a_corner_cut_off() -> None:
    """From v52 on, D-L4-01-3B: beside the window a 10 in stub meets the side wall, and two faces cut that corner off."""
    end, side, floor = (11.92, 25.83), (12.75, 25.83), (12.75, 16.5)
    damaged = [((*floor, 0), (*floor, 9), (*side, 9)), ((*floor, 0), (*side, 9), (*end, 9)), ((*floor, 0), (*end, 9), (*end, 3))]
    got = skin_with_damage([floor, (12.75, 12.25), (.5, 12.25), (.5, 26.5), (11.92, 26.5), end], damaged).get("BED")
    expect(got, round((12.75 - .5) * (26.5 - 12.25) - .83 * .67, 1), "a corner cut off by damaged faces")


def check_one_skin_with_a_ceiling_corner_on_the_floor() -> None:
    """From v52 on, A1-L2-08-3B: one corner of the ceiling is drawn at the floor, so the ceiling slopes down through the room."""
    a, low, c, d = (.5, 12.25), (.5, 26.5, 0), (12.75, 26.5), (12.75, 12.25)
    damaged = [((*a, 0), low, (*a, 9)), (low, (*c, 0), (*c, 9)), (low, (*d, 9), (*a, 9)), (low, (*c, 9), (*d, 9))]
    expect(skin_with_damage([c, d, a], damaged).get("BED"), BEDROOM_SF, "a room its ceiling slopes through")


def check_window_box_is_not_floor() -> None:
    """The Melrose bedrooms: the floor stops at the wall, and the window box beyond it is a bay. Its floor laps 2 in over the slab."""
    m, name = Model(), ONE_BED["name"]
    walls, _ = one_bed_boxes(13)
    walls[1:2] = [(0, 24, 0, 3.5, 24.5, 9), (12, 24, 0, 22.5, 24.5, 9)]
    m.mesh([*walls, (0, 0, -1, 22.5, 24.5, -.2), (0, 0, -.2, 22.5, 24.33, 0)], ONE_BED, "A.1 body - one skin over the slab edges (S1, part 1)", m.layer(SKIN))
    m.solid((3.5, 24.33, -.7, 12, 27, 0), ONE_BED, f"{name} bedroom box floor", m.layer(WINDOW_BOXES))
    for x in (3.5, 11.67):
        m.solid((x, 24.5, 0, x + .33, 27, 9), ONE_BED, f"{name} bedroom box sides", m.layer(WINDOW_BOXES))
    m.solid((3.83, 26.63, 0, 11.67, 26.7, 9), ONE_BED, f"{name} bedroom box glass (floor to ceiling, in the box face)", m.layer(GLASS))
    expect(sizes(m.read(ONE_BED)).get("BED"), round((12.75 - .5) * (24 - 12.25) + 8.5 * .5, 1), "bedroom with a window box")


def check_roof_below_is_not_floor() -> None:
    """v19-v21: the roof of the home below runs on under the window box, past the edge of this home's own floor."""
    m, name = Model(), ONE_BED["name"]
    walls, _ = one_bed_boxes(13)
    walls[1:2] = [(0, 24, 0, 3.5, 24.5, 9), (12, 24, 0, 22.5, 24.5, 9)]
    for box in walls:
        m.solid(box, ONE_BED, f"{name} walls", m.layer(WALLS))
    m.solid((0, 0, -1, 22.5, 24.5, 0), ONE_BED, f"{name} floor", m.layer(WALLS))
    m.solid((0, 0, -1, 22.5, 27, 0), ONE_BED, "A1-L1-01-1B roof", m.layer(WALLS))
    expect(sizes(m.read(ONE_BED)).get("BED"), round((12.75 - .5) * (24 - 12.25) + 8.5 * .5, 1), "bedroom over a longer roof")


def check_hairline_beside_a_window() -> None:
    """A window a hair narrower than its opening does not add the strip outside the glass to the room."""
    m = Model()
    walls, floor = one_bed_boxes(13)
    walls[1:2] = [(0, 26.5, 0, 3, 27, 9), (9, 26.5, 0, 22.5, 27, 9)]
    m.mesh([*walls, floor], ONE_BED, "A.1 body - one skin over the slab edges (S1, part 1)", m.layer(SKIN))
    m.solid((3.005, 26.6, 0, 8.995, 26.65, 9), ONE_BED, f"{ONE_BED['name']} window 5", m.layer(GLASS))
    expect(sizes(m.read(ONE_BED)).get("BED"), round((12.75 - .5) * (26.5 - 12.25) + 6 * .1, 1), "bedroom behind a window")


def check_rebuilt_home() -> None:
    """v57 on: a home's own new walls and floor are meshes on a new layer."""
    m = Model()
    name = with_replaced_walls(m)
    walls, floor = one_bed_boxes(13)
    m.mesh(walls, ONE_BED, f"{name} walls", m.layer(REBUILT))
    m.mesh([floor], ONE_BED, f"{name} floor", m.layer(REBUILT))
    expect(sizes(m.read(ONE_BED)).get("BED"), BEDROOM_SF, "rebuilt mesh walls")


def check_switched_off_layer() -> None:
    """Walls on a layer whose parent is off are not shown either."""
    m = Model()
    name = ONE_BED["name"]
    old, _ = one_bed_boxes(9)
    off = m.layer("Old walls::Homes")
    m.layer("Old walls", on=False)
    for box in old:
        m.solid(box, ONE_BED, f"{name} walls", off)
    walls, floor = one_bed_boxes(13)
    m.mesh(walls, ONE_BED, f"{name} walls", m.layer(REBUILT))
    m.mesh([floor], ONE_BED, f"{name} floor", m.layer(REBUILT))
    expect(sizes(m.read(ONE_BED)).get("BED"), BEDROOM_SF, "walls under a switched-off parent layer")


def check_massing_only_home() -> None:
    """v57's options B2 and B2r: the home is a plain block, so nothing about its rooms can be measured."""
    m = Model()
    name = with_replaced_walls(m)
    m.mesh([(0, 0, -1, 22.5, 27, 10)], ONE_BED, f"V57 B2 {name} body", m.layer("V57 (options)::B2::Link homes L4 - massing"))
    data = m.read(ONE_BED)
    assert data["rooms"] == [] and data["unmeasured_homes"] == [name], f"a home with no walls was measured: {sizes(data)}, unmeasured {data['unmeasured_homes']}"


def check_neighbour_does_not_measure_a_home() -> None:
    """A neighbour's slab and party wall, touching or centred on the shared line, are not this home's floor and walls."""
    name = ONE_BED["name"]
    for wall_x, slab_x in ((22.5, 22.5), (22.25, 22.5), (22.25, 0)):  # the last slab runs on under this home
        m = Model()
        with_replaced_walls(m)
        m.solid((wall_x, 0, 0, wall_x + .5, 27, 9), ONE_BED, "A1-L2-02-1B walls", m.layer(WALLS))
        m.solid((slab_x, 0, -1, 45, 27, 0), ONE_BED, "A1-L2-0 - one piece (V45, 6 pieces merged)", m.layer(WALLS))
        data = m.read(ONE_BED)
        assert data["rooms"] == [] and data["unmeasured_homes"] == [name], f"wall at {wall_x}, slab from {slab_x}: measured {sizes(data)}"


def check_odd_objects_are_skipped() -> None:
    """A single-surface sheet on the wall layer and an empty mesh fill nothing, and do not stop the reading."""
    m, name = Model(), ONE_BED["name"]
    walls, floor = one_bed_boxes(13)
    m.mesh([*walls, floor], ONE_BED, "A.1 body - one skin over the slab edges (S1, part 1)", m.layer(SKIN))
    at = [ONE_BED["origin"][0] + 5, ONE_BED["origin"][1] + 15, ONE_BED["z"]]
    upright = r3.Extrusion.Create(r3.LineCurve(r3.Point3d(*at), r3.Point3d(at[0] + 4, at[1], at[2])), 9, False)
    flat = r3.Extrusion.Create(r3.LineCurve(r3.Point3d(*at), r3.Point3d(at[0], at[1], at[2] + 9)), 4, False)
    assert upright and flat and abs(flat.PathTangent.Z) < 0.01
    for sheet in (upright, flat):
        m.add(sheet, "a sheet", m.layer(WALLS))
    m.add(r3.Mesh(), f"{name} furniture fixed", m.layer(FURNITURE, on=False))
    expect(sizes(m.read(ONE_BED)).get("BED"), BEDROOM_SF, "a model with odd objects")


def three_bed(*partition: Box) -> dict[str, float]:
    """The v57 three-bed: mesh walls, the wardrobe's 3 ft furniture box at x 33, its old partition hidden, and perhaps a new one."""
    m, name = Model(), THREE_BED["name"]
    walls, floor = three_bed_boxes()
    m.mesh(walls, THREE_BED, f"{name} walls", m.layer(REBUILT))
    m.mesh([floor], THREE_BED, f"{name} floor", m.layer(REBUILT))
    m.solid((30, 17.17, 0, 32, 26.33, 9), THREE_BED, f"{name} sliding wardrobe partition", m.layer(WALLS), shown=False)
    m.mesh([(33, 17.17, 0, 35, 26.33, 3)], THREE_BED, f"{name} furniture fixed", m.layer(FURNITURE, on=False))
    if partition:
        m.mesh(list(partition), THREE_BED, f"{name} sliding wardrobe partition (V69)", m.layer("Every change (V69)::The L4 link home A1-L4-07-3B - its sliding wardrobe partition"))
    return sizes(m.read(THREE_BED))


def check_partition_found_where_it_stands() -> None:
    """v69: the micro bedroom ends at the wall that stands there, not at a hidden one or at the furniture box."""
    got = three_bed((34.5, 17, 0, 36.5, 26.6, 9))
    expect(got.get("MICRO BEDROOM"), round((34.5 - 21.25) * (26.5 - 17.25), 1), "micro bedroom beside its partition")
    expect(got.get("PLAYROOM"), round((44.5 - 36.5) * (26.5 - 17.25), 1), "playroom beyond the partition")


def check_partition_with_a_doorway() -> None:
    """A wardrobe or a thin partition that leaves a doorway still divides the room, and so does a hollow wardrobe."""
    for what, partition, micro_x, play_x in (("wardrobe", [(34.5, 17, 0, 36.5, 23.5, 9)], 34.5, 36.5), ("wardrobe in two parts", [(34.5, 17, 0, 36.5, 20, 9), (34.5, 23, 0, 36.5, 26.6, 9)], 34.5, 36.5),
                                              ("hollow wardrobe", [(34.5, 17, 0, 34.6, 26.6, 9), (36.4, 17, 0, 36.5, 26.6, 9)], 34.5, 36.5)):
        got = three_bed(*partition)
        expect(got.get("MICRO BEDROOM"), round((micro_x - 21.25) * (26.5 - 17.25), 1), f"micro bedroom beside a {what}")
        expect(got.get("PLAYROOM"), round((44.5 - play_x) * (26.5 - 17.25), 1), f"playroom beside a {what}")
    got = three_bed((33, 17, 0, 33.4, 24, 9))  # thin: the micro bedroom is the part beyond it
    expect(got.get("MICRO BEDROOM"), round((44.5 - 33.4) * (26.5 - 17.25) + .2 * 2.5, 1), "micro bedroom beyond a thin partition")
    expect(got.get("PLAYROOM"), round((33 - 21.25) * (26.5 - 17.25) + .2 * 2.5, 1), "playroom before a thin partition")


def check_closet_and_side_wall_are_not_the_partition() -> None:
    """A closet stub or a thick side wall in the back room does not divide it, with or without the real wardrobe."""
    wardrobe, depth = (34.5, 17, 0, 36.5, 26.6, 9), 26.5 - 17.25
    for what, extra in (("closet stub", (25, 17, 0, 25.4, 22.8, 9)), ("thick side wall", (43.8, 17, 0, 45, 27, 9))):
        taken = .4 * (22.8 - 17.25) if what == "closet stub" else 0
        got = three_bed(extra, wardrobe)
        expect(got.get("MICRO BEDROOM"), round((34.5 - 21.25) * depth - taken, 1), f"micro bedroom with a {what}")
        expect(got.get("PLAYROOM"), round(((44.5 if taken else 43.8) - 36.5) * depth, 1), f"playroom with a {what}")
    expect(three_bed((25, 17, 0, 25.4, 22, 9)).get("MICRO BEDROOM"), round((33 - 21.25) * depth - .4 * (22 - 17.25), 1), "micro bedroom with a stub and no partition")


def check_no_partition() -> None:
    """v57-v67: no wall there, so the room runs to the furniture box, as in the versions before partitions were built."""
    expect(three_bed().get("MICRO BEDROOM"), round((33 - 21.25) * (26.5 - 17.25), 1), "micro bedroom with no partition")


CHECKS = (check_shown_solid_walls, check_walls_joined_across_homes, check_walls_built_sideways, check_floor_split_between_pieces, check_one_skin_body, check_one_skin_with_a_missing_sliver,
          check_window_box_is_not_floor, check_roof_below_is_not_floor, check_hairline_beside_a_window, check_rebuilt_home, check_switched_off_layer, check_massing_only_home,
          check_one_skin_with_a_corner_cut_off, check_one_skin_with_a_ceiling_corner_on_the_floor,
          check_neighbour_does_not_measure_a_home, check_odd_objects_are_skipped, check_partition_found_where_it_stands,
          check_partition_with_a_doorway, check_closet_and_side_wall_are_not_the_partition, check_no_partition)


def main() -> int:
    failed = 0
    for check in CHECKS:
        try:
            check()
            print(f"  [PASS] {check.__name__}")
        except Exception as exc:
            failed += 1
            print(f"  [FAIL] {check.__name__}: {exc or type(exc).__name__}")
    print(f"{len(CHECKS) - failed}/{len(CHECKS)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
