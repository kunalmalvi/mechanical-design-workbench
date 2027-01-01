"""Trace independent inputs and check design decisions against declared physics."""

from collections import defaultdict, Counter
import decision_integrity
from decimal import Decimal, localcontext

from caseio import check, fields, load, scalar
from dfx_common import rows, txt, unique
from engineering_math import (
    FORMULA_CONTEXT,
    bind,
    calc,
    converted,
    margin_to_limit,
    name,
    qty,
    report_number,
    resolve,
    unit,
)
from requirement_review import (
    affine,
    aliases,
    canonical,
    direction,
    identities,
    inputs,
    parse,
    symbols,
)

PHASES = ("screen", "validation")


def requirements(c):
    return {
        r["id"]: (phase, r) for phase in PHASES for r in c.get(phase, {}).get("requirements", [])
    }


def source(c, item):
    k = item["input"]
    if k in c["parameters"]:
        return "parameter", c["parameters"][k][0]
    if k in c["constants"]:
        return "constant", c["constants"][k][1]
    values = c["loads"][item["load"]]
    check(k in values, "challenge must change an independent input")
    return "load", values[k][1]


def replacement(c, item):
    kind, native = source(c, item)
    try:
        value = converted(qty(item["value"], item["unit"]), native)
    except Exception as exc:
        raise ValueError("incompatible challenge value or unit for " + item["input"]) from exc
    report_number(value.magnitude)
    k = item["input"]
    if k in c.get("redesign", {}).get("adjustable", {}):
        import redesign

        check(
            value.magnitude in {Decimal(str(x)) for x in redesign.axes(c)[k][1:]},
            "redesign challenge must stay on the approved grid",
        )
    if kind != "parameter":
        baseline = c["constants"] if kind == "constant" else c["loads"][item["load"]]
        check(value != qty(*baseline[item["input"]]), "challenge must change the input")
    return value


def validate(c):
    if "integrity" not in c:
        return
    spec = c["integrity"]
    fields(spec, "", "required_loads balances challenges domains references")
    check(spec, "empty integrity specification")
    ids = set()
    targets = requirements(c)
    if "required_loads" in spec:
        required = set()
        for k in rows(spec["required_loads"]):
            name(unique(k, required))
    for category in ("balances", "challenges", "domains", "references"):
        if category not in spec:
            continue
        group = rows(spec[category])
        check(len(group) <= 64, "split large model check sets")
        for t in group:
            if category in ("domains", "references"):
                decision_integrity.validate(t, category, c, targets)
            elif category == "balances":
                fields(t, "id phase left right unit tolerance basis")
                check(t["phase"] in PHASES and t["phase"] in c, "unknown balance phase")
                parse(t["left"])
                parse(t["right"])
                check(scalar(t["tolerance"]) >= 0, "negative balance tolerance")
                unit(t["unit"])
            else:
                fields(
                    t, "id input value unit load requirement expect basis", "min_delta max_delta"
                )
                check(
                    t["load"] in c["loads"] and t["requirement"] in targets,
                    "unknown load or requirement",
                )
                name(t["input"])
                check(
                    t["expect"] in ("increase", "decrease", "reject", "unchanged"),
                    "invalid challenge expectation",
                )
                replacement(c, t)
                for k in ("min_delta", "max_delta"):
                    if k in t:
                        scalar(t[k])
                check(
                    t.get("min_delta", float("-inf")) <= t.get("max_delta", float("inf")),
                    "empty response interval",
                )
            name(unique(t["id"], ids))
            check(t["id"] != "AMBIGUOUS_RANKING", "reserved ranking finding")
            txt(t["basis"])


def formulas(obj):
    if isinstance(obj, dict):
        if "calc" in obj:
            yield obj["calc"]
        else:
            for value in obj.values():
                yield from formulas(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from formulas(value)


def effective(expr, bindings, fixed):
    terms, _ = affine(canonical(expr, parse(expr), bindings))
    return {
        k for term in terms for k in symbols(term) if k != "pi" and direction(terms, k, fixed) != 0
    }


def connectivity(review):
    """Use only paths that reach a real stage. A dead definition or an objective cannot cover duty."""
    c = review.c
    spec = c.get("integrity", {})
    review.phase = "integrity"
    warnings = []
    for key in spec.get("required_loads", []):
        if key not in c["loads"]:
            review.hold("MISSING_LOAD", key, "Required operating condition is missing.")
    duplicates = {}
    for label, case in c["loads"].items():
        signature = tuple((k, qty(*case[k]).magnitude) for k in sorted(case))
        if signature in duplicates:
            warnings.append(
                dict(
                    code="DUPLICATE_LOAD",
                    id=label,
                    message="Same declared inputs as " + duplicates[signature],
                )
            )
        else:
            duplicates[signature] = label

    copies = identities(c)
    fixed = {k: v[0] for k, v in c["constants"].items()}
    fixed.update(
        {
            k: 0
            for k, v in c["parameters"].items()
            if len(v) == 2 and v[1] == 0 and k not in c.get("redesign", {}).get("adjustable", {})
        }
    )
    fixed["pi"] = 1
    origins = {
        k: {k} for k in (*c["constants"], *c["parameters"], *next(iter(c["loads"].values())))
    }
    origins["editPenalty"] = set(c.get("redesign", {}).get("adjustable", {}))

    def roots(expr, bindings, paths):
        return {v for k in effective(expr, bindings, fixed) for v in paths.get(k, {k})}

    def dependency(obj, bindings, paths):
        return {v for expr in formulas(obj) for v in roots(expr, bindings, paths)}

    for k, (expr, _) in c.get("definitions", {}).items():
        origins[k] = roots(expr, copies, origins)
    assembly = dependency(c.get("assembly"), copies, origins)
    sinks = defaultdict(set)
    for k in assembly:
        sinks[k].add("assembly")
    target_sources = {}
    for phase in PHASES:
        if phase not in c:
            continue
        block = c[phase]
        binding = copies | aliases(block)
        paths = origins.copy()
        for a in block.get("analyses", []):
            owner = phase + "." + a["id"]
            if a["solver"] == "drivetrain":
                from drive_model import expand

                a = expand(a, c)
            upstream = dependency(a["case"], binding, paths)
            if "assembly" in review.dependencies[owner]:
                upstream.update(assembly)
            for k in upstream:
                sinks[k].add(owner)
            for k in dependency(a.get("capacities", {}), binding, paths):
                sinks[k].add(owner + ".capacity")
            for k in a["read"]:
                paths[binding[k]] = upstream.copy()
        for r in block["requirements"]:
            sources = roots(r["expr"], binding, paths)
            target_sources[r["id"]] = sorted(sources)
            for k in sources:
                sinks[k].add(phase + ".requirement." + r["id"])
        for b in spec.get("balances", []):
            if b["phase"] != phase:
                continue
            nodes = [parse(b[k]) for k in ("left", "right")]
            for key in sorted(set.union(*(inputs(n) for n in nodes))):
                if (
                    key not in binding
                    and key not in paths
                    and not any(key.startswith(p["id"] + "_") for p in c.get("choices", []))
                ):
                    review.hold("UNBOUND_INPUT", b["id"], "Unknown balance input " + key)
            terms, _ = affine(
                (
                    "Sub",
                    *(canonical(b[k], node, binding) for k, node in zip(("left", "right"), nodes)),
                )
            )
            if not terms:
                review.hold(
                    "DEPENDENT_BALANCE", b["id"], "The comparison has no independent response."
                )
    objectives = {k for o in c["objectives"] for k in roots(o["expr"], copies, origins)}
    connections = []
    for kind, group in (
        ("load", next(iter(c["loads"].values()))),
        ("parameter", c["parameters"]),
        ("constant", c["constants"]),
    ):
        for key in sorted(group):
            paths = sorted(sinks[key])
            connections.append(
                dict(source=kind + "." + key, paths=paths, objective=key in objectives)
            )
            if paths:
                continue
            if kind == "load":
                review.hold(
                    "DISCONNECTED_LOAD",
                    key,
                    "Declared duty has no path to an analysis, capacity or requirement. Check fixed boundary values.",
                )
            elif (
                kind == "parameter"
                and key not in objectives
                and (len(group[key]) > 2 or key in c.get("redesign", {}).get("adjustable", {}))
            ):
                review.hold(
                    "DISCONNECTED_PARAMETER",
                    key,
                    "Changing this design variable cannot affect any modeled decision.",
                )
            elif key not in objectives:
                warnings.append(
                    dict(
                        code="UNUSED_INPUT",
                        id=key,
                        message="No active calculation uses this input.",
                    )
                )
            elif kind == "parameter":
                warnings.append(
                    dict(
                        code="OBJECTIVE_ONLY", id=key, message="This variable only changes ranking."
                    )
                )
    for t in spec.get("challenges", []):
        if t["input"] not in target_sources.get(t["requirement"], []):
            review.hold(
                "DISCONNECTED_CHALLENGE", t["id"], "Input has no path to the targeted requirement."
            )
    return dict(
        connections=connections,
        targets=target_sources,
        warnings=warnings,
        required_loads=spec.get("required_loads", []),
        challenges=spec.get("challenges", []),
        balances=spec.get("balances", []),
        domains=spec.get("domains", []),
        references=spec.get("references", []),
        objective_bounds=[
            dict(id=o["id"], unit=o["unit"], **o["uncertainty"])
            for o in c["objectives"]
            if "uncertainty" in o
        ],
    )


def intervention(c, base, item):
    """Rebuild the candidate from independent quantities. Never carry forward prior solver outputs."""
    env = base.copy()
    key = item["input"]
    duty = c["loads"][item["load"]]
    before = qty(*duty[key]) if key in duty else env[key]
    updated = replacement(c, item)
    changed = before != updated
    if key not in duty:
        env[key] = updated
    if key in c.get("redesign", {}).get("adjustable", {}):
        import redesign

        edits = {k: report_number(env[k].magnitude) for k in c["redesign"]["adjustable"]}
        env["editPenalty"] = qty(redesign.penalty(c, edits), "1")
    for k, (expr, u) in c.get("definitions", {}).items():
        env[k] = converted(calc(expr, env), u)
    for k, v in duty.items():
        bind(env, k, updated if k == key else qty(*v))
    return env, before, changed


def rerun(c, phase, env, geometry, trial, records, item, row):
    """Only reuse the same candidate, phase and load after exact resolved-input comparison."""
    import acceptance, design
    from runcheck import exact

    root = trial / "challenges" / item["id"]
    records.directory(root)
    assembly = None
    rebuilt = False
    if phase == "validation" and geometry is not None:
        model = resolve(c["assembly"], env)
        assembly = trial / "assembly"
        if not exact(model, load(assembly / "model.json")):
            assembly = root / "assembly"
            geometry = records.assembly(assembly, model)
            rebuilt = True
            row["rebuilt_assembly"] = True
            if geometry["verification_failures"]:
                return "Changed assembly failed its own checks."
    path = root / "analyses"
    records.directory(path)
    baseline = trial / "repeat" if phase == "screen" else trial
    for a in c[phase].get("analyses", []):
        location = baseline / phase / item["load"] / a["id"]
        if a["solver"] == "drivetrain":
            from drive_model import expand

            a = expand(a, c)
        params = design.analysis_inputs(a, env, geometry)
        solver = a["solver"]
        if not rebuilt and exact(params, load(location / "input.json")):
            result = load(location / "output.json")
            row["reused"].append(a["id"])
        else:
            result = records.analysis(solver, params, path / a["id"], assembly)
            row["rerun"].append(a["id"])
        reasons = acceptance.verdict(solver, params, result)
        if reasons:
            return a["id"] + " failed before the target check: " + ", ".join(reasons)
        ratings = acceptance.capacities(a, env, result, design.read_metric)
        if any(not r["passed"] for r in ratings):
            return a["id"] + " failed a capacity before the target check."
        design.bind_results(a, result, env)
    return ""


def response(c, trial, base, geometry, records, t):
    from design import score

    phase, r = requirements(c)[t["requirement"]]
    label = t["load"]
    candidate, sample = records.samples[phase, label]
    check(candidate == trial.name, "wrong model challenge baseline")
    baseline = score(r, sample)
    env, before, changed = intervention(c, base, t)
    row = dict(
        kind="challenge",
        candidate=candidate,
        phase=phase,
        load=label,
        id=t["id"],
        scenario=t["id"],
        input=t["input"],
        before=converted(before, t["unit"]).magnitude,
        after=t["value"],
        input_unit=t["unit"],
        requirement=r["id"],
        expect=t["expect"],
        unit=r["unit"],
        baseline=baseline,
        passed=False,
        basis=t["basis"],
        rerun=[],
        reused=[],
        rebuilt_assembly=False,
    )
    limits = list(decision_integrity.domains(c["integrity"], phase, env, candidate, label, t["id"]))
    yield from limits
    outside = any(not d["passed"] for d in limits)
    if not changed:
        reason = "No input change for this candidate."
    elif outside:
        reason = "Challenge outside declared domain."
    else:
        reason = rerun(c, phase, env, geometry, trial, records, t, row)
    if reason:
        row["reason"] = reason
    else:
        actual = score(r, env)
        with localcontext(FORMULA_CONTEXT):
            delta = actual - baseline
            margin = margin_to_limit(
                actual, r["limit"], r["op"], r.get("uncertainty", {}).get("bound", 0)
            )
            passed = {
                "increase": delta > 0,
                "decrease": delta < 0,
                "unchanged": delta == 0,
                "reject": margin < 0,
            }[t["expect"]]
            for k in ("min_delta", "max_delta"):
                if k in t:
                    row[k] = t[k]
                    limit = Decimal(str(t[k]))
                    passed = passed and (delta >= limit if k == "min_delta" else delta <= limit)
        row.update(actual=actual, delta=delta, margin=margin, passed=passed)
        if not passed:
            row["reason"] = "Target response did not meet the declared expectation."
    yield from decision_integrity.comparisons(
        c, phase, env, candidate, label, t["id"], reason, blocked=outside
    )
    yield row


def identical_inputs(c, trial, plan):
    """Record when all load cases resolve to one solver input despite a varying upstream load."""
    from runcheck import exact

    loads = c["loads"]
    if len(loads) < 2:
        return []
    varying = {
        "load." + k
        for k in next(iter(loads.values()))
        if len({v[k][0] for v in loads.values()}) > 1
    }
    affected = {
        dest for item in plan["connections"] if item["source"] in varying for dest in item["paths"]
    }
    identical = []
    for phase in PHASES:
        folder = trial / "repeat" / phase if phase == "screen" else trial / phase
        for a in c.get(phase, {}).get("analyses", []):
            key = phase + "." + a["id"]
            if key in affected:
                decks = (load(folder / label / a["id"] / "input.json") for label in loads)
                first = next(decks)
                if all(exact(first, d) for d in decks):
                    identical.append(key)
    return identical


def assess(c, chosen, trial, base, geometry, records, plan, ranking, history):
    spec = c.get("integrity", {})
    rows = records.model_checks
    warnings = []
    if chosen:
        for (phase, label), (candidate, env) in records.samples.items():
            check(candidate == chosen["id"], "incorrect sample for model integrity")

        if spec.get("challenges"):
            records.directory(trial / "challenges")
            for item in spec["challenges"]:
                rows.extend(response(c, trial, base, geometry, records, item))
        from design import score

        for phase, r in requirements(c).values():
            values = {score(r, records.samples[phase, label][1]) for label in c["loads"]}
            if len(values) == 1 and len(c["loads"]) > 1:
                warnings.append(r["id"])
    checks = [r for r in rows if r["kind"] == "challenge"]
    failed_by_candidate = defaultdict(set)
    partial = set()
    counts = Counter()
    reasons = Counter()
    checked = set()
    for row in rows:
        candidate = row["candidate"]
        if row["passed"] is None:
            partial.add(candidate)
            counts["unreached"] += 1
            continue
        checked.add(candidate)
        counts[row["kind"]] += 1
        if not row["passed"]:
            failed_by_candidate[candidate].add(row["id"])
            reasons[row.get("reason", "")] += 1
    for option in history:
        candidate = option["id"]
        option["model_findings"] = ", ".join(sorted(failed_by_candidate.get(candidate, ())))
        option["model_checks"] = (
            "CONFLICT"
            if option["model_findings"]
            else "PARTIAL"
            if candidate in partial
            else "PASSED"
            if candidate in checked
            else "NOT_EVALUATED"
        )
    failed = sorted({k for group in failed_by_candidate.values() for k in group})
    if ranking["rivals"]:
        failed.append("AMBIGUOUS_RANKING")
    state = (
        "HOLD"
        if failed
        else "PARTIAL"
        if partial
        else "CHECKS_PASSED"
        if rows
        else "NOT_EVALUATED"
        if not chosen
        else "NO_CHECKS_DECLARED"
    )
    result = dict(
        state=state,
        candidate=chosen["id"] if chosen else None,
        failed=failed,
        failed_candidates=sorted(failed_by_candidate),
        ranking=ranking,
        checks=len(rows),
        candidates_checked=len(checked),
        unreached=counts["unreached"],
        domains=counts["domain"],
        numerical_checks=counts["numerical"],
        references=counts["reference"],
        false_acceptances=reasons["FALSE_ACCEPTANCE"],
        false_rejections=reasons["FALSE_REJECTION"],
        unchanged_across_loads=warnings,
        identical_solver_inputs=identical_inputs(c, trial, plan) if chosen else [],
        balances=counts["balance"],
        challenges=len(checks),
        rerun=sum(len(r["rerun"]) for r in checks),
        reused=sum(len(r["reused"]) for r in checks),
    )
    for row in checks:
        for key in ("rerun", "reused"):
            row[key] = ", ".join(row[key])
    return result
