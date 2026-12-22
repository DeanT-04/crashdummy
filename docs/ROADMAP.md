# Roadmap

The goal is the best free tool for designing a physical part with an AI assistant and finding out whether it holds, for engineers and hobbyists alike. The reference point is Claude's 3D Builds, which does more than Crashdummy today, especially in the viewer and in getting a part made.

## Where things stand

| | Crashdummy 0.1.0 | Gap to close |
|---|---|---|
| Open source, runs on your computer, choice of AI client | Yes | |
| Solver checked against textbook cases in the open | Yes | More cases |
| Mesh check on every stress test | Yes | |
| Limits recorded, with a warning if they are loosened | Yes | |
| Change sizes in the viewer, keep them, retest | Yes | Loads and supports do not follow the shape |
| Measure, section, explode | Yes | Stress inside a cut |
| Notes for the assistant, versions side by side | Yes | |
| Import STEP, STL | No | P2 |
| 3MF, STL and DXF export; print checks; cut lists | No | P2 |
| Motion and physics | No | P4 |

## P1: hands on the model (done)

- Sliders for every size in the design script. Letting go rebuilds the part and reruns its tests.
- Measure between points, cut a section, pull an assembly apart.
- Click a spot on the model to leave a note that the assistant can read.
- Compare two versions side by side, with their safety factors.
- Millimetres or inches.

Checked on the `wall_bracket` and `crashdummy` examples, on Windows 11, in Chromium browsers. Left for later:

- Loads and supports that follow the shape when a size changes. Now they stay where the test file puts them, and the result warns about it.
- Stress on the cut face. The solver's result is saved for the surface only, so the cut is drawn plain.
- Sliders in inches. Sizes are shown in the script's own units, because a script does not say which of its numbers are lengths.

## P2: make it real

- STL and 3MF export with checks for thin walls, overhangs and print direction.
- DXF outlines for laser cutting; parts, cut and shopping lists.
- Open an existing STEP or STL file and stress test it.

## P3: test what others skip

- Search for the lightest version that still meets the limits, and show every version tried.
- Weaker strength across the layers of a 3D print.
- Contact with walls, screw preload and screw strength.
- Buckling, vibration, heat and fatigue.
- A one-page test report with the limits, loads, mesh check and result.

## P4: make it move

- Hinges, slides and gears, with collision checks.
- Drop and impact tests. He is a crash-test dummy, after all.
