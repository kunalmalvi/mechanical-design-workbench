"""Torque transfer at a cylindrical seat. N, mm, MPa, N m. Positive retention demand."""

from math import hypot, pi, sqrt
from caseio import check, count, fields, run, scalar
from dfx_common import nn, txt


def rating(c, *, integral=False):
    fields(
        c,
        "diameter_mm hub_outer_mm length_mm torque_Nm radial_N connection",
        "shaft_E_MPa shaft_nu hub_E_MPa hub_nu eccentricity_mm bending_Nmm",
    )
    d = scalar(c["diameter_mm"], 0)
    D = scalar(c["hub_outer_mm"], d)
    length = scalar(c["length_mm"], 0)
    torque = abs(scalar(c["torque_Nm"])) * 1000
    radial = nn(c["radial_N"])
    k = c["connection"]
    base = "kind basis retention_N factor "
    kind = k["kind"]
    txt(k["basis"])
    F = scalar(k["factor"])
    check(F >= 1 and torque > 0, "require torque and design factor at least one")
    axial = scalar(k["retention_N"], 0)
    values = dict(
        kind=kind,
        diameter_mm=d,
        length_mm=length,
        torque_Nm=c["torque_Nm"],
        radial_N=radial,
        retention_N=axial,
    )
    if kind == "interference":
        fields(
            k,
            base
            + "min_interference_mm max_interference_mm friction_min hub_limit_MPa shaft_limit_MPa",
        )
        # Open-ended, plane-stress solid shaft and thick hub. Diametral interference.
        fields(
            c,
            "diameter_mm hub_outer_mm length_mm torque_Nm radial_N connection shaft_E_MPa shaft_nu hub_E_MPa hub_nu",
            "eccentricity_mm bending_Nmm",
        )
        lo = scalar(k["min_interference_mm"], 0)
        hi = scalar(k["max_interference_mm"], 0)
        check(lo <= hi < d, "invalid effective interference range")
        hoop = (D**2 + d**2) / (D**2 - d**2)
        softness = (1 - scalar(c["shaft_nu"], -1, 0.5)) / scalar(c["shaft_E_MPa"], 0)
        softness += (hoop + scalar(c["hub_nu"], -1, 0.5)) / scalar(c["hub_E_MPa"], 0)
        area = pi * d * length
        # Integrate a cosine pressure perturbation around the seat to carry the side load.
        e = nn(c.get("eccentricity_mm", 0))
        check(e < length / 2, "mesh plane outside hub")
        variation = 2 * radial / area * (1 + 6 * e / length)
        low = lo / (d * softness) - variation
        high = hi / (d * softness) + variation
        friction = scalar(k["friction_min"], 0) * area * max(0, low)
        hub = high * sqrt(hoop**2 + hoop + 1)
        bending = 32 * nn(c.get("bending_Nmm", 0)) / (pi * d**3)
        axial_stress = 4 * axial / (pi * d**2)
        shaft = hypot(high + bending + axial_stress, sqrt(3) * 16 * torque / (pi * d**3))
        values.update(eccentricity_mm=e, shaft_bending_MPa=bending, pressure_swing_MPa=variation)
        values.update(
            min_pressure_MPa=low,
            max_pressure_MPa=high,
            friction_N=friction,
            hub_vm_MPa=hub,
            shaft_vm_MPa=shaft,
            required_friction_N=F * hypot(2 * torque / d, axial),
        )
        ratios = dict(
            hub=F * hub / scalar(k["hub_limit_MPa"], 0),
            shaft=F * shaft / scalar(k["shaft_limit_MPa"], 0),
        )
        if low <= 0:
            # No finite traction utilization once a region lifts off.
            return dict(values, governing="separation", connection_ratio=None, passed=False)
        ratios["traction"] = values["required_friction_N"] / friction
    else:
        check(kind in ("key", "spline"), "expected interference, key or straight spline")
        fields(
            k,
            base
            + "engaged_mm width_mm shaft_depth_mm hub_depth_mm shear_limit_MPa contact_limit_MPa "
            "root_shear_limit_MPa retention_capacity_N root_factor",
            "teeth sharing_ratio" if kind == "spline" else "",
        )
        w = scalar(k["width_mm"], 0, d)
        L = scalar(k["engaged_mm"], 0)
        h = scalar(k["shaft_depth_mm"], 0, d / 2)
        hub = scalar(k["hub_depth_mm"], 0, (D - d) / 2)
        check(not integral or kind == "spline", "integral ribs need a spline")
        root = d if integral else d - 2 * h
        effective = 1
        if kind == "spline":
            value = scalar(k["teeth"])
            check(value == int(value), "require whole spline teeth")
            teeth = count(int(value), 2, 200)
            effective = teeth * scalar(k["sharing_ratio"], 0)
            check(
                1 <= effective <= teeth and w * teeth < pi * root,
                "invalid participating teeth or tooth pitch",
            )
            height = min(h, hub)
        else:
            height = min(hub, h - d / 2 + sqrt((d / 2) ** 2 - (w / 2) ** 2))
        check(
            height > 0 and L <= length and scalar(k["root_factor"]) >= 1,
            "insufficient straight engagement or invalid root factor",
        )
        force = 2 * torque / (root * effective)
        shear = force / (L * w)
        pressure = force / (L * height)
        tau = k["root_factor"] * 16 * torque / (pi * root**3)
        values.update(
            effective_teeth=effective,
            root_mm=root,
            flank_N=force,
            engaged_mm=L,
            shear_MPa=shear,
            contact_MPa=pressure,
            root_shear_MPa=tau,
        )
        ratios = dict(
            shear=F * shear / scalar(k["shear_limit_MPa"], 0),
            flank=F * pressure / scalar(k["contact_limit_MPa"], 0),
            root=F * tau / scalar(k["root_shear_limit_MPa"], 0),
            retention=F * axial / scalar(k["retention_capacity_N"], 0),
        )
    worst = max(ratios, key=ratios.get)
    return dict(
        values,
        **{k + "_ratio": scalar(v, 0) for k, v in ratios.items()},
        governing=worst,
        connection_ratio=ratios[worst],
        passed=ratios[worst] <= 1,
    )


def solve(c, out, base):
    """Check a shaft-hub connection at a specified torque and simultaneous retention demand."""
    result = rating(c)
    return dict(
        result,
        status="CHECKED" if result["passed"] else "REVIEW_REQUIRED",
        verification_failures=int(not result["passed"]),
        scope="Elastic press fit or straight-flank strength and separate retainer. No cutter, fretting or life qualification.",
    )


if __name__ == "__main__":
    run(solve)
