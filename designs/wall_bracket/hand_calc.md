# Wall bracket: load, pass criteria and hand calculation

Written before the first solve. Material: A36 steel at its lowest typical yield, 250 MPa, E = 200 GPa.

**Pass criteria for both tests:** safety factor on yield of at least 2, and no point moves more than 1 mm.

| Test | Load on one bracket |
|---|---|
| `shelf_load` | 500 N down (about 50 kg), spread evenly over the arm |
| `front_lean` | 400 N down (about 40 kg), 180 mm from the wall |

**Support:** clamped under the four M6 screw heads only. The wall itself is not modelled.

## Bending where the rib stops (y = 120 mm)

Beyond the rib the arm is a plain 50 x 5 mm plate: Z = 50 x 5² / 6 = 208.3 mm³.

- `front_lean`: M = 400 x (180 - 120) = 24 000 N·mm, so stress = **115 MPa** and safety factor = 2.17.
- `shelf_load`: M = (500 / 200) x 80² / 2 = 8 000 N·mm, so stress = **38 MPa** and safety factor = 6.5.

Plain bending theory leaves out the local rise at the end of the rib, so the solver should show more.

## Pull on the top screws

The rows are 149 - 30 = 119 mm apart, and the load's moment is taken by top screws pulling and bottom screws pushing.

- `front_lean`: 400 x (180 - 5) / 119 = **588 N** for the top pair, 294 N each.
- `shelf_load`: 500 x (100 - 5) / 119 = **399 N** for the top pair, 200 N each.

This ignores the moment each clamped screw seat can carry itself, so the solver should show a little less.

---

# Results (added after solving; load and criteria unchanged)

## First version, rib 120 mm long: FAILED

| Test | Peak stress | Safety factor (2 needed) | Movement (1 mm allowed) | Estimate |
|---|---|---|---|---|
| `front_lean` | 233 MPa | **1.07** | 0.64 mm | **FAIL** |
| `shelf_load` | 77 MPa | 3.26 | 0.23 mm | PASS |

The peak sits at the end of the rib, as predicted. Plain bending gives 115 MPa there; the solver shows about twice
that, because the narrow rib end concentrates the load. The top screw pair pulls 533 N against 588 N by hand (9% less).

## Second version, rib 165 mm long: passes

| Test | Peak stress | Safety factor (2 needed) | Movement (1 mm allowed) | Estimate |
|---|---|---|---|---|
| `front_lean` | 114 MPa | 2.20 | 0.14 mm | PASS |
| `shelf_load` | 78 MPa | 3.21 | 0.08 mm | PASS |

The rib now ends almost under the load, so the peak moves to the wall plate, where the rib stops above the lower screws
(z = -110). By hand, the lower screws push with 588 N over the 149 - 110 = 39 mm of plain plate below the rib. Depending
on how firmly the screw heads stop the plate turning, the bending stress is between 588 x 39 / 2 / 208.3 = 55 MPa (fully)
and 588 x 39 / 208.3 = 110 MPa (not at all), before any local rise at the rib end. The solver's 114 MPa fits that.

Not covered: the wall and its fixings, the screws themselves, welds, fatigue, and impact.
