"""Independent comparisons, input validity and bounded lexicographic decisions."""

from decimal import Decimal, localcontext
from caseio import check, fields, scalar
from engineering_math import FORMULA_CONTEXT, calc, converted, margin_to_limit, report_number, unit
from requirement_review import affine, aliases, canonical, inputs, parse


def validate(item, category, c, targets):
    if category == "domains":
        fields(item, "id phase expr unit basis", "min max")
        check(
            item["phase"] in ("screen", "validation") and item["phase"] in c, "unknown domain phase"
        )
        unit(item["unit"])
        bounds = [scalar(item[k]) for k in ("min", "max") if k in item]
        check(bounds and bounds == sorted(bounds), "missing or inverted domain limits")
    else:
        fields(item, "id requirement expr tolerance basis")
        check(item["requirement"] in targets, "unknown reference requirement")
        check(scalar(item["tolerance"]) >= 0, "negative reference tolerance")
    parse(item["expr"])


def inspect_phase(review, phase, common):
    """A reference may use upstream physics but cannot reuse the target analysis."""
    spec = review.c.get("integrity", {})
    targets = {r["id"]: r for r in review.c[phase]["requirements"]}
    metrics = aliases(review.c[phase])
    for d in spec.get("domains", []):
        if d["phase"] != phase:
            continue
        for key in sorted(inputs(parse(d["expr"])) - common.keys()):
            if not any(key.startswith(ch["id"] + "_") for ch in review.c.get("choices", [])):
                review.hold("UNBOUND_INPUT", d["id"], "Domain needs a pre-analysis input: " + key)
    for b in spec.get("references", []):
        if b["requirement"] not in targets:
            continue
        target = targets[b["requirement"]]["expr"]
        expr = b["expr"]
        refs = review.sources(inputs(parse(expr)), b["id"])
        owners = {
            phase + "." + metrics[k].split(".")[0] for k in inputs(parse(target)) if k in metrics
        }
        bindings = review.copies | metrics
        terms, _ = affine(
            (
                "Sub",
                canonical(expr, parse(expr), bindings),
                canonical(target, parse(target), bindings),
            )
        )
        if not terms or owners.intersection(review.closure(refs)):
            review.hold(
                "DEPENDENT_REFERENCE",
                b["id"],
                "Use a separate calculation independent of the target analysis.",
            )


def domains(spec, phase, env, candidate, label, scenario):
    for d in spec.get("domains", []):
        if d["phase"] != phase:
            continue
        value = converted(calc(d["expr"], env), d["unit"]).magnitude
        report_number(value)
        passed = ("min" not in d or value >= Decimal(str(d["min"]))) and (
            "max" not in d or value <= Decimal(str(d["max"]))
        )
        yield dict(
            d,
            kind="domain",
            candidate=candidate,
            load=label,
            scenario=scenario,
            actual=value,
            passed=passed,
            reason="" if passed else "OUTSIDE_DOMAIN",
        )


def balance(b, env, common):
    left, right = [converted(calc(b[k], env), b["unit"]).magnitude for k in ("left", "right")]
    with localcontext(FORMULA_CONTEXT):
        delta = left - right
        report_number(delta)
        passed = abs(delta) <= Decimal(str(b["tolerance"]))
    return dict(
        b,
        **common,
        kind="balance",
        baseline=right,
        actual=left,
        delta=delta,
        passed=passed,
        reason="" if passed else "BALANCE_MISMATCH",
    )


def comparisons(
    c, phase, env, candidate, label, scenario, reason="", *, scores=None, blocked=False
):
    """Use measured values once. Absent outputs after a veto are never treated as agreement."""
    from design import score

    spec = c.get("integrity", {})
    if not spec.get("references") and not spec.get("balances"):
        return
    targets = {r["id"]: r for r in c.get(phase, {}).get("requirements", [])}
    common = dict(candidate=candidate, phase=phase, load=label, scenario=scenario)
    for b in spec.get("balances", []):
        if b["phase"] != phase:
            continue
        if blocked or (
            reason and not (inputs(parse(b["left"])) | inputs(parse(b["right"]))) <= env.keys()
        ):
            yield dict(b, **common, kind="balance", passed=None, reason="NOT_REACHED " + reason)
        else:
            yield balance(b, env, common)
    for b in spec.get("references", []):
        key = b["requirement"]
        if key not in targets:
            continue
        r = targets[key]
        row = dict(
            b,
            **common,
            kind="reference",
            unit=r["unit"],
            op=r["op"],
            limit=r["limit"],
            uncertainty=r.get("uncertainty", {}).get("bound", 0),
        )
        if blocked or (
            reason and not (inputs(parse(r["expr"])) | inputs(parse(b["expr"]))) <= env.keys()
        ):
            yield dict(row, passed=None, reason="NOT_REACHED " + reason)
            continue
        actual = scores[key] if scores is not None else score(r, env)
        baseline = score(row, env)
        args = (row["limit"], row["op"], row["uncertainty"])
        margin, expected = margin_to_limit(actual, *args), margin_to_limit(baseline, *args)
        with localcontext(FORMULA_CONTEXT):
            delta = actual - baseline
            report_number(delta)
            finding = ""
            if (margin >= 0) != (expected >= 0):
                finding = "FALSE_ACCEPTANCE" if margin >= 0 else "FALSE_REJECTION"
            elif abs(delta) > Decimal(str(b["tolerance"])):
                finding = "VALUE_MISMATCH"
        yield dict(
            row,
            actual=actual,
            baseline=baseline,
            delta=delta,
            margin=margin,
            reference_margin=expected,
            passed=not finding,
            reason=finding,
        )


class Ranking:
    """Worst-load costs are already signed for minimization. Compare ordered tuples in native units."""

    def __init__(self, objectives):
        self.objectives = objectives
        self.bounds = [Decimal(str(o.get("uncertainty", {}).get("bound", 0))) for o in objectives]
        self.declared = any(self.bounds)
        self.numerical = {}
        self.worst = None
        self.rivals = []
        self.separated = 0
        self.excluded = 0

    def allow(self, candidate, key, error):
        self.declared = True
        d = self.numerical.setdefault(candidate, {})
        d[key] = max(Decimal(str(error)), d.get(key, Decimal(0)))

    def interval(self, costs, row):
        # Endpoints must not round away a small gap between two decimal inputs.
        with localcontext(FORMULA_CONTEXT) as ctx:
            ctx.prec = 700
            errors = self.numerical.get(row.get("id"), {})
            bounds = [b + errors.get(o["id"], 0) for b, o in zip(self.bounds, self.objectives)]
            for key, value in errors.items():
                row["numerical_" + key] = str(value)
            low = [v - b for v, b in zip(costs, bounds)]
            high = [v + b for v, b in zip(costs, bounds)]
            if self.declared:
                for o, a, b in zip(self.objectives, low, high):
                    if o["sense"] == "max":
                        a, b = -b, -a
                    row["lower_" + o["id"]] = str(a)
                    row["upper_" + o["id"]] = str(b)
        return low, high

    def investigate(self, best, row):
        if self.worst is None:
            return True
        if not self.declared:
            row["comparison"] = "LATER_NOMINAL"
            return False
        if best > self.worst:
            row["comparison"] = "SEPARATED"
            self.separated += 1
            return False
        row["comparison"] = "POSSIBLE_TIE" if best == self.worst else "CAN_OVERTAKE"
        return True

    def summarize(self):
        state = (
            "NOT_DECLARED"
            if not self.declared
            else "NO_SELECTION"
            if self.worst is None
            else "AMBIGUOUS"
            if self.rivals
            else "SEPARATED"
            if self.separated or self.excluded
            else "NO_RIVAL"
        )
        return dict(
            state=state,
            rivals=self.rivals,
            separated=self.separated,
            excluded_after_overlap=self.excluded,
            bounds=[
                dict(id=o["id"], unit=o["unit"], sense=o["sense"], **o["uncertainty"])
                for o in self.objectives
                if "uncertainty" in o
            ],
        )
