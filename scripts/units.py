"""Validate gate units when metric names, result fields or the project specify the source unit."""

from caseio import check, scalar

SUFFIXES = (
    "kg_m3",
    "mm3_s",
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
)
ALIASES = {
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
    key = next((k for k in reversed(metric.split(".")) if not k.isdigit()), "")
    if key in {"priced_subtotal", "total_cost", "unit_cost", "lifecycle_pv", "target_margin"}:
        return result.get("currency")
    if key in {"mean", "pooled_within_sigma", "overall_sigma"} and "unit" in result:
        return result["unit"]
    if key in ("vertices","triangles","shells","sheets","rules_checked"):
        return "count"
    if key.endswith("_count") or key in ("verification_failures", "unresolved_tasks"):
        return "count"
    if key.endswith("_ratio") or key in (
        "predicted_survival",
        "demonstrated_lower_bound",
        "Cp",
        "Cpk",
        "Pp",
        "Ppk",
        "bite_margin",
    ):
        return "1"
    for u in ("L_min",) + SUFFIXES:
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
