"""Another model than P3, read with a settings file of its own: models/example.json and a made-up model that goes with it.

The model is built here with rhino3dm, in millimeters, in a temporary folder. Its layers, files, homes and rooms have other names than P3's. The numbers
it has to come out with are worked out by hand from the sizes in millimeters, never copied from a result. No AI, no Rhino and no P3 model is needed.

Run: python3 evals/test_other_model.py [part of a test's name]
"""
from __future__ import annotations

import base64
import contextlib
import json
import math
import os
import re
import struct
import subprocess
import sys
import tempfile
import uuid
import zlib
from pathlib import Path
from typing import Any, Callable, Iterator

import matplotlib
import rhino3dm as r3

SLICE_B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SLICE_B)); sys.path.insert(0, str(SLICE_B / "evals"))

from extract import extract_versions as reader
from first_occupant.tools import BUILDING_METRICS, run_check
from first_occupant.wording import answer_in_words
from model_settings import P3, SETTINGS, read_settings
from test_review_loop import Model as ScriptedAI, check, clear

EXAMPLE = SLICE_B / "models" / "example.json"
SF = 10.763910416709722  # square feet in a square meter
FT = 1 / 304.8           # feet in a millimeter
WALL, HIGH = 150, 2800   # mm: how thick and how high the walls are
Point = tuple[float, float]
Change = Callable[[dict[str, Any]], Any]
UP_TO_THE_ROOF = 'The height was measured up to something without a name on the layer "A-Roof".'


# ---------- building a model ----------
def ring(points: list[Point], z: float) -> r3.PolylineCurve:
    return r3.PolylineCurve(r3.Point3dList([r3.Point3d(x, y, z) for x, y in [*points, points[0]]]))


def rectangle(x: float, y: float, w: float, d: float) -> list[Point]: return [(x, y), (x + w, y), (x + w, y + d), (x, y + d)]


def upright(points: list[Point], bottom: float, top: float) -> r3.Extrusion:
    solid = r3.Extrusion.Create(ring(points, bottom), top - bottom, True); box = solid.GetBoundingBox()
    assert abs(box.Min.Z - bottom) < 1e-6 and abs(box.Max.Z - top) < 1e-6, (box.Min.Z, box.Max.Z)
    return solid


def polysurface(points: list[Point], bottom: float, top: float) -> r3.Brep: return upright(points, bottom, top).ToBrep(True)


def mesh(points: list[Point], bottom: float, top: float) -> r3.Mesh:
    m = r3.Mesh()
    for z in (bottom, top):
        for x, y in points: m.Vertices.Add(x, y, z)
    for quad in ((3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)): m.Faces.AddFace(*quad)
    return m


def wall(side: str, x: float, y: float, w: float, d: float) -> list[Point]:
    """The plan of the wall south, east, north or west of a room of w by d, whose inner corner is x, y."""
    return rectangle(*{"S": (x - WALL, y - WALL, w + 2 * WALL, WALL), "N": (x - WALL, y + d, w + 2 * WALL, WALL), "W": (x - WALL, y, WALL, d), "E": (x + w, y, WALL, d)}[side])


def wall_with_openings(x: float, y: float, w: float, z: float) -> r3.Extrusion:
    """The wall south of a room, drawn from the front: a doorway of 900 from the floor up, and a hole of 1000 for a window."""
    front = [(0, 0), (400, 0), (400, 2100), (1300, 2100), (1300, 0), (w, 0), (w, HIGH), (0, HIGH)]
    solid = r3.Extrusion()
    assert solid.SetPathAndUp(r3.Point3d(x, y, z), r3.Point3d(x, y - WALL, z), r3.Vector3d(0, 0, 1))
    assert solid.SetOuterProfile(ring(front, 0), True) and solid.AddInnerProfile(ring(rectangle(w - 1400, 900, 1000, 1300), 0))
    box = solid.GetBoundingBox()
    assert max(abs(a - b) for a, b in zip((box.Min.X, box.Min.Y, box.Min.Z, box.Max.X, box.Max.Y, box.Max.Z), (x, y - WALL, z, x + w, y, z + HIGH))) < 1e-6
    return solid


def _block_definition(name: str, obj_ids: list[uuid.UUID]) -> r3.InstanceDefinition:
    """Build an ON_InstanceDefinition without File3dmInstanceDefinitionTable.Add (which segfaults on Linux rhino3dm 8.17)."""
    chunk = lambda code, body: struct.pack("<IQ", code, len(body)) + body
    crc = lambda code, body: chunk(code, body + struct.pack("<I", zlib.crc32(body) & 0xFFFFFFFF))
    mc = struct.pack("<II", 1, 0) + b"\x00\x01" + uuid.uuid4().bytes_le + b"\x00\x01\x01\x00\x00\x80\x01" + struct.pack("<I", len(name) + 1) + (name + "\0").encode("utf-16-le")
    unit = bytes.fromhex("01000000008000401c00000000000000010000000000000000000000000000000000f03f0000000049990714000000000000000000000000") + struct.pack("<6d", 0.0, 0.0, 0.0, 1.0, 1.0, 1.0)
    inner = struct.pack("<II", 1, 0) + crc(0x40008002, mc) + unit + struct.pack("<BI", 1, len(obj_ids)) + b"".join(u.bytes_le for u in obj_ids) + b"\x00"
    blob = chunk(0x00027ffa, chunk(0x0002fffb, bytes.fromhex("f6bff82618267f41a158153d64a949897b4914a2")) + chunk(0x0002fffc, crc(0x40008000, inner) + b"\x00\x00\x00\x00") + chunk(0x80027fff, b""))
    return r3.InstanceDefinition.Decode({"version": 10000, "archive3dm": 60, "opennurbs": -1874554780, "data": base64.b64encode(blob).decode()})


class Model:
    """A .3dm under construction. Everything is given in millimeters, and saved in the unit the model has."""

    def __init__(self, unit: str = "Millimeters", in_mm: float = 1.0) -> None:
        self.file, self.layers, self.size = r3.File3dm(), {}, None if in_mm == 1 else r3.Transform.Scale(r3.Point3d(0, 0, 0), 1 / in_mm)
        self.file.Settings.ModelUnitSystem = getattr(r3.UnitSystem, unit)

    def layer(self, path: str, on: bool | None = None) -> int:
        parent = None
        for depth in range(1, path.count("::") + 2):
            full = "::".join(path.split("::")[:depth])
            if full not in self.layers:
                layer = r3.Layer(); layer.Name = full.rpartition("::")[2]
                if parent is not None: layer.ParentLayerId = self.file.Layers[parent].Id
                self.layers[full] = self.file.Layers.Add(layer)
            parent = self.layers[full]
        if on is not None: self.file.Layers[parent].Visible = on
        return parent

    def attributes(self, layer: str, name: str = "", shown: bool = True) -> r3.ObjectAttributes:
        a = r3.ObjectAttributes(); a.LayerIndex, a.Name, a.Visible = self.layer(layer), name, shown
        return a

    def add(self, geometry: Any, layer: str, name: str = "", shown: bool = True) -> None:
        if self.size: geometry = geometry.Duplicate(); assert geometry.Transform(self.size)
        self.file.Objects.Add(geometry, self.attributes(layer, name, shown))

    def outline(self, name: str, points: list[Point], z: float = 0) -> None: self.add(ring(points, z), "Areas::Rooms", name)

    def walls(self, x: float, y: float, w: float, d: float, z: float = 0, sides: str = "SENW", of: Callable[..., Any] = upright) -> None:
        for side in sides: self.add(of(wall(side, x, y, w, d), z, z + HIGH), "A-Wall")

    def room(self, name: str, x: float, y: float, w: float, d: float, z: float = 0, **walls: Any) -> None:
        """A room of w by d inside its walls, with its outline along their inner faces."""
        self.walls(x, y, w, d, z, **walls); self.outline(name, rectangle(x, y, w, d), z)

    def openings(self, x: float = 0, y: float = 0) -> None:
        """A door leaf and a pane of glass where wall_with_openings leaves room for them, in a wall 3000 long."""
        self.add(upright(rectangle(x + 400, y - 100, 900, 50), 0, 2100), "A-Door"); self.add(upright(rectangle(x + 1600, y - 85, 1000, 20), 900, 2200), "A-Glass")

    def block(self, name: str, parts: list[tuple[Any, str, str]], where: r3.Transform, layer: str, called: str) -> None:
        ids = []
        for g, on, says in parts:
            a = self.attributes(on, says); a.Mode = r3.ObjectMode.InstanceDefinitionObject; ids.append(self.file.Objects.Add(g, a))
        idef = _block_definition(name, ids); self.file.InstanceDefinitions.AddInstanceDefinition(idef)
        self.file.Objects.AddInstanceObject(r3.InstanceReference(idef.Id, where), self.attributes(layer, called))

    def without(self, such: Callable[[Any], bool]) -> "Model":
        self.file.Objects.Delete(next(o.Attributes.Id for o in self.file.Objects if such(o.Attributes)))
        return self

    def save(self, path: Path) -> Path:
        assert self.file.Write(str(path), 8), path
        return path


def courtyard() -> Model:
    """Three homes in two buildings.

    North 101, level 1: Bedroom 1 of 3000 x 4000 with a door, a window and a wardrobe of 600 x 2000, and Bedroom 2 of 2800 x 3500.
    North 201, level 2: a bedroom of 3600 x 4200. Its doorway and its window are holes in the wall with nothing in them.
    South 101, level 1: a block turned by 30 degrees, with a bedroom of 3000 x 3600 and a playroom of 2500 x 3000.
    """
    m = Model()
    m.walls(0, 0, 3000, 4000, sides="ENW"); m.add(wall_with_openings(0, 0, 3000, 0), "A-Wall"); m.openings(); m.outline("North 101 - Bedroom 1", rectangle(0, 0, 3000, 4000))
    m.add(upright(rectangle(0, 2000, 600, 2000), 0, 2400), "A-Casework")
    m.add(upright(rectangle(1500, 0, 100, 4000), 0, HIGH), "A-Wall", shown=False)  # a wall that was moved away: Rhino keeps it, hidden
    m.add(upright(rectangle(0, 1500, 3000, 100), 0, HIGH), "Old"); m.layer("Old", on=False)
    m.walls(4000, 0, 2800, 3500, of=mesh); m.outline("North 101 - Bedroom 2", rectangle(4000 - 75, -75, 2950, 3650))  # drawn along the middle of its walls
    m.room("North 101 - Living", 8000, 0, 5000, 4000)
    m.walls(0, 0, 3600, 4200, 3200, sides="ENW", of=polysurface); m.add(wall_with_openings(0, 0, 3600, 3200), "A-Wall"); m.outline("North 201 - Bedroom", rectangle(0, 0, 3600, 4200), 3200)
    m.room("North 201 - Living", 8000, 0, 5000, 4000, 3200)
    m.room("North Bins", 14000, 0, 2500, 4000)
    m.outline("North Stair", rectangle(17000, 0, 2500, 5000))

    rooms = {"Bedroom": (0, 0, 3000, 3600), "Playroom": (4000, 0, 2500, 3000)}
    parts = [(upright(wall(side, *at), 0, HIGH), "A-Wall", "") for at in rooms.values() for side in "SENW"] + [(ring(rectangle(*at), 0), "Areas::Rooms", name) for name, at in rooms.items()]
    turn = r3.Transform.Rotation(math.radians(30), r3.Vector3d(0, 0, 1), r3.Point3d(0, 0, 0))
    m.block("Home type C", parts, r3.Transform.Multiply(r3.Transform.Translation(r3.Vector3d(30000, 5000, 0)), turn), "Homes", "South 101")
    m.room("South Bins", 40000, 0, 2000, 3000)

    m.add(upright(rectangle(-WALL, -WALL, 20000, 6000), 6300, 6500), "A-Roof")
    m.add(upright(rectangle(25000, -5000, 400, 400), -300, 12000), "Site::Trees")
    return m


def two_rooms(unit: str = "Millimeters", in_mm: float = 1.0, **first: Any) -> Model:
    """The smallest model with everything the example's settings name: a home with a bedroom of 3000 x 4000 and a playroom of 2500 x 3000 with a wardrobe."""
    m = Model(unit, in_mm)
    m.room("North 101 - Bedroom", 0, 0, 3000, 4000, **first); m.room("North 101 - Playroom", 5000, 0, 2500, 3000); m.openings(5000)
    m.add(upright(rectangle(5000, 2500, 600, 500), 0, 2400), "A-Casework"); m.layer("A-Roof"); m.layer("Site")
    return m


# ---------- reading it ----------
def as_it_is(settings: dict[str, Any]) -> None: """The example's settings, unchanged."""


@contextlib.contextmanager
def opened(model: Model, change: Change = as_it_is) -> Iterator[Path]:
    """The model as Option_1.3dm in a folder of its own, next to the example's settings with something changed in them."""
    with tempfile.TemporaryDirectory(prefix="fo_other_") as tmp:
        doc = json.loads(EXAMPLE.read_text()); change(doc)
        (path := Path(tmp).resolve() / "settings.json").write_text(json.dumps(doc)); model.save(path.with_name("Option_1.3dm"))
        kept, reader.SETTINGS = reader.SETTINGS, read_settings(path)
        try: yield path
        finally: reader.SETTINGS = kept


def read(model: Model, change: Change = as_it_is) -> dict[str, Any]:
    with opened(model, change): return reader.extract_one_version(reader.sources_of(reader.SETTINGS.saves()[0]["v1"]))


def refused(model: Model, change: Change = as_it_is) -> str:
    try: read(model, change)
    except reader.Unreadable as err: return str(err)
    raise AssertionError("it was read")


def room(data: dict[str, Any], name: str) -> dict[str, Any]: return next(r for r in data["rooms"] if r["id"] == name)


def remarks(data: dict[str, Any]) -> list[str]:
    """What the app says about the reading, but for what the height goes up to: it says that every time."""
    return [note for note in data.get("notes", []) if not note.startswith("The height was measured up to ")]


def near(got: float | None, wanted: float, by: float = 0.051) -> None: assert got is not None and abs(got - wanted) <= by, (got, wanted)


def verdict(data: dict[str, Any], who: str, metric: str, op: str, value: Any) -> dict[str, Any]: return run_check({"applies_to": who, "metric": metric, "op": op, "value": value}, data, "r")


def not_measured(data: dict[str, Any], who: str, *metrics: str) -> None:
    """These have no value, and no rule about them can come out as met: not even one that every number would meet."""
    for metric in metrics:
        yes_no = metric in ("queen_fits", "two_singles_fits", "all_units_continuous_egress_to_row")
        outs = [verdict(data, who, metric, op, limit) for op, limit in ([("==", True), ("==", False)] if yes_no else [(">=", 0.001), ("<=", 1e9)])]
        assert all("error" in out for out in outs) and any("is missing in v1" in out["error"] for out in outs), (metric, outs)


# ---------- the whole model, against numbers worked out by hand ----------
def check_numbers(data: dict[str, Any]) -> None:
    assert (data["homes_total"], data["homes_measured"], data["unmeasured_homes"]) == (3, 3, []), data["unmeasured_homes"]
    assert [r["id"] for r in data["rooms"]] == ["North 101:Bedroom 1", "North 101:Bedroom 2", "North 201:Bedroom", "South 101:Bedroom", "South 101:Playroom"], [r["id"] for r in data["rooms"]]
    for name, w, d in (("North 101:Bedroom 1", 3.0, 4.0), ("North 101:Bedroom 2", 2.8, 3.5), ("North 201:Bedroom", 3.6, 4.2), ("South 101:Bedroom", 3.0, 3.6), ("South 101:Playroom", 2.5, 3.0)):
        r = room(data, name)
        near(r["clear_sf"], w * d * SF); near(r["min_clear_side_ft"], w * 1000 * FT, 0.002); near(r["max_clear_side_ft"], d * 1000 * FT, 0.002)
        near(r["free_sf"], (w * d - (0.6 * 2.0 if name == "North 101:Bedroom 1" else 0)) * SF)
        assert (r["queen_fits"], r["nominal_sf"]) == (True, None), r
    assert [(r["building"], r["level"], r["kind"], r["type"]) for r in data["rooms"]] == [("North", 1, "2B", "bedroom")] * 2 + [("North", 2, "1B", "bedroom"), ("South", 1, "1B", "bedroom"), ("South", 1, "1B", "playroom")]
    b = data["building"]
    assert (b["total_units"], b["unit_type_count"], b["total_measured_bedrooms"]) == (3, 2, 4), b
    near(b["max_height_ft"], (6500 + 300) * FT, 0.0006); near(b["min_trash_sf"], 2.0 * 3.0 * SF)  # up to the roof, not the tree; and the smaller one, in South
    said = {"total_units", "unit_type_count", "total_measured_bedrooms", "max_height_ft", "min_trash_sf"}
    assert {k: v for k, v in b.items() if k not in said and v is not None} == {}, b  # what neither the model nor its settings say is missing, and not a zero
    assert data["notes"] == [UP_TO_THE_ROOF], data["notes"]


def test_every_size_is_the_one_worked_out_by_hand() -> None: check_numbers(read(courtyard()))


def test_the_layer_of_the_outlines_may_be_off() -> None:
    m = courtyard(); m.layer("Areas", on=False)
    check_numbers(read(m))


def test_rules_on_it_come_out_as_by_hand() -> None:
    data = read(courtyard())
    small = verdict(data, "bedroom", "clear_sf", ">=", 11 * SF)  # they have 12.0, 9.8, 15.12 and 10.8 square meters
    assert [f["id"] for f in small["findings"]] == ["North 101:Bedroom 2", "South 101:Bedroom"] and small["measured_count"] == 4, small
    for metric, op, limit, met in (("min_trash_sf", ">=", 64, True), ("min_trash_sf", ">=", 65, False), ("max_height_ft", "<=", 22.4, True), ("max_height_ft", "<=", 22.3, False), ("total_units", ">=", 3, True), ("total_units", ">=", 4, False)):
        out = verdict(data, "building", metric, op, limit)
        assert "error" not in out and (out["fail_count"] == 0) is met, (metric, limit, out)


def test_the_unit_of_the_model_makes_no_difference() -> None:
    for unit, in_mm in (("Centimeters", 10), ("Meters", 1000), ("Inches", 25.4), ("Feet", 304.8)):
        def in_that_unit(s: dict[str, Any]) -> None: s["floors"]["2"] /= in_mm; s["height"]["ground"] /= in_mm
        data = read(two_rooms(unit, in_mm), in_that_unit); bedroom, playroom = room(data, "North 101:Bedroom"), room(data, "North 101:Playroom")
        near(bedroom["clear_sf"], 12.0 * SF); near(bedroom["min_clear_side_ft"], 3000 * FT, 0.002); near(playroom["free_sf"], (2.5 * 3.0 - 0.6 * 0.5) * SF); near(data["building"]["max_height_ft"], (HIGH + 300) * FT, 0.0006)
        assert not remarks(data), (unit, data["notes"])


def test_walls_count_whatever_they_are_made_of() -> None:
    for of in (upright, polysurface, mesh):
        data = read(two_rooms(of=of)); near(room(data, "North 101:Bedroom")["clear_sf"], 12.0 * SF)
        assert not remarks(data), (of.__name__, data["notes"])


def test_a_bent_wall_is_measured_by_the_mesh_that_was_saved_with_it() -> None:
    """A round room with a radius of 2000 inside. Without its mesh the file doesn't say where the wall is, and that is no reason to guess."""
    for meshed in (True, False):
        with tempfile.TemporaryDirectory(prefix="fo_bent_") as tmp:
            # rhino3dm can put a mesh on a face, but breaks down when Python lets go of it: that has to happen in a process of its own
            code = f"import sys; sys.path.insert(0, {str(SLICE_B / 'evals')!r}); import test_other_model as t; t.save_round_room(t.Path({tmp!r}) / 'round.3dm', {meshed})"
            run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True); assert run.returncode == 0, (run.returncode, run.stderr[-600:])
            m = Model(); m.file = r3.File3dm.Read(str(Path(tmp) / "round.3dm")); data = read(m, lambda s: s.pop("doors_and_windows") and s.pop("built_in"))
        assert (room(data, "North 101:Bedroom")["min_clear_side_ft"], room(data, "North 101:Bedroom")["max_clear_side_ft"]) == (None, None), data  # a circle has no sides
        if meshed: near(room(data, "North 101:Bedroom")["clear_sf"], math.pi * 2.0 ** 2 * SF, 0.6)
        else: assert "stands there and can't be measured" in data["notes"][0], data; not_measured(data, "bedroom", "clear_sf")


def save_round_room(path: Path, meshed: bool) -> None:
    m, steps = Model(), 90
    circle = [(2000 * math.cos(2 * math.pi * i / steps), 2000 * math.sin(2 * math.pi * i / steps)) for i in range(steps)]
    pipe = r3.Brep.CreateFromCylinder(r3.Cylinder(r3.Circle(2000.0), float(HIGH)), True, True)
    if meshed:
        around = r3.Mesh()
        for z in (0, HIGH):
            for x, y in circle: around.Vertices.Add(x, y, z)
        for i in range(steps): around.Faces.AddFace(i, (i + 1) % steps, steps + (i + 1) % steps, steps + i)
        for i in range(len(pipe.Faces)):
            if not pipe.Faces[i].IsPlanar(0.001): pipe.Faces[i].SetMesh(around, r3.MeshType.Render)
    m.add(pipe, "A-Wall"); m.outline("North 101 - Bedroom", circle); m.save(path); os._exit(0)


def test_a_wardrobe_can_be_in_the_way_of_a_bed() -> None:
    """A queen bed is 5 ft wide and needs 2 ft beside it. The bedroom is 2600 wide, and 2000, or 6.56 ft, in front of the wardrobe."""
    m = two_rooms(); m.room("North 102 - Bedroom", 10000, 0, 2600, 3000); m.add(upright(rectangle(10000, 0, 600, 3000), 0, 2400), "A-Casework")
    bedroom = room(read(m), "North 102:Bedroom")
    near(bedroom["clear_sf"], 2.6 * 3.0 * SF); near(bedroom["free_sf"], 2.0 * 3.0 * SF); assert bedroom["queen_fits"] is False, bedroom


def test_a_wardrobe_may_be_drawn_as_boards() -> None:
    """The same wardrobe from boards of 20. With its doors shut it takes what a solid one takes, and with its front left open nobody can tell."""
    def boards(*front: list[Point]) -> dict[str, Any]:
        m = two_rooms(); m.room("North 102 - Bedroom", 10000, 0, 2600, 3000)
        for board in (rectangle(10000, 0, 20, 3000), rectangle(10020, 0, 560, 20), rectangle(10020, 2980, 560, 20), *front): m.add(upright(board, 0, 2400), "A-Casework")
        return read(m)
    shut = room(boards(rectangle(10583, 3, 17, 1495), rectangle(10583, 1502, 17, 1495)), "North 102:Bedroom")  # with gaps of 3 and 4 round the doors
    near(shut["free_sf"], 2.0 * 3.0 * SF); assert shut["queen_fits"] is False, shut
    data = boards(); left_open = room(data, "North 102:Bedroom"); near(left_open["clear_sf"], 2.6 * 3.0 * SF)
    assert (left_open["free_sf"], left_open["queen_fits"], left_open["two_singles_fits"]) == (None, None, None), left_open
    assert remarks(data) == ["The free floor area of North 102 - Bedroom was not measured: a board stands there with nothing closed behind it, as in a wardrobe that is open in front. Draw a closed box round the furniture, on the same layer."], data["notes"]
    m = two_rooms(); m.room("North 102 - Bedroom", 10000, 0, 2600, 3000); m.add(upright(rectangle(10580, 0, 20, 3000), 0, 2400), "A-Casework")
    near(room(read(m), "North 102:Bedroom")["free_sf"], 2.0 * 3.0 * SF)  # only the doors, from wall to wall
    m = two_rooms(); m.room("North 102 - Bedroom", 10000, 0, 2600, 3000)  # a skirting board all round takes no floor inside it
    for board in (rectangle(10000, 0, 2600, 15), rectangle(10000, 2985, 2600, 15), rectangle(10000, 15, 15, 2970), rectangle(12585, 15, 15, 2970)): m.add(upright(board, 0, 100), "A-Casework")
    near(room(read(m), "North 102:Bedroom")["free_sf"], 2.57 * 2.97 * SF)
    m = two_rooms(); m.room("North 102 - Bedroom", 10000, 0, 2600, 3000); m.add(upright(rectangle(10000, 0, 2600, 2000), 0, 100), "A-Casework"); data = read(m)
    assert room(data, "North 102:Bedroom")["free_sf"] is None and "takes up or cuts off more than half of the room" in remarks(data)[0], data["notes"]  # a raised floor, and no furniture


def test_what_is_only_lines_is_not_taken_for_nothing() -> None:
    """A wardrobe or a wall that is drawn as a curve takes floor, and the app can't tell how much."""
    def drawn(points: list[Point], layer: str, *more: Any) -> dict[str, Any]:
        m = two_rooms(); m.room("North 102 - Bedroom", 10000, 0, 3000, 4000); m.add(ring(points, 0), layer, "drawn")
        for solid in more: m.add(solid, layer)
        return read(m)
    data = drawn(rectangle(10000, 0, 1700, 4000), "A-Casework"); bedroom = room(data, "North 102:Bedroom"); near(bedroom["clear_sf"], 12.0 * SF)
    assert (bedroom["free_sf"], bedroom["queen_fits"]) == (None, None), bedroom
    assert remarks(data) == ['The free floor area of North 102 - Bedroom was not measured: "drawn" on the layer "A-Casework" is only a line there. Make it solid, or put it on another layer.'], data["notes"]
    data = drawn(rectangle(10000, 0, 1200, 4000), "A-Casework", upright(rectangle(10000, 0, 1200, 4000), 0, 2400)); near(room(data, "North 102:Bedroom")["free_sf"], 1.8 * 4.0 * SF)  # the plan of what is solid as well
    data = drawn(rectangle(10000, 2000, 3000, 150), "A-Wall"); assert room(data, "North 102:Bedroom")["clear_sf"] is None and '"drawn" on the layer "A-Wall" is only a line there' in remarks(data)[0], data["notes"]
    near(room(drawn(rectangle(9850, -WALL, 3300, 4300), "A-Wall"), "North 102:Bedroom")["clear_sf"], 12.0 * SF)  # round the outside of its walls
    m = two_rooms(); casework = next(l.Index for l in m.file.Layers if l.FullPath == "A-Casework"); m = m.without(lambda a: a.LayerIndex == casework); m.add(ring(rectangle(0, 0, 600, 500), 0), "A-Casework"); data = read(m)
    assert room(data, "North 101:Bedroom")["free_sf"] is None and 'the model has only lines for "built_in"' in remarks(data)[0], data["notes"]


def test_p3s_shared_rooms_stay_in_their_buildings() -> None:
    """P3 says "D *" for Building D, and then "*" for A1: the order counts."""
    code = "from extract.extract_versions import building_of; print([building_of(r) for r in ('D TRASH', 'TRASH', 'D LAUNDRY', 'MAIL')])"
    told = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parent.parent, env={k: v for k, v in os.environ.items() if not k.startswith("FIRST_OCCUPANT_")}, capture_output=True, text=True)
    assert told.stdout.strip() == "['D', 'A1', 'D', 'A1']", told


def test_a_building_whose_name_begins_with_another_ones() -> None:
    def two(s: dict[str, Any]) -> None: s.update(buildings=["North", "North East"]); s["shared_rooms"]["in_building"] = {"North": ["North *"], "North East": ["North East *"]}
    m = two_rooms(); m.room("North East 101 - Bedroom", 10000, 0, 2000, 4000); m.room("North Bins", 20000, 0, 3000, 3000); m.room("North East Bins", 25000, 0, 2000, 2000); data = read(m, two)
    assert [(r["id"], r["building"]) for r in data["rooms"] if r["type"] == "bedroom"] == [("North 101:Bedroom", "North"), ("North East 101:Bedroom", "North East")], data["rooms"]
    near(data["building"]["min_trash_sf"], 2.0 * 2.0 * SF)


def test_an_open_door_is_not_in_the_way() -> None:
    for x in (400, 60):  # a leaf that stands square to its wall, and one near the corner
        m = two_rooms(); m.add(upright(rectangle(x, -20, 40, 900), 0, 2100), "A-Door"); bedroom = room(read(m), "North 101:Bedroom")
        near(bedroom["clear_sf"], 12.0 * SF); near(bedroom["min_clear_side_ft"], 3000 * FT, 0.002); near(bedroom["max_clear_side_ft"], 4000 * FT, 0.002)
    m = two_rooms(); m.add(upright(rectangle(0, 3360, 3000, 40), 0, 2100), "A-Door"); near(room(read(m), "North 101:Bedroom")["clear_sf"], 3.0 * 3.36 * SF)  # the closed doors of a closet as wide as the room


def test_an_outline_may_be_larger_than_its_room_and_never_smaller() -> None:
    def drawn(inside: float) -> dict[str, Any]:
        m = two_rooms(); m.walls(10000, 0, 3000, 4000); m.outline("North 102 - Bedroom", rectangle(10000 + inside, inside, 3000 - 2 * inside, 4000 - 2 * inside))
        return read(m)
    near(room(drawn(-WALL), "North 102:Bedroom")["clear_sf"], 12.0 * SF); near(room(drawn(20), "North 102:Bedroom")["clear_sf"], 2.96 * 3.96 * SF)  # round the outside of its walls, and along the plaster on them
    data = drawn(150); assert room(data, "North 102:Bedroom")["clear_sf"] is None and "It may be larger than the room, never smaller" in remarks(data)[0], data["notes"]
    m = two_rooms(sides="SNW"); m.add(upright(rectangle(3100, -WALL, 20, 4000 + 2 * WALL), 0, HIGH), "A-Glass")  # glass from the floor up, 100 behind the line of the wall
    near(room(read(m), "North 101:Bedroom")["clear_sf"], 12.0 * SF)


def test_a_room_with_a_corner_missing_has_no_two_sides() -> None:
    m, corners = Model(), [(0, 0), (4000, 0), (4000, 2500), (2500, 2500), (2500, 4000), (0, 4000)]
    for a, b in zip(corners, corners[1:] + corners[:1]): m.add(upright(rectangle(min(a[0], b[0]) - 50, min(a[1], b[1]) - 50, abs(a[0] - b[0]) + 100, abs(a[1] - b[1]) + 100), 0, HIGH), "A-Wall")
    m.outline("North 101 - Bedroom", corners); m.layer("Site"); data = read(m, lambda s: s.pop("doors_and_windows") and s.pop("built_in"))
    near(room(data, "North 101:Bedroom")["clear_sf"], (3.9 * 3.9 - 1.5 * 1.5) * SF)  # half of every wall stands inside the outline
    not_measured(data, "bedroom", "min_clear_side_ft", "max_clear_side_ft"); assert remarks(data) == ["The width of North 101 - Bedroom was not measured: it is no rectangle, give or take a foot."], data["notes"]


# ---------- what is missing is not measured, and never a pass ----------
def test_a_number_nobody_gave_never_passes() -> None:
    data = read(courtyard()); missing = [m for m in BUILDING_METRICS if data["building"].get(m) is None]
    assert {"max_elevators_per_building", "min_egress_routes_per_building", "homes_with_continuous_egress_to_row", "all_units_continuous_egress_to_row", "bcc_units", "education_sf", "amenity_count", "min_mail_sf", "bike_room_sf", "open_space_pct"} <= {*missing}, missing
    not_measured(data, "building", *missing); not_measured(data, "bedroom", "nominal_sf")  # an outline says nothing about the middle of the walls


def test_no_walls_no_sizes() -> None:
    all_of_it = ("clear_sf", "free_sf", "min_clear_side_ft", "max_clear_side_ft", "queen_fits", "two_singles_fits")
    for change, why in (
        (lambda s: s.pop("walls"), 'the settings don\'t say what the "walls" are'),
        (lambda s: s["walls"].update(layers=["Walls"]), 'the model has no layer "Walls", which the settings give for "walls"'),
        (lambda s: s["doors_and_windows"].update(layers=["A-Door", "A-Window"]), 'the model has no layer "A-Window", which the settings give for "doors_and_windows"'),
        (lambda s: s["walls"].update(layers=["A-Roof"]), 'the model shows nothing that the settings give for "walls"'),
    ):
        data = read(two_rooms(), change); not_measured(data, "bedroom", *all_of_it); not_measured(data, "playroom", *all_of_it)
        assert data["notes"][0] == f"No room was measured, because {why}.", data["notes"]
    m = two_rooms(); m.layer("A-Wall", on=False); data = read(m)  # switched off for a picture, and saved like that
    assert 'the model shows nothing that the settings give for "walls"' in data["notes"][0], data["notes"]; not_measured(data, "bedroom", *all_of_it)


def test_a_room_without_its_walls_is_counted_and_the_others_are_measured() -> None:
    m = two_rooms(sides="SEN"); m.room("North 102 - Bedroom", 10000, 0, 3000, 4500); data = read(m)
    assert room(data, "North 101:Bedroom")["clear_sf"] is None and data["notes"][0].startswith("North 101 - Bedroom was not measured: too little of the outline has a wall beside it."), data["notes"]
    with ScriptedAI([check(clear(100))]) as ai: said = answer_in_words(ai.review("Every bedroom must have at least 100 square feet of clear floor area.", data), data)
    assert said["tone"] != "pass" and "could not be measured" in json.dumps(said), said
    half = two_rooms(sides="SEN"); half.add(upright(rectangle(-WALL, 0, WALL, 2000), 0, HIGH), "A-Wall")  # a passage without a door: 12 of the 14 meters have a wall
    near(room(read(half), "North 101:Bedroom")["clear_sf"], 12.0 * SF)
    band = two_rooms(sides="SNW")  # a window along the whole east side, with no glass in it: there is a wall under it and over it
    for bottom, top in ((0, 900), (2200, HIGH)): band.add(upright(wall("E", 0, 0, 3000, 4000), bottom, top), "A-Wall")
    near(room(read(band), "North 101:Bedroom")["clear_sf"], 12.0 * SF)


def test_beds_need_the_fixed_furniture() -> None:
    named = ['No free floor area was measured, and not whether a bed fits, because the model has no layer "Casework", which the settings give for "built_in".']
    for change, notes in ((lambda s: s.pop("built_in"), []), (lambda s: s["built_in"].update(layers=["Casework"]), named)):
        data = read(two_rooms(), change); near(room(data, "North 101:Bedroom")["clear_sf"], 12.0 * SF)
        not_measured(data, "bedroom", "free_sf", "queen_fits", "two_singles_fits"); assert remarks(data) == notes, data["notes"]


def test_every_building_needs_its_own_bin_store() -> None:
    data = read(courtyard().without(lambda a: a.Name == "South Bins")); not_measured(data, "building", "min_trash_sf")  # South does not borrow the one in North
    m = courtyard(); m.room("South Bins 2", 43000, 0, 2000, 2000)  # two small ones do not make a big one
    near(read(m)["building"]["min_trash_sf"], 2.0 * 2.0 * SF)
    m = courtyard(); m.room("North Bikes", 43000, 0, 3000, 2000); near(read(m)["building"]["bike_room_sf"], 3.0 * 2.0 * SF)
    m.room("South Bikes", 47000, 0, 3000, 2000); data = read(m); not_measured(data, "building", "bike_room_sf")  # there is one number for the bike room, and this has two
    assert remarks(data) == ["North Bikes, South Bikes were not measured: the app has one number for the bike room, and there is more than one."], data["notes"]


def test_the_height_needs_everything_that_is_higher_to_be_shown() -> None:
    m = two_rooms(); m.add(upright(rectangle(0, 0, 3000, 3000), 3000, 7000), "A-Roof", "penthouse", shown=False)
    data = read(m); not_measured(data, "building", "max_height_ft"); assert '"penthouse" on the layer "A-Roof"' in data["notes"][0], data["notes"]
    near(read(m, lambda s: s["height"]["leave_out"].append("A-Roof"))["building"]["max_height_ft"], (HIGH + 300) * FT, 0.0006)
    not_measured(read(two_rooms(), lambda s: s.pop("height")), "building", "max_height_ft")


def test_the_height_is_that_of_something_solid_and_the_app_says_of_what() -> None:
    high, m = (HIGH + 300) * FT, two_rooms(); m.add(r3.TextDot("Section A", r3.Point3d(0, 0, 20000)), "A-Roof"); m.add(r3.Point(r3.Point3d(0, 0, 20000)), "A-Roof")
    data = read(m); near(data["building"]["max_height_ft"], high, 0.0006); assert data["notes"] == ['The height was measured up to something without a name on the layer "A-Wall".'], data["notes"]
    m.add(r3.LineCurve(r3.Point3d(0, 0, 0), r3.Point3d(0, 0, 20000)), "A-Roof", "ridge"); data = read(m); not_measured(data, "building", "max_height_ft")  # a roof that is only lines so far, or a line to measure by
    assert data["notes"] == ['The height was not measured, because a line is higher than everything solid: "ridge" on the layer "A-Roof". Hide it, delete it, or name its layer in "leave_out".'], data["notes"]
    m = two_rooms(); m.block("Tree", [(upright(rectangle(50000, 0, 400, 400), 0, 12000), "Leaves", "")], r3.Transform.Identity(), "Landscape::Trees", "")
    data = read(m); near(data["building"]["max_height_ft"], (12000 + 300) * FT, 0.0006); assert data["notes"] == ['The height was measured up to something without a name on the layer "Leaves", in a block on the layer "Landscape::Trees".'], data["notes"]
    data = read(m, lambda s: s["height"].update(leave_out=["Trees"])); not_measured(data, "building", "max_height_ft")
    assert data["notes"] == ['The height was not measured, because the model has no layer "Trees" (there is one called "Landscape::Trees"), which the settings give for "leave_out".'], data["notes"]
    near(read(m, lambda s: s["height"].update(leave_out=["Landscape"]))["building"]["max_height_ft"], high, 0.0006)


def test_a_roof_is_as_high_as_its_ridge() -> None:
    """The box rhino3dm puts round a slanted or bent thing can be higher than the thing itself. A ridge at 4800 above walls of 2800."""
    def profile(start: int, top: float) -> r3.PolylineCurve:
        corners, line = [(-150, HIGH), (4000, HIGH), (1900, top)], r3.Polyline(4)
        for x, z in (corners[start:] + corners[:start] + [corners[start]]): line.Add(x, -150, z)
        return line.ToPolylineCurve()
    boxes = []
    for start in range(3):
        for made in (lambda e: e, lambda e: e.ToBrep(True)):
            gable = made(r3.Extrusion.Create(profile(start, 4800), 4000, True)); boxes.append(gable.GetBoundingBox().Max.Z)
            m = two_rooms(); m.add(gable, "A-Roof"); data = read(m)
            near(data["building"]["max_height_ft"], (4800 + 300) * FT, 0.0006); assert data["notes"] == [UP_TO_THE_ROOF], data["notes"]
            m.add(r3.Extrusion.Create(profile(start, 4790), 4000, True), "A-Roof", "old roof", shown=False); near(read(m)["building"]["max_height_ft"], (4800 + 300) * FT, 0.0006)  # its box may be higher, and it is not
    assert max(boxes) > 4850, boxes  # or this test shows nothing
    arc = lambda y: r3.Arc(r3.Point3d(-150, y, HIGH), r3.Point3d(1925, y, 3600), r3.Point3d(4000, y, HIGH)).ToNurbsCurve()
    vault = r3.NurbsSurface.CreateRuledSurface(arc(-150), arc(4150)); m = two_rooms(); m.add(r3.Brep.CreateFromSurface(vault), "A-Roof", "vault"); data = read(m)
    assert vault.GetBoundingBox().Max.Z > 3650; not_measured(data, "building", "max_height_ft")  # bent, and saved without its mesh
    assert data["notes"][-1].startswith('The height was not measured, because "vault" on the layer "A-Roof" may be the highest, and its top can\'t be told. If it is a SubD'), data["notes"]


def test_a_section_plane_is_no_wall_and_no_roof() -> None:
    """Rhino puts it on the layer that is in use, and it stands higher than the building. rhino3dm can read one, but not make one."""
    class SectionPlane(r3.PlaneSurface): ObjectType = r3.ObjectType.ClipPlane
    upwards = r3.Plane(r3.Point3d(5, -10, -10), r3.Vector3d(0, 1, 0), r3.Vector3d(0, 0, 1)); plane = reader.Thing(SectionPlane(upwards, r3.Interval(0, 90), r3.Interval(0, 90)), (), ("",), ("A-Wall",), True, True)
    assert (round(plane.box.Min.X), round(plane.box.Max.X), round(plane.box.Max.Z)) == (5, 5, 80), plane.box.Max  # through the bedroom, in feet
    kept, reader.things_in = reader.things_in, lambda *a: [*kept(*a), plane]
    try: data = read(two_rooms())
    finally: reader.things_in = kept
    near(room(data, "North 101:Bedroom")["clear_sf"], 12.0 * SF); near(data["building"]["max_height_ft"], (HIGH + 300) * FT, 0.0006); assert not remarks(data), data["notes"]


# ---------- a drawing that can't be told apart stops the reading: a room left out in silence would pass every rule ----------
def test_what_is_unclear_is_named() -> None:
    def odd(name: str, points: list[Point] = rectangle(20000, 0, 3000, 4000), z: float = 0, curve: Any = None) -> Model:
        m = two_rooms(); m.add(curve or ring(points, z), "Areas::Rooms", name)
        return m

    gap = r3.PolylineCurve(r3.Point3dList([r3.Point3d(x, y, 0) for x, y in rectangle(20000, 0, 3000, 4000)]))
    for model, why in (
        (odd(""), "the outline at 20000, 0 has no name"),
        (odd("North 102 - Study"), '"North 102 - Study" is not named like any room in the settings'),
        (odd("West 102 - Bedroom"), '"West 102 - Bedroom" is not named like any room in the settings'),
        (odd("North 101 - bedroom"), 'there are two outlines called "North 101 - bedroom"'),
        (odd("North 102 - Bedroom", z=1500), '"North 102 - Bedroom" is on none of the floors: it is drawn at a height of 1500'),
        (odd("North 102 - Bedroom", curve=gap), '"North 102 - Bedroom" is not a closed, flat curve'),
        (odd("North 102 - Bedroom", [(20000, 0), (23000, 4000), (23000, 0), (20000, 4000)]), '"North 102 - Bedroom" crosses itself'),
        (odd("Bins"), '"Bins" doesn\'t say which building it is in'),
        (odd("North 201 - Bedroom", rectangle(0, 0, 3000, 4000)), '"North 201 - Bedroom" and "North 101 - Bedroom" are drawn on the same place, on level 1'),  # copied for the floor above, and not moved up
        (odd("North 102 - Bedroom", rectangle(20000, 0, 1000, 2000)), '"North 102 - Bedroom" would measure 22 sf. Either the unit of the model is another one, or this is no bedroom and its name fits "bedrooms" by mistake'),
    ): assert refused(model) == why, refused(model)
    m = Model(); m.room("North 102 Main Bedroom", 0, 0, 3000, 4000)
    twice = refused(m, lambda s: s["rooms"].update(named="{building} {home} {room}", bedrooms=["Bedroom", "Main Bedroom"]))
    assert twice == '"North 102 Main Bedroom" can be read in two ways, as home "102" or as home "102 Main"', twice
    for named, guest, other in (("{building} {home} {room}", "North 102 Guest Bedroom", "102 Guest"), ("{building} {home} - {room}", "North 102 - Guest - Bedroom", "102 - Guest")):  # the name of home 102 begins the other one
        m = Model(); m.room(named.format(building="North", home="102", room="Bedroom"), 0, 0, 3000, 4000); m.room(guest, 5000, 0, 3000, 4000)
        assert refused(m, lambda s: s["rooms"].update(named=named)) == f'"{guest}" can be read in two ways, as home "102" or as home "{other}"', refused(m, lambda s: s["rooms"].update(named=named))
    assert refused(two_rooms(), lambda s: s["rooms"].update(outlines=["Rooms"])) == 'it has no layer "Rooms" (there is one called "Areas::Rooms"), where the settings look for the outlines of the rooms'
    m = two_rooms(); m.block("Kitchen", [(upright(rectangle(0, 0, 600, 600), 0, 900), "A-Casework", "")], r3.Transform.Identity(), "A-Casework", "")
    assert refused(m.without(lambda a: a.IsInstanceDefinitionObject)).startswith('the block "Kitchen" is empty in this file, as one that is linked to another file is.')


def test_a_space_too_many_makes_no_second_home() -> None:
    m = two_rooms(); m.room(" North  101 -  Bedroom\u00a02 ", 10000, 0, 3000, 4000); data = read(m)
    assert (data["homes_total"], [(r["id"], r["kind"]) for r in data["rooms"]]) == (1, [("North 101:Bedroom", "2B"), ("North 101:Bedroom 2", "2B"), ("North 101:Playroom", "2B")]), data["rooms"]


def test_a_laundry_in_a_home_is_not_the_shared_one() -> None:
    """2.0 x 2.0 m in a home, and 3.0 x 4.0 and 2.0 x 3.0 m for the two buildings."""
    def with_laundries(in_home: str) -> Model:
        m = courtyard(); m.room("North Laundry", 50000, 0, 3000, 4000); m.room("South Laundry", 55000, 0, 2000, 3000); m.room(in_home, 60000, 0, 2000, 2000)
        return m
    data = read(with_laundries("North 101 - Laundry")); near(data["building"]["min_laundry_sf"], 2.0 * 3.0 * SF); assert data["homes_total"] == 3, data
    for name, change in (("North 101 - Laundry", lambda s: s["rooms"]["other"].remove("Laundry")), ("North 101 Laundry", as_it_is), ("north 101 \u2013 laundry", as_it_is)):
        why = refused(with_laundries(name), change); assert why.startswith(f'"{name}" can be a shared room or a room of home "North 101". '), why
    def turned(s: dict[str, Any]) -> None: s["rooms"].update(named="{room} in {building} {home}"); s["shared_rooms"]["in_building"] = {"North": ["*North*"]}
    m = Model(); m.room("Bedroom in North 101", 0, 0, 3000, 4000); m.room("Laundry, North 101", 5000, 0, 2000, 2000)
    assert refused(m, turned).startswith('"Laundry, North 101" can be a shared room or a room of home "North 101". '), refused(m, turned)
    m = courtyard(); m.room("North Laundry 101", 50000, 0, 3000, 4000); m.room("South Laundry", 55000, 0, 2000, 3000); near(read(m)["building"]["min_laundry_sf"], 2.0 * 3.0 * SF)  # it only has the same number


def test_a_hidden_outline_is_named() -> None:
    m = two_rooms(); m.add(ring(rectangle(20000, 0, 3000, 4000), 0), "Areas::Rooms", "North 102 - Bedroom", shown=False); data = read(m)
    assert data["homes_total"] == 1 and remarks(data) == ['Not read, because it is hidden in the model: "North 102 - Bedroom".'], data["notes"]


def test_a_wrong_unit_is_noticed() -> None:
    """Drawn in millimeters, in a file that says meters. The settings can put that right, and the app says that they do."""
    m = two_rooms(); m.file.Settings.ModelUnitSystem = r3.UnitSystem.Meters
    assert '"North 101 - Bedroom" would measure 129,166,925 sf. Either the unit of the model is another one, or' in refused(m), refused(m)
    data = read(m, lambda s: s.update(unit="millimeters")); near(room(data, "North 101:Bedroom")["clear_sf"], 12.0 * SF)
    assert remarks(data) == ["Every size was read in millimeters, as the settings say, although the model's own unit is meters."], data["notes"]
    m.file.Settings.ModelUnitSystem = getattr(r3.UnitSystem, "None"); assert refused(m).startswith('its unit is "none", which can\'t be measured in.'), refused(m)


# ---------- mistakes in the settings ----------
def test_the_versions_are_found_by_their_names() -> None:
    """Each in a file of its own, or in a folder of its own. Only the names count here, so the files are empty."""
    def told(where: Path, files: dict[str, str]) -> Any:
        saves, begun = read_settings(settings).saves(where); return {v: (s.model.relative_to(where).as_posix(), s.date if "{date}" in str(files) else None) for v, s in saves.items()}, begun
    for files, there, versions, begun in (
        ({"model": "Option_{number}.3dm"}, ("Option_1.3dm", "Option_12.3dm", "Option_2 (copy).3dm", "Option_3.3dmbak"), {"v1": ("Option_1.3dm", None), "v12": ("Option_12.3dm", None)}, []),
        ({"model": "saved/{date} Court {version}.3dm"}, ("saved/2026-11-02 Court v3b.3dm",), {"v3b": ("saved/2026-11-02 Court v3b.3dm", "2026-11-02")}, []),
        ({"model": "Court.3dm"}, ("Court.3dm", "Court 2.3dm"), {"v1": ("Court.3dm", None)}, []),
        ({"version_folder": "Option {number}", "model": "Rhino/Option_{number}.3dm"}, ("Option 1/Rhino/Option_1.3dm", "Option 2/Rhino/Option_1.3dm", "Notes/x.txt"), {"v1": ("Option 1/Rhino/Option_1.3dm", None)}, ["v2"]),
        ({"version_folder": "{date} {version}", "model": "{date} {VERSION}.3dm"}, ("2026-11-02 v3/2026-11-02 V3.3dm",), {"v3": ("2026-11-02 v3/2026-11-02 V3.3dm", "2026-11-02")}, []),
    ):
        with opened(two_rooms(), lambda s: s.update(files=files)) as settings:
            for name in there: (at := settings.parent / "models" / name).parent.mkdir(parents=True, exist_ok=True); at.touch()
            assert told(settings.parent / "models", files) == (versions, begun), (files, told(settings.parent / "models", files))


def test_mistakes_in_the_settings_are_said_in_plain_words() -> None:
    for change, why in (
        (lambda s: s.pop("name"), '"name" is missing'),
        (lambda s: s.update(wals=s.pop("walls")), 'there is no setting "wals". Did you mean "walls"?'),
        (lambda s: s["walls"].update(layers="A-Wall"), '"layers" in "walls" must be a list, in square brackets'),
        (lambda s: s["floors"].update({"2": "3200"}), '"2" in "floors" must be a number'),
        (lambda s: s["floors"].update({"first": 0}), '"first" in "floors" must be the number of a floor'),
        (lambda s: s.pop("floors"), '"floors" is missing'),
        (lambda s: s.update(unit="mm"), '"unit" must be one of millimeters, centimeters, meters, inches, feet'),
        (lambda s: s["rooms"].update(named="{building} {home}"), '"named" in "rooms" must have {room} in it'),
        (lambda s: s["rooms"].update(named="{home} - {room}"), '"named" in "rooms" must have {building} in it'),
        (lambda s: s["rooms"].update(named="{building} {flat} - {room}"), "{flat} is not a part of a name."),
        (lambda s: s["files"].update(model="Option_*.3dm"), '"model" in "files" can\'t have a *'),
        (lambda s: s["files"].update(model="{date}.3dm"), '"model" in "files" needs {number} or {version} in it'),  # or every file would be v1
        (lambda s: s["files"].update(model="Option_{home}.3dm"), '"model" in "files" can\'t have {home} in it'),
        (lambda s: s["files"].update(version_folder="*", model="Court.3dm"), '"version_folder" in "files" needs {number} or {version} in it'),
        (lambda s: s["files"].update(version_folder="Option {number}", model="{date}.3dm"), '"model" in "files" can\'t have {date} in it'),  # the folder doesn't say which
        (lambda s: s["files"].update(folder="~/models/{version}"), '"folder" in "files" can\'t have {version} in it'),
        (lambda s: s["files"].update(folder="~models"), '"folder" in "files" must start with ~/'),
        (lambda s: s["height"].pop("ground"), '"ground" is missing in "height"'),  # or every height would be from 0
        (lambda s: s["rooms"].pop("outlines"), 'give either "outlines" in "rooms"'),
        (lambda s: s.update(buildings=["Building 1", "Building 2"]), 'write "1" instead of "Building 1" in "buildings"'),
        (lambda s: s.update(buildings=["North", "north"]), 'two of the "buildings" have the same name'),
        (lambda s: s.update(structure={"layers": ["S-Column"]}), '"structure" does nothing without a "home_list" in "files"'),
        (lambda s: s["shared_rooms"]["in_building"].update(West=["West *"]), '"West" in "in_building" is not one of the "buildings"'),
    ):
        try:
            with opened(two_rooms(), change): raise AssertionError(f"these were taken: {why}")
        except ValueError as err: assert why in str(err), (why, str(err))
    with tempfile.TemporaryDirectory() as tmp:
        for text, why in (('{\n  "name": "X"\n  "buildings": ["A"]\n}', "line 3 is not written as JSON has to be"), ('{"name": "X", "name": "Y"}', '"name" is there twice'), (None, "it can't be opened")):
            path = Path(tmp) / "settings.json"
            if text is None: path.unlink()
            else: path.write_text(text)
            try: read_settings(path); raise AssertionError(f"these were taken: {why}")
            except ValueError as err: assert why in str(err), (why, str(err))


# ---------- the app itself ----------
def python(settings: Path, *args: str, home: str | None = None) -> subprocess.CompletedProcess[str]:
    """Runs a part of the app on another model. It takes its settings when it starts, so that needs a process of its own."""
    env = {**os.environ, "FIRST_OCCUPANT_SETTINGS": str(settings), "MPLCONFIGDIR": matplotlib.get_cachedir(), "PYTHONPATH": str(SLICE_B), **({"HOME": home} if home else {})}
    env.pop("FIRST_OCCUPANT_MODELS", None)
    return subprocess.run([sys.executable, *args], cwd=settings.parent, env=env, capture_output=True, text=True, timeout=120)


def answers(settings: Path, code: str, *args: Any, **more: Any) -> Any:
    run = python(settings, "-c", code, *map(json.dumps, args), **more); assert run.returncode == 0, run.stderr[-1500:]
    return json.loads(run.stdout)


def test_p3_stays_the_default_and_nothing_of_another_model_lands_in_this_public_repo() -> None:
    assert SETTINGS.is_p3 and SETTINGS.path == P3 and SETTINGS.shipped == SLICE_B / "data" / "versions", SETTINGS.path
    other = read_settings(EXAMPLE)
    assert not other.is_p3 and not [p for p in (other.shipped, other.read_here, other.store, other.regressions) if SLICE_B in p.parents]


def test_a_rule_can_name_the_buildings_of_this_model() -> None:
    code = "import json, sys; from first_occupant.mentions import mentions, shorten; print(json.dumps([[m.test['value'] for m in mentions(shorten(rule)) if m.fact == 'building'] for rule in json.loads(sys.argv[1])]))"
    for buildings, rules in (
        (("North", "South"), {"Bedrooms in Building North need 120 sf.": ["North"], "Bedrooms in the south building need 120 sf.": ["South"], "Building North's bedrooms need 120 sf.": ["North"],
                              "Bedrooms in the North and South buildings need 120 sf.": ["North", "South"], "Bedrooms on the north side of each building need 120 sf.": [],
                              "Every bedroom in North must have 120 sf.": ["North"], "130 sf for bedrooms in North and 120 sf in South.": ["North", "South"], "Bedrooms in North need 120 sf and in South 110 sf.": ["North", "South"], "Bedrooms in North 101 need 120 sf.": [], "Bedrooms in North and South need 120 sf.": ["North", "South"],
                              "South must have at least 3 homes.": ["South"], "At least 120 sf in South.": ["South"], "In North, bedrooms need 120 sf.": ["North"], "South's bedrooms need 120 sf.": ["South"],
                              "Bedrooms in North-facing homes need 120 sf.": [], "North-facing bedrooms need 120 sf.": [], "Bedrooms in the north need 120 sf.": [], "Bedrooms in North homes need 120 sf.": [], "South bedrooms need 120 sf.": []}),
        (("Main", "Annex"), {"Every bedroom in the Annex must have 120 sf.": ["Annex"], "The Annex needs a bin store of 60 sf.": ["Annex"], "Every bedroom in Main needs 120 sf.": ["Main"],
                             "The main bedroom needs 120 sf.": [], "Main bedrooms need 120 sf.": [], "Main and second bedrooms need 120 sf.": [], "Bedrooms in Main and the Annex need 120 sf.": ["Main", "Annex"]}),
        (("A", "B", "C"), {"Bedrooms in Buildings A, B and C need 120 sf.": ["A", "B", "C"], "130 sf for bedrooms in A and 120 sf in C.": ["A", "C"], "B's bedrooms need 120 sf.": ["B"],
                           "A bedroom needs 120 sf.": [], "A building needs a bin store of 60 sf.": [], "In the building a bedroom needs 120 sf.": []}),
        (("1", "2"), {"Bedrooms in Building 2 need 120 sf.": ["2"], "Bedrooms in building two need 120 sf.": ["2"], "Each building 2 exits.": [], "Keep the building 2 ft from the street.": [],
                      "Bedrooms on level 2 in Building 1 need 120 sf.": ["1"], "Building 1 - 120 sf per bedroom.": ["1"]}),
        (("Tower East", "B2"), {"Bedrooms in Tower East need 120 sf.": ["Tower East"], "Bedrooms in B2 need 120 sf.": ["B2"], "Each tower needs a bin store of 60 sf.": []}),
    ):
        with opened(two_rooms(), lambda s: (s.update(buildings=[*buildings]), s["shared_rooms"].pop("in_building"))) as settings: found = answers(settings, code, [*rules])
        assert dict(zip(rules, found)) == rules, dict(zip(rules, found))


ASK = """
import json, sys
from first_occupant.agent import review_rule
from first_occupant.wording import answer_in_words
data, asked = json.load(open(json.loads(sys.argv[1]))), json.loads(sys.argv[2])
reviews = [review_rule(rule, data, endpoint=f"http://127.0.0.1:{port}/v1/chat/completions", model="stand-in") for rule, port in asked]
print(json.dumps([[r["status"], *map(answer_in_words(r, data).get, ("headline", "detail"))] for r in reviews]))
"""


def only(fact: str, value: Any) -> dict[str, Any]: return {"metric": fact, "op": "==", "value": value}


def asked(data: dict[str, Any], cases: tuple[tuple[str, dict[str, Any], str | None], ...], change: Change = as_it_is) -> str:
    """Each case is a rule, the check the AI sends for it, and the answer when that check may be used. The AI is a stand-in. Returns what it was told."""
    with opened(two_rooms(), change) as settings, contextlib.ExitStack() as all_of_them:
        (saved := settings.with_name("v1.json")).write_text(json.dumps(data))
        ais = [all_of_them.enter_context(ScriptedAI([check(spec)])) for _, spec, _ in cases]
        found = answers(settings, ASK, str(saved), [[rule, ai.server.server_port] for (rule, _, _), ai in zip(cases, ais)])
    for (rule, spec, wanted), (status, headline, detail) in zip(cases, found):
        assert (status, headline) == ("checked", wanted) if wanted else status != "checked", (rule, spec, status, headline, detail)
        assert not re.search(r"\bA1\b|Building D\b", f"{headline} {detail}"), (rule, headline, detail)
    told = ais[0].asked[0][0]["content"]
    left = re.findall(r"A1|\bD\b|\b[ad]1?_\w+|BED\w*|[Mm][Ii][Cc][Rr][Oo]|Parcel|two buildings", told); assert not left, left  # nothing that only P3 has
    return told


def test_a_check_on_the_wrong_rooms_is_not_taken() -> None:
    """What the AI picks is held against the rule's own words, with this model's names."""
    of_two, bins = "Bedrooms in two-bedroom homes must have at least 120 square feet of clear floor area.", {"applies_to": "building", "metric": "min_trash_sf", "op": ">=", "value": 60}
    in_north, in_west = (f"Every bedroom in {name} must have at least 120 square feet of clear floor area." for name in ("the North building", "Building West"))
    told = asked(read(courtyard()), (
        (in_north, clear(120, only("building", "North")), "1 of 3 bedrooms in Building North does not meet this rule."),  # 129.2, 105.5 and 162.8
        (in_north, clear(120, only("building", "South")), None), (in_north, clear(120), None), (in_west, clear(120), None),
        ("Every bedroom in North must have at least 120 square feet of clear floor area.", clear(120, only("building", "North")), "1 of 3 bedrooms in Building North does not meet this rule."),
        ("South must have at least 3 homes.", {"applies_to": "building", "metric": "total_units", "op": ">=", "value": 3}, None),  # the project has 3, and South 1
        (of_two, clear(120, only("home_bedrooms", 2)), "1 of 2 bedrooms in 2-bedroom homes does not meet this rule."),  # 129.2 and 105.5
        (of_two, clear(120, only("home_bedrooms", 1)), None), (of_two, clear(120), None),
        ("Building North must have a bin store of at least 60 square feet.", bins, None),  # 64.6 is the smallest of both buildings
        ("Every building must have a bin store of at least 60 square feet.", bins, "The project meets this rule."),
        ("No bin store may be larger than 70 square feet.", {**bins, "op": "<=", "value": 70}, None),  # the one in North has 107.6
    ))
    assert '("North"|"South")' in told


def test_a_project_of_one_building_can_be_called_by_its_name() -> None:
    def mill(s: dict[str, Any]) -> None: s.update(buildings=["Mill House"]); s["rooms"]["named"] = "{home} - {room}"; s["shared_rooms"] = {"trash": ["Bin store"]}
    m = Model(); m.room("101 - Bedroom", 0, 0, 3000, 4000); m.room("Bin store", 5000, 0, 2000, 3000); m.openings(5000); m.layer("A-Casework"); m.layer("A-Roof"); m.layer("Site")
    data = read(m, mill); assert (data["rooms"][0]["home"], data["rooms"][0]["building"]) == ("101", "Mill House"), data["rooms"][0]
    bins, high = {"applies_to": "building", "metric": "min_trash_sf", "op": ">=", "value": 60}, {"applies_to": "building", "metric": "max_height_ft", "op": "<=", "value": 10}
    told = asked(data, (
        ("Mill House must have a bin store of at least 60 square feet.", bins, "The project meets this rule."),
        ("Mill House may be at most 10 feet tall.", high, "The project does not meet this rule."),  # 3100 mm, or 10.2 ft
        ("Every bedroom in Mill House must have at least 130 square feet of clear floor area.", clear(130, only("building", "Mill House")), "The one measured bedroom in Building Mill House does not meet this rule."),
        ("Every bedroom in Building West must have at least 120 square feet of clear floor area.", clear(120), None),
    ), mill)
    assert 'The project is one building, "Mill House"' in told


def test_a_building_that_is_not_there_is_not_answered_for_all_of_them() -> None:
    def houses(s: dict[str, Any]) -> None: s.update(buildings=["House 1", "House 2"]); s["shared_rooms"] = {}
    m = two_rooms().without(lambda a: a.Name == "North 101 - Bedroom").without(lambda a: a.Name == "North 101 - Playroom"); m.room("House 1 A - Bedroom", 10000, 0, 3000, 4000); m.room("House 2 A - Bedroom", 15000, 0, 3000, 3500)
    rule = "Every bedroom in House {} must have at least 120 square feet of clear floor area."
    asked(read(m, houses), ((rule.format(2), clear(120, only("building", "House 2")), "The one measured bedroom in Building House 2 does not meet this rule."), (rule.format(1), clear(120), None), (rule.format(3), clear(100), None)), houses)


APP = """
import json, sys, threading, urllib.error, urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from first_occupant.library import Library
from first_occupant.marks import DEFAULT_MARKS_PATH, DEFAULT_REGRESSIONS_PATH
from first_occupant.store import DEFAULT_DATA_DIR, DEFAULT_STORE_DIR
from rhino.first_occupant_rhino import REPORTS, sources_for
from workbench_simple import make_simple_handler
port, model, copy = map(json.loads, sys.argv[1:])
library = Library(settle_s=0)
cfg = {"endpoint": f"http://127.0.0.1:{port}/v1/chat/completions", "model": "stand-in", "data_dir": DEFAULT_DATA_DIR, "store_dir": DEFAULT_STORE_DIR, "marks_path": DEFAULT_MARKS_PATH, "regressions_path": DEFAULT_REGRESSIONS_PATH, "verbose": False, "library": library}
server = ThreadingHTTPServer(("127.0.0.1", 0), make_simple_handler(cfg)); threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
def ask(path, body=None):
    request = urllib.request.Request(f"http://127.0.0.1:{server.server_port}{path}", data=body and json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try: return json.loads(urllib.request.urlopen(request, timeout=60).read())
    except urllib.error.HTTPError as err: return {"code": err.code}
out = {"first": ask("/api/versions"), "empty": Library(models=Path("nothing here")).status()["notes"]}
library.check()
out.update({path: ask(path) for path in ("/api/versions", "/api/bootstrap", "/api/rooms?version=v1", "/api/requirements?version=v1", "/classic")})
out["review"] = ask("/api/review", {"version": "v1", "rule": "Every bedroom must have at least 120 square feet of clear floor area.", "pictures": False})
found = out["review"]["review"]["findings"][0]
out["mark"] = ask("/api/mark", {"version": "v1", "finding_id": found["id"], "metric": "clear_sf", "mark": "wrong", "rule_text": out["review"]["review"]["rule_text"]})
out["rhino"], out["kept"] = [[s["version"], Path(s["model_3dm"]).name] for s in map(sources_for, (model, copy))], [str(p) for p in (DEFAULT_MARKS_PATH, DEFAULT_REGRESSIONS_PATH, REPORTS)]
print(json.dumps(out))
"""


def test_the_app_opens_another_model_with_only_its_settings() -> None:
    """The real app in a process of its own, with a home folder of its own: it reads the model, answers a rule and keeps a mark."""
    with opened(courtyard()) as settings, tempfile.TemporaryDirectory(prefix="fo_home_") as home, ScriptedAI([check(clear(120))]) as ai:
        model, copy = settings.with_name("Option_1.3dm"), settings.parent / "by mail" / "Option_1 (copy).3dm"
        settings.with_name("Option_2.3dm").write_bytes(b"not a model"); copy.parent.mkdir(); copy.write_bytes(model.read_bytes())
        out, own = answers(settings, APP, ai.server.server_port, str(model), str(copy), home=home), Path(home).resolve() / ".first-occupant" / "models"
        assert out["first"]["versions"] == [] and out["first"]["waiting"] == ["v2", "v1"] and out["empty"] == ["There is no model called Option_{number}.3dm in nothing here."], (out["first"], out["empty"])
        listed = out["/api/versions"]
        assert [v["version"] for v in listed["versions"]] == ["v1"] and listed["notes"] == ["v2 could not be read: its model file is damaged, or was not saved completely."], listed
        saved = [*own.glob("courtyard-housing-*/versions/v1.json")]; assert len(saved) == 1, [*own.rglob("*")]
        check_numbers(json.loads(saved[0].read_text()))
        start = out["/api/bootstrap"]
        assert (start["p3"], start["name"], start["buildings"], start["presets"], start["v55_findings"], start["dashboards"]) == (False, "Courtyard housing", ["North", "South"], [], [], {}), start
        rooms, needs = out["/api/rooms?version=v1"], out["/api/requirements?version=v1"]
        assert (len(rooms["rooms"]), rooms["notes"], needs["of"], needs["rows"], needs["cannot"], out["/classic"]) == (5, [UP_TO_THE_ROOF], 0, [], [], {"code": 404}), (rooms, needs, out["/classic"])
        assert out["review"]["answer"]["headline"] == "2 of 4 bedrooms do not meet this rule.", out["review"]["answer"]  # 105.5 and 116.3
        assert out["mark"]["marked"] and all(Path(p).resolve().is_relative_to(own) for p in out["kept"]), (out["mark"], out["kept"])
        assert len(json.loads(Path(out["kept"][0]).read_text())["marks"]) == len(json.loads(Path(out["kept"][1]).read_text())["cases"]) == 1
        assert out["rhino"] == [["v1", "Option_1.3dm"], ["Option_1 (copy)", "Option_1 (copy).3dm"]], out["rhino"]  # a copy goes by the name of its file
        everything = python(settings, str(SLICE_B / "extract" / "extract_versions.py"), home=home)  # that would write over what came with this repo
        assert everything.returncode and everything.stderr.strip() == "Name a version with --only. Only P3's data comes with this repo.", everything
        wrong = python(settings.with_name("none.json"), str(SLICE_B / "workbench_simple.py"), "--code", home=home)
        assert wrong.returncode and wrong.stderr.strip() == f"The settings in {settings.with_name('none.json')} can't be used: it can't be opened (No such file or directory).", wrong


def main() -> int:
    failed, tests = 0, [(n, t) for n, t in globals().items() if n.startswith("test_") and (len(sys.argv) < 2 or sys.argv[1] in n)]
    for name, test in tests:
        try: test()
        except Exception as err: failed += 1; print(f"FAIL {name}: {type(err).__name__} {str(err)[:900]}")
        else: print(f"PASS {name}")
    print(f"{'PASS' if not failed else 'FAIL'}: {failed} of {len(tests)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
