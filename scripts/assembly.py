"""Build named, positioned parts from STEP or constructive solid geometry. Units mm, deg."""

from collections import Counter
import math
import re

import cadquery as cq
import numpy as np
from OCP.BRepAdaptor import BRepAdaptor_Surface
from cad import export, inspect_step, metrics
from caseio import run, check, scalar, fields
from dfx_common import rows, unique, output, txt, nn
from engineering_math import resources, name
from viewer import render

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
        check(len(p) >= 3 and len(set(p)) == len(p), "unique profile vertices, implicit close")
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
            part = {"add": part.fuse, "cut": part.cut, "intersect": part.intersect}[action](tool).clean()
            check(abs(vol - part.Volume()) > 1e-7, "feature did not change material")
        check(
            part.isValid() and len(part.Solids()) == 1 and part.Volume() > 0,
            "feature must leave one valid solid",
        )
    return part


def cylinder(s, d):
    matches = []
    for face in s.Faces():
        if face.geomType() != "CYLINDER":
            continue
        c = BRepAdaptor_Surface(face.wrapped).Cylinder()
        if abs(2 * c.Radius() - d) > 1e-5:
            continue
        p = np.array(c.Location().Coord())
        u = np.array(c.Axis().Direction().Coord())
        ends = [np.array(v.Center().toTuple()) for v in face.Vertices()]
        # Only use cylindrical surfaces bounded by full, normal, circular rims.
        circles = [
            e
            for e in face.Edges()
            if e.geomType() == "CIRCLE"
            and abs(e.Length() - math.pi * d) < 1e-5
            and abs(e.radius() - d / 2) < 1e-5
        ]
        if len(circles) != 2 or len(face.Wires()) != 1:
            continue
        axial = sorted(float((x - p) @ u) for x in ends)
        if not axial or abs(face.Area() - math.pi * d * (axial[-1] - axial[0])) > 1e-4:
            continue
        xyz = face.positionAt(0.5, 0.5)
        normal = face.normalAt(xyz)
        sense = float(np.dot(np.array(normal.toTuple()), np.array(xyz.toTuple()) - p))
        matches.append((p, u, [p + u * axial[0], p + u * axial[-1]], sense))
    check(len(matches) == 1, "select an unambiguous full cylinder by diameter")
    return matches[0]


def audit(parts, requirements):
    checks = []
    seen = set()
    for m in requirements:
        key = unique(m["id"], seen)
        mode = m["kind"]
        check(m["a"] != m["b"], "self constraint")
        a, b = parts[m["a"]], parts[m["b"]]
        record = dict(id=key, a=m["a"], b=m["b"], kind=mode)
        if mode == "distance":
            fields(m, "id a b kind min_mm max_mm")
            lo = nn(m["min_mm"])
            hi = nn(m["max_mm"])
            check(lo <= hi, "reversed distance bounds")
            g = a.distance(b)
            record.update(gap_mm=g, passed=lo - 1e-7 <= g <= hi + 1e-7)
        else:
            check(mode == "fit", "invalid constraint")
            fields(m, "id a b kind shaft_mm bore_mm max_offset_mm min_overlap_mm clearance_mm")
            d, D = [scalar(m[k], 0) for k in ("shaft_mm", "bore_mm")]
            p, u, e, s = cylinder(a, d)
            q, v, f, t = cylinder(b, D)
            check(s > 0 and t < 0, "fit requires outer shaft and inner bore surfaces")
            offset = max(float(np.linalg.norm(np.cross(x - q, v))) for x in e)
            lo, hi = sorted(float(x @ u) for x in e)
            left, right = sorted(float(x @ u) for x in f)
            overlap = max(0, min(hi, right) - max(lo, left))
            low, high = [nn(x) for x in m["clearance_mm"]]
            check(low <= high, "reversed fit range")
            record.update(
                axis_offset_mm=offset,
                overlap_mm=overlap,
                diametral_mm=D - d,
                passed=bool(
                    offset <= nn(m["max_offset_mm"]) + 1e-7
                    and np.linalg.norm(np.cross(u, v)) < 1e-7
                    and overlap + 1e-7 >= scalar(m["min_overlap_mm"], 0)
                    and low - 1e-7 <= D - d <= high + 1e-7
                ),
            )
        checks.append(record)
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
        if f.geomType() == "PLANE" and abs(f.normalAt().z - 1) < 1e-8 and abs(f.Center().z - t) < 1e-6
    ]
    check(len(faces) == 1, "expected a single top face")
    doc = ezdxf.new("R2010", units=4)
    doc.layers.add("PROFILE")
    attrs = {"layer": "PROFILE"}
    space = doc.modelspace()
    for edge in faces[0].Edges():
        if edge.geomType() == "LINE":
            space.add_line(
                edge.startPoint().toTuple()[:2], edge.endPoint().toTuple()[:2], dxfattribs=attrs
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


def generate(c, out, files):
    fields(c, "definitions occurrences mates")
    definitions = {}
    solids = {}
    seen = set()
    for part in rows(c["definitions"]):
        fields(part, "id material revision features", "density_kg_m3 unit_kg source profile_axis")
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
    check(all(re.fullmatch("#[A-Fa-f0-9]{6}", v) for v in colors.values()), "invalid color")
    rgb = {k: tuple(int(v[i : i + 2], 16) / 255 for i in (1, 3, 5)) for k, v in colors.items()}
    cad = export(
        parts,
        out,
        colors=rgb,
        material={
            k: "'" + v if v.lstrip().startswith(("=", "+", "-", "@")) else v
            for k, v in materials.items()
        },
    )
    reopened = {k: inspect_step(out / "parts" / (k + ".step"))[0] for k in parts}
    check(isinstance(c["mates"], list), "mates must be a list")
    mates = audit(reopened, c["mates"])
    if mates:
        output(out, "mates.csv", mates)
    bom = []
    missing = []
    mass = 0
    for k, n in Counter(articles.values()).items():
        part = definitions[k]
        names = [s for s, p in articles.items() if p == k]
        volumes = [cad["parts"][s]["volume_mm3"] for s in names]
        check(math.isclose(min(volumes), max(volumes), rel_tol=1e-7), "part volumes differ")
        kg = None
        if "density_kg_m3" in part:
            kg = scalar(part["density_kg_m3"], 0) * sum(volumes) * 1e-9
        elif "unit_kg" in part:
            kg = scalar(part["unit_kg"], 0) * n
        if kg is None:
            missing.append(k)
        else:
            mass += kg
        bom.append(
            dict(
                part=k,
                revision=part["revision"],
                qty=n,
                occurrences=" ".join(names),
                material=part["material"],
                volume_mm3=sum(volumes),
                mass_kg=kg,
                source=part.get("source", ""),
            )
        )
    profiles = {
        k: flat(solids[k], part["profile_axis"], out / "profiles" / k)
        for k, part in definitions.items()
        if "profile_axis" in part
    }
    output(out, "articles.csv", bom)
    render(reopened, out / "viewer.html", offsets, colors)
    failures = len(cad["interference_mm3"]) + sum(not m["passed"] for m in mates)
    return dict(
        cad,
        mates=mates,
        profiles=profiles,
        articles=bom,
        unweighed=missing,
        known_mass_kg=mass,
        total_mass_kg=None if missing else mass,
        verification_failures=failures,
        scope="Nominal solid geometry and declared interfaces only. Check tolerances, retention, motion, manufacturing and loads separately.",
    )


def solve(c, out, base):
    files = resources(c, base)
    return generate({k: v for k, v in c.items() if k != "resources"}, out, files)


if __name__ == "__main__":
    run(solve)
