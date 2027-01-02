"""Recognize closed prismatic features in a single solid, in the imported part frame."""

from collections import defaultdict
from math import isclose, pi

import cadquery as cq
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRep import BRep_Tool

from caseio import check
from cad import metrics

EPS = 1e-5  # mm, geometric matching only
ANGLE = 1e-8  # unit vector residual


def near(a, b):
    return isclose(a, b, abs_tol=EPS, rel_tol=1e-10)


def xyz(v):
    return [round(q, 8) or 0.0 for q in v.toTuple()]


def parallel(a, b):
    return a.cross(b).Length <= ANGLE


def aligned(a, b):
    return parallel(a, b) and a.dot(b) > 0


def match(a, b):
    return (a - b).Length <= EPS


def profile(wire):
    """Recognize only complete convex circles, rectangles, rounded rectangles and slots."""
    edges = wire.Edges()
    lines = [e for e in edges if e.geomType() == "LINE"]
    arcs = [e for e in edges if e.geomType() == "CIRCLE"]
    if len(lines) + len(arcs) != len(edges) or not edges or not wire.IsClosed():
        return None
    area = cq.Face.makeFromWires(wire).Area()
    if area <= EPS or min(e.Length() for e in edges) <= EPS:
        return None
    r = arcs[0].radius() if arcs else 0
    if arcs and (
        not all(near(e.radius(), r) for e in arcs)
        or not near(sum(e.Length() for e in arcs), 2 * pi * r)
    ):
        return None
    if not lines:
        if all(match(e.arcCenter(), arcs[0].arcCenter()) for e in arcs) and near(
            area, pi * r * r
        ):
            return dict(profile="circle", diameter_mm=2 * r)
        return None
    if len(lines) not in (2, 4) or len(arcs) not in (0, len(lines)):
        return None
    a = lines[0].tangentAt()
    first = [e.Length() for e in lines if parallel(a, e.tangentAt())]
    second = [e.Length() for e in lines if abs(a.dot(e.tangentAt())) <= ANGLE]
    if len(first) != 2 or not near(*first) or len(second) != len(lines) - 2:
        return None
    if second and not near(*second):
        return None
    if not second and not arcs:
        return None
    if arcs:
        # Each corner must join two different straight runs tangentially.
        for arc in arcs:
            if not near(arc.Length(), 2 * pi * r / len(arcs)):
                return None
            for p in (arc.startPoint(), arc.endPoint()):
                if not any(
                    (match(p, e.startPoint()) or match(p, e.endPoint()))
                    and abs((p - arc.arcCenter()).normalized().dot(e.tangentAt()))
                    <= ANGLE
                    for e in lines
                ):
                    return None
    w, length = sorted([2 * r + first[0], 2 * r + (second[0] if second else 0)])
    if not near(area, length * w - (4 - pi) * r * r):
        return None
    return dict(
        profile="slot" if not second else "rounded_rectangle" if arcs else "rectangle",
        length_mm=length,
        length_axis=xyz(max(lines, key=lambda e: e.Length()).tangentAt()),
        width_mm=w,
        corner_radius_mm=r,
    )


def index_faces(body):
    faces = {f"F{i:04d}": face for i, face in enumerate(body.Faces(), 1)}
    adj = defaultdict(list)
    loops = {}
    for key, face in faces.items():
        for e in face.Edges():
            adj[e].append(key)
        if face.geomType() == "PLANE":
            for i, wire in enumerate([face.outerWire(), *face.innerWires()]):
                loops[(key, i)] = wire
    return faces, adj, loops


def other(adj, edge, key):
    neighbors = adj[edge]
    if len(neighbors) == 2:
        return next((k for k in neighbors if k != key), None)


def wall_end(wall, edge, n):
    """Require exactly a translated edge and straight, normal rails, including a seam."""
    if (
        wall.innerWires()
        or wall.geomType() != {"CIRCLE": "CYLINDER", "LINE": "PLANE"}[edge.geomType()]
    ):
        return
    if wall.geomType() == "CYLINDER":
        cyl = BRepAdaptor_Surface(wall.wrapped).Cylinder()
        if not parallel(n, cq.Vector(cyl.Axis().Direction())) or not near(
            cyl.Radius(), edge.radius()
        ):
            return
    elif abs(wall.normalAt().dot(n)) > ANGLE:
        return
    others = [e for e in wall.Edges() if e != edge]
    rails = [e for e in others if e.geomType() == "LINE" and parallel(e.tangentAt(), n)]
    far = [e for e in others if e not in rails]
    if len(rails) != (1 if edge.IsClosed() else 2) or len(far) != 1:
        return
    far = far[0]
    if far.geomType() != edge.geomType() or not near(far.Length(), edge.Length()):
        return
    delta = far.Center() - edge.Center()
    depth = n.dot(delta)
    if abs(depth) <= EPS or not match(delta, n * depth):
        return
    if not all(near(e.Length(), abs(depth)) for e in rails) or not near(
        wall.Area(), abs(depth) * edge.Length()
    ):
        return
    # Face normals point into the void on a cut and away from the axis on a boss.
    p = edge.positionAt(0.5)
    return far, depth, wall.normalAt(p + delta * 0.5)


def sweep(key, wire, shape, faces, adj, lookup):
    start = faces[key[0]]
    n = start.normalAt()
    center = cq.Face.makeFromWires(wire).Center()
    walls = []
    dst = None
    for edge in wire.Edges():
        wall_id = other(adj, edge, key[0])
        if wall_id is None or wall_id in walls:
            return
        end = wall_end(faces[wall_id], edge, n)
        if not end:
            return
        far, d, normal = end
        partner = lookup.get((other(adj, far, wall_id), far))
        if partner is None or partner == key:
            return
        radial = (edge.positionAt(0.5) - center).dot(normal)
        if abs(radial) <= EPS:
            return
        if dst is None:
            dst, depth, external = partner, d, radial > 0
        if dst != partner or not near(d, depth) or external != (radial > 0):
            return
        walls.append(wall_id)
    if external and shape["profile"] != "circle":
        return
    return dict(
        profile=shape,
        ends=(key, dst),
        walls=sorted(walls),
        depth=abs(depth),
        centers=(center, center + n * depth),
        axis=n * (1 if depth > 0 else -1),
        external=external,
    )


def segments(faces, adj, loops, shapes):
    lookup = {(key[0], e): key for key, w in loops.items() for e in w.Edges()}
    used = set()
    for key, shape in shapes.items():
        if not shape or key in used:
            continue
        s = sweep(key, loops[key], shape, faces, adj, lookup)
        if not s:
            continue
        a, b = s["ends"]
        if len(loops[b].Edges()) != len(s["walls"]) or b in used:
            continue
        # The solid-side test must agree with both end-loop roles.
        outward = [s["axis"] * (-1), s["axis"]]
        if not all(
            aligned(faces[k].normalAt(), u * (1 if bool(i) != s["external"] else -1))
            for (k, i), u in zip((a, b), outward)
        ):
            continue
        used.update((a, b))
        yield s


def orient(s, first):
    if s["ends"][0] == first:
        return s
    return dict(
        s, ends=s["ends"][::-1], centers=s["centers"][::-1], axis=s["axis"] * (-1)
    )


def stepped(s, by_end, faces):
    """Join exactly one annular shoulder to the smaller cylindrical bore."""
    a, b = s["ends"]
    if (
        b[1]
        or len(faces[b[0]].innerWires()) != 1
        or s["profile"]["profile"] != "circle"
    ):
        return
    key = (b[0], 1)
    t = by_end.get(key)
    if not t or t["external"] or t["profile"]["profile"] != "circle":
        return
    t = orient(t, key)
    if (
        t["profile"]["diameter_mm"] + EPS < s["profile"]["diameter_mm"]
        and match(s["centers"][1], t["centers"][0])
        and aligned(s["axis"], t["axis"])
    ):
        return t


def clear(body, wire, axis, depth, extend, reach):
    """The entire profile must have a clear axial path, including beyond each open end."""
    solid = cq.Solid.extrudeLinear(
        wire, [], axis * (depth + reach * (1 + int(extend)))
    ).translate(axis * (-reach))
    check(solid.isValid() and solid.Volume() > 0, "invalid axial clearance probe")
    common = body.intersect(solid)
    check(common.isValid(), "invalid axial intersection")
    return not common.Solids()


def feature(s, t, body, faces, loops, reach):
    """Accept a single complete sweep or a linked two-diameter recess."""
    a = s["ends"][0]
    last = t or s
    b = last["ends"][1]
    through = bool(b[1])
    shape = s["profile"]
    depth = s["depth"]
    axis = s["axis"]
    ids = s["walls"].copy()
    if s["external"]:
        kind = "outside_cylinder"
    else:
        if not a[1] or (not through and faces[b[0]].innerWires()):
            return
        if not clear(body, loops[a], axis, depth, through and not t, reach):
            return
        if t:
            if not clear(body, loops[t["ends"][0]], axis, t["depth"], through, reach):
                return
            kind = "through_counterbore" if through else "blind_counterbore"
            shape = dict(
                t["profile"], recess_mm=shape["diameter_mm"], recess_depth_mm=depth
            )
            depth += t["depth"]
            ids.extend([s["ends"][1][0], *t["walls"]])
        elif shape["profile"] == "circle":
            kind = "through_hole" if through else "blind_hole"
        else:
            kind = "window" if through else "pocket"
        if not through:
            ids.append(b[0])
    return dict(
        kind=kind,
        **shape,
        span_mm=depth,
        axis=xyz(axis),
        start_mm=xyz(s["centers"][0]),
        end_mm=xyz(last["centers"][1]),
        ends=[a[0], b[0]],
        faces=sorted(ids),
    )


def recognize(body):
    facts = metrics(body)
    faces, adj, loops = index_faces(body)
    check(len(faces) <= 5000 and len(loops) <= 5000, "split complex parts for review")
    shapes = {k: profile(w) for k, w in loops.items()}
    spans = list(segments(faces, adj, loops, shapes))
    by_end = {e: s for s in spans for e in s["ends"]}
    consumed = set()
    features = []
    planes = []
    holds = []
    reach = body.BoundingBox().DiagonalLength + 1
    # A small bore starting on a recessed floor is never an independent through drill.
    interior = {k for s in spans if not s["external"] for k, i in s["ends"] if not i}
    for raw in spans:
        entries = [e for e in raw["ends"] if e[1] and e[0] not in interior]
        if raw["external"]:
            s, t = raw, None
        elif entries:
            s = orient(raw, entries[0])
            t = stepped(s, by_end, faces)
            if s["ends"][1][0] in interior and s["ends"][1][1]:
                continue
            if t and t["ends"][1][1] and t["ends"][1][0] in interior:
                continue
        else:
            continue
        f = feature(s, t, body, faces, loops, reach)
        if f:
            consumed.update(s["ends"])
            if t:
                consumed.update(t["ends"])
            features.append(dict(id=f"G{len(features) + 1:04d}", **f))
    covered = {k for f in features for k in f["faces"]}
    for k, face in faces.items():
        if face.geomType() == "PLANE":
            planes.append(
                dict(
                    id=k,
                    kind="plane",
                    area_mm2=face.Area(),
                    center_mm=xyz(face.Center()),
                    normal=xyz(face.normalAt()),
                    inner_loops=len(face.innerWires()),
                    outline=shapes[(k, 0)],
                    faces=[k],
                )
            )
            if shapes[(k, 0)] is None and k not in covered:
                holds.append(dict(face=k, reason="Review nonstandard planar boundary"))
            for i in range(1, 1 + len(face.innerWires())):
                if (k, i) not in consumed:
                    holds.append(dict(face=k, reason="Unresolved inner loop", loop=i))
        elif k not in covered:
            holds.append(
                dict(
                    face=k, reason="Unresolved " + face.geomType().lower() + " surface"
                )
            )
    return facts, features, planes, holds, faces


def import_body(path):
    check(path.suffix.lower() in {".stp", ".step"}, "STEP part required")
    imported = cq.importers.importStep(str(path)).vals()
    check(len(imported) == 1, "supply one STEP part")
    root = imported[0]
    solids = root.Solids()
    check(len(solids) == 1, "supply one STEP solid")
    body = solids[0]
    check(
        body.isValid()
        and body.Volume() > 0
        and len(body.Shells()) == 1
        and BRep_Tool.IsClosed_s(body.Shells()[0].wrapped),
        "invalid solid or enclosed void",
    )
    check(
        all(
            set(getattr(root, m)()) == set(getattr(body, m)())
            for m in ("Faces", "Edges", "Vertices")
        ),
        "extra geometry outside solid",
    )
    return body
