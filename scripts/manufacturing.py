"""Cylindrical fits at a fixed datum pose. Linear dimensions in mm, Ra in micrometres.

Only measure_access needs a CAD kernel. All decisions replay from recorded measurements.
"""

from fractions import Fraction
from itertools import product
from math import hypot
from sys import float_info
from caseio import check, fields, scalar
from dfx_common import nn, txt
from interfaces import MATCH_MM, ROUND_OFF_MM, PARALLEL_SINE, limits

TABLES = ("fit_limits", "fit_corners", "bore_access")


def band(v):
    check(
        isinstance(v, list) and len(v) == 2 and scalar(v[0]) <= scalar(v[1]),
        "need ordered lower and upper bounds",
    )
    return v


def scale(ppm, delta):
    """Combine decimal inputs before rounding. An impossible zero scale must stay zero."""
    factor = 1 + Fraction(str(scalar(ppm))) * Fraction(str(scalar(delta))) / 1_000_000
    check(0 < factor <= float_info.max, "nonphysical thermal scale")
    return scalar(float(factor), 0)


def controls(s, side, nominal):
    fields(
        s,
        "datum_frame process inspection deviation_mm condition position_diameter_mm form_radial_mm ppm_K delta_K ra_limit_um ra_process_max_um ra_uncertainty_um size_uncertainty_mm position_uncertainty_mm",
        "reading",
    )
    for key in ("datum_frame", "process", "inspection"):
        txt(s[key])
    lo, hi = band(s["deviation_mm"])
    sizes = [scalar(nominal + v, 0) for v in (lo, hi)]
    mmc = sizes[1 if side == "shaft" else 0]
    check(s["condition"] in ("MMC", "RFS"), "position requires MMC or RFS")
    zone = nn(s["position_diameter_mm"])
    us, up = nn(s["size_uncertainty_mm"]), nn(s["position_uncertainty_mm"])
    form = nn(s["form_radial_mm"])
    check(2 * form < sizes[0], "invalid radial form allowance")
    for delta in band(s["delta_K"]):
        scale(s["ppm_K"], delta)
    ra = scalar(s["ra_limit_um"], 0)
    guard = ra - nn(s["ra_uncertainty_um"])
    reserve = guard - nn(s["ra_process_max_um"])
    record = dict(
        side=side,
        process=s["process"],
        datum_frame=s["datum_frame"],
        inspection=s["inspection"],
        nominal_mm=nominal,
        size_uncertainty_mm=us,
        position_uncertainty_mm=up,
        ra_uncertainty_um=s["ra_uncertainty_um"],
        has_reading="reading" in s,
        lower_mm=sizes[0],
        upper_mm=sizes[1],
        mmc_mm=mmc,
        condition=s["condition"],
        position_diameter_mm=zone,
        boundary_mm=mmc + zone * (1 if side == "shaft" else -1),
        form_radial_mm=form,
        indicated_min_mm=sizes[0] + us,
        indicated_max_mm=sizes[1] - us,
        indicated_position_at_mmc_mm=zone - up,
        ra_limit_um=ra,
        ra_process_max_um=s["ra_process_max_um"],
        indicated_ra_max_um=guard,
        ra_margin_um=reserve,
    )
    margins = {
        side + "_size_window": hi - lo - 2 * us,
        side + "_position_window": zone - up,
        side + "_finish": reserve / 1000,
    }
    if "reading" in s:
        r = s["reading"]
        fields(r, "trace size_mm position_diameter_mm ra_um")
        size = scalar(r["size_mm"], 0)
        position = nn(r["position_diameter_mm"])
        texture = nn(r["ra_um"])
        # Credit only the departure guaranteed over the entire size uncertainty interval.
        departure = mmc - size - us if side == "shaft" else size - us - mmc
        bonus = max(0, departure) if s["condition"] == "MMC" else 0
        record.update(
            trace=txt(r["trace"]),
            reading_mm=size,
            measured_position_mm=position,
            measured_ra_um=texture,
            guaranteed_bonus_mm=bonus,
        )
        margins.update(
            {
                side + "_size_reading": min(size - us - sizes[0], sizes[1] - size - us),
                side + "_position_reading": zone + bonus - position - up,
                side + "_ra_reading": (guard - texture) / 1000,
            }
        )
    else:
        record["trace"] = "No reading supplied"
    return sizes, limits(record, margins), margins


def tool(t):
    fields(
        t,
        "direction bar_diameter_mm holder_diameter_mm usable_mm overtravel_mm setup_radial_mm setup_axial_mm min_gap_mm",
    )
    v = t["direction"]
    check(
        isinstance(v, list)
        and len(v) == 3
        and abs(hypot(*(scalar(x) for x in v)) - 1) < 1e-10,
        "cut direction must be a unit vector",
    )
    d = scalar(t["bar_diameter_mm"], 0)
    scalar(t["holder_diameter_mm"], 0)
    check(t["holder_diameter_mm"] >= d, "holder smaller than bar")
    scalar(t["usable_mm"], 0)
    for key in ("overtravel_mm", "setup_radial_mm", "setup_axial_mm"):
        nn(t[key])
    scalar(t["min_gap_mm"], ROUND_OFF_MM)
    return t


def measure_access(body, q, axis, depth, t):
    """Inspect the finished workpiece. Use the measured axis even for rotated parts."""
    import cadquery as cq
    import numpy as np

    tool(t)
    alignment = float(axis @ t["direction"])
    check(
        abs(abs(alignment) - 1) < 1e-10
        and np.linalg.norm(np.cross(axis, t["direction"])) < PARALLEL_SINE,
        "cut direction off bore axis",
    )
    entry, u = (q, axis) if alignment > 0 else (q + axis * depth, -axis)
    # The bounding box diagonal exceeds any projected distance from the bore mouth.
    start = body.BoundingBox().DiagonalLength + t["usable_mm"] + 1
    origin = tuple((entry - u * start).tolist())
    line = cq.Edge.makeLine(origin, tuple((entry + u * start).tolist()))
    end = depth + t["overtravel_mm"] + t["setup_axial_mm"] - t["usable_mm"]
    holder = cq.Solid.makeCylinder(
        t["holder_diameter_mm"] / 2, start + end, origin, tuple(u.tolist())
    )
    check(line.isValid() and holder.isValid(), "invalid tool sweep")
    # A positive separation excludes both contact and penetration. Require a through path.
    return dict(
        entry_mm=entry.tolist(),
        direction=u.tolist(),
        depth_mm=depth,
        throat_radius_mm=line.distance(body),
        holder_gap_mm=holder.distance(body),
    )


def access(t, f, size_min, form, depth, nominal):
    tool(t)
    fields(f, "entry_mm direction depth_mm throat_radius_mm holder_gap_mm")
    for k in ("entry_mm", "direction"):
        check(isinstance(f[k], list) and len(f[k]) == 3, "missing boring coordinates")
        for x in f[k]:
            scalar(x)
    check(
        hypot(*(x - y for x, y in zip(f["direction"], t["direction"], strict=True)))
        < PARALLEL_SINE,
        "wrong cutting direction",
    )
    check(abs(scalar(f["depth_mm"], 0) - depth) < MATCH_MM, "inconsistent bore depth")
    throat = nn(f["throat_radius_mm"])
    check(throat <= nominal / 2 + MATCH_MM, "impossible through radius")
    guard = t["min_gap_mm"] + t["setup_radial_mm"]
    # No credit for an intervening shoulder. A smaller throat fails the through test.
    bar = min(throat, size_min / 2) - form - t["bar_diameter_mm"] / 2
    holder = nn(f["holder_gap_mm"])
    reach = t["usable_mm"] - depth - t["overtravel_mm"] - t["setup_axial_mm"]
    margins = dict(
        through_path=throat - nominal / 2,
        bar_clearance=bar - guard,
        holder_clearance=holder - guard,
        tool_reach=reach,
    )
    row = {
        **dict(
            zip(("entry_x_mm", "entry_y_mm", "entry_z_mm"), f["entry_mm"], strict=True)
        ),
        **dict(zip(("dx", "dy", "dz"), t["direction"], strict=True)),
        "depth_mm": depth,
        "bar_diameter_mm": t["bar_diameter_mm"],
        "holder_diameter_mm": t["holder_diameter_mm"],
        "setup_radial_mm": t["setup_radial_mm"],
        "setup_axial_mm": t["setup_axial_mm"],
        "usable_mm": t["usable_mm"],
        "overtravel_mm": t["overtravel_mm"],
        "throat_radius_mm": throat,
        "required_gap_mm": guard,
        "bar_gap_mm": bar,
        "holder_gap_mm": holder,
        "reach_margin_mm": reach,
    }
    # Equality at the measured cylindrical wall is expected. Don't hide the useful reserve.
    if margins["through_path"] >= -ROUND_OFF_MM:
        del margins["through_path"]
    return limits(row, margins), margins


def registration(m, f):
    """Reconstruct the offset and signed engagement stations from both axis segments."""
    p, u = f["shaft_origin_mm"], f["shaft_direction"]
    cut = f["access"]
    q, v = cut["entry_mm"], cut["direction"]

    def along(x, origin, axis):
        return sum((a - b) * c for a, b, c in zip(x, origin, axis, strict=True))

    def lateral(x):
        t = along(x, q, v)
        return hypot(*(a - b - t * c for a, b, c in zip(x, q, v, strict=True)))

    length = f["shaft_length_mm"]
    depth = cut["depth_mm"]
    end = [a + length * b for a, b in zip(p, u, strict=True)]
    exit_point = [a + depth * b for a, b in zip(q, v, strict=True)]
    start, stop = sorted(along(x, p, u) for x in (q, exit_point))
    sine = hypot(
        u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]
    )
    if "bore_axis_mm" in m:
        selector = m["bore_axis_mm"]
        check(
            lateral(selector) <= MATCH_MM
            and -MATCH_MM <= along(selector, q, v) <= depth + MATCH_MM,
            "bore selector disagrees with entry",
        )
    check(
        abs(sine - f["axis_sine"]) <= 1e-10
        and max(
            abs(start - f["bore_start_mm"]),
            abs(stop - f["bore_end_mm"]),
            abs(max(lateral(p), lateral(end)) - f["axis_offset_mm"]),
        )
        <= ROUND_OFF_MM,
        "inconsistent measured fit pose",
    )


def evaluate(m, f, result, source="", tables=None):
    """Check the reference state and all vertices of the service box, retaining ties."""
    spec = m["manufacturing"]
    fields(
        spec, "basis shaft bore datum_shift_mm axial_shift_mm min_radial_gap_mm boring"
    )
    txt(spec["basis"])
    check(
        not ({"variation", "thermal"} & m.keys()),
        "manufacturing replaces variation and thermal",
    )
    shaft, bore = spec["shaft"], spec["bore"]
    check(
        ("reading" in shaft) == ("reading" in bore),
        "require paired inspection readings",
    )
    base = dict(id=m["id"], source=source, a=m["a"], b=m["b"])
    check(f["id"] == m["id"], "wrong manufacturing measurement")
    d, D = f["shaft_mm"], f["bore_mm"]
    ds, p, pm = controls(shaft, "shaft", d)
    Ds, h, hm = controls(bore, "bore", D)
    left, right = f["bore_start_mm"], f["bore_end_mm"]
    access_row, am = access(
        spec["boring"], f["access"], Ds[0], h["form_radial_mm"], right - left, D
    )
    registration(m, f)
    if tables is not None:
        tables["fit_limits"].extend(base | r for r in (p, h))
        tables["bore_access"].append(base | access_row)
    axial = nn(spec["axial_shift_mm"])
    required = nn(spec["min_radial_gap_mm"])
    offset = f["axis_offset_mm"] + nn(spec["datum_shift_mm"])
    form = p["form_radial_mm"] + h["form_radial_mm"]

    def overlap(shift):
        return max(
            0.0, min(f["shaft_length_mm"], right + shift) - max(0.0, left + shift)
        )

    engagement = min(overlap(-axial), overlap(axial))

    def zone(r, size):
        return r["position_diameter_mm"] + (
            abs(r["mmc_mm"] - size) if r["condition"] == "MMC" else 0
        )

    rows = []
    states = [("reference", 0, 0)] + [
        ("service", u, v) for u, v in product(shaft["delta_K"], bore["delta_K"])
    ]
    for stage, u, v in states:
        for a, b in product(ds, Ds):
            pin = a * scale(shaft["ppm_K"], u)
            hole = b * scale(bore["ppm_K"], v)
            zp, zh = zone(p, a), zone(h, b)
            shift = offset + (zp + zh) / 2
            radial = (hole - pin) / 2 - shift - form
            rows.append(
                dict(
                    **base,
                    corner=len(rows) + 1,
                    stage=stage,
                    shaft_mm=a,
                    bore_mm=b,
                    shaft_delta_K=u,
                    bore_delta_K=v,
                    shaft_zone_mm=zp,
                    bore_zone_mm=zh,
                    measured_offset_mm=f["axis_offset_mm"],
                    datum_shift_mm=spec["datum_shift_mm"],
                    service_shaft_mm=scalar(pin, 0),
                    service_bore_mm=scalar(hole, 0),
                    offset_mm=shift,
                    form_mm=form,
                    diametral_mm=scalar(hole - pin),
                    radial_gap_mm=scalar(radial),
                    required_mm=required,
                    radial_margin_mm=scalar(radial - required),
                )
            )
    if tables is not None:
        tables["fit_corners"].extend(rows)
    worst = min(rows, key=lambda x: x["radial_gap_mm"])
    g_min = min(r["diametral_mm"] for r in rows)
    g_max = max(r["diametral_mm"] for r in rows)
    shift = max(r["offset_mm"] for r in rows)
    result.update(
        basis="manufacturing",
        inspection="paired" if "reading" in shaft else "plan_only",
        shaft_mm=d,
        bore_mm=D,
        axis_offset_mm=f["axis_offset_mm"],
        overlap_mm=overlap(0.0),
        diametral_mm=D - d,
        min_diametral_mm=g_min,
        max_diametral_mm=g_max,
        worst_offset_mm=shift,
        min_overlap_mm=engagement,
        min_radial_gap_mm=worst["radial_gap_mm"],
        required_radial_gap_mm=required,
        governing_corner=worst["corner"],
        radial_margin_mm=worst["radial_margin_mm"],
    )
    margins = dict(
        minimum_diametral=g_min - m["clearance_mm"][0],
        maximum_diametral=m["clearance_mm"][1] - g_max,
        axis_offset=nn(m["max_offset_mm"]) - shift,
        axial_overlap=engagement - scalar(m["min_overlap_mm"], 0),
        radial_gap=worst["radial_margin_mm"],
        **pm,
        **hm,
        **am,
    )
    limits(result, margins)
    if f["axis_sine"] > PARALLEL_SINE:
        result.update(passed=False, failed=("nonparallel " + result["failed"]).strip())
    return result


def evidence(mates, measurements, plans):
    indices = [i for i, m in enumerate(mates) if "manufacturing" in m]
    if not indices:
        return {}
    data = {key: [] for key in TABLES}
    for i in indices:
        m = mates[i]
        check(
            m["kind"] == "fit" and not any(p["fit"] == m["id"] for p in plans.values()),
            "manufacturing requires complete cylinders",
        )
        for source in ("assembly", "parts"):
            f = measurements[source][i]
            evaluate(m, f, {}, source, data)
        a, b = (measurements[source][i] for source in ("assembly", "parts"))
        for k in ("shaft_mm", "bore_mm", "shaft_length_mm", "axis_offset_mm"):
            check(abs(a[k] - b[k]) <= MATCH_MM, "STEP fit disagreement")

        def midpoint(f):
            return [
                x + u * f["shaft_length_mm"] / 2
                for x, u in zip(f["shaft_origin_mm"], f["shaft_direction"], strict=True)
            ]

        check(
            hypot(*(x - y for x, y in zip(midpoint(a), midpoint(b), strict=True)))
            <= MATCH_MM,
            "STEP shaft disagreement",
        )
        for k in ("depth_mm", "throat_radius_mm", "holder_gap_mm"):
            check(
                abs(a["access"][k] - b["access"][k]) <= MATCH_MM,
                "STEP access disagreement",
            )
        check(
            hypot(
                *(
                    x - y
                    for x, y in zip(
                        a["access"]["entry_mm"], b["access"]["entry_mm"], strict=True
                    )
                )
            )
            <= MATCH_MM,
            "STEP entry disagreement",
        )
    return data
