"""Detailed coupling machining and independent STEP metrology. World coordinates in mm."""

from math import asin, atan2, cos, degrees, hypot, sin, sqrt, tau
import cadquery as cq
from OCP.BRepAdaptor import BRepAdaptor_Surface
from caseio import check

TOL = 1e-5


def ring(f):
    from caseio import fields, scalar

    fields(f, "shape bore_mm outer_mm width_mm split_deg")
    r = scalar(f["bore_mm"], 0) / 2
    R = scalar(f["outer_mm"], 2 * r) / 2
    w = scalar(f["width_mm"], 0)
    scalar(f["split_deg"], 0, 120)
    return (
        cq.Workplane("XZ")
        .polyline([(r, 0), (R, 0), (R, w), (r, w)])
        .close()
        .revolve(360 - f["split_deg"], (0, 0), (0, 1))
        .val()
    )


def machine(parts, p):
    x, y, z = p["at"]
    R = p["R"]
    shaft, hub = parts[p["shaft"]], parts[p["hub"]]

    def place(s, angle):
        return s.rotate((0, 0, 0), (0, 0, 1), degrees(angle)).translate((x, y, 0))

    for start in (p["near"], p["far"]):
        tool = (
            cq.Workplane("XY", origin=(x, y, start))
            .circle(R + 1)
            .circle(p["gr"])
            .extrude(p["groove"])
            .val()
        )
        shaft = shaft.cut(tool)

    def bar(width, top, base, length):
        left = sqrt(R * R - (width / 2) ** 2) * 0.95
        return cq.Solid.makeBox(R + top - left, width, length, (left, -width / 2, base))

    bores = []
    ribs = []
    for i in range(p["n"]):
        angle = p["angle"] + tau * i / p["n"]
        bores.append(place(bar(p["W"], p["H"], z - 1, p["face"] + 2), angle))
        if p["n"] == 1:
            tool = (
                cq.Workplane("YZ", origin=(R - p["depth"], 0, p["z"] + p["length"] / 2))
                .slot2D(p["length"], p["w"], 90)
                .extrude(p["depth"] + 1)
                .val()
            )
            shaft = shaft.cut(place(tool, angle))
        else:
            ribs.append(place(bar(p["w"], p["h"], p["z"], p["length"]), angle))
    if ribs:
        shaft = shaft.fuse(*ribs)
    hub = hub.cut(*bores)
    for k, s in ((p["shaft"], shaft), (p["hub"], hub)):
        s = s.clean()
        check(len(s.Solids()) == 1 and s.isValid(), "machining disconnected " + k)
        parts[k] = s


def cylinders(s):
    for f in s.Faces():
        if f.geomType() != "CYLINDER":
            continue
        c = BRepAdaptor_Surface(f.wrapped).Cylinder()
        if hypot(*c.Axis().Direction().Coord()[:2]) > 1e-10:
            continue
        x, y, _ = c.Location().Coord()
        box = f.BoundingBox()
        v = f.positionAt(0.5, 0.5)
        u = f.normalAt(v)
        yield (x, y, c.Radius(), box.zmin, box.zmax, (v.x - x) * u.x + (v.y - y) * u.y, f.Area())


def seat(s, p, shaft):
    x, y, z = p["at"]
    a, b = (p["near"] + p["groove"], p["far"]) if shaft else (z, z + p["face"])
    rows = [
        v
        for v in cylinders(s)
        if abs(v[2] - p["R"]) < TOL
        and (v[5] > 0) == shaft
        and abs(v[3] - a) < TOL
        and abs(v[4] - b) < TOL
    ]
    check(rows and all(hypot(v[0] - x, v[1] - y) < TOL for v in rows), "missing machined pilot")
    # A key interrupts just part of the shaft circumference. A through hub slot
    # removes a fixed arc for every axial station.
    if not shaft:
        target = (tau - 2 * p["n"] * asin(p["W"] / (2 * p["R"]))) * p["R"] * p["face"]
        check(abs(sum(v[6] for v in rows) - target) < TOL, "broken bore land area")
    x, y, r, a, b = rows[0][:5]
    return 2 * r, [x, y, a], b - a


def measure(parts, p):
    """Reduce STEP geometry to planar limits, coaxial grooves and material volumes."""
    A, B = parts[p["shaft"]], parts[p["hub"]]
    x, y, _ = p["at"]
    R = p["R"]
    measurements = {}
    for label, solid in [(p["shaft"], A), (p["hub"], B)] + [
        (q["id"], parts[q["id"]]) for q in p["aux"]
    ]:
        measurements[label + ".volume"] = solid.Volume()
    grooves = sorted(
        (
            c
            for c in cylinders(A)
            if abs(c[2] - p["gr"]) < TOL
            and c[5] > 0
            and hypot(c[0] - x, c[1] - y) < TOL
            and p["near"] - TOL <= c[3] <= p["far"] + TOL
        ),
        key=lambda v: v[3],
    )
    check(len(grooves) == 2, "two distinct ring grooves required")
    for side, v in zip(("left", "right"), grooves, strict=True):
        measurements[side + ".groove_diameter"] = 2 * v[2]
        measurements[side + ".groove_start"] = v[3]
        measurements[side + ".groove_width"] = v[4] - v[3]
        label = p["id"] + side.title()
        hw = parts[label]
        bb = hw.BoundingBox()
        measurements[side + ".ring_start"] = bb.zmin
        measurements[side + ".ring_width"] = bb.zmax - bb.zmin
        radii = [v[2] for v in cylinders(hw) if hypot(v[0] - x, v[1] - y) < TOL]
        measurements[side + ".ring_ID"] = min(radii) * 2
        measurements[side + ".ring_OD"] = max(radii) * 2

    # Opposed planar shoulders on the shaft, slot ceilings on the bore and the
    # top of a loose key have unique radial normals and span the cut axially.
    def flats(body, positive):
        for f in body.Faces():
            if f.geomType() != "PLANE":
                continue
            ux, uy, uz = f.normalAt().toTuple()
            if abs(uz) > 1e-8:
                continue
            if not positive:
                ux, uy = -ux, -uy
            v = f.Center()
            radius = (v.x - x) * ux + (v.y - y) * uy
            vertices = [(pt.X - x, pt.Y - y, pt.Z) for pt in f.Vertices()]
            yy = [a * uy - b * ux for a, b, _ in vertices]
            zz = [c for _, _, c in vertices]
            yield atan2(uy, ux), radius, max(yy) - min(yy), min(zz), max(zz), f.Area()

    def identify(label, body, positive, radius, times, capsule=False):
        options = [v for v in flats(body, positive) if abs(v[1] - radius) < TOL]
        for i in range(times):
            theta = p["angle"] + tau * i / times
            match = [
                v for v in options if abs(atan2(sin(v[0] - theta), cos(v[0] - theta))) * R < TOL
            ]
            check(len(match) == 1, "missing, misclocked or ambiguous " + label + " face")
            a, r, w, low, high, area = match[0]
            k = label + str(i + 1) + "."
            measurements[k + "radius"] = r
            measurements[k + "width"] = w
            measurements[k + "angle_error"] = R * atan2(sin(a - theta), cos(a - theta))
            if capsule:
                # End vertices of a capsule sit at the arc centres, one radius in.
                low -= w / 2
                high += w / 2
            measurements[k + "start"] = low
            measurements[k + "length"] = high - low
            measurements[k + "area"] = area

    identify("slot", B, False, R + p["H"], p["n"])
    if p["n"] == 1:
        identify("pocket", A, True, R - p["depth"], 1, True)
        identify("key", parts[p["id"] + "Key"], True, R + p["h"], 1, True)
    else:
        identify("rib", A, True, R + p["h"], p["n"])
    return measurements


def observe(model, plans, parts):
    """Extrude the measured outside contour, including actual teeth and phase."""
    from couplings import routes

    output = {}
    bounds = [s.BoundingBox() for s in parts.values()]
    distance = max(b.zmax for b in bounds) - min(b.zmin for b in bounds) + 1
    for key, p in plans.items():
        x, y, _ = p["at"]
        paths = {}
        for route in routes(model, p):
            sign = route["sign"]
            travel = sign * distance
            facts = {}
            for operation, (radius, z, obstacles) in route["obstacles"].items():
                if radius:
                    shape = cq.Solid.makeCylinder(radius, distance, (x, y, z), (0, 0, sign))
                else:
                    end = [
                        f
                        for f in parts[p["hub"]].Faces()
                        if f.geomType() == "PLANE"
                        and abs(f.Center().z - z) < TOL
                        and abs(f.normalAt().z + sign) < TOL
                    ]
                    check(len(end) == 1, "ambiguous hub end")
                    shape = cq.Solid.extrudeLinear(end[0].outerWire(), [], (0, 0, travel))
                check(shape.isValid() and shape.Volume() > 0, "invalid withdrawal envelope")
                values = {}
                for q in obstacles:
                    hit = shape.intersect(parts[q])
                    check(hit.isValid(), "invalid service intersection")
                    volume = sum(abs(s.Volume()) for s in hit.Solids())
                    values[q] = (
                        dict(intersection_mm3=volume, gap_mm=shape.distance(parts[q]))
                        if "path_reserve_mm" in p else volume
                    )
                facts[operation] = values
            paths[route["side"]] = facts
        output[key] = dict(dimensions=measure(parts, p), routes=paths)
    return output
