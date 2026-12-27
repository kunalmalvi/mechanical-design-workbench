"""Read an uncompensated DXF back as exact planar curves and compare its extrusion with STEP."""

import math
from itertools import combinations
import numpy as np
import cadquery as cq
import ezdxf
from scipy.spatial import cKDTree
from cad import inspect_step, metrics, verify
from caseio import check, fields, run, scalar, sha
from dfx_common import output, txt

EPS = 1e-7


class Unsupported(ValueError):
    """Files outside the supported geometric contract cannot establish a pass."""


def point(p):
    x, y, z = map(float, p)
    check(
        all(math.isfinite(t) for t in (x, y, z)) and abs(z) <= EPS, "need finite XY geometry at Z=0"
    )
    return (x, y, 0.0)


def edges(e):
    kind = e.dxftype()
    check(
        abs(e.dxf.get("thickness", 0)) <= EPS if e.dxf.is_supported("thickness") else True,
        "DXF thickness is not stock thickness",
    )
    if e.dxf.is_supported("extrusion") and not np.allclose(
        e.dxf.extrusion, (0, 0, 1), rtol=0, atol=1e-10
    ):
        raise Unsupported("use +Z entity normals")
    if kind == "LINE":
        a, b = point(e.dxf.start), point(e.dxf.end)
        check(math.dist(a, b) > EPS, "zero length edge")
        yield cq.Edge.makeLine(a, b)
    elif kind in ("CIRCLE", "ARC"):
        center = point(e.dxf.center)
        r = scalar(e.dxf.radius, EPS)
        if kind == "CIRCLE":
            yield cq.Edge.makeCircle(r, center)
        else:
            a, b = map(scalar, (e.dxf.start_angle, e.dxf.end_angle))
            check((b - a) % 360 > 1e-9, "zero or full arc, use a CIRCLE for a full turn")
            yield cq.Edge.makeCircle(r, center, (0, 0, 1), a, a + (b - a) % 360)
    elif kind == "LWPOLYLINE":
        check(not e.has_width and abs(e.dxf.elevation) <= EPS, "require zero-width XY polyline")
        pts = e.get_points("xyb")
        check(len(pts) >= 2, "empty polyline")
        for i in range(len(pts) - int(not e.closed)):
            check(
                math.dist(pts[i][:2], pts[(i + 1) % len(pts)][:2]) > EPS,
                "duplicate polyline vertex",
            )
            scalar(float(pts[i][2]))
        pieces = list(e.virtual_entities())
        check(len(pieces) == len(pts) - int(not e.closed), "incomplete polyline conversion")
        for p in pieces:
            yield from edges(p)
    else:
        raise Unsupported("unsupported DXF entity " + kind)


def loops(path, layer):
    doc = ezdxf.readfile(path)
    check(doc.units == 4, "explicit millimetre DXF units required")
    audit = doc.audit()
    check(not audit.has_errors and not audit.has_fixes, "DXF needed corrections")
    check(doc.layers.has_entry(layer), "missing cut layer")
    selected = doc.layers.get(layer)
    check(not selected.is_off() and not selected.is_frozen(), "inactive cut layer")
    closed = []
    pieces = []
    for entity in doc.modelspace():
        if entity.dxf.layer != layer:
            raise Unsupported("isolate the declared cut layer before review")
        check(not entity.dxf.get("invisible", 0), "hidden cut entity")
        for edge in edges(entity):
            check(edge.isValid() and edge.Length() > EPS, "invalid edge")
            if edge.IsClosed():
                closed.append([edge])
            else:
                pieces.append(edge)
    if pieces:
        pts = [p.toTuple() for e in pieces for p in (e.startPoint(), e.endPoint())]
        neighbors = cKDTree(pts).query_ball_point(pts, EPS)
        check(all(len(v) == 2 for v in neighbors), "open, duplicated or branching cut profile")
        unseen = set(range(len(pieces)))
        while unseen:
            start = 2 * min(unseen)
            cursor = start
            chain = []
            while True:
                i = cursor // 2
                check(i in unseen, "retraced chain")
                unseen.remove(i)
                chain.append(pieces[i])
                end = cursor ^ 1
                cursor = next(n for n in neighbors[end] if n != end)
                if cursor == start:
                    break
            closed.append(chain)
    check(closed, "no contours")
    profiles = []
    for group in closed:
        w = cq.Wire.assembleEdges(group)
        check(w.IsClosed() and w.isValid() and len(w.Edges()) == len(group), "broken or lost edge")
        f = cq.Face.makeFromWires(w)
        check(f.isValid() and f.Area() > EPS**2, "self-crossing or degenerate contour")
        profiles.append((f.Area(), w))
    profiles.sort(key=lambda t: -t[0])
    return profiles


def inspect(path, layer, thickness, step=None):
    profiles = loops(path, layer)
    outer = profiles[0][1]
    inners = [w for _, w in profiles[1:]]
    rows = []
    gaps = []
    for i, (area, w) in enumerate(profiles):
        ed = w.Edges()
        circle = len(ed) == 1 and ed[0].geomType() == "CIRCLE"
        rows.append(
            dict(
                contour=i + 1,
                role="outer" if i == 0 else "inner",
                length_mm=w.Length(),
                area_mm2=area,
                edges=len(ed),
                diameter_mm=2 * ed[0].radius() if circle else None,
                center_x_mm=ed[0].arcCenter().x if circle else None,
                center_y_mm=ed[0].arcCenter().y if circle else None,
            )
        )
    for (i, (_, a)), (j, (_, b)) in combinations(enumerate(profiles), 2):
        d = scalar(a.distance(b))
        check(d > EPS, "touching, duplicate or crossing contours")
        gaps.append(dict(a=i + 1, b=j + 1, clearance_mm=d))
    face = cq.Face.makeFromWires(outer, inners)
    area = profiles[0][0] - sum(v for v, _ in profiles[1:])
    check(
        face.isValid() and area > 0 and math.isclose(face.Area(), area, rel_tol=1e-8, abs_tol=1e-7),
        "need one outer boundary with non-nested internal cutouts",
    )
    solid = cq.Solid.extrudeLinear(outer, inners, (0, 0, thickness))
    check(
        solid.isValid()
        and math.isclose(solid.Volume(), area * thickness, rel_tol=1e-8, abs_tol=1e-7),
        "profile extrusion inconsistent",
    )
    if step is not None:
        body = inspect_step(step)
        check(len(body) == 1, "one STEP part per profile")
        z = metrics(body[0])["bounds_mm"][0][2]
        placed = solid.translate((0, 0, z))
        try:
            verify(step, {"cut": placed})
        except ValueError as mismatch:
            # Diagnostic only. No registration, healing or second opportunity to pass.
            bounds = {}
            for name, a, b in [
                ("DXF excess stock", placed, body[0]),
                ("DXF missing stock", body[0], placed),
            ]:
                try:
                    delta = a.cut(b)
                    if delta.isValid():
                        bounds[name] = [
                            [[round(x, 6) for x in row] for row in metrics(piece)["bounds_mm"]]
                            for piece in delta.Solids()[:8]
                        ]
                except Exception:
                    bounds[name] = "unavailable"
            raise ValueError(
                f"{mismatch}. Difference regions XYZ bounds in mm (first 8 per side) {bounds}"
            ) from mismatch
    return dict(
        contours=rows,
        gaps=gaps,
        net_area_mm2=area,
        cut_length_mm=sum(r["length_mm"] for r in rows),
        pierce_count=len(rows),
        step_match=True if step is not None else None,
        dxf_sha256=sha(path),
        step_sha256=sha(step) if step is not None else None,
    )


def solve(c, out, base):
    """Check separate through-cut loops, minimum inter-contour spacing and optional STEP equivalence."""
    fields(c, "file layer thickness_mm min_gap_mm basis", "step min_web_mm")
    basis = txt(c["basis"])
    gap = scalar(c["min_gap_mm"], 0)
    web = scalar(c.get("min_web_mm", gap), 0)
    src = base / c["file"]
    check(src.suffix.lower() == ".dxf", "require DXF")
    try:
        result = inspect(
            src,
            txt(c["layer"]),
            scalar(c["thickness_mm"], 0),
            base / c["step"] if "step" in c else None,
        )
    except Unsupported as exc:
        return dict(status="NOT_CHECKED", reason=str(exc), verification_failures=1)
    output(out, "contours.csv", result["contours"])
    for row in result["gaps"]:
        row["required_mm"] = gap if row["a"] == 1 else web
    if result["gaps"]:
        output(out, "gaps.csv", result["gaps"])
    violations = [r for r in result["gaps"] if r["clearance_mm"] < r["required_mm"]]
    return dict(
        result,
        basis=basis,
        min_gap_mm=gap,
        min_web_mm=web,
        violations=violations,
        verification_failures=len(violations),
        status="REVIEW_REQUIRED" if violations else "CHECKED",
        scope="One uncompensated flat part. Inter-contour distances only. No within-contour neck, kerf, lead-in, cut sequence or process qualification.",
    )


if __name__ == "__main__":
    run(solve)
