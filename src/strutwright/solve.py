"""Mesh one STEP solid with Netgen and solve linear statics with CalculiX. Units: mm, N, MPa."""

import os
import shutil
import subprocess
import threading
from pathlib import Path

import netgen.occ as occ
import numpy as np

# Netgen numbers edge midpoints 12 13 14 23 24 34; CalculiX C3D10 wants 12 23 13 14 24 34.
# Corners 1 and 2 are also swapped, because Netgen's tetrahedra wind the other way.
TET_ORDER = [1, 0, 2, 3, 4, 5, 7, 8, 6, 9]
# Netgen numbers a 6-node triangle's midpoints by the opposite corner (23 13 12); we use 12 23 13.
TRI_ORDER = [0, 1, 2, 5, 3, 4]


NETGEN = threading.Lock()  # its mesher keeps global state


class SolveError(RuntimeError):
    """The test could not be meshed or solved; the message says what to change."""


def find_ccx() -> str:
    env = Path(__file__).parents[2] / "solver/.pixi/envs/default"
    local = [p for p in (env / "Library/bin/ccx.exe", env / "bin/ccx") if p.exists()]
    found = os.environ.get("STRUTWRIGHT_CCX") or shutil.which("ccx") or (local and str(local[0]))
    if not found:
        raise SolveError(
            "CalculiX (ccx) not found. Run `pixi install --manifest-path solver`, "
            "put ccx on PATH, or set STRUTWRIGHT_CCX."
        )
    return found


def _run_ccx(workdir: Path) -> subprocess.CompletedProcess:
    ccx = Path(find_ccx())
    threads = str(min(4, os.cpu_count() or 1))  # more than 4 hardly helps this solver
    env = {"OMP_NUM_THREADS": threads} | os.environ  # conda-forge keeps one of ccx's Windows libraries in mingw-w64/bin
    env["PATH"] = os.pathsep.join([str(ccx.parent), str(ccx.parents[1] / "mingw-w64/bin"), env["PATH"]])
    return subprocess.run([ccx, "-i", "job"], cwd=workdir, env=env, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=900)


def _imprint(solid, regions):
    """Cut each region's patch into the solid's surface, so the mesh follows its outline."""
    patches = []
    for name, region in regions.items():
        point = occ.Vertex(occ.Pnt(*region.at))
        face = min(solid.faces, key=lambda f: f.Distance(point))
        if (gap := face.Distance(point)) > 0.5:
            raise SolveError(f"{name}: no face at {region.at}; the nearest is {gap:.2f} mm away")
        if region.radius:
            cut = face * occ.Sphere(occ.Pnt(*(region.center or region.at)), region.radius)
            if not len(cut.faces):
                raise SolveError(f"{name}: the radius {region.radius} mm patch misses the face")
            patches += [(name, f) for f in cut.faces]
        else:
            patches.append((name, face))
    for i, (name, patch) in enumerate(patches):
        for other, face in patches[:i]:
            if sum(f.mass for f in (patch * face).faces) > 1e-6:
                raise SolveError(f"{name} and {other} overlap; give them separate patches")
    for name, patch in patches:
        patch.name = name
    return occ.Glue([solid, *(p for _, p in patches)]).solids[0]


def make_mesh(step: Path, regions: dict, size: float | None, scale: float = 1.0) -> dict:
    solids = occ.OCCGeometry(str(step)).shape.solids
    if len(solids) != 1:
        raise SolveError(f"a stress test needs one solid part; {step.name} has {len(solids)}")
    solid = solids[0]
    if size is None:  # about half the wall thickness, within reason for the overall size
        low, high = solid.bounding_box
        diagonal = np.linalg.norm([high[i] - low[i] for i in range(3)])
        thickness = 2 * solid.mass / sum(f.mass for f in solid.faces)
        size = float(np.clip(0.6 * thickness, diagonal / 70, diagonal / 12))
    size *= scale
    solid = _imprint(solid, regions)
    for face in solid.faces:
        if face.name in regions and regions[face.name].radius:
            face.maxh = min(size, regions[face.name].radius / 3 * scale)
    mesh = occ.OCCGeometry(solid).GenerateMesh(maxh=size, curvaturesafety=2.5 / scale, grading=0.3)
    mesh.SecondOrder()
    surface = mesh.Elements2D().NumPy()
    return {
        "size": size,
        "nodes": np.array(mesh.Coordinates()),
        "tets": np.array(mesh.Elements3D().NumPy()["nodes"][:, TET_ORDER]) - 1,
        "tris": np.array(surface["nodes"][:, TRI_ORDER]) - 1,
        "face": np.array(surface["index"]),
        "names": [mesh.GetBCName(i) for i in range(len(solid.faces))],
    }


def spread(nodes, tris, force):
    """Nodal forces equal to `force` spread evenly over 6-node triangles. Returns (forces, area)."""
    out = np.zeros(len(nodes))
    for r, s in ((1 / 6, 1 / 6), (2 / 3, 1 / 6), (1 / 6, 2 / 3)):
        t = 1 - r - s
        n = np.array([t * (2 * t - 1), r * (2 * r - 1), s * (2 * s - 1), 4 * t * r, 4 * r * s, 4 * t * s])
        dr = np.array([1 - 4 * t, 4 * r - 1, 0, 4 * (t - r), 4 * s, -4 * s])
        ds = np.array([1 - 4 * t, 0, 4 * s - 1, -4 * r, 4 * r, 4 * (t - s)])
        area = np.linalg.norm(
            np.cross(np.einsum("i,eix", dr, nodes[tris]), np.einsum("i,eix", ds, nodes[tris])), axis=1
        ) / 6
        np.add.at(out, tris, area[:, None] * n)
    return out[:, None] / out.sum() * np.asarray(force, float), out.sum()


def _write_input(path: Path, mesh, fixed, loads, youngs, poisson):
    row = lambda values: ",".join(map(str, values))
    lines = ["*NODE,NSET=ALL"]
    lines += [f"{i},{x:.9g},{y:.9g},{z:.9g}" for i, (x, y, z) in enumerate(mesh["nodes"], 1)]
    lines.append("*ELEMENT,TYPE=C3D10,ELSET=PART")
    lines += [row([i, *tet]) for i, tet in enumerate((mesh["tets"] + 1).tolist(), 1)]
    lines += ["*MATERIAL,NAME=M", "*ELASTIC", f"{youngs},{poisson}", "*SOLID SECTION,ELSET=PART,MATERIAL=M"]
    lines += ["*STEP", "*STATIC", "*BOUNDARY"]
    lines += [f"{n + 1},{d + 1},{d + 1}" for n, d in sorted(fixed)]
    lines.append("*CLOAD")
    lines += [f"{n + 1},{d + 1},{loads[n, d]:.9g}" for n, d in np.argwhere(loads)]
    lines += ["*NODE FILE", "U,RF", "*EL FILE", "S", "*END STEP", ""]
    path.write_text("\n".join(lines))


def _read_results(path: Path, count: int) -> dict:
    """Read the fixed-width nodal blocks (DISP, STRESS, FORC) of a CalculiX .frd file."""
    blocks, current = {}, None
    for line in path.read_text().splitlines():
        if line.startswith(" -4"):
            current = blocks[line[5:13].strip()] = np.zeros((count, 6))
        elif line.startswith(" -1") and current is not None:
            values = [float(line[i : i + 12]) for i in range(13, len(line.rstrip()), 12)]
            current[int(line[3:13]) - 1, : len(values)] = values
        elif line.startswith(" -3"):
            current = None
    return blocks


def solve(step: Path, spec, youngs: float, poisson: float, workdir: Path, scale: float = 1.0) -> dict:
    """Mesh, solve and check equilibrium. `scale` above 1 gives a coarser comparison mesh."""
    workdir.mkdir(parents=True, exist_ok=True)
    regions = {f"fixed:{r.name}": r for r in spec.fixed} | {f"load:{r.name}": r for r in spec.loads}
    if len(regions) != len(spec.fixed) + len(spec.loads):
        raise SolveError("every support and every load needs its own name")
    with NETGEN:
        mesh = make_mesh(step, regions, spec.mesh_size, scale)
    nodes, names = mesh["nodes"], np.array(mesh["names"])
    patch = {n: mesh["tris"][np.isin(mesh["face"], np.flatnonzero(names == n) + 1)] for n in regions}
    if empty := [n for n, tris in patch.items() if not len(tris)]:
        raise SolveError(f"no mesh on {', '.join(empty)}")

    loads = np.zeros_like(nodes)
    for load in spec.loads:
        loads += spread(nodes, patch[f"load:{load.name}"], load.force)[0]
    held = {r.name: np.unique(patch[f"fixed:{r.name}"]) for r in spec.fixed}
    fixed = {(int(n), "xyz".index(d)) for r in spec.fixed for n in held[r.name] for d in r.hold}

    # The held directions must stop all six rigid movements, or the answer is meaningless.
    size = np.ptp(nodes, axis=0).max()
    rigid = [[*np.eye(3)[d], *np.cross(nodes[n] - nodes.mean(0), np.eye(3)[d]) / size] for n, d in fixed]
    if np.linalg.matrix_rank(rigid, tol=1e-3) < 6:
        raise SolveError("the supports leave the part free to slide or turn; hold more places or directions")

    job = workdir / "job"
    job.with_suffix(".frd").unlink(missing_ok=True)
    _write_input(job.with_suffix(".inp"), mesh, fixed, loads, youngs, poisson)
    run = _run_ccx(workdir)
    log = run.stdout + run.stderr
    results = _read_results(job.with_suffix(".frd"), len(nodes)) if job.with_suffix(".frd").exists() else {}
    if run.returncode or "*ERROR" in log or not {"DISP", "STRESS", "FORC"} <= results.keys():
        raise SolveError("CalculiX failed; try a smaller mesh_size.\n" + log[-1500:])

    # At held nodes CalculiX reports reaction plus applied load, so take the load back out.
    reaction = results["FORC"][:, :3] - loads
    held_mask = np.zeros_like(nodes, bool)
    held_mask[tuple(zip(*fixed))] = True
    reaction[~held_mask] = 0
    applied = loads.sum(0)
    if np.linalg.norm(reaction.sum(0) + applied) > 0.005 * max(np.abs(loads).sum(), 1e-9):
        raise SolveError(f"reactions {reaction.sum(0)} do not balance the load {applied}")

    xx, yy, zz, xy, yz, zx = results["STRESS"].T
    mises = np.sqrt(((xx - yy) ** 2 + (yy - zz) ** 2 + (zz - xx) ** 2) / 2 + 3 * (xy**2 + yz**2 + zx**2))
    return mesh | {
        "displacement": results["DISP"][:, :3],
        "stress": results["STRESS"],
        "mises": mises,
        "held": held,
        "patch": patch,
        "applied": applied,
        "reactions": {name: reaction[n].sum(0) for name, n in held.items()},
    }
