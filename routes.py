"""R4 deterministic route & wayfinding measurer (plain code, no LLM, <=250 lines)."""
from __future__ import annotations

import heapq
import json
import math
from pathlib import Path
from typing import Any

SLICE_B = Path(__file__).resolve().parent
DEFAULT_ROUTES_PATH = SLICE_B / "data" / "v55_routes.json"
SNAP_TOL_FT = 0.25


def load_route_data(path: Path = DEFAULT_ROUTES_PATH) -> dict[str, Any]:
    return json.loads(Path(path).read_text())


def _dist2d(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(b[0] - a[0], b[1] - a[1])


def _proj_pt_on_seg(p: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> tuple[float, tuple[float, float], float]:
    vx, vy = b[0] - a[0], b[1] - a[1]
    l2 = vx * vx + vy * vy
    if l2 < 1e-12:
        return _dist2d(p, a), a, 0.0
    t = max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / l2))
    q = (a[0] + t * vx, a[1] + t * vy)
    return _dist2d(p, q), q, t


def _seg_intersect(a1: tuple[float, float], a2: tuple[float, float], b1: tuple[float, float], b2: tuple[float, float]) -> tuple[float, float] | None:
    x1, y1 = a1; x2, y2 = a2; x3, y3 = b1; x4, y4 = b2
    den = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(den) < 1e-9:
        return None
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / den
    u = -((x1 - x2) * (y1 - y3) - (y1 - y2) * (x1 - x3)) / den
    if -1e-4 <= t <= 1.0 + 1e-4 and -1e-4 <= u <= 1.0 + 1e-4:
        return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))
    return None


def _count_turns(pts: list[tuple[float, float]], min_angle_deg: float = 20.0) -> tuple[int, list[tuple[float, float]]]:
    clean: list[tuple[float, float]] = []
    for p in pts:
        if not clean or _dist2d(clean[-1], p) > 0.05:
            clean.append(p)
    if len(clean) < 3:
        return 0, clean
    turns, simp = 0, [clean[0]]
    for i in range(1, len(clean) - 1):
        a, b, c = simp[-1], clean[i], clean[i + 1]
        v1, v2 = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
        m1, m2 = math.hypot(*v1), math.hypot(*v2)
        if m1 < 1e-6 or m2 < 1e-6:
            continue
        ang = math.degrees(math.acos(max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (m1 * m2)))))
        if ang >= min_angle_deg:
            turns += 1; simp.append(b)
    simp.append(clean[-1])
    return turns, simp


class RouteGraph:
    """Planar per-level graph built from v55 PATHS + home entry routes + vertical cores."""

    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data
        self.adj: dict[tuple[int, float, float], list[tuple[tuple[int, float, float], float, str]]] = {}
        self.landmarks: dict[str, tuple[int, float, float]] = {}
        self._build()

    def _snap(self, lvl: int, pt: tuple[float, float]) -> tuple[int, float, float]:
        for k in self.adj:
            if k[0] == lvl and _dist2d((k[1], k[2]), pt) <= SNAP_TOL_FT:
                return k
        node = (lvl, round(pt[0], 3), round(pt[1], 3))
        self.adj.setdefault(node, [])
        return node

    def _add_edge(self, u: tuple[int, float, float], v: tuple[int, float, float], w: float, name: str) -> None:
        if u != v:
            self.adj.setdefault(u, []).append((v, w, name))
            self.adj.setdefault(v, []).append((u, w, name))

    def _build(self) -> None:
        by_level: dict[int, list[tuple[tuple[float, float], tuple[float, float], str]]] = {}
        for p in self.data.get("paths", []):
            lvl, pts = int(p["level"]), [(float(x), float(y)) for x, y in p.get("pts", [])]
            for a, b in zip(pts, pts[1:]):
                if _dist2d(a, b) > 1e-3:
                    by_level.setdefault(lvl, []).append((a, b, p["name"]))
        for h in self.data.get("homes", []):
            lvl, door = int(h["level"]), (float(h["door"][0]), float(h["door"][1]))
            er = [(float(x), float(y)) for x, y in (h.get("entry_route") or [])]
            if er:
                pts = ([door] + er[1:]) if _dist2d(door, er[0]) <= 1.0 else [door, er[-1]]
                for a, b in zip(pts, pts[1:]):
                    if _dist2d(a, b) > 1e-3:
                        by_level.setdefault(lvl, []).append((a, b, f"{h['name']} entry"))
        for lvl, segs in by_level.items():
            splits: list[list[tuple[float, tuple[float, float]]]] = [[(0.0, a), (1.0, b)] for a, b, _ in segs]
            for i, (a1, a2, _) in enumerate(segs):
                for j in range(i + 1, len(segs)):
                    b1, b2, _ = segs[j]
                    ip = _seg_intersect(a1, a2, b1, b2)
                    if ip:
                        _, q1, t1 = _proj_pt_on_seg(ip, a1, a2); _, q2, t2 = _proj_pt_on_seg(ip, b1, b2)
                        splits[i].append((t1, q1)); splits[j].append((t2, q2))
                    for pt in (b1, b2):
                        d, q, t = _proj_pt_on_seg(pt, a1, a2)
                        if d <= SNAP_TOL_FT: splits[i].append((t, q))
                    for pt in (a1, a2):
                        d, q, t = _proj_pt_on_seg(pt, b1, b2)
                        if d <= SNAP_TOL_FT: splits[j].append((t, q))
            for (_, _, name), sp_list in zip(segs, splits):
                sp_list.sort(key=lambda x: x[0])
                nodes = [self._snap(lvl, pt) for _, pt in sp_list]
                for u, v in zip(nodes, nodes[1:]):
                    self._add_edge(u, v, _dist2d((u[1], u[2]), (v[1], v[2])), name)

        for h in self.data.get("homes", []):
            self.landmarks[h["name"]] = self._snap(int(h["level"]), (float(h["door"][0]), float(h["door"][1])))
        stair_pts: dict[str, list[tuple[int, float, float]]] = {}
        for p in self.data.get("paths", []):
            nm, low, lvl, pts = p["name"], p["name"].lower(), int(p["level"]), p.get("pts") or []
            if not pts:
                continue
            if "lift threshold" in low:
                lp = pts[0] if p["building"] == "A1" else pts[-1]
                self.landmarks[f"{p['building']}_L{lvl}_lift"] = self._snap(lvl, (float(lp[0]), float(lp[1])))
            # Surveyed exterior street-frontage ROW discharge endpoints only (exclude interior landing links)
            if lvl == 1 and "landing link" not in low:
                for ep in (pts[0], pts[-1]):
                    ex, ey = float(ep[0]), float(ep[1])
                    if ey <= 703.0:
                        self.landmarks[f"ROW:Melrose:{nm}"] = self._snap(1, (ex, ey))
                    elif ex >= 1316.0:
                        self.landmarks[f"ROW:Madison:{nm}"] = self._snap(1, (ex, ey))
            if "stair threshold" in low or "stair discharge" in low:
                st = next((k for k in ("hinge", "west", "east", "north") if k in low), "other")
                stair_pts.setdefault(f"{p['building']}:{st}", []).append(self._snap(lvl, (float(pts[0][0]), float(pts[0][1]))))
            elif lvl == 1 and nm in ("D rear threshold 1171.55", "D rear threshold 1302.05"):
                st = "west" if "1171.55" in nm else "east"
                stair_pts.setdefault(f"D:{st}", []).append(self._snap(1, (float(pts[0][0]), float(pts[0][1]))))
        for key, nodes in stair_pts.items():
            nodes = sorted(set(nodes), key=lambda n: n[0])
            for u, v in zip(nodes, nodes[1:]):
                self._add_edge(u, v, 14.0, f"stair:{key}")
        for fl in self.data.get("flights", []):
            u = self._snap(int(fl["top_level"]), (float(fl["top_point"][0]), float(fl["top_point"][1])))
            v = self._snap(int(fl["bottom_level"]), (float(fl["bottom_point"][0]), float(fl["bottom_point"][1])))
            self._add_edge(u, v, _dist2d((u[1], u[2]), (v[1], v[2])) + 5.0, fl["name"])

    def shortest_path(self, start: tuple[int, float, float], goal: tuple[int, float, float], *, same_level: bool = False) -> dict[str, Any] | None:
        pq: list[tuple[float, tuple[int, float, float]]] = [(0.0, start)]
        dist: dict[tuple[int, float, float], float] = {start: 0.0}
        prev: dict[tuple[int, float, float], tuple[tuple[int, float, float], str, float]] = {}
        while pq:
            d, u = heapq.heappop(pq)
            if d > dist.get(u, 1e18): continue
            if u == goal: break
            for v, w, seg_name in self.adj.get(u, []):
                if same_level and v[0] != start[0]: continue
                if d + w < dist.get(v, 1e18):
                    dist[v] = d + w; prev[v] = (u, seg_name, w); heapq.heappush(pq, (d + w, v))
        if goal not in dist:
            return None
        path_nodes, segs, step_ws, cur = [goal], [], [], goal
        while cur != start:
            p_node, seg_name, w = prev[cur]
            segs.append(seg_name); step_ws.append(round(w, 4)); path_nodes.append(p_node); cur = p_node
        path_nodes.reverse(); segs.reverse(); step_ws.reverse()
        turns, simp = _count_turns([(n[1], n[2]) for n in path_nodes])
        return {"length_ft": round(dist[goal], 2), "turns": turns, "levels": sorted({n[0] for n in path_nodes}),
                "nodes": [[n[0], n[1], n[2]] for n in path_nodes], "edge_weights": step_ws,
                "waypoints_2d": [[round(p[0], 2), round(p[1], 2)] for p in simp],
                "segments": list(dict.fromkeys(segs))}


def route_between(a: str, b: str, data: dict[str, Any] | None = None, *, same_level: bool = True) -> dict[str, Any]:
    """Return length in feet and number of turns between two landmarks (e.g. home ID -> 'lift')."""
    d = data if data is not None else load_route_data()
    g = RouteGraph(d)
    if a not in g.landmarks:
        raise KeyError(f"Unknown start landmark {a!r}")
    if b == "lift":
        h = next(x for x in d["homes"] if x["name"] == a)
        b_key = f"{h['building']}_L{h['level']}_lift"
    else:
        b_key = b
    if b_key not in g.landmarks:
        raise KeyError(f"Unknown destination landmark {b_key!r}")
    res = g.shortest_path(g.landmarks[a], g.landmarks[b_key], same_level=same_level)
    return {"from": a, "to": b_key, "reachable": res is not None, **(res or {"length_ft": None, "turns": None})}


def cues_along(route: dict[str, Any], data: dict[str, Any] | None = None, *, max_dist_ft: float = 6.0) -> dict[str, Any]:
    """Return wayfinding cues along a route and the longest stretch without a cue (ft)."""
    d = data if data is not None else load_route_data()
    nodes = route.get("nodes") or []
    if len(nodes) < 2:
        return {"cue_count": 0, "cues": [], "longest_stretch_without_cue_ft": route.get("length_ft") or 0.0}
    cum, ew = [0.0], route.get("edge_weights")
    for idx, (u, v) in enumerate(zip(nodes, nodes[1:])):
        step_d = float(ew[idx]) if (ew and idx < len(ew)) else (_dist2d((u[1], u[2]), (v[1], v[2])) if u[0] == v[0] else 14.0)
        cum.append(cum[-1] + step_d)
    total_len, hits = cum[-1], []
    for w in d.get("wayfinding", []):
        wlvl, wpt, best = int(w["level"]), (float(w["point"][0]), float(w["point"][1])), (1e9, 0.0)
        for i, (u, v) in enumerate(zip(nodes, nodes[1:])):
            if u[0] == wlvl and v[0] == wlvl:
                dist, q, _ = _proj_pt_on_seg(wpt, (u[1], u[2]), (v[1], v[2]))
                if dist < best[0]:
                    best = (dist, cum[i] + _dist2d((u[1], u[2]), q))
        if best[0] <= max_dist_ft:
            hits.append({"name": w["name"], "level": wlvl, "cue": w["cue"], "dist_along_ft": round(best[1], 2), "offset_ft": round(best[0], 2)})
    hits.sort(key=lambda x: x["dist_along_ft"])
    stops = [0.0] + [h["dist_along_ft"] for h in hits] + [total_len]
    longest = max(((stops[i + 1] - stops[i], stops[i], stops[i + 1]) for i in range(len(stops) - 1)), key=lambda x: x[0])
    return {"cue_count": len(hits), "cues": hits, "longest_stretch_without_cue_ft": round(longest[0], 2),
            "stretch_start_ft": round(longest[1], 2), "stretch_end_ft": round(longest[2], 2)}


def summarize_v55_routes(data: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compute building-wide v55 route & continuous egress metrics across all 46 homes."""
    d = data if data is not None else load_route_data()
    g = RouteGraph(d)
    row_targets = [v for k, v in g.landmarks.items() if k.startswith("ROW:")]
    lift_lengths, lift_turns, uncued, row_ok = [], [], [], 0
    for h in d["homes"]:
        nm, lk = h["name"], f"{h['building']}_L{int(h['level'])}_lift"
        if lk in g.landmarks:
            r = g.shortest_path(g.landmarks[nm], g.landmarks[lk], same_level=True)
            if r:
                lift_lengths.append(r["length_ft"]); lift_turns.append(r["turns"])
                uncued.append(cues_along(r, d)["longest_stretch_without_cue_ft"])
        if any(g.shortest_path(g.landmarks[nm], rt, same_level=False) is not None for rt in row_targets):
            row_ok += 1
    return {
        "homes_total": len(d["homes"]), "homes_reaching_lift": len(lift_lengths),
        "max_door_to_lift_ft": round(max(lift_lengths), 2) if lift_lengths else None,
        "max_door_to_lift_turns": max(lift_turns) if lift_turns else None,
        "max_uncued_route_stretch_ft": round(max(uncued), 2) if uncued else None,
        "homes_with_continuous_egress_to_row": row_ok, "all_units_continuous_egress_to_row": row_ok == len(d["homes"]),
    }
