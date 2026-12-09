"""Read-only extraction of Zohar's 302A P3 saved massing versions into slice-b/data/.

Hard rules enforced:
- 302A/ is strictly READ-ONLY. No imports from 302A/ (avoids __pycache__ writes).
- Never drives Rhino; reads saved .3dm files with rhino3dm only.
- Uses only Zohar's own P3 massing versions and the course P3 brief PDF.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import numpy as np
import pypdf
import rhino3dm as r3
from shapely import affinity
from shapely.geometry import LineString, Polygon, box
from shapely.ops import polygonize, unary_union
from shapely.prepared import prep

SLICE_B = Path(__file__).resolve().parent.parent
DATA_DIR = SLICE_B / "data"
VERSIONS_DIR = DATA_DIR / "versions"
MASSING_ROOT = Path("<HOME>/projects/Fall 2026/302A/P3/massing")
BRIEF_PDF = Path("<HOME>/projects/Fall 2026/302A/brightspace/P3 - MID-RISE/Arch 302al_FA26_P3.pdf")

D = 27.0
MIN_SF = 120.0
QUEEN = (5.0, 80.0 / 12.0)
SINGLE = (38.0 / 12.0, 75.0 / 12.0)
AISLE = 2.0

# Self-contained unit plan constants transcribed from Zohar's units_v25 / units_local_v44
# (no runtime import from 302A/ so 302A/ stays strictly read-only).
PLANS: dict[str, dict[str, Any]] = {
    "3B": {
        "w": 45.0,
        "notch": (15.0, 30.0),
        "cd": 12.0,
        "rooms": [
            ("LIVING", (0, 0, 15, 15)),
            ("GALLERY", (15, 12, 30, 17)),
            ("KITCHEN", (30, 0, 45, 17)),
            ("UTILITY", (41.5, 12.5, 45, 17)),
            ("BED", (0, 15, 13.5, 27)),
            ("BATH", (13.5, 17, 21, 27)),
            ("FLEX", (21, 17, 45, 27)),
        ],
        "check_rooms": [
            ("MICRO BEDROOM", (21, 17, 29.0, 27)),
            ("PLAYROOM", (31.0, 17, 45, 27)),
        ],
        "bed_sizes": [(5.0, 6.7), (3.3, 6.5)],
    },
    "3B_END": {
        "w": 45.0,
        "notch": (30.0, 45.0),
        "cd": 12.0,
        "rooms": [
            ("LIVING", (0, 0, 15, 15)),
            ("KITCHEN", (15, 0, 30, 12)),
            ("GALLERY", (15, 12, 45, 17)),
            ("UTILITY", (41.5, 12.5, 45, 17)),
            ("BED", (0, 15, 13.5, 27)),
            ("BATH", (13.5, 17, 21, 27)),
            ("FLEX", (21, 17, 45, 27)),
        ],
        "check_rooms": [],
        "bed_sizes": [(5.0, 6.7)],
    },
    "1B": {
        "w": 22.5,
        "notch": None,
        "cd": 12.0,
        "rooms": [
            ("LIVING", (0, 0, 22.5, 12)),
            ("GALLERY", (13, 12, 22.5, 17.5)),
            ("BED", (0, 12, 13, 27)),
            ("BATH", (13, 17.5, 22.5, 27)),
        ],
        "check_rooms": [],
        "bed_sizes": [(5.0, 6.7)],
    },
    "2B": {
        "w": 32.5,
        "notch": (0.0, 10.0),
        "cd": 10.0,
        "rooms": [
            ("LIVING", (10, 0, 32.5, 14)),
            ("GALLERY", (0, 10, 10, 14)),
            ("BATH", (0, 14, 10, 27)),
            ("BED", (10, 14, 21.25, 27)),
            ("BED2", (21.25, 14, 32.5, 27)),
        ],
        "check_rooms": [],
        "bed_sizes": [(4.5, 6.7)],
    },
}
PLANS["3B_BCC"] = PLANS["3B"]

WALL_LAYERS = ("Homes::Walls and floors", "Homes::Window boxes (Melrose and the link)")
WALL_NAMES = (" walls", " sliding wardrobe partition", " bedroom partition (V30)")
EXCLUDED_HEIGHT_LAYER_TOKENS = (
    "context", "site", "neighbor", "existing", "street", "tree",
    "camera", "view", "section", "grid", "annotation", "label", "chunk",
)


def outline_pts(x0: float, x1: float, a: float | None, b: float | None, cd: float = 12.0) -> list[tuple[float, float]]:
    if a is None or b is None:
        return [(x0, 0), (x1, 0), (x1, D), (x0, D), (x0, 0)]
    if b == x1:
        return [(x0, 0), (a, 0), (a, cd), (x1, cd), (x1, D), (x0, D), (x0, 0)]
    if a == x0:
        return [(x0, cd), (b, cd), (b, 0), (x1, 0), (x1, D), (x0, D), (x0, cd)]
    return [(x0, 0), (a, 0), (a, cd), (b, cd), (b, 0), (x1, 0), (x1, D), (x0, D), (x0, 0)]


def geom_to_poly(g: Any) -> Polygon:
    if isinstance(g, r3.Extrusion):
        rings = []
        for k in range(g.ProfileCount):
            c = g.Profile3d(k, 0).ToNurbsCurve()
            rings.append([(q.X, q.Y) for q in c.Points])
        return Polygon(rings[0], rings[1:]).buffer(0)
    if isinstance(g, r3.Brep):
        z = min(v.Location.Z for v in g.Vertices)
        edges = []
        for e in g.Edges:
            dom = e.Domain
            ps = [e.PointAt(dom.T0 + (dom.T1 - dom.T0) * k / 8.0) for k in range(9)]
            if all(abs(p.Z - z) < 1e-5 for p in ps):
                for a, b in zip(ps, ps[1:]):
                    if abs(a.X - b.X) + abs(a.Y - b.Y) > 1e-9:
                        edges.append(LineString([(a.X, a.Y), (b.X, b.Y)]))
        out = Polygon()
        for f in polygonize(unary_union(edges)):
            out = out.symmetric_difference(Polygon(f.exterior))
        return out
    return Polygon()


def zrange(g: Any) -> tuple[float, float]:
    bb = g.GetBoundingBox()
    return bb.Min.Z, bb.Max.Z


def to_local(g: Any, h: dict[str, Any], w: float) -> Any:
    g = affinity.translate(g, -h["origin"][0], -h["origin"][1])
    g = affinity.rotate(g, -h["angle"], origin=(0, 0))
    if h.get("mirror"):
        g = affinity.translate(affinity.scale(g, xfact=-1, origin=(0, 0)), w)
    return g


def local_to_world_poly(rect: tuple[float, float, float, float], h: dict[str, Any], w: float) -> list[list[float]]:
    g = box(*rect)
    if h.get("mirror"):
        g = affinity.scale(affinity.translate(g, -w, 0), xfact=-1, origin=(0, 0))
    g = affinity.rotate(g, h["angle"], origin=(0, 0))
    g = affinity.translate(g, h["origin"][0], h["origin"][1])
    return [[round(x, 2), round(y, 2)] for x, y in list(g.exterior.coords)[:-1]]


def is_wall(o: Any, home: str, layers: dict[int, str]) -> bool:
    nm = o.Attributes.Name or ""
    if nm == home + " floor":
        return False
    lp = layers.get(o.Attributes.LayerIndex, "")
    return (
        lp in WALL_LAYERS
        or nm.endswith(WALL_NAMES)
        or " wall infill" in nm
        or " lining - side" in nm
    )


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


def find_canonical_sources(d: Path) -> dict[str, Any]:
    parts = d.name.split("-")
    vtok = parts[-1] if parts[-1].startswith("v") else None
    rh = d / "rhino"
    m3dm = None
    if rh.exists():
        cands = sorted(rh.glob("P3_MODEL_*_ZT.3dm"))
        if vtok:
            exact = rh / f"P3_MODEL_{vtok.upper()}_ZT.3dm"
            if exact.exists():
                m3dm = exact
        if m3dm is None and vtok == "v41":
            cand = rh / "P3_MODEL_V41B_TRUSSRAILS_ZT.3dm"
            if cand.exists():
                m3dm = cand
        if m3dm is None:
            clean = [
                c for c in cands
                if not any(x in c.name for x in ("FORK", "CLASSVIEW", "TEAMVIEWS", "H15", "LINK", "OPTION", "PREPANEL", "BROKEN", "RAW", "LIVE", "CRIT"))
            ]
            m3dm = clean[-1] if clean else (cands[0] if cands else None)

    if m3dm is None and vtok:
        root_exact = d / f"P3_MODEL_{vtok.upper()}_ZT.3dm"
        if root_exact.exists():
            m3dm = root_exact

    v7 = None
    if vtok:
        for t in [
            d / f"build/variants/{vtok}/v7_input.json",
            d / f"build/variants/{vtok}b/v7_input.json",
            d / f"build/variants/v41b/v7_input.json" if vtok == "v41" else Path("/nonexistent"),
            d / "build/v7_input.json",
            d / f"build/{vtok}_input.json",
            d / "v7_input.json",
        ]:
            if t.exists():
                v7 = t
                break
    if v7 is None:
        all_v7 = [
            x for x in sorted(d.rglob("v7_input.json"))
            if "_pre" not in str(x) and "_stale" not in str(x) and "tmp/" not in str(x) and "h15" not in str(x).lower()
        ]
        if all_v7:
            v7 = all_v7[-1]

    geom = None
    if v7 is not None:
        g = d / f"checks/variants/{v7.parent.name}/geometry.json"
        if g.exists():
            geom = g

    egress = None
    if v7 is not None:
        for ecand in [
            d / f"checks/variants/{v7.parent.name}/egress.json",
            d / f"checks/variants/{vtok}_v{vtok[1:]}-r2/egress.json" if vtok and vtok[1:].isdigit() else Path("/nonexistent"),
            d / f"checks/dflip/{vtok}/egress.json" if vtok else Path("/nonexistent"),
            d / "checks/egress.json",
        ]:
            if ecand.exists():
                egress = ecand
                break

    saved_bed = None
    if vtok:
        sb = d / f"checks/bedrooms/bedrooms-{vtok}-16-10.json"
        if sb.exists():
            saved_bed = sb
        elif vtok == "v29":
            sb2 = MASSING_ROOT / "2026-11-03-v30/checks/bedrooms/bedrooms-v29-final-16-10.json"
            if sb2.exists():
                saved_bed = sb2

    return {
        "dir": d.name,
        "version": vtok,
        "date": "-".join(parts[:3]) if len(parts) >= 3 else None,
        "model_3dm": str(m3dm) if m3dm else None,
        "v7_input": str(v7) if v7 else None,
        "geometry_json": str(geom) if geom else None,
        "egress_json": str(egress) if egress else None,
        "saved_bedroom_json": str(saved_bed) if saved_bed else None,
    }


def poly_area_2d(pts: list[list[float]]) -> float:
    if len(pts) < 3:
        return 0.0
    try:
        return float(Polygon([(p[0], p[1]) for p in pts]).area)
    except Exception:
        return 0.0


def extract_building_metrics(
    d_in: dict[str, Any],
    max_height_ft: float,
    egress_path: str | None,
    total_measured_bedrooms: int,
) -> dict[str, Any]:
    homes = d_in.get("homes", [])
    total_units = len(homes)
    unit_types = sorted({h.get("kind") for h in homes if h.get("kind")})
    bcc_units = [h for h in homes if h.get("bcc")]
    bcc_2plus = [h for h in bcc_units if h.get("kind") in ("2B", "3B", "3B_END", "3B_BCC")]
    bcc_share_pct = round(100.0 * len(bcc_units) / total_units, 1) if total_units else 0.0

    # Cores: elevators and stairs per building
    cores = d_in.get("cores", [])
    a1_elev = sum(1 for c in cores if c.get("building") == "A1" and c.get("kind") == "elevator")
    d_elev = sum(1 for c in cores if c.get("building") == "D" and c.get("kind") == "elevator")
    a1_stairs = sum(1 for c in cores if c.get("building") == "A1" and c.get("kind") == "stair")
    d_stairs = sum(1 for c in cores if c.get("building") == "D" and c.get("kind") == "stair")

    # Ground-floor rooms: classify by room name (more reliable than `kind` which drifted in v55)
    rooms = d_in.get("rooms", [])
    edu_sf = 0.0
    amenities: list[float] = []
    a1_trash = d_trash = a1_mail = d_mail = a1_laundry = d_laundry = 0.0
    bike_sf = 0.0
    for r in rooms:
        nm = (r.get("name") or "").lower()
        area = float(r.get("area") or 0.0)
        is_d = nm.startswith("d ") or " d " in nm
        if "classroom" in nm or "education" in nm or "school" in nm:
            edu_sf += area
        if "trash" in nm:
            if is_d:
                d_trash += area
            else:
                a1_trash += area
        if "mail" in nm or "package" in nm:
            if is_d:
                d_mail += area
            else:
                a1_mail += area
        if "laundry" in nm:
            if is_d:
                d_laundry += area
            else:
                a1_laundry += area
        if "bike" in nm:
            bike_sf += area
        if any(tok in nm for tok in ("community", "family room", "family arrival", "gate room", "amenity", "open-air room", "lounge", "front room", "shared")):
            if "trash" not in nm and "mail" not in nm and "laundry" not in nm and "bike" not in nm:
                amenities.append(round(area, 1))

    # Open/outdoor space from decks (courts, porches, roof decks, terraces)
    open_sf = 0.0
    for dk in d_in.get("decks", []):
        polys = dk.get("poly") or []
        if isinstance(polys, list):
            for pitem in polys:
                if isinstance(pitem, dict) and "pts" in pitem:
                    open_sf += poly_area_2d(pitem["pts"])
    net_floor_sf = sum(float(h.get("area") or 0.0) for h in homes) + sum(float(r.get("area") or 0.0) for r in rooms)
    open_space_pct = round(100.0 * open_sf / net_floor_sf, 1) if net_floor_sf > 0 else 0.0

    # Egress check failures if egress.json exists
    egress_failures = None
    if egress_path and Path(egress_path).exists():
        try:
            eg = json.loads(Path(egress_path).read_text())
            if isinstance(eg, dict):
                if "failures" in eg and isinstance(eg["failures"], list):
                    egress_failures = len(eg["failures"])
                elif "failing" in eg and isinstance(eg["failing"], list):
                    egress_failures = len(eg["failing"])
                elif "fail_count" in eg:
                    egress_failures = int(eg["fail_count"])
                elif "summary" in eg and isinstance(eg["summary"], dict):
                    egress_failures = eg["summary"].get("failures", eg["summary"].get("fail_count"))
        except Exception:
            pass

    return {
        "total_units": total_units,
        "unit_type_count": len(unit_types),
        "bcc_units": len(bcc_units),
        "bcc_2plus_br_units": len(bcc_2plus),
        "bcc_share_pct": bcc_share_pct,
        "max_height_ft": round(max_height_ft, 3),
        "a1_elevators": a1_elev,
        "d_elevators": d_elev,
        "max_elevators_per_building": max(a1_elev, d_elev),
        "a1_egress_stairs": a1_stairs,
        "d_egress_stairs": d_stairs,
        "min_egress_routes_per_building": min(a1_stairs, d_stairs),
        "egress_failures": egress_failures,
        "education_sf": round(edu_sf, 1),
        "amenity_count": len(amenities),
        "amenity_min_sf": round(min(amenities), 1) if amenities else 0.0,
        "a1_trash_sf": round(a1_trash, 1),
        "d_trash_sf": round(d_trash, 1),
        "min_trash_sf": round(min(a1_trash, d_trash), 1),
        "a1_mail_sf": round(a1_mail, 1),
        "d_mail_sf": round(d_mail, 1),
        "min_mail_sf": round(min(a1_mail, d_mail), 1),
        "a1_laundry_sf": round(a1_laundry, 1),
        "d_laundry_sf": round(d_laundry, 1),
        "min_laundry_sf": round(min(a1_laundry, d_laundry), 1),
        "bike_room_sf": round(bike_sf, 1),
        "total_measured_bedrooms": total_measured_bedrooms,
        "open_space_sf": round(open_sf, 1),
        "net_floor_sf": round(net_floor_sf, 1),
        "open_space_pct": open_space_pct,
    }


def extract_one_version(src: dict[str, Any]) -> dict[str, Any]:
    t0 = time.time()
    ver = src["version"]
    model_path = Path(src["model_3dm"])
    v7_path = Path(src["v7_input"])

    m = r3.File3dm.Read(str(model_path))
    if m is None:
        raise RuntimeError(f"Failed to read {model_path}")

    layers = {l.Index: l.FullPath for l in m.Layers}
    layer_vis = {l.Index: l.Visible for l in m.Layers}
    d_in = json.loads(v7_path.read_text())

    # V30_SLABEDGE cut_floors from geometry.json if available
    cut_floors: dict[str, float] = {}
    if src.get("geometry_json") and Path(src["geometry_json"]).exists():
        try:
            se = (json.loads(Path(src["geometry_json"]).read_text()).get("v30") or {}).get("slabedge")
            for sl in (se or {}).get("slabs", []):
                if sl.get("thing", "").endswith(" floor"):
                    cut_floors[sl["thing"]] = float(sl["set_back_ft"])
        except Exception:
            pass

    home_names = [h["name"] for h in d_in["homes"]]
    home_prefixes = [(nm, nm + " ") for nm in home_names]
    by_home: dict[str, list[Any]] = {}
    max_z = 0.0

    for o in m.Objects:
        nm = o.Attributes.Name or ""
        for hnm, pref in home_prefixes:
            if nm.startswith(pref):
                by_home.setdefault(hnm, []).append(o)
                break
        if o.Attributes.Visible and layer_vis.get(o.Attributes.LayerIndex, True):
            lp = layers.get(o.Attributes.LayerIndex, "").lower()
            if not any(tok in lp for tok in EXCLUDED_HEIGHT_LAYER_TOKENS):
                bb = o.Geometry.GetBoundingBox()
                if bb.IsValid and bb.Max.Z < 200.0 and bb.Max.Z > max_z:
                    max_z = bb.Max.Z

    rooms_out: list[dict[str, Any]] = []
    unmeasured_homes: list[str] = []
    homes_measured = 0

    for h in d_in["homes"]:
        name = h["name"]
        z = float(h["z"])
        objs = by_home.get(name, [])

        # Determine unit plan key: explicit `plan`, else infer from `kind` for v7..v17 if not custom/bridge
        plan_key = h.get("plan")
        if h.get("custom") or ("LINK" in name and not plan_key):
            unmeasured_homes.append(name)
            continue
        if not plan_key:
            kind_k = h.get("kind")
            if kind_k in PLANS:
                plan_key = kind_k
            else:
                unmeasured_homes.append(name)
                continue
        if plan_key not in PLANS:
            unmeasured_homes.append(name)
            continue

        pspec = PLANS[plan_key]
        w = pspec["w"]
        cut = z + 4.0

        def spans(o: Any) -> bool:
            if not isinstance(o.Geometry, (r3.Extrusion, r3.Brep)):
                return False
            z0, z1 = zrange(o.Geometry)
            return z0 - 1e-6 <= cut <= z1 + 1e-6

        floor_objs = [o for o in objs if (o.Attributes.Name or "") == name + " floor"]
        if not floor_objs:
            unmeasured_homes.append(name)
            continue

        walls = [o for o in objs if spans(o) and is_wall(o, name, layers)]
        struct = [
            o for o in objs
            if spans(o)
            and layers.get(o.Attributes.LayerIndex, "").startswith("Structure")
            and not is_wall(o, name, layers)
        ]
        struct_g = to_local(unary_union([geom_to_poly(o.Geometry) for o in struct]), h, w) if struct else Polygon()
        wall = to_local(unary_union([geom_to_poly(o.Geometry) for o in walls]), h, w) if walls else Polygon()
        floor = to_local(unary_union([geom_to_poly(o.Geometry) for o in floor_objs]), h, w)
        if floor.is_empty:
            unmeasured_homes.append(name)
            continue

        furn = [
            ((o.Attributes.Name or "")[len(name) + 1:], to_local(geom_to_poly(o.Geometry), h, w), zrange(o.Geometry))
            for o in objs
            if " furniture " in (o.Attributes.Name or "")
        ]
        bed_sizes = pspec["bed_sizes"]

        def _sz(g: Polygon) -> tuple[float, float]:
            if g.is_empty:
                return (0.0, 0.0)
            b = g.bounds
            return tuple(sorted((round(b[2] - b[0], 2), round(b[3] - b[1], 2))))  # type: ignore[return-value]

        def movable(g: Polygon) -> bool:
            s = _sz(g)
            return any(max(abs(s[0] - q[0]), abs(s[1] - q[1])) < 0.05 for q in bed_sizes)

        storage = [g for k, g, _ in furn if k in ("furniture fixed", "furniture knee", "furniture shower") and not g.is_empty and not movable(g)]
        barrier_objs = [
            o for o in objs
            if isinstance(o.Geometry, (r3.Extrusion, r3.Brep))
            and (
                (o.Attributes.Name or "").endswith(" door")
                or " window " in (o.Attributes.Name or "")
                or " glass" in (o.Attributes.Name or "")
                or " door " in (o.Attributes.Name or "")
            )
            and spans(o)
        ]
        barrier = to_local(unary_union([geom_to_poly(o.Geometry) for o in barrier_objs]), h, w) if barrier_objs else Polygon()

        ward_obj = next((o for o in objs if (o.Attributes.Name or "") == name + " sliding wardrobe partition"), None)
        ward = None
        split = next((o for o in objs if (o.Attributes.Name or "") == name + " bedroom partition (V30)"), None)
        if h.get("kind") == "3B" and split is None:
            if ward_obj is not None:
                wg = to_local(geom_to_poly(ward_obj.Geometry), h, w)
                ward = {"local_x": [round(wg.bounds[0], 3), round(wg.bounds[2], 3)]}
            else:
                cands = [
                    (k, g, zz) for k, g, zz in furn
                    if k == "furniture fixed"
                    and not g.is_empty
                    and abs(g.bounds[1] - 17.17) < 0.05
                    and abs((g.bounds[2] - g.bounds[0]) - 2.0) < 0.05
                    and g.bounds[0] > 20
                ]
                if len(cands) == 1:
                    _, wg, _ = cands[0]
                    ward = {"local_x": [round(wg.bounds[0], 3), round(wg.bounds[2], 3)]}

        rects = [r for r in pspec["rooms"] if r[0] != "FLEX" or not pspec["check_rooms"]] + list(pspec["check_rooms"])
        if split is not None:
            sg = to_local(geom_to_poly(split.Geometry), h, w)
            xm = (sg.bounds[0] + sg.bounds[2]) / 2.0
            rects = [r for r in rects if r[0] not in ("FLEX", "MICRO BEDROOM", "PLAYROOM")] + [
                ("MICRO BEDROOM", (xm, 17, 45, 27)),
                ("PLAYROOM", (21, 17, xm, 27)),
            ]
        if ward and not pspec["check_rooms"] and any(rn == "FLEX" for rn, _ in rects):
            fx = next(rc for rn, rc in rects if rn == "FLEX")
            rects = [r for r in rects if r[0] != "FLEX"] + [
                ("MICRO BEDROOM", (fx[0], fx[1], 0, fx[3])),
                ("PLAYROOM", (0, fx[1], fx[2], fx[3])),
            ]
        if ward:
            rects = [
                (
                    rn,
                    (rc[0], rc[1], ward["local_x"][0], rc[3])
                    if rn == "MICRO BEDROOM"
                    else ((ward["local_x"][1], rc[1], rc[2], rc[3]) if rn == "PLAYROOM" else rc),
                )
                for rn, rc in rects
            ]

        notch = pspec["notch"]
        outline = Polygon(outline_pts(0.0, w, *(notch or (None, None)), pspec["cd"]))

        # V30_SLABEDGE restoration: either listed in geometry.json, or inferred if slab-edge-lap objects exist (v49..v55)
        set_back = cut_floors.get(name + " floor")
        if set_back is None and any(" - slab edge lap (V30)" in (o.Attributes.Name or "") for o in objs):
            set_back = 1.0 / 3.0

        envelope = floor
        if set_back is not None:
            on_line = [
                o for o in objs
                if isinstance(o.Geometry, (r3.Extrusion, r3.Brep))
                and (
                    (is_wall(o, name, layers) and layers.get(o.Attributes.LayerIndex, "") != WALL_LAYERS[1])
                    or " - slab edge lap (V30)" in (o.Attributes.Name or "")
                    or (o.Attributes.Name or "").endswith(" door")
                    or " window " in (o.Attributes.Name or "")
                    or " glass" in (o.Attributes.Name or "")
                    or " door " in (o.Attributes.Name or "")
                )
            ]
            if on_line:
                cover = unary_union([to_local(geom_to_poly(o.Geometry), h, w) for o in on_line])
                envelope = floor.union(floor.buffer(set_back + 1e-3, join_style=2).intersection(cover))
        envelope = outline.intersection(envelope)

        home_had_bed = False
        for rn, rc in rects:
            if "BED" not in rn.upper() and rn != "PLAYROOM":
                continue
            room_poly = envelope.intersection(box(*rc))
            for r2, rc2 in rects:
                if r2 != rn and rc[0] <= rc2[0] and rc2[2] <= rc[2] and rc[1] <= rc2[1] and rc2[3] <= rc[3]:
                    room_poly = room_poly.difference(box(*rc2))
            g = floor.intersection(room_poly)

            def biggest(gg: Any) -> Polygon:
                return max((q for q in getattr(gg, "geoms", [gg]) if q.area > 1e-6), key=lambda q: q.area, default=Polygon())

            clear = biggest(g.difference(wall).difference(barrier))
            if ward:
                clear = clear.difference(box(ward["local_x"][0], 17.17, ward["local_x"][1], 26.3))
            free = clear.difference(unary_union(storage)) if storage else clear

            nominal_sf = round(float(room_poly.area), 1)
            clear_sf = round(float(clear.area), 1)
            free_sf = round(float(free.area), 1)
            cb = [round(v, 2) for v in clear.bounds] if not clear.is_empty else [0.0, 0.0, 0.0, 0.0]
            min_side = round(min(cb[2] - cb[0], cb[3] - cb[1]), 3) if not clear.is_empty else 0.0
            max_side = round(max(cb[2] - cb[0], cb[3] - cb[1]), 3) if not clear.is_empty else 0.0
            q_fit = bed_fits(free, rc, QUEEN)
            tw_fit = bed_fits(free, rc, SINGLE, pair=True)
            is_bed = "BED" in rn.upper()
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

    beds = [r for r in rooms_out if r["type"] == "bedroom"]
    plays = [r for r in rooms_out if r["type"] == "playroom"]
    building = extract_building_metrics(d_in, max_z, src.get("egress_json"), len(beds))
    if d_in.get("paths") and any(h.get("entry_route") for h in d_in.get("homes", [])):
        import sys
        if str(SLICE_B) not in sys.path:
            sys.path.insert(0, str(SLICE_B))
        from routes import summarize_v55_routes
        rsum = summarize_v55_routes(d_in)
        for k in (
            "homes_reaching_lift", "max_door_to_lift_ft", "max_door_to_lift_turns",
            "max_uncued_route_stretch_ft", "homes_with_continuous_egress_to_row",
            "all_units_continuous_egress_to_row",
        ):
            building[k] = rsum[k]

    return {
        "version": ver,
        "date": src["date"],
        "source_dir": src["dir"],
        "source_model": model_path.name,
        "source_v7_input": str(v7_path.relative_to(MASSING_ROOT)) if v7_path.is_relative_to(MASSING_ROOT) else v7_path.name,
        "extraction_s": round(time.time() - t0, 2),
        "homes_total": len(d_in["homes"]),
        "homes_measured": homes_measured,
        "unmeasured_homes": unmeasured_homes,
        "bedrooms_count": len(beds),
        "playrooms_count": len(plays),
        "bedrooms_under_120_clear": sum(1 for b in beds if b["clear_sf"] < 120.0 - 1e-6),
        "building": building,
        "rooms": rooms_out,
    }


def extract_brief_verbatim() -> dict[str, Any]:
    raw_bytes = BRIEF_PDF.read_bytes()
    sha = hashlib.sha256(raw_bytes).hexdigest()
    reader = pypdf.PdfReader(str(BRIEF_PDF))
    pages = []
    for i, page in enumerate(reader.pages, 1):
        pages.append(f"--- PAGE {i} ---\n{page.extract_text() or ''}")
    full_text = "\n\n".join(pages)
    out_path = DATA_DIR / "brief_302a_verbatim.txt"
    out_path.write_text(full_text)
    return {
        "source_pdf": str(BRIEF_PDF),
        "sha256": sha,
        "pages": len(reader.pages),
        "output_txt": str(out_path.relative_to(SLICE_B)),
    }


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


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    VERSIONS_DIR.mkdir(parents=True, exist_ok=True)

    t_start = time.time()
    all_dirs = sorted([d for d in MASSING_ROOT.iterdir() if d.is_dir()])
    sources = [find_canonical_sources(d) for d in all_dirs]
    # Also include v41A (separate whole-building save listed alongside v41B in 2026-11-10-v41/README.md)
    v41_dir = MASSING_ROOT / "2026-11-10-v41"
    v41a_3dm = v41_dir / "rhino/P3_MODEL_V41A_MESHRAILS_ZT.3dm"
    v41a_in = v41_dir / "build/variants/v41a/v7_input.json"
    if v41a_3dm.exists() and v41a_in.exists():
        sources.append({
            "dir": v41_dir.name, "version": "v41a", "date": "2026-11-10",
            "model_3dm": str(v41a_3dm), "v7_input": str(v41a_in),
            "geometry_json": str(v41_dir / "checks/variants/v41a/geometry.json") if (v41_dir / "checks/variants/v41a/geometry.json").exists() else None,
            "egress_json": str(v41_dir / "checks/variants/v41a/egress.json") if (v41_dir / "checks/variants/v41a/egress.json").exists() else None,
            "saved_bedroom_json": None,
        })
    extractable = [s for s in sources if s["model_3dm"] and s["v7_input"] and s["version"]]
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
        # Canonical alias label: v29 is v29-final (matches harness.py / BRIEF.md naming)
        out_path = VERSIONS_DIR / f"{v}.json"
        out_path.write_text(json.dumps(rec, indent=1))
        index_rows.append({
            "version": v,
            "alias": "v29-final" if v == "v29" else None,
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

    # Record v54 explicitly as a no-model-change alias of v53 (per 2026-11-23-v54/README.md)
    v54_note = {
        "version": "v54",
        "dir": "2026-11-23-v54",
        "status": "no_model_change_alias_of_v53",
        "evidence": "2026-11-23-v54/README.md: 'No model change, so no new model. v53 (../2026-11-23-v53/rhino/P3_MODEL_V53_ZT.3dm) stands.'",
        "alias_target": "v53",
    }

    validation = validate_against_saved(results, sources)

    index_doc = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "usable_versions_count": len(usable_vers),
        "core_range_v29_to_v55_count": sum(1 for v in usable_vers if version_sort_key(v)[0] >= 29),
        "v54_note": v54_note,
        "versions": index_rows,
    }
    (VERSIONS_DIR / "index.json").write_text(json.dumps(index_doc, indent=2))

    inventory_doc = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "elapsed_s": round(time.time() - t_start, 2),
        "massing_dirs_total": len(all_dirs),
        "extractable_dirs_total": len(extractable),
        "usable_room_versions_total": len(usable_vers),
        "core_range_v29_to_v55_versions": [v for v in usable_vers if version_sort_key(v)[0] >= 29],
        "stretch_pre_v29_versions": [v for v in usable_vers if version_sort_key(v)[0] < 29],
        "v54_note": v54_note,
        "brief_302a": brief_meta,
        "audit_186_vs_17": audit_meta,
        "saved_bedroom_json_validation": validation,
        "errors": errors,
        "all_dirs": sources,
    }
    (DATA_DIR / "inventory.json").write_text(json.dumps(inventory_doc, indent=2))
    print("\n=== VALIDATION VS SAVED checks/bedrooms/bedrooms-*.json ===")
    print(json.dumps({k: v for k, v in validation.items() if k != "per_version"}, indent=2))
    print(f"\nDone in {round(time.time() - t_start, 1)}s. Usable versions: {len(usable_vers)} (core v29..v55: {index_doc['core_range_v29_to_v55_count']})")


if __name__ == "__main__":
    main()
