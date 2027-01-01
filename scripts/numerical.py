"""Keep estimated solver sensitivity separate from user-specified physical uncertainty."""

from decimal import Decimal, localcontext
from fractions import Fraction
from engineering_math import FORMULA_CONTEXT
from requirement_review import inputs, references
from variation import evaluate, dimension, outward, precise_tree


def radius(spec, env, errors):
    """Enclose supported expressions, taking the larger distance to the nominal result."""
    node = precise_tree(spec["expr"])
    keys = inputs(node)
    if not any(errors.get(k, 0) for k in keys):
        return 0
    intervals = {}
    with localcontext(FORMULA_CONTEXT):
        for k in keys:
            q = env[k]
            # Solver aliases carry native, multiplicative units.
            base = q.to_base_units()
            nominal = Fraction(base.magnitude)
            spread = Fraction(0)
            if errors.get(k, 0):
                factor = (q.__class__(Decimal(1), q.units)).to_base_units()
                spread = Fraction(str(errors[k])) * Fraction(factor.magnitude)
            intervals[k] = (
                base.units,
                (nominal - spread, nominal + spread),
                nominal,
                float(nominal),
            )
        u, scale = dimension(spec["unit"])
        unit, (lo, hi), v, _ = evaluate(node, intervals)
        if u != unit:
            raise ValueError("incompatible numerical allowance units")
        return outward(max(v - lo, hi - v) / scale, 1)


class Guard:
    def __init__(self, records, candidate, phase, load, repeat):
        self.rows = records.model_checks
        self.context = dict(
            candidate=candidate,
            phase=phase,
            load=load,
            scenario="repeat" if repeat else "baseline",
            kind="numerical",
        )
        self.repeat = repeat
        self.errors = {}

    def record(self, key, reason="", **details):
        if not self.repeat or reason:
            self.rows.append(
                dict(self.context, id=key, passed=not reason, reason=reason, **details)
            )

    def compare(self, key, margin, error, unit):
        if error:
            self.record(
                key,
                "NUMERICAL_LIMIT_OVERLAP" if abs(margin) <= error else "",
                margin=margin,
                numerical_allowance=error,
                unit=unit,
            )

    def adapter(self, a, r, ratings):
        key = a["id"]
        if any(self.errors.get(k, 0) for k in references([a["case"], a.get("capacities", {})])):
            self.record(key, "UNPROPAGATED_SOLVER_INPUT")
        if a["solver"] in ("dynamics", "convergence") and r["verification_failures"]:
            self.record(key, "NUMERICALLY_UNRESOLVED", detail=", ".join(r["failed"]))
        if a["solver"] == "member" and r.get("fea_status") == "UNRESOLVED":
            self.record(key, "NUMERICALLY_UNRESOLVED", detail=", ".join(r["failed"]))
        if a["solver"] == "variation":
            for response in r["responses"].values():
                if response.get("classification") == "UNRESOLVED":
                    self.record(key + "." + response["id"], "UNRESOLVED_RANGE")
        errors = r.get("numerical_allowances", {})
        if a["solver"] == "drivetrain":
            for shaft in r["shafts"]:
                label = key + "." + shaft["shaft"]
                if shaft["refinement_ratio"] > 1:
                    self.record(label, "NUMERICALLY_UNRESOLVED", detail="first bending mode")
                self.compare(
                    label + ".critical_ratio",
                    1 - shaft["critical_ratio"],
                    shaft["critical_allowance"],
                    "1",
                )
        if a["solver"] == "rotor":
            if r["refinement_ratio"] > 1:
                self.record(key, "NUMERICALLY_UNRESOLVED", detail="first bending mode")
            self.compare(
                key + ".critical_ratio", 1 - r["critical_ratio"], errors.get("critical_ratio"), "1"
            )
        if a["solver"] == "member" and "buckling_ratio" in errors:
            self.compare(
                key + ".buckling_ratio", 1 - r["buckling_ratio"], errors["buckling_ratio"], "1"
            )
        for rating in ratings:
            path = rating["metric"]
            self.compare(key + "." + path, rating["margin"], errors.get(path), rating["unit"])
        for alias, (path, _) in a["read"].items():
            if path in errors:
                self.errors[alias] = errors[path]

    def estimate(self, spec, env):
        if not self.errors:
            return 0
        try:
            return radius(spec, env, self.errors)
        except (ValueError, ArithmeticError):
            self.record(spec["id"], "UNSUPPORTED_NUMERICAL_EXPRESSION")
            return 0
