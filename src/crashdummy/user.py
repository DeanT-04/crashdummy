"""What the user keeps or writes in the viewer. A script or test file is never changed here.

designs/<design>/user/sizes.json     sizes to use instead of the script's defaults
designs/<design>/user/notes.json     notes pinned to spots on the model
builds/<design>/versions/v1/         a copy of a build and its results, to compare with later
"""

import json
import shutil
from datetime import datetime

from .core import _write_json, build_dir, design_dir, lock, patiently

MAX_NOTES, MAX_TEXT, MAX_VERSIONS = 200, 2000, 30


def built(design: str, build: str | None = None) -> dict:
    """The design's current scene. `build` is the one the page was showing; it must still be current."""
    file = build_dir(design) / "scene.json"
    if not file.exists():
        raise ValueError(f"{design!r} is not built")
    scene = json.loads(file.read_text())
    if build is not None and build != scene.get("build"):
        raise ValueError("the design was rebuilt meanwhile; look at it again first")
    return scene


def keep_sizes(design: str, build: str) -> dict:
    """Keep the shown build's sizes. Sizes equal to the script's defaults need no keeping."""
    scene = built(design, build)
    sizes = {k: v for k, v in scene["params"].items() if v != scene["defaults"][k]}
    file = design_dir(design) / "user" / "sizes.json"
    if sizes:
        file.parent.mkdir(parents=True, exist_ok=True)
        _write_json(file, sizes)
    elif file.exists():
        patiently(file.unlink)
    return sizes


def checked_sizes(scene: dict, sizes) -> dict:
    """Sizes that came over HTTP: known names, and only numbers or yes/no as the script has them."""
    if not isinstance(sizes, dict):
        raise ValueError("sizes must be an object")
    for name, value in sizes.items():
        kind = scene.get("sliders", {}).get(name, {}).get("kind")
        allowed = {"switch": (bool,), "whole": (int,), "number": (int, float)}.get(kind, ())
        if type(value) not in allowed or not abs(value) <= 1e9:  # `not <=` also catches NaN
            raise ValueError(f"{name!r} is not a size of this design, or its value has the wrong type")
    return sizes


def notes(design: str, only_open: bool = False) -> list[dict]:
    file = design_dir(design) / "user" / "notes.json"
    found = json.loads(file.read_text("utf-8")) if file.exists() else []
    return [n for n in found if not (only_open and n["done"])]


def _save_notes(design: str, changed: list[dict]) -> None:
    file = design_dir(design) / "user" / "notes.json"
    file.parent.mkdir(parents=True, exist_ok=True)
    _write_json(file, changed)


def add_note(design: str, build: str, part, at, text) -> dict:
    """Save a note. The text is kept as plain text, and the sizes come from the build, not the page."""
    scene = built(design, build)
    if part not in [p["label"] for p in scene["parts"]]:
        raise ValueError("no such part")
    if not (isinstance(at, list) and len(at) == 3 and all(type(v) in (int, float) and abs(v) <= 1e9 for v in at)):
        raise ValueError("at must be three numbers")
    if not isinstance(text, str) or not (text := text.strip()) or len(text) > MAX_TEXT:
        raise ValueError(f"a note needs 1 to {MAX_TEXT} characters")
    with lock("notes"):
        now = notes(design)
        if len(now) >= MAX_NOTES:
            raise ValueError(f"this design already has {MAX_NOTES} notes")
        note = {"id": max((n["id"] for n in now), default=0) + 1, "text": text, "part": part,
                "at": [round(v, 3) for v in at], "sizes": scene["params"],
                "written": datetime.now().isoformat(" ", "minutes"), "done": False}
        _save_notes(design, [*now, note])
    return note


def finish_note(design: str, number, done=True) -> None:
    with lock("notes"):
        now = notes(design)
        note = next((n for n in now if type(number) is int and n["id"] == number), None)
        if note is None or not isinstance(done, bool):
            raise ValueError(f"no note {number!r} on this design")
        note["done"] = done
        _save_notes(design, now)


def versions(design: str) -> list[dict]:
    """The builds the user kept, oldest first."""
    return sorted((json.loads(f.read_text()) for f in build_dir(design).glob("versions/v*/version.json")),
                  key=lambda v: int(v["id"][1:]))


def keep_version(design: str, build: str) -> dict:
    """Copy the shown build, with the results that belong to it."""
    scene, out = built(design, build), build_dir(design)
    with lock("versions"):
        now = versions(design)
        if twin := next((v for v in now if v["build"] == build), None):
            shutil.rmtree(out / "versions" / twin["id"])  # the same shape again, perhaps with more results
        elif len(now) >= MAX_VERSIONS:
            raise ValueError(f"{MAX_VERSIONS} versions are kept already; delete some in builds/{design}/versions")
        new = out / "versions" / "new"
        shutil.rmtree(new, ignore_errors=True)
        new.mkdir(parents=True)
        tests = []
        for file in [out / "scene.json", *out.glob("*.step"), *out.glob("*.result.json")]:
            shutil.copyfile(file, new / file.name)
            if file.name.endswith(".result.json") and json.loads((new / file.name).read_text()).get("build") == build:
                tests.append(file.name.removesuffix(".result.json"))
        built(design, build)  # still the same one, so the copy is whole
        version = {"id": twin["id"] if twin else f"v{int(now[-1]['id'][1:]) + 1 if now else 1}", "build": build,
                   "written": datetime.now().isoformat(" ", "minutes"), "tests": sorted(tests),
                   "sizes": {k: v for k, v in scene["params"].items() if v != scene["defaults"][k]}}
        _write_json(new / "version.json", version)
        patiently(lambda: new.replace(out / "versions" / version["id"]))
    return version
