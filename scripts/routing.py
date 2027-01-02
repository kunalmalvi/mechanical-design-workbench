"""Select a process per drawing feature using the design grid. No tool motion is issued."""

from math import fsum
from caseio import check, fields, run, scalar
from dfx_common import fraction, nn, rows, txt, unique
from engineering_math import name, unit
from route import price
from shop_process import evaluate, integer
from solver_records import Evidence
from units import unit_of

METRICS = {
    "unit_cost",
    "total_cost",
    "setup_cost",
    "material_cost",
    "overall_yield_ratio",
    "cycle_s",
    "batch_s",
    "seconds_per_good_s",
}
SCOPE = (
    "Serial route for a prepaid kit with stage losses and no rework. "
    "Times include the listed motions, setup, handling and expected tool changes. "
    "Assumed tool loads, process capability, shop rates and yields need independent evidence. "
    "Verify the drawing, access, fixtures, actual machine curves and qualification separately."
)


def validate_axes(spec, parameters, definitions):
    """Every varying process choice is a fixed design axis shared across load cases."""
    from requirement_review import references, inputs, parse

    selectors = set()
    for stage in rows(spec["stages"]):
        n = len(rows(stage["options"]))
        choice = stage["pick"]
        if n == 1:
            check(integer(choice) == 1, "fixed stage needs pick 1")
            continue
        fields(choice, "calc unit")
        key = name(choice["calc"])
        check(
            key in parameters and unit(choice["unit"]) == unit("1"),
            "use a dimensionless design parameter to choose a process",
        )
        selectors.add(key)
        u, *grid = parameters[key]
        check(
            unit(u) == unit("1")
            and sorted(integer(v) for v in grid) == list(range(1, n + 1)),
            "enumerate each process option exactly once",
        )

    targets = [(s["spec"], s["material"]) for s in spec["stages"]]
    common = [
        spec["good_units"],
        spec["stock_cost"],
        *[x for pair in targets for x in pair],
    ]
    dependencies = set(references(common))
    queue = list(dependencies)
    while queue:
        key = queue.pop()
        if key in definitions:
            upstream = inputs(parse(definitions[key][0])) - dependencies
            dependencies.update(upstream)
            queue.extend(upstream)
    check(
        not selectors.intersection(dependencies),
        "process choice cannot set drawing or batch targets",
    )


def check_units(spec):
    """Each expression must emit exactly the native units used by the operation."""
    money = spec["currency"]
    check(isinstance(money, str), "fixed currency required")
    expected = {
        "rate_per_h": money + "/h",
        "stock_cost": money,
        "consumables": money,
        "tool_price": money,
        "filler_per_kg": money + "/kg",
        "good_units": "1",
        "pick": "1",
        "holes": "1",
        "seams": "1",
        "teeth": "1",
        "passes": "1",
        "lead_turns": "1",
        "feed_mm_tooth": "mm",
        "feed_mm_rev": "mm",
        "speed_m_min": "m/min",
        "current_A": "A",
        "max_current_A": "A",
        "voltage_V": "V",
        "ra_um": "um",
        "ra_limit_um": "um",
        "ra_gauge_um": "um",
        "k_factor": "1",
        "force_factor": "1",
        "peak_factor": "1",
        "efficiency": "1",
    }

    def walk(obj, key=""):
        if isinstance(obj, list):
            for item in obj:
                walk(item, key)
        elif isinstance(obj, dict):
            if "calc" in obj:
                native = expected.get(key) or unit_of(key, {})
                check(
                    native and unit(obj["unit"]) == unit(native),
                    "wrong routing unit for " + key,
                )
            else:
                for k, v in obj.items():
                    walk(v, k)

    walk(spec)


def compute(c, evidence=None):
    fields(c, "basis currency good_units stock_cost stages")
    txt(c["basis"])
    currency = c["currency"]
    check(
        currency in ("INR", "USD", "EUR", "GBP", "JPY"), "unsupported routing currency"
    )
    qty = integer(c["good_units"], 10**9)
    stages = rows(c["stages"])
    check(len(stages) <= 100, "split long routes")
    ids = set()
    tapped = set()
    prior = {}
    operations = []
    charges = []
    measurements = []
    checks = []
    failed = []
    for stage in stages:
        fields(stage, "id kind basis material after spec options pick")
        ident = name(unique(stage["id"], ids))
        txt(stage["basis"])
        material = txt(stage["material"])
        after = stage["after"]
        check(
            isinstance(after, list)
            and len(set(after)) == len(after)
            and set(after) <= prior.keys(),
            "require unique, earlier predecessors for " + ident,
        )
        options = rows(stage["options"])
        check(len(options) <= 100, "too many process options")
        chosen = options[integer(stage["pick"], len(options)) - 1]
        seen = set()
        for option in options:
            name(unique(option["id"], seen))
        txt(chosen["basis"])
        if stage["kind"] == "tap":
            pilot = stage["spec"]["pilot"]
            check(
                pilot in prior
                and pilot not in tapped
                and prior[pilot]["material"] == material,
                "require one earlier pilot group in the same material per tapping stage",
            )
            tapped.add(pilot)
        method = chosen["method"]
        tag = dict(stage=ident, choice=chosen["id"], method=method)
        before = len(failed)

        def gate(key, value, limit, u, minimum=False):
            margin = scalar(value - limit if minimum else limit - value)
            checks.append(
                dict(
                    **tag,
                    metric=key,
                    actual=scalar(value),
                    op=">=" if minimum else "<=",
                    limit=scalar(limit),
                    unit=u,
                    margin=margin,
                    passed=margin >= 0,
                )
            )
            if margin < 0:
                failed.append(ident + "." + key)

        facts = evaluate(stage, chosen, gate, prior)
        shop = chosen["shop"]
        fields(shop, "setup_s handling_s rate_per_h consumables yield_ratio")
        rate = scalar(shop["rate_per_h"], 0)
        cycle = fsum(
            [
                facts["active_s"],
                facts["auxiliary_s"],
                facts["tool_change_s"],
                nn(shop["handling_s"]),
            ]
        )
        fixed = nn(shop["setup_s"])
        consumables = nn(shop["consumables"]) + facts["variable_consumables"]
        charge = dict(
            setup_cost=fixed * rate / 3600,
            cycle_s=cycle,
            rate_per_h=rate,
            consumables=consumables,
            yield_ratio=fraction(shop["yield_ratio"]),
        )
        charges.append(charge)
        operations.append(
            dict(
                **tag,
                material=material,
                passed=len(failed) == before,
                cycle_s=cycle,
                setup_s=fixed,
                handling_s=shop["handling_s"],
                yield_ratio=shop["yield_ratio"],
                rate_per_h=rate,
                consumables=consumables,
                currency=currency,
                basis=chosen["basis"],
            )
        )
        measurements.append(dict(**tag, **facts))
        prior[ident] = dict(
            kind=stage["kind"], spec=stage["spec"], material=material, option=chosen
        )
    totals = price(qty, currency, c["stock_cost"], charges, operations)
    for row in operations:
        row["batch_s"] = scalar(
            row["setup_s"] + row["expected_starts"] * row["cycle_s"]
        )
    seconds = scalar(fsum(op["batch_s"] for op in operations))
    if evidence is not None:
        evidence.records("routing_operations.csv", operations)
        evidence.records("routing_process.csv", measurements)
        evidence.records("routing_limits.csv", checks)
    return dict(
        **totals,
        cycle_s=scalar(fsum(op["cycle_s"] for op in operations)),
        seconds_per_good_s=seconds / qty,
        batch_s=seconds,
        good_units=qty,
        operations=operations,
        process=measurements,
        limits=checks,
        failed=failed,
        verification_failures=len(failed),
        status="REJECTED" if failed else "CHECKED",
        scope=SCOPE,
    )


def summary(r):
    return dict(
        **{k: r[k] for k in (*sorted(METRICS), "currency", "good_units")},
        choices={s["stage"]: s["choice"] for s in r["operations"]},
    )


def solve(c, out, base):
    return compute(c, Evidence(out) if out is not None else None)


if __name__ == "__main__":
    run(solve)
