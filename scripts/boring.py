"""Single-station, rotating single-point boring. Replay uses no CAD kernel."""

from math import dist, fsum, hypot, pi, sqrt
from caseio import check, count, fields, load, run, scalar
from dfx_common import txt, rows, unique, nn, fraction
from manufacturing import band, controls, tool as access_tool
from interfaces import MATCH_MM
from solver_records import Evidence

METRICS = {
    "cycle_s",
    "unit_cost",
    "total_cost",
    "batch_s",
    "cut_s",
    "stock_kg",
    "edge_equivalents",
    "max_deflection_mm",
    "max_cutting_N",
    "max_input_kW",
    "max_torque_Nm",
    "max_stress_MPa",
    "min_size_margin_mm",
    "min_bar_gap_mm",
    "max_finish_um",
    "max_thrust_N",
}
SCOPE = (
    "Fixed-speed, single-point through boring at one setup per workpiece. "
    "Elastic round bar and bounded process errors. Confirm coefficients, workholding, "
    "insert clearance, chatter, wear, surface texture and measured capability in trials. "
    "Expected cost per conforming workpiece excludes unlisted operations and components."
)


def one(items, key):
    matches = [x for x in items if x["id"] == key]
    check(len(matches) == 1, "missing or ambiguous machining identity " + str(key))
    return matches[0]


def sites(c):
    """Derive diameters, process bounds and the tool envelope from the specified fit mates."""
    model = c["model"]
    key = c["workpiece"]
    stock = c["stock"]
    occurrence = one(model["occurrences"], key)
    part = one(model["definitions"], occurrence["part"])
    check(
        part["material"] == stock["material"] == txt(stock["material"])
        and scalar(part["density_kg_m3"], 0) == scalar(stock["density_kg_m3"], 0),
        "material or density differs from workpiece",
    )
    expected = [m for m in model["mates"] if m["b"] == key and "manufacturing" in m]
    check(
        len(expected) == len(rows(c["bores"])) <= 100,
        "cover every machined fit on the workpiece",
    )
    seen = set()
    setup = None
    output = []
    for hole in c["bores"]:
        fields(hole, "fit depth_mm prebore_mm")
        ident = unique(hole["fit"], seen)
        mate = one(expected, ident)
        spec = mate["manufacturing"]
        check(
            mate["kind"] == "fit" and not {"variation", "thermal"}.intersection(mate),
            "require a production fit",
        )
        bore = spec["bore"]
        check(
            scalar(bore["ppm_K"]) == scalar(stock["ppm_K"]),
            "workpiece expansion mismatch",
        )
        t = access_tool(spec["boring"])
        signature = [
            t[k]
            for k in ("direction", "bar_diameter_mm", "holder_diameter_mm", "usable_mm")
        ]
        check(
            setup is None or signature == setup, "use one bar and approach per station"
        )
        setup = signature
        before = band(hole["prebore_mm"])
        scalar(before[0], 0)
        output.append(
            dict(
                fit=ident,
                prebore_mm=before,
                depth_mm=scalar(hole["depth_mm"], 0),
                diameter_mm=scalar(mate["bore_mm"], 0),
                limits=bore,
                access=t,
            )
        )
    return part["id"], output


def bind(c, cad):
    """Reject a detached process plan. Keep nominal search economics and recheck both exports."""
    check("measured" not in c, "cannot supply measured machining data")
    part, holes = sites(c)
    if cad is None:
        return c
    check(cad["verification_failures"] == 0, "machining requires verified geometry")
    k = c["workpiece"]
    found = [x for x in cad["articles"] if k in x["occurrences"].split()]
    check(len(found) == 1, "missing or ambiguous machined article")
    item = found[0]
    check(
        item["part"] == part and item["material"] == c["stock"]["material"],
        "wrong machined article",
    )
    measured = {"volume_mm3": scalar(cad["parts"][k]["volume_mm3"], 0)}
    for source in ("assembly", "parts"):
        observations = []
        entries = []
        for h in holes:
            key = h["fit"]
            access = one([x for x in cad["bore_access"] if x["source"] == source], key)
            limits = one(
                [
                    x
                    for x in cad["fit_limits"]
                    if x["source"] == source and x["side"] == "bore"
                ],
                key,
            )
            record = one(cad["mate_measurements"][source], key)
            check(
                access["passed"]
                and limits["passed"]
                and access["b"] == limits["b"] == k,
                "failed or mismatched bore evidence",
            )
            depth = scalar(access["depth_mm"], 0)
            d = scalar(record["bore_mm"], 0)
            t = h["access"]
            check(
                abs(d - h["diameter_mm"]) <= MATCH_MM
                and abs(depth - h["depth_mm"]) <= MATCH_MM
                and limits["nominal_mm"] == d
                and all(
                    access[n] == t[n]
                    for n in (
                        "bar_diameter_mm",
                        "holder_diameter_mm",
                        "usable_mm",
                        "overtravel_mm",
                        "setup_radial_mm",
                        "setup_axial_mm",
                    )
                )
                and [access[n] for n in ("dx", "dy", "dz")] == t["direction"],
                "reopened bore or tool differs from the screen",
            )
            point = record["access"]["entry_mm"]
            check(
                all(dist(point, other) > MATCH_MM for other in entries),
                "same bore counted twice",
            )
            entries.append(point)
            observations.append(dict(fit=key, diameter_mm=d, depth_mm=depth))
        measured[source] = observations
    return dict(c, measured=measured)


def validate(c):
    fields(c, "model workpiece basis stock tool machine bores passes batch", "measured")
    txt(c["basis"])
    s, t, m = c["stock"], c["tool"], c["machine"]
    fields(
        s,
        "material basis density_kg_m3 ppm_K blank_volume_mm3 kc_MPa radial_ratio axial_ratio speed_m_min",
    )
    fields(
        t,
        "basis section_mm E_MPa allowable_MPa nose_mm max_projection_ratio feed_mm_rev radial_cut_mm fixture_um_N residual_diameter_mm extra_ra_um edge_life_s",
    )
    fields(
        m,
        "basis max_rpm efficiency max_input_kW max_torque_Nm max_thrust_N max_feed_mm_min",
    )
    for rec in (s, t, m):
        txt(rec["basis"])
    for spec in (s["speed_m_min"], t["feed_mm_rev"], t["radial_cut_mm"]):
        scalar(band(spec)[0], 0)
    for k in ("radial_ratio", "axial_ratio"):
        nn(s[k])
    for k in ("fixture_um_N", "residual_diameter_mm", "extra_ra_um"):
        nn(t[k])
    for k in (
        "section_mm",
        "E_MPa",
        "allowable_MPa",
        "nose_mm",
        "max_projection_ratio",
        "edge_life_s",
    ):
        scalar(t[k], 0)
    for k in (
        "max_rpm",
        "max_input_kW",
        "max_torque_Nm",
        "max_thrust_N",
        "max_feed_mm_min",
    ):
        scalar(m[k], 0)
    fraction(m["efficiency"])
    scalar(s["kc_MPa"], 0)
    scalar(s["blank_volume_mm3"], 0)
    cuts = rows(c["passes"])
    check(len(cuts) <= 20, "split long process plans")
    for i, op in enumerate(cuts):
        fields(
            op,
            "rpm feed_mm_rev approach_mm"
            + (" leave_mm diameter_pm_mm" if i + 1 < len(cuts) else ""),
        )
        scalar(op["rpm"], 0)
        scalar(op["feed_mm_rev"], 0)
        nn(op["approach_mm"])
        if "leave_mm" in op:
            scalar(op["leave_mm"], 0)
            scalar(op["diameter_pm_mm"], 0)


def bending(force, moment, L, section, E, compliance):
    """Conservative sum of tip translation from load, edge moment and fixture motion."""
    inertia = pi * section**4 / 64
    tip = force * L**3 / (3 * E * inertia)
    tilt = moment * L**2 / (2 * E * inertia)
    return scalar(tip + tilt + force * compliance / 1000)


def texture(feed, radius):
    """Half the ideal circular scallop height bounds mean absolute deviation."""
    half = scalar(feed, 0) / 2
    scalar(radius, 0)
    check(half <= radius, "feed exceeds circular nose model")
    return 500 * half**2 / (radius + sqrt((radius - half) * (radius + half)))


def operation(c, h, op, previous, target, source, num, final, checks):
    s, t, m = c["stock"], c["tool"], c["machine"]
    access = h["access"]
    L, bar = access["usable_mm"], access["bar_diameter_mm"]
    section = t["section_mm"]
    rpm, f = op["rpm"], op["feed_mm_rev"]
    lo, hi = target
    scalar(lo, 0)
    minimum = (lo - previous[1]) / 2
    maximum = (hi - previous[0]) / 2
    depth = max(0, maximum)
    ft = s["kc_MPa"] * depth * f
    fr, fz = ft * s["radial_ratio"], ft * s["axial_ratio"]
    transverse = hypot(ft, fr)
    moment = fz * hi / 2
    displacement = bending(
        transverse, moment, L, section, t["E_MPa"], t["fixture_um_N"]
    )
    torque = ft * hi / 2000
    power = torque * rpm * pi / 30000 / m["efficiency"]
    normal = 32 * (transverse * L + moment) / (pi * section**3) + 4 * fz / (
        pi * section**2
    )
    shear = 16000 * torque / (pi * section**3)
    stress = hypot(normal, sqrt(3) * shear)
    feed = f * rpm
    path = h["depth_mm"] + op["approach_mm"] + access["overtravel_mm"]
    seconds = 60 * path / feed
    # Guard the shank against the incoming stock, before this pass removes any material.
    gap = (previous[0] - bar) / 2 - displacement - access["setup_radial_mm"]
    error = 2 * displacement + t["residual_diameter_mm"]
    window = (hi - lo) / 2
    if final:
        window -= h["limits"]["size_uncertainty_mm"]
    surface = None

    def gate(key, actual, limit, unit, lower=False):
        margin = scalar(actual - limit if lower else limit - actual)
        checks.append(
            dict(
                source=source,
                fit=h["fit"],
                cut=num,
                metric=key,
                actual=scalar(actual),
                op=">=" if lower else "<=",
                limit=scalar(limit),
                unit=unit,
                margin=margin,
                passed=margin >= 0,
            )
        )

    gate("section", section, bar, "mm")
    gate("projection", L / section, t["max_projection_ratio"], "1")
    gate("minimum_cut", minimum, t["radial_cut_mm"][0], "mm", True)
    gate("maximum_cut", maximum, t["radial_cut_mm"][1], "mm")
    gate("minimum_feed", f, t["feed_mm_rev"][0], "mm/rev", True)
    gate("maximum_feed", f, t["feed_mm_rev"][1], "mm/rev")
    gate("minimum_speed", pi * lo * rpm / 1000, s["speed_m_min"][0], "m/min", True)
    gate("maximum_speed", pi * hi * rpm / 1000, s["speed_m_min"][1], "m/min")
    gate("rpm", rpm, m["max_rpm"], "rpm")
    gate("traverse", feed, m["max_feed_mm_min"], "mm/min")
    gate("power", power, m["max_input_kW"], "kW")
    gate("torque", torque, m["max_torque_Nm"], "Nm")
    gate("thrust", fz, m["max_thrust_N"], "N")
    gate("bar_stress", stress, t["allowable_MPa"], "MPa")
    gate("shank_gap", gap, access["min_gap_mm"], "mm", True)
    gate("diameter_error", error, window, "mm")
    gate("edge_duration", seconds, t["edge_life_s"], "s")
    if final:
        gate("nose_feed", f, 2 * t["nose_mm"], "mm/rev")
        if f <= 2 * t["nose_mm"]:
            surface = texture(f, t["nose_mm"]) + t["extra_ra_um"]
            gate("finish", surface, h["limits"]["ra_process_max_um"], "um")
            gate(
                "finish_limit",
                surface + h["limits"]["ra_uncertainty_um"],
                h["limits"]["ra_limit_um"],
                "um",
            )
    return dict(
        source=source,
        fit=h["fit"],
        cut=num,
        stage="finish" if final else "rough",
        incoming_min_mm=previous[0],
        incoming_max_mm=previous[1],
        target_mm=(lo + hi) / 2,
        min_cut_mm=minimum,
        max_cut_mm=maximum,
        removed_mm3=max(0, pi * (hi**2 - previous[0] ** 2) * h["depth_mm"] / 4),
        rpm=rpm,
        feed_mm_rev=f,
        traverse_mm_min=feed,
        path_mm=path,
        cut_s=seconds,
        tangential_N=ft,
        radial_N=fr,
        thrust_N=fz,
        torque_Nm=torque,
        input_kW=power,
        stress_MPa=stress,
        deflection_mm=displacement,
        bar_gap_mm=gap,
        diameter_error_mm=error,
        available_mm=window,
        size_margin_mm=window - error,
        finish_um=surface,
    )


def costs(c, passes):
    """Long-run edge consumption. One machine setup per batch, scrap after all cuts."""
    b = c["batch"]
    fields(
        b,
        "currency good_units yield_ratio setup_s handling_s index_s edge_change_s price_per_kg rate_per_h edge_price",
    )
    check(b["currency"] in ("INR", "USD", "GBP", "EUR", "JPY"), "unsupported currency")
    good = scalar(b["good_units"], 0)
    check(good == int(good), "whole good units required")
    count(int(good), 1, 10**9)
    starts = good / fraction(b["yield_ratio"])
    cut = fsum(r["cut_s"] for r in passes)
    edges = cut / c["tool"]["edge_life_s"]
    cycle = (
        cut
        + nn(b["handling_s"])
        + len(passes) * nn(b["index_s"])
        + edges * nn(b["edge_change_s"])
    )
    seconds = nn(b["setup_s"]) + starts * cycle
    stock = c["stock"]
    mass = stock["blank_volume_mm3"] * stock["density_kg_m3"] * 1e-9
    purchased = mass * nn(b["price_per_kg"]) * starts
    tooling = edges * nn(b["edge_price"]) * starts
    machine = seconds * nn(b["rate_per_h"]) / 3600
    total = fsum([purchased, tooling, machine])
    result = dict(
        good_units=int(good),
        expected_starts=starts,
        stock_kg=mass,
        cut_s=cut,
        cycle_s=cycle,
        batch_s=seconds,
        edge_equivalents=edges * starts,
        stock_cost=purchased,
        tooling_cost=tooling,
        machine_cost=machine,
        total_cost=total,
        unit_cost=total / good,
    )
    for v in result.values():
        scalar(v)
    return dict(currency=b["currency"], **result)


def compute(c, evidence=None):
    validate(c)
    _, holes = sites(c)
    sources = {"plan": holes}
    measurements = c.get("measured")
    if measurements is not None:
        fields(measurements, "volume_mm3 assembly parts")
        for src in ("assembly", "parts"):
            items = []
            for h, o in zip(holes, measurements[src], strict=True):
                fields(o, "fit diameter_mm depth_mm")
                check(
                    h["fit"] == o["fit"]
                    and all(
                        abs(h[k] - scalar(o[k], 0)) <= MATCH_MM
                        for k in ("diameter_mm", "depth_mm")
                    ),
                    "inconsistent bore measurements",
                )
                items.append(h | o)
            sources[src] = items
    checks = []
    passes = []
    quotes = []
    for src, items in sources.items():
        work = []
        removal = 0
        for h in items:
            d = h["diameter_mm"]
            previous = h["prebore_mm"]
            sizes, _, _ = controls(h["limits"], "bore", d)
            removal += max(0, pi * (d * d - previous[0] ** 2) * h["depth_mm"] / 4)
            for i, op in enumerate(c["passes"], 1):
                final = i == len(c["passes"])
                target = (
                    sizes
                    if final
                    else [
                        d - 2 * op["leave_mm"] + sign * op["diameter_pm_mm"]
                        for sign in (-1, 1)
                    ]
                )
                work.append(
                    operation(c, h, op, previous, target, src, i, final, checks)
                )
                previous = target
        if src != "plan":
            required = scalar(measurements["volume_mm3"], 0) + removal
            blank = c["stock"]["blank_volume_mm3"]
            checks.append(
                dict(
                    source=src,
                    fit="workpiece",
                    cut=0,
                    metric="stock_volume",
                    actual=required,
                    op="<=",
                    limit=blank,
                    unit="mm3",
                    margin=blank - required,
                    passed=required <= blank,
                )
            )
        passes.extend(work)
        quotes.append(dict(source=src, **costs(c, work)))
    failed = [
        f"{r['source']}.{r['fit']}.{r['cut']}.{r['metric']}"
        for r in checks
        if not r["passed"]
    ]
    if evidence is not None:
        evidence.records("boring_passes.csv", passes)
        evidence.records("boring_limits.csv", checks)
        evidence.records("boring_costs.csv", quotes)
    surfaces = [p["finish_um"] for p in passes if p["finish_um"] is not None]
    result = dict(
        status="REJECTED" if failed else "CHECKED",
        verification_failures=len(failed),
        failed=failed,
        material=c["stock"]["material"],
        workpiece=c["workpiece"],
        measured=measurements is not None,
        passes=passes,
        quotes=quotes,
        limits=checks,
        scope=SCOPE,
        max_finish_um=max(surfaces) if surfaces else None,
        max_deflection_mm=max(x["deflection_mm"] for x in passes),
        max_cutting_N=max(x["tangential_N"] for x in passes),
        max_thrust_N=max(x["thrust_N"] for x in passes),
        max_input_kW=max(x["input_kW"] for x in passes),
        max_torque_Nm=max(x["torque_Nm"] for x in passes),
        max_stress_MPa=max(x["stress_MPa"] for x in passes),
        min_size_margin_mm=min(x["size_margin_mm"] for x in passes),
        min_bar_gap_mm=min(x["bar_gap_mm"] for x in passes),
    )
    quote = max(quotes, key=lambda x: x["cycle_s"])
    result.update({k: v for k, v in quote.items() if k != "source"})
    return result


def summary(r):
    return {
        k: r[k]
        for k in (*sorted(METRICS), "material", "workpiece", "currency", "measured")
    }


def validate_checks(c, r):
    from runcheck import exact

    check(exact(compute(c), r), "inconsistent boring evidence")


def solve(c, out, base):
    if "measured" in c:
        from pathlib import Path
        from runcheck import verify_interfaces, exact

        cad = load(Path(base) / "output.json")
        verify_interfaces(Path(base), c["model"], cad)
        original = {k: v for k, v in c.items() if k != "measured"}
        check(exact(bind(original, cad), c), "stale boring measurements")
    return compute(c, Evidence(out) if out is not None else None)


if __name__ == "__main__":
    run(solve)
