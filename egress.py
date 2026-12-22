"""Does anything stand across a home's drawn way to the street? (plain code, no LLM, <=250 lines)

Reads the solids in the plan data (`things[].prisms[]`) and closes every stretch of the route graph that one of them
crosses. A home left with no open way out is "blocked". A home that stays open is "unmeasured", never passed, because
the plan data does not hold everything in the 3D model; things close beside its entry line are named as a hint. This is a check of the drawings, not of any building code.
"""
from __future__ import annotations

import math
from typing import Any

Node = tuple[int, float, float]
Point = tuple[float, float]
Solid = tuple[str, tuple[float, float, float, float], list[list[Point]]]  # name, bounding box, outline and holes

STEP_FT = 0.25  # lower things are floor finishes; a 6 in curb counts as standing in the way
HEAD_FT = 80 / 12  # things that start higher than this pass overhead
BESIDE_FT = 16 / 12  # half of the 32 in wide body P3's own walk audit used
EDGE_FT = 1e-6
OPENS_OR_NOT_SOLID = {"door", "fire-rated tag"}  # a door opens; a tag is a label drawn around glass that is there too
NOT_CHECKED = (
    "Plan data only, along the drawn centre line. Not checked: things that are only in the 3D model (such as portal "
    "posts), objects the plan data stores as meshes, how wide the clear way is, the inside of the home, and the stairs. "
    "The plan data can also still hold things the model has hidden."
)


def _to_segment(p: Point, a: Point, b: Point) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length2 = dx * dx + dy * dy
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length2)) if length2 else 0.0
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def _edges(rings: list[list[Point]]) -> list[tuple[Point, Point]]:
    return [edge for ring in rings for edge in zip(ring, ring[1:] + ring[:1])]


def _inside(p: Point, rings: list[list[Point]]) -> bool:
    odd = False
    for a, b in _edges(rings):
        if _to_segment(p, a, b) <= EDGE_FT:
            return False
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
            odd = not odd
    return odd


def _crosses(a: Point, b: Point, rings: list[list[Point]]) -> bool:
    """True when some length of segment a-b lies inside the outline (touching or running along its edge is not crossing)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    cuts = [0.0, 1.0]
    for (x1, y1), (x2, y2) in _edges(rings):
        ex, ey = x2 - x1, y2 - y1
        den = dx * ey - dy * ex
        if abs(den) < 1e-12:
            continue
        t, u = ((x1 - a[0]) * ey - (y1 - a[1]) * ex) / den, ((x1 - a[0]) * dy - (y1 - a[1]) * dx) / den
        if 0.0 < t < 1.0 and -1e-9 <= u <= 1.0 + 1e-9:
            cuts.append(t)
    cuts.sort()
    return any(t2 - t1 > 1e-6 and _inside((a[0] + dx * (t1 + t2) / 2, a[1] + dy * (t1 + t2) / 2), rings)
               for t1, t2 in zip(cuts, cuts[1:]))


def _solids_at_body_height(data: dict[str, Any], level: int) -> list[Solid]:
    floor, out = float(data["levels"][str(level)]), []
    for thing in data["things"]:
        if thing["cat"] in OPENS_OR_NOT_SOLID:
            continue
        for prism in thing.get("prisms") or []:
            if prism["z1"] > floor + STEP_FT and prism["z0"] < floor + HEAD_FT:
                rings = [[(float(x), float(y)) for x, y in ring] for ring in (prism["pts"], *prism.get("holes", []))]
                xs, ys = [p[0] for p in rings[0]], [p[1] for p in rings[0]]
                out.append((thing["key"], (min(xs), min(ys), max(xs), max(ys)), rings))
    return out


def _near(a: Point, b: Point, solids: list[Solid], margin: float) -> list[Solid]:
    """Solids whose bounding box comes within margin of the box around segment a-b."""
    x0, x1, y0, y1 = min(a[0], b[0]) - margin, max(a[0], b[0]) + margin, min(a[1], b[1]) - margin, max(a[1], b[1]) + margin
    return [s for s in solids if s[1][0] <= x1 and s[1][2] >= x0 and s[1][1] <= y1 and s[1][3] >= y0]


def _closed_stretches(adj: dict[Node, list[Any]], solids: dict[int, list[Solid]]) -> dict[frozenset[Node], list[str]]:
    """Same-level stretches of the graph that a solid crosses, with the names of those solids."""
    closed: dict[frozenset[Node], list[str]] = {}
    for u, v in {(u, v) for u in adj for v, _, _ in adj[u] if u[0] == v[0] and u < v}:
        names = {key for key, _, rings in _near(u[1:], v[1:], solids[u[0]], 0.0) if _crosses(u[1:], v[1:], rings)}
        if names:
            closed[frozenset((u, v))] = sorted(names)
    return closed


def _beside_entry(name: str, adj: dict[Node, list[Any]], solids: dict[int, list[Solid]]) -> list[str]:
    """Solids that come within BESIDE_FT of the home's own entry line."""
    found = set()
    for u, v in {(u, v) for u in adj for v, _, stretch in adj[u] if stretch == f"{name} entry" and u < v}:
        a, b = u[1:], v[1:]
        for key, _, rings in _near(a, b, solids[u[0]], BESIDE_FT):
            if min(min(_to_segment(a, c, d), _to_segment(b, c, d), _to_segment(c, a, b), _to_segment(d, a, b))
                   for c, d in _edges(rings)) < BESIDE_FT:
                found.add(key)
    return sorted(found)


def _reach(adj: dict[Node, list[Any]], start: Node, closed: dict[frozenset[Node], list[str]], avoid: set[Node] = frozenset()) -> set[Node]:
    """Every node reachable from start on open stretches without entering avoid."""
    seen, stack = {start}, [start]
    while stack:
        u = stack.pop()
        for v, _, _ in adj[u]:
            if v not in seen and v not in avoid and frozenset((u, v)) not in closed:
                seen.add(v)
                stack.append(v)
    return seen


def _why_nothing_was_checked(data: dict[str, Any], adj: dict[Node, list[Any]]) -> str | None:
    if not data.get("things"):
        return "No objects in this data, so nothing was checked for things in the way."
    if any(str(node[0]) not in (data.get("levels") or {}) for node in adj):
        return "This data does not give every floor height, so nothing was checked for things in the way."
    return None


def egress_summary(data: dict[str, Any], adj: dict[Node, list[Any]], landmarks: dict[str, Node]) -> dict[str, Any]:
    """Status of every home's way to the street. A total is given only when no home is left unmeasured."""
    exits = {node for name, node in landmarks.items() if name.startswith("ROW:")}
    unchecked = _why_nothing_was_checked(data, adj)
    solids = {} if unchecked else {level: _solids_at_body_height(data, level) for level in {node[0] for node in adj}}
    closed = {} if unchecked else _closed_stretches(adj, solids)
    homes: dict[str, dict[str, Any]] = {}
    for home in data["homes"]:
        name, door = home["name"], landmarks[home["name"]]
        in_the_way, beside = set(), []
        open_nodes = _reach(adj, door, closed)
        if open_nodes & exits:
            status = "unmeasured"
            beside = [] if unchecked else _beside_entry(name, adj, solids)
        elif _reach(adj, door, {}) & exits:
            status = "blocked"
            for u, v in ((u, v) for u in open_nodes for v, _, _ in adj[u] if v not in open_nodes):
                if _reach(adj, v, {}, avoid=open_nodes) & exits:  # a closed dead end is not in the way
                    in_the_way.update(closed[frozenset((u, v))])
        else:
            status = "no_drawn_route"
        homes[name] = {"status": status, "in_the_way": sorted(in_the_way), "beside_the_line": beside}
    count = {s: sum(h["status"] == s for h in homes.values()) for s in ("blocked", "no_drawn_route", "unmeasured")}
    return {
        "homes_with_continuous_egress_to_row": None if count["unmeasured"] or not homes else 0,
        "all_units_continuous_egress_to_row": False if count["blocked"] or count["no_drawn_route"] else None,
        "homes_egress_blocked": count["blocked"], "homes_egress_no_drawn_route": count["no_drawn_route"],
        "homes_egress_unmeasured": count["unmeasured"], "home_egress": homes, "egress_not_checked": unchecked or NOT_CHECKED,
    }
