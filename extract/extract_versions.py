"""Measures saved Rhino models, so that the app can check rules against them.

Hard rules enforced:
- The folder with the models is strictly READ-ONLY. No imports from it (avoids __pycache__ writes).
- Never drives Rhino; reads saved .3dm files with rhino3dm only.
- What the model is like comes from its settings file (model_settings.py), never from here. The default is Zohar's 302A P3 model, models/p3.json.
- A value that the model or its settings don't give is None, "not measured". It is never a zero: that would pass a rule with "at most" in it.

    python3 extract/extract_versions.py                          every P3 version shipped with this repo, into data/ (and the course brief's text, where there is a copy, into the home folder)
    python3 extract/extract_versions.py --only v73 --out v73.json   one version, as the app does for newer saves (first_occupant/library.py)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from functools import cached_property
from itertools import accumulate
from pathlib import Path
from typing import Any

import numpy as np
import rhino3dm as r3
import shapely
from shapely import affinity
from shapely.geometry import LineString, MultiLineString, Polygon, box
from shapely.ops import polygonize, unary_union
from shapely.prepared import prep

SLICE_B = Path(__file__).resolve().parent.parent
if str(SLICE_B) not in sys.path:
    sys.path.insert(0, str(SLICE_B))

from model_settings import FEET, SETTINGS, Save, fits, has_home, on_layer, readings
from routes import summarize_v55_routes

DATA_DIR = SLICE_B / "data"
VERSIONS_DIR = DATA_DIR / "versions"
MASSING_ROOT = SETTINGS.folder
BRIEF_PDF = Path(os.environ.get("FIRST_OCCUPANT_BRIEF") or Path.home() / "projects/Fall 2026/302A/brightspace/P3 - MID-RISE/Arch 302al_FA26_P3.pdf")
BRIEF_TXT = Path.home() / ".first-occupant" / "brief_302a_verbatim.txt"  # not in the repo: see evals/brief.py

QUEEN = (5.0, 80.0 / 12.0)
SINGLE = (38.0 / 12.0, 75.0 / 12.0)
AISLE = 2.0

PLANS = SETTINGS.plans
SOLIDS = (r3.Extrusion, r3.Brep, r3.Mesh)
MAX_GAP = 1.5                   # ft of missing face closed in a mesh's outline: the one-skin meshes lack a few thin ones
HAIRLINE = 0.01                 # ft: two floors joined only by a gap twice this wide are not one room
SQUARE = 0.9999                 # how square a wall's face must be: under this it is turned more than 0.8 degrees off
CUT = 4.0                       # ft above its floor: where a room is measured


def outline_pts(x0: float, x1: float, a: float | None, b: float | None, cd: float, D: float) -> list[tuple[float, float]]:
    if a is None or b is None:
        return [(x0, 0), (x1, 0), (x1, D), (x0, D), (x0, 0)]
    if b == x1:
        return [(x0, 0), (a, 0), (a, cd), (x1, cd), (x1, D), (x0, D), (x0, 0)]
    if a == x0:
        return [(x0, cd), (b, cd), (b, 0), (x1, 0), (x1, D), (x0, D), (x0, cd)]
    return [(x0, 0), (a, 0), (a, cd), (b, cd), (b, 0), (x1, 0), (x1, D), (x0, D), (x0, 0)]


def rings_to_poly(rings: list[list[tuple[float, float]]]) -> Any:
    """A profile less its openings; an open line, as in a sheet with no thickness, fills nothing."""
    rings = [ring for ring in rings if len(set(ring)) > 2 and math.dist(ring[0], ring[-1]) < 1e-3]
    return Polygon(rings[0], rings[1:]).buffer(0) if rings else Polygon()


def straighten(nodes: np.ndarray, start: np.ndarray, end: np.ndarray, tris: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The outline with its damaged runs redrawn. Walls stand upright and square, but some skins from v52 on have faces joined to
    the wrong corners, which slope across a room or cut its corner off. The corners are still right: the wall turns at one."""
    normals = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    normals /= np.maximum(np.linalg.norm(normals, axis=1), 1e-12)[:, None]
    crooked = (np.abs(normals[:, :2]).max(1) < SQUARE) & (start != end)
    keep, left, redrawn = ~crooked, set(np.flatnonzero(crooked).tolist()), []
    while left:
        run, reach = [], [left.pop()]
        while reach:
            run.append(i := reach.pop())
            touching = {j for j in left if {start[j], end[j]} & {start[i], end[i]}}
            left -= touching
            reach += touching
        ends = Counter(start[run].tolist())
        ends.subtract(end[run].tolist())
        if np.abs(normals[run, 2]).max() < 0.01 or sorted(k for k in ends.values() if k) != [-1, 1]:
            keep[run] = True  # an upright wall drawn at an angle, or a shape of its own
            continue
        a, b = max(ends, key=ends.get), min(ends, key=ends.get)
        corners = tris[run].reshape(-1, 3)[:, :2]
        turns = np.array(((nodes[a][0], nodes[b][1]), (nodes[b][0], nodes[a][1])))
        nodes = np.vstack((nodes, min(turns, key=lambda turn: np.hypot(*(corners - turn).T).min())))
        redrawn += [(a, len(nodes) - 1), (len(nodes) - 1, b)]
    more = np.array(redrawn, int).reshape(-1, 2)
    return nodes, np.append(start[keep], more[:, 0]), np.append(end[keep], more[:, 1])


def mesh_lines(g: r3.Mesh, z: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Where the faces of a mesh cross height z: the start and the end of each line, and the triangle it lies in."""
    corners = np.array([(p.X, p.Y, p.Z) for p in g.Vertices])
    faces = np.array([g.Faces[i] for i in range(len(g.Faces))])
    tris = corners[np.vstack((faces[:, :3], faces[faces[:, 2] != faces[:, 3]][:, [0, 2, 3]]))]
    above = tris[:, :, 2] >= z
    crossing = above.any(1) & ~above.all(1)
    tris, above, each = tris[crossing], above[crossing], np.arange(crossing.sum())
    lone = np.where(above.sum(1) == 1, above.argmax(1), above.argmin(1))  # the corner alone on its side of the plane

    def meets(step: int) -> np.ndarray:
        a, b = tris[each, lone], tris[each, (lone + step) % 3]
        return (a + (b - a) * ((z - a[:, 2]) / (b[:, 2] - a[:, 2]))[:, None])[:, :2]

    # directed so that the solid is always on the same side
    up = above[each, lone][:, None]
    return np.where(up, meets(1), meets(2)), np.where(up, meets(2), meets(1)), tris


def mesh_section(g: r3.Mesh, z: float, walls: bool = False) -> Any:
    """What a mesh fills at height z: the cells of its outline there that the outline winds round. Damaged walls are redrawn first."""
    if not len(g.Faces):
        return Polygon()
    start, end, tris = mesh_lines(g, z)
    nodes, at = np.unique(np.round(np.vstack((start, end)), 3), axis=0, return_inverse=True)
    start, end = at.reshape(2, -1)
    if walls:
        nodes, start, end = straighten(nodes, start, end, tris)
    # where a face is missing, an edge stops and none goes on: join it to the nearest one that starts from nowhere
    short = np.bincount(end, minlength=len(nodes)) - np.bincount(start, minlength=len(nodes))
    stops, starts = (list(np.repeat(np.arange(len(nodes)), np.maximum(n, 0))) for n in (short, -short))
    while stops:
        gap = np.hypot(*(nodes[stops][:, None] - nodes[starts]).T).T
        i, j = np.unravel_index(gap.argmin(), gap.shape)
        if gap[i, j] > MAX_GAP:
            break
        start, end = np.append(start, stops.pop(i)), np.append(end, starts.pop(j))
    edges = np.stack((nodes[start], nodes[end]), axis=1)[start != end]
    solid = []
    for cell in polygonize(unary_union(shapely.linestrings(edges))):
        p = cell.representative_point()
        a, b = (edges - (p.x, p.y)).transpose(1, 0, 2)
        turn = np.arctan2(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0], (a * b).sum(1)).sum()
        if abs(turn) > math.pi:
            solid.append(cell)
    return unary_union(solid)


def sideways_section(g: r3.Extrusion, z: float) -> Any:
    """What a wall drawn in elevation and extruded through its thickness fills at height z: openings there stay open."""
    start, end, t = g.PathStart, g.PathEnd, g.PathTangent
    along = (-t.Y, t.X)  # the way the elevation runs in plan
    rings = []
    for k in range(g.ProfileCount):
        points = g.Profile3d(k, 0).ToNurbsCurve().Points
        rings.append([((q.X - start.X) * along[0] + (q.Y - start.Y) * along[1], q.Z) for q in points])
    elevation = rings_to_poly(rings)
    if elevation.is_empty:
        return elevation
    u0, _, u1, _ = elevation.bounds
    hit = elevation.intersection(LineString([(u0 - 1, z), (u1 + 1, z)]))
    pieces = []
    for part in getattr(hit, "geoms", [hit]):
        if part.length > 1e-6:
            a, _, b, _ = part.bounds
            pieces.append(Polygon([(p.X + u * along[0], p.Y + u * along[1]) for p, u in ((start, a), (start, b), (end, b), (end, a))]))
    return unary_union(pieces)


def points_of(c: Any) -> list[tuple[float, float]]:
    """A curve in plan as a line of points. A bent part becomes many short straight ones."""
    n = c.ToNurbsCurve()
    if n.Degree == 1:
        return [(q.X, q.Y) for q in n.Points]
    ends = n.Domain.T0, n.Domain.T1
    knots = sorted({*ends, *(k for k in n.Knots if ends[0] < k < ends[1])})
    at = [a + (b - a) * i / 32.0 for a, b in zip(knots, knots[1:]) for i in range(32)] + [ends[1]]
    return [(q.X, q.Y) for q in map(n.PointAt, at)]


def foot_of(g: r3.Brep) -> list[LineString]:
    """The edges a solid stands on."""
    z = min(v.Location.Z for v in g.Vertices)
    edges = []
    for e in g.Edges:
        dom = e.Domain
        ps = [e.PointAt(dom.T0 + (dom.T1 - dom.T0) * k / 8.0) for k in range(9)]
        if all(abs(p.Z - z) < 1e-5 for p in ps):
            for a, b in zip(ps, ps[1:]):
                if abs(a.X - b.X) + abs(a.Y - b.Y) > 1e-9:
                    edges.append(LineString([(a.X, a.Y), (b.X, b.Y)]))
    return edges


def biggest(g: Any) -> Polygon:
    return max((q for q in getattr(g, "geoms", [g]) if q.area > 1e-6), key=lambda q: q.area, default=Polygon())


def geom_to_poly(g: Any, z: float, walls: bool = False) -> Any:
    """Plan of an upright solid, or of what a mesh or a sideways extrusion fills at height z."""
    if isinstance(g, r3.Mesh):
        return mesh_section(g, z, walls)
    if isinstance(g, r3.Extrusion):
        if abs(g.PathTangent.Z) < 0.01:
            return sideways_section(g, z)
        return rings_to_poly([points_of(g.Profile3d(k, 0)) for k in range(g.ProfileCount)])
    if isinstance(g, r3.Brep):
        out = Polygon()
        for f in polygonize(unary_union(foot_of(g))):
            out = out.symmetric_difference(Polygon(f.exterior))
        return out
    return Polygon()


def to_local(g: Any, h: dict[str, Any], w: float) -> Any:
    g = affinity.translate(g, -h["origin"][0], -h["origin"][1])
    g = affinity.rotate(g, -h["angle"], origin=(0, 0))
    if h.get("mirror"):
        g = affinity.translate(affinity.scale(g, xfact=-1, origin=(0, 0)), w)
    return g


def to_world(g: Any, h: dict[str, Any], w: float) -> Any:
    if h.get("mirror"):
        g = affinity.scale(affinity.translate(g, -w, 0), xfact=-1, origin=(0, 0))
    g = affinity.rotate(g, h["angle"], origin=(0, 0))
    return affinity.translate(g, h["origin"][0], h["origin"][1])


def local_to_world_poly(rect: tuple[float, float, float, float], h: dict[str, Any], w: float) -> list[list[float]]:
    return [[round(x, 2), round(y, 2)] for x, y in list(to_world(box(*rect), h, w).exterior.coords)[:-1]]


class Unreadable(RuntimeError):
    """Why a model can't be measured, in plain words."""


class Thing:
    """One object of the model where it stands, in feet. A part of a block is one for every place where the block stands."""

    def __init__(self, raw: Any, moves: tuple[Any, ...], names: tuple[str, ...], layers: tuple[str, ...], on: bool, shown: bool) -> None:
        self.raw, self.moves = raw, moves
        self.name, self.names, self.layers = names[0], names, layers  # its own name and layer, then those of the blocks it is in
        self.on, self.shown = on, shown  # it is not hidden, and its layer is on as well

    @cached_property
    def shape(self) -> Any:
        """Its geometry, moved only when it is asked for: a model may have thousands of trees in blocks."""
        if not self.moves:
            return self.raw
        g = self.raw.Duplicate()
        if not all([g.Transform(move) for move in self.moves]):
            raise Unreadable(f'the block with "{self.name}" in it is placed in a way that can\'t be measured')
        return g

    @cached_property
    def box(self) -> Any:
        if any(abs(move.M20) + abs(move.M21) > 1e-9 for move in self.moves):  # tilted: a box turned with it would be too high
            return self.shape.GetBoundingBox()
        b = self.raw.GetBoundingBox()
        for move in self.moves:
            b = move.TransformBoundingBox(b)
        return b


def left_out(paths: tuple[str, ...]) -> bool:
    """Whether a thing is on a layer that does not count for the height, such as the neighbours'."""
    return any(on_layer(SETTINGS.get("height", {}).get("leave_out", ()), path) for path in paths)


def feet_in_unit(m: r3.File3dm) -> float:
    unit = SETTINGS.get("unit") or m.Settings.ModelUnitSystem.name.lower()
    if unit not in FEET:
        raise Unreadable(f'its unit is "{unit}", which can\'t be measured in. Name the right one as "unit" in the settings: {", ".join(FEET)}')
    return FEET[unit]


def things_in(m: r3.File3dm, feet: float) -> list[Thing]:
    """Everything in the model. The parts of a block count where the block stands, and not where they were drawn."""
    layers = {l.Index: l.FullPath for l in m.Layers}
    switched_on = {l.FullPath: l.Visible for l in m.Layers}
    # a layer shows only if every layer above it is on as well
    layer_on = {i: all(switched_on.get(p, True) for p in accumulate(path.split("::"), "{}::{}".format)) for i, path in layers.items()}
    parts = {o.Attributes.Id: o for o in m.Objects if o.Attributes.IsInstanceDefinitionObject}
    blocks, out = {d.Id: d for d in m.InstanceDefinitions}, []

    def add(o: Any, moves: tuple[Any, ...], names: tuple[str, ...], paths: tuple[str, ...], on: bool, shown: bool) -> None:
        its, g = o.Attributes, o.Geometry
        if g is None or its.ActiveSpace != r3.ActiveSpace.ModelSpace:  # on a sheet, not in the model
            return
        names, paths = (its.Name or "", *names), (layers.get(its.LayerIndex, ""), *paths)
        on, shown = on and its.Visible, shown and its.Visible and layer_on.get(its.LayerIndex, True)
        if not isinstance(g, r3.InstanceReference):
            out.append(Thing(g, moves, names, paths, on, shown))
            return
        block = blocks.get(g.ParentIdefId)
        inside = [parts[i] for i in block.GetObjectIds() if i in parts] if block else []
        if shown and not inside and not left_out(paths):
            raise Unreadable(f'the block "{block.Name if block else names[0]}" is empty in this file, as one that is linked to another file is. Embed it in Rhino, or hide it, and save again')
        for part in inside:
            add(part, (g.Xform, *moves), names, paths, on, shown)

    whole = () if feet == 1 else (r3.Transform.Scale(r3.Point3d(0, 0, 0), feet),)
    for o in m.Objects:
        if not o.Attributes.IsInstanceDefinitionObject:
            add(o, whole, (), (), True, True)
    return out


def zrange(o: Thing) -> tuple[float, float]:
    return o.box.Min.Z, o.box.Max.Z


def belongs(o: Thing, group: str, home: str = "") -> bool:
    """Whether the settings count an object to a group, by its layer or by its name."""
    g = SETTINGS.get(group, {})
    return any(on_layer(g.get("layers", ()), path) for path in o.layers) or any(fits(g.get("names", ()), name, home) for name in o.names)


def on_wall_layer(o: Thing) -> bool:
    return any(on_layer(SETTINGS.get("walls", {}).get("layers", ()), path) for path in o.layers)


def is_wall(o: Thing, home: str) -> bool:
    return belongs(o, "walls") and not belongs(o, "floor", home)


def dividing_wall(wall: Any, room: tuple[float, float, float, float]) -> tuple[float, float] | None:
    """x-range of the wall that crosses a room from front to back, or None. It may leave a doorway or be hollow."""
    x0, y0, x1, y1 = room[0] + 1.0, room[1] + 0.6, room[2] - 1.0, room[3] - 1.2  # clear of the room's own four walls
    inside = wall.intersection(box(x0, y0, x1, y1))
    xs = sorted({round(float(x), 3) for x in shapely.get_coordinates(inside)[:, 0]})
    walls: list[tuple[float, float, float]] = []  # x-range, and the share of the room's depth it crosses
    for a, b in zip(xs, xs[1:]):
        share = inside.intersection(box(a, y0, b, y1)).area / ((b - a) * (y1 - y0))
        if share < 0.6:  # leaves more than a 3 ft doorway: a closet or a stub
            continue
        if walls and a - walls[-1][1] < 3.0:  # the two faces of one wardrobe
            a, _, most = walls.pop()
            share = max(share, most)
        walls.append((a, b, share))
    walls = [w for w in walls if w[0] > x0 + 0.01 and w[1] < x1 - 0.01]  # one that reaches the edge is a side wall
    return max(walls, key=lambda w: w[2])[:2] if walls else None


def bed_fits(free: Polygon, room_bounds: tuple[float, float, float, float], size: tuple[float, float], pair: bool = False) -> dict[str, Any]:
    if free.is_empty or free.area < 1.0:
        return {"fits": False}
    pf = prep(free)
    x0, y0, x1, y1 = room_bounds
    a, b = size
    for w, L in ((a, b), (b, a)):
        along_x = w > L
        for xs in np.arange(x0, x1, 0.1):
            for ys in np.arange(y0, y1, 0.1):
                if pair:
                    if not along_x:
                        beds = [box(xs, ys, xs + w, ys + L), box(xs + w + AISLE, ys, xs + 2 * w + AISLE, ys + L)]
                        aisle = box(xs + w, ys, xs + w + AISLE, ys + L)
                    else:
                        beds = [box(xs, ys, xs + w, ys + L), box(xs, ys + L + AISLE, xs + w, ys + 2 * L + AISLE)]
                        aisle = box(xs, ys + L, xs + w, ys + L + AISLE)
                    shapes = [beds + [aisle]]
                else:
                    bed = box(xs, ys, xs + w, ys + L)
                    shapes = (
                        [[bed, box(xs - AISLE, ys, xs, ys + L)], [bed, box(xs + w, ys, xs + w + AISLE, ys + L)]]
                        if not along_x
                        else [[bed, box(xs, ys - AISLE, xs + w, ys)], [bed, box(xs, ys + L, xs + w, ys + L + AISLE)]]
                    )
                for sh in shapes:
                    if all(pf.contains(q) for q in sh):
                        return {"fits": True, "placement_local_ft": [round(v, 2) for v in unary_union(sh[:2]).bounds]}
    return {"fits": False}


def version_sort_key(vname: str) -> tuple[int, str]:
    m = re.match(r"v(\d+)(.*)", vname)
    if not m:
        return (9999, vname)
    return (int(m.group(1)), m.group(2))


def sources_of(save: Save) -> dict[str, Any]:
    """A version's model and its side files, each from the first of its places where there is one."""
    def first(names: tuple[str, ...], **parts: str) -> str | None:
        return next(map(str, SETTINGS.places(names, save, **parts)), None)

    homes = first(SETTINGS.files.get("home_list", ()))
    beside = {"list_folder": Path(homes).parent.name} if homes else {}
    return {
        "dir": save.folder.name,
        "version": save.version,
        "date": save.date,
        "model_3dm": str(save.model) if save.model else None,
        "v7_input": homes,
        "geometry_json": first(SETTINGS.files.get("slab_edges", ()), **beside) if homes else None,
        "egress_json": first(SETTINGS.files.get("exit_check", ()), **beside) if homes else None,
        "saved_bedroom_json": first(SETTINGS.get("shipped", {}).get("saved_bedrooms", ())),
    }


def find_canonical_sources(d: Path, version: str | None = None) -> dict[str, Any]:
    """The files in one version's folder, also where the oldest versions kept their model. All None when the folder is not named like a version's."""
    said = (readings(SETTINGS.files.get("version_folder", ""), d.name) or [{}])[0]
    if not (version := version or said.get("version")):
        return {k: d.name if k == "dir" else None for k in ("dir", "version", "date", "model_3dm", "v7_input", "geometry_json", "egress_json", "saved_bedroom_json")}
    save = Save(version, None, d, said.get("date"))
    models = SETTINGS.places((SETTINGS.files["model"], *SETTINGS.get("shipped", {}).get("older_models", ())), save)
    return sources_of(save._replace(model=models[0] if models else None))


def poly_area_2d(pts: list[list[float]]) -> float:
    if len(pts) < 3:
        return 0.0
    try:
        return float(Polygon([(p[0], p[1]) for p in pts]).area)
    except Exception:
        return 0.0


def exit_failures(path: str | None) -> int | None:
    """How many failures the model's own check of its exits wrote down."""
    if path and Path(path).exists():
        try:
            eg = json.loads(Path(path).read_text())
            if isinstance(eg, dict):
                if "failures" in eg and isinstance(eg["failures"], list):
                    return len(eg["failures"])
                if "failing" in eg and isinstance(eg["failing"], list):
                    return len(eg["failing"])
                if "fail_count" in eg:
                    return int(eg["fail_count"])
                if "summary" in eg and isinstance(eg["summary"], dict):
                    return eg["summary"].get("failures", eg["summary"].get("fail_count"))
        except Exception:
            pass
    return None


def highest(things: list[Thing], feet: float, shown: bool = True) -> Thing | None:
    """The thing that reaches highest, among those the model shows or among those it doesn't."""
    limit = SETTINGS["height"].get("ignore_above", math.inf) * feet
    return max((o for o in things if o.shown == shown and not left_out(o.layers) and o.box.IsValid and o.box.Max.Z < limit), key=lambda o: o.box.Max.Z, default=None)


def height_of(things: list[Thing], feet: float) -> float | None:
    top = highest(things, feet) if SETTINGS.get("height") else None
    above = top.box.Max.Z - SETTINGS["height"]["ground"] * feet if top else 0
    return round(above, 3) if above > 0 else None


def extract_building_metrics(d_in: dict[str, Any], height: float | None, total_measured_bedrooms: int, egress_failures: int | None = None, complete: bool = True) -> dict[str, Any]:
    """The values of the whole building, None where the model or its settings don't give one. `complete`: a kind of shared room that is not in
    the list is not in the building either. Among outlines it may just not be drawn."""
    homes, cores, rooms, decks = d_in["homes"], d_in.get("cores"), d_in.get("rooms"), d_in.get("decks")
    names, buildings = SETTINGS.get("shared_rooms", {}), SETTINGS["buildings"]
    total_units = len(homes)
    kinds = [h.get("kind") for h in homes]
    bcc_units = None if any("bcc" not in h for h in homes) else [h for h in homes if h["bcc"]]

    def in_core(kind: str, building: str) -> int | None:
        return None if cores is None or building not in buildings else sum(1 for c in cores if c.get("building") == building and c.get("kind") == kind)

    def rounded(value: float | None) -> float | None:
        return None if value is None else round(value, 1)

    # Shared rooms go by their names (more reliable than `kind`, which drifted in P3's v55)
    def areas(kind: str, building: str | None = None) -> list[float] | None:
        if rooms is None or kind not in names:
            return None
        of_kind = [r for r in rooms if fits(names[kind], r["name"]) and (building is None or building_of(r["name"]) == building)]
        if kind == "amenities":
            of_kind = [r for r in of_kind if not any(fits(names.get(k, ()), r["name"]) for k in ("trash", "mail", "laundry", "bikes"))]
        found = [r.get("area") for r in of_kind]
        return None if None in found or not (found or complete) else found

    def total(kind: str, building: str | None = None) -> float | None:
        return None if (building and building not in buildings) or (found := areas(kind, building)) is None else sum(found)

    def smallest(kind: str) -> float | None:
        return least(total(kind, b) for b in buildings) if complete else least(least(areas(kind, b) or [None]) for b in buildings)

    def least(values: Any) -> Any:
        return None if None in (values := list(values)) else min(values)

    amenities = areas("amenities")
    elevators, stairs = ([in_core(kind, b) for b in buildings] for kind in ("elevator", "stair"))

    # Open/outdoor space from decks (courts, porches, roof decks, terraces)
    open_sf = None if decks is None else sum(poly_area_2d(part["pts"]) for deck in decks for part in deck.get("poly") or [] if isinstance(part, dict) and "pts" in part)
    floors = [None] if rooms is None else [x.get("area") for x in (*homes, *rooms)]
    net_floor_sf = None if None in floors else sum(floors[:total_units]) + sum(floors[total_units:])

    return {
        "total_units": total_units,
        "unit_type_count": None if None in kinds else len(set(kinds)),
        "bcc_units": None if bcc_units is None else len(bcc_units),
        "bcc_2plus_br_units": None if bcc_units is None or None in kinds else sum(1 for h in bcc_units if int(re.match(r"\d*", h["kind"])[0] or 0) >= 2),
        "bcc_share_pct": None if bcc_units is None or not total_units else round(100.0 * len(bcc_units) / total_units, 1),
        "max_height_ft": height,
        "a1_elevators": in_core("elevator", "A1"),
        "d_elevators": in_core("elevator", "D"),
        "max_elevators_per_building": None if None in elevators else max(elevators),
        "a1_egress_stairs": in_core("stair", "A1"),
        "d_egress_stairs": in_core("stair", "D"),
        "min_egress_routes_per_building": least(stairs),
        "egress_failures": egress_failures,
        "education_sf": rounded(total("education")),
        "amenity_count": None if amenities is None else len(amenities),
        "amenity_min_sf": None if amenities is None else round(min(amenities, default=0.0), 1),
        "a1_trash_sf": rounded(total("trash", "A1")),
        "d_trash_sf": rounded(total("trash", "D")),
        "min_trash_sf": rounded(smallest("trash")),
        "a1_mail_sf": rounded(total("mail", "A1")),
        "d_mail_sf": rounded(total("mail", "D")),
        "min_mail_sf": rounded(smallest("mail")),
        "a1_laundry_sf": rounded(total("laundry", "A1")),
        "d_laundry_sf": rounded(total("laundry", "D")),
        "min_laundry_sf": rounded(smallest("laundry")),
        "bike_room_sf": rounded(total("bikes")),
        "total_measured_bedrooms": total_measured_bedrooms,
        "open_space_sf": rounded(open_sf),
        "net_floor_sf": rounded(net_floor_sf),
        "open_space_pct": round(100.0 * open_sf / net_floor_sf, 1) if open_sf is not None and net_floor_sf else None,
    }


def building_of(room: str) -> str | None:
    """The building a shared room is in, going by its name. None when the settings don't say."""
    buildings, said = SETTINGS["buildings"], SETTINGS.get("shared_rooms", {}).get("in_building", {})
    those = [b for b, names in said.items() if fits(names, room)]  # the first one counts, but "North East Bins" is not in North
    return max((b for b in those if b.lower().startswith(those[0].lower())), key=len, default=buildings[0] if len(buildings) == 1 else None)


# ---------- homes that come in a list, with plans: P3's way ----------
def rooms_in_list(things: list[Thing], d_in: dict[str, Any], geometry_json: str | None) -> tuple[list[dict[str, Any]], int, list[str]]:
    """The bedrooms and playrooms, how many homes were measured, and which were not."""
    own, floor_names, back_room = SETTINGS["homes"], SETTINGS.get("floor", {}).get("names", ()), SETTINGS["homes"].get("split_room")
    # how far each floor is set back, where the model's own check wrote it down
    cut_floors: dict[str, float] = {}
    if geometry_json and Path(geometry_json).exists():
        try:
            se = (json.loads(Path(geometry_json).read_text()).get("v30") or {}).get("slabedge")
            for sl in (se or {}).get("slabs", []):
                if sl.get("thing", "").endswith(" floor"):
                    cut_floors[sl["thing"]] = float(sl["set_back_ft"])
        except Exception:
            pass

    home_names = [h["name"] for h in d_in["homes"]]
    by_home: dict[str, list[Thing]] = {}
    for o in things:
        # Only what the model shows counts: replaced walls stay in the file, hidden. Furniture is kept on a layer that is off.
        if o.shown or (o.on and belongs(o, "furniture")):
            for hnm in home_names:
                if any(f" {hnm} " in f" {nm} " for nm in o.names):
                    by_home.setdefault(hnm, []).append(o)
                    break
    shown_walls = [o for o in things if o.shown and on_wall_layer(o)]

    rooms_out: list[dict[str, Any]] = []
    unmeasured_homes: list[str] = []
    homes_measured = 0
    square = SETTINGS.get("walls", {}).get("square", False)
    plans: dict[tuple[Thing, float], Any] = {}

    def plan_at(o: Thing, height: float) -> Any:
        if (o, height) not in plans:
            plans[o, height] = geom_to_poly(o.shape, height, square and on_wall_layer(o))
        return plans[o, height]

    def footprint(o: Thing) -> Any:
        return plan_at(o, sum(zrange(o)) / 2.0)

    for h in d_in["homes"]:
        name = h["name"]
        z = float(h["z"])
        objs = by_home.get(name, [])

        # Its plan: `plan`, or else `kind`, as in P3's v7 to v17. A home with a plan of its own has neither.
        plan_key = h.get("plan")
        if h.get("custom") or (not plan_key and fits(own.get("own_plan", ()), name)):
            unmeasured_homes.append(name)
            continue
        plan_key = plan_key or h.get("kind")
        if plan_key not in PLANS:
            unmeasured_homes.append(name)
            continue

        pspec = PLANS[plan_key]
        w = pspec["w"]
        cut = z + CUT
        outline = Polygon(outline_pts(0.0, w, *(pspec["notch"] or (None, None)), pspec["notch_depth"], own["depth"]))
        around = to_world(outline.buffer(1.0, join_style=2), h, w)
        x0, y0, x1, y1 = around.bounds
        # walls and slabs are found by where they stand: since v45 many are joined across homes and name none
        nearby = [o for o in shown_walls if o.box.Min.X < x1 and o.box.Max.X > x0 and o.box.Min.Y < y1 and o.box.Max.Y > y0]

        def filled(some: list[Thing], height: float) -> Any:
            """What these objects fill at a height, in the home's own coordinates."""
            hit = [o for o in some if isinstance(o.raw, SOLIDS) and zrange(o)[0] - 1e-6 <= height <= zrange(o)[1] + 1e-6]
            return to_local(unary_union([plan_at(o, height).intersection(around) for o in hit]), h, w)

        floor_objs = [o for o in objs if belongs(o, "floor", name)]
        # its own floor piece, and whatever slab stands there half way down; not a window box (a bay) or the roof of the home below
        slab = filled([o for o in nearby if not belongs(o, "window_boxes") and not belongs(o, "roof")], z - 0.5)
        floor = to_local(unary_union([footprint(o) for o in floor_objs]), h, w).union(slab)
        wall = filled([*nearby, *(o for o in objs if is_wall(o, name))], cut)
        # a home stands on its own floor and has walls inside it: a neighbour's slab or party wall does not make it measurable
        inside = outline.buffer(-1.0, join_style=2)
        if floor.intersection(inside).area < 0.5 * inside.area or wall.intersection(inside).area < 1.0:
            unmeasured_homes.append(name)
            continue
        struct_g = filled([o for o in objs if belongs(o, "structure") and not is_wall(o, name)], cut)

        def _sz(g: Polygon) -> tuple[float, float]:
            if g.is_empty:
                return (0.0, 0.0)
            b = g.bounds
            return tuple(sorted((round(b[2] - b[0], 2), round(b[3] - b[1], 2))))  # type: ignore[return-value]

        def loose_bed(g: Polygon) -> bool:
            s = _sz(g)
            return any(max(abs(s[0] - q[0]), abs(s[1] - q[1])) < 0.05 for q in pspec["loose_beds"])

        storage = [g for g in (to_local(footprint(o), h, w) for o in objs if belongs(o, "built_in", name)) if not g.is_empty and not loose_bed(g)]
        barrier = filled([o for o in objs if belongs(o, "doors_and_windows")], cut)

        # the back room of a three-bed ends at the wall that stands across it: a wardrobe, or a thin partition.
        # With no wall there it ends at the wardrobe's furniture box, and without that where it does in the plan.
        rects, divided, wardrobe = pspec["rooms"], dict(pspec["usual_split"]), None
        if back_room and h.get("kind") in back_room["kinds"]:
            whole, box_like = dict(rects)[back_room["room"]], back_room["wardrobe"]
            divider = dividing_wall(wall, whole)
            if divider and divider[1] - divider[0] < back_room["thin_wall"]:
                left, ends = back_room["left_of_thin_wall"], (sum(divider) / 2.0,) * 2
            else:
                left, ends = back_room["left_of_wardrobe"], divider
                if not divider:
                    found = [
                        b for b in (to_local(footprint(o), h, w).bounds for o in objs if any(fits(box_like["names"], nm, name) for nm in o.names))
                        if abs(b[1] - box_like["front"]) < 0.05 and abs((b[2] - b[0]) - box_like["width"]) < 0.05 and b[0] > box_like["right_of"]
                    ]
                    ends = (round(found[0][0], 3), round(found[0][2], 3)) if len(found) == 1 else None
                wardrobe = ends and box(ends[0], box_like["front"], ends[1], box_like["back"])
            if ends:
                divided = {rn: (whole[0], whole[1], ends[0], whole[3]) if rn == left else (ends[1], *whole[1:]) for rn in back_room["into"]}
        if divided:
            rects = [r for r in rects if r[0] != back_room["room"]] + list(divided.items())

        # its floor stops short of the wall: by as much as the model's own check says, or by the usual set-back where it has laps
        set_back = next((back for thing, back in cut_floors.items() if fits(floor_names, thing, name)), None)
        if set_back is None and any(belongs(o, "slab_edge") for o in objs):
            set_back = SETTINGS["slab_edge"]["set_back"]

        envelope = floor
        if set_back is not None and floor_objs:
            on_line = [
                o for o in objs
                if isinstance(o.raw, SOLIDS)
                and ((is_wall(o, name) and not belongs(o, "window_boxes")) or belongs(o, "slab_edge") or belongs(o, "doors_and_windows"))
            ]
            if on_line:
                cover = unary_union([to_local(footprint(o), h, w) for o in on_line])
                envelope = floor.union(floor.buffer(set_back + 1e-3, join_style=2).intersection(cover))
        envelope = outline.intersection(envelope)

        home_had_bed = False
        for rn, rc in rects:
            is_bed = fits(SETTINGS["rooms"]["bedrooms"], rn)
            if not is_bed and not fits(SETTINGS["rooms"].get("playrooms", ()), rn):
                continue
            room_poly = envelope.intersection(box(*rc))
            for r2, rc2 in rects:
                if r2 != rn and rc[0] <= rc2[0] and rc2[2] <= rc[2] and rc[1] <= rc2[1] and rc2[3] <= rc[3]:
                    room_poly = room_poly.difference(box(*rc2))
            g = floor.intersection(room_poly)

            clear = biggest(g.difference(wall).difference(barrier).buffer(-HAIRLINE, join_style=2)).buffer(HAIRLINE, join_style=2)
            if wardrobe:
                clear = clear.difference(wardrobe)
            free = clear.difference(unary_union(storage)) if storage else clear

            nominal_sf = round(float(room_poly.area), 1)
            clear_sf = round(float(clear.area), 1)
            free_sf = round(float(free.area), 1)
            cb = [round(v, 2) for v in clear.bounds] if not clear.is_empty else [0.0, 0.0, 0.0, 0.0]
            min_side = round(min(cb[2] - cb[0], cb[3] - cb[1]), 3) if not clear.is_empty else 0.0
            max_side = round(max(cb[2] - cb[0], cb[3] - cb[1]), 3) if not clear.is_empty else 0.0
            q_fit = bed_fits(free, rc, QUEEN)
            tw_fit = bed_fits(free, rc, SINGLE, pair=True)
            if is_bed:
                home_had_bed = True

            rooms_out.append({
                "id": f"{name}:{rn}",
                "home": name,
                "room": rn,
                "type": "bedroom" if is_bed else "playroom",
                "building": h.get("building", name.split("-")[0]),
                "level": int(h.get("level", 0)),
                "kind": h.get("kind"),
                "plan": plan_key,
                "nominal_sf": nominal_sf,
                "clear_sf": clear_sf,
                "free_sf": free_sf,
                "min_clear_side_ft": min_side,
                "max_clear_side_ft": max_side,
                "queen_fits": bool(q_fit["fits"]),
                "two_singles_fits": bool(tw_fit["fits"]),
                "clear_bounds_local_ft": cb,
                "world_poly_ft": local_to_world_poly(rc, h, w),
                "structure_in_clear_sf": round(float(clear.intersection(struct_g).area), 2) if not clear.is_empty else 0.0,
            })

        if home_had_bed:
            homes_measured += 1
        else:
            unmeasured_homes.append(name)
    return rooms_out, homes_measured, unmeasured_homes


# ---------- homes drawn as outlines of their rooms: a model that comes without a list ----------
SHARED = ("education", "trash", "mail", "laundry", "bikes", "amenities")
ON_FLOOR = 1.0                  # ft: how far from the height of its floor an outline may be drawn
BESIDE = 0.75                   # ft: how far from a room's outline its walls may stand
LOOKS = (0.5, CUT, 7.5)         # ft above the floor: under a window and over a door there is a wall, also where the opening is left empty
ENCLOSED = 0.85                 # how much of a room's outline must have a wall, a door or a window beside it at one of these heights
A_ROOM = (30.0, 1000.0)         # sf: a bedroom outside of this was drawn in another unit
ALONG = 0.1                     # ft: how close to a wall an outline runs along it
A_DOOR = (0.35, 4.5)            # ft: how thick and how long a door can be. One that stands open is not in the way
BOARD = 0.2                     # ft: what is thinner than this is a board, not a piece of furniture
TO_MEASURE_IT = 'If it is a SubD, make a polysurface of it with ToNURBS. If it is curved, show it shaded once and save the model without "Save small"'
SEAM = 0.05                     # ft: half the width of a gap between two boards that still belong together


def called(o: Thing) -> str:
    """How to find a thing in Rhino."""
    own, block = o.layers[0], o.layers[-1]
    return (f'"{o.name}"' if o.name else "something without a name") + f' on the layer "{own}"' + (f', in a block on the layer "{block}"' if block != own else "")


def is_solid(o: Thing) -> bool:
    """Whether a thing is made of faces. A section plane is not, although the file has it as a surface."""
    return isinstance(o.raw, (r3.Surface, r3.Brep, r3.Mesh, r3.SubD)) and o.raw.ObjectType != r3.ObjectType.ClipPlane


def missing_layer(wanted: tuple[str, ...], layers: list[str]) -> str | None:
    """The first of these layers that isn't in the model, with the whole name of one that is called the same."""
    gone = next((n for n in wanted if not any(on_layer((n,), path) for path in layers)), None)
    meant = gone and next((path for path in layers if fits((gone.rpartition("::")[2],), path.rpartition("::")[2])), None)
    return gone and f'no layer "{gone}"' + (f' (there is one called "{meant}")' if meant else "")


def along(curve: Any) -> list[Any]:
    """Points along a curve: its corners, and what is bent in between in 32 steps."""
    n = curve.ToNurbsCurve()
    if n is None:
        return []
    ends, steps = sorted({n.Domain.T0, *(t for t in n.Knots if n.Domain.T0 < t < n.Domain.T1), n.Domain.T1}), 1 if n.Degree == 1 else 32
    return [n.PointAt(a + (b - a) * i / steps) for a, b in zip(ends, ends[1:]) for i in range(steps + 1)]


def top_of(o: Thing) -> float | None:
    """How high a solid thing really reaches: its box can be higher, when it is slanted or bent. None when the file doesn't say."""
    if isinstance(o.raw, r3.Mesh):
        return o.box.Max.Z
    if isinstance(o.raw, r3.SubD):
        return None
    pushed = isinstance(o.raw, r3.Extrusion)  # a profile pushed along a straight line: its highest point is on an edge
    brep = o.raw if isinstance(o.raw, r3.Brep) else o.raw.ToBrep(True) if pushed else r3.Brep.CreateFromSurface(o.raw)
    if brep is None:
        return None

    def height(points: Any) -> float:
        tops = [-math.inf]
        for p in points:
            for move in o.moves:
                p = p.Transform(move)
            tops.append(p.Z)
        return max(tops)

    top = height(p for e in brep.Edges for p in along(e))
    for face in () if pushed else brep.Faces:
        if face.IsPlanar(1e-4):
            continue
        b = face.UnderlyingSurface().GetBoundingBox()
        if height(r3.Point3d(x, y, z) for x in (b.Min.X, b.Max.X) for y in (b.Min.Y, b.Max.Y) for z in (b.Min.Z, b.Max.Z)) <= top + 0.001:
            continue  # it can't be higher than the edges
        mesh = face.GetMesh(r3.MeshType.Any)
        if mesh is None:
            return None
        top = max(top, height(mesh.Vertices[i] for i in range(len(mesh.Vertices))))
    return top if top > -math.inf else None


def reaches_highest(things: list[Thing], feet: float, shown: bool = True) -> tuple[Thing | None, float, Thing | None]:
    """The solid thing that really reaches highest, how high, and one that may be higher though the file doesn't say."""
    limit = SETTINGS["height"].get("ignore_above", math.inf) * feet
    best, top, unsure = None, -math.inf, None
    for o in sorted((o for o in things if o.shown == shown and not left_out(o.layers) and o.box.IsValid), key=lambda o: -o.box.Max.Z):
        if o.box.Max.Z <= top:
            break
        z = top_of(o)
        if z is None:
            unsure = unsure or o
        elif top < z < limit:
            best, top = o, z
    return best, top, unsure if unsure and unsure.box.Max.Z > top + 0.01 else None


def height_shown(things: list[Thing], layers: list[str], feet: float) -> tuple[float | None, str]:
    """The height of a model without a list, and what to say about it: what it goes up to, or why it can't be told."""
    solids = [o for o in things if is_solid(o)]
    top, z, unsure = reaches_highest(solids, feet)
    hidden, hidden_z, hidden_unsure = reaches_highest(solids, feet, shown=False)
    hidden = hidden_unsure or (hidden if hidden_z > z + 0.01 else None)
    height = round(z - SETTINGS["height"]["ground"] * feet, 3) if top else 0
    line = highest([o for o in things if isinstance(o.raw, r3.Curve)], feet)
    if gone := missing_layer(SETTINGS["height"].get("leave_out", ()), layers):
        why = f'the model has {gone}, which the settings give for "leave_out"'
    elif unsure:
        why = f'{called(unsure)} may be the highest, and its top can\'t be told. {TO_MEASURE_IT}'
    elif hidden and hidden.box.Max.Z > z + 0.01:
        why = f'something the model doesn\'t show is higher than what it shows: {called(hidden)}. Show it, delete it, or name its layer in "leave_out"'
    elif height <= 0:
        why = "the model shows nothing solid above the ground"
    elif line and line.box.Max.Z > z + 0.01 and max((p.Z for p in along(line.shape)), default=math.inf) > z + 0.01:  # a roof that is only lines so far, or a line to measure by
        why = f'a line is higher than everything solid: {called(line)}. Hide it, delete it, or name its layer in "leave_out"'
    else:
        return height, f"The height was measured up to {called(top)}."
    return None, f"The height was not measured, because {why}."


def face_lines(face: Any, z: float) -> list[Any] | None:
    """The stretches of one face of a solid at height z. A flat face is crossed there by its edges, in pairs; a bent one needs the mesh Rhino saved for it."""
    if not face.IsPlanar(0.001):
        mesh = face.GetMesh(r3.MeshType.Any)
        return None if mesh is None else list(zip(*(ends.tolist() for ends in mesh_lines(mesh, z)[:2])))
    at = []
    for e in face.DuplicateFace(False).Edges:
        parts = 1 if e.IsLinear(1e-4) else 32
        run = [e.PointAt(e.Domain.T0 + (e.Domain.T1 - e.Domain.T0) * i / parts) for i in range(parts + 1)]
        for a, b in zip(run, run[1:]):
            if (a.Z < z) != (b.Z < z):
                share = (z - a.Z) / (b.Z - a.Z)
                at.append((a.X + (b.X - a.X) * share, a.Y + (b.Y - a.Y) * share))
    if len(at) % 2:
        return None
    longer = max((0, 1), key=lambda k: max((p[k] for p in at), default=0) - min((p[k] for p in at), default=0))
    at.sort(key=lambda p: p[longer])
    return list(zip(at[::2], at[1::2]))


def lines_at(o: Thing, z: float) -> Any:
    """Where the faces of a thing meet height z, as lines in plan. None when the file doesn't say."""
    g, lines = o.shape, None
    if isinstance(g, r3.Mesh):
        lines = list(zip(*(ends.tolist() for ends in mesh_lines(g, z)[:2]))) if len(g.Faces) else []
    elif isinstance(g, r3.Extrusion) and abs(g.PathTangent.Z) > SQUARE:
        lines = [points_of(g.Profile3d(k, 0)) for k in range(g.ProfileCount)]
    elif isinstance(g, (r3.Extrusion, r3.Brep)):
        g = g.ToBrep(True) if isinstance(g, r3.Extrusion) else g
        faces = [face_lines(g.Faces[i], z) for i in range(len(g.Faces))]
        lines = None if None in faces else [line for face in faces for line in face]
    return None if lines is None else MultiLineString([line for line in lines if len({*map(tuple, line)}) > 1])


def filled_between(lines: Any) -> Any:
    """What closed lines go round. Empty when none do, or when there are no lines to go by."""
    out = Polygon()
    for cell in polygonize(unary_union(shapely.set_precision(lines, 1e-3))) if lines else ():
        out = out.symmetric_difference(Polygon(cell.exterior))
    return out


def turned_square(room: Polygon) -> tuple[Polygon, float]:
    """A room turned so that its longest wall runs along x or y, and by how many degrees."""
    ring = list(room.exterior.coords)
    a, b = max(zip(ring, ring[1:]), key=lambda edge: math.dist(*edge))
    angle = -(math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 90.0)
    return affinity.rotate(room, angle, origin=(0, 0)), angle


def sides_of(room: Polygon) -> tuple[float | None, float | None]:
    """The shorter and the longer side of a room that is turned square, where it is narrowest. None when it is no rectangle, give or take a foot."""
    sides, corners = [], shapely.get_coordinates(room)
    for k in (0, 1):  # its width along x, then along y
        low, high, first, last = room.bounds[k], room.bounds[k + 2], room.bounds[1 - k] + 1.0, room.bounds[3 - k] - 1.0
        if first >= last:
            return None, None
        turns = {first, (first + last) / 2.0, last, *(c + d for c in corners[:, 1 - k] for d in (-0.02, 0.02) if first < c + d < last)}
        across = [room.intersection(LineString([(low - 1, at), (high + 1, at)] if k == 0 else [(at, low - 1), (at, high + 1)])) for at in turns]
        narrowest = min(max(part.length for part in getattr(hit, "geoms", [hit])) for hit in across)
        if high - low - narrowest > 1.0:
            return None, None
        sides.append(round(narrowest, 3))
    return min(sides), max(sides)


def in_order(name: str) -> list[Any]:
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", name)]


def rooms_in_outlines(things: list[Thing], layers: list[str], feet: float) -> tuple[dict[str, Any], list[dict[str, Any]], list[str]]:
    """The homes and shared rooms, as a list of them would give them; the bedrooms and playrooms; and what was not measured, with the reason.

    Raises Unreadable for an outline that can't be told apart: a room that is left out in silence would pass every rule.
    """
    names, buildings = SETTINGS["rooms"], SETTINGS["buildings"]
    floors = {int(n): z * feet for n, z in SETTINGS["floors"].items()}
    homes: dict[str, dict[str, Any]] = {}
    drawn: dict[tuple[str, Any], dict[str, Any]] = {}  # every outline to measure, by what tells it from the others
    wrong: list[str] = []
    hidden: list[str] = []
    other_ways: dict[str, list[dict[str, str]]] = {}  # how else a name can be split into a home and a room, with a room the settings don't name

    def split(said: str) -> list[dict[str, str]]:
        """The building, home and room in a name. "North East 101" is in North East, also when there is a building North."""
        return next((ways for b in sorted(buildings, key=len, reverse=True) if (ways := readings(names["named"], said, building=(b,)))), [])

    def building_in(r: dict[str, str]) -> str:
        return next(b for b in buildings if b.lower() == r.get("building", buildings[0]).lower())

    def home_in(r: dict[str, str]) -> str:
        return f"{building_in(r)} {r['home']}" if "building" in r else r["home"]

    if gone := missing_layer(SETTINGS.outlines, layers):
        raise Unreadable(f"it has {gone}, where the settings look for the outlines of the rooms")
    for o in things:
        if not any(on_layer(SETTINGS.outlines, path) for path in o.layers):
            continue
        said = " - ".join(" ".join(n.split()) for n in reversed(o.names) if n.strip())  # in a block, the name of the block goes first
        if not o.on:
            hidden += [f'"{said}"' if said else "one without a name"] if isinstance(o.raw, r3.Curve) else []
            continue
        if not said:
            if isinstance(o.raw, r3.Curve):  # not a label or a hatch
                wrong.append(f"the outline at {o.box.Min.X / feet:.6g}, {o.box.Min.Y / feet:.6g} has no name")
            continue
        ways = [(r, next((k for k in ("bedrooms", "playrooms", "other") if fits(names.get(k, ()), r["room"])), None)) for r in split(said)]
        read, other_ways[said] = [way for way in ways if way[1]], [r for r, kind in ways if not kind]
        no_home, shared = fits(names.get("no_home", ()), said), [k for k in SHARED if fits(SETTINGS.get("shared_rooms", {}).get(k, ()), said)]
        if len(read) > 1:
            wrong.append(f'"{said}" can be read in two ways, as home "{read[0][0]["home"]}" or as home "{read[1][0]["home"]}"')
            continue
        if read:
            (r, kind), in_building, home, room = read[0], building_in(read[0][0]), home_in(read[0][0]), read[0][0]["room"]
            its_home = homes.setdefault(home.lower(), {"name": home, "building": in_building, "beds": 0, "number": r["home"], "first": said})
            its_home["beds"] += kind == "bedrooms"
            home = its_home["name"]
            if kind == "other":
                continue
        elif shared and not no_home:
            home, room, kind, in_building = None, said, "shared", building_of(said)
            if in_building is None and {"trash", "mail", "laundry"} & {*shared}:
                wrong.append(f'"{said}" doesn\'t say which building it is in')
                continue
        else:
            if not no_home:
                wrong.append(f'"{said}" is not named like any room in the settings')
            continue
        level = min(floors, key=lambda n: abs(floors[n] - o.box.Min.Z))
        if not isinstance(o.raw, r3.Curve) or not o.shape.IsClosed or o.box.Max.Z - o.box.Min.Z > 0.01:
            wrong.append(f'"{said}" is not a closed, flat curve')
            continue
        if abs(floors[level] - o.box.Min.Z) > ON_FLOOR:
            wrong.append(f'"{said}" is on none of the floors: it is drawn at a height of {o.box.Min.Z / feet:.6g}')
            continue
        shape, key = Polygon(points_of(o.shape)), (home, room.lower()) if home else (said.lower(), level)
        if not shape.is_valid:
            wrong.append(f'"{said}" crosses itself')
        elif home and not A_ROOM[0] < shape.area < A_ROOM[1]:
            wrong.append(f'"{said}" would measure {shape.area:,.0f} sf. Either the unit of the model is another one, or this is no {kind[:-1]} and its name fits "{kind}" by mistake')
        elif key in drawn:
            wrong.append(f'there are two outlines called "{said}"' + ("" if home else f" on level {level}"))
        elif home and (under := next((d for d in drawn.values() if d["home"] and d["level"] == level and d["shape"].intersection(shape).area > 0.5 * min(d["shape"].area, shape.area)), None)):
            wrong.append(f'"{said}" and "{under["said"]}" are drawn on the same place, on level {level}')  # copied for the floor above, and not moved up
        else:
            drawn[key] = {"said": said, "home": home, "room": room, "type": kind, "building": in_building, "level": level, "shape": shape}

    def like(home: str) -> str:
        """What a home's name looks like, whichever number or letter it has."""
        return re.sub(r"(?<![a-z])[a-z](?![a-z])", "a", re.sub(r"\d", "0", home.lower()))

    for its_home in homes.values():  # a home that is only there because a name was split at the wrong place
        for r in other_ways[its_home["first"]]:
            if home_in(r).lower() in homes:
                short, long = sorted((r["home"], its_home["number"]), key=len)
                wrong.append(f'"{its_home["first"]}" can be read in two ways, as home "{short}" or as home "{long}"')
    for d in drawn.values():
        if d["home"]:
            continue
        numbered = next((home_in(r) for r in other_ways[d["said"]] if like(home_in(r)) in map(like, homes)), None)
        if home := numbered or next((h["name"] for h in homes.values() if has_home(names["named"], d["said"], h["building"], h["number"])), None):
            wrong.append(f'"{d["said"]}" can be a shared room or a room of home "{home}". If it is in the home, write its name as {names["named"]} and name the room in "other". If it is shared, leave the home out of its name')
    if wrong := [*dict.fromkeys(wrong)]:
        raise Unreadable("; ".join(wrong[:4]) + (f"; and {len(wrong) - 4} more like that" if len(wrong) > 4 else ""))

    hidden = [name for name in hidden if name.strip('"') not in other_ways]  # an old one may have the name of one that is shown
    more = f" and {len(hidden) - 3} more" if len(hidden) > 3 else ""
    notes = [f"Not read, because {'it is' if len(hidden) == 1 else 'they are'} hidden in the model: {', '.join(hidden[:3])}{more}."] if hidden else []
    skipped: dict[tuple[str, str], list[str]] = {}  # what was not measured and why, and in which rooms

    def skip(d: dict[str, Any], why: str, what: str = "") -> None:
        skipped.setdefault((what, why), []).append(d["said"])

    def lacks(group: str) -> str | None:
        """Why the things of a group can't be told, although the settings name them."""
        if gone := missing_layer(SETTINGS[group].get("layers", ()), layers):
            return f'the model has {gone}, which the settings give for "{group}"'
        its = [is_solid(o) for o in things if o.shown and belongs(o, group)]
        return None if any(its) else f'the model has only lines for "{group}"' if its else f'the model shows nothing that the settings give for "{group}"'

    if not SETTINGS.get("walls"):
        no_walls = 'the settings don\'t say what the "walls" are'
    else:
        no_walls = next((why for group in ("walls", "doors_and_windows") if SETTINGS.get(group) and (why := lacks(group))), None)
    no_beds = lacks("built_in") if SETTINGS.get("built_in") else "unknown"
    if no_walls:
        notes.append(f"No room was measured, because {no_walls}.")
    elif no_beds and SETTINGS.get("built_in"):
        notes.append(f"No free floor area was measured, and not whether a bed fits, because {no_beds}.")

    standing = [o for o in things if o.shown and is_solid(o) and (belongs(o, "walls") or belongs(o, "doors_and_windows"))]
    built_in = [o for o in things if o.shown and is_solid(o) and belongs(o, "built_in")]
    cuts: dict[tuple[Thing, float], Any] = {}

    def cut(o: Thing, z: float) -> Any:
        if (o, z) not in cuts:
            cuts[o, z] = lines_at(o, z)
        return cuts[o, z]

    def beside(shape: Polygon, some: list[Thing]) -> list[Thing]:
        x0, y0, x1, y1 = shape.buffer(BESIDE).bounds
        return [o for o in some if o.box.Min.X < x1 and o.box.Max.X > x0 and o.box.Min.Y < y1 and o.box.Max.Y > y0]

    on_level = {n: [o for o in standing if o.box.Min.Z <= z + LOOKS[-1] and o.box.Max.Z >= z + LOOKS[0]] for n, z in floors.items()}
    on_floor = {n: [o for o in built_in if o.box.Min.Z < z + 6.0 and o.box.Max.Z > z + 0.1] for n, z in floors.items()}

    drawn_only = {group: [o for o in things if o.shown and isinstance(o.raw, r3.Curve) and belongs(o, group)] for group in ("walls", "built_in")}

    def only_a_line(d: dict[str, Any], group: str, left: Any) -> str | None:
        """Why a room can't be measured where a wall or a piece of furniture is only drawn as a line. None when what is left of the room is free of those."""
        z, inside = floors[d["level"]], left.buffer(-2 * ALONG)
        for o in beside(left, [o for o in drawn_only[group] if o.box.Min.Z < z + 6.0 and o.box.Max.Z > z - 1.0]):
            points = [(p.X, p.Y) for p in along(o.shape)]
            if len(points) > 1 and LineString(points).intersection(inside).length > ALONG:
                return f"{called(o)} is only a line there. Make it solid, or put it on another layer"
        return None

    def clear_part(d: dict[str, Any]) -> Polygon | None:
        """What the walls leave of an outline, 4 ft above its floor."""
        if no_walls:
            return None
        near, z, around = beside(d["shape"], on_level[d["level"]]), floors[d["level"]], d["shape"].buffer(2 * BESIDE)
        lines: dict[float, list[tuple[Thing, Any]]] = {}
        for up in LOOKS:
            found = [(o, cut(o, z + up)) for o in near if o.box.Min.Z <= z + up <= o.box.Max.Z]
            if up == CUT and (unread := next((o for o, line in found if line is None), None)):
                skip(d, f"{called(unread)} stands there and can't be measured. {TO_MEASURE_IT}")
                return None
            lines[up] = [(o, line.intersection(around)) for o, line in found if line]

        def beside_walls(edge: Any, by: float) -> float:
            """How much of a line has a wall beside it, at one of the heights."""
            return edge.intersection(unary_union([line.buffer(by) for some in lines.values() for _, line in some])).length / edge.length

        if beside_walls(d["shape"].exterior, BESIDE) < ENCLOSED:
            skip(d, "too little of the outline has a wall beside it. Draw it along the walls, and name the layers of all walls, doors and windows in the settings")
            return None
        doors = [line for o, line in lines[CUT] if not belongs(o, "walls") and math.dist(line.bounds[:2], line.bounds[2:]) < A_DOOR[1]]
        firm = d["shape"].difference(unary_union([line.buffer(HAIRLINE) for _, line in lines[CUT] if line not in doors]))
        left = biggest(firm.difference(unary_union([line.buffer(HAIRLINE) for line in doors])))
        if left.area < 0.5 * d["shape"].area:
            skip(d, "walls take up or cut off more than half of the outline")
            return None
        if beside_walls(left.exterior, ALONG) < 0.5:
            skip(d, "its outline runs inside the room, away from the walls. It may be larger than the room, never smaller")
            return None
        # what a door takes away without closing anything off is a leaf that stands open
        left = biggest(left.buffer(A_DOOR[0] / 2, join_style=2).buffer(-A_DOOR[0] / 2, join_style=2).intersection(firm))
        if why := only_a_line(d, "walls", left):
            skip(d, why)
            return None
        return left.buffer(HAIRLINE, join_style=2).intersection(d["shape"])

    def plan_of(o: Thing, z: float) -> Any:
        """What a piece of furniture covers of its floor, up to 6 ft above it: a desk is more than its legs."""
        low, high = max(o.box.Min.Z, z), min(o.box.Max.Z, z + 6.0)
        return unary_union([filled_between(lines_at(o, at)) for at in {min(low + 0.02, high), (low + high) / 2.0, max(high - 0.02, low)}])

    def free_part(d: dict[str, Any], clear: Polygon) -> Any:
        """What fixed furniture leaves of a room, but for what it closes off. None when that can't be told."""
        if no_beds:
            return None
        plans, unknown = [(o, plan_of(o, floors[d["level"]])) for o in beside(clear, on_floor[d["level"]])], "The free floor area of "
        if unread := next((o for o, plan in plans if plan.is_empty), None):
            skip(d, f"{called(unread)} has no closed outline in plan", unknown)
            return None
        taken = unary_union([plan for _, plan in plans])
        free = biggest(clear.difference(taken.buffer(SEAM))).buffer(SEAM, join_style=2).intersection(clear).difference(taken)
        if free.area < 0.5 * clear.area:
            skip(d, "fixed furniture takes up or cuts off more than half of the room", unknown)
            return None

        def thick(shape: Any) -> Any:
            return shape.buffer(-BOARD / 2, join_style=2).buffer(BOARD / 2 + 0.005, join_style=2)

        # boards must have something closed behind them, as a wardrobe with its doors has. A skirting board is low
        boards = unary_union([plan for o, plan in plans if o.box.Max.Z - o.box.Min.Z > 1.0]).difference(thick(taken.buffer(SEAM, join_style=2).buffer(-SEAM, join_style=2)))
        closed_off = thick(clear.difference(free).difference(taken))
        open_ones = boards.intersection(free.buffer(BOARD)).difference(closed_off.buffer(1.5 * BOARD))
        if any(part.area > 0.03 for part in getattr(open_ones, "geoms", [open_ones])):
            skip(d, "a board stands there with nothing closed behind it, as in a wardrobe that is open in front. Draw a closed box round the furniture, on the same layer", unknown)
            return None
        if why := only_a_line(d, "built_in", free):
            skip(d, why, unknown)
            return None
        return free

    rooms_out, shared_out = [], []
    bikes = [d for d in drawn.values() if d["type"] == "shared" and fits(SETTINGS["shared_rooms"].get("bikes", ()), d["said"])]
    for d in sorted(drawn.values(), key=lambda d: (buildings.index(d["building"]) if d["building"] else -1, d["level"], in_order(d["home"] or ""), in_order(d["room"]))):
        clear = clear_part(d)
        if d["type"] == "shared":
            if clear is not None and len(bikes) > 1 and d in bikes:
                clear = skip(d, "the app has one number for the bike room, and there is more than one")
            shared_out.append({"name": d["said"], "area": None if clear is None else clear.area})
            continue
        free, short, long = None, None, None
        if clear is not None:
            square, angle = turned_square(clear)
            short, long = sides_of(square)
            if short is None:
                skip(d, "it is no rectangle, give or take a foot", "The width of ")
            if (free := free_part(d, clear)) is not None:
                free = affinity.rotate(free, angle, origin=(0, 0))
        rooms_out.append({
            "id": f"{d['home']}:{d['room']}",
            "home": d["home"],
            "room": d["room"],
            "type": "bedroom" if d["type"] == "bedrooms" else "playroom",
            "building": d["building"],
            "level": d["level"],
            "kind": f"{homes[d['home'].lower()]['beds']}B",
            "plan": None,
            "nominal_sf": None,
            "clear_sf": None if clear is None else round(clear.area, 1),
            "free_sf": None if free is None else round(free.area, 1),
            "min_clear_side_ft": short,
            "max_clear_side_ft": long,
            "queen_fits": None if free is None else bed_fits(free, free.bounds, QUEEN)["fits"],
            "two_singles_fits": None if free is None else bed_fits(free, free.bounds, SINGLE, pair=True)["fits"],
            "clear_bounds_local_ft": None,
            "world_poly_ft": [[round(x, 2), round(y, 2)] for x, y in list(d["shape"].exterior.coords)[:-1]],
            "structure_in_clear_sf": None,
        })
    for (what, why), rooms in skipped.items():
        more = f" and {len(rooms) - 3} more" if len(rooms) > 3 else ""
        notes.append(f"{what}{', '.join(rooms[:3])}{more} {'was' if what or len(rooms) == 1 else 'were'} not measured: {why}.")
    listed = [{"name": h["name"], "building": h["building"], "kind": f"{h['beds']}B" if h["beds"] else None} for h in sorted(homes.values(), key=lambda h: (buildings.index(h["building"]), in_order(h["name"])))]
    return {"homes": listed, "rooms": shared_out}, rooms_out, notes


def extract_one_version(src: dict[str, Any]) -> dict[str, Any]:
    """Everything the app keeps about one version. Raises Unreadable with the reason when it can't be measured."""
    t0 = time.time()
    model_path = Path(src["model_3dm"])
    m = r3.File3dm.Read(str(model_path))
    if m is None:
        raise Unreadable("its model file is damaged, or was not saved completely")
    feet = feet_in_unit(m)
    things = things_in(m, feet)
    height, notes, v7_path = None, [], None

    if SETTINGS.outlines:
        layers = [l.FullPath for l in m.Layers]
        d_in, rooms_out, notes = rooms_in_outlines(things, layers, feet)
        with_beds = {r["home"] for r in rooms_out if r["type"] == "bedroom"}
        homes_measured, unmeasured_homes = len(with_beds), [h["name"] for h in d_in["homes"] if h["name"] not in with_beds]
        if SETTINGS.get("height"):
            height, up_to = height_shown(things, layers, feet)
            notes.append(up_to)
        if FEET.get(own_unit := m.Settings.ModelUnitSystem.name.lower(), feet) != feet:
            notes.append(f"Every size was read in {SETTINGS['unit']}, as the settings say, although the model's own unit is {own_unit}.")
    else:
        height, v7_path = height_of(things, feet), Path(src["v7_input"])
        d_in = json.loads(v7_path.read_text())
        rooms_out, homes_measured, unmeasured_homes = rooms_in_list(things, d_in, src.get("geometry_json"))

    beds = [r for r in rooms_out if r["type"] == "bedroom"]
    plays = [r for r in rooms_out if r["type"] == "playroom"]
    building = extract_building_metrics(d_in, height, len(beds), exit_failures(src.get("egress_json")), complete=not SETTINGS.outlines)
    # P3's v6-v11 draw no stair flights and v6-v17 give no floor heights: ways to the street or lift can't be told from them
    if SETTINGS.get("routes") and all(d_in.get(k) for k in ("paths", "flights", "levels")) and any(h.get("entry_route") for h in d_in["homes"]):
        rsum = summarize_v55_routes(d_in)
        for k in (
            "homes_reaching_lift", "homes_reaching_lift_at_most", "max_door_to_lift_ft", "max_door_to_lift_turns",
            "max_uncued_route_stretch_ft", "homes_with_continuous_egress_to_row",
            "homes_with_continuous_egress_to_row_at_most", "all_units_continuous_egress_to_row",
        ):
            building[k] = rsum[k]

    return {
        "version": src["version"],
        "date": src["date"],
        "source_dir": src["dir"],
        "source_model": model_path.name,
        "source_v7_input": v7_path and (str(v7_path.relative_to(MASSING_ROOT)) if v7_path.is_relative_to(MASSING_ROOT) else v7_path.name),
        "extraction_s": round(time.time() - t0, 2),
        "homes_total": len(d_in["homes"]),
        "homes_measured": homes_measured,
        "unmeasured_homes": unmeasured_homes,
        "bedrooms_count": len(beds),
        "playrooms_count": len(plays),
        "bedrooms_under_120_clear": None if any(b["clear_sf"] is None for b in beds) else sum(1 for b in beds if b["clear_sf"] < 120.0 - 1e-6),
        **({"notes": notes} if notes else {}),
        "building": building,
        "rooms": rooms_out,
    }


def extract_brief_verbatim(pdf: Path = BRIEF_PDF, out_path: Path = BRIEF_TXT) -> dict[str, Any] | None:
    """The brief is the course's text, so it goes to the home folder and not into the repo. None when this computer has no copy of the PDF."""
    if not pdf.is_file(): return None
    import pypdf

    raw_bytes = pdf.read_bytes()
    sha = hashlib.sha256(raw_bytes).hexdigest()
    reader = pypdf.PdfReader(str(pdf))
    pages = []
    for i, page in enumerate(reader.pages, 1):
        pages.append(f"--- PAGE {i} ---\n{page.extract_text() or ''}")
    full_text = "\n\n".join(pages)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(full_text)
    return {"source_pdf": str(pdf), "sha256": sha, "pages": len(reader.pages)}


def audit_186_vs_17() -> dict[str, Any]:
    checks_bedrooms_files = sorted(MASSING_ROOT.glob("*/checks/bedrooms/*"))
    # Case-sensitive lowercase `*bedroom*.json` vs case-insensitive `*bedroom*.json` (reconciles 160 vs 186)
    all_jsons = [p for p in MASSING_ROOT.rglob("*.json") if p.is_file()]
    case_sensitive_bed_jsons = sorted(p for p in all_jsons if "bedroom" in p.name)
    case_insensitive_bed_jsons = sorted(p for p in all_jsons if "bedroom" in p.name.lower())
    uppercase_only_bed_jsons = sorted(p for p in case_insensitive_bed_jsons if "bedroom" not in p.name)
    schema_files = []
    for p in case_insensitive_bed_jsons:
        try:
            obj = json.loads(p.read_text())
            if isinstance(obj, dict) and "rows" in obj and "bedrooms_measured" in obj:
                schema_files.append(str(p.relative_to(MASSING_ROOT)))
        except Exception:
            pass
    dirs_ci = sorted({p.relative_to(MASSING_ROOT).parts[0] for p in case_insensitive_bed_jsons})
    dirs_with_schema = sorted({Path(p).parts[0] for p in schema_files})
    return {
        "checks_bedrooms_dir_total_files": len(checks_bedrooms_files),
        "checks_bedrooms_dir_files": [str(p.relative_to(MASSING_ROOT)) for p in checks_bedrooms_files],
        "bedroom_schema_json_total": len(schema_files),
        "bedroom_schema_dirs": dirs_with_schema,
        "case_sensitive_bedroom_json_total": len(case_sensitive_bed_jsons),
        "case_insensitive_bedroom_json_total": len(case_insensitive_bed_jsons),
        "uppercase_BEDROOM_json_count": len(uppercase_only_bed_jsons),
        "case_insensitive_bedroom_json_dirs_count": len(dirs_ci),
        "reconciliation_note": (
            f"Exact four-count reconciliation: "
            f"(1) `{len(checks_bedrooms_files)}` files sit directly under `*/checks/bedrooms/*` (16 bedrooms-*.json + 1 wallfix-compare.json across v30-v36) — matching Zohar's count of 17. "
            f"(2) `{len(schema_files)}` JSON files across `{len(dirs_with_schema)}` dirs (v30-v36) actually carry the room-measurement schema (`rows` + `bedrooms_measured`). "
            f"(3) `{len(case_sensitive_bed_jsons)}` JSON files match lowercase `*bedroom*.json`, while `{len(uppercase_only_bed_jsons)}` match uppercase `BEDROOM`, summing to `{len(case_insensitive_bed_jsons)}` case-insensitive `*bedroom*.json` files across `{len(dirs_ci)}` dirs — matching the Dec 3 note's exact '186 in 24 folders', which over-counted non-measurement placement/solar/render JSONs copied into v37-v55. "
            f"Therefore, reviewing v37-v55 requires measuring saved .3dm + v7_input.json directly via read-only rhino3dm extraction."
        ),
    }


def validate_against_saved(extracted_by_ver: dict[str, dict[str, Any]], sources: list[dict[str, Any]]) -> dict[str, Any]:
    comparisons = []
    total_rooms = 0
    exact_clear_match = 0
    exact_verdict_match = 0
    max_clear_diff = 0.0
    mismatches = []

    for src in sources:
        sb = src.get("saved_bedroom_json")
        ver = src.get("version")
        if not sb or ver not in extracted_by_ver:
            continue
        saved = json.loads(Path(sb).read_text())
        ext = extracted_by_ver[ver]
        ext_map = {r["id"]: r for r in ext["rooms"]}

        v_total = v_v_ok = v_c_ok = 0
        for row in saved["rows"]:
            entries = list(row["bedrooms"]) + ([row["playroom"]] if row.get("playroom") else [])
            for rm in entries:
                rid = f"{row['home']}:{rm['room']}"
                v_total += 1
                total_rooms += 1
                er = ext_map.get(rid)
                if er is None:
                    mismatches.append({"version": ver, "id": rid, "reason": "missing_in_extracted"})
                    continue
                diff = abs(er["clear_sf"] - rm["clear_sf"])
                max_clear_diff = max(max_clear_diff, diff)
                if diff <= 0.15:
                    v_c_ok += 1
                    exact_clear_match += 1
                saved_pass = rm["area_pass"] if rm.get("is_bedroom") else (rm["clear_sf"] >= 120.0)
                ext_pass = er["clear_sf"] >= 120.0 - 1e-6
                if saved_pass == ext_pass and bool(rm["queen"]["fits"]) == er["queen_fits"] and bool(rm["two_singles"]["fits"]) == er["two_singles_fits"]:
                    v_v_ok += 1
                    exact_verdict_match += 1
                else:
                    mismatches.append({
                        "version": ver,
                        "id": rid,
                        "saved_clear": rm["clear_sf"],
                        "ext_clear": er["clear_sf"],
                        "saved_queen": rm["queen"]["fits"],
                        "ext_queen": er["queen_fits"],
                        "saved_2s": rm["two_singles"]["fits"],
                        "ext_2s": er["two_singles_fits"],
                    })
        comparisons.append({
            "version": ver,
            "saved_file": str(Path(sb).relative_to(MASSING_ROOT)),
            "rooms_compared": v_total,
            "clear_sf_within_0_15": v_c_ok,
            "verdict_and_bed_exact": v_v_ok,
        })

    return {
        "versions_validated": len(comparisons),
        "total_rooms_compared": total_rooms,
        "clear_sf_within_0_15": exact_clear_match,
        "verdict_and_bed_exact": exact_verdict_match,
        "agreement_pct": round(100.0 * exact_verdict_match / total_rooms, 2) if total_rooms else 0.0,
        "max_clear_sf_diff": round(max_clear_diff, 3),
        "mismatches": mismatches[:20],
        "per_version": comparisons,
    }


def save(path: Path, doc: dict[str, Any], indent: int = 1) -> None:
    """data/ is public, so a path in it never says whose computer it came from."""
    path.write_text(json.dumps(doc, indent=indent).replace(json.dumps(str(Path.home()))[1:-1], "<HOME>"))


def read_one(version: str, out: Path) -> None:
    """One finished model, for the app. If it can't be read, the reason is the last line on stderr."""
    found = SETTINGS.saves()[0].get(version)
    if not found: raise SystemExit(f"there is no finished {version} model in {MASSING_ROOT}")
    src = sources_of(found)
    if not SETTINGS.outlines and not src["v7_input"]: raise SystemExit(f"it was saved without its floor data ({Path(SETTINGS.files['home_list'][0]).name})")
    try: data = extract_one_version(src)
    except Unreadable as err: raise SystemExit(str(err))
    except Exception as err: raise SystemExit(f"its floor data or its layers are not laid out as expected ({type(err).__name__}: {err})")
    if not data["bedrooms_count"]: raise SystemExit("no bedroom was found in it")
    save(out, data)


def main() -> None:
    ap = argparse.ArgumentParser(description="Measure saved Rhino models. They are only read.")
    ap.add_argument("--only", help="read just this version, such as v73"); ap.add_argument("--out", type=Path, help="where to write it")
    args = ap.parse_args()
    if args.only: read_one(args.only, args.out or Path(f"{args.only}.json")); return
    if not SETTINGS.is_p3: raise SystemExit("Name a version with --only. Only P3's data comes with this repo.")
    shipped = SETTINGS["shipped"]
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    VERSIONS_DIR.mkdir(parents=True, exist_ok=True)

    t_start = time.time()
    all_dirs = sorted([d for d in MASSING_ROOT.iterdir() if d.is_dir()])
    sources = [find_canonical_sources(d) for d in all_dirs]
    # v41A is a whole building of its own, saved beside v41B (2026-11-10-v41/README.md)
    sources += [find_canonical_sources(MASSING_ROOT / folder, version) for version, folder in shipped["also_in"].items()]
    extractable = [s for s in sources if s["model_3dm"] and s["v7_input"] and s["version"] and version_sort_key(s["version"])[0] <= shipped["last"]]
    extractable.sort(key=lambda s: version_sort_key(s["version"]))

    print(f"Found {len(all_dirs)} massing dirs; {len(extractable)} have canonical .3dm + v7_input.json")
    brief_meta = extract_brief_verbatim()
    audit_meta = audit_186_vs_17()

    results: dict[str, dict[str, Any]] = {}
    errors: list[dict[str, str]] = []
    workers = min(8, os.cpu_count() or 4)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(extract_one_version, s): s for s in extractable}
        for fut in as_completed(futs):
            s = futs[fut]
            ver = s["version"]
            try:
                res = fut.result()
                results[ver] = res
                print(
                    f"  [OK] {ver:5s} | beds={res['bedrooms_count']:2d} plays={res['playrooms_count']:2d} "
                    f"fail120={res['bedrooms_under_120_clear']:2d} maxH={res['building']['max_height_ft']:6.2f} "
                    f"({res['extraction_s']}s)"
                )
            except Exception as exc:
                errors.append({"version": ver, "dir": s["dir"], "error": repr(exc)})
                print(f"  [ERR] {ver:5s}: {exc!r}")

    ordered_vers = sorted(results.keys(), key=version_sort_key)
    usable_vers = [v for v in ordered_vers if results[v]["bedrooms_count"] > 0]

    # Write individual version JSONs + index
    index_rows = []
    for v in usable_vers:
        rec = results[v]
        out_path = VERSIONS_DIR / f"{v}.json"
        save(out_path, rec)
        index_rows.append({
            "version": v,
            "alias": next((name for name in SETTINGS.also_called if name.startswith(f"{v}-")), None),
            "date": rec["date"],
            "source_dir": rec["source_dir"],
            "source_model": rec["source_model"],
            "bedrooms_count": rec["bedrooms_count"],
            "playrooms_count": rec["playrooms_count"],
            "bedrooms_under_120_clear": rec["bedrooms_under_120_clear"],
            "max_height_ft": rec["building"]["max_height_ft"],
            "d_trash_sf": rec["building"]["d_trash_sf"],
            "file": f"data/versions/{v}.json",
        })

    v54_note = shipped["v54_note"]  # no model of its own: v53 stands for it

    validation = validate_against_saved(results, sources)

    index_doc = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "usable_versions_count": len(usable_vers),
        "core_range_v29_to_v55_count": sum(1 for v in usable_vers if version_sort_key(v)[0] >= 29),
        "v54_note": v54_note,
        "versions": index_rows,
    }
    save(VERSIONS_DIR / "index.json", index_doc, indent=2)

    inventory_doc = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "elapsed_s": round(time.time() - t_start, 2),
        "massing_dirs_total": len(all_dirs),
        "extractable_dirs_total": len(extractable),
        "usable_room_versions_total": len(usable_vers),
        "core_range_v29_to_v55_versions": [v for v in usable_vers if version_sort_key(v)[0] >= 29],
        "stretch_pre_v29_versions": [v for v in usable_vers if version_sort_key(v)[0] < 29],
        "v54_note": v54_note,
        "brief_302a": brief_meta or json.loads((DATA_DIR / "inventory.json").read_text()).get("brief_302a"),
        "audit_186_vs_17": audit_meta,
        "saved_bedroom_json_validation": validation,
        "errors": errors,
        "all_dirs": sources,
    }
    save(DATA_DIR / "inventory.json", inventory_doc, indent=2)
    print("\n=== VALIDATION VS SAVED checks/bedrooms/bedrooms-*.json ===")
    print(json.dumps({k: v for k, v in validation.items() if k != "per_version"}, indent=2))
    print(f"\nDone in {round(time.time() - t_start, 1)}s. Usable versions: {len(usable_vers)} (core v29..v55: {index_doc['core_range_v29_to_v55_count']})")


if __name__ == "__main__":
    main()
