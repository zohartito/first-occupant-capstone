# v55 Brief Review Findings — Zohar's 5-Minute Marking Sheet (`V55-FINDINGS.md`)

**Model:** `v55` (`P3_MODEL_V55_ZT.3dm`, 2026-11-30) · **Coverage:** `44/46` homes measured (`58` bedrooms, `10` playrooms; `2` bridge LINK homes `A1-L3-LINK1-2B`, `D-L3-LINK2-2B` envelope-only/unmeasured) · **Rules run:** all `11/11` checkable lines of the 302A brief ([`runs/r2-v55/v55_brief_run.json`](runs/r2-v55/v55_brief_run.json), [`trace.jsonl`](runs/r2-v55/trace.jsonl)) · **Evidence gate:** `PASS (0 unmeasured)` · **Result:** **4 findings flagged**, **7 checkable lines pass**.

> **Recorded User #1 Marks (Dec 8, 2026 · [`store/marks.json`](store/marks.json)):** **`4/4` marked** — `F1` (`min_trash_sf`): **`right`** · `F2` (`max_height_ft`): **`accept`** · `F3` (`amenity_min_sf`): **`accept`** · `F4` (`total_units`): **`wrong`** (auto-generated regression test `UREG-001` in [`evals/user_regressions.json`](evals/user_regressions.json)). **Live human wrong-share counter-metric: `1/4 (25.0%)`.**
>
> **Follow-through on `F1` (Dec 8, 2026):** Zohar acted on this finding. The next studio model, `v56` (`302A/P3/massing/2026-12-08-v56/README.md`, built by the 302A session), records the Parcel D trash room going from `63.0` to `141.75 sf`. That number comes from the 302A model's own check; `v56` has not yet been run through First Occupant.
>
> **Easiest way to update or add marks (1 click):** Run `python3 workbench.py` and open **Tab 3 (v55 Studio Audit & Marks)** at `http://127.0.0.1:8777`, OR use the CLI commands below (they automatically look up `runs/r2-v55/store` and save directly to canonical `store/marks.json`).

![v55 Plan Locations and Height Breakdown](runs/r2-v55/v55_findings_plan.png)

*(Bedroom floor plans L2–L6: [`runs/semester/plans/v55_plan.png`](runs/semester/plans/v55_plan.png) — 57/58 measured bedrooms pass; `D-L4-01-3B:MICRO BEDROOM` is `119.5 ft²`, `0.5 ft²` short. Corrected 2026-12-22.)*

---

## Findings Requiring Your Mark (4 Flagged)

### F1 · Parcel D Trash Room Area (`building:min_trash_sf`)
- **Brief citation (p. 3, Programmatic Requirements, `S064`):** *"(1) 100 ft2 Trash room per building, multi story buildings can be serviced by chutes passing through each story."*
- **Compiled rule:** `building.min_trash_sf >= 100.0 ft2`
- **Measured (code):** **`63.0 ft²`** (`-37.0 ft²` below `100 ft²`) — Parcel A1 trash room passes at `162.0 ft²`; Parcel D (`D trash room (under the chutes)`) is `63.0 ft²`.
- **Plan location:** Parcel D Ground Level, northwest service corner at `(1188.0, 923.0)` — marked **F1** in red on [`v55_findings_plan.png`](runs/r2-v55/v55_findings_plan.png).
- **Brief wording check (don't overstate):** The brief allows multi-story buildings to be *serviced by chutes passing through each story*, and your room is literally designed as `D trash room (under the chutes)` (with `Ground floor::Trash chutes, two per lift (V55 r1)` in the `.3dm`). However, the chute clause permits vertical collection on upper stories without explicitly reducing the `100 ft²` ground-floor trash-room area per building. This is a real literal shortfall (`63` vs `100 ft²`) where chute service is your plausible architectural defense.
- **Your mark:** `[ ] right` · `[ ] wrong` · `[ ] I'll change it` · `[ ] I accept it as is`  
  *(CLI: `python3 -m first_occupant mark --version v55 --finding building:min_trash_sf --as right --note "..."` — swap `right` for `wrong`, `change`, or `accept`)*

### F2 · Maximum Building Height (`building:max_height_ft`)
- **Brief citation (p. 4, Additional Design Criteria, `S089`):** *"Max. building height: 75 ft"*
- **Compiled rule:** `building.max_height_ft <= 75.0 ft`
- **Measured (code):** **`78.293 ft`** (`+3.293 ft` over `75.0 ft`). Breakdown from `P3_MODEL_V55_ZT.3dm`: L6/L7 main roof slab = `66.0 ft`; A1 lift summit core 12" roof curb = `75.50 ft`; **S4 summit pitched canopy steel truss = `78.293 ft`** (display-only `PEEL3` roof shade facets reach `79.021 ft`, excluded by display-layer filter).
- **Plan location:** Parcel A1 Melrose roof (Level 7 summit canopy mesh peak vertex) at `(1158.7, 711.9, 78.293)` — marked **F2** in red on [`v55_findings_plan.png`](runs/r2-v55/v55_findings_plan.png) (plus elevation bar chart on right panel).
- **Brief wording check (don't overstate):** The brief gives only a flat `75 ft` number (`S089`) with no written parapet, mechanical-overrun, or open-canopy exception. Every occupied floor and main roof slab (`66.0 ft`) is well under `75 ft`; only the open steel roof canopy (`78.293 ft`) and the 12" elevator core curb (`75.50 ft`) project above `75 ft`. Note: if you mark `accept`, Round-3 `marks.py` will mute this finding ONLY while measured height stays `<= 78.293 ft` and the cap stays `>= 75 ft`.
- **Your mark:** `[ ] right` · `[ ] wrong` · `[ ] I'll change it` · `[ ] I accept it as is`  
  *(CLI: `python3 -m first_occupant mark --version v55 --finding building:max_height_ft --as accept --note "..."` — swap `accept` for `right`, `wrong`, or `change`)*

### F3 · Smallest Amenity Space (`building:amenity_min_sf`)
- **Brief citation (p. 3, Programmatic Requirements, `S060`):** *"Amenity spaces can vary in size according to use, but should be approximately 600 ft2 each."*
- **Compiled rule:** `building.amenity_min_sf >= 600.0 ft2` *(disclosed assumption: interpreted "approximately 600 ft2" as a strict `>= 600` floor)*.
- **Measured (code):** **`456.0 ft²`** (`-144.0 ft²`, `-24%`) on `D open-air room`. Your other two ground-floor amenity spaces pass: `D community room = 616.0 ft²` and `D BCC family room = 1,188.0 ft²` (`3` amenities total vs brief's `2` required; mean `753.3 ft²`).
- **Plan location:** Parcel D Ground Level, central bay at `(1250.0, 916.2)` — marked **F3** in amber on [`v55_findings_plan.png`](runs/r2-v55/v55_findings_plan.png).
- **Brief wording check (don't overstate):** The brief explicitly says spaces *"can vary in size according to use, but should be approximately 600 ft2 each"*, and `S059` asks for `(2)` amenity spaces — you already have two rooms `>= 600 ft²` (`616` and `1,188 ft²`) plus a third bonus open-air room at `456 ft²`.
- **Your mark:** `[ ] right` · `[ ] wrong` · `[ ] I'll change it` · `[ ] I accept it as is`  
  *(CLI: `python3 -m first_occupant mark --version v55 --finding building:amenity_min_sf --as accept --note "..."` — swap `accept` for `right`, `wrong`, or `change`)*

### F4 · Total Units & Educational Area Compiled as Exact Equality (`building:total_units`)
- **Brief citation (p. 2, Design Problem, `S036`):** *"You are being asked to design a building (or collection of buildings) to transform campus to village by adding 40 units of housing and 5,000 sf of educational space."*
- **Compiled rule:** `all_of([total_units == 40, education_sf == 5000])` *(disclosed assumption: compiled isolated sentence as `==` rather than `>=`)*.
- **Measured (code):** **`total_units = 46 units`** (`+6`) and **`education_sf = 5,325.2 ft²`** (`+325.2 ft²`).
- **Plan location:** Whole-site program across Parcels A1 + D (`46` homes across L2–L6; `3` ground-floor BCC classroom zones totaling `5,325.2 ft²` on Parcel A1 in [`v55_findings_plan.png`](runs/r2-v55/v55_findings_plan.png)).
- **Brief wording check (real tool limitation):** This Round-2 single-sentence finding is a **false alarm (`wrong`)**. Page 2 (`S033`, Parcel D) states: *"If using this site, you must replace the 6 existing units which were demolished (requiring 6 additional units somewhere)."* Because you built on Parcel D, `40 + 6 = 46` units is **exact**, and `5,325.2 ft²` satisfies `S062`'s *"~5,000 sf"*. Round 3 added `--context` / `brief_context`, which passed blind Batch 4 `D07` (`education_sf >= 5500` on an inclusive minimum), though Workbench Preset 4 (`"Add 40 units..."`) still triggers `total_units == 40` on 2/2 Dec 8 re-tests. Marking `wrong` below turns it into a permanent regression test in `evals/user_regressions.json`.
- **Your mark:** `[ ] right` · `[ ] wrong` · `[ ] I'll change it` · `[ ] I accept it as is`  
  *(CLI: `python3 -m first_occupant mark --version v55 --finding building:total_units --as wrong --note "..."` — swap `wrong` for `right`, `change`, or `accept`)*

---

## Checkable Brief Lines With Zero Findings on `v55` (7 of 11)

> **Scope note (full vs. partial measurement):** `S065`, `S066`, `S094`, and `S095` directly measure the numeric rule on `v55` (`S066` checks common laundry rooms — brief allows waiving common laundry if in-unit machines exist, which are not modeled). Three rows are **partial measurements**: `S011` checks only `bcc_share_pct >= 20`, `S088` checks one site-wide ratio (`open_space_pct >= 15`), and `S092` checks the stair-count field (`min_egress_routes_per_building >= 2`).

| ID (Page) | Brief Requirement | Compiled Check (Scope) | Measured in `v55` | Status |
|---|---|---|---:|---|
| `S011` (pp. 1–2) | 40 units, 8 (20%) affordable to BCC families | `bcc_share_pct >= 20` *(partial: BCC share floor only)* | `21.7%` (`10/46` units, all 10 `2+ BR`) | **PASS** |
| `S065` (p. 3) | (1) 100 ft² mail & package area per residential building | `min_mail_sf >= 100` *(full)* | `100.0 ft²` (D) / `467.5 ft²` (A1) | **PASS** |
| `S066` (p. 3) | (1) 100 ft² laundry room per building *(if not in-unit)* | `min_laundry_sf >= 100` *(common-room floor)* | `196.0 ft²` (D) / `569.5 ft²` (A1) | **PASS** |
| `S088` (p. 4) | Open / outdoor space: 15% net floor area minimum | `open_space_pct >= 15` *(partial: site-wide ratio)* | `55.9%` (`24,008.6 / 42,926.0 ft²`) | **PASS** |
| `S092` (p. 4) | 2 egress routes per building minimum | `min_egress_routes_per_building >= 2` *(partial: stair count)* | `2` (D) / `3` (A1) | **PASS** |
| `S094` (p. 4) | 2 elevators max per building | `max_elevators_per_building <= 2` *(full)* | `1` (A1) / `1` (D) | **PASS** |
| `S095` (p. 4) | All bedrooms `>= 120 ft²` & fit 1 queen or 2 singles | `clear_sf >= 120 AND (queen OR 2 singles)` *(full on measured rooms)* | `57/58` measured pass *(2 LINK unmeasured)*; `D-L4-01-3B:MICRO BEDROOM` = `119.5 ft²` *(it fits the beds)* | **FAIL** *(corrected 2026-12-22: the saved run said `58/58` because it measured walls the model hides; this page's totals, 4 flagged and 7 passing, are still that run's)* |
