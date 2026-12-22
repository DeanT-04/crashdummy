from build123d import *
from bd_materials.materials.metals import mild_steel, MildSteel
from bd_materials.finishes import powder_coat

view = (50, 20)


def model(
    width=50.0,        # x, plate and arm
    arm=200.0,         # y, reach from the wall
    drop=120.0,        # z, back plate height
    t=4.0,             # plate and arm thickness
    gusset_t=4.0,
    toe=10.0,          # gusset depth at the arm tip, from the arm's top
    fillet_r=3.0,
    screw_x=16.0,
    screw_top=20.0,    # below the arm's top face
    screw_bottom=100.0,
    hole_r=3.3,
    head_r=6.0,
):
    # Wall face is y = 0, shelf underside is z = 0.
    plate = Pos(0, t / 2, -drop / 2) * Box(width, t, drop)
    flange = Pos(0, arm / 2, -t / 2) * Box(width, arm, t)
    side = make_face(
        Polyline((0, 0), (arm, 0), (arm, -toe), (t + 12, -drop), (0, -drop), close=True)
    )
    gusset = extrude(Plane.YZ * side, amount=gusset_t / 2, both=True)
    body = plate + flange + gusset

    # Round every inside corner where plate, arm and gusset meet.
    def inside(e):
        c = e.center()
        on_plate = abs(c.Y - t) < 1e-3
        on_arm = abs(c.Z + t) < 1e-3
        on_web = abs(abs(c.X) - gusset_t / 2) < 1e-3
        return (on_plate and on_arm) or (on_web and (on_plate or on_arm))

    body = fillet([e for e in body.edges() if inside(e)], fillet_r)

    # Round the two outer corners of the arm.
    tips = [
        e for e in body.edges().filter_by(Axis.Z)
        if abs(e.center().Y - arm) < 1e-3 and abs(abs(e.center().X) - width / 2) < 1e-3
    ]
    body = fillet(tips, 8)

    wall_holes = [(sx, -z) for sx in (-screw_x, screw_x) for z in (screw_top, screw_bottom)]
    shelf_holes = [(-14.0, 100.0), (14.0, 100.0)]
    along_y = Rot(-90, 0, 0)  # local z becomes +y
    for x, z in wall_holes:
        body -= Pos(x, t / 2, z) * along_y * Cylinder(hole_r, 4 * t)
    for x, y in shelf_holes:
        body -= Pos(x, y, -t / 2) * Cylinder(2.3, 4 * t)

    body.label = "bracket"
    body.material = mild_steel(MildSteel.GA36_HOT_ROLLED, finish=powder_coat("#30363c"))

    wall = Pos(0, -30, -40) * Box(220, 60, 260)
    shelf = Pos(0, 111, 9) * Box(220, 220, 18)

    parts = [body]
    for i, (x, z) in enumerate(wall_holes, 1):
        screw = Pos(x, t - 25, z) * along_y * Cylinder(3.0, 50)
        screw += Pos(x, t + 2, z) * along_y * Cylinder(head_r, 4)
        screw -= Pos(x, t + 3.5, z) * along_y * extrude(RegularPolygon(2.3, 6), 2)
        wall -= Pos(x, t - 25, z) * along_y * Cylinder(3.0, 50)
        screw.label = f"wall_screw_{i}"
        screw.material = "stainless_g304_annealed"
        parts.append(screw)
    for i, (x, y) in enumerate(shelf_holes, 1):
        screw = Pos(x, y, -t + 8) * Cylinder(2.0, 16)
        screw += Pos(x, y, -t - 1.25) * Cylinder(4.0, 2.5)
        shelf -= Pos(x, y, -t + 8) * Cylinder(2.0, 16)
        screw.label = f"shelf_screw_{i}"
        screw.material = "stainless_g304_annealed"
        parts.append(screw)

    wall.label = "wall"
    wall.material = "ceramic_generic"  # stand-in: the material list has no masonry
    shelf.label = "shelf"
    shelf.material = "oak"
    return parts + [wall, shelf]
