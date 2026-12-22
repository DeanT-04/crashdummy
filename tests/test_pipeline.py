"""Build, solve, export and the MCP server, each driven the way a client drives it."""

import json
import math
import sys
import urllib.request
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters, stdio_client

from crashdummy import core, viewer
from crashdummy.solve import SolveError

SCRIPT = """
from build123d import *
print("scripts may print")
def model(length=80.0, hole=6.0):
    plate = Box(length, 20, 5) - Pos(length / 4, 0, 0) * Cylinder(hole / 2, 10)
    plate.label, plate.material = "plate", "alu_g6061_t6"
    peg = Pos(0, 40, 0) * Cylinder(3, 10)
    peg.label, peg.material = "peg", "oak"
    return [plate, peg]
"""
SPEC = {
    "part": "plate",
    "fixed": [{"name": "end", "at": [-40, 0, 0]}],
    "loads": [{"name": "tip", "at": [40, 0, 0], "force": [0, 0, -20]}],
    "safety_factor": 2,
    "max_deflection": 1,
}


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("CRASHDUMMY_DIR", str(tmp_path))
    folder = tmp_path / "designs/plate"
    folder.mkdir(parents=True)
    (folder / "model.py").write_text(SCRIPT)
    (folder / "tip.json").write_text(json.dumps(SPEC))
    return tmp_path


def test_build_params_and_export(workspace):
    import build123d as bd

    summary = core.build("plate", {"length": 100})
    plate, peg = summary["parts"]
    volume = 100 * 20 * 5 - math.pi * 3**2 * 5
    assert summary["params"] == {"length": 100, "hole": 6.0}
    assert plate["mass_g"] == pytest.approx(volume * 2.7e-3, abs=0.1)
    assert plate["size_mm"] == [100, 20, 5]
    assert {"plane", "cylinder"} == {f["type"] for f in plate["faces"]}
    files = core.export_step("plate")
    assert [f.replace("\\", "/").rsplit("/", 1)[1] for f in files] == ["peg.step", "plate.step"]
    assert bd.import_step(files[1]).volume == pytest.approx(volume, rel=1e-6)


def test_solve_judges_against_the_saved_limits(workspace):
    core.build("plate")
    result = core.stress_test("plate", "tip")
    deflection = 20 * 80**3 / (3 * 66_000 * 20 * 5**3 / 12)  # PL^3/3EI, ignoring the small hole
    assert result["verdict"] == "PASS"
    assert result["max_deflection_mm"] == pytest.approx(deflection, rel=0.05)
    assert result["reactions_n"]["end"][2] == pytest.approx(20, rel=1e-3)

    file = workspace / "designs/plate/tip.json"
    file.write_text(json.dumps(SPEC | {"max_deflection": 0.1}))
    result = core.stress_test("plate", "tip")
    assert result["verdict"] == "FAIL"
    assert result["checks"] == {"safety_factor": True, "max_deflection": False}

    core.build("plate")  # a rebuild drops results that describe the old shape
    assert not list((workspace / "builds/plate").glob("*.result.json"))


@pytest.mark.parametrize("change, message", [
    ({"part": "nope"}, "no part 'nope'"),
    ({"part": "peg"}, "no complete stiffness and yield data"),
    ({"loads": [{"name": "tip", "at": [60, 0, 0], "force": [0, 0, -1]}]}, "no face at"),
    ({"loads": [{"name": "tip", "at": [-40, 5, 0], "force": [0, 0, -1]}]}, "overlap"),
    ({"fixed": [{"name": "end", "at": [-40, 0, 0], "hold": "x"}]}, "free to slide or turn"),
])
def test_bad_tests_are_refused(workspace, change, message):
    core.build("plate")
    (workspace / "designs/plate/tip.json").write_text(json.dumps(SPEC | change))
    with pytest.raises((ValueError, SolveError), match=message):
        core.stress_test("plate", "tip")


def test_names_cannot_leave_the_workspace(workspace):
    for name in ("../plate", "a/b", "C:x", ""):
        with pytest.raises(ValueError):
            core.build(name)


def test_viewer_serves_only_its_own_files(workspace):
    import http.client
    import threading

    core.build("plate")
    server = viewer.serve(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    assert json.load(urllib.request.urlopen(base + "/api/designs"))[0]["design"] == "plate"
    assert b"Crashdummy" in urllib.request.urlopen(base + "/").read()
    assert urllib.request.urlopen(base + "/builds/plate/scene.json").status == 200
    for path in ("/builds/../designs/plate/model.py", "/../viewer.py", "/builds/plate"):
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port)
        connection.request("GET", path)
        assert connection.getresponse().status == 404, path
    server.shutdown()


def test_a_repeated_part_shows_the_first_ones_faces():
    from crashdummy.server import _brief

    summary = {"parts": [{"label": "screw_1", "faces": [1]}, {"label": "screw_2", "like": "screw_1"}, {"label": "arm", "faces": [2]}]}
    assert [p.get("faces") for p in _brief(summary, "screw_2")["parts"]] == [[1], None, None]


def test_mcp_client_does_the_whole_job(tmp_path):
    import asyncio

    server = StdioServerParameters(
        command=sys.executable, args=["-m", "crashdummy.cli", "mcp"], env={"CRASHDUMMY_DIR": str(tmp_path)}
    )

    async def talk():
        async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            tools = {t.name for t in (await session.list_tools()).tools}
            assert tools == {"build_model", "run_stress_test", "render", "export_step"}

            async def call(name, **arguments):
                return await session.call_tool(name, arguments)

            built = await call("build_model", design="plate", script=SCRIPT)
            assert not built.is_error, built.content
            assert all("faces" not in p for p in json.loads(built.content[0].text)["parts"])
            built = await call("build_model", design="plate", faces="plate")
            assert ["faces" in p for p in json.loads(built.content[0].text)["parts"]] == [True, False]
            assert "no part 'nope'" in (await call("build_model", design="plate", faces="nope")).content[0].text
            solved = await call("run_stress_test", design="plate", test="tip", spec=SPEC)
            assert json.loads(solved.content[0].text)["verdict"] == "PASS"
            loosened = await call("run_stress_test", design="plate", test="tip", spec=SPEC | {"safety_factor": 1})
            assert "lowered from 2" in loosened.content[0].text
            exported = await call("export_step", design="plate")
            assert [Path(c.text).name for c in exported.content] == ["peg.step", "plate.step"]
            shown = await call("render", design="plate", test="tip")
            assert "http://127.0.0.1:" in shown.content[0].text
            if len(shown.content) > 1:  # a Chromium browser is installed
                assert shown.content[1].mime_type == "image/png" and len(shown.content[1].data) > 20_000
            broken = await call("build_model", design="plate", script="def model():\n    return Box(1, 1, 1)")
            assert broken.is_error and "NameError" in broken.content[0].text and "line 2" in broken.content[0].text
            assert "Traceback" not in broken.content[0].text
            assert not (await call("build_model", design="plate")).is_error  # the working script is still there
            unknown = await call("build_model", design="plate", script=SCRIPT.replace("oak", "unobtainium"))
            assert "mildsteel_ga36_hot_rolled" in unknown.content[0].text

    asyncio.run(asyncio.wait_for(talk(), 280))
