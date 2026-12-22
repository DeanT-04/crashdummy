<p align="center">
  <img src="docs/assets/banner.png" alt="Crashdummy — break it on screen, build it once" width="100%">
</p>

<p align="center">
  <a href="#quick-start"><img alt="Python 3.12+" src="https://img.shields.io/badge/python-3.12%2B-F7B90A?style=flat-square&labelColor=12151A"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-3FB39D?style=flat-square&labelColor=12151A"></a>
  <a href="#platform-support"><img alt="Tested on Windows" src="https://img.shields.io/badge/tested%20on-Windows%2011-2F7FB8?style=flat-square&labelColor=12151A"></a>
  <a href="#does-the-solver-get-it-right"><img alt="Textbook checks within 0.6%" src="https://img.shields.io/badge/textbook%20checks-within%200.6%25-CF2E24?style=flat-square&labelColor=12151A"></a>
</p>

---

**Crashdummy lets an AI assistant design a physical part, stress test it and show you the result in 3D, all on your own computer.** It is an MCP server for engineers and hobbyists: your assistant writes the part as a short Python script, a real finite-element solver loads it until you know where it is weak, and a local viewer shows the stress and the bending.

> **Why "Crashdummy"?** A crash-test dummy takes the hit so that nobody else has to. Here the part on screen takes it, before you spend money, metal or filament on the real one.

> [!NOTE]
> **Status: 0.1.0 — early, but working.** Building, solving, STEP export, the viewer and all five MCP tools are tested on Windows 11, and a fresh Claude Code session has designed, tested and exported a bracket using only the tools. The hands-on parts of the viewer are new: they were checked in Chromium browsers on the two example designs. macOS, Linux and other MCP clients (Codex, Google Antigravity, local models) should work but have not been tried. Results are estimates: have a qualified person check anything that could hurt someone.

## What it does

- **Designs by script** — parts are [build123d](https://github.com/gumyr/build123d) Python with named sizes, so a change is one number and every version is readable text.
- **Tests with limits set first** — a test file names the supports, loads, safety factor and largest allowed movement. If an assistant later loosens them, the result says so.
- **Says when it is unsure** — every test is solved on two meshes, and you get a warning if the peak stress has not settled or sits beside a support.
- **Shows it properly** — real material looks, soft shadows, a stress map with your limit marked, exaggerated bending, and the load and support positions.
- **Lets you put your hands on it** — drag a size and the part is rebuilt and retested; measure, cut a section, pin a note for the assistant, or set two versions side by side.

<p align="center">
  <img src="docs/assets/viewer-model.png" alt="A steel bracket under an oak shelf in the viewer" width="49%">
  <img src="docs/assets/viewer-stress.png" alt="The same bracket's stress map, bending, loads and results" width="49%">
  <img src="docs/assets/viewer-sizes.png" alt="A slider for every size; a shorter rib has just failed its test" width="49%">
  <img src="docs/assets/viewer-compare.png" alt="Two versions of the bracket side by side with mass, stress, safety factor and movement" width="49%">
  <img src="docs/assets/viewer-section.png" alt="The bracket, shelf and wall cut through the middle, with a measurement" width="49%">
  <img src="docs/assets/viewer-notes.png" alt="A note pinned to the bracket's rib" width="49%">
</p>

## Features

<table>
  <tr>
    <td width="33%" valign="top">
      <h3>Parametric parts</h3>
      Single parts or whole assemblies in build123d, with 150+ named materials and their looks.<br><br><sub><b>Available</b></sub>
    </td>
    <td width="33%" valign="top">
      <h3>Stress tests</h3>
      Linear static analysis in CalculiX on second-order tetrahedra: peak stress, safety factor, movement and support forces.<br><br><sub><b>Available · one solid part at a time</b></sub>
    </td>
    <td width="33%" valign="top">
      <h3>Realistic supports</h3>
      Hold a part only under its screw heads instead of welding a whole face, which makes parts look stronger than they are.<br><br><sub><b>Available · wall contact not modelled</b></sub>
    </td>
  </tr>
  <tr>
    <td width="33%" valign="top">
      <h3>3D viewer</h3>
      Runs in any modern browser and updates itself when a design is rebuilt or retested.<br><br><sub><b>Available</b></sub>
    </td>
    <td width="33%" valign="top">
      <h3>STEP export</h3>
      One file per part, ready for other CAD programs.<br><br><sub><b>Available</b></sub>
    </td>
    <td width="33%" valign="top">
      <h3>Live sliders</h3>
      Let go of a size and the part is rebuilt and its saved tests rerun. Keep the sizes you like; the script is not changed.<br><br><sub><b>Available · about a minute for the example bracket</b></sub>
    </td>
  </tr>
  <tr>
    <td width="33%" valign="top">
      <h3>Look inside</h3>
      Measure between two points, cut a section along x, y or z, and pull an assembly apart. Millimetres or inches.<br><br><sub><b>Available</b></sub>
    </td>
    <td width="33%" valign="top">
      <h3>Notes</h3>
      Click a spot and write what you want changed. Your assistant can read it and mark it done.<br><br><sub><b>Available</b></sub>
    </td>
    <td width="33%" valign="top">
      <h3>Compare versions</h3>
      Keep a version, then see two side by side with one camera, their mass, peak stress, safety factor and movement.<br><br><sub><b>Available</b></sub>
    </td>
  </tr>
</table>

## Quick start

**You need:** [uv](https://docs.astral.sh/uv/), [Pixi](https://pixi.sh) and, for pictures inside the chat, Chrome or Edge.

```bash
# 1. Get the code
git clone https://github.com/DeanT-04/crashdummy
cd crashdummy

# 2. Install the Python packages, then the CalculiX solver (into this folder only)
uv sync
pixi install --manifest-path solver

# 3. Build and test the example bracket
uv run crashdummy build wall_bracket
uv run crashdummy test wall_bracket front_lean

# 4. Look at it: http://127.0.0.1:8765
uv run crashdummy view
```

## Using it with an AI assistant

**Claude Code:** open this folder. It finds the server in `.mcp.json` and asks you to approve it.

**Other MCP clients** can start the same stdio server. Most take a block like this:

```json
{
  "mcpServers": {
    "crashdummy": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/crashdummy", "crashdummy", "mcp"],
      "env": { "CRASHDUMMY_DIR": "/path/to/your/work" }
    }
  }
}
```

`CRASHDUMMY_DIR` is the folder that holds your `designs/` and `builds/`. Leave it out to use the repository itself.

Then ask for something:

> Design a steel bracket for a 200 mm shelf. It has to take 40 kg on the front edge with a safety factor of 2. Show me where it is weakest.

## Hands on in the viewer

- **Sizes.** Every number in `model(...)` gets a slider from half to double its default, and yes/no values get a switch. To choose a range yourself, add `ranges = {"width": (30, 80)}` to the script, or `(30, 80, 5)` to set the step too.
- **Keep these sizes** saves them in `designs/<design>/user/sizes.json`. Later builds, from the assistant or the command line, start from them, and the reply says so. If a build overrides one, the reply says that too.
- **A changed size does not move the test.** Loads and supports stay at the positions in the test file. If one no longer touches the part, the viewer says the test could not run. If it still does, the result carries a warning to check it.
- **Versions** are kept in `builds/<design>/versions/`, which is not in git. Delete a folder there to remove one.
- **Keyboard.** With the 3D view focused, arrows turn it, Shift and arrows move it, `+` and `-` zoom. While a tool is on, Enter picks the point under the cross and Esc stops.

## How it works

```mermaid
flowchart LR
  A[AI assistant] -- MCP --> B[Crashdummy]
  B --> C[build123d script]
  C --> D[STEP file]
  D --> E[Netgen mesh ×2]
  E --> F[CalculiX]
  F --> G[Verdict and warnings]
  G --> A
  C --> H[3D viewer]
  F --> H
```

<details>
<summary><b>The example bracket failed first</b></summary>

The bracket's load and limits were committed before the first solve. Version one, with a 120 mm rib, failed: safety factor 1.07 where 2 was needed. The limits stayed, the rib grew to 165 mm, and it reached an estimated 2.20. The working is in [hand_calc.md](designs/wall_bracket/hand_calc.md).

</details>

## Does the solver get it right?

These run as automated tests against known answers:

| Case | Solver | Textbook | Difference |
|---|---|---|---|
| Stretched bar, stress | 50.00 MPa | 50 MPa | 0.00% |
| Stretched bar, stretch | 0.0250 mm | 0.0250 mm | 0.00% |
| Cantilever, tip movement | 0.2005 mm | 0.2016 mm | −0.53% |
| Cantilever, root stress | 30.00 MPa | 30 MPa | 0.00% |
| Plate with a hole, peak stress | 62.99 MPa | 62.80 MPa | +0.30% |

Not covered: yielding, buckling, vibration, fatigue, impact, heat, contact between parts, welds, and the screws themselves.

## Platform support

| System | State |
|---|---|
| Windows 11 | Tested |
| macOS, Linux | The CAD, meshing and solver packages publish builds for them; not tried yet |

## Tools and commands

| MCP tool | Command | What it does |
|---|---|---|
| `build_model` | `crashdummy build <design>` | Runs the design script; returns sizes, masses and faces |
| `run_stress_test` | `crashdummy test <design> <test>` | Solves a test and judges it against its limits |
| `render` | `crashdummy view` | Opens the viewer; the MCP tool also returns a picture |
| `export_step` | `crashdummy export <design>` | Lists the STEP files |
| `user_notes` | | Reads the notes and sizes you left in the viewer, and marks a note done |

Run the tests with `uv run pytest`.

<details>
<summary><b>Project structure</b></summary>

```text
designs/<design>/model.py      the part, as a Python script
designs/<design>/<test>.json   a stress test: supports, loads, limits
designs/<design>/user/         sizes and notes you kept in the viewer, not in git
builds/                        generated files, not in git
solver/                        installs CalculiX
src/crashdummy/core.py         builds designs and judges tests
src/crashdummy/solve.py        meshes with Netgen, solves with CalculiX
src/crashdummy/server.py       MCP server
src/crashdummy/user.py         kept sizes, notes and versions
src/crashdummy/viewer.py       serves the viewer and runs its jobs
src/crashdummy/viewer_files/   the 3D viewer
tests/                         textbook cases, the whole pipeline, the viewer's server and its security
```

</details>

## Security and privacy

Design scripts are ordinary Python and run with your account's access, without a sandbox. The viewer can rebuild designs and save your sizes, notes and versions. It is reachable only from your own computer, and it refuses requests that come from other websites. Details are in [SECURITY.md](docs/SECURITY.md).

## Roadmap

- [x] Sliders in the viewer that rebuild and retest
- [x] Measure, cut a section, and pull an assembly apart
- [x] Notes for the assistant, and two versions side by side
- [ ] Open existing STEP and STL files and test them
- [ ] 3D-print files with printability checks, laser outlines, parts and cut lists
- [ ] Let the solver suggest a lighter or stronger version within your limits
- [ ] Vibration, buckling and heat; contact with walls and screws
- [ ] Moving joints and collision checks

The reasoning and order are in [ROADMAP.md](docs/ROADMAP.md).

## Trademarks

Crashdummy is an independent project. It is not affiliated with or endorsed by Anthropic, whose Claude, Claude Code and 3D Builds are named here only to say what works with it and what it is compared with.

## License

[MIT](LICENSE) © 2026 DeanT-04

Crashdummy installs these separately, under their own licences: build123d (Apache-2.0), nanocct and Open CASCADE (Apache-2.0 and LGPL-2.1), Netgen (LGPL-2.1), NumPy (BSD) and the MCP SDK (MIT). CalculiX (GPL-2.0-or-later) runs as a separate program and is not included. three.js (MIT) is included in the viewer.
