"""MCP server on stdio. Each job runs as a separate `crashdummy` process, so nothing a design
script, Netgen or CalculiX prints can reach stdout, which belongs to the protocol."""

import asyncio
import json
import os
import re
import subprocess
import sys
import threading

from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import core, viewer
from .spec import StressTest

mcp = MCPServer("crashdummy", instructions="""\
Design parts in build123d, stress test them with CalculiX and show them in 3D. Units: mm, N, MPa.
Order: build_model, run_stress_test, render, export_step.

A design is one Python script that defines model(...) with a default for every parameter and
returns a build123d part, or a list of parts. Give each part a lower-case label and a material:

    from build123d import *
    from bd_materials.materials.metals import mild_steel, MildSteel
    from bd_materials.finishes import powder_coat

    def model(length=100.0, thickness=5.0):
        plate = Box(length, 40, thickness)
        plate.label = "plate"
        plate.material = mild_steel(MildSteel.GA36_HOT_ROLLED, finish=powder_coat("#30363c"))
        return plate

Plain names work too: part.material = "alu_g6061_t6", "pla_generic" or "oak". An optional
view = (azimuth, elevation) in the script sets the first camera angle; azimuth 0 looks from +y.

Before the first solve, tell the user the load, supports, safety factor and deflection limit, and do
not loosen them to get a pass. Hold a part as it is really held: for a screw, fix the ring under its
head (at = a point on that ring, center = hole centre, radius = head radius), not a whole face.
Round inside corners, because stress at a sharp one rises without end as the mesh gets finer.
Compare the result with a hand calculation and pass on its warnings. Results are estimates that a
qualified person should check: say "estimated pass", never "safe".""")


async def _job(*arguments: str):
    """Run one CLI command and return its JSON result."""
    done = await asyncio.to_thread(
        subprocess.run, [sys.executable, "-m", "crashdummy.cli", *arguments],
        cwd=core.workspace(), stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
        errors="replace",
    )
    if done.returncode:
        raise ToolError(re.split(r"^error: ", done.stderr, flags=re.M)[-1].strip() or f"stopped with exit code {done.returncode}")
    return json.loads(done.stdout.strip().splitlines()[-1])


@mcp.tool()
async def build_model(design: str, script: str | None = None, params: dict[str, float | int | str | bool] | None = None,
                      faces: str | None = None) -> dict:
    """Build a design. Returns each part's size and mass. Building again removes the design's earlier
    test results.

    design: short lower-case name, e.g. "wall_bracket".
    script: the build123d Python script. If it builds, it replaces designs/<design>/model.py.
        Leave it out to build the saved script.
    params: values that replace the script's defaults for this build only.
    faces: a part's label, to also list its largest faces, with a point on each to use as `at` in a
        stress test.
    """
    return _brief(await _build(design, script, params), faces)


def _brief(summary: dict, faces: str | None) -> dict:
    """Leave out the face lists, which are most of the reply, except for the part asked about."""
    parts = {p["label"]: p for p in summary["parts"]}
    if faces and faces not in parts:
        raise ToolError(f"built, but there is no part {faces!r}; the design has {list(parts)}")
    listed = faces and parts[faces].get("like", faces)  # a repeated part refers to the first one's faces
    return summary | {"parts": [{k: v for k, v in p.items() if k != "faces" or p["label"] == listed}
                                for p in summary["parts"]]}


async def _build(design: str, script: str | None, params: dict | None) -> dict:
    arguments = ("build", design, "--params", json.dumps(params or {}))
    if script is None:
        return await _job(*arguments)
    file = core.design_dir(design) / "model.py"
    file.parent.mkdir(parents=True, exist_ok=True)
    before = (file.read_bytes(), file.stat().st_mtime) if file.exists() else None
    file.write_text(script, "utf-8")
    try:
        return await _job(*arguments)
    except ToolError:
        if before:  # a script that fails must not cost the user the one that worked
            file.write_bytes(before[0])
            os.utime(file, (before[1], before[1]))
        raise


@mcp.tool()
async def run_stress_test(design: str, test: str, spec: StressTest | None = None) -> dict:
    """Solve a stress test on a built design and return PASS or FAIL with peak stress, safety factor,
    deflection and the force at each support. It solves two meshes and reports how far the peak moved
    between them. Takes about half a minute.

    test: short lower-case name, e.g. "shelf_load".
    spec: saved as designs/<design>/<test>.json. Leave it out to run the saved test.
    """
    warnings = []
    if spec is not None:
        file = core.design_dir(design) / f"{core.checked(test)}.json"
        if file.exists():
            before = StressTest.model_validate_json(file.read_text("utf-8"))
            if spec.safety_factor < before.safety_factor:
                warnings.append(f"required safety factor lowered from {before.safety_factor} to {spec.safety_factor}")
            if spec.max_deflection > before.max_deflection:
                warnings.append(f"deflection limit raised from {before.max_deflection} to {spec.max_deflection} mm")
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(spec.model_dump_json(indent=2, exclude_defaults=True), "utf-8")
    result = await _job("test", design, test)
    return result | ({"warnings_to_tell_the_user": warnings} if warnings else {})


@mcp.tool()
async def render(design: str, test: str | None = None, azimuth: float | None = None, elevation: float | None = None) -> list:
    """Show a built design. Returns a link to the live 3D viewer, for the user to open, and a picture.

    test: show this test's stress map and bending instead of the plain design.
    azimuth, elevation: camera angle in degrees. Azimuth 0 looks from +y, 90 from +x.
    """
    url = viewer.view_url(_viewer_port(), design, test, azimuth, elevation)
    shot = await asyncio.to_thread(viewer.picture, url)
    text = f"3D viewer: {url}\nIt runs while this MCP server runs."
    return [text, Image(data=shot, format="png")] if shot else [text + "\nNo picture: Chrome or Edge not found."]


@mcp.tool()
async def export_step(design: str) -> list[str]:
    """Return the paths of the design's STEP files, one per part, for use in other CAD programs."""
    return await _job("export", design)


_server = None


def _viewer_port() -> int:
    """Start the viewer once, inside this process, on port 8766 or any free one."""
    global _server
    if _server is None:
        try:
            _server = viewer.serve(8766)
        except OSError:
            _server = viewer.serve(0)
        threading.Thread(target=_server.serve_forever, daemon=True).start()
    return _server.server_port
