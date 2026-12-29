"""Build or inspect a rectangular plate and prove its exported features against design intent."""

from itertools import combinations
import math, re
import numpy as np
from scipy.optimize import linear_sum_assignment
from caseio import check, fields, scalar, run, sha
from dfx_common import rows, unique, txt, output


def describe(c):
    fields(c, "drawing title revision material size_mm holes process", "step")
    for k in ("drawing", "title", "revision", "material"):
        s = txt(c[k])
        check(s.isascii() and s.isprintable(), "use printable ASCII drawing fields")
    L, W, T = [scalar(a, 0) for a in c["size_mm"]]
    ids = set()
    spec = []
    for h in rows(c["holes"]):
        fields(h, "id x_mm y_mm diameter_mm", "depth_mm counterbore")
        name = unique(h["id"], ids)
        check(
            re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,5}", name), "short alphabetic hole ID required"
        )
        x, y, d = [scalar(h[k], 0) for k in ("x_mm", "y_mm", "diameter_mm")]
        depth = scalar(h["depth_mm"], 0, T) if "depth_mm" in h else T
        D, z = d, 0.0
        if "counterbore" in h:
            b = h["counterbore"]
            fields(b, "diameter_mm depth_mm")
            D = scalar(b["diameter_mm"], d)
            z = scalar(b["depth_mm"], 0, depth)
        check(min(x, L - x, y, W - y) > D / 2, f"{name} breaks through stock edge")
        spec.append(
            dict(
                id=name,
                x_mm=x,
                y_mm=y,
                diameter_mm=d,
                depth_mm=depth,
                through=depth == T,
                counterbore_mm=D if z else None,
                counterbore_depth_mm=z if z else None,
            )
        )
    for a, b in combinations(spec, 2):
        check(spacing(a, b) > 1e-6, "intersecting or tangent hole features")
    return L, W, T, spec


def radius(h):
    return (h["counterbore_mm"] or h["diameter_mm"]) / 2


def spacing(a, b):
    return math.hypot(a["x_mm"] - b["x_mm"], a["y_mm"] - b["y_mm"]) - radius(a) - radius(b)


def build(L, W, T, spec):
    import cadquery as cq
    stock = cq.Solid.makeBox(L, W, T)
    cutters = []
    removed = 0.0
    for h in spec:
        x, y = h["x_mm"], h["y_mm"]
        for d, z in [
            (h["diameter_mm"], h["depth_mm"]),
            (h["counterbore_mm"], h["counterbore_depth_mm"]),
        ]:
            if not d:
                continue
            cutters.append(
                cq.Solid.makeCylinder(d / 2, z + 2, (x, y, T - z - (1 if z == T else 0)))
            )
        removed += (
            math.pi
            / 4
            * (
                h["diameter_mm"] ** 2 * h["depth_mm"]
                + ((2 * radius(h)) ** 2 - h["diameter_mm"] ** 2) * (h["counterbore_depth_mm"] or 0)
            )
        )
    part = stock.cut(*cutters).clean()
    check(
        part.isValid()
        and len(part.Solids()) == 1
        and math.isclose(part.Volume(), L * W * T - removed, rel_tol=1e-9, abs_tol=1e-6),
        "stock volume check failed",
    )
    return part.Solids()[0]


def measure(body, spec):
    from cad import metrics
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    lo, hi = np.array(metrics(body)["bounds_mm"])
    check(np.max(np.abs(lo)) <= 1e-5, "use the lower left bottom datum at zero")
    L, W, T = hi - lo
    cylinders = []
    for f in body.Faces():
        if f.geomType() == "PLANE":
            continue
        check(f.geomType() == "CYLINDER", "unsupported non-planar surface")
        surf = BRepAdaptor_Surface(f.wrapped)
        cyl = surf.Cylinder()
        check(abs(cyl.Axis().Direction().Z()) > 1 - 1e-10, "non-axial hole")
        x, y, _ = cyl.Location().Coord()
        box = f.BoundingBox()
        check(
            math.isclose(f.Area(), math.tau * cyl.Radius() * box.zlen, rel_tol=1e-7, abs_tol=1e-7),
            "split or partial cylindrical face, cannot assign one hole",
        )
        cylinders.append([x, y, 2 * cyl.Radius(), box.zmin, box.zmax])
    targets = []
    roles = []
    for h in spec:
        x, y = h["x_mm"], h["y_mm"]
        level = T - (h["counterbore_depth_mm"] or 0)
        targets.append([x, y, h["diameter_mm"], T - h["depth_mm"], level])
        roles.append((h["id"], "main"))
        if h["counterbore_mm"]:
            targets.append([x, y, h["counterbore_mm"], level, T])
            roles.append((h["id"], "counter"))
    check(cylinders, "missing all expected cylindrical faces")
    delta = np.max(
        np.abs(np.asarray(targets)[:, None, :] - np.asarray(cylinders)[None, :, :]), axis=2
    )
    choices = delta <= 1e-5
    if not (np.all(choices.sum(1) == 1) and np.all(choices.sum(0) == 1)):
        missing = [
            (roles[j], list(map(float, targets[j]))) for j in np.flatnonzero(choices.sum(1) != 1)
        ]
        extra = [cylinders[j] for j in np.flatnonzero(choices.sum(0) != 1)]
        raise ValueError(
            f"missing or ambiguous hole dimensions [X, Y, diameter, Zmin, Zmax] mm. "
            f"Expected {missing[:12]}, unmatched STEP {extra[:12]}"
        )
    i, j = linear_sum_assignment(delta)
    found = {roles[a]: cylinders[b] for a, b in zip(i, j)}
    measured = []
    for h in spec:
        key = h["id"]
        x, y, d, z, _ = found[key, "main"]
        b = found.get((key, "counter"))
        measured.append(
            dict(
                id=key,
                x_mm=x,
                y_mm=y,
                diameter_mm=d,
                depth_mm=T - z,
                through=abs(z) <= 1e-7,
                counterbore_mm=b[2] if b else None,
                counterbore_depth_mm=T - b[3] if b else None,
            )
        )
        check(measured[-1]["through"] == h["through"], "through versus blind mismatch")
    return [float(L), float(W), float(T)], measured


def screen(process, size, holes):
    L, W, T = size
    common = "kind basis min_edge_mm min_web_mm min_bore_mm"
    cnc = process.get("kind") == "cnc"
    check(cnc or process.get("kind") == "sheet", "choose cnc or sheet")
    fields(process, common + (" max_depth_ratio min_floor_mm" if cnc else " stock_mm"))
    txt(process["basis"])
    log = []

    def compare(feature, rule, value, limit, op=">="):
        v = scalar(float(value))
        l = scalar(limit, 0)
        ok = {">=": v >= l, "<=": v <= l, "==": abs(v - l) <= 1e-6}[op]
        log.append(dict(feature=feature, rule=rule, measured=v, operator=op, limit=l, passed=ok))

    for k, v in process.items():
        if k not in ("kind", "basis"):
            scalar(v, 0)
    if not cnc:
        check(
            all(h["through"] and not h["counterbore_mm"] for h in holes),
            "blind and stepped holes require secondary operations, no flat cut export",
        )
        compare("stock", "thickness_mm", T, process["stock_mm"], "==")
    for h in holes:
        k = h["id"]
        x, y = h["x_mm"], h["y_mm"]
        compare(k, "edge_mm", min(x, L - x, y, W - y) - radius(h), process["min_edge_mm"])
        compare(k, "diameter_mm", h["diameter_mm"], process["min_bore_mm"])
        if cnc:
            compare(
                k,
                "depth_to_diameter",
                h["depth_mm"] / h["diameter_mm"],
                process["max_depth_ratio"],
                "<=",
            )
            if not h["through"]:
                compare(k, "floor_mm", T - h["depth_mm"], process["min_floor_mm"])
            if h["counterbore_mm"]:
                compare(k, "shoulder_mm", T - h["counterbore_depth_mm"], process["min_floor_mm"])
                compare(
                    k,
                    "counterbore_ratio",
                    h["counterbore_depth_mm"] / h["counterbore_mm"],
                    process["max_depth_ratio"],
                    "<=",
                )
    for a, b in combinations(holes, 2):
        compare(a["id"] + "/" + b["id"], "web_mm", spacing(a, b), process["min_web_mm"])
    return log


def solve(c, out, base):
    """Use lower-left bottom origin, stock axes +XYZ and top-entry bores. Omit step to generate."""
    from cad import verify, inspect_step
    from cutcheck import inspect
    L, W, T, spec = describe(c)
    expected = build(L, W, T, spec)
    src = base / c["step"] if "step" in c else out / "plate.step"
    if "step" not in c:
        check(expected.exportStep(str(src)) is not None and src.exists(), "STEP export failed")
    body = inspect_step(src)
    check(len(body) == 1, "one rectangular plate expected")
    size, holes = measure(body[0], spec)
    check(np.allclose(size, [L, W, T], rtol=0, atol=1e-5), "stock size mismatch")
    verify(src, {"plate": expected})
    process = c["process"]
    log = screen(process, size, holes)
    output(out, "holes.csv", holes)
    output(out, "rules.csv", log)
    failures = [r for r in log if not r["passed"]]
    profile = None
    if not failures and process["kind"] == "sheet":
        import ezdxf

        p = out / "profile.dxf"
        doc = ezdxf.new("R2010", units=4)
        doc.layers.add("CUT", color=7)
        ms = doc.modelspace()
        length, width, t = size
        ms.add_lwpolyline(
            [(0, 0), (length, 0), (length, width), (0, width)],
            close=True,
            dxfattribs={"layer": "CUT"},
        )
        for h in holes:
            ms.add_circle((h["x_mm"], h["y_mm"]), h["diameter_mm"] / 2, dxfattribs={"layer": "CUT"})
        doc.saveas(p)
        profile = inspect(p, "CUT", t, src)
        check(len(profile["contours"]) == 1 + len(holes), "cut profile count mismatch")
    from holechart import render

    sheets = render(out / "detail.pdf", body[0], size, holes, c, len(failures), sha(src))
    return dict(
        source_sha256=sha(src),
        mode="inspect" if "step" in c else "generate",
        size_mm=size,
        volume_mm3=body[0].Volume(),
        hole_count=len(holes),
        holes=holes,
        profile=profile,
        rules_checked=len(log),
        violations=failures,
        verification_failures=len(failures),
        sheets=sheets,
        status="REVIEW_REQUIRED" if failures else "CHECKED",
        scope="Nominal rectangular stock and axial flat-bottom geometry only. No allowance, drill point, tool access, tolerance or release approval.",
    )


if __name__ == "__main__":
    run(solve)
