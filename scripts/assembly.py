"""Build named, positioned parts from STEP or constructive solid geometry. Units mm, deg."""

import math
import re

import cadquery as cq
import numpy as np
from OCP.BRepAdaptor import BRepAdaptor_Surface
from cad import export, inspect_step, metrics
from caseio import run, check, scalar, fields
from dfx_common import rows, unique, output, txt
from engineering_math import resources, name
from viewer import render
from interfaces import MATCH_MM, assess

ZERO = [0, 0, 0]


def vec(v):
    check(isinstance(v, list) and len(v) == 3, "expected XYZ vector")
    return [scalar(x) for x in v]


def place(s, c):
    # Extrinsic Rx then Ry then Rz. Apply translation last.
    for i, a in enumerate(vec(c.get("rotate_deg", ZERO))):
        if a:
            s = s.rotate(ZERO, np.eye(3)[i].tolist(), a)
    return s.translate(vec(c.get("at_mm", ZERO)))


def primitive(f, files):
    op = f["shape"]
    from features import SPEC, solid

    if op == "split_ring":
        from coupling_cad import ring

        return ring(f)
    if op == "spur":
        from gear_profile import solid as gear_solid

        return gear_solid(f)
    if op == "rotor":
        from rotor_profile import solid as rotor_solid

        return rotor_solid(f)
    if op in SPEC:
        s = solid(f)
        check(s.isValid() and s.Volume() > 0 and len(s.Solids()) == 1, "invalid feature geometry")
        return place(s, f)
    spec = {
        "box": "size_mm",
        "cylinder": "diameter_mm length_mm",
        "profile": "xy_mm depth_mm",
        "revolve": "rz_mm",
        "sphere": "radius_mm",
        "step": "resource",
    }
    check(op in spec, "unknown shape")
    fields(f, "shape " + spec[op], "at_mm rotate_deg action")
    if op == "box":
        dims = vec(f["size_mm"])
        check(min(dims) > 0, "positive box size")
        s = cq.Solid.makeBox(*dims)
    elif op == "cylinder":
        s = cq.Solid.makeCylinder(scalar(f["diameter_mm"], 0) / 2, scalar(f["length_mm"], 0))
    elif op == "sphere":
        s = cq.Solid.makeSphere(scalar(f["radius_mm"], 0), angleDegrees1=-90)
    elif op == "step":
        solids = inspect_step(files[f["resource"]])
        check(len(solids) == 1, "one solid per imported part")
        s = solids[0]
    else:
        p = [(scalar(x), scalar(y)) for x, y in rows(f["xy_mm" if op == "profile" else "rz_mm"])]
        check(
            len(p) >= 3 and len(set(p)) == len(p),
            "unique profile vertices, implicit close",
        )
        if op == "profile":
            s = cq.Workplane("XY").polyline(p).close().extrude(scalar(f["depth_mm"], 0)).val()
        else:
            check(min(x for x, z in p) >= 0, "negative radius")
            s = cq.Workplane("XZ").polyline(p).close().revolve(360, (0, 0), (0, 1)).val()
    check(s.isValid() and s.Volume() > 0, "invalid primitive")
    return place(s, f)


def build(features, files):
    part = None
    for f in rows(features):
        tool = primitive(f, files)
        action = f.get("action", "add")
        check(action in ("add", "cut", "intersect"), "invalid feature action")
        if part is None:
            check(action == "add", "first feature must add material")
            part = tool
        else:
            vol = part.Volume()
            part = {"add": part.fuse, "cut": part.cut, "intersect": part.intersect}[action](
                tool
            ).clean()
            check(abs(vol - part.Volume()) > 1e-7, "feature did not change material")
        check(
            part.isValid() and len(part.Solids()) == 1 and part.Volume() > 0,
            "feature must leave one valid solid",
        )
    return part


def cylinders(s):
    """Extract each complete cylinder once. Keep dimensions from the reopened solid."""
    for face in s.Faces():
        if face.geomType() != "CYLINDER" or len(face.Wires()) != 1:
            continue
        c = BRepAdaptor_Surface(face.wrapped).Cylinder()
        d = 2 * c.Radius()
        circles = [
            e
            for e in face.Edges()
            if e.geomType() == "CIRCLE"
            and e.IsClosed()
            and abs(e.Length() - math.pi * d) < MATCH_MM
            and abs(e.radius() - d / 2) < MATCH_MM
        ]
        if len(circles) != 2:
            continue
        p = np.array(c.Location().Coord())
        u = np.array(c.Axis().Direction().Coord())
        centers = [np.array(e.arcCenter().toTuple()) for e in circles]
        if any(np.linalg.norm(np.cross(x - p, u)) > MATCH_MM for x in centers):
            continue
        lo, hi = sorted(float((x - p) @ u) for x in centers)
        if hi <= lo or abs(face.Area() - math.pi * d * (hi - lo)) > 1e-4:
            continue
        xyz = face.positionAt(0.5, 0.5)
        normal = face.normalAt(xyz)
        sense = float(np.dot(np.array(normal.toTuple()), np.array(xyz.toTuple()) - p))
        yield d, p + u * lo, u, hi - lo, sense


def select(surfaces, mate, side):
    d = scalar(mate[side + "_mm"], 0)
    locator = side + "_axis_mm"
    point = np.array(vec(mate[locator])) if locator in mate else None
    choices = []
    for diameter, p, u, length, sense in surfaces:
        if abs(d - diameter) > MATCH_MM or (sense if side == "shaft" else -sense) <= 0:
            continue
        if point is not None and (
            np.linalg.norm(np.cross(point - p, u)) > MATCH_MM
            or not -MATCH_MM <= float((point - p) @ u) <= length + MATCH_MM
        ):
            continue
        choices.append((diameter, p, u, length))
    check(
        len(choices) == 1,
        f"{mate['id']} needs one complete {side} cylinder, found {len(choices)}. Check diameter, surface direction and {locator} in assembly coordinates.",
    )
    return choices[0]


def audit(parts, requirements, measurements=None, gears=None, couplings=None):
    checks, seen, cache = [], set(), {}

    def surface(m, key, side):
        mate = m
        for p in (couplings or {}).values():
            if m["id"] == p["fit"]:
                from coupling_cad import seat

                d, base, width = seat(parts[key], p, side == "shaft")
                if side + "_axis_mm" in m:
                    point = vec(m[side + "_axis_mm"])
                    check(
                        math.dist(point[:2], base[:2]) < MATCH_MM
                        and base[2] - MATCH_MM <= point[2] <= base[2] + width + MATCH_MM,
                        "axis selector misses the coupling",
                    )
                return d, np.array(base), np.array([0.0, 0.0, 1.0]), width
            if side == "shaft" and key == p["shaft"] and "shaft_axis_mm" not in m:
                # Two ring grooves can split one journal into three. Locate the bearing first.
                _, q, v, length = surface(m, m["b"], "bore")
                mate = dict(m, shaft_axis_mm=(q + v * length / 2).tolist())
                break
        if key not in cache:
            cache[key] = list(cylinders(parts[key]))
        return select(cache[key], mate, side)

    for m in requirements:
        key = unique(m["id"], seen)
        a, b = m["a"], m["b"]
        check(a in parts and b in parts and a != b, "two distinct occurrences required")
        if m["kind"] == "roll":
            from gear_profile import roll

            facts = roll(m, gears, parts)
        elif m["kind"] == "distance":
            facts = dict(id=key, gap_mm=parts[a].distance(parts[b]))
        else:
            check(m["kind"] == "fit", "invalid constraint")
            d, p, u, length = surface(m, a, "shaft")
            D, q, v, depth = surface(m, b, "bore")
            offset = max(float(np.linalg.norm(np.cross(x - q, v))) for x in (p, p + u * length))
            left, right = sorted(float((x - p) @ u) for x in (q, q + v * depth))
            facts = dict(
                id=key,
                shaft_mm=d,
                bore_mm=D,
                axis_offset_mm=offset,
                axis_sine=float(np.linalg.norm(np.cross(u, v))),
                shaft_length_mm=length,
                bore_start_mm=left,
                bore_end_mm=right,
            )
            if "manufacturing" in m:
                from manufacturing import measure_access

                check(not any(plan["fit"] == key for plan in (couplings or {}).values()),
                      "manufacturing requires complete cylinders")
                facts["access"] = measure_access(parts[b], q, v, depth, m["manufacturing"]["boring"])
            if m.get("joint_axis") or "manufacturing" in m:
                facts.update(shaft_origin_mm=p.tolist(), shaft_direction=u.tolist())
        checks.append(assess(m, facts, gears))
        if measurements is not None:
            measurements.append(facts)
    return checks


def flat(s, axis, folder):
    """Write a local drawing for a straight extrusion and prove it by solid comparison."""
    import ezdxf
    from cutcheck import inspect
    from cad import verify
    from caseio import dump

    check(axis in ("X", "Y", "Z"), "choose the local thickness axis")
    if axis == "X":
        s = s.rotate(ZERO, (0, 1, 0), -90)
    if axis == "Y":
        s = s.rotate(ZERO, (1, 0, 0), 90)
    low, high = metrics(s)["bounds_mm"]
    t = high[2] - low[2]
    check(t > 0, "positive thickness")
    stock = s.translate(tuple(-v for v in low))
    folder.mkdir(parents=True)
    path = folder / "profile.dxf"
    step = folder / "reference.step"
    stock.exportStep(str(step))
    verify(step, {"blank": stock})
    faces = [
        f
        for f in stock.Faces()
        if f.geomType() == "PLANE"
        and abs(f.normalAt().z - 1) < 1e-8
        and abs(f.Center().z - t) < 1e-6
    ]
    check(len(faces) == 1, "expected a single top face")
    doc = ezdxf.new("R2010", units=4)
    doc.layers.add("PROFILE")
    attrs = {"layer": "PROFILE"}
    space = doc.modelspace()
    for edge in faces[0].Edges():
        if edge.geomType() == "LINE":
            space.add_line(
                edge.startPoint().toTuple()[:2],
                edge.endPoint().toTuple()[:2],
                dxfattribs=attrs,
            )
        elif edge.geomType() == "CIRCLE" and edge.IsClosed():
            space.add_circle(edge.arcCenter().toTuple()[:2], edge.radius(), dxfattribs=attrs)
        else:
            raise ValueError("planar drawing supports straight edges and complete circles")
    doc.saveas(path)
    record = inspect(path, "PROFILE", t, step)
    record.update(
        local_axis=axis,
        thickness_mm=t,
        scope="Nominal uncompensated profile. Check process, datums, tolerance, finish and tool access separately.",
    )
    output(folder, "contours.csv", record["contours"])
    dump(folder / "comparison.json", record)
    return record


def tool_gaps(plans, parts):
    """Continuous axial socket sweeps clear of both ends of the reopened assembly."""
    from mounts import corridors

    bounds = [metrics(p)["bounds_mm"] for p in parts.values()]
    low = min(b[0][2] for b in bounds) - 1
    high = max(b[1][2] for b in bounds) + 1
    records = []
    for probe, targets in corridors(plans, parts):
        z = probe["seat_mm"]
        start, end = (z, high) if probe["side"] == "head" else (low, z)
        tool = cq.Solid.makeCylinder(probe["radius_mm"], end - start, (*probe["xy_mm"], start))
        records.append(
            dict(
                bolt=probe["bolt"],
                side=probe["side"],
                gaps_mm={k: tool.distance(parts[k]) for k in targets},
            )
        )
    return records


def generate(c, out, files):
    import mounts
    import couplings

    c, seats = couplings.expand(c)
    c, plans = mounts.expand(c)
    fields(c, "definitions occurrences mates")
    definitions = {}
    solids = {}
    seen = set()
    for part in rows(c["definitions"]):
        fields(
            part,
            "id material revision features",
            "density_kg_m3 unit_kg source profile_axis tooling",
        )
        key = name(unique(part["id"], seen))
        txt(part["material"])
        txt(part["revision"])
        check(not ("density_kg_m3" in part and "unit_kg" in part), "choose one mass basis")
        if "unit_kg" in part or any(f["shape"] == "step" for f in part["features"]):
            txt(part["source"])
        definitions[key] = part
        solids[key] = build(part["features"], files)
    parts = {}
    colors = {}
    offsets = {}
    materials = {}
    articles = {}
    ids = set()
    for x in rows(c["occurrences"]):
        fields(x, "id part", "color at_mm rotate_deg explode_mm")
        key = name(unique(x["id"], ids))
        k = x["part"]
        defn = definitions[k]
        parts[key] = place(solids[k], x)
        colors[key] = x.get("color", "#497997")
        offsets[key] = vec(x.get("explode_mm", ZERO))
        materials[key] = defn["material"]
        articles[key] = k
    check(set(articles.values()) == set(definitions), "unused part definition")
    check(
        all(re.fullmatch("#[A-Fa-f0-9]{6}", v) for v in colors.values()),
        "invalid color",
    )
    rgb = {k: tuple(int(v[i : i + 2], 16) / 255 for i in (1, 3, 5)) for k, v in colors.items()}
    if seats:
        from coupling_cad import machine

        for p in seats.values():
            machine(parts, p)
    verified = {}
    cad = export(
        parts,
        out,
        verified=verified,
        colors=rgb,
        material={
            k: "'" + v if v.lstrip().startswith(("=", "+", "-", "@")) else v
            for k, v in materials.items()
        },
    )
    from rotor_profile import records as rotor_records

    if seats:
        cad["couplings"] = seats
    rotors = rotor_records(c, cad)
    if rotors:
        cad["rotors"] = rotors
    from gear_profile import records as gear_records

    gears = gear_records(c, cad, verified)
    if gears:
        cad["gears"] = gears
    reopened = verified["assembly"]
    check(isinstance(c["mates"], list), "mates must be a list")
    measurements = {"assembly": [], "parts": []}
    mates = audit(reopened, c["mates"], measurements["assembly"], gears, seats)
    part_mates = audit(verified["parts"], c["mates"], measurements["parts"], gears, seats)
    from manufacturing import evidence

    for key, data in evidence(c["mates"], measurements, seats).items():
        cad[key] = data
        output(out, key + ".csv", data)
    if mates:
        output(out, "mates.csv", mates)
        output(out, "part_mates.csv", part_mates)
    from assembly_records import articles_from_measurements, failure_count

    bom, missing, mass = articles_from_measurements(c, cad)
    profiles = {
        k: flat(solids[k], part["profile_axis"], out / "profiles" / k)
        for k, part in definitions.items()
        if "profile_axis" in part
    }
    output(out, "articles.csv", bom)
    from features import plan

    cad["tooling"] = plan(c)
    if cad["tooling"]:
        output(out, "tooling.csv", cad["tooling"])
    if plans:
        for facts in measurements.values():
            mounts.check_positions(plans, facts)
        observed = {src: tool_gaps(plans, verified[src]) for src in ("assembly", "parts")}
        checks, access = mounts.assess(plans, cad["parts"], observed)
        cad.update(mounts=plans, mount_measurements=observed, mount_checks=checks, access=access)
        output(out, "mount_checks.csv", checks)
        output(out, "access.csv", access)
    if seats:
        from coupling_cad import observe

        facts = {src: observe(c, seats, verified[src]) for src in ("assembly", "parts")}
        tables = couplings.assess(c, seats, cad, facts)
        cad.update(coupling_measurements=facts, **tables)
        for k, data in tables.items():
            output(out, k + ".csv", data)
    # Tessellation can enlarge OCC bounding boxes. Measure exact surfaces first.
    render(reopened, out / "viewer.html", offsets, colors)
    failures = failure_count(cad, mates, part_mates)
    return dict(
        cad,
        mates=mates,
        part_mates=part_mates,
        mate_measurements=measurements,
        profiles=profiles,
        articles=bom,
        unweighed=missing,
        known_mass_kg=mass,
        total_mass_kg=None if missing else mass,
        verification_failures=failures,
        scope="Reopened assembly and occurrence solids. Only explicit interface budgets include variation. Check shape errors, retention, motion, manufacturing and loads separately.",
    )


def solve(c, out, base):
    files = resources(c, base)
    return generate({k: v for k, v in c.items() if k != "resources"}, out, files)


if __name__ == "__main__":
    run(solve)
