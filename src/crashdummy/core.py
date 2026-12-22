"""Build designs and run their stress tests. Everything on disk lives under the workspace:

designs/<design>/model.py      def model(width=40.0, ...): return part, or [part, ...]
                               optional: view = (azimuth, elevation) in degrees
                               optional: ranges = {"width": (30, 80)} for the viewer's sliders
designs/<design>/<test>.json   a StressTest (see spec.py)
designs/<design>/user/         what the user kept or wrote in the viewer (see user.py)
builds/<design>/               generated: scene.json, <part>.step, <test>.result.json
"""

import base64
import inspect
import json
import math
import os
import re
import runpy
import shutil
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import numpy as np

from .spec import Material, StressTest


def workspace() -> Path:
    return Path(os.environ.get("CRASHDUMMY_DIR", ".")).resolve()


def checked(name: str) -> str:
    """Names become file names, so allow nothing that could leave the workspace."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", name):
        raise ValueError(f"{name!r}: use lower-case letters, digits, _ and - only")
    return name


def design_dir(design: str) -> Path:
    return workspace() / "designs" / checked(design)


def build_dir(design: str) -> Path:
    return workspace() / "builds" / checked(design)


def _pack(array, dtype) -> str:
    return base64.b64encode(np.asarray(array, dtype).tobytes()).decode()


def _write_json(path: Path, data) -> None:
    """Replace the file in one step, so the viewer never reads half of it."""
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data))
    patiently(lambda: temporary.replace(path))


def patiently(action):
    """Windows refuses to replace or delete a file while the viewer reads it, so try again briefly."""
    for wait in (0.02, 0.1, 0.3, 1):
        try:
            return action()
        except PermissionError:
            time.sleep(wait)
    return action()


@contextmanager
def lock(name: str):
    """Hold a workspace-wide lock, across processes. The system releases it if the holder is killed."""
    path = workspace() / "builds" / f".{name}.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as file:
        if os.name == "nt":
            import msvcrt

            while True:
                try:
                    file.seek(0)
                    msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(0.05)
        else:
            import fcntl

            fcntl.flock(file, fcntl.LOCK_EX)
        yield


def kept_sizes(design: str) -> dict:
    """The sizes the user chose to keep in the viewer, where they differ from the script's."""
    file = design_dir(design) / "user" / "sizes.json"
    return json.loads(file.read_text("utf-8")) if file.exists() else {}


def _sliders(model, ranges: dict) -> dict:
    """A control for every numeric or yes/no parameter: a range from the script, or half to double."""
    found = {}
    for name, p in inspect.signature(model).parameters.items():
        value = p.default
        if isinstance(value, bool):
            found[name] = {"kind": "switch"}
        elif isinstance(value, (int, float)):
            whole = isinstance(value, int) and p.annotation is not float
            given = ranges.get(name)
            low, high = given[:2] if given else sorted((value / 2, value * 2)) if value else (-10, 10)
            if not low < high:
                raise ValueError(f"ranges[{name!r}] must be (low, high) or (low, high, step)")
            if given and len(given) > 2:
                step = given[2]
            else:  # the largest of 1, 2, 5, 10... that gives 100 steps or more and can reach the default
                top = math.floor(math.log10((high - low) / 100))
                steps = [m * 10.0**e for e in range(top, top - 4, -1) for m in (5, 2, 1)]
                fits = [s for s in steps if s <= (high - low) / 100 and abs(value / s - round(value / s)) < 1e-6]
                step = max(1, round(fits[0])) if whole and fits else 1 if whole else fits[0] if fits else steps[-1]
            if not given:
                low, high = math.floor(low / step) * step, math.ceil(high / step) * step
            found[name] = {"kind": "whole" if whole else "number", "min": round(low, 9), "max": round(high, 9), "step": step}
    if unknown := set(ranges) - set(found):
        raise ValueError(f"ranges names {sorted(unknown)}, which are not numeric parameters of model(...)")
    return found


def _faces(part, limit: int = 24) -> list[dict]:
    """The largest faces, each with a point on it that a stress test can use as `at`."""
    faces = []
    for face in sorted(part.faces(), key=lambda f: -f.area)[:limit]:
        points, triangles = face.tessellate(0.05, 0.1)
        corners = np.array([[tuple(points[i]) for i in t] for t in triangles])
        sizes = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)
        point = corners[sizes.argmax()].mean(0)
        entry = {"type": face.geom_type.name.lower(), "area_mm2": round(face.area, 2), "at": point.round(3).tolist()}
        entry["normal"] = [round(v, 3) + 0.0 for v in face.normal_at(tuple(point))]
        if entry["type"] == "cylinder":
            entry |= {"radius": round(face.radius, 3), "axis_point": [round(v, 3) for v in face.axis_of_rotation.position]}
        faces.append(entry)
    return faces


def build(design: str, params: dict | None = None, use_kept: bool = True) -> dict:
    """Run a design's script and write its STEP files and viewer scene. Returns a summary.

    `params` win over the sizes the user kept in the viewer, which win over the script's defaults.
    A build that fails leaves the previous one untouched."""
    import build123d as bd

    from .user import notes

    source = design_dir(design) / "model.py"
    if not source.exists():
        raise ValueError(f"no design {design!r}: {source.relative_to(workspace())} does not exist")
    script = runpy.run_path(str(source))
    model = script.get("model")
    if not callable(model):
        raise ValueError("model.py must define model(...), with a default value for every parameter")
    values = {name: p.default for name, p in inspect.signature(model).parameters.items()}
    if inspect.Parameter.empty in values.values():
        raise ValueError("every parameter of model(...) needs a default value")
    if unknown := set(params or {}) - set(values):
        raise ValueError(f"unknown parameters {sorted(unknown)}; the design has {sorted(values)}")
    defaults, sliders = values, _sliders(model, script.get("ranges") or {})
    kept = kept_sizes(design) if use_kept else {}
    values = defaults | {k: v for k, v in kept.items() if k in defaults} | (params or {})
    warnings = [f"the user kept {k} = {v} in the viewer, but " + (
        f"this build used {values[k]}" if k in values else "the script no longer has that parameter")
        for k, v in kept.items() if values.get(k) != v]
    try:
        parts = model(**values)
    except ValueError as error:
        if "unknown material" in str(error):
            from bd_materials import material_names

            raise ValueError(f"{error}\nMaterials: {', '.join(material_names())}") from error
        raise
    parts = list(parts) if isinstance(parts, (list, tuple)) else [parts]

    out = build_dir(design)
    new = out / "new"  # becomes the build only once every part is good
    shutil.rmtree(new, ignore_errors=True)
    new.mkdir(parents=True)

    scene, summary, looks = [], [], {}
    for number, part in enumerate(parts, 1):
        label = checked(part.label or f"part_{number}")
        if label in {p["label"] for p in summary}:
            raise ValueError(f"two parts are labelled {label!r}")
        if part.material is None:
            raise ValueError(f"part {label!r} needs a material, e.g. part.material = 'mildsteel_ga36_hot_rolled'")
        if not part.is_valid or part.volume <= 0:
            raise ValueError(f"part {label!r} is not a valid solid")
        bd.export_step(part, new / f"{label}.step")
        points, triangles, normals, _ = part.tessellate_with_uvs(0.05, 0.1, atlas_packing=False)
        look = json.dumps(part.material.pbr.to_dict())
        key = next((k for k, v in looks.items() if v == look), f"m{len(looks)}")
        looks[key] = look
        box = part.bounding_box()
        info = {
            "label": label,
            "material": part.material.name,
            "mass_g": round(part.volume * part.material.material.density * 1e-6, 1),
            "size_mm": [round(v, 2) for v in box.size],
        }
        twin = next((p for p in summary if all(p[k] == info[k] for k in ("material", "mass_g", "size_mm"))), None)
        summary.append(info | {"solids": len(part.solids())} | ({"like": twin["label"]} if twin else {"faces": _faces(part)}))
        scene.append(info | {
            "look": key,
            "points": _pack([tuple(p) for p in points], "<f4"),
            "normals": _pack([tuple(n) for n in normals], "<f4"),
            "triangles": _pack(triangles, "<u4"),
        })
    looks = {k: json.loads(v) for k, v in looks.items()}
    for old in [*out.glob("*.result.json"), *out.glob("*.step")]:
        patiently(old.unlink)  # they describe the previous shape
    for file in new.iterdir():
        file.replace(out / file.name)
    new.rmdir()
    _write_json(out / "scene.json", {"design": design, "build": uuid.uuid4().hex, "params": values, "defaults": defaults,
                                     "sliders": sliders, "parts": scene, "looks": looks, "view": script.get("view")})
    return ({"design": design, "params": values, "parts": summary}
            | ({"sizes_the_user_kept": kept} if kept else {})
            | ({"open_notes_from_the_user": count} if (count := len(notes(design, only_open=True))) else {})
            | ({"warnings_to_tell_the_user": warnings} if warnings else {}))


def _material(spec: StressTest, scene_part: dict) -> Material:
    """Cautious values from the library's typical ranges: the lowest stiffness and yield strength."""
    if isinstance(spec.material, Material):
        return spec.material
    from bd_materials import resolve

    m = resolve(spec.material or scene_part["material"]).material
    ranges = [getattr(m, k, None) for k in ("modulus_of_elasticity", "poisson_ratio", "yield_strength")]
    if any(r is None or math.isnan(r.min) for r in ranges):
        raise ValueError(
            f"{m.name} has no complete stiffness and yield data; give material as "
            "{name, youngs_modulus, poisson, strength}"
        )
    stiffness, poisson, strength = ranges
    return Material(name=m.name, youngs_modulus=stiffness.min * 1000, poisson=poisson.value_at(0.5), strength=strength.min)


def stress_test(design: str, test: str) -> dict:
    """Solve one test on two meshes, judge it on the finer one and save the result."""
    from .solve import solve

    spec = StressTest.model_validate_json((design_dir(design) / f"{checked(test)}.json").read_text("utf-8"))
    out = build_dir(design)
    scene_file = out / "scene.json"
    if not scene_file.exists() or scene_file.stat().st_mtime < (design_dir(design) / "model.py").stat().st_mtime:
        raise ValueError("model.py is newer than its build; run build_model first")
    scene = json.loads(scene_file.read_text())
    part = next((p for p in scene["parts"] if p["label"] == spec.part), None)
    if part is None:
        raise ValueError(f"no part {spec.part!r}; the design has {[p['label'] for p in scene['parts']]}")
    material = _material(spec, part)

    def run(scale):
        return solve(out / f"{spec.part}.step", spec, material.youngs_modulus, material.poisson,
                     out / "work" / f"{test}-{scale}", scale)

    with ThreadPoolExecutor() as pool:
        coarse, fine = pool.map(run, (1.5, 1.0))
    peak, coarse_peak = float(fine["mises"].max()), float(coarse["mises"].max())
    where = int(fine["mises"].argmax())
    moved = np.linalg.norm(fine["displacement"], axis=1)
    safety = material.strength / peak
    change = 100 * (peak / coarse_peak - 1)
    distance, nearest = min(
        (float(np.linalg.norm(fine["nodes"][nodes] - fine["nodes"][where], axis=1).min()), name)
        for name, nodes in fine["held"].items()
    )
    warnings = []
    if abs(change) > 10:
        warnings.append(f"The peak stress moved {change:+.0f}% from the coarser mesh, so it has not settled. "
                        "Try a smaller mesh_size, and treat the peak as uncertain.")
    if distance < fine["size"]:
        warnings.append(f"The peak is beside the support {nearest!r}, where a rigid hold can raise stress artificially.")
    if changed := {k: v for k, v in scene["params"].items() if v != scene.get("defaults", {}).get(k, v)}:
        warnings.append("Sizes differ from the script's: " + ", ".join(f"{k} = {v}" for k, v in changed.items())
                        + ". Loads and supports stay where the test file puts them, so check they still fit the part.")
    checks = {
        "safety_factor": bool(safety >= spec.safety_factor),
        "max_deflection": bool(moved.max() <= spec.max_deflection),
    }
    result = {
        "design": design,
        "test": test,
        "build": scene.get("build"),
        "verdict": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "peak_stress_mpa": round(peak, 2),
        "peak_at": fine["nodes"][where].round(2).tolist(),
        "nearest_support_to_peak": {"name": nearest, "distance_mm": round(distance, 2)},
        "safety_factor": round(safety, 3),
        "max_deflection_mm": round(float(moved.max()), 4),
        "peak_change_from_coarser_mesh_pct": round(change, 1),
        "coarser_mesh": {"size_mm": round(coarse["size"], 2), "peak_stress_mpa": round(coarse_peak, 2)},
        "warnings": warnings,
        "reactions_n": {k: v.round(2).tolist() for k, v in fine["reactions"].items()},
        "material": material.model_dump(),
        "mesh": {"size_mm": round(fine["size"], 2), "nodes": len(fine["nodes"]), "elements": len(fine["tets"])},
        "spec": spec.model_dump(),
        "params": scene["params"],
        "note": "Linear-elastic estimate, not an approval. A qualified person should check it before use.",
    }

    # The viewer gets the surface only, each 6-node triangle as four flat ones.
    split = fine["tris"][:, [[0, 3, 5], [3, 1, 4], [5, 4, 2], [3, 4, 5]]].reshape(-1, 3)
    used, index = np.unique(split, return_inverse=True)
    surface = {
        "points": _pack(fine["nodes"][used], "<f4"),
        "displacement": _pack(fine["displacement"][used], "<f4"),
        "mises": _pack(fine["mises"][used], "<f4"),
        "triangles": _pack(index.reshape(-1, 3), "<u4"),
        "face": _pack(np.repeat(fine["face"], 4), "<u4"),
    }
    markers = []
    for name, tris in fine["patch"].items():
        kind, label = name.split(":", 1)
        corners = fine["nodes"][tris[:, :3]]
        cross = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        area = np.linalg.norm(cross, axis=1)
        centre = (corners.mean(1) * area[:, None]).sum(0) / area.sum()
        # Arrows start from real surface points spread over the patch, not from a hole's empty middle.
        spots = [int(np.linalg.norm(corners.mean(1) - centre, axis=1).argmax())]
        while len(spots) < min(5 if kind == "load" else 3, len(tris)):
            gaps = np.linalg.norm(corners.mean(1)[:, None] - corners.mean(1)[spots], axis=2).min(1)
            spots.append(int(gaps.argmax()))
        markers.append({
            "kind": kind, "name": label, "points": corners.mean(1)[spots].round(3).tolist(),
            "normal": (cross.sum(0) / np.linalg.norm(cross.sum(0)).clip(1e-9)).round(4).tolist(),
            "force": next((list(l.force) for l in spec.loads if l.name == label), None) if kind == "load" else None,
        })
    _write_json(out / f"{test}.result.json", result | {"surface": surface, "markers": markers})
    return result


def export_step(design: str) -> list[str]:
    files = sorted(build_dir(design).glob("*.step"))
    if not files:
        raise ValueError(f"{design!r} is not built; run build_model first")
    return [str(f) for f in files]
