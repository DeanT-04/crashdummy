# Roadmap

The goal is the best free tool for designing a physical part with an AI assistant and finding out whether it holds, for engineers and hobbyists alike. The reference point is Claude's 3D Builds, which does more than Crashdummy today, especially in the viewer and in getting a part made.

## Where things stand

| | Crashdummy 0.1.0 | Gap to close |
|---|---|---|
| Open source, runs on your computer, choice of AI client | Yes | |
| Solver checked against textbook cases in the open | Yes | More cases |
| Mesh check on every stress test | Yes | |
| Limits recorded, with a warning if they are loosened | Yes | |
| Change sizes in the viewer | No | P1 |
| Measure, section, explode | No | P1 |
| Import STEP, STL | No | P2 |
| 3MF, STL and DXF export; print checks; cut lists | No | P2 |
| Motion and physics | No | P4 |

## P1: hands on the model

- Sliders for every size in the design script. Letting go rebuilds the part and reruns its tests.
- Measure between points, cut a section, pull an assembly apart.
- Click a spot on the model to leave a note that the assistant can read.
- Compare two versions side by side, with their safety factors.
- Millimetres or inches.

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
