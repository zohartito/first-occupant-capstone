# First Occupant Review — v30

- **Resolved model:** `v30`
- **Coverage:** 44/46 homes measured; unmeasured bridge homes: `A1-L3-LINK1-2B, D-L3-LINK2-2B`
- **Rule:** Every bedroom must have at least 120 square feet of clear floor area.
- **Status:** `checked` · **Findings:** 1 · **Evidence gate:** PASS (0 dropped)
- **Assumptions:** Rule explicitly specifies 'clear floor area', so clear_sf (area inside finished wall faces) is used.

## Findings (every number returned by code)

| Target | Metric | Measured | Rule | Prior Mark | Tool Call ID |
|---|---|---|---|---|---|
| `A1-L6-01-3B:MICRO BEDROOM` | `clear_sf` | **110.7 ft2** | `>= 120` | — | `0d2640a9-f7f8-46d4-8852-fc9be85c07be` |
