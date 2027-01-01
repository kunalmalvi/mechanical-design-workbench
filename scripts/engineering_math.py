"""Small dimensioned expression language shared by design studies. No Python execution."""

import ast
import math
import operator
import re
from decimal import Context, Decimal, localcontext
from functools import lru_cache
from pathlib import Path
import pint

from caseio import check, fields, scalar
from units import ALIASES

# Decimal magnitudes and scale factors preserve decimal engineering inputs
# through formula arithmetic. Native solvers and reported quantities use floats.
FORMULA_CONTEXT = Context(prec=34)
with localcontext(FORMULA_CONTEXT):
    U = pint.UnitRegistry(non_int_type=Decimal)
for currency in ("INR", "EUR", "USD", "GBP", "JPY"):
    U.define(currency + " = [currency_" + currency + "]")
OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}


def name(s):
    check(
        isinstance(s, str)
        and re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,62}", s)
        and s != "pi"
        and not re.fullmatch(r"(?i:con|prn|aux|nul|com[1-9]|lpt[1-9])", s),
        f"invalid name {s}",
    )
    return s


def resources(c, base):
    paths = {}
    for key, path in c.get("resources", {}).items():
        name(key)
        raw = Path(path)
        check(
            not raw.is_absolute()
            and ".." not in raw.parts
            and raw.suffix.lower() in (".step", ".stp"),
            "relative STEP file required",
        )
        f = (base / raw).resolve()
        check(f.is_relative_to(base.resolve()) and f.is_file(), "missing or external CAD input")
        paths[key] = f
    return paths


@lru_cache(maxsize=512)
def unit(s):
    check(
        isinstance(s, str)
        and 0 < len(s) <= 52
        and (s in ALIASES or re.fullmatch(r"[a-zA-Z0-9_*/.^ ()%-]+", s)),
        "invalid unit",
    )
    check(not re.search(r"\d{3}|\*\*", s), "use small exponents with ^")
    return U.Unit(ALIASES.get(s, s))


def qty(value, u):
    return U.Quantity(Decimal(str(scalar(value))), unit(u))


def converted(x, u):
    with localcontext(FORMULA_CONTEXT):
        return x.to(unit(u))


def report_number(value):
    """Check that conversion for a solver or JSON cannot erase a nonzero sign."""
    result = scalar(float(value))
    check(result != 0 or value == 0, "value underflows the numeric output range")
    return result


def number(x, u):
    return report_number(converted(x, u).magnitude)


def margin_to_limit(actual, limit, op, uncertainty=0):
    check(op in (">=", "<="), "unknown comparison")
    with localcontext(FORMULA_CONTEXT):
        delta = Decimal(str(actual)) - Decimal(str(limit))
        check(scalar(uncertainty) >= 0, "negative uncertainty")
        return report_number((delta if op == ">=" else -delta) - Decimal(str(uncertainty)))


def bind(env, k, v):
    check(name(k) not in env, "redefined variable " + k)
    report_number(v.magnitude)
    env[k] = v


@lru_cache(maxsize=1024)
def tree(expr):
    check(isinstance(expr, str) and len(expr) <= 450, "expected short expression")
    t = ast.parse(expr, mode="eval")
    check(len(list(ast.walk(t))) <= 120, "split long expression into named steps")
    return t.body


def calc(expr, env):
    def literal(n):
        value = scalar(n.value)
        # Preserve the spelling of decimal literals before the AST float rounds them.
        if type(value) is float:
            value = Decimal(ast.get_source_segment(expr, n))
            report_number(value)
        return Decimal(value)

    def visit(n):
        if isinstance(n, ast.Name):
            if n.id == "pi":
                return qty(math.pi, "1")
            check(n.id in env, "unbound input " + n.id)
            return env[n.id]
        if isinstance(n, ast.Constant):
            return U.Quantity(literal(n), unit("1"))
        if isinstance(n, ast.UnaryOp) and type(n.op) in (ast.USub, ast.UAdd):
            return visit(n.operand) * (-1 if isinstance(n.op, ast.USub) else 1)
        if isinstance(n, ast.BinOp):
            if isinstance(n.op, ast.Pow):
                check(
                    isinstance(n.right, ast.Constant) and abs(literal(n.right)) <= 12,
                    "use a small literal power",
                )
                return visit(n.left) ** literal(n.right)
            if type(n.op) in OPS:
                return OPS[type(n.op)](visit(n.left), visit(n.right))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and not n.keywords:
            f = n.func.id
            args = [visit(a) for a in n.args]
            if f in ("min", "max") and args:
                return (min if f == "min" else max)(args)
            if len(args) == 1:
                x = args[0]
                if f == "abs":
                    return abs(x)
                if f == "sqrt":
                    return x ** Decimal("0.5")
                if f in ("sin", "cos", "tan", "exp", "log"):
                    return qty(
                        getattr(math, f)(number(x, "rad" if f in ("sin", "cos", "tan") else "1")),
                        "1",
                    )
        raise ValueError("unsupported expression " + expr)

    try:
        with localcontext(FORMULA_CONTEXT):
            v = visit(tree(expr))
        report_number(v.magnitude)
        return v
    except Exception as exc:
        raise ValueError(f"cannot evaluate {expr!r} ({exc})") from exc


def resolve(obj, env, target=""):
    if isinstance(obj, list):
        if target == "links" and all(isinstance(row, list) for row in obj):
            return [
                [
                    resolve(value, env, "conductance_W_K" if i == 2 else "")
                    for i, value in enumerate(row)
                ]
                for row in obj
            ]
        if target == "curve_MPa_cycles":
            return [
                [
                    resolve(value, env, "amplitude_MPa" if i == 0 else "life_ratio")
                    for i, value in enumerate(row)
                ]
                for row in obj
            ]
        if target == "forces_s_N":
            return [
                [
                    resolve(value, env, "time_s" if i == 0 else "load_N")
                    for i, value in enumerate(row)
                ]
                for row in obj
            ]
        if target == "poses":
            return [
                [
                    resolve(value, env, "angle_deg" if i == 3 else "offset_mm")
                    for i, value in enumerate(row)
                ]
                for row in obj
            ]
        return [resolve(v, env, target) for v in obj]
    if isinstance(obj, dict):
        if target == "material" and "grade_index" in obj:
            from dfx_common import rows, txt

            fields(obj, "grade_index grades")
            index = scalar(resolve(obj["grade_index"], env, "grade_index"))
            names = [txt(x) for x in rows(obj["grades"])]
            check(len({n.casefold() for n in names}) == len(names), "duplicate material grade")
            check(index == int(index) and 1 <= index <= len(names), "invalid material index")
            return names[int(index) - 1]
        if target == "batch" and "price_per_kg" in obj:
            currency = obj["currency"]
            result = {}
            for k, v in obj.items():
                if isinstance(v, dict) and k in ("price_per_kg", "rate_per_h", "edge_price"):
                    suffix = {"price_per_kg": "/kg", "rate_per_h": "/h", "edge_price": ""}[k]
                    fields(v, "calc unit")
                    check(unit(v["unit"]) == unit(currency + suffix), "wrong boring cost unit for " + k)
                    result[k] = number(calc(v["calc"], env), v["unit"])
                else:
                    result[k] = resolve(v, env, k)
            return result
        if target == "costing" and "shaft_per_kg" in obj:
            currency = obj["currency"]
            result = {}
            for k, v in obj.items():
                if isinstance(v, dict) and k in ("shaft_per_kg", "gear_per_kg", "fixed_cost"):
                    native = currency if k == "fixed_cost" else currency + "/kg"
                    fields(v, "calc unit")
                    check(unit(v["unit"]) == unit(native), "wrong drive cost unit for " + k)
                    result[k] = number(calc(v["calc"], env), native)
                else:
                    result[k] = v
            return result
        if "calc" in obj:
            fields(obj, "calc unit")
            from units import unit_of

            native = {
                "rpm": "rpm",
                "teeth": "1",
                "lewis_factor": "1",
                "root_factor": "1",
                "nut_factor":"1",
                "grade_index": "1",
                "feed_mm_rev": "mm",
                "speed_m_min": "m/min",
                "max_feed_mm_min": "mm/min",
                "fixture_um_N": "um/N",
                "extra_ra_um": "um",
                "good_units": "1",
                "ppm_K": "ppm/K",
                "ra_limit_um": "um",
                "ra_process_max_um": "um",
                "ra_uncertainty_um": "um",
                "ra_um": "um",
                "bore_ppm_K":"ppm/K",
                "shaft_ppm_K":"ppm/K",
                "axis": "1",
                "direction": "1",
                "steps": "1",
                "turns": "1",
                "min_condition_ratio": "1",
                "efficiency": "1",
                "ratio": "1",
                "nu": "1",
                "relaxation": "1",
                "lever_fraction": "1",
                "friction_min": "1",
                "fatigue_factor": "1",
                "pressure_factor": "1",
                "bite_mu": "1",
            }.get(target) or unit_of(target, {})
            check(not native or unit(native) == unit(obj["unit"]), "wrong input unit for " + target)
            return number(calc(obj["calc"], env), obj["unit"])
        return {k: resolve(v, env, k) for k, v in obj.items()}
    return obj
