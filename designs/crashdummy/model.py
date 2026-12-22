"""The mascot: a crash-test dummy holding up more than he should.

Everything but the beam is there for looks. x: across, y: towards the viewer, z: up.
"""

from bd_materials import FinishedMaterial, resolve
from bd_materials.materials.metals import MildSteel, mild_steel
from build123d import *

view = (14, 4)


def limb(a, b, r1, r2):
    """A tapered limb with round ends."""
    a, b = Vector(a), Vector(b)
    core = Plane(a, z_dir=b - a) * Cone(r1, r2, (b - a).length, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return core + Pos(*a) * Sphere(r1) + Pos(*b) * Sphere(r2)


def model(
    beam_length=1500.0,
    beam_height=70.0,
    beam_width=70.0,
    web=6.0,  # thickness of the beam's upright
    flange=7.0,  # thickness of its top and bottom
):
    plastic = resolve("abs_generic").material
    skin = FinishedMaterial(plastic, color="#f7b90a")
    dark = FinishedMaterial(plastic, color="#17191d")
    parts = []

    def add(label, shape, material):
        shape.label, shape.material = label, material
        parts.append(shape)

    # Head: an egg with a jaw, flattened a little at the back.
    skull = Pos(0, 0, 655) * scale(Sphere(100), (0.86, 0.98, 1.12))
    jaw = Pos(0, 14, 600) * scale(Sphere(80), (0.84, 0.95, 0.86))
    add("head", skull + jaw, skin)
    for side, x in (("left", 34), ("right", -34)):
        eye = Pos(x, 84, 668) * Rot(-90 + 8, 0, 0) * Cylinder(15, 22)
        add(f"eye_{side}", eye, dark)
        ear = Pos(x / 34 * 82, 0, 655) * Rot(0, 90, 0) * Cylinder(30, 14)
        add(f"ear_{side}", fillet(ear.edges(), 4), dark)
    add("mouth", Pos(0, 88, 590) * Rot(8, 0, 0) * Box(54, 20, 9), dark)

    neck = Part() + [Pos(0, -6, z) * Cylinder(43 - i % 2 * 7, 14) for i, z in enumerate(range(476, 560, 14))]
    add("neck", neck, dark)

    chest = extrude(Plane.XY.offset(150) * RectangleRounded(330, 190, 80), 320, taper=-2)
    chest = fillet(chest.edges().group_by(Axis.Z)[-1], 60)
    add("chest", chest, skin)
    add("waist", Pos(0, 0, 90) * Cylinder(105, 130), dark)
    hips = extrude(Plane.XY.offset(-130) * RectangleRounded(300, 180, 75), 170)
    add("hips", fillet(hips.edges(), 30), skin)

    # The marker crash labs film: a circle in four quarters.
    disc = Pos(0, 88, 330) * Rot(-90, 0, 0) * Cylinder(62, 40)
    quarters = Pos(31, 100, 361) * Box(62, 80, 62) + Pos(-31, 100, 299) * Box(62, 80, 62)
    white = FinishedMaterial(plastic, color="#f4f1ea")
    add("marker_dark", disc & quarters, dark)
    add("marker_light", disc - quarters, white)

    for side, s in (("left", 1), ("right", -1)):
        shoulder, elbow, wrist = (s * 218, 0, 418), (s * 392, 14, 500), (s * 352, 0, 742)
        add(f"shoulder_{side}", Pos(*shoulder) * Sphere(62), dark)
        add(f"upper_arm_{side}", limb((s * 262, 3, 438), (s * 352, 11, 481), 50, 42), skin)
        add(f"elbow_{side}", Pos(*elbow) * Sphere(46), dark)
        add(f"forearm_{side}", limb((s * 386, 11, 545), (s * 358, 2, 700), 43, 32), skin)
        add(f"wrist_{side}", Pos(*wrist) * Cylinder(27, 30), dark)
        palm = Pos(s * 350, 0, 778) * Box(96, 100, 24)
        add(f"hand_{side}", fillet(palm.edges(), 9), skin)
        add(f"hip_joint_{side}", Pos(s * 88, 0, -150) * Sphere(66), dark)
        add(f"thigh_{side}", limb((s * 92, 0, -215), (s * 100, 0, -420), 68, 56), skin)

    section = Rectangle(beam_width, beam_height) - Pos((beam_width + web) / 4, 0) * Rectangle(
        (beam_width - web) / 2, beam_height - 2 * flange
    ) - Pos(-(beam_width + web) / 4, 0) * Rectangle((beam_width - web) / 2, beam_height - 2 * flange)
    beam = extrude(Plane.YZ * section, beam_length / 2, both=True)
    add("beam", Pos(0, 0, 790 + beam_height / 2) * beam, mild_steel(MildSteel.GA36_HOT_ROLLED))
    return parts
