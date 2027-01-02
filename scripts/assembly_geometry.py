"""Read located STEP occurrences and measure finite mating surfaces in millimetres."""

from itertools import combinations
from math import fsum

import cadquery as cq
from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDF import TDF_Label, TDF_LabelSequence
from OCP.TDocStd import TDocStd_Document
from OCP.TopoDS import TopoDS_Iterator
from OCP.XCAFDoc import XCAFDoc_DocumentTool

from caseio import check, scalar
from interfaces import PARALLEL_SINE
from step_features import annotate, proposals
from step_geometry import EPS, near, recognize


def label_name(label):
    attr = TDataStd_Name()
    key = TDataStd_Name.GetID_s()
    if label.IsAttribute(key) and label.FindAttribute(key, attr):
        return str(attr.Get().ToExtString())
    return ""


def children(shape):
    # TopoDS_Iterator keeps coincident occurrences and accumulates parent locations.
    it = TopoDS_Iterator(shape.wrapped)
    while it.More():
        yield cq.Shape.cast(it.Value())
        it.Next()


def occurrences(path):
    """Read product labels alongside the located topology. Never key parts by name."""
    check(path.suffix.lower() in {".step", ".stp"}, "STEP assembly required")
    reader = STEPCAFControl_Reader()
    reader.SetNameMode(True)
    doc = TDocStd_Document(TCollection_ExtendedString("XmXCAF"))
    check(reader.ReadFile(str(path)) == IFSelect_RetDone, "cannot read STEP assembly")
    model = reader.Reader().StepModel()
    check(
        not any(
            model.Value(i).DynamicType().Name() == "StepBasic_DocumentFile"
            for i in range(1, model.NbEntities() + 1)
        ),
        "use a self-contained STEP assembly without linked documents",
    )
    check(reader.Transfer(doc), "incomplete STEP transfer")
    tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    roots = TDF_LabelSequence()
    tool.GetFreeShapes(roots)
    found = []

    def visit(body, label, index, names):
        check(len(index) <= 32, "split deeply nested assemblies")
        sublabels = TDF_LabelSequence()
        name = ""
        if label is not None:
            definition = label
            if tool.IsReference_s(label):
                definition = TDF_Label()
                check(tool.GetReferredShape_s(label, definition), "unresolved reference")
            name = label_name(label)
            if not name or name.isdecimal():
                name = label_name(definition) or name
            if tool.IsAssembly_s(definition):
                tool.GetComponents_s(definition, sublabels)
                # Verify label order on the definition before indexing its placed children.
                original = cq.Shape.cast(tool.GetShape_s(definition))
                raw = list(children(original))
                check(
                    len(raw) == sublabels.Length()
                    and all(
                        child.wrapped.IsSame(tool.GetShape_s(sub))
                        for child, sub in zip(raw, sublabels, strict=True)
                    ),
                    "cannot reconcile assembly labels",
                )
        names = names + [name or f"Item {index[-1]}"]
        if body.ShapeType() in {"Compound", "CompSolid"}:
            items = list(children(body))
            check(
                items and sublabels.Length() in (0, len(items)), "unresolved product structure"
            )
            for j, item in enumerate(items, 1):
                child = sublabels.Value(j) if sublabels.Length() else None
                visit(item, child, index + [j], names)
            return
        check(
            body.ShapeType() == "Solid" and not sublabels.Length(), "non-solid geometry in STEP"
        )
        check(len(found) < 64, "split assemblies above 64 occurrences")
        check(
            body.isValid()
            and body.Volume() > 0
            and len(body.Shells()) == 1
            and BRep_Tool.IsClosed_s(body.Shells()[0].wrapped),
            "invalid solid or sealed void",
        )
        found.append((dict(id=f"P{len(found) + 1:03d}", path=index, names=names), body))

    for i, root in enumerate(roots, 1):
        visit(cq.Shape.cast(tool.GetShape_s(root)), root, [i], [])
    check(len(found) >= 2, "supply at least two solids, or use step_features.py for one")
    check(sum(len(b.Faces()) for _, b in found) <= 4000, "split assemblies above 4000 faces")
    return found


def lands(part, features, faces):
    """Extract unrounded axial intervals, retaining split walls and counterbore steps."""
    for f in features:
        if f["profile"] != "circle":
            continue
        for field in ("diameter_mm", "recess_mm"):
            if field not in f:
                continue
            walls = []
            for key in f["faces"]:
                if faces[key].geomType() == "CYLINDER":
                    c = BRepAdaptor_Surface(faces[key].wrapped).Cylinder()
                    if near(c.Radius() * 2, f[field]):
                        walls.append(key)
            check(walls, "missing cylindrical wall")
            cylinder = BRepAdaptor_Surface(faces[walls[0]].wrapped).Cylinder()
            base = cq.Vector(cylinder.Location())
            axis = cq.Vector(cylinder.Axis().Direction())
            if axis.dot(cq.Vector(f["axis"])) < 0:
                axis = axis * -1
            zs = [(v.Center() - base).dot(axis) for k in walls for v in faces[k].Vertices()]
            length = max(zs) - min(zs)
            expected = (
                f["recess_depth_mm"]
                if field == "recess_mm"
                else f["span_mm"] - f.get("recess_depth_mm", 0)
            )
            check(near(length, expected), "cylinder interval disagrees with measured feature")
            yield dict(
                part=part,
                feature=part + "." + f["id"],
                faces=[part + "." + k for k in walls],
                start=base + axis * min(zs),
                u=axis,
                length=length,
                diameter=cylinder.Radius() * 2,
                outside=f["kind"] == "outside_cylinder",
            )


def cylindrical(shaft, bore, search):
    d, D = shaft["diameter"], bore["diameter"]
    u, v = shaft["u"], bore["u"]
    sine = u.cross(v).Length
    if abs(D - d) / 2 > search + 1e-9 or sine > PARALLEL_SINE:
        return
    p, q = shaft["start"], bore["start"]
    length = shaft["length"]
    left, right = sorted((x - p).dot(u) for x in (q, q + v * bore["length"]))
    overlap = min(length, right) - max(0, left)
    offset = max((x - q).cross(v).Length for x in (p, p + u * length))
    if overlap <= EPS or offset > search + 1e-9:
        return
    return dict(
        kind="fit",
        a=shaft["part"],
        b=bore["part"],
        features=[shaft["feature"], bore["feature"]],
        faces=shaft["faces"] + bore["faces"],
        axis=u.toTuple(),
        origin_mm=p.toTuple(),
        shaft_mm=d,
        bore_mm=D,
        axis_sine=sine,
        axis_offset_mm=offset,
        shaft_length_mm=length,
        bore_start_mm=left,
        bore_end_mm=right,
        overlap_mm=overlap,
        diametral_mm=D - d,
        radial_gap_mm=(D - d) / 2 - offset,
    )


def common(a, b):
    shape = a.intersect(b)
    check(not shape.isNull() and shape.isValid(), "invalid Boolean intersection")
    return shape


def volume(shape):
    return fsum(scalar(s.Volume(), 0) for s in shape.Solids())


def planar(a, fa, b, fb, search, bodies):
    """Project only opposed faces. Their common trimmed footprint excludes holes."""
    n, m = fa.normalAt(), fb.normalAt()
    if n.dot(m) >= 0 or n.cross(m).Length > PARALLEL_SINE:
        return
    gap = (fb.Center() - fa.Center()).dot(n)
    if gap < -1e-7 or gap > search + 1e-9:
        return
    footprint = common(fa, fb.translate(-gap * n))
    area = fsum(scalar(f.Area(), 0) for f in footprint.Faces())
    if area <= EPS:
        return
    blockers = set()
    if gap > EPS:
        for patch in footprint.Faces():
            probe = cq.Solid.extrudeLinear(patch.outerWire(), patch.innerWires(), n * gap)
            check(probe.isValid() and probe.Volume() > 0, "invalid gap probe")
            for name, body in bodies.items():
                if volume(common(body, probe)) > 0:
                    blockers.add(name)
    return dict(
        kind="plane_gap",
        a=a.split(".")[0],
        b=b.split(".")[0],
        faces=[a, b],
        normal=n.toTuple(),
        gap_mm=max(0, gap),
        projected_area_mm2=area,
        blocked_by=sorted(blockers),
    )


def inspect(path, search):
    parts, bodies, faces, curves, planes = [], {}, {}, {}, {}
    unresolved = []
    for entry, body in occurrences(path):
        k = entry["id"]
        facts, fs, ps, holds, local = recognize(body)
        annotate(fs, ps)
        parts.append(
            dict(
                **entry,
                **facts,
                features=fs,
                planes=ps,
                operations=proposals(fs, ps),
                unresolved=holds,
            )
        )
        bodies[k] = body
        faces.update({k + "." + name: f for name, f in local.items()})
        curves[k] = list(lands(k, fs, local))
        planes[k] = [k + "." + p["id"] for p in ps]
        unresolved.extend(dict(h, face=k + "." + h["face"]) for h in holds)
    pairs, mates = [], []
    comparisons = 0
    boxes = {k: b.BoundingBox() for k, b in bodies.items()}
    for a, b in combinations(bodies, 2):
        A, B = bodies[a], bodies[b]
        distance = scalar(A.distance(B))
        check(distance >= 0, "invalid pair distance")
        # Nested solids may have separated boundary faces. Use bounding boxes for the
        # Boolean broad phase independently of the measured surface distance.
        x, y = boxes[a], boxes[b]
        possible = all(
            getattr(x, v + "min") <= getattr(y, v + "max")
            and getattr(y, v + "min") <= getattr(x, v + "max")
            for v in "xyz"
        )
        interference = volume(common(A, B)) if possible else 0.0
        row = dict(
            id=f"L{len(pairs) + 1:04d}",
            a=a,
            b=b,
            distance_mm=distance,
            interference_mm3=interference,
            interferes=interference > 0,
            interfaces=[],
        )
        pairs.append(row)

        def add(candidate):
            if candidate:
                check(len(mates) < 5000, "split assemblies above 5000 interface candidates")
                key = f"M{len(mates) + 1:04d}"
                mates.append(dict(id=key, pair=row["id"], **candidate))
                row["interfaces"].append(key)

        # Distance alone cannot classify a contact or distinguish a pin from its bore.
        if distance > search + EPS:
            continue
        comparisons += len(curves[a]) * len(curves[b]) + len(planes[a]) * len(planes[b])
        check(comparisons <= 100000, "reduce the surface comparison count")
        for x in curves[a]:
            for y in curves[b]:
                if x["outside"] != y["outside"]:
                    add(
                        cylindrical(x, y, search) if x["outside"] else cylindrical(y, x, search)
                    )
        for i in planes[a]:
            for j in planes[b]:
                add(planar(i, faces[i], j, faces[j], search, bodies))
    return parts, pairs, mates, unresolved, bodies, faces
