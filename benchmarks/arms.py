"""Prototypes for the comparison in RESULTS.md. The shipped server is not changed by any of them.

python arms.py trimmed        arm B: the shipped MCP tools, with a short build reply
python arms.py code           arm C: one MCP tool that runs TypeScript against a typed API
python arms.py build|test ... arm D: the plain command, with the same short build reply
"""

import argparse
import asyncio
import json
import shutil
import sys
from pathlib import Path

from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from crashdummy import core, server
from crashdummy.spec import StressTest

TIME_LIMIT = 900  # seconds for one TypeScript program, solves included
LOG_LIMIT = 20_000  # characters handed back to the model


def trim(summary: dict, faces: str | None) -> dict:
    """The build reply that arms B, C and D share: faces for one part, and only when asked for."""
    parts = [{k: v for k, v in p.items() if k != "faces" or p["label"] == faces} for p in summary["parts"]]
    if faces and not any(p["label"] == faces for p in parts):
        raise ToolError(f"no part {faces!r}; the design has {[p['label'] for p in parts]}")
    return summary | {"parts": parts}


# Arm B ------------------------------------------------------------------------------------------

trimmed = MCPServer("crashdummy", instructions=server.mcp.instructions)


@trimmed.tool()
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
    return trim(await server.build_model(design, script, params), faces)


for shipped in (server.run_stress_test, server.render, server.export_step):
    trimmed.tool()(shipped)


# Arm C ------------------------------------------------------------------------------------------

code = MCPServer("crashdummy", instructions=server.mcp.instructions.replace(
    "Order: build_model, run_stress_test, render, export_step.",
    "Use the execute tool. Order: build, stressTest, render, exportStep."))


async def _build(design, script=None, params=None, faces=None):
    return trim(await server.build_model(design, script, params), faces)


async def _stress_test(design, test, spec=None):
    return await server.run_stress_test(design, test, spec and StressTest.model_validate(spec))


JOBS = {"build": _build, "stressTest": _stress_test, "render": server.render, "exportStep": server.export_step}


@code.tool()
async def execute(code: str) -> list:
    """Run a TypeScript program against the Crashdummy API and return what it logs. Do several steps,
    loops and choices in one program, and console.log only what you need. Top-level await works. There
    is no network, file or environment access. Jobs run one at a time; a stress test takes about half
    a minute.

    type Vec = [number, number, number];
    type Region = { name: string; at: Vec /* point on the face */; radius?: number /* only this near center */;
      center?: Vec /* default: at; for a screw, the hole centre */ };
    type Spec = { part: string; fixed: (Region & { hold?: string /* directions, default "xyz" */ })[];
      loads: (Region & { force: Vec /* total, N */ })[]; safety_factor: number /* lowest acceptable */;
      max_deflection: number /* mm */; mesh_size?: number; notes?: string;
      material?: string | { name: string; youngs_modulus: number; poisson: number; strength: number } };
    type Part = { label: string; material: string; mass_g: number; size_mm: Vec; solids: number;
      faces?: { type: string; area_mm2: number; at: Vec; normal: Vec; radius?: number; axis_point?: Vec }[] };
    type Result = { verdict: "PASS" | "FAIL"; checks: { safety_factor: boolean; max_deflection: boolean };
      safety_factor: number; peak_stress_mpa: number; peak_at: Vec; max_deflection_mm: number;
      peak_change_from_coarser_mesh_pct: number; warnings: string[]; warnings_to_tell_the_user?: string[];
      reactions_n: Record<string, Vec>; spec: Spec; params: Record<string, unknown>; note: string };
    declare const crashdummy: {
      // script: build123d Python; if it builds, it replaces the saved one. params: replace the script's
      // defaults for this build only. faces: label of a part whose largest faces to list. Building again
      // removes the design's earlier test results.
      build(design: string, options?: { script?: string; params?: Record<string, number | string | boolean>;
        faces?: string }): Promise<{ design: string; params: Record<string, unknown>; parts: Part[] }>;
      // spec: saved under the test's name. Leave it out to run the saved test.
      stressTest(design: string, test: string, spec?: Spec): Promise<Result>;
      // Attaches a picture to the reply and returns a link to the 3D viewer. Azimuth 0 looks from +y.
      render(design: string, options?: { test?: string; azimuth?: number; elevation?: number }): Promise<string>;
      exportStep(design: string): Promise<string[]>;
    };
    """
    deno = shutil.which("deno")
    if not deno:
        raise ToolError("Deno not found")
    process = await asyncio.create_subprocess_exec(
        deno, "run", "--no-prompt", "--no-config", "--no-lock", "--no-remote", "--no-npm", "--deny-import",
        "--v8-flags=--max-old-space-size=256", str(Path(__file__).with_name("sandbox.ts")),
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, limit=2**24)
    logs, pictures = [], []

    def send(message):
        process.stdin.write((json.dumps(message) + "\n").encode())

    async def serve():
        """Answer the program's requests one at a time. Nothing it sends is trusted."""
        send({"code": code})
        async for line in process.stdout:
            message = json.loads(line)
            if "log" in message:
                logs.append(str(message["log"]))
            elif "done" in message:
                return None
            elif "failed" in message:
                return str(message["failed"])
            else:
                try:
                    core.checked(message["args"]["design"])
                    result = await JOBS[message["job"]](**message["args"])
                    if message["job"] == "render":
                        pictures.extend(result[1:])
                        result = result[0]
                    send({"id": message["id"], "result": result})
                except Exception as error:
                    send({"id": message["id"], "error": f"{type(error).__name__}: {error}"})
        return "the program stopped early: " + (await process.stderr.read()).decode(errors="replace")[-500:]

    try:
        failure = await asyncio.wait_for(serve(), TIME_LIMIT)
    except TimeoutError:
        failure = f"stopped after {TIME_LIMIT} s"
    finally:
        if process.returncode is None:
            process.kill()
        await process.wait()
    text = "\n".join(logs)
    if len(text) > LOG_LIMIT:
        text = text[:LOG_LIMIT] + f"\n[cut: {len(text)} characters logged]"
    if failure:
        raise ToolError(f"{text}\n{failure}".strip())
    return [text or "(nothing logged)", *pictures]


# Arm D ------------------------------------------------------------------------------------------

def command() -> None:
    parser = argparse.ArgumentParser(
        prog="crashdummy", formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Design parts, stress test them and get JSON back. mm, N, MPa.",
        epilog="""\
Designs are designs/<design>/model.py, tests are designs/<design>/<test>.json.
Build before testing; building again removes earlier results. A test takes about half a minute.
Results are estimates: say "estimated pass", never "safe". Do not loosen a test's limits to get a pass.""")
    commands = parser.add_subparsers(dest="command", required=True, metavar="build | test | export")
    build = commands.add_parser("build", help="""build DESIGN [--params '{"width": 50}'] [--faces PART]""")
    build.add_argument("design")
    build.add_argument("--params", type=json.loads, default={}, help="JSON; replaces defaults for this build only")
    build.add_argument("--faces", help="also list this part's largest faces, for a test's `at` points")
    test = commands.add_parser("test", help="test DESIGN TEST: solve a saved test")
    test.add_argument("design")
    test.add_argument("test")
    commands.add_parser("export", help="export DESIGN: list the STEP files").add_argument("design")
    args = parser.parse_args()
    try:
        if args.command == "build":
            result = trim(asyncio.run(server.build_model(args.design, None, args.params)), args.faces)
        elif args.command == "test":
            result = asyncio.run(server.run_stress_test(args.design, args.test))
        else:
            result = asyncio.run(server.export_step(args.design))
    except (ToolError, ValueError) as error:
        sys.exit(f"error: {error}")
    print(json.dumps(result, separators=(",", ":")))


if __name__ == "__main__":
    if sys.argv[1:] == ["trimmed"]:
        trimmed.run()
    elif sys.argv[1:] == ["code"]:
        code.run()
    else:
        command()
