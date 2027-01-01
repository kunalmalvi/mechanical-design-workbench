"""Per-site checks for matched through fasteners under a repeated two-state load."""

from decimal import Decimal, localcontext
import math

from caseio import check, count, fields, scalar
from dfx_common import nn, txt
from joint import load_fraction

STRENGTH = "proof_MPa ultimate_MPa endurance_MPa tensile_area_mm2"
STIFFNESS = "bolt_stiffness_N_mm member_stiffness_N_mm"
DIMS = "grip_mm stack_pm_mm length_mm nut_height_mm shaft_mm"
THREAD = "pitch_mm start_mm tip_loss_mm entry_mm exit_mm min_turns bolt_strip_N_mm nut_strip_N_mm"
TABLES = ("return_interfaces", "return_bolt_sites", "joint_checks", "preload_windows")


def connection(plan, spec):
    """Only the generated stock and hardware set the grip and thread envelope."""
    h = plan["hardware"]
    return dict(
        joint=spec,
        grip_mm=plan["upper"]["depth"] + plan["lower"]["depth"],
        stack_pm_mm=plan["limits"]["stack_pm_mm"],
        length_mm=h["length_mm"],
        nut_height_mm=h["nut_height_mm"],
        shaft_mm=h["shaft_mm"],
    )


def structure(j):
    fields(
        j,
        "basis preload_range_N loss_N friction_min fatigue_factor thread "
        + STRENGTH
        + " "
        + STIFFNESS,
        "tightening",
    )
    txt(j["basis"])
    fields(j["thread"], "basis " + THREAD)
    txt(j["thread"]["basis"])
    band = j["preload_range_N"]
    check(isinstance(band, list) and len(band) == 2, "two installed preload bounds required")


def validate(c):
    fields(c, "joint " + DIMS)
    nn(c["stack_pm_mm"])
    for k in ("grip_mm", "length_mm", "nut_height_mm", "shaft_mm"):
        scalar(c[k], 0)
    j = c["joint"]
    structure(j)
    for k in (STRENGTH + " " + STIFFNESS + " friction_min").split():
        scalar(j[k], 0)
    load_fraction(j["bolt_stiffness_N_mm"], j["member_stiffness_N_mm"])
    check(scalar(j["fatigue_factor"]) >= 1, "fatigue factor must be at least one")
    check(j["endurance_MPa"] <= j["proof_MPa"] <= j["ultimate_MPa"], "inconsistent strengths")
    check(
        j["tensile_area_mm2"] <= math.pi * c["shaft_mm"] ** 2 / 4,
        "tensile area exceeds nominal shank",
    )
    band = j["preload_range_N"]
    check(scalar(band[1], 0) >= scalar(band[0], 0), "reversed preload band")
    nn(j["loss_N"])
    t = j["thread"]
    count(t["min_turns"], 1, 1000000)
    for k in ("pitch_mm", "bolt_strip_N_mm", "nut_strip_N_mm"):
        scalar(t[k], 0)
    for k in ("start_mm", "tip_loss_mm", "entry_mm", "exit_mm"):
        nn(t[k])
    check(t["pitch_mm"] < c["shaft_mm"], "pitch must be smaller than nominal diameter")
    check(
        t["start_mm"] + t["tip_loss_mm"] < c["length_mm"]
        and t["entry_mm"] + t["exit_mm"] < c["nut_height_mm"],
        "empty full thread region",
    )


def engagement(c):
    """Bound axial overlap in an under-head coordinate system, in millimetres."""
    validate(c)
    t = c["joint"]["thread"]
    with localcontext() as ctx:
        ctx.prec = 34

        def mm(key):
            return Decimal(str(c[key] if key in c else t[key]))

        grip = mm("grip_mm")
        start = mm("start_mm")
        stack = mm("stack_pm_mm")
        pitch = mm("pitch_mm")
        end = min(mm("length_mm") - mm("tip_loss_mm"), grip + mm("nut_height_mm") - mm("exit_mm"))
        first = max(start, grip + mm("entry_mm"))
        # stack bounds the sum of absolute grip, length and nut height errors.
        # Every possible difference of an end and a start varies by at most stack.
        length = max(Decimal(0), end - first - stack)
        margins = dict(
            runout=float(grip - start - stack), engagement=float(length - pitch * t["min_turns"])
        )
        return dict(engagement_mm=float(length), full_turns=int(length // pitch)), margins


def reserve_ok(margin):
    # Treat numerical equality as a boundary, never as positive reserve.
    return scalar(margin) > 1e-9


def tightening(c):
    """Bound preload with T = K F d + Tprev. Independent extremes, no default K."""
    j = c["joint"]
    if "tightening" not in j:
        return {}
    t = j["tightening"]
    fields(t, "basis target_Nm error_ratio nut_factor prevailing_Nm")
    txt(t["basis"])

    def band(key):
        v = t[key]
        check(
            isinstance(v, list) and len(v) == 2 and nn(v[0]) <= nn(v[1]),
            "invalid tightening bounds",
        )
        return v

    low, high = band("nut_factor")
    drag_min, drag_max = band("prevailing_Nm")
    T = scalar(t["target_Nm"], 0)
    error = nn(t["error_ratio"])
    check(error < 1 and low > 0, "invalid tool error or nut factor")
    d = scalar(c["shaft_mm"], 0) / 1000
    lo, hi = j["preload_range_N"]
    lower = scalar((lo * d * high + drag_max) / (1 - error))
    upper = scalar((hi * d * low + drag_min) / (1 + error))
    small = scalar(max(0, T * (1 - error) - drag_max) / (d * high))
    large = scalar(max(0, T * (1 + error) - drag_min) / (d * low))
    return dict(
        target_Nm=T,
        target_min_Nm=lower,
        target_max_Nm=upper,
        predicted_min_N=small,
        predicted_max_N=large,
        torque_reserve_Nm=min(T - lower, upper - T),
        tightening_passed=lower <= upper and small >= lo - 1e-9 and large <= hi + 1e-9,
    )


def site(node, first, second, c, thread):
    """Intersect lower and upper constraints on installed preload, in newtons."""
    j = c["joint"]
    t = j["thread"]
    lo, hi = j["preload_range_N"]
    loss = j["loss_N"]
    retained = max(0, lo - loss)
    area = j["tensile_area_mm2"]
    fraction = load_fraction(j["bolt_stiffness_N_mm"], j["member_stiffness_N_mm"])
    mu = j["friction_min"]
    p, q = first["normal_N"], second["normal_N"]
    shear, reverse = first["shear_N"], second["shear_N"]
    # In compression, do not credit the extra contact pressure for friction.
    # Bound separation and bolt unloading independently.
    opening = (1 - fraction) * max(p, q, 0)
    unload = fraction * max(-p, -q, 0)
    head = (1 - fraction) * max(p, 0)
    tail = (1 - fraction) * max(q, 0)
    low = dict(
        separation=loss + opening,
        slack=loss + unload,
        slip=loss + head + shear / mu,
        return_slip=loss + tail + reverse / mu,
    )
    peak = fraction * max(p, q, 0)
    amplitude = fraction * abs(p - q) / (2 * area)
    mean_increment = fraction * (p + q) / 2
    mean = (hi + mean_increment) / area
    fatigue = j["fatigue_factor"] * (amplitude / j["endurance_MPa"] + mean / j["ultimate_MPa"])
    # Solve the modified Goodman inequality for the highest installed preload.
    goodman = (
        area * j["ultimate_MPa"] * (1 / j["fatigue_factor"] - amplitude / j["endurance_MPa"])
        - mean_increment
    )
    high = dict(
        proof=area * j["proof_MPa"] - peak,
        bolt_strip=t["bolt_strip_N_mm"] * thread["engagement_mm"] - peak,
        nut_strip=t["nut_strip_N_mm"] * thread["engagement_mm"] - peak,
        fatigue=goodman,
    )
    if not shear:
        del low["slip"]
    if not reverse:
        del low["return_slip"]
    margins = {k: scalar(lo - v) for k, v in low.items()} | {
        k: scalar(v - hi) for k, v in high.items()
    }
    lower = max(low, key=low.get)
    upper = min(high, key=high.get)
    failed = [k for k, v in margins.items() if k != "fatigue" and not reserve_ok(v)]
    if retained == 0:
        failed.insert(0, "preload_loss")
    tool = tightening(c)
    if tool and not tool["tightening_passed"]:
        failed.append("tightening")
    # The closed elastic cycle is invalid after slip, opening, unloading or overload.
    applicable = not failed
    if applicable and (not reserve_ok(margins["fatigue"]) or fatigue >= 1):
        failed.append("fatigue")
    return dict(
        node=node,
        occurrence=first["occurrence"],
        site=first["site"],
        **thread,
        **tool,
        normal_N=p,
        return_normal_N=q,
        shear_N=shear,
        return_shear_N=reverse,
        load_fraction=fraction,
        retained_min_N=retained,
        clamp_min_N=max(0, retained - opening),
        bolt_min_N=max(0, retained - unload),
        slip_margin_N=mu * max(0, retained - head) - shear,
        return_slip_margin_N=mu * max(0, retained - tail) - reverse,
        elastic_peak_N=hi + peak,
        proof_margin_N=margins["proof"],
        bolt_strip_margin_N=margins["bolt_strip"],
        nut_strip_margin_N=margins["nut_strip"],
        alternating_MPa=amplitude if applicable else None,
        mean_MPa=mean if applicable else None,
        fatigue_ratio=fatigue if applicable else None,
        fatigue_status=("FAILED" if "fatigue" in failed else "PASSED") if applicable else "BLOCKED",
        lower_exclusive_N=low[lower],
        lower_limit=lower,
        upper_exclusive_N=high[upper],
        upper_limit=upper,
        failed=" ".join(failed),
        passed=not failed,
    )


def evaluate(nodes, forward, reverse):
    """Pair the same physical occurrence at both endpoints, never two group maxima."""
    checks = []
    windows = []
    left = {(v["node"], v["site"]): v for v in forward}
    right = {(v["node"], v["site"]): v for v in reverse}
    check(
        len(left) == len(forward) == len(right) == len(reverse) and left.keys() == right.keys(),
        "cycle site coverage mismatch",
    )
    seen = set()
    for node in nodes:
        group = node.get("bolts", {})
        if "connection" not in group:
            continue
        key = node["id"]
        conn = group["connection"]
        thread, margins = engagement(conn)
        check(min(margins.values()) >= 0, "thread engagement or runout outside the model")
        rows = []
        for i, bolt in enumerate(group["occurrences"], 1):
            a, b = left[key, i], right[key, i]
            check(
                a["occurrence"] == b["occurrence"] == bolt
                and bolt not in seen
                and (a["x_mm"], a["y_mm"]) == (b["x_mm"], b["y_mm"]),
                "cycle occurrence mismatch",
            )
            seen.add(bolt)
            rows.append(site(key, a, b, conn, thread))
        checks.extend(rows)
        lower = max(rows, key=lambda r: r["lower_exclusive_N"])
        upper = min(rows, key=lambda r: r["upper_exclusive_N"])
        lo, hi = conn["joint"]["preload_range_N"]
        a, b = lower["lower_exclusive_N"], upper["upper_exclusive_N"]
        windows.append(
            dict(
                node=key,
                **tightening(conn),
                installed_min_N=lo,
                installed_max_N=hi,
                lower_exclusive_N=a,
                lower_bolt=lower["occurrence"],
                lower_limit=lower["lower_limit"],
                upper_exclusive_N=b,
                upper_bolt=upper["occurrence"],
                upper_limit=upper["upper_limit"],
                width_N=b - a,
                lower_reserve_N=lo - a,
                upper_reserve_N=b - hi,
                reserve_N=min(lo - a, b - hi),
                passed=all(r["passed"] for r in rows),
            )
        )
    check(windows, "no generated joint for the requested cycle")
    return checks, windows
