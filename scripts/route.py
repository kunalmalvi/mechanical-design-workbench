"""Ordered production route. Compare dimensional feasibility, process capability and recurring cost."""

import math
from decimal import Decimal as D
from caseio import fields, scalar, check, count, run
from dfx_common import rows, unique, txt, output, fraction, nn


def cost(x):
    return D(str(nn(x)))


def price(qty, currency, stock_cost, ops, records):
    """Price an ordered, single-stream kit. Every later loss increases earlier demand."""
    check(len(ops) == len(records), "route accounting stage mismatch")
    demand = D(qty)
    setup = recurring = D(0)
    for op, row in zip(reversed(ops), reversed(records)):
        demand /= D(str(fraction(op["yield_ratio"])))
        batch = cost(op["setup_cost"])
        variable = cost(op["cycle_s"]) * cost(op["rate_per_h"]) / 3600 + cost(op["consumables"])
        recurring += variable * demand
        setup += batch
        row.update(
            expected_starts=scalar(float(demand)),
            setup_cost=float(batch),
            expected_run_cost=scalar(float(variable * demand)),
        )
    material = cost(stock_cost) * demand
    total = setup + recurring + material
    return dict(
        currency=currency,
        unit_cost=scalar(float(total / qty)),
        total_cost=scalar(float(total)),
        expected_starts=float(demand),
        overall_yield_ratio=float(D(qty) / demand),
        setup_cost=float(setup),
        material_cost=float(material),
    )


def solve(c, out, base):
    fields(c, "basis currency good_units stock_cost operations")
    txt(c["basis"])
    check(c["currency"] in ("INR", "USD", "GBP", "EUR", "JPY"), "use one supported currency")
    qty = count(c["good_units"], 1, 10**9)
    ops = rows(c["operations"])
    check(len(ops) <= 100, "split long process plans")
    seen = set()
    done = set()
    failures = []
    records = []
    for op in ops:
        common = "id kind basis after setup_cost cycle_s rate_per_h consumables yield_ratio"
        kinds = {
            "bend": "tangent_mm thickness_mm inner_mm angle_deg k_factor min_radius_mm max_blank_mm",
            "machine": "stock_mm finished_mm minimum_cleanup_mm projection_mm usable_reach_mm",
            "weld": "before_mm shrink_min_mm shrink_max_mm desired_min_mm desired_max_mm",
            "assemble": "tool_mm opening_mm clearance_mm",
            "inspect": "",
        }
        k = op["kind"]
        check(k in kinds, "unsupported process")
        fields(op, common + " " + kinds[k])
        key = unique(op["id"], seen)
        txt(op["basis"])
        after = op["after"]
        check(
            isinstance(after, list) and len(set(after)) == len(after) and set(after) <= done,
            "operation order conflict",
        )
        done.add(key)
        row = dict(id=key, kind=k, basis=op["basis"])

        def positive(*keys):
            return [scalar(op[q], 0) for q in keys]

        def allow(ok, reason):
            if not ok:
                failures.append(key + " " + reason)

        before = len(failures)
        if k == "bend":
            length, t, r, minr, maxl = positive(
                "tangent_mm", "thickness_mm", "inner_mm", "min_radius_mm", "max_blank_mm"
            )
            angle = scalar(op["angle_deg"], 0, 180)
            K = scalar(op["k_factor"])
            check(0 <= K <= 1, "neutral axis must be within the stock")
            arc = math.radians(angle) * (r + K * t)
            row.update(allowance_mm=arc, blank_mm=length + arc)
            allow(r >= minr, "bend radius")
            allow(length + arc <= maxl, "blank too long")
        if k == "machine":
            stock, part, needed, depth, reach = positive(
                "stock_mm", "finished_mm", "minimum_cleanup_mm", "projection_mm", "usable_reach_mm"
            )
            excess = cost(stock) - cost(part)
            row.update(removal_mm=float(excess), reach_margin_mm=float(cost(reach) - cost(depth)))
            allow(excess >= cost(needed), "cleanup allowance")
            allow(depth <= reach, "tool reach")
        if k == "weld":
            start, low, high = positive("before_mm", "desired_min_mm", "desired_max_mm")
            a, b = cost(op["shrink_min_mm"]), cost(op["shrink_max_mm"])
            check(
                a <= b < cost(start) and low <= high, "invalid axial shrinkage or target interval"
            )
            lo, hi = cost(start) - b, cost(start) - a
            row.update(after_min_mm=float(lo), after_max_mm=float(hi))
            allow(cost(low) <= lo and hi <= cost(high), "axial shrinkage")
        if k == "assemble":
            tool, space = positive("tool_mm", "opening_mm")
            gap = (cost(space) - cost(tool)) / 2
            row["radial_gap_mm"] = float(gap)
            allow(gap >= cost(op["clearance_mm"]), "tool clearance")
        row["passed"] = len(failures) == before
        records.append(row)
    totals = price(qty, c["currency"], c["stock_cost"], ops, records)
    if out is not None:
        output(out, "route.csv", records)
    return dict(
        **totals,
        operations=records,
        failed=failures,
        verification_failures=len(failures),
        status="REVIEW_REQUIRED" if failures else "CHECKED",
        scope="Expected starts with fixed stage yields and scrap, no rework. One setup per stage. Single-bend tangent layout, scalar stock and reach, axial weld shrinkage bounds and concentric tool clearance only. Verify geometry and shop capability separately.",
    )


if __name__ == "__main__":
    run(solve)
