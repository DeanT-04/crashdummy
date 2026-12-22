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
