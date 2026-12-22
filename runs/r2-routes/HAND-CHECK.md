# R4 · Route Measurer Gate & 5-Minute Hand-Check (`HAND-CHECK.md`)

- **Gate Verdict:** **PASS** (threshold: `<= 5.0%` length difference AND exact turn count on all 3 door-to-lift routes).
- **Measured accuracy:** max length difference = **`1.66%`** (`<= 5.0%`), turn counts = **`3/3 exact`**.
- **Confirmed v55 route input:** `97` path segments (`paths`) and `34` wayfinding cues (`wayfinding`), copied cleanly into [`data/v55_routes.json`](../../data/v55_routes.json). `routes.py` is plain Python (`247` lines `<= 250`, zero LLM calls).

![Three Door-to-Lift Routes: Graph vs Raw rhino3dm](r4_hand_check.png)

## Three Door-to-Lift Routes (Two Independent Measurements)

| Route | Level | `routes.py` Graph | Independent Raw `.3dm` (`rhino3dm`) | Length Δ | Turns Match | Cues Along Route | Longest Uncued Stretch |
|---|---:|---:|---:|---:|---|---:|---:|
| `A1-L2-01-2B` → `A1_L2_lift` | L2 | **170.0 ft**, 3 turns | **168.21 ft**, 3 turns | `+1.79 ft` (**1.06%**) | PASS | 5 | **67.0 ft** |
| `A1-L4-04-3B` → `A1_L4_lift` | L4 | **103.5 ft**, 3 turns | **101.81 ft**, 3 turns | `+1.69 ft` (**1.66%**) | PASS | 1 | **101.0 ft** |
| `D-L4-01-3B` → `D_L4_lift` | L4 | **89.4 ft**, 2 turns | **89.37 ft**, 2 turns | `+0.03 ft` (**0.03%**) | PASS | 1 | **86.9 ft** |

## Step-by-Step Coordinates for 5-Minute Rhino/Plan Hand-Check

### 1. `A1-L2-01-2B` → `A1_L2_lift` (Level 2)
- **Raw `.3dm` anchor objects:** `A1-L2-01-2B court face glass door` → `A1 lift (summit core) door L2` (porch centerlines extracted directly from `Outdoor rooms::Porches`).
- **`routes.py` waypoints:** `(1037.5, 731.2) → (1033.5, 731.2) → (1033.5, 741.7) → (1186.5, 741.7) → (1186.5, 744.2)` → **170.0 ft**, **3 turns**.
- **Raw `.3dm` waypoints:** `(1035.79, 731.29) → (1033.5, 731.29) → (1033.5, 741.7) → (1186.5, 741.7) → (1186.5, 744.2)` → **168.21 ft**, **3 turns** (`Δ = 1.06%`).
- **Wayfinding cues along route:** The climb A1 Z1 (green to L2) b @ 67.0 ft; The climb A1 Z2 (L2 to the Melrose gate) a @ 69.5 ft; The climb A1 Z2 (L2 to the Melrose gate) b @ 85.5 ft; The climb A1 Z2 (L2 to the Melrose gate) c @ 101.5 ft; A1 lift (summit core) arrival @ 167.5 ft (longest uncued stretch: **67.0 ft**).

### 2. `A1-L4-04-3B` → `A1_L4_lift` (Level 4)
- **Raw `.3dm` anchor objects:** `A1-L4-04-3B court face glass door` → `A1 lift (summit core) door L4` (porch centerlines extracted directly from `Outdoor rooms::Porches`).
- **`routes.py` waypoints:** `(1178.0, 801.2) → (1161.5, 801.2) → (1161.5, 741.7) → (1186.5, 741.7) → (1186.5, 744.2)` → **103.5 ft**, **3 turns**.
- **Raw `.3dm` waypoints:** `(1176.31, 801.2) → (1161.5, 801.2) → (1161.5, 741.7) → (1186.5, 741.7) → (1186.5, 744.2)` → **101.81 ft**, **3 turns** (`Δ = 1.66%`).
- **Wayfinding cues along route:** A1 lift (summit core) arrival @ 101.0 ft (longest uncued stretch: **101.0 ft**).

### 3. `D-L4-01-3B` → `D_L4_lift` (Level 4)
- **Raw `.3dm` anchor objects:** `D-L4-01-3B north door` → `D lift (summit core) door L4` (porch centerlines extracted directly from `Outdoor rooms::Porches`).
- **`routes.py` waypoints:** `(1264.55, 927.8) → (1264.55, 930.7) → (1180.55, 930.7) → (1180.55, 928.2)` → **89.4 ft**, **2 turns**.
- **Raw `.3dm` waypoints:** `(1264.55, 927.84) → (1264.55, 930.7) → (1180.55, 930.7) → (1180.55, 928.2)` → **89.37 ft**, **2 turns** (`Δ = 0.03%`).
- **Wayfinding cues along route:** D lift (summit core) arrival @ 86.9 ft (longest uncued stretch: **86.9 ft**).

## Whole-Building `v55` Route Summary (All 46 Homes)
- Homes whose drawn route lines reach the building lift on the same level: **46/46** (max length `213.5 ft`, max turns `8`, max uncued stretch `211.0 ft`). That is about the drawn lines only. **Way to the lift (corrected 2026-12-22):** on `v55` plan data something stands across it for **32** homes and **14** are unmeasured, so no home is counted as reaching a lift (`homes_reaching_lift = None`).
- **Way out to the street (corrected 2026-12-22):** on `v55` plan data something stands across the way out of **32** homes and **14** are unmeasured (`all_units_continuous_egress_to_row = False`). Things only in the 3D model were not checked, so no home is passed. This section used to say 46/46, which only meant that the drawn lines connect.
- The drawn lines connect every home to **5 surveyed Level-1 exterior public right-of-way exits** (explicitly excluding interior landing links, fixed per Codex Audit #3 `B3`):
  - **Melrose Ave frontage (`y = 702.2 ft`):** `A1 hinge stair discharge` `(1134.5, 702.2)`, `A1 north stair discharge` `(1138.5, 702.2)`, `Village classroom second exit` `(1027.0, 702.2)` — each connected by drawn lines to `46/46` homes.
  - **Madison Ave frontage (`x = 1317.0 ft`):** `D ground front walk` `(1317.0, 898.7)`, `D rear service walk` `(1317.0, 936.2)` — each connected by drawn lines to `46/46` homes (via Building D's Level-1 stair discharge links at `(1171.55, 933.7)` and `(1302.05, 930.7)`).
- **Cue distance consistency (`M6`):** `cues_along` uses exact `edge_weights` from `shortest_path` across both horizontal segments and vertical stair flights (verified on the summit-L6 flight: `15.0 ft` route == `15.0 ft` uncued stretch).

## Reproducibility
The 32 blocked and 14 unmeasured homes come from the full `v55` plan data and are checked by `evals/test_egress_blocked.py`. The command below reads the saved route file, which holds no objects, so it rewrites this page with all 46 homes unmeasured.

```bash
PYTHONDONTWRITEBYTECODE=1 python3 evals/independent_r4_rhino_check.py
```
