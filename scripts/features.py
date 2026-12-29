"""Additional CadQuery solids with explicit dimensions and manufacturing orientation."""

import math
from fractions import Fraction
from caseio import check, fields, scalar
from dfx_common import nn

SPEC = {
    "slot": "length_mm width_mm depth_mm",
    "keyway": "length_mm width_mm depth_mm",
    "counterbore": "diameter_mm recess_mm depth_mm recess_depth_mm",
    "countersink": "diameter_mm recess_mm depth_mm included_deg",
    "groove": "inner_mm outer_mm width_mm",
    "boss": "diameter_mm bore_mm height_mm",
    "rib": "length_mm height_mm thickness_mm",
    "thread": "root_mm major_mm pitch_mm turns flank_deg crest_mm",
}


def dimensions(f):
    op = f["shape"]
    fields(f, "shape " + SPEC[op], "action at_mm rotate_deg")
    return [scalar(f[k], 0) for k in SPEC[op].split()]


def solid(f):
    import cadquery as cq

    op = f["shape"]
    dims = dimensions(f)
    if op in ("slot", "keyway"):
        L, w, d = dims
        check(L > w, "slot length must exceed diameter")
        if op == "slot":
            return cq.Workplane("XY").slot2D(L, w).extrude(d).val()
        # A square open end at x=0 and a semicircular end at x=L.
        return (
            cq.Workplane("XY")
            .moveTo(0, -w / 2)
            .lineTo(L - w / 2, -w / 2)
            .threePointArc((L, 0), (L - w / 2, w / 2))
            .lineTo(0, w / 2)
            .close()
            .extrude(d)
            .val()
        )
    if op in ("counterbore", "countersink"):
        d, D, L, x = dims
        check(D > d, "recess must exceed the bore")
        if op == "countersink":
            check(x < 180, "included angle must be below 180 degrees")
            x = (D - d) / (2 * math.tan(math.radians(x / 2)))
        check(0 < x < L, "recess must leave straight bore length")
        # Revolve a single profile to avoid internal coincident faces.
        path = [(0, 0), (D / 2, 0)]
        if op == "counterbore":
            path.append((D / 2, x))
        return (
            cq.Workplane("XZ")
            .polyline(path + [(d / 2, x), (d / 2, L), (0, L)])
            .close()
            .revolve(360, (0, 0), (0, 1))
            .val()
        )
    if op in ("groove", "boss"):
        a, b, d = dims
        inner, outer = (a, b) if op == "groove" else (b, a)
        check(outer > inner, "invalid annular dimensions")
        return cq.Workplane("XY").circle(outer / 2).circle(inner / 2).extrude(d).val()
    if op == "rib":
        L, h, t = dims
        return cq.Workplane("XZ").polyline([(0, 0), (L, 0), (0, h)]).close().extrude(-t).val()
    root, major, pitch, turns, angle, crest = dims
    check(
        root < major and 0 < angle < 180 and turns <= 100, "invalid thread diameter, flank or turns"
    )
    half = crest / 2 + (major - root) / 2 * math.tan(math.radians(angle / 2))
    check(2 * half < pitch, "overlapping thread profile")
    helix = cq.Wire.makeHelix(pitch, turns * pitch, root / 2)
    return (
        cq.Workplane("XZ")
        .polyline(
            [(root / 2, -half), (major / 2, -crest / 2), (major / 2, crest / 2), (root / 2, half)]
        )
        .close()
        .sweep(helix, isFrenet=True)
        .val()
    )


def tooling(f, rule):
    """Check a straight-in cylindrical cutter against the declared feature envelope."""
    fields(rule, "tool_mm usable_mm stock_allowance_mm")
    d = scalar(rule["tool_mm"], 0)
    reach = scalar(rule["usable_mm"], 0)
    allowance = nn(rule["stock_allowance_mm"])
    op = f["shape"]
    check(op in ("slot", "keyway", "counterbore"), "unsupported cutter check")
    check(f.get("action") == "cut", "machining rule needs a cut")
    width = f["width_mm"] if op != "counterbore" else f["diameter_mm"]
    w, a, d, r, h = [Fraction(str(scalar(x))) for x in (width, allowance, d, reach, f["depth_mm"])]
    diameter_margin = float(w - 2 * a - d)
    reach_margin = float(r - h)
    return dict(
        width_margin_mm=diameter_margin,
        reach_margin_mm=reach_margin,
        passed=min(diameter_margin, reach_margin) >= 0,
    )


def plan(model):
    from caseio import count
    from dfx_common import rows, unique, txt

    records = []
    for part in model["definitions"]:
        if "tooling" not in part:
            continue
        seen = set()
        for rule in rows(part["tooling"]):
            fields(rule, "id basis feature tool_mm usable_mm stock_allowance_mm")
            key = unique(rule["id"], seen)
            idx = count(rule["feature"], 1, len(part["features"]))
            feature = part["features"][idx - 1]
            cutter = {k: rule[k] for k in ("tool_mm", "usable_mm", "stock_allowance_mm")}
            record = tooling(feature, cutter)
            records.append(
                dict(
                    part=part["id"],
                    id=key,
                    basis=txt(rule["basis"]),
                    feature=idx,
                    kind=feature["shape"],
                    **cutter,
                    **record,
                )
            )
    return records
