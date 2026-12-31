"""Dimensioned interval screening and optional uniform process sampling for design studies."""

import ast
import json
from collections import deque
from decimal import Decimal, localcontext
from fractions import Fraction as F
import math
import numpy as np
from caseio import check, count, fields, run, scalar
from dfx_common import rows, txt, unique, lower_bound, output
from engineering_math import name, qty, tree, FORMULA_CONTEXT


def dimension(label):
    """Use absolute scales only. Ratio arithmetic uses the registry's decimal scale."""
    with localcontext(FORMULA_CONTEXT):
        q = qty(1, label).to_base_units()
    check(
        qty(0, label).to_base_units().magnitude == 0 and q.magnitude > 0,
        "use multiplicative units or temperature differences",
    )
    return q.units, F(q.magnitude)


def bounded(a, b):
    check(
        max(v.numerator.bit_length() + v.denominator.bit_length() for v in (a, b)) < 16384,
        "simplify extreme interval powers",
    )
    return a, b


def product(x, y):
    values = [a * b for a in x for b in y]
    return bounded(min(values), max(values))


def power(pair, n):
    a, b = pair
    ends = (a**n, b**n)
    lo = F(0) if n % 2 == 0 and a <= 0 <= b else min(ends)
    return bounded(lo, max(ends))


def precise_tree(expr):
    tree(expr)  # Check the formula size. Never modify the shared cached tree.
    node = ast.parse(expr, mode="eval").body
    for part in ast.walk(node):
        if isinstance(part, ast.Constant) and type(part.value) is float:
            part.literal = ast.get_source_segment(expr, part)
            check(
                part.value != 0 or Decimal(part.literal).is_zero(), "underflowing interval literal"
            )
            if part.value == 0:
                part.literal = "0"
    return node


def evaluate(node, env):
    """Carry interval bounds, the nominal point and the same joint draws through one AST."""
    if isinstance(node, ast.Name):
        check(node.id in env, "unknown variation input " + node.id)
        return env[node.id]
    if isinstance(node, ast.Constant):
        v = F(getattr(node, "literal", str(scalar(node.value))))
        bounded(v, v)
        return dimension("1")[0], (v, v), v, float(v)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        unit, (a, b), v, s = evaluate(node.operand, env)
        return (unit, (-b, -a), -v, -s) if isinstance(node.op, ast.USub) else (unit, (a, b), v, s)
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "abs"
        and len(node.args) == 1
        and not node.keywords
    ):
        u, (a, b), v, s = evaluate(node.args[0], env)
        return (
            u,
            (F(0) if a <= 0 <= b else min(abs(a), abs(b)), max(abs(a), abs(b))),
            abs(v),
            abs(s),
        )
    check(
        isinstance(node, ast.BinOp), "variation accepts +, -, *, /, positive integer powers and abs"
    )
    u, x, v, s = evaluate(node.left, env)
    op = node.op
    if isinstance(op, ast.Pow):
        check(isinstance(node.right, ast.Constant), "use literal integer powers")
        n = count(node.right.value, 1, 8)
        return u**n, power(x, n), v**n, s**n
    w, y, z, t = evaluate(node.right, env)
    if isinstance(op, (ast.Add, ast.Sub)):
        check(u == w, "incompatible variation terms")
        if isinstance(op, ast.Add):
            return u, bounded(x[0] + y[0], x[1] + y[1]), v + z, s + t
        return u, bounded(x[0] - y[1], x[1] - y[0]), v - z, s - t
    if isinstance(op, ast.Mult):
        return u * w, product(x, y), v * z, s * t
    check(isinstance(op, ast.Div), "unsupported variation operation")
    check(not y[0] <= 0 <= y[1], "denominator range includes zero")
    return u / w, product(x, (1 / y[1], 1 / y[0])), v / z, s / t


def outward(x, direction):
    # Preserve exact decimal endpoints. Never round an enclosing bound inward.
    v = scalar(float(x))
    if (F(str(v)) - x) * direction < 0:
        v = math.nextafter(v, math.inf * direction)
    return scalar(v)


def enclose(node, env, active, scales, scale, lower, upper, budget):
    """Split only ambiguous boxes. All accepted leaves together must cover the root."""

    def outside(a, b):
        return (lower is not None and a < lower) or (upper is not None and b > upper)

    box = {k: env[k][1] for k in sorted(active)}
    widths = {k: b - a for k, (a, b) in box.items() if b > a}

    def values(cell, point):
        e = {k: (env[k][0], bounds, point[k], float(point[k])) for k, bounds in cell.items()}
        _, (a, b), v, _ = evaluate(node, e)
        return (a / scale, b / scale), v / scale

    nominal = {k: env[k][2] for k in box}
    original, v = values(box, nominal)

    def witness(point, v):
        return json.dumps(
            dict(inputs={k: str(x / scales[k]) for k, x in point.items()}, value=str(v)),
            sort_keys=True,
        )

    if outside(v, v):
        return original, "VIOLATION", 1, witness(nominal, v)
    pending = deque([box])
    created = 1
    used = 0
    bounds = []
    unresolved = False
    while pending:
        cell = pending.popleft()
        used += 1
        center = {k: (a + b) / 2 for k, (a, b) in cell.items()}
        (a, b), mid = values(cell, center)
        if outside(a, b):
            if outside(mid, mid):
                return original, "VIOLATION", used, witness(center, mid)
            if used == 1:
                for side in (0, 1):
                    corner = {k: pair[side] for k, pair in cell.items()}
                    _, v = values(cell, corner)
                    if outside(v, v):
                        return original, "VIOLATION", used, witness(corner, v)
            if widths and created + 2 <= budget:
                k = max(widths, key=lambda key: (cell[key][1] - cell[key][0]) / widths[key])
                pending.extend(
                    (cell | {k: (cell[k][0], center[k])}, cell | {k: (center[k], cell[k][1])})
                )
                created += 2
                continue
            unresolved = True
        bounds.append((a, b))
    enclosing = (min(p[0] for p in bounds), max(p[1] for p in bounds))
    return enclosing, "UNRESOLVED" if unresolved else "BOUNDED", used, ""


def solve(c, out, base):
    fields(c, "basis inputs responses", "sampling refinement")
    txt(c["basis"])
    variables = c["inputs"]
    check(isinstance(variables, dict) and 1 <= len(variables) <= 32, "use 1 to 32 named inputs")
    specs = rows(c["responses"])
    check(len(specs) <= 32, "split response groups larger than 32")
    refinement = c.get("refinement", {})
    fields(refinement, "", "max_boxes")
    budget = count(refinement.get("max_boxes", 255), 1, 8191)
    check(budget * len(specs) <= 65536, "split large interval studies")
    scales = {}
    n = 0
    if "sampling" in c:
        sampling = c["sampling"]
        fields(sampling, "distribution samples seed confidence")
        check(
            sampling["distribution"] == "independent_uniform", "only independent uniform sampling"
        )
        n = count(sampling["samples"], 100, 200000)
        seed = count(sampling["seed"], 0, 2**32 - 1)
        confidence = scalar(sampling["confidence"], 0, 1)
        rng = np.random.Generator(np.random.PCG64(seed))
    env = {}
    for k in sorted(variables):
        check(k != "abs", "reserved variation name")
        spec = variables[k]
        fields(spec, "unit nominal low high")
        u, scale = dimension(spec["unit"])
        scales[k] = scale
        lo, v, hi = (F(str(scalar(spec[key]))) * scale for key in ("low", "nominal", "high"))
        check(lo <= v <= hi, "nominal outside bounds for " + k)
        draws = rng.uniform(float(lo), float(hi), n) if n and hi > lo else float(v)
        env[name(k)] = (u, (lo, hi), v, draws)
    seen = set()
    used = set()
    results = {}
    sensitivities = []
    failed = []
    outside = np.zeros(n, dtype=bool)
    for spec in specs:
        fields(spec, "id expr unit", "min max")
        key = name(unique(spec["id"], seen))
        node = precise_tree(spec["expr"])
        active = {
            item.id for item in ast.walk(node) if isinstance(item, ast.Name) and item.id in env
        }
        check(active, "a response must use at least one declared input")
        used.update(active)
        unit, scale = dimension(spec["unit"])
        with np.errstate(over="raise", divide="raise", invalid="raise"):
            actual, (lo, hi), v, samples = evaluate(node, env)
        check(actual == unit, "wrong variation output unit for " + key)
        lo, hi, v = lo / scale, hi / scale, v / scale
        lower = F(str(scalar(spec["min"]))) if "min" in spec else None
        upper = F(str(scalar(spec["max"]))) if "max" in spec else None
        check(lower is not None or upper is not None, "give a lower or upper limit")
        check(lower is None or upper is None or lower <= upper, "reversed response limits")
        proof = {}
        if "refinement" in c:
            (lo, hi), state, boxes, witness = enclose(
                node, env, active, scales, scale, lower, upper, budget
            )
            proof = dict(classification=state, boxes=boxes, witness=witness)
        gaps = []
        if lower is not None:
            gaps.append(lo - lower)
        if upper is not None:
            gaps.append(upper - hi)
        reserve = min(gaps)
        if reserve < 0:
            failed.append(key + " " + proof.get("classification", "bounds outside limits"))
        result = dict(
            id=key,
            unit=spec["unit"],
            nominal=float(v),
            lower=outward(lo, -1),
            upper=outward(hi, 1),
            margin=outward(reserve, -1),
            passed=reserve >= 0,
            **proof,
        )
        spans = []
        for k in sorted(active):
            fixed = {
                j: (u, b if j == k else (nom, nom), nom, float(nom))
                for j, (u, b, nom, _) in env.items()
            }
            a, b = evaluate(node, fixed)[1]
            spans.append(
                dict(response=key, input=k, span=outward((b - a) / scale, 1), unit=spec["unit"])
            )
        spans.sort(key=lambda r: -r["span"])
        sensitivities.extend(spans)
        result["largest_span_input"] = spans[0]["input"] if spans[0]["span"] else None
        if n:
            values = np.broadcast_to(samples / float(scale), (n,))
            check(np.isfinite(values).all(), "nonfinite process samples")
            # Exact constant rows can otherwise be misclassified at a decimal limit.
            if lo == hi:
                values = np.full(n, float(lo))
                mask = np.full(n, reserve < 0)
            else:
                mask = (values < spec.get("min", -np.inf)) | (values > spec.get("max", np.inf))
            outside |= mask
            result.update(
                outside=int(mask.sum()),
                p05=float(np.quantile(values, 0.05)),
                p95=float(np.quantile(values, 0.95)),
            )
        results[key] = result
    check(used == env.keys(), "unused variation inputs " + str(sorted(env.keys() - used)))
    result = dict(
        responses=results,
        sensitivity=sensitivities,
        failed=failed,
        verification_failures=len(failed),
        status="REVIEW_REQUIRED" if failed else "BOUNDED",
        scope="Interval enclosure. Repeated variables can widen bounds. Sampling estimates conditional yield only. No process capability or reliability certification.",
    )
    if n:
        ok = n - int(outside.sum())
        result.update(
            samples=n,
            seed=seed,
            confidence=confidence,
            pass_ratio=ok / n,
            lower_pass_ratio=lower_bound(ok, n, confidence),
        )
    if out is not None:
        output(out, "bounds.csv", list(results.values()))
        output(out, "sensitivity.csv", sensitivities)
    return result


if __name__ == "__main__":
    run(solve)
