"""Steel wall bracket carrying an oak shelf, shown screwed to a wall.

x: along the wall, y: out from the wall, z: up. The wall surface is y = 0.
"""

from bd_materials.finishes import powder_coat, zinc_plate, Sheen
from bd_materials.materials.metals import MildSteel, mild_steel
from build123d import *

view = (40, -14)  # from slightly below, so the shelf does not hide the bracket

def model(
    width=50.0,  # of both plates
    height=160.0,  # of the wall plate
    reach=200.0,  # of the arm, from the wall
    thickness=5.0,  # of both plates
    gusset=5.0,  # rib thickness
    gusset_reach=165.0,  # rib length along the arm; 120 failed the lean test, see hand_calc.md
    gusset_drop=110.0,  # rib length down the wall plate
    fillet_radius=4.0,  # weld line between rib and plates
    hole=6.5,  # clearance for M6 screws
    hole_inset=11.0,  # hole centres to the plate's side edges and bottom
    top_holes=30.0,  # hole centres below the arm's top surface
):
    steel = mild_steel(MildSteel.GA36_HOT_ROLLED, finish=powder_coat("#2b3036", Sheen.MATTE))
    x = width / 2 - hole_inset
    screws = [(sx * x, z) for sx in (-1, 1) for z in (-top_holes, hole_inset - height)]

    # Arm top is z = 0. The rib overlaps the plates, then the inside corners are filleted.
    plate = Box(width, thickness, height, align=(Align.CENTER, Align.MIN, Align.MAX))
    arm = Box(width, reach, thickness, align=(Align.CENTER, Align.MIN, Align.MAX))
    rib = extrude(
        Plane.YZ * make_face(Polyline((0, 0), (gusset_reach, 0), (gusset_reach, -thickness - 8),
                                      (thickness + 8, -gusset_drop), (0, -gusset_drop), close=True)),
        gusset / 2, both=True,
    )
    bracket = plate + arm + rib
    inside = [
        e for e in bracket.edges()
        if abs(e.center().X) < gusset / 2 + 1e-3
        and (abs(e.center().Z + thickness) < 1e-3 and thickness < e.center().Y < gusset_reach + 1e-3
             or abs(e.center().Y - thickness) < 1e-3 and -gusset_drop - 1e-3 < e.center().Z < -thickness)
    ]
    bracket = fillet(inside, fillet_radius)
    corners = bracket.edges().filter_by(Axis.Z).group_by(Axis.Y)[-1]
    bracket = fillet(corners, 10)
    bracket = fillet(bracket.edges().filter_by(Axis.Y).group_by(Axis.Z)[0], 6)
    for sx, z in screws:
        bracket -= Pos(sx, 0, z) * Rot(90, 0, 0) * Cylinder(hole / 2, 4 * thickness)
    bracket.label, bracket.material = "bracket", steel

    parts = [bracket]
    zinc = mild_steel(MildSteel.G1018_COLD_DRAWN, finish=zinc_plate())
    for i, (sx, z) in enumerate(screws, 1):
        head = Cylinder(6, 4, align=(Align.CENTER, Align.CENTER, Align.MIN))
        head = fillet(head.edges().group_by(Axis.Z)[-1], 1.8)
        head -= Pos(0, 0, 2) * extrude(RegularPolygon(2.3, 6), 5)
        screw = Pos(sx, thickness, z) * Rot(-90, 0, 0) * (head + Pos(0, 0, -20) * Cylinder(2.9, 41))
        screw.label, screw.material = f"screw_{i}", zinc
        parts.append(screw)

    shelf = Pos(0, 2, 0) * Box(360, reach + 25, 22, align=(Align.CENTER, Align.MIN, Align.MIN))
    shelf = fillet(shelf.edges(), 2.5)
    shelf.label, shelf.material = "shelf", "oak"
    wall = Box(460, 40, 330, align=(Align.CENTER, Align.MAX, Align.CENTER))
    wall = Pos(0, 0, -55) * wall
    for sx, z in screws:
        wall -= Pos(sx, 0, z) * Rot(90, 0, 0) * Cylinder(3, 60)
    wall.label, wall.material = "wall", "ceramic"
    return parts + [shelf, wall]
