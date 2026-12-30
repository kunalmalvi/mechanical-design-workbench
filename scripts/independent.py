"""Independent analytical checks against selected load records. No calls to the design expression evaluator."""

import math
from itertools import product
from caseio import check, fields, scalar
from runcheck import rows


def peak(model):
    """Periodic single-node peak from the scalar fixed point and monotone phase endpoints."""
    check(
        len(model["nodes"]) == 1 and not model["links"] and "initial_C" not in model,
        "require one periodic node",
    )
    capacity = scalar(model["capacitance_J_K"][0], 0)
    loss = scalar(model["ambient_W_K"][0], 0)
    ambient = scalar(model["ambient_C"])
    periods = [
        (loss * scalar(p["duration_s"], 0) / capacity, scalar(p["heat_W"][0]) / loss)
        for p in model["phases"]
    ]

    def end(temp, rate, steady):
        return temp * math.exp(-rate) - steady * math.expm1(-rate)

    temp = 0
    for period in periods:
        temp = end(temp, *period)
    temp /= -math.expm1(-sum(p[0] for p in periods))
    high = temp
    for period in periods:
        temp = end(temp, *period)
        high = max(high, temp)
    return ambient + high


def audit(case, folder, run, specs):
    evidence = []
    check(isinstance(specs, list), "checks must be a list")
    source = rows(folder / "requirements.csv")
    params = run["details"]["parameters"]
    covered = set()
    labels = set(case["loads"])
    changed = {}
    if "robustness" in case:
        import json

        active = {
            r["load"]: r["base"] for r in rows(folder / "conditions.csv") if not r["exclusion"]
        }
        labels = set(active)
        for row in rows(folder / "scenarios.csv"):
            if row["candidate"] == run["selected"] and row["phase"] == "screen":
                changed[row["load"]] = json.loads(row["inputs"])
        check(set(changed) == labels, "missing varied inputs")
    for spec in specs:
        fields(spec, "metric method tolerance", "analysis values basis")
        key, method = spec["metric"], spec["method"]
        check(key not in covered, "duplicate reference check")
        covered.add(key)
        limit = scalar(spec["tolerance"])
        check(limit >= 0, "negative comparison tolerance")
        data = [r for r in source if r["id"] == key]
        check(
            {r["load"] for r in data} == labels,
            "missing reference metric " + key,
        )
        if method == "reference":
            check(
                set(spec["values"]) == labels
                and isinstance(spec["basis"], str)
                and spec["basis"].strip(),
                "incomplete reference",
            )
        for r in data:
            load = r["load"]

            def value(k, u):
                if k in changed.get(load, {}):
                    raw, units = changed[load][k]
                    from engineering_math import unit as parse_unit

                    check(parse_unit(u) == parse_unit(units), "unexpected varied input unit")
                    return scalar(float(raw))
                base = active[load] if changed else load
                values = [d[k] for d in (case["constants"], case["loads"][base]) if k in d]
                if k in params:
                    values.append([params[k]["value"], params[k]["unit"]])
                check(len(values) == 1 and values[0][1] == u, "need " + k + " in " + u)
                return scalar(values[0][0])

            if method == "cylinder_reserve":
                check(
                    any(
                        a["id"] == spec["analysis"]
                        and a["solver"] == "process"
                        and a["case"]["model"] == "cylinder"
                        for a in case[r["phase"]].get("analyses", [])
                    ),
                    "unknown cylinder analysis",
                )
                from caseio import load as read

                model = read(
                    folder
                    / run["details"]["evidence"]["trial"]
                    / r["phase"]
                    / load
                    / spec["analysis"]
                    / "input.json"
                )
                bore = model["bore_mm"] * 0.001
                rod = model["rod_mm"] * 0.001
                margins = []
                # SI pressure differences on the full piston, with the rod correction.
                for p in model["phases"]:
                    ps, pr = p["supply_MPa"] * 1e6, p["return_MPa"] * 1e6
                    correction = pr if p["direction"] == "extend" else -ps
                    thrust = math.pi / 4 * ((ps - pr) * bore**2 + correction * rod**2)
                    margins.append(thrust - p["seal_N"] - p["required_N"])
                expected, unit = min(margins), "N"
            elif method == "periodic_peak":
                check(
                    any(
                        a["id"] == spec["analysis"] and a["solver"] == "thermal"
                        for a in case[r["phase"]].get("analyses", [])
                    ),
                    "unknown thermal analysis",
                )
                model = (
                    folder
                    / run["details"]["evidence"]["trial"]
                    / r["phase"]
                    / load
                    / spec["analysis"]
                    / "input.json"
                )
                from caseio import load as read

                expected, unit = peak(read(model)), "degC"
            elif method in ("axial_stress", "axial_extension"):
                stress = value("force", "N") / (value("width", "mm") * value("depth", "mm"))
                expected, unit = (
                    (stress, "MPa")
                    if method == "axial_stress"
                    else (
                        stress * value("span", "mm") / (value("E", "GPa") * 1000),
                        "mm",
                    )
                )
            elif method in ("fit_min", "fit_max"):
                corners = [
                    value("bore", "mm")
                    + i * value("boreTol", "mm")
                    - value("shaft", "mm")
                    - j * value("pinTol", "mm")
                    for i, j in product([-1, 1], repeat=2)
                ]
                expected, unit = (
                    (min(corners) if method == "fit_min" else max(corners)),
                    "mm",
                )
            elif method == "reference":
                expected, unit = spec["values"][load]
            else:
                raise ValueError("unknown independent check " + method)
            actual = scalar(float(r["actual"]))
            check(unit == r["unit"], "reference unit mismatch")
            error = abs(actual - scalar(expected))
            evidence.append(
                dict(
                    metric=key,
                    load=load,
                    method=method,
                    unit=unit,
                    expected=expected,
                    actual=actual,
                    absolute_error=error,
                    tolerance=limit,
                    passed=error <= limit,
                )
            )
    return evidence
