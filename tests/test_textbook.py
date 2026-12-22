"""The solver against cases with known answers. Run with -s to see the numbers."""

import build123d as bd
import numpy as np
import pytest

from strutwright.solve import solve
from strutwright.spec import StressTest

E, NU = 200_000.0, 0.3


def run(folder, part, fixed, loads, size):
    bd.export_step(part, folder / "part.step")
    spec = StressTest(part="part", fixed=fixed, loads=loads, safety_factor=1, max_deflection=1, mesh_size=size)
    return solve(folder / "part.step", spec, E, NU, folder / "work")


def compare(what, got, expected, tolerance):
    print(f"\n{what}: solver {got:.5g}, textbook {expected:.5g}, difference {100 * (got / expected - 1):+.2f}%", end="")
    assert got == pytest.approx(expected, rel=tolerance)


def test_stretched_bar(tmp_path):
    """Rollers on three faces leave a uniform pull: stress F/A and stretch FL/AE, exactly."""
    length, side, force = 100.0, 10.0, 5000.0
    bar = bd.Box(length, side, side, align=bd.Align.MIN)
    result = run(
        tmp_path, bar,
        [dict(name="x", at=(0, 5, 5), hold="x"), dict(name="y", at=(50, 0, 5), hold="y"), dict(name="z", at=(50, 5, 0), hold="z")],
        [dict(name="pull", at=(length, 5, 5), force=(force, 0, 0))], 5,
    )
    compare("bar stress, highest", result["mises"].max(), force / side**2, 1e-3)
    compare("bar stress, lowest", result["mises"].min(), force / side**2, 1e-3)
    compare("bar stretch", result["displacement"][:, 0].max(), force * length / (side**2 * E), 1e-3)


def test_cantilever(tmp_path):
    """Tip deflection PL^3/3EI plus shear PL/kGA, and bending stress Mc/I near the root."""
    length, width, depth, force = 200.0, 10.0, 20.0, 100.0
    beam = bd.Box(length, width, depth, align=(bd.Align.MIN, bd.Align.CENTER, bd.Align.CENTER))
    result = run(
        tmp_path, beam, [dict(name="root", at=(0, 0, 0))],
        [dict(name="tip", at=(length, 0, 0), force=(0, 0, -force))], 4,
    )
    inertia, shear = width * depth**3 / 12, E / (2 * (1 + NU))
    nodes = result["nodes"]
    tip = -result["displacement"][np.isclose(nodes[:, 0], length), 2].mean()
    compare("cantilever tip deflection", tip, force * length**3 / (3 * E * inertia) + force * length / (5 / 6 * shear * width * depth), 0.01)
    # At the clamp itself a fully fixed face has no finite answer, so fit Mc/I along the top
    # surface from one depth out, and read the straight line back to the root.
    top = np.isclose(nodes[:, 2], depth / 2) & (nodes[:, 0] > depth) & (nodes[:, 0] < length - depth)
    slope, root = np.polyfit(nodes[top, 0], result["stress"][top, 0], 1)
    compare("cantilever root stress", root, force * length * (depth / 2) / inertia, 0.01)
    compare("cantilever root reaction", result["reactions"]["root"][2], force, 1e-3)


def test_plate_with_hole(tmp_path):
    """Peak stress at a hole across a pulled plate: Heywood's factor 2 + (1 - d/W)^3 on the net section."""
    length, width, thick, hole, force = 300.0, 100.0, 5.0, 20.0, 10_000.0
    plate = bd.Box(length, width, thick) - bd.Cylinder(hole / 2, 20)
    result = run(
        tmp_path, plate, [dict(name="end", at=(-length / 2, 0, 0))],
        [dict(name="pull", at=(length / 2, 0, 0), force=(force, 0, 0))], 6,
    )
    near = np.hypot(*result["nodes"][:, :2].T) < hole
    factor = 2 + (1 - hole / width) ** 3
    compare("plate with hole, peak stress", result["stress"][near, 0].max(), factor * force / ((width - hole) * thick), 0.05)
