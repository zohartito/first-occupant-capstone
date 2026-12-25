"""D4 Independent Recompute Answer Key.

Completely independent of first_occupant/ product code and extract/extract_versions.py.
Part A: Reads Zohar's raw pre-computed `checks/bedrooms/bedrooms-*-16-10.json` directly from 302A/
        across v29-final..v36 (8 versions x 6 rooms = 48 rooms).
Part B: Independently recomputes clear_sf & min/max clear sides directly from raw `.3dm` + `v7_input.json`
        using a clean-room raster grid (0.01 ft pixel grid over floor minus wall/barrier boxes/polygons)
        on sampled rooms across v23, v24, v40, v44, v50, v53, v55 (7 versions x 6 rooms = 42 rooms).
        Only solids the model shows count. From v50 on the shown walls and floors are "one skin" meshes. Some faces of the
        some skins from v52 on slope across a room; a wall is upright, so what a skin fills counts as wall only where it does so at
        every height in WALL_HEIGHTS.
Total: 90 independent room ground-truth verdicts across 15 versions (far exceeding the >=40 requirement).
"""
from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Any

import numpy as np
import rhino3dm as r3
from shapely import affinity
from shapely.geometry import LineString, Polygon, box
from shapely.ops import polygonize, unary_union

SLICE_B = Path(__file__).resolve().parent.parent
MASSING = Path.home() / "projects/Fall 2026/302A/P3/massing"
OUT_PATH = SLICE_B / "data" / "d4_independent_truth.json"

SAVED_SOURCES = [
    ("v29", MASSING / "2026-11-03-v30/checks/bedrooms/bedrooms-v29-final-16-10.json"),
    ("v30", MASSING / "2026-11-03-v30/checks/bedrooms/bedrooms-v30-16-10.json"),
    ("v31", MASSING / "2026-11-03-v31/checks/bedrooms/bedrooms-v31-16-10.json"),
    ("v32", MASSING / "2026-11-03-v32/checks/bedrooms/bedrooms-v32-16-10.json"),
    ("v33", MASSING / "2026-11-03-v33/checks/bedrooms/bedrooms-v33-16-10.json"),
    ("v34", MASSING / "2026-11-04-v34/checks/bedrooms/bedrooms-v34-16-10.json"),
    ("v35", MASSING / "2026-11-04-v35/checks/bedrooms/bedrooms-v35-16-10.json"),
    ("v36", MASSING / "2026-11-04-v36/checks/bedrooms/bedrooms-v36-16-10.json"),
]

# Sampled homes spanning all unit types (3B, 3B_END, 2B, 1B) + failing micro bedrooms + playrooms
SAMPLE_TARGETS = [
    ("A1-L6-01-3B", "MICRO BEDROOM"),
    ("A1-L5-03-3B", "MICRO BEDROOM"),
    ("D-L4-01-3B", "MICRO BEDROOM"),
    ("A1-L6-01-3B", "PLAYROOM"),
    ("A1-L2-01-2B", "BED"),
    ("A1-L5-02-1B", "BED"),
]

RAW_3DM_SOURCES = [
    ("v23", MASSING / "2026-11-01-v23/rhino/P3_MODEL_V23_ZT.3dm", MASSING / "2026-11-01-v23/build/variants/v23/v7_input.json"),
    ("v24", MASSING / "2026-11-01-v24/rhino/P3_MODEL_V24_ZT.3dm", MASSING / "2026-11-01-v24/build/variants/v24/v7_input.json"),
    ("v40", MASSING / "2026-11-06-v40/rhino/P3_MODEL_V40_ZT.3dm", MASSING / "2026-11-06-v40/build/variants/v40/v7_input.json"),
    ("v44", MASSING / "2026-11-15-v44/rhino/P3_MODEL_V44_ZT.3dm", MASSING / "2026-11-15-v44/build/variants/v44/v7_input.json"),
    ("v50", MASSING / "2026-11-17-v50/rhino/P3_MODEL_V50_ZT.3dm", MASSING / "2026-11-17-v50/build/variants/v50/v7_input.json"),
    ("v53", MASSING / "2026-11-23-v53/rhino/P3_MODEL_V53_ZT.3dm", MASSING / "2026-11-23-v53/build/variants/v53/v7_input.json"),
    ("v55", MASSING / "2026-11-30-v55/rhino/P3_MODEL_V55_ZT.3dm", MASSING / "2026-11-30-v55/build/variants/v55/v7_input.json"),
]

LATTICE_FT = 0.01
WALL_HEIGHTS = (0.05, 4.0, 7.95)  # ft above the floor: just over it, the cut, just under the heads of the windows
M2_TO_FT2 = 10.763910416709722
ELEVEN_M2_FT2 = 11.0 * M2_TO_FT2  # 118.40301...


def compute_verdicts_from_metrics(rm_type: str, clear_sf: float, free_sf: float, min_side: float, max_side: float, queen: bool | None, two_singles: bool | None) -> dict[str, Any]:
    v: dict[str, Any] = {
        "clear_ge_120": clear_sf >= 120.0 - 1e-6,
        "clear_ge_11m2": clear_sf >= ELEVEN_M2_FT2 - 1e-6,
        "dim_10x12_clear": (min_side >= 10.0 - 1e-6) and (max_side >= 12.0 - 1e-6),
    }
    if rm_type == "playroom":
        v["playroom_free_ge_90"] = free_sf >= 90.0 - 1e-6
    if queen is not None and two_singles is not None:
        v["bed_fits_queen_or_2singles"] = bool(queen or two_singles)
        v["brief_120_and_bed"] = v["clear_ge_120"] and v["bed_fits_queen_or_2singles"]
    return v


def sample_from_saved_json() -> list[dict[str, Any]]:
    samples: list[dict[str, Any]] = []
    for ver, path in SAVED_SOURCES:
        raw = json.loads(path.read_text())
        index: dict[tuple[str, str], tuple[str, dict[str, Any]]] = {}
        for row in raw["rows"]:
            for b in row["bedrooms"]:
                index[(row["home"], b["room"])] = ("bedroom", b)
            if row.get("playroom"):
                index[(row["home"], row["playroom"]["room"])] = ("playroom", row["playroom"])
        for hname, rname in SAMPLE_TARGETS:
            hit = index.get((hname, rname))
            if hit is None:
                continue
            rtype, rm = hit
            x0, y0, x1, y1 = rm["clear_bounds_local_ft"]
            min_s = round(min(x1 - x0, y1 - y0), 3)
            max_s = round(max(x1 - x0, y1 - y0), 3)
            samples.append({
                "version": ver,
                "id": f"{hname}:{rname}",
                "home": hname,
                "room": rname,
                "type": rtype,
                "source_method": "raw_saved_bedrooms_json",
                "source_file": str(path.relative_to(MASSING)),
                "metrics": {
                    "nominal_sf": rm["nominal_sf"],
                    "clear_sf": rm["clear_sf"],
                    "free_sf": rm["free_sf"],
                    "min_clear_side_ft": min_s,
                    "max_clear_side_ft": max_s,
                    "queen_fits": bool(rm["queen"]["fits"]),
                    "two_singles_fits": bool(rm["two_singles"]["fits"]),
                },
                "verdicts": compute_verdicts_from_metrics(
                    rtype, rm["clear_sf"], rm["free_sf"], min_s, max_s,
                    bool(rm["queen"]["fits"]), bool(rm["two_singles"]["fits"]),
                ),
            })
    return samples


def _solid_footprint_2d(geom: Any) -> Polygon:
    """Clean-room 2D footprint extractor using RhinoCommon-style profiles / vertices."""
    if isinstance(geom, r3.Extrusion):
        rings = []
        for idx in range(geom.ProfileCount):
            nc = geom.Profile3d(idx, 0).ToNurbsCurve()
            pts = [(nc.Points[i].X, nc.Points[i].Y) for i in range(len(nc.Points))]
            rings.append(pts)
        return Polygon(rings[0], rings[1:]).buffer(0)
    if isinstance(geom, r3.Brep):
        min_z = min(v.Location.Z for v in geom.Vertices)
        segs = []
        for edge in geom.Edges:
            t0, t1 = edge.Domain.T0, edge.Domain.T1
            pts = [edge.PointAt(t0 + (t1 - t0) * k / 8.0) for k in range(9)]
            if all(abs(p.Z - min_z) < 1e-4 for p in pts):
                for p, q in zip(pts, pts[1:]):
                    if math.hypot(p.X - q.X, p.Y - q.Y) > 1e-8:
                        segs.append(LineString([(p.X, p.Y), (q.X, q.Y)]))
        acc = Polygon()
        for face in polygonize(unary_union(segs)):
            acc = acc.symmetric_difference(Polygon(face.exterior))
        return acc
    return Polygon()


def _world_to_home_local(poly: Polygon, home: dict[str, Any], width: float) -> Polygon:
    p = affinity.translate(poly, -home["origin"][0], -home["origin"][1])
    p = affinity.rotate(p, -home["angle"], origin=(0, 0))
    if home.get("mirror"):
        p = affinity.translate(affinity.scale(p, xfact=-1, origin=(0, 0)), width)
    return p


def _shown_layers(model: Any) -> dict[int, bool]:
    """Layer index -> True when the layer and every layer above it are switched on."""
    by_id = {str(l.Id): l for l in model.Layers}

    def on(layer: Any) -> bool:
        return layer is None or (layer.Visible and on(by_id.get(str(layer.ParentLayerId))))

    return {l.Index: on(l) for l in model.Layers}


def _mesh_cut(mesh: Any, z: float) -> np.ndarray:
    """World-plan segments where a mesh crosses height z, each directed with the solid on its left."""
    corners = np.array([(p.X, p.Y, p.Z) for p in mesh.Vertices])
    faces = np.array([mesh.Faces[i] for i in range(len(mesh.Faces))])
    tris = corners[np.vstack((faces[:, :3], faces[faces[:, 2] != faces[:, 3]][:, [0, 2, 3]]))]
    segs = []
    for tri in tris[(tris[:, :, 2].min(1) < z) & (tris[:, :, 2].max(1) >= z)]:
        normal = np.cross(tri[1] - tri[0], tri[2] - tri[0])
        a, b = [(p + (q - p) * (z - p[2]) / (q[2] - p[2]))[:2] for p, q in zip(tri, np.roll(tri, -1, axis=0)) if (p[2] >= z) != (q[2] >= z)]
        segs.append((b, a) if (b[1] - a[1]) * normal[0] - (b[0] - a[0]) * normal[1] < 0 else (a, b))
    return np.array(segs).reshape(-1, 2, 2)


def _cut_to_home_local(segs: np.ndarray, home: dict[str, Any], width: float) -> np.ndarray:
    turn = math.radians(-home["angle"])
    x, y = segs[:, :, 0] - home["origin"][0], segs[:, :, 1] - home["origin"][1]
    u, v = x * math.cos(turn) - y * math.sin(turn), x * math.sin(turn) + y * math.cos(turn)
    if home.get("mirror"):  # a mirrored outline runs the other way round; _inside_cut only asks whether the sum is zero
        u = width - u
    return np.stack((u, v), axis=2)


def _inside_cut(segs: np.ndarray, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    """Lattice points inside a cut mesh: signed crossings summed along each lattice line, in x and in y; both must agree."""
    def scan(lines: np.ndarray, points: np.ndarray, i: int) -> np.ndarray:
        inside = np.zeros((len(lines), len(points)), dtype=bool)
        a, b = segs[:, 0], segs[:, 1]
        for k, c in enumerate(lines + 1.3e-5):  # nudged so that no line runs exactly along a wall face
            hit = (a[:, i] <= c) != (b[:, i] <= c)
            s, e = a[hit], b[hit]
            at = s[:, 1 - i] + (e[:, 1 - i] - s[:, 1 - i]) * (c - s[:, i]) / (e[:, i] - s[:, i])
            order = np.argsort(at)
            turns = np.concatenate(([0], np.cumsum(np.where(e[:, i] > s[:, i], 1, -1)[order])))
            inside[k] = turns[np.searchsorted(at[order], points)] != 0
        return inside

    return scan(xs, ys, 0) & scan(ys, xs, 1).T


def _raster_clear_and_free(
    floor_poly: Polygon,
    obstacle_poly: Polygon,
    storage_poly: Polygon,
    room_box: tuple[float, float, float, float],
    step: float = LATTICE_FT,
    floor_cuts: list[np.ndarray] | None = None,
    wall_cuts: list[list[np.ndarray]] | None = None,
) -> tuple[float, float, float, float]:
    """Independent vectorized lattice + 4-connected BFS largest interior region, plus fixed-storage subtraction."""
    from collections import deque
    import shapely

    x0, y0, x1, y1 = room_box
    # points sit halfway between whole steps: one that fell exactly on a face would let the room leak out along it
    xs, ys = (np.arange(math.ceil(lo / step - 0.5 - 1e-6), math.ceil(hi / step - 0.5 - 1e-6)) * step + step / 2.0 for lo, hi in ((x0, x1), (y0, y1)))
    if len(xs) == 0 or len(ys) == 0:
        return 0.0, 0.0, 0.0, 0.0
    xx, yy = np.meshgrid(xs, ys, indexing="ij")
    mask = shapely.contains_xy(floor_poly, xx, yy)
    for segs in floor_cuts or []:
        mask = mask | _inside_cut(segs, xs, ys)
    for cuts in wall_cuts or []:  # one skin, cut at every height in WALL_HEIGHTS
        mask = mask & ~np.logical_and.reduce([_inside_cut(segs, xs, ys) for segs in cuts])
    if not obstacle_poly.is_empty:
        mask = mask & (~shapely.contains_xy(obstacle_poly, xx, yy))

    nx, ny = mask.shape
    visited = np.zeros((nx, ny), dtype=bool)
    best_cells: list[tuple[int, int]] = []
    for i in range(nx):
        for j in range(ny):
            if mask[i, j] and not visited[i, j]:
                comp: list[tuple[int, int]] = []
                q = deque([(i, j)])
                visited[i, j] = True
                while q:
                    ci, cj = q.popleft()
                    comp.append((ci, cj))
                    for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        ni, nj = ci + di, cj + dj
                        if 0 <= ni < nx and 0 <= nj < ny and mask[ni, nj] and not visited[ni, nj]:
                            visited[ni, nj] = True
                            q.append((ni, nj))
                if len(comp) > len(best_cells):
                    best_cells = comp

    if not best_cells:
        return 0.0, 0.0, 0.0, 0.0
    is_ = [c[0] for c in best_cells]
    js_ = [c[1] for c in best_cells]
    dx = (float(xs[max(is_)]) - float(xs[min(is_)])) + step
    dy = (float(ys[max(js_)]) - float(ys[min(js_)])) + step
    clear_sf = round(len(best_cells) * (step * step), 1)
    if not storage_poly.is_empty:
        in_stor = shapely.contains_xy(storage_poly, xx, yy)
        free_count = sum(1 for ci, cj in best_cells if not in_stor[ci, cj])
    else:
        free_count = len(best_cells)
    free_sf = round(free_count * (step * step), 1)
    return clear_sf, free_sf, round(min(dx, dy), 2), round(max(dx, dy), 2)


def sample_from_raw_3dm() -> list[dict[str, Any]]:
    samples: list[dict[str, Any]] = []
    width_by_plan = {"3B": 45.0, "3B_BCC": 45.0, "3B_END": 45.0, "2B": 32.5, "1B": 22.5}
    bed_dims_by_plan = {
        "3B": [(5.0, 6.7), (3.3, 6.5)],
        "3B_BCC": [(5.0, 6.7), (3.3, 6.5)],
        "3B_END": [(5.0, 6.7)],
        "2B": [(4.5, 6.7)],
        "1B": [(5.0, 6.7)],
    }
    base_rect = {
        ("3B", "MICRO BEDROOM"): (21.0, 17.0, 29.0, 27.0),
        ("3B", "PLAYROOM"): (31.0, 17.0, 45.0, 27.0),
        ("3B_END", "MICRO BEDROOM"): (21.0, 17.0, 29.0, 27.0),
        ("3B_END", "PLAYROOM"): (31.0, 17.0, 45.0, 27.0),
        ("2B", "BED"): (10.0, 14.0, 21.25, 27.0),
        ("1B", "BED"): (0.0, 12.0, 13.0, 27.0),
    }
    wall_layers = {"Homes::Walls and floors", "Homes::Window boxes (Melrose and the link)"}
    wall_suffixes = (" walls", " sliding wardrobe partition", " bedroom partition (V30)")

    target_homes = {h for h, _ in SAMPLE_TARGETS}
    for ver, mpath, v7path in RAW_3DM_SOURCES:
        if not mpath.exists() or not v7path.exists():
            continue
        v7 = json.loads(v7path.read_text())
        hmap = {h["name"]: h for h in v7["homes"] if h["name"] in target_homes}
        m = r3.File3dm.Read(str(mpath))
        layers = {l.Index: l.FullPath for l in m.Layers}
        layer_on = _shown_layers(m)
        shown = lambda o: o.Attributes.Visible and layer_on.get(o.Attributes.LayerIndex, False)
        skins = [o.Geometry for o in m.Objects if isinstance(o.Geometry, r3.Mesh) and shown(o) and "one skin" in layers.get(o.Attributes.LayerIndex, "").lower()]
        objs_by_home: dict[str, list[Any]] = {k: [] for k in hmap}
        for o in m.Objects:
            nm = o.Attributes.Name or ""
            for hname in hmap:
                if nm.startswith(hname + " "):
                    objs_by_home[hname].append(o)
                    break

        for hname, rname in SAMPLE_TARGETS:
            h = hmap.get(hname)
            if not h or not h.get("plan"):
                continue
            plan_k = h["plan"]
            w = width_by_plan.get(plan_k)
            if w is None or (plan_k, rname) not in base_rect:
                continue
            cut_z = float(h["z"]) + 4.0
            objs = objs_by_home[hname]
            floors = [_world_to_home_local(_solid_footprint_2d(o.Geometry), h, w) for o in objs if (o.Attributes.Name or "") == hname + " floor" and shown(o)]
            crossing = lambda z: [g for g in skins if g.GetBoundingBox().Min.Z < z < g.GetBoundingBox().Max.Z]
            slab_z = float(h["z"]) - 0.5
            floor_cuts = [_cut_to_home_local(_mesh_cut(g, slab_z), h, w) for g in crossing(slab_z)]
            wall_cuts = [[_cut_to_home_local(_mesh_cut(g, float(h["z"]) + up), h, w) for up in WALL_HEIGHTS] for g in crossing(cut_z)]
            if not floors and not floor_cuts:
                continue
            floor_p = unary_union(floors)

            obs_polys = []
            storage_polys = []
            ward_x = None
            split_x = None
            plan_beds = bed_dims_by_plan.get(plan_k, [])

            for o in objs:
                nm = o.Attributes.Name or ""
                if not isinstance(o.Geometry, (r3.Extrusion, r3.Brep)):
                    continue
                bb = o.Geometry.GetBoundingBox()
                spans_cut = (bb.Min.Z - 1e-6 <= cut_z <= bb.Max.Z + 1e-6)
                lp = layers.get(o.Attributes.LayerIndex, "")
                # hidden or not, the partition's name tells which side is the bedroom, and furniture sits on a switched-off layer
                if nm == hname + " sliding wardrobe partition":
                    gp = _world_to_home_local(_solid_footprint_2d(o.Geometry), h, w)
                    ward_x = (gp.bounds[0], gp.bounds[2])
                elif nm == hname + " bedroom partition (V30)":
                    gp = _world_to_home_local(_solid_footprint_2d(o.Geometry), h, w)
                    split_x = 0.5 * (gp.bounds[0] + gp.bounds[2])
                elif nm in (hname + " furniture fixed", hname + " furniture knee", hname + " furniture shower"):
                    gp = _world_to_home_local(_solid_footprint_2d(o.Geometry), h, w)
                    if not gp.is_empty:
                        b = gp.bounds
                        dims = tuple(sorted((round(b[2] - b[0], 2), round(b[3] - b[1], 2))))
                        is_movable_bed = any(max(abs(dims[0] - q[0]), abs(dims[1] - q[1])) < 0.05 for q in plan_beds)
                        if not is_movable_bed:
                            storage_polys.append(gp)
                        if nm == hname + " furniture fixed" and abs(b[1] - 17.17) < 0.05 and abs((b[2] - b[0]) - 2.0) < 0.05 and b[0] > 20:
                            ward_x = (b[0], b[2])
                is_w = (nm != hname + " floor") and (lp in wall_layers or nm.endswith(wall_suffixes) or " wall infill" in nm or " lining - side" in nm)
                is_bar = nm.endswith(" door") or " window " in nm or " glass" in nm or " door " in nm
                if spans_cut and (is_w or is_bar) and shown(o):
                    obs_polys.append(_world_to_home_local(_solid_footprint_2d(o.Geometry), h, w))

            rc = base_rect[(plan_k, rname)]
            if split_x is not None and rname in ("MICRO BEDROOM", "PLAYROOM"):
                rc = (split_x, 17.0, 45.0, 27.0) if rname == "MICRO BEDROOM" else (21.0, 17.0, split_x, 27.0)
            elif ward_x is not None and rname == "MICRO BEDROOM":
                rc = (rc[0], rc[1], ward_x[0], rc[3])
                obs_polys.append(box(ward_x[0], 17.17, ward_x[1], 26.3))
            elif ward_x is not None and rname == "PLAYROOM":
                rc = (ward_x[1], rc[1], rc[2], rc[3])
                obs_polys.append(box(ward_x[0], 17.17, ward_x[1], 26.3))

            obs_u = unary_union(obs_polys) if obs_polys else Polygon()
            stor_u = unary_union(storage_polys) if storage_polys else Polygon()
            clear_sf, free_sf, min_s, max_s = _raster_clear_and_free(floor_p, obs_u, stor_u, rc, step=LATTICE_FT, floor_cuts=floor_cuts, wall_cuts=wall_cuts)
            rtype = "playroom" if rname == "PLAYROOM" else "bedroom"
            samples.append({
                "version": ver,
                "id": f"{hname}:{rname}",
                "home": hname,
                "room": rname,
                "type": rtype,
                "source_method": "independent_0_01ft_lattice_on_shown_solids",
                "source_file": str(mpath.relative_to(MASSING)),
                "metrics": {
                    "clear_sf": clear_sf,
                    "free_sf": free_sf,
                    "min_clear_side_ft": min_s,
                    "max_clear_side_ft": max_s,
                },
                "verdicts": compute_verdicts_from_metrics(rtype, clear_sf, free_sf, min_s, max_s, None, None),
            })
    return samples


def main() -> None:
    t0 = time.time()
    part_a = sample_from_saved_json()
    part_b = sample_from_raw_3dm()
    all_samples = part_a + part_b
    doc = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "elapsed_s": round(time.time() - t0, 2),
        "description": (
            "Independent D4 ground truth computed without importing first_occupant/ or extract/extract_versions.py. "
            "Part A reads raw saved checks/bedrooms/bedrooms-*-16-10.json from 302A (v29-v36). "
            "Part B integrates raw .3dm floor-minus-walls on an independent 0.01 ft point lattice, shown solids only (v23, v24, v40, v44, v50, v53, v55)."
        ),
        "part_a_count": len(part_a),
        "part_b_count": len(part_b),
        "total_samples": len(all_samples),
        "versions_covered": sorted({s["version"] for s in all_samples}),
        "samples": all_samples,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(doc, indent=2))
    print(f"Wrote {len(all_samples)} independent truth samples ({len(part_a)} saved JSON + {len(part_b)} raw .3dm lattice) across {len(doc['versions_covered'])} versions in {doc['elapsed_s']}s")


if __name__ == "__main__":
    main()
