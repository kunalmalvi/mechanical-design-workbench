"""Conservative checks on design requirements. Never infer an equipment rating from a name."""

import ast
from collections import defaultdict
from decimal import Decimal, localcontext
from fractions import Fraction
from graphlib import CycleError, TopologicalSorter

from caseio import check, fields
from dfx_common import txt
from engineering_math import (
    FORMULA_CONTEXT,
    U,
    calc,
    converted,
    name,
    qty,
    report_number,
    tree,
    unit,
)


def parse(expr):
    try:
        return tree(expr)
    except SyntaxError as exc:
        raise ValueError("invalid requirement expression " + str(expr)) from exc


def inputs(node):
    calls = {n.func for n in ast.walk(node) if isinstance(n, ast.Call)}
    return {
        n.id for n in ast.walk(node) if isinstance(n, ast.Name) and n not in calls and n.id != "pi"
    }


def references(obj):
    """Only calc fields are evaluated by the design resolver. Solver expressions are private."""
    if isinstance(obj, dict):
        if "calc" in obj:
            yield from inputs(parse(obj["calc"]))
        else:
            for value in obj.values():
                yield from references(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from references(value)


def validate_intent(r):
    if "intent" in r:
        item = r["intent"]
        fields(item, "input direction basis")
        name(item["input"])
        check(item["direction"] in ("minimum", "maximum"), "use minimum or maximum for intent")
        txt(item["basis"])


def aliases(spec):
    return {
        key: a["id"] + "." + metric
        for a in spec.get("analyses", [])
        for key, (metric, _) in a["read"].items()
    }


def identities(c):
    """Simple copies retain identity through renaming and unit conversion."""
    result = {}
    for key, (expr, _) in c.get("definitions", {}).items():
        node = parse(expr)
        if isinstance(node, ast.Name) and node.id != "pi":
            result[key] = result.get(node.id, node.id)
    return result


def literal(expr, n):
    if type(n.value) is int:
        return Fraction(n.value)
    check(type(n.value) is float, "numeric literal required")
    value = Decimal(ast.get_source_segment(expr, n))
    report_number(value)
    return Fraction(value)


def canonical(expr, n, sources):
    """Keep decimal spelling precision and identify two names for one measurement."""
    if isinstance(n, ast.Name):
        return ("name", sources.get(n.id, n.id))
    if isinstance(n, ast.Constant):
        return ("value", literal(expr, n))
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and not n.keywords:
        return ("call", n.func.id, tuple(canonical(expr, v, sources) for v in n.args))
    if isinstance(n, (ast.UnaryOp, ast.BinOp)):
        return (
            type(n.op).__name__,
            *(
                canonical(expr, v, sources)
                for v in ast.iter_child_nodes(n)
                if isinstance(v, ast.expr)
            ),
        )
    raise ValueError("unsupported expression " + expr)


def affine(key):
    """Exact dimensionless scales and offsets over opaque terms. Never add unlike unit magnitudes."""
    op = key[0]
    if op == "value":
        return {}, key[1]
    if op in ("UAdd", "USub", "Mult", "Div", "Add", "Sub", "Pow"):
        left, b = affine(key[1])
        if op in ("UAdd", "USub"):
            return scaled(left, b, 1 if op == "UAdd" else -1)
        right, d = affine(key[2])
        if op in ("Add", "Sub"):
            sign = 1 if op == "Add" else -1
            for term, k in right.items():
                left[term] = left.get(term, 0) + sign * k
            return {t: k for t, k in left.items() if k}, b + sign * d
        if op == "Mult":
            if not left:
                return scaled(right, d, b)
            if not right:
                return scaled(left, b, d)
        if op == "Div":
            if not right and d:
                return scaled(left, b, 1 / d)
            if key[1] == key[2]:
                return {}, Fraction(1)
        if op == "Pow" and not right:
            if d == 0:
                return {}, Fraction(1)
            if d == 1:
                return left, b
    return {key: Fraction(1)}, Fraction(0)


def scaled(terms, offset, k):
    return {t: v * k for t, v in terms.items() if k}, offset * k


def symbols(term):
    if term[0] == "name":
        return {term[1]}
    children = term[2] if term[0] == "call" else term[1:]
    return {s for v in children if isinstance(v, tuple) for s in symbols(v)}


def sign(term, target, fixed):
    """Return a proven partial direction or None. No division by a presumed positive variable."""
    if target not in symbols(term):
        return 0
    if term == ("name", target):
        return 1
    op = term[0]
    if op in ("Mult", "Div"):
        x, y = term[1:]
        if op == "Mult" and target in symbols(y):
            x, y = y, x
        if y[0] == "name" and y[1] in fixed and y[1] != target:
            v = fixed[y[1]]
            if not v:
                return 0 if op == "Mult" else None
            slope = direction(affine(x)[0], target, fixed)
            return None if slope is None else slope * (1 if v > 0 else -1)
    return None


def direction(terms, target, fixed):
    signs = set()
    for term, k in terms.items():
        v = sign(term, target, fixed)
        if v is None:
            return None
        if v:
            signs.add(v * (1 if k > 0 else -1))
    if len(signs) > 1:
        return None
    return next(iter(signs), 0)


def interval(r, key):
    """Compare inclusive bounds on identical expressions, including positive/negative scaling."""
    terms, b = affine(key)
    scale = Fraction(1)
    identity = key
    if len(terms) == 1:
        ((term, k),) = terms.items()
        if not b or unit(r["unit"]) == unit("1"):
            identity, scale = term, k
        else:
            b = 0
    else:
        b = 0
    lower = r["op"] == ">="
    bound = Fraction(str(r.get("uncertainty", {}).get("bound", 0)))
    v = (Fraction(str(r["limit"])) + (bound if lower else -bound) - b) / scale
    with localcontext(FORMULA_CONTEXT):
        physical = U.Quantity(
            Decimal(v.numerator) / Decimal(v.denominator), unit(r["unit"])
        ).to_base_units()
    return (identity, str(physical.units)), lower == (scale > 0), physical.magnitude


class Review:
    def __init__(self, c):
        self.c = c
        self.copies = identities(c)
        self.holds = []
        self.items = []
        self.requirements = []
        self.dependencies = {}
        self.bounds = defaultdict(dict)
        self.nominal = []

    def hold(self, code, owner, message):
        record = dict(code=code, phase=self.phase, id=owner, message=message)
        if record not in self.holds:
            self.holds.append(record)

    def sources(self, names, owner):
        direct = []
        for key in sorted(names):
            if key in self.names:
                direct.append(self.names[key])
            elif key in self.pending:
                self.hold(
                    "FORWARD_REFERENCE", owner, "Input is used before it is available: " + key
                )
                direct.append(self.pending[key])
            elif any(key.startswith(choice["id"] + "_") for choice in self.c.get("choices", [])):
                direct.append("catalogue." + key)
            else:
                self.hold("UNBOUND_INPUT", owner, "Missing input in this phase: " + key)
        return sorted(set(direct))

    def closure(self, roots):
        seen = set()
        pending = list(roots)
        while pending:
            key = pending.pop()
            if key not in seen:
                seen.add(key)
                pending.extend(self.dependencies.get(key, ()))
        return sorted(seen)

    def bind(self, key, source):
        name(key)
        if key in self.names:
            self.hold("DUPLICATE_INPUT", key, "Ambiguous binding for " + key)
        self.names[key] = source

    def globals(self):
        self.phase = "definitions"
        self.names = {}
        c = self.c
        for kind in ("constant", "parameter"):
            for key in c[kind + "s"]:
                self.bind(key, kind + "." + key)
        if "redesign" in c:
            self.bind("editPenalty", "redesign.editPenalty")
            self.dependencies["redesign.editPenalty"] = [
                "parameter." + s for s in sorted(c["redesign"]["adjustable"])
            ]
        definitions = c.get("definitions", {})
        self.pending = {k: "definition." + k for k in definitions}
        for k, (expr, _) in definitions.items():
            source = self.pending[k]
            self.dependencies[source] = self.sources(inputs(parse(expr)), k)
            self.bind(k, source)
        if "assembly" in c:
            self.dependencies["assembly"] = self.sources(references(c["assembly"]), "assembly")
        for key in next(iter(c["loads"].values())):
            self.bind(key, "load." + key)

    def check_interval(self, r, key):
        identity, lower, value = interval(r, key)
        bounds = self.bounds[identity]
        if lower not in bounds or (value > bounds[lower][0] if lower else value < bounds[lower][0]):
            bounds[lower] = (value, r["id"])
        if len(bounds) == 2 and bounds[True][0] > bounds[False][0]:
            self.hold(
                "CONFLICTING_LIMITS",
                r["id"],
                "No overlap after allowances between "
                + bounds[True][1]
                + " and "
                + bounds[False][1],
            )

    def criterion(self, r, metrics, used, referenced, indirect, minima, pending):
        rid = r["id"]
        if "uncertainty" not in r:
            self.nominal.append(rid)
        expr = r["expr"]
        node = parse(expr)
        names = inputs(node)
        direct = self.sources(names, rid)
        owner = "requirement." + self.phase + "." + rid
        self.dependencies[owner] = direct
        trace = self.closure(direct)
        indirect.update(set(trace).intersection(metrics.values()) - set(direct))
        bindings = self.names.copy()
        for k, original in self.copies.items():
            bindings[k] = self.names.get(original, original)
        key = canonical(expr, node, bindings)
        terms, _ = affine(key)
        self.check_interval(r, key)
        intent = r.get("intent", {})
        if intent and intent["input"] not in names:
            self.hold("INTENT_MISMATCH", rid, "Intent must name a direct input to this formula.")
        if not names:
            self.hold("NO_INPUT", rid, "This criterion has no engineering input.")
        directions = {}
        fixed = {"constant." + k: v[0] for k, v in self.c["constants"].items()}
        for k in sorted(names):
            source = bindings.get(k, k)
            v = direction(terms, source, fixed)
            effect = (
                "unresolved"
                if v is None
                else "cancelled"
                if not v
                else "maximum"
                if (v > 0) == (r["op"] == "<=")
                else "minimum"
            )
            directions[k] = effect
            declared = intent.get("input") == k
            if v == 0:
                self.hold(
                    "CANCELLED_INPUT",
                    rid,
                    "Formula cancels " + k + ". Check the intended independent reference.",
                )
            if declared and intent["direction"] != effect:
                self.hold(
                    "INTENT_MISMATCH", rid, "Cannot establish the declared direction for " + k
                )
            if k in metrics:
                referenced.add(source)
                if effect == "maximum":
                    used.add(source)
                elif effect == "minimum":
                    minima.add(source)
                    if not declared:
                        pending.append((rid, source, k))
        self.requirements.append(
            dict(
                id=rid,
                phase=self.phase,
                expr=expr,
                op=r["op"],
                unit=r["unit"],
                limit=r["limit"],
                directions=directions,
                sources=trace,
                intent=intent,
            )
        )

    def rating(self, owner, path, specification):
        """A fixed magnitude capacity supplies both signed bounds. Defer variable ratings."""
        limit = specification["limit"]
        if isinstance(limit, dict):
            names = inputs(parse(limit["calc"]))
            if not names <= self.c["constants"].keys():
                return
            env = {k: qty(*self.c["constants"][k]) for k in names}
            limit = converted(calc(limit["calc"], env), specification["unit"]).magnitude
        for op, value in (("<=", limit), (">=", Decimal(str(limit)).copy_negate())):
            r = dict(specification, id=owner + "." + path, op=op, limit=value)
            self.check_interval(r, ("name", owner + "." + path))

    def stage(self, phase, spec, targets):
        self.phase = phase
        metrics = {k: phase + "." + path for k, path in aliases(spec).items()}
        self.pending = metrics
        for a in spec.get("analyses", []):
            owner = phase + "." + a["id"]
            if a["solver"] == "drivetrain":
                from drive_model import expand

                a = expand(a, self.c)
            refs = self.sources(references(a["case"]), a["id"])
            if (
                phase == "validation"
                and "assembly" in self.c
                and (
                    a["solver"] in {"solid", "modal", "sweep", "service", "articulation", "plate"}
                    or (a["solver"] == "convergence" and a["case"].get("solver") == "solid")
                    or (a["solver"] in ("member", "rotor") and "occurrence" in a["case"])
                    or (a["solver"] == "spur" and "occurrences" in a["case"])
                    or (a["solver"] == "loadpath" and "mounts" in self.c["assembly"])
                )
            ):
                refs.append("assembly")
            if a["solver"] == "drivetrain":
                refs.append("assembly")
            self.dependencies[owner] = refs
            for path, specification in a.get("capacities", {}).items():
                self.rating(owner, path, specification)
                limits = self.sources(references(specification["limit"]), a["id"])
                self.dependencies["capacity." + owner + "." + path] = limits
                if set(limits).intersection(metrics[k] for k in a["read"]):
                    self.hold(
                        "CIRCULAR_REFERENCE",
                        a["id"],
                        "A rating cannot use the same analysis as its demand.",
                    )
            for k in a["read"]:
                self.dependencies[metrics[k]] = [owner]
                self.bind(k, metrics[k])
        used, referenced, indirect, minima = set(), set(), set(), set()
        pending = []
        for r in spec["requirements"]:
            self.criterion(r, metrics, used, referenced, indirect, minima, pending)
        if phase == "screen":
            for o in self.c["objectives"]:
                self.dependencies["objective." + phase + "." + o["id"]] = self.sources(
                    inputs(parse(o["expr"])), o["id"]
                )
        for a in spec.get("analyses", []):
            prefix = phase + "." + a["id"] + "."

            def paths(group):
                return sorted({v[0] for v in a["read"].values() if prefix + v[0] in group})

            caps = sorted(a.get("capacities", {}))
            demands = set(targets(a))
            effective = paths(
                used
                | {
                    v
                    for v in minima
                    if v.removeprefix(prefix) not in demands or v.endswith(".final_error_m")
                }
            )
            missing = sorted(demands - set(effective) - set(caps))
            for rid, source, k in pending:
                if source in {prefix + p for p in missing} and not source.endswith(
                    ".final_error_m"
                ):
                    self.hold(
                        "REVERSED_DEMAND",
                        rid,
                        "This sets a floor on "
                        + k
                        + ". Supply an upper check or document an intentional minimum.",
                    )
            self.items.append(
                dict(
                    phase=phase,
                    id=a["id"],
                    solver=a["solver"],
                    capacity_checks=caps,
                    requirement_metrics=effective,
                    referenced_metrics=paths(referenced),
                    minimum_metrics=paths(minima),
                    indirect_metrics=paths(indirect),
                    open_metrics=missing,
                    no_direct_check=not (effective or caps),
                )
            )

    def analyze(self, targets):
        self.globals()
        common = self.names.copy()
        for phase in ("screen", "validation"):
            if phase in self.c:
                self.names = common.copy()
                self.stage(phase, self.c[phase], targets)
                from decision_integrity import inspect_phase

                inspect_phase(self, phase, common)
        try:
            TopologicalSorter(self.dependencies).prepare()
        except CycleError as e:
            self.phase = "dependencies"
            self.hold("CIRCULAR_REFERENCE", e.args[1][0], "Cycle: " + " -> ".join(e.args[1]))
        from model_integrity import connectivity

        return dict(
            integrity=connectivity(self),
            analyses=self.items,
            requirements=self.requirements,
            dependencies=self.dependencies,
            holds=self.holds,
            nominal_only=self.nominal,
            scope="Direct signed checks for listed demands only. Indirect or unresolved relationships and missing ratings require review. Solver inputs are possible dependencies, not measured sensitivities.",
        )


def held(coverage):
    return dict(status="REVIEW_REQUIRED", checked=False, selected=None, coverage=coverage)


def probe(r, env, groups, candidate, phase, load):
    """Vary one direct formula input at a time, keeping duplicate measurement names together."""
    expr = r["expr"]
    names = sorted(inputs(parse(expr)))
    seen = set()
    with localcontext(FORMULA_CONTEXT):
        nominal = converted(calc(expr, env), r["unit"]).magnitude
        for k in names:
            source = groups.get(k, k)
            if source in seen:
                continue
            seen.add(source)
            keys = [v for v in names if groups.get(v, v) == source]
            q = env[k]
            step = abs(q.magnitude) * Decimal("0.001") or Decimal("1e-6")
            values = []
            for signum in (-1, 1):
                trial = env.copy()
                try:
                    for alias in keys:
                        trial[alias] = U.Quantity(q.magnitude + signum * step, q.units).to(
                            env[alias].units
                        )
                    v = converted(calc(expr, trial), r["unit"]).magnitude
                    report_number(v)
                    values.append(v)
                except (ValueError, ArithmeticError):
                    values.append(None)
            low, high = values
            if None in values:
                response = "UNRESOLVED"
            elif low == nominal == high:
                response = "FLAT_LOCAL"
            elif low < nominal < high:
                response = "INCREASING"
            elif high < nominal < low:
                response = "DECREASING"
            else:
                response = "NON_MONOTONE_OR_BOUNDARY"
            yield dict(
                candidate=candidate,
                phase=phase,
                load=load,
                id=r["id"],
                input=" ".join(keys),
                input_unit=str(q.units),
                value=q.magnitude,
                step=step,
                unit=r["unit"],
                low=low,
                nominal=nominal,
                high=high,
                response=response,
            )


def diagnose(c, samples):
    for (phase, load), (candidate, env) in samples.items():
        spec = c[phase]
        groups = identities(c) | aliases(spec)
        for r in spec["requirements"]:
            yield from probe(r, env, groups, candidate, phase, load)


def trace_rows(coverage):
    for row in coverage["requirements"]:
        yield dict(
            phase=row["phase"],
            id=row["id"],
            expr=row["expr"],
            op=row["op"],
            limit=row["limit"],
            unit=row["unit"],
            directions=", ".join(k + " " + v for k, v in row["directions"].items()),
            sources=", ".join(row["sources"]),
            basis=row["intent"].get("basis", ""),
        )
