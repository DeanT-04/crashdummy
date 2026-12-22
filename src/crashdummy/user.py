"""What the user keeps or writes in the viewer. A script or test file is never changed here.

designs/<design>/user/sizes.json     sizes to use instead of the script's defaults
"""

import json

from .core import _write_json, build_dir, design_dir, patiently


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
