"""Requests that another web page, or a careless client, must not get through."""

import pytest
from page import files, serving
from test_pipeline import SCRIPT

from crashdummy import core, viewer


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    """One design for the whole file, since nothing here may change it."""
    folder = tmp_path_factory.mktemp("security")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("CRASHDUMMY_DIR", str(folder))
        (folder / "designs/plate").mkdir(parents=True)
        script = SCRIPT.replace("hole=6.0", "hole=6.0, count=3, holes=True, finish='blue'")
        (folder / "designs/plate/model.py").write_text(script)
        core.build("plate")
        with serving() as page:
            yield page


ACTIONS = ["/api/build", "/api/keep", "/api/note", "/api/note/done", "/api/version"]


@pytest.mark.parametrize("path", ACTIONS)
@pytest.mark.parametrize("headers, status", [
    ({"Origin": "https://evil.example"}, 403),
    ({"Origin": "null"}, 403),
    ({"Origin": None}, 403),
    ({"Origin": "http://127.0.0.1:1"}, 403),
    ({"Host": "evil.example"}, 403),
    ({"Host": "evil.example", "Origin": "http://evil.example"}, 403),
    ({"Host": None}, 403),
    ({"X_Crashdummy_Token": None}, 403),
    ({"X_Crashdummy_Token": "guess"}, 403),
    ({"X_Crashdummy_Token": "é"}, 403),
    ({"Content_Type": "text/plain"}, 415),
    ({"Content_Length": None}, 411),
    ({"Content_Length": "-1"}, 411),
    ({"Content_Length": str(viewer.MAX_BODY + 1)}, 413),
])
def test_forged_requests_change_nothing(page, path, headers, status):
    before = files(core.workspace())
    build = page.scene()["build"]
    body = {"design": "plate", "build": build, "sizes": {"length": 90},
            "part": "plate", "at": [0, 0, 0], "text": "hello", "id": 1, "done": True}
    assert page.ask("POST", path, body, **headers)[0] == status
    assert page.job() is None
    assert files(core.workspace()) == before


def test_reads_need_a_local_host_name(page):
    for path in ("/", "/api/designs", "/builds/plate/scene.json"):
        assert page.ask("GET", path, Host="evil.example")[0] == 403
        assert page.ask("GET", path, Host=f"localhost:{page.port}")[0] == 200
    assert page.ask("OPTIONS", "/api/build", Origin="https://evil.example")[0] == 501  # so no preflight passes


def test_the_token_is_new_each_run_and_only_in_the_page(page):
    other = viewer.serve(0)
    assert other.token != page.server.token
    other.server_close()
    assert page.server.token.encode() in page.ask("GET", "/")[1]
    for path in ("/app.js", "/sizes.js", "/dom.js"):
        assert page.server.token.encode() not in page.ask("GET", path)[1]


@pytest.mark.parametrize("sizes", [
    {"nope": 1}, {"length": "90"}, {"length": True}, {"length": None}, {"length": [90]}, {"length": 1e300},
    {"length": float("nan")}, {"length": float("inf")}, {"finish": "red"}, {"count": 2.5}, {"count": 10**400},
    {"holes": 1}, None, [],
])
def test_only_known_sizes_of_the_right_type(page, sizes):
    status, answer = page.post("/api/build", sizes=sizes, script="print(1)")
    assert status == 400 and answer["error"]
    assert page.job() is None


def test_bad_bodies_and_names_are_refused(page):
    for body in (b"", b"{", b"[]", b"[" * 9000, b'{"design": 5}', b"\xff"):
        assert page.ask("POST", "/api/build", body)[0] == 400
    for design in ("../plate", "nope", "C:\\x"):
        assert page.post("/api/build", design=design, sizes={})[0] == 400
    assert page.post("/api/nope")[0] == 404


@pytest.mark.parametrize("change", [
    {"part": "../x"}, {"part": None}, {"at": [0, 0]}, {"at": ["0", 0, 0]}, {"at": [0, 0, float("nan")]}, {"at": None},
    {"text": ""}, {"text": "  "}, {"text": 5}, {"text": "x" * 2001}, {"build": "an older one"},
])
def test_bad_notes_are_refused(page, change):
    note = {"build": page.scene()["build"], "part": "plate", "at": [0, 0, 0], "text": "hello"}
    assert page.post("/api/note", **note | change)[0] == 400
    assert not (core.design_dir("plate") / "user").exists()
