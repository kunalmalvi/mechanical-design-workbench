"""Replay dimensional decisions from recorded STEP measurements. All lengths in mm."""

from caseio import check, fields, scalar
from dfx_common import nn

# Matching selects a face. It never supplies a dimension or an acceptance allowance.
MATCH_MM = 1e-5
ROUND_OFF_MM = 1e-9
PARALLEL_SINE = 1e-9


def limits(record, margins):
    """Preserve signed reserves. A negative reserve beyond numerical round-off rejects."""
    margins = {key: scalar(value) for key, value in margins.items()}
    limiting = min(margins, key=margins.get)
    failed = [k for k, v in margins.items() if v < -ROUND_OFF_MM]
    record.update(
        limiting=limiting,
        margin_mm=margins[limiting],
        failed=" ".join(failed),
        passed=not failed,
    )
    return record


def thermal(t, d, D):
    """First-order free diametral gap. Manufacturing bounds already include size tolerances."""
    from dfx_common import txt

    fields(
        t, "basis shaft_delta_K bore_delta_K shaft_ppm_K bore_ppm_K free_clearance_mm allowed_mm"
    )
    txt(t["basis"])

    def band(k):
        values = t[k]
        check(
            isinstance(values, list)
            and len(values) == 2
            and scalar(values[0]) <= scalar(values[1]),
            "need ordered thermal bounds",
        )
        return values

    def shifts(side, diameter):
        scale = scalar(t[side + "_ppm_K"]) * 1e-6
        strains = [scalar(dt * scale, -1) for dt in band(side + "_delta_K")]
        return sorted(diameter * v for v in strains)

    a, b = shifts("shaft", d)
    x, y = shifts("bore", D)
    lo, hi = band("free_clearance_mm")
    minimum, maximum = band("allowed_mm")
    check(lo > -d and hi < D, "nonphysical free diametral bounds")
    return dict(
        hot_min_mm=scalar(lo + x - b),
        hot_max_mm=scalar(hi + y - a),
        allowed_min_mm=minimum,
        allowed_max_mm=maximum,
    )


def assess(m, measured, gears=None):
    """Evaluate extremes for a rigid, parallel cylindrical fit or a surface gap budget."""
    key = m["id"]
    check(m["a"] != m["b"], "self constraint")
    check(measured["id"] == key, "wrong measurement identity")
    result = dict(id=key, a=m["a"], b=m["b"], kind=m["kind"], basis="nominal")
    if m["kind"] == "roll":
        from gear_profile import roll_assessment

        return roll_assessment(m, measured, gears, result)
    if m["kind"] == "distance":
        fields(m, "id a b kind min_mm max_mm", "variation")
        fields(measured, "id gap_mm")
        g = nn(measured["gap_mm"])
        low, high = nn(m["min_mm"]), nn(m["max_mm"])
        check(low <= high, "reversed distance bounds")
        close = open_by = 0
        if "variation" in m:
            v = m["variation"]
            fields(v, "closing_mm opening_mm")
            close, open_by = nn(v["closing_mm"]), nn(v["opening_mm"])
            result["basis"] = "bounded"
        # Negative reserve must survive. A closing tolerance may exhaust the entire gap.
        result.update(gap_mm=g, min_gap_mm=g - close, max_gap_mm=g + open_by)
        return limits(result, {"minimum_gap": g - close - low, "maximum_gap": high - g - open_by})

    check(m["kind"] == "fit", "unsupported mate kind")
    fields(
        m,
        "id a b kind shaft_mm bore_mm max_offset_mm min_overlap_mm clearance_mm",
        "shaft_axis_mm bore_axis_mm variation joint_axis thermal manufacturing",
    )
    joint = m.get("joint_axis", False)
    check(type(joint) is bool, "joint_axis must be boolean")
    fields(
        measured,
        "id shaft_mm bore_mm axis_offset_mm axis_sine shaft_length_mm bore_start_mm bore_end_mm"
        + (" shaft_origin_mm shaft_direction" if joint or "manufacturing" in m else "")
        + (" access" if "manufacturing" in m else ""),
    )
    if joint or "manufacturing" in m:
        import math

        p, u = measured["shaft_origin_mm"], measured["shaft_direction"]
        check(
            len(p) == len(u) == 3 and abs(math.hypot(*(scalar(x) for x in u)) - 1) < 1e-10,
            "invalid joint direction",
        )
        for x in p:
            scalar(x)
        if "shaft_axis_mm" in m:
            delta = [x - y for x, y in zip(m["shaft_axis_mm"], p, strict=True)]
            s = sum(x * y for x, y in zip(delta, u))
            check(
                -MATCH_MM <= s <= measured["shaft_length_mm"] + MATCH_MM
                and math.hypot(*(x - s * y for x, y in zip(delta, u))) <= MATCH_MM,
                "joint axis disagrees with selector",
            )
    for side in ("shaft", "bore"):
        selector = side + "_axis_mm"
        if selector in m:
            point = m[selector]
            check(isinstance(point, list) and len(point) == 3, "axis point must be XYZ")
            for v in point:
                scalar(v)
        dim = side + "_mm"
        check(
            abs(scalar(measured[dim], 0) - scalar(m[dim], 0)) <= MATCH_MM,
            "wrong measured diameter",
        )
    d, D = measured["shaft_mm"], measured["bore_mm"]
    offset = nn(measured["axis_offset_mm"])
    sine = nn(measured["axis_sine"])
    check(sine <= 1 + 1e-12, "invalid angle measurement")
    length = scalar(measured["shaft_length_mm"], 0)
    left, right = scalar(measured["bore_start_mm"]), scalar(measured["bore_end_mm"])
    check(left <= right, "invalid axial interval")
    gap = m["clearance_mm"]
    check(isinstance(gap, list) and len(gap) == 2, "two diametral limits required")
    low, high = (nn(n) for n in gap)
    check(low <= high, "reversed fit range")
    if "manufacturing" in m:
        from manufacturing import evaluate

        return evaluate(m, measured, result)
    shaft_tol = bore_tol = radial = axial = required = 0
    if "variation" in m:
        v = m["variation"]
        fields(v, "shaft_pm_mm bore_pm_mm radial_shift_mm axial_shift_mm min_radial_gap_mm")
        shaft_tol, bore_tol = nn(v["shaft_pm_mm"]), nn(v["bore_pm_mm"])
        radial, axial = nn(v["radial_shift_mm"]), nn(v["axial_shift_mm"])
        required = nn(v["min_radial_gap_mm"])
        check(shaft_tol < d and bore_tol < D, "nonpositive diameter at tolerance limit")
        result["basis"] = "bounded"

    def overlap(shift):
        return max(0.0, min(length, right + shift) - max(0.0, left + shift))

    # Overlap of two finite intervals increases, plateaus and decreases under translation.
    engagement = min(overlap(-axial), overlap(axial))
    max_offset = offset + radial
    g_min, g_max = D - d - shaft_tol - bore_tol, D - d + shaft_tol + bore_tol
    radial_gap = g_min / 2 - max_offset
    result.update(
        shaft_mm=d,
        bore_mm=D,
        axis_offset_mm=offset,
        overlap_mm=overlap(0.0),
        diametral_mm=D - d,
        min_diametral_mm=g_min,
        max_diametral_mm=g_max,
        worst_offset_mm=max_offset,
        min_overlap_mm=engagement,
        min_radial_gap_mm=radial_gap,
        required_radial_gap_mm=required,
    )
    extra = {}
    if "thermal" in m:
        t = thermal(m["thermal"], d, D)
        result.update(t, basis="installed_and_thermal")
        extra.update(
            thermal_minimum=t["hot_min_mm"] - t["allowed_min_mm"],
            thermal_maximum=t["allowed_max_mm"] - t["hot_max_mm"],
        )
    limits(
        result,
        {
            **extra,
            "minimum_diametral": g_min - low,
            "maximum_diametral": high - g_max,
            "axis_offset": nn(m["max_offset_mm"]) - max_offset,
            "axial_overlap": engagement - scalar(m["min_overlap_mm"], 0),
            "radial_gap": radial_gap - required,
        },
    )
    if sine > PARALLEL_SINE:
        result.update(passed=False, failed=("nonparallel " + result["failed"]).strip())
    return result
