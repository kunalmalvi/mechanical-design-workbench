"""Validate gate units when metric names, result fields or the project specify the source unit."""

from caseio import check, scalar

SUFFIXES = (
    "m3_s_sqrtPa",
    "N_ms",
    "Pa_s",
    "N_m",
    "N_mm",
    "Ns_m",
    "N_m3",
    "N_mm3",
    "J_K",
    "W_K",
    "m2",
    "m3",
    "rad_s",
    "kg_m2_s",
    "deg_s",
    "kg_m3",
    "mm3_s",
    "m3_s",
    "m_s3",
    "m_s2",
    "mm_s2",
    "mm_s",
    "m_s",
    "kg_m2",
    "Nmm",
    "Nm",
    "kNm",
    "m2_s",
    "mm2",
    "mm3",
    "mm4",
    "MPa",
    "Pa",
    "kPa",
    "kW",
    "W",
    "J",
    "kJ",
    "N",
    "kN",
    "mm",
    "cm",
    "m",
    "rad",
    "deg",
    "rpm",
    "Hz",
    "kg",
    "g",
    "ms",
    "min",
    "h",
    "s",
    "C",
    "K",
)
ALIASES = {
    "m3_s_sqrtPa": "m^3/s/Pa^0.5",
    "N_ms": "N/m/s",
    "Pa_s": "Pa*s",
    "N_m": "N/m",
    "N_mm": "N/mm",
    "Ns_m": "N*s/m",
    "N_m3": "N/m^3",
    "N_mm3": "N/mm^3",
    "J_K": "J/K",
    "W_K": "W/K",
    "m2": "m^2",
    "m3": "m^3",
    "rad_s": "rad/s",
    "m3_s": "m^3/s",
    "kg_m2_s": "kg*m^2/s",
    "deg_s": "deg/s",
    "kg_m3": "kg/m^3",
    "mm3_s": "mm^3/s",
    "m_s3": "m/s^3",
    "m_s2": "m/s^2",
    "mm_s2": "mm/s^2",
    "mm_s": "mm/s",
    "m_s": "m/s",
    "kg_m2": "kg*m^2",
    "Nmm": "N*mm",
    "Nm": "N*m",
    "kNm": "kN*m",
    "m2_s": "m^2/s",
    "mm2": "mm^2",
    "mm3": "mm^3",
    "mm4": "mm^4",
    "C": "degC",
    "°C": "degC",
    "1": "dimensionless",
    "%": "percent",
    "count": "count",
    "N·m": "N*m",
    "N·mm": "N*mm",
    "mm²": "mm^2",
    "mm³": "mm^3",
    "L_min": "liter/minute",
}


def unit_of(metric, result):
    if metric in ("rate_per_h", "filler_per_kg"):
        return None  # the route adapters check these against the declared currency
    if metric.startswith("responses.") and "responses" in result:
        _, key, item = metric.split(".")
        return "count" if item == "outside" else result["responses"][key]["unit"]
    if metric.startswith("selected.metrics.") and "metric_units" in result:
        return result["metric_units"][metric.split(".")[-1]]
    key = next((k for k in reversed(metric.split(".")) if not k.isdigit()), "")
    if key.endswith("_pct"):
        return "%"
    if key in ("travel_mm_min", "cut_mm_min", "retract_mm_min", "max_feed_mm_min"):
        return "mm/min"
    if key == "specific_J_mm3":
        return "J/mm^3"
    if key == "heat_kJ_mm":
        return "kJ/mm"
    if key == "max_deposit_kg_h":
        return "kg/h"
    if key == "edge_equivalents":
        return "1"
    if key == "max_finish_um":
        return "um"
    if key == "hours":
        return "h"
    if key == "cycles_min":
        return "1/min"
    if key in ("rpm", "seconds", "deg", "rad", "mm"):
        return key
    if key in {"priced_subtotal", "total_cost", "unit_cost", "lifecycle_pv", "target_margin", "setup_cost", "material_cost", "expected_run_cost"}:
        return result.get("currency")
    if key in {"mean", "pooled_within_sigma", "overall_sigma"} and "unit" in result:
        return result["unit"]
    if key in ("vertices", "triangles", "shells", "sheets", "rules_checked"):
        return "count"
    if key.endswith("_count") or key in ("verification_failures", "unresolved_tasks"):
        return "count"
    if key.endswith("_ratio") or key in (
        "dof",
        "constraint_rank",
        "predicted_survival",
        "factor",
        "load_factor",
        "min_static_factor",
        "critical_factor",
        "Kt",
        "max_damage",
        "damage_limit",
        "Kts",
        "Kf",
        "coefficient",
        "slenderness",
        "k_factor",
        "effective_factor",
        "active_turns",
        "spring_index",
        "demonstrated_lower_bound",
        "Cp",
        "Cpk",
        "Pp",
        "Ppk",
        "bite_margin",
        "tail_probability",
        "load_fraction",
        "saturated_fraction",
        "spectral_radius",
        "relative_error",
        "momentum_relative_L2",
        "max_div_H_over_U",
    ):
        return "1"
    for u in sorted(("L_min",) + SUFFIXES, key=len, reverse=True):
        if key.endswith("_" + u):
            return u
    return None


def convert(value, source, target):
    src, dst = [ALIASES.get(x, x) for x in (source, target)]
    if src == dst:
        return value
    check("count" not in (src, dst), "counts are not convertible to other units")
    try:
        import pint

        units = pint.UnitRegistry()
        return scalar(float(units.Quantity(value, src).to(dst).magnitude))
    except Exception as exc:
        raise ValueError(
            f"cannot convert {source} to {target}, check dimensions and Pint installation"
        ) from exc


def gate_value(row, result, value):
    inferred = unit_of(row["metric"], result)
    supplied = row.get("source_unit")
    if inferred and supplied:
        check(
            ALIASES.get(inferred, inferred) == ALIASES.get(supplied, supplied),
            "source_unit contradicts result metric",
        )
    source = inferred or supplied
    if not source:
        return value
    if inferred is not None and inferred == result.get("currency"):
        check(source == row["unit"], "use an explicit dated currency conversion")
    return convert(value, source, row["unit"])
