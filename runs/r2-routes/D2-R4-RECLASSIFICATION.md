# R4 Step 2 · 302A Brief Reclassification With Route Metrics (`D2-R4-RECLASSIFICATION.md`)

- **Date:** 2026-12-07T21:25:28-0800 · **Model:** `mlx-community/Qwen3.8-27B-4bit` · **Elapsed:** `631.73 s`
- **Route fields exposed on `v55`:** `homes_reaching_lift, max_door_to_lift_ft, max_door_to_lift_turns, max_uncued_route_stretch_ft, homes_with_continuous_egress_to_row, all_units_continuous_egress_to_row`
- **Coverage:** **149/149 (100.0%)**, **0 silent choices**, D3 Evidence Gate: **PASS**
- **Round 1 → Round 2 (R4) Checkable Brief Lines:** **`11/149` → `12/149`** (delta **`+1`**)
- **D4 Independent Audit:** **PASS** — `90/90 (100.0%) unique-sample agreement across 15 versions (unique=True, threshold >=98% on >=40)`

## Newly Checkable Sentences (Unlocked in Round 2)

| ID | Previously (Dec 6) | Brief Sentence | Compiled Spec(s) | `v55` Findings |
|---|---|---|---|---:|
| `S018` | needs_clarification | Nothing is allowed to be built for 15’-0” in height in this zone. | `[{"applies_to": "building", "metric": "max_height_ft", "op": "<=", "value": 15}]` | 1 |
| `S062` | cannot_check | * ~5,000 sf of educational space, on the ground or limited second floor. | `[{"applies_to": "building", "metric": "education_sf", "op": ">=", "value": 5000}]` | 0 |
| `S093` | cannot_check | Egress routes must continue from the door of each unit to a public right of way. | `[{"applies_to": "building", "metric": "all_units_continuous_egress_to_row", "op": "==", "value": true}]` | 0 |

## All Checkable Brief Sentences After R4

| ID | Brief Sentence | Compiled Spec(s) | `v55` Findings |
|---|---|---|---:|
| `S018` | Nothing is allowed to be built for 15’-0” in height in this zone. | `[{"applies_to": "building", "metric": "max_height_ft", "op": "<=", "value": 15}]` | 1 |
| `S060` | Amenity spaces can vary in size according to use, but should be approximately 600 ft2 each. | `[{"applies_to": "building", "metric": "amenity_min_sf", "op": ">=", "value": 600}]` | 1 |
| `S062` | * ~5,000 sf of educational space, on the ground or limited second floor. | `[{"applies_to": "building", "metric": "education_sf", "op": ">=", "value": 5000}]` | 0 |
| `S064` | * (1) 100 ft2 Trash room per building, multi story  buildings can be serviced by chutes passing through each story. | `[{"applies_to": "building", "metric": "min_trash_sf", "op": ">=", "value": 100}]` | 1 |
| `S065` | * (1) 100 ft2 Mail and Package area per residential building. | `[{"applies_to": "building", "metric": "min_mail_sf", "op": ">=", "value": 100}]` | 0 |
| `S066` | * (1) 100 ft2 Laundry room per building (unless in-unit laundry is provided.) | `[{"applies_to": "building", "metric": "min_laundry_sf", "op": ">=", "value": 100}]` | 0 |
| `S088` | * Open / Outdoor space: 15% net floor area minimum for all buildings. | `[{"applies_to": "building", "metric": "open_space_pct", "op": ">=", "value": 15}]` | 0 |
| `S089` | * Max. building height: 75 ft | `[{"applies_to": "building", "metric": "max_height_ft", "op": "<=", "value": 75}]` | 1 |
| `S092` | * 2 egress routes per building minimum. | `[{"applies_to": "building", "metric": "min_egress_routes_per_building", "op": ">=", "value": 2}]` | 0 |
| `S093` | Egress routes must continue from the door of each unit to a public right of way. | `[{"applies_to": "building", "metric": "all_units_continuous_egress_to_row", "op": "==", "value": true}]` | 0 |
| `S094` | * 2 elevators max per building. | `[{"applies_to": "building", "metric": "max_elevators_per_building", "op": "<=", "value": 2}]` | 0 |
| `S095` | * All bedrooms to be 120 ft2 minimum and able to fit 1 queen size bed or 2 single beds. | `[{"applies_to": "bedroom", "all_of": [{"metric": "clear_sf", "op": ">=", "value": 120}, {"metric": "queen_fits", "op": "==", "value": true}, {"metric": "two_singles_fits", "op": "==", "value": true}]}]` | 0 |

## Honest Classification Audit (What Actually Changed vs. Noise; Editorial Addition)
*(Note: `evals/run_r4_d2_reclass.py` generates the numeric tables above; this audit section was added by hand to separate compiler classification counts from semantic accuracy.)*
- **True schema-driven unlock (`S093`):** Exposing `routes.py`'s `all_units_continuous_egress_to_row` directly unlocked **`S093`** (*"Egress routes must continue from the door of each unit to a public right of way"*) from `cannot_check` → `checkable` (`all_units_continuous_egress_to_row == True`). **Corrected 2026-12-22:** the Dec 7 run passed `S093` on `v55` (the `0` findings in the tables above) because the measure only checked that the drawn lines connect all 46 homes to the 5 surveyed exterior exits. It now also checks for things standing across them: on `v55` plan data `32` homes are blocked and `14` unmeasured (things only in the 3D model were not checked), so `S093` fails. On plan data it can fail or be unmeasured, never pass.
- **Compiler classification count vs. full semantic fidelity (`11/149 → 12/149`):** `12/149` is the compiler's `checkable` count (`+S018`, `+S062`, `+S093`; `-S011`, `-S036`). Disclosed limitations on the non-route shifts: `S018` over-applied whole-building `max_height_ft <= 15` to a local fire-lane clearance zone; `S062` dropped the *"ground or limited second floor"* placement constraint; `S095` compiled `queen_fits AND two_singles_fits` instead of `OR` on this run (`0` findings on `v55` because all 58 `v55` bedrooms fit both); `S011` and `S036` moved to `needs_clarification`. D4 (`90/90 = 100.0%`) validates room-metric truth, not these sentence interpretations; `149/149` classified, `0` silent area-basis choices, D3 Gate **PASS**.
