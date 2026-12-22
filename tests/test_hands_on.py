"""The hands-on viewer: what it writes and which job wins."""

import asyncio
import time

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from page import files, serving
from test_pipeline import SCRIPT, workspace  # noqa: F401  (a fixture)

from crashdummy import core, server


@pytest.fixture
def page(workspace):  # noqa: F811
    core.build("plate")
    with serving() as page:
        yield page


def test_a_slider_rebuilds_and_retests(page, workspace):  # noqa: F811
    core.stress_test("plate", "tip")
    assert page.post("/api/build", sizes={"hole": 8})[0] == 200
    assert page.wait()["phase"] == "done"
    scene = page.scene()
    assert scene["params"] == {"length": 80.0, "hole": 8} and scene["defaults"]["hole"] == 6
    result = page.ask("GET", "/builds/plate/tip.result.json")[1]
    assert result["build"] == scene["build"] and result["params"] == scene["params"]
    assert "hole = 8" in result["warnings"][-1]


def test_a_test_that_no_longer_fits_is_reported(page):
    page.post("/api/build", sizes={"length": 90.0})
    job = page.wait()
    assert job["phase"] == "done" and "no face at" in job["failed"]["tip"]
    assert page.ask("GET", "/api/designs")[1][0]["tests"] == []


def test_a_failed_build_keeps_the_last_good_one(page, workspace):  # noqa: F811
    core.stress_test("plate", "tip")
    before = files(workspace / "builds/plate")
    page.post("/api/build", sizes={"length": -5.0})
    job = page.wait()
    assert job["phase"] == "failed" and job["error"]
    after = files(workspace / "builds/plate")
    assert {f: after.get(f) for f in before} == before


def test_the_newest_change_wins(page, workspace):  # noqa: F811
    for length in (81.0, 82.0, 83.0):
        assert page.post("/api/build", sizes={"length": length})[0] == 200
        time.sleep(1.5)
    page.post("/api/build", sizes={"hole": 5.0})
    assert page.wait()["phase"] == "done"
    scene = page.scene()
    assert scene["params"] == {"length": 80.0, "hole": 5.0}
    assert page.ask("GET", "/builds/plate/tip.result.json")[1]["build"] == scene["build"]


def test_kept_sizes_reach_later_builds(page, workspace):  # noqa: F811
    script = (workspace / "designs/plate/model.py").read_bytes()
    assert page.post("/api/keep", build="an older one")[0] == 400
    page.post("/api/build", sizes={"hole": 8.0})
    assert page.post("/api/keep", build=page.scene()["build"])[0] == 400  # still working on it
    page.wait()
    status, answer = page.post("/api/keep", build=page.scene()["build"])
    assert status == 200 and answer[0]["kept"] == {"hole": 8.0}
    assert (workspace / "designs/plate/model.py").read_bytes() == script

    again = core.build("plate")
    assert again["params"]["hole"] == 8.0 and again["sizes_the_user_kept"] == {"hole": 8.0}
    assert "warnings_to_tell_the_user" not in again
    override = core.build("plate", {"hole": 5.0})
    assert override["params"]["hole"] == 5.0 and "kept hole = 8.0" in override["warnings_to_tell_the_user"][0]
    (workspace / "designs/plate/model.py").write_text(SCRIPT.replace("hole", "bore"))
    renamed = core.build("plate")
    assert "no longer has that parameter" in renamed["warnings_to_tell_the_user"][0]

    page.post("/api/build", sizes={})  # Reset
    page.wait()
    assert page.post("/api/keep", build=page.scene()["build"])[1][0]["kept"] == {}


def test_slider_ranges():
    def model(a=165.0, b=6.5, c=0.0, d=-4.0, n=4, on=True, text="x", w: float = 50, given=3.0):
        pass

    s = core._sliders(model, {"given": (1, 9)})
    assert "text" not in s and s["on"] == {"kind": "switch"} and s["n"]["kind"] == "whole" and s["w"]["kind"] == "number"
    assert (s["given"]["min"], s["given"]["max"]) == (1, 9)
    for name, value in {"a": 165, "b": 6.5, "c": 0, "d": -4, "n": 4, "w": 50, "given": 3}.items():
        spec = s[name]
        steps = (value - spec["min"]) / spec["step"]
        assert spec["min"] <= value <= spec["max"] and steps == pytest.approx(round(steps), abs=1e-6), name
    with pytest.raises(ValueError, match="not numeric"):
        core._sliders(model, {"text": (1, 2)})


def test_notes_go_to_the_assistant_and_back(page, workspace):  # noqa: F811
    note = {"build": page.scene()["build"], "part": "plate", "at": [1, 2.5, 0]}
    page.post("/api/note", **note, text="<img src=x onerror=alert(1)> make this thicker")
    status, answer = page.post("/api/note", **note, text="Größer 大きく")
    assert status == 200 and [n["id"] for n in answer[0]["notes"]] == [1, 2]
    assert core.build("plate")["open_notes_from_the_user"] == 2

    seen = asyncio.run(server.user_notes("plate"))
    first, second = seen["open_notes"]
    assert first["text"].startswith("<img") and second["text"] == "Größer 大きく"  # kept exactly as typed
    assert first["part"] == "plate" and first["at"] == [1, 2.5, 0] and first["sizes"] == {"length": 80.0, "hole": 6.0}
    assert [n["id"] for n in asyncio.run(server.user_notes("plate", done=1))["open_notes"]] == [2]
    with pytest.raises(ToolError, match="no note 9"):
        asyncio.run(server.user_notes("plate", done=9))
    assert page.post("/api/note/done", id=1, done=False)[1][0]["notes"][0]["done"] is False
    assert page.post("/api/note/done", id=True, done=True)[0] == 400


def test_versions_outlive_a_rebuild(page, workspace):  # noqa: F811
    core.stress_test("plate", "tip")
    first = page.scene()["build"]
    assert page.post("/api/version", build="an older one")[0] == 400
    assert page.post("/api/version", build=first)[1][0]["versions"][0]["id"] == "v1"
    assert len(page.post("/api/version", build=first)[1][0]["versions"]) == 1  # the same build is kept once
    core.build("plate", {"hole": 8.0})
    kept = page.post("/api/version", build=page.scene()["build"])[1][0]["versions"]
    assert [(v["id"], v["tests"], v["sizes"]) for v in kept] == [("v1", ["tip"], {}), ("v2", [], {"hole": 8.0})]
    result = page.ask("GET", "/builds/plate/versions/v1/tip.result.json")[1]
    assert result["build"] == first == page.ask("GET", "/builds/plate/versions/v1/scene.json")[1]["build"]
