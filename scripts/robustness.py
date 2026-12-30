"""Deterministic joint variations over physical inputs, with matched scenario evidence."""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, localcontext
from itertools import product
import json
import math

from caseio import check, count, fields, scalar
from dfx_common import rows, txt, unique
from engineering_math import (
    FORMULA_CONTEXT,
    bind,
    calc,
    converted,
    name,
    qty,
    report_number,
    resolve,
)
from redesign import axes


# Only independent numerical adapters with self-contained replayable outputs may be reused.
CACHEABLE = {"thermal", "process", "dynamics", "servo", "stepped_beam", "wireline", "stack", "flow"}
TABLES = ("conditions.csv", "scenarios.csv", "robustness.csv", "sensitivity.csv")


def key(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def unit_map(c):
    return {k: v[0] for k, v in c["parameters"].items()} | {
        k: v[1]
        for group in (c["constants"], next(iter(c["loads"].values())))
        for k, v in group.items()
    }


def perturb(value, change, fraction):
    """Offsets are differences. Scale only quantities with multiplicative units."""
    with localcontext(FORMULA_CONTEXT):
        if "scale" in change:
            result = value * (1 + fraction * (Decimal(str(change["scale"])) - 1))
        else:
            delta = qty(*change["add"]).to_base_units()
            result = (value.to_base_units() + delta * fraction).to(value.units)
        report_number(result.magnitude)
        return result


def validate_change(item, u):
    fields(item, "", "scale add")
    check(len(item) == 1, "specify one offset or scale per input")
    if "scale" in item:
        scalar(item["scale"])
        check(qty(0, u).to_base_units().magnitude == 0, "cannot scale an offset unit")
    else:
        add = rows(item["add"])
        check(len(add) == 2, "use [difference, unit]")
        check(qty(0, add[1]).to_base_units().magnitude == 0, "use a difference unit for an offset")
        check(qty(*add).is_compatible_with(qty(0, u)), "incompatible variation unit")
    return perturb(qty(1, u), item, Decimal(1)).magnitude


@dataclass
class Point:
    base: str
    levels: tuple
    changes: dict


class Grid:
    def __init__(self, c):
        self.c = c
        self.points = {}
        self.conditions = []
        self.factors = []
        self.targets = set()
        self.plan = {}
        if "robustness" not in c:
            self.points = {label: Point(label, (), {}) for label in c["loads"]}
            return
        spec = c["robustness"]
        fields(spec, "factors", "budget exclude")
        budget = count(spec.get("budget", 5000), 1, 5000)
        factors = rows(spec["factors"])
        check(len(factors) <= 12, "split studies with more than 12 factors")
        units = unit_map(c)
        independent = {k: axis[1:] for k, axis in axes(c).items()}
        independent.update({k: [v[0]] for k, v in c["constants"].items()})
        independent.update(
            {
                k: [load[k][0] for load in c["loads"].values()]
                for k in next(iter(c["loads"].values()))
            }
        )
        paths = []
        ids = set()
        for f in factors:
            fields(f, "id levels basis", "subdivisions")
            self.factors.append(name(unique(f["id"], ids)))
            txt(f["basis"])
            n = count(f.get("subdivisions", 1), 1, 32)
            levels = f["levels"]
            check(isinstance(levels, dict) and 1 <= len(levels) <= 32, "provide 1 to 32 levels")
            options = {"nominal": {}}
            names = {"nominal"}
            owned = set()
            signatures = set()
            for label, changes in levels.items():
                name(unique(label, names))
                check(isinstance(changes, dict) and changes, "empty factor level")
                check(changes.keys() <= units.keys(), "vary independent inputs only")
                check(
                    not self.targets.intersection(changes),
                    "one factor per input, group linked inputs",
                )
                owned.update(changes)
                for k, item in changes.items():
                    check(validate_change(item, units[k]) != 1, "unchanged factor input")
                    check(
                        "scale" not in item or any(independent[k]),
                        "cannot scale a permanently zero input",
                    )
                for step in range(1, n + 1):
                    with localcontext(FORMULA_CONTEXT):
                        fraction = Decimal(step) / n
                    tag = label if step == n else f"{label}@{step}/{n}"
                    point = {k: (item, fraction) for k, item in changes.items()}
                    # Both offset and slope distinguish, e.g., adding 1 from doubling.
                    sig = tuple(
                        (k, *(perturb(qty(x, units[k]), *point[k]).magnitude for x in (0, 1)))
                        for k in sorted(point)
                    )
                    check(sig not in signatures, "duplicate variation level or subdivision")
                    signatures.add(sig)
                    options[tag] = point
            self.targets.update(owned)
            paths.append(options)
        size = math.prod(len(p) for p in paths) * len(c["loads"])
        check(size <= 5000, "split large condition grids before applying exclusions")
        exclusions = []
        for rule in rows(spec["exclude"]) if "exclude" in spec else []:
            fields(rule, "when basis")
            when = rule["when"]
            check(
                isinstance(when, dict) and len(when) >= 2 and when.keys() <= set(self.factors),
                "exclusions must specify a joint condition",
            )
            keys = {self.factors.index(k): v for k, v in when.items()}
            check(
                all(
                    isinstance(v, str) and v in paths[i] and v != "nominal" for i, v in keys.items()
                ),
                "exclude only specified non-nominal combinations",
            )
            exclusions.append((keys, txt(rule["basis"])))
        check(len(exclusions) <= 64, "too many exclusion rules")
        seen = {k.casefold() for k in c["loads"]}
        for combination in product(*paths):
            reasons = [
                reason
                for keys, reason in exclusions
                if all(combination[i] == v for i, v in keys.items())
            ]
            changes = {
                k: x
                for options, label in zip(paths, combination)
                for k, x in options[label].items()
            }
            for base in c["loads"]:
                label = base
                if changes:
                    label = f"S{len(self.conditions) + 1:05d}"
                    check(
                        label.casefold() not in seen, "generated scenario ID conflicts with a load"
                    )
                row = dict(load=label, base=base, exclusion=" | ".join(reasons))
                row.update({"factor_" + f: v for f, v in zip(self.factors, combination)})
                self.conditions.append(row)
                if not reasons:
                    self.points[label] = Point(base, combination, changes)
        quantity = math.prod(len(a) - 1 for a in axes(c).values()) * math.prod(
            len(a["allow"]) for a in c.get("choices", [])
        )
        self.plan = dict(
            factors=self.factors,
            base_loads=len(c["loads"]),
            loads=len(self.points),
            excluded_loads=size - len(self.points),
            candidate_loads=quantity * len(self.points),
            budget=budget,
            scope="Enumerated points only. Intermediate conditions, omitted variations and probabilities remain unverified.",
        )

    def prepare(self, environment, label):
        pt = self.points[label]
        env = environment.copy()
        for k, v in self.c["loads"][pt.base].items():
            bind(env, k, qty(*v))
        if pt.changes:
            for k, params in pt.changes.items():
                env[k] = perturb(env[k], *params)
            for k, (expr, u) in self.c.get("definitions", {}).items():
                env[k] = converted(calc(expr, env), u)
                report_number(env[k].magnitude)
        return env


def preflight(c, report):
    if "robustness" not in c:
        return report
    grid = Grid(c)
    report["robustness"] = dict(grid.plan, specification=c["robustness"])

    def hold(code, identifier, why):
        report["holds"].append(dict(phase="robustness", id=identifier, code=code, message=why))

    if grid.plan["candidate_loads"] > grid.plan["budget"]:
        hold(
            "ROBUST_BUDGET",
            "budget",
            "The full grid exceeds the budget. Revise the plan before solving. No conditions were sampled or dropped.",
        )
    for item in report["integrity"]["connections"]:
        k = item["source"].split(".")[-1]
        if k in grid.targets and not item["paths"] and not item["objective"]:
            hold("DISCONNECTED_VARIATION", k, "Varied input has no active path to a decision.")
    return report


class Phase:
    """Keep each candidate, phase and repeat independent. Reuse only matching resolved inputs."""

    def __init__(self, study, records, folder, candidate, phase, repeat, geometry):
        self.study = study
        self.records = records
        self.folder = folder
        self.candidate = candidate
        self.phase = phase
        self.repeat = repeat
        self.models = {}
        self.cache = {}
        self.rows = {}
        self.objectives = {}
        if geometry is not None:
            from caseio import load

            root = folder / "assembly"
            self.models[key(load(root / "model.json"))] = (root, geometry)

    def begin(self, label, env):
        self.current = dict(
            candidate=self.candidate,
            phase=self.phase,
            load=label,
            status="BLOCKED",
            inputs=key(
                {
                    k: [str(env[k].magnitude), str(env[k].units)]
                    for k in sorted(self.study.grid.targets)
                }
            ),
            assembly="",
            reused="",
            reason="",
        )
        self.rows[label] = self.current

    def geometry(self, env):
        model = resolve(self.study.grid.c["assembly"], env)
        fingerprint = key(model)
        if fingerprint not in self.models:
            variants = self.folder / "variants"
            if len(self.models) == 1:
                self.records.directory(variants)
            path = variants / self.current["load"]
            self.records.directory(path)
            root = path / "assembly"
            cad = self.records.assembly(root, model)
            self.models[fingerprint] = (root, cad)
            self.study.counts["variant_assemblies"] += 1
        root, cad = self.models[fingerprint]
        self.current["assembly"] = root.relative_to(self.folder).as_posix()
        return root, cad

    def analysis(self, a, params, location, assembly):
        solver = a["solver"]
        if solver not in CACHEABLE:
            return self.records.analysis(solver, params, location, assembly)
        fingerprint = (a["id"], key(params))
        if fingerprint in self.cache:
            source = self.cache[fingerprint]
            self.current["reused"] += a["id"] + "=" + source.parent.name + " "
            self.study.counts[("repeat" if self.repeat else self.phase) + "_reused"] += 1
            return self.records.reuse(solver, params, location, assembly, source)
        result = self.records.analysis(solver, params, location, assembly)
        self.cache[fingerprint] = location
        return result


class Study:
    def __init__(self, c):
        self.grid = Grid(c)
        self.nominal = {}
        self.counts = dict(
            screened=0,
            validated=0,
            unreached=0,
            combined_failures=0,
            variant_assemblies=0,
            screen_reused=0,
            validation_reused=0,
            repeat_reused=0,
        )
        self.tables = {
            "conditions.csv": self.grid.conditions,
            "scenarios.csv": [],
            "robustness.csv": [],
            "sensitivity.csv": [],
        }

    def capture(self, phase, values):
        if phase.repeat:
            return
        if phase.phase == "screen":
            labels = self.grid.c["loads"]
            if all(phase.rows[k]["status"] == "PASSED" for k in labels):
                self.nominal[phase.candidate] = [
                    max(costs) for costs in zip(*(phase.objectives[k] for k in labels))
                ]
        self.tables["scenarios.csv"].extend(phase.rows.values())
        self.counts["screened" if phase.phase == "screen" else "validated"] += len(phase.rows)
        self.counts["unreached"] += sum(row["status"] == "BLOCKED" for row in phase.rows.values())
        by_requirement = defaultdict(dict)
        for row in values:
            by_requirement[row["id"]][row["load"]] = row
        for req in self.grid.c.get(phase.phase, {}).get("requirements", []):
            common = dict(
                candidate=phase.candidate,
                phase=phase.phase,
                requirement=req["id"],
                unit=req["unit"],
            )
            samples = by_requirement[req["id"]]
            nominal = [v for k, v in samples.items() if not self.grid.points[k].changes]
            worst = min(samples.values(), key=lambda v: v["margin"], default={})
            full = len(samples) == len(self.grid.points)
            combined = False
            if full and worst["margin"] < 0:
                point = self.grid.points[worst["load"]]
                singles = [
                    v
                    for k, v in samples.items()
                    if self.grid.points[k].base == point.base
                    and sum(level != "nominal" for level in self.grid.points[k].levels) <= 1
                ]
                combined = all(v["passed"] for v in singles)
            self.counts["combined_failures"] += int(combined)
            base = min(nominal, key=lambda v: v["margin"], default={})
            self.tables["robustness.csv"].append(
                dict(
                    common,
                    assessed=len(samples),
                    planned=len(self.grid.points),
                    complete=full,
                    original_duty=base.get("load"),
                    original_duty_margin=base.get("margin"),
                    worst_load=worst.get("load"),
                    worst_margin=worst.get("margin"),
                    worst_value=worst.get("actual"),
                    combined_only=combined,
                )
            )
            for i, f in enumerate(self.grid.factors):
                matched = defaultdict(list)
                for k, v in samples.items():
                    pt = self.grid.points[k]
                    matched[pt.base, pt.levels[:i] + pt.levels[i + 1 :]].append(v)
                groups = [vs for vs in matched.values() if len(vs) > 1]
                pairs = []
                for group in groups:
                    low = min(group, key=lambda v: v["actual"])
                    high = max(group, key=lambda v: v["actual"])
                    with localcontext(FORMULA_CONTEXT):
                        pairs.append((high["actual"] - low["actual"], low["load"], high["load"]))
                span, low, high = max(pairs, default=(None, None, None))
                self.tables["sensitivity.csv"].append(
                    dict(
                        common,
                        factor=f,
                        groups=len(groups),
                        span=span,
                        low_load=low,
                        high_load=high,
                        complete=full,
                    )
                )

    def finish(self, history):
        later = "validation" in self.grid.c or "assembly" in self.grid.c
        if later:
            reached = {
                r["candidate"] for r in self.tables["scenarios.csv"] if r["phase"] == "validation"
            }
            for option in history:
                if option["id"] in reached:
                    continue
                for label in self.grid.points:
                    self.tables["scenarios.csv"].append(
                        dict(
                            candidate=option["id"],
                            phase="validation",
                            load=label,
                            status="NOT_RUN",
                            reason=option["rejected_at"] or option["comparison"],
                        )
                    )
        ordered = sorted(self.nominal, key=lambda k: (self.nominal[k], k))
        index = {row["id"]: row for row in history}
        first = next((row["id"] for row in history if row["screen_rank"] == 1), None)
        for rank, candidate in enumerate(ordered, 1):
            row = index[candidate]
            row["nominal_screen_rank"] = rank
            for o, value in zip(self.grid.c["objectives"], self.nominal[candidate]):
                row["nominal_objective_" + o["id"]] = float(value) * (
                    1 if o["sense"] == "min" else -1
                )
        return dict(
            self.grid.plan,
            **self.counts,
            nominal_screen_pass=len(ordered),
            nominal_screen_first=ordered[0] if ordered else None,
            robust_screen_first=first,
            downstream_not_run=(self.grid.plan["candidate_loads"] - self.counts["validated"])
            if later
            else 0,
            evidence=[k for k, v in self.tables.items() if v],
        )
