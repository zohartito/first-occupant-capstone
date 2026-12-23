# First Occupant (Slice B) — Studio Partner Marking Sheet (Tue Dec 8, 15 Minutes)

**Purpose (D15 + D10 Counter-Metric):** Run two separate 15-minute sessions on **Tuesday, Dec 8, 2026** with your two ARCH 302A studio partners (Partner 1 and Partner 2) reviewing **your own** `v54 (= v53) → v55` model diff ([`runs/semester/reports/v54_report.md`](runs/semester/reports/v54_report.md), [`runs/semester/reports/v55_report.md`](runs/semester/reports/v55_report.md), and [`runs/semester/diffs/v54_to_v55__partner_v54_v55.json`](runs/semester/diffs/v54_to_v55__partner_v54_v55.json)).

> **Privacy & scope rule:** Use **only Zohar's own saved models** (`P3_MODEL_V53_ZT.3dm` and `P3_MODEL_V55_ZT.3dm`). Do **not** load either partner's Rhino files or drawings into First Occupant.

---

## Before You Start (2-Minute Setup — Zohar Only)

1. Print two copies of this sheet (one per partner), or open it beside the generated artifacts:
   - [v54 report](runs/semester/reports/v54_report.md) (`v54` resolves to `v53`; per `2026-11-23-v54/README.md`, no model change occurred in `v54`)
   - [v55 report](runs/semester/reports/v55_report.md)
   - [v54 → v55 diff JSON](runs/semester/diffs/v54_to_v55__partner_v54_v55.json) (`0` fixed, **`1` new**, **`1` unchanged**)
   - [v55 plan PNG](runs/semester/plans/v55_plan.png) and [v29 plan PNG](runs/semester/plans/v29_plan.png)
   - [Offline semester timeline HTML](runs/semester/timeline.html) (51 versions, open directly in any browser)
2. Do **not** defend or explain away any comment before your partner marks it. Read each item aloud, let them verify the number against their knowledge of the building, and mark **one accuracy box (`Right` or `Wrong`)** plus whether it **`Would change the design`** (`Yes` / `No`).

---

## Timed 15-Minute Session Script (Run Once Per Partner)

| Minute | Duration | Step | What to do |
|---:|---:|---|---|
| **0:00 – 2:00** | 2 min | Context | Say in 2 sentences: *"This tool turns our 302A brief into Python checks over my saved Rhino models (`v6`–`v55`). Every number comes from code, not the AI. Tell me honestly if each comment on `v54 → v55` is right, wrong, or would actually change the design."* |
| **2:00 – 6:00** | 4 min | **Part A — Primary `v54 → v55` findings (`C1–C2`)** | Walk through the **2 actual diff findings** from `v54_to_v55__partner_v54_v55.json` (`C1` trash room NEW FAIL, `C2` max height UNCHANGED FAIL). Mark `Right` / `Wrong` / `Would change the design`. |
| **6:00 – 9:30** | 3.5 min | **Part B — Extended sanity & historical checks (`S1–S5`, `H1–H2`)** | Walk through the D2 `S060` amenity finding, boundary passes, honest refusals, and `v29 → v31` bedroom/playroom history (`timeline.html` + plan PNGs). Kept in a **separate tally** so passes/refusals never dilute the primary diff counter-metric. |
| **9:30 – 12:00** | 2.5 min | **Part C — Live unfamiliar rule test** | Ask partner for **one** plain-English rule to test live on `v55`: `python3 -m first_occupant review --version v55 --rule "<their rule>"`. |
| **12:00 – 15:00** | 3 min | **Part D — 3-Minute DVF Debrief** | Ask the 3 closing questions verbatim and record exact quotes. |

---

## Part A · Primary `v54 (= v53) → v55` Diff Findings (Counter-Metric Denominator)

**Session metadata:** Partner #: `[ 1 / 2 ]` · Date/Time: `______________` · Reviewer: `Zohar Tito`

*(Coverage notice printed on both reports: `44/46` homes measured from Zohar's saved `.3dm`; the two Parcel-A.1/D bridge homes `A1-L3-LINK1-2B` and `D-L3-LINK2-2B` are explicitly disclosed as unmeasured.)*

| ID | Diff Status (`v54 → v55`) | Exact First Occupant Finding (from `v55_report.md` & `v54_to_v55__partner_v54_v55.json`) | Right | Wrong | Would change the design? | Partner's 1-line note (why?) |
|---|---|---|:-:|:-:|:-:|---|
| **C1** | **NEW FAIL** (`BR-03`) | **`building:min_trash_sf` = `63.0 ft²`** (rule `>= 100 ft²`, tool call `v55-BR-03-0`). Parcel D's trash room dropped from `117.0 ft²` in `v54 (=v53)` to `63.0 ft²` in `v55` (Parcel A.1 stayed `162.0 ft²`). | `[ ]` | `[ ]` | `[ ] Yes` / `[ ] No` | |
| **C2** | **UNCHANGED FAIL** (`BR-02`) | **`building:max_height_ft` = `78.293 ft`** (rule `<= 75 ft`, tool call `v55-BR-02-0`). Exceeded the 75 ft brief cap in both `v54 (=v53)` (`78.253 ft`) and `v55` (`78.293 ft`) since `v50` (summit roof canopy/parapet). | `[ ]` | `[ ]` | `[ ] Yes` / `[ ] No` | |

---

## Part B · Extended Sanity Checks & Historical Context (Tracked Separately From Primary Diff Tally)

| ID | Category | Exact Output Shown (Source File) | Right | Wrong | Would change the design? | Partner's 1-line note |
|---|---|---|:-:|:-:|:-:|---|
| **S1** | **D2 Brief Finding** (`S060`) | **`building:amenity_min_sf` = `456.0 ft²`** (rule `>= 600 ft²` from `"should be approximately 600 ft2 each"`, tool call `796e4aef-4629-4663-bcc9-5a8f50dd25a2` in `runs/d2-brief/brief_classification.json`; amenity count also dropped `4 → 3`). | `[ ]` | `[ ]` | `[ ] Yes` / `[ ] No` | |
| **S2** | **Boundary Pass** (`BR-04`) | **`building:min_mail_sf` = `100.0 ft²`** (`>= 100 ft²`, PASS). Parcel D's mail/package room shrank from `303.8 ft²` in `v54` to exactly `100.0 ft²` in `v55` (zero margin; Parcel A.1 grew `156.8 → 467.5 ft²`). | `[ ]` | `[ ]` | `[ ] Yes` / `[ ] No` | |
| **S3** | **Room Finding** (`BR-01`) | **Bedrooms (`clear_sf >= 120 ft²` + bed fit): `1/58` failing** on `v55` (`D-L4-01-3B:MICRO BEDROOM` = `119.5 ft²`, and it does fit the beds. *Corrected 2026-12-22: until then this row said `0/58` failing and smallest `121.8 ft²`, measured from walls the model hides. The saved `v55` report dates from then and lists no bedroom finding*; `44/46` homes measured, bridge homes `A1-L3-LINK1-2B` & `D-L3-LINK2-2B` explicitly excluded). | `[ ]` | `[ ]` | `[ ] Yes` / `[ ] No` | |
| **S4** | **Program Pass** (`BR-05..07`) | **Program totals on `v55`:** Educational space `5,325.2 ft²` (`>= 5,000`, down from `5,567.0` in `v54`); open/outdoor space `55.9%` (`>= 15%`); laundry `min 196.0 ft²` (`>= 100`). | `[ ]` | `[ ]` | `[ ] Yes` / `[ ] No` | |
| **S5** | **Cannot-Check Refusals** (`D2`) | **Honest schema boundaries (`runs/d2-brief/D2-BRIEF-COVERAGE.md`):** Refuses to score fire lane (`S017`, `S021`), parking stalls (`S069–S072`), and ADA accessibility/bathrooms (`S090`, `S091`) because those geometry layers are absent from the extracted schema. | `[ ]` | `[ ]` | `[ ] Yes` / `[ ] No` | |
| **H1** | **History (`v29→v31`)** | **Micro-bedroom fix:** Flagged `10` bedrooms `< 120 ft²` clear in `v29` (`72.4–112.0 ft²`), tracked `9` fixed in `v30` (leaving `A1-L6-01-3B:MICRO BEDROOM` at `110.7 ft²`), and `0` failing in `v31`. | `[ ]` | `[ ]` | `[ ] Yes` / `[ ] No` | |
| **H2** | **History (`v29→v30`)** | **Playroom tradeoff:** Sliding the wardrobe wall east to fix micro bedrooms increased playrooms `< 90 ft²` free area from `5/10` (`v29`) to **`9/10`** (`v30` through `v55`). | `[ ]` | `[ ]` | `[ ] Yes` / `[ ] No` | |

---

## Part C · Live Unfamiliar Rule Test (Minutes 9:30 – 12:00)

- **Exact rule the partner typed/spoke:** `________________________________________________________________`
- **System outcome:** `[ ] Checked with measured numbers` · `[ ] Asked clarification` · `[ ] Honest cannot_check` · `[ ] Wrong / failed`
- **Partner's reaction:** `_____________________________________________________________________________`

---

## Part D · 3-Minute DVF Debrief (Minutes 12:00 – 15:00 — Ask Verbatim)

1. **Desirability (value vs. existing workflow):** *"If this ran automatically whenever we saved a new Rhino version this semester, which comment above (if any) would actually have saved us time or caught a bug before crit?"*
   - Answer: `_______________________________________________________________________________________`
2. **Trust & Friction (feasibility / adoption barrier):** *"What would make you distrust a comment from this tool and ignore it during crunch week?"*
   - Answer: `_______________________________________________________________________________________`
3. **Missing check (next-step signal):** *"Between `cannot_check` items (ADA bathrooms, corridors/egress paths, parking, daylight/sun) and better room diffs, what single check would make you actually open this next semester?"*
   - Answer: `_______________________________________________________________________________________`

---

## Part E · Counter-Metric Tally (Paste Into Memo Section 3 Before Wed Dec 9 PDF Upload)

Keep the **Primary `v54 → v55` Diff Findings** tally separate from the **Extended Sanity Checks** tally so passes/refusals never dilute the counter-metric:

### 1. Primary `v54 → v55` Diff Findings (`C1–C2`, 2 findings × 2 partners = 4 marks)
- **Marked `Right`:** `____ / 4` (`____%`)
- **Counter-Metric — Share of findings marked `Wrong`:** **`____ / 4` (`____%`)** *(Target: `< 10%`)*
- **Actionability — Marked `Would change the design = Yes`:** **`____ / 4` (`____%`)**

### 2. Extended Sanity & Historical Checks (`S1–S5` + `H1–H2`, 7 items × 2 partners = 14 marks)
- **Marked `Right`:** `____ / 14` (`____%`)
- **Marked `Wrong`:** `____ / 14` (`____%`)
- **Marked `Would change the design = Yes`:** `____ / 14` (`____%`)

### 3. Key Disagreement / Nuance to Quote in Section 3 (DVF Update)
- *(Example: if a partner marks `C2` (`max_height_ft = 78.293 ft`) as "`Right` measurement, `No` wouldn't change design because roof canopies/parapets are exempt" — record that verbatim. Separating a **measurement error** from a **brief-interpretation exception** is high-value interview evidence.)*
