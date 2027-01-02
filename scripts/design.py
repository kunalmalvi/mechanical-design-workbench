"""Machine-independent design exploration with dimensioned formulas, load envelopes and CAD verification."""

import study_links

import acceptance
import numerical
import requirement_review
import model_integrity
import decision_integrity
import robustness
import importlib
import itertools
import redesign
import math
from pathlib import Path

from caseio import check, count, dump, fields, load, run, scalar
from dfx_common import output, rows, txt, unique
from engineering_math import (
    bind,
    calc,
    converted,
    margin_to_limit,
    name,
    report_number,
    qty,
    resolve,
    resources,
    unit,
)
from units import unit_of

# A study file can select reviewed adapters, never a Python file, command, or module path.
STUDY = {
    "kinematics",
    "variation",
    "component",
    "route",
    "transmission",
    "loadpath",
    "process",
    "stack",
    "dynamics",
    "thermal",
    "servo",
    "flow",
    "joint",
    "wireline",
    "commission",
    "cam",
    "plc",
    "twin",
    "robot",
    "stepped_beam",
    "member",
    "rotor",
    "spur",
    "drivetrain",
    "boring",
    "routing",
    "convergence",
}
GEOMETRY = {"articulation", "modal", "solid", "sweep", "service", "plate"}
IDENTITY = "machine revision component component_revision configuration"


def axis(v):
    rows(v)
    check(len(v) > 1, "give a unit followed by one or more values")
    check(len(set(v[1:])) == len(v) - 1, "repeated design point")
    return [qty(x, v[0]) for x in v[1:]]


def combinations(c, base):
    axes = {}
    for k, v in redesign.axes(c).items():
        axes[name(k)] = [({k: q}, {k: float(q.magnitude)}) for q in axis(v)]
    catkeys = {"catalog_file", "catalog_issue", "choices"}
    if catkeys.intersection(c):
        check(catkeys <= c.keys(), "missing catalogue inputs")
        source = Path(c["catalog_file"])
        check(
            not source.is_absolute()
            and ".." not in source.parts
            and (base / source).resolve().is_relative_to(base.resolve()),
            "local catalogue required",
        )
        from catalogue import validate as validate_catalogue

        cat = validate_catalogue(load(base / source))
        fields(cat, "issue items")
        check(txt(cat["issue"]) == c["catalog_issue"], "wrong catalogue revision")
        by_id = {r["id"]: r for r in cat["items"]}
        for pick in rows(c["choices"]):
            fields(pick, "id allow basis")
            k = name(pick["id"])
            check(k not in axes and k not in c["constants"], "repeated variable")
            allowed = rows(pick["allow"])
            check(len(allowed) == len(set(allowed)), "repeated catalogue option")
            check(all(key in by_id for key in allowed), "unknown catalogue ID")
            check(
                len({by_id[x].get("family") for x in allowed}) == 1,
                "compare components within one family",
            )
            opts = []
            signature = None
            for key in allowed:
                r = by_id[key]
                check(r["basis"] in rows(pick["basis"]), "unapproved source classification")
                sig = {name(f): str(unit(u)) for f, (_, u) in r["data"].items()}
                check(
                    sig and (signature is None or sig == signature),
                    "inconsistent catalogue fields or units",
                )
                signature = sig
                opts.append(({k + "_" + f: qty(*v) for f, v in r["data"].items()}, {k: key}))
            axes[k] = opts
    check(
        math.prod(map(len, axes.values())) * len(c["loads"]) <= 5000,
        "split large search into reviewed batches",
    )
    for values in itertools.product(*axes.values()):
        env = {}
        declared = {}
        for k, v in c["constants"].items():
            bind(env, k, qty(*v))
        for inputs, chosen in values:
            for k, q in inputs.items():
                bind(env, k, q)
            declared.update(chosen)
        if "redesign" in c:
            bind(env, "editPenalty", qty(redesign.penalty(c, declared), "1"))
        for k, (expr, u) in c.get("definitions", {}).items():
            bind(env, k, converted(calc(expr, env), u))
        yield env, declared


def read_metric(r, path):
    v = r
    for k in path.split("."):
        if isinstance(v, list):
            v = v[count(int(k), 0, len(v) - 1)]
        else:
            v = v[k]
    return scalar(v)


def analysis_inputs(a, env, geometry):
    fields(a, "id solver case read", "capacities")
    solver = a["solver"]
    check(solver in STUDY | GEOMETRY, "unregistered adapter")
    if solver in ("dynamics", "convergence"):
        for path in [v[0] for v in a["read"].values()] + list(a.get("capacities", {})):
            check(
                not path.startswith(
                    ("sampled_", "numerical_allowances.", "analytical.", "history.", "trends.")
                ),
                "use refined decision metrics, not solver diagnostics",
            )
            if solver == "convergence":
                check(path.startswith("final."), "use final mesh metrics")
            if path.split(".")[0] in (
                "max_abs_x_m",
                "max_abs_v_m_s",
                "max_abs_a_m_s2",
                "peak_harmonic_m",
            ):
                check(
                    len(path.split(".")) == 2
                    and path.split(".")[1] in [str(i) for i in range(len(a["case"]["x0_m"]))],
                    "use canonical peak axis index",
                )
    if solver == "convergence":
        for metric in a["case"]["metrics"]:
            for key in (
                "reference",
                "reference_abs_tol",
                "abs_tol",
                "max_estimated_error",
                "rel_tol",
            ):
                if isinstance(metric.get(key), dict):
                    native = "1" if key == "rel_tol" else unit_of(metric["name"], {})
                    check(
                        native and unit(metric[key]["unit"]) == unit(native),
                        "wrong convergence unit for " + key,
                    )
    if solver == "variation":
        for item in a["case"]["inputs"].values():
            for key in ("low", "nominal", "high"):
                if isinstance(item[key], dict):
                    check(
                        unit(item[key]["unit"]) == unit(item["unit"]), "wrong variation input unit"
                    )
        for spec in a["case"]["responses"]:
            for key in ("min", "max"):
                if isinstance(spec.get(key), dict):
                    check(
                        unit(spec[key]["unit"]) == unit(spec["unit"]), "wrong variation limit unit"
                    )
    if solver == "route":
        for item in [a["case"], *a["case"]["operations"]]:
            for key in ("stock_cost", "setup_cost", "consumables", "rate_per_h"):
                if isinstance(item.get(key), dict):
                    expected = a["case"]["currency"] + ("/h" if key == "rate_per_h" else "")
                    check(unit(item[key]["unit"]) == unit(expected), "wrong route cost unit")
    if solver == "routing":
        import routing

        routing.check_units(a["case"])
        for path in [v[0] for v in a["read"].values()] + list(a.get("capacities", {})):
            check(path in routing.METRICS, "use a top-level routing decision metric")
    params = resolve(a["case"], env)
    if solver == "boring":
        import boring

        for path in [v[0] for v in a["read"].values()] + list(a.get("capacities", {})):
            check(path in boring.METRICS, "use a top-level boring decision metric")
        return boring.bind(params, geometry)
    if solver == "drivetrain":
        from drivetrain import METRICS
        from drive_model import bind as bind_drive

        for path in [v[0] for v in a["read"].values()] + list(a.get("capacities", {})):
            check(path in METRICS, "use a top-level drivetrain decision metric")
        return bind_drive(params, geometry)
    if solver == "spur":
        from spur import METRICS
        from gear_profile import bind as bind_gears

        for path in [v[0] for v in a["read"].values()] + list(a.get("capacities", {})):
            check(path in METRICS, "use a top-level spur decision metric")
        if "occurrences" in params:
            return bind_gears(params, geometry)
        check("phase_rad" not in params, "bind occurrences for an installed mesh phase")
    if solver == "rotor":
        from rotor import METRICS
        from rotor_profile import bind as bind_rotor

        for path in [v[0] for v in a["read"].values()] + list(a.get("capacities", {})):
            check(path in METRICS, "use a top-level rotor decision metric")
        if "occurrence" in params:
            return bind_rotor(params, geometry)
    if solver == "member":
        from member import bind as bind_member, metrics

        for path in [v[0] for v in a["read"].values()] + list(a.get("capacities", {})):
            check(path in metrics(params), "use a top-level member decision metric")
        if "occurrence" in params:
            return bind_member(params, geometry)
    if solver == "loadpath":
        from mounts import bind as bind_mounts

        return bind_mounts(params, geometry)
    require_parts = solver in GEOMETRY or (solver == "convergence" and params["solver"] == "solid")
    if require_parts:
        check(geometry is not None, "geometry-dependent solver must run after export")
        if solver == "articulation":
            from articulation import bind_assembly

            return bind_assembly(params, geometry)
        if solver == "service":
            check("bodies" not in params, "service binds the complete assembly automatically")
            params["bodies"] = [{"id": k, "occurrence": k} for k in geometry["parts"]]
        targets = (
            params["bodies"]
            if solver in ("sweep", "service")
            else [params["model"] if solver == "convergence" else params]
        )
        for t in targets:
            key = name(t.pop("occurrence"))
            check(key in geometry["parts"] and "step" not in t, "bind a generated occurrence")
            t["step"] = f"parts/{key}.step"
        check(not params.get("mesh_only"), "analysis must run")
    if solver == "plc":
        params["compile"] = "required"
    return params


class Generate:
    """Own all writes and native solver calls. Record replay uses a read-only backend."""

    def __init__(self, files):
        self.files = files
        self.gates = []
        self.samples = {}

    def directory(self, path):
        path.mkdir()

    def selection(self, folder, params):
        dump(folder / "selection.json", params)

    def analysis(self, solver, params, location, assembly):
        location.mkdir()
        dump(location / "input.json", params)
        fn = importlib.import_module(solver).solve
        result = fn(params, location, assembly or location)
        dump(location / "output.json", result)
        return load(location / "output.json")

    def reuse(self, solver, params, location, assembly, source):
        import shutil

        shutil.copytree(source, location)
        return load(location / "output.json")

    def checks(self, folder, values):
        if values:
            output(folder, "checks.csv", values)

    def assembly(self, folder, model):
        from assembly import generate

        folder.mkdir()
        dump(folder / "model.json", model)
        cad = generate(model, folder, self.files)
        dump(folder / "output.json", cad)
        return cad


def analysis(
    a, env, folder, geometry, records, *, diagnostics=False, audit=None, source=None, guard=None
):
    params = analysis_inputs(a, env, geometry)
    solver = a["solver"]
    location = folder / name(a["id"])
    assembly = source or (folder.parents[1] / "assembly" if geometry else None)
    r = (
        audit.analysis(a, params, location, assembly)
        if audit
        else records.analysis(solver, params, location, assembly)
    )
    reasons = acceptance.verdict(solver, params, r)
    # Some rejected adapters have no downstream quantities (e.g. no die path).
    ratings = [] if reasons else acceptance.capacities(a, env, r, read_metric)
    reasons.extend(
        f"{v['metric']} capacity margin {v['margin']:.8g} {v['unit']}"
        for v in ratings
        if not v["passed"]
    )
    if guard is not None:
        guard.adapter(a, r, ratings)
    acceptance.record(records.gates, location, a, r, reasons, ratings)
    reason = ", ".join(reasons) if reasons else None
    if reason and not diagnostics:
        return reason
    bind_results(a, r, env)
    return reason


def bind_results(a, r, env):
    for k, (path, u) in a["read"].items():
        inferred = unit_of(path, r)
        check(not inferred or unit(inferred) == unit(u), "source unit mismatch for " + path)
        bind(env, k, qty(read_metric(r, path), u))


def score(spec, env):
    value = converted(calc(spec["expr"], env), spec["unit"]).magnitude
    report_number(value)
    return value


def cost(spec, env):
    value = score(spec, env)
    return value if spec["sense"] == "min" else value.copy_negate()


def evaluate(c, environment, folder, records, validation=False, geometry=None):
    phase = "validation" if validation else "screen"
    spec = c.get(phase, {"requirements": []})
    repeat = folder.name == "repeat"
    candidate = folder.parent.name if repeat else folder.name
    integrity = c.get("integrity", {})
    prior_failures = (
        {
            (r["load"], r["id"], r.get("reason"))
            for r in records.model_checks
            if r["candidate"] == candidate and r["phase"] == phase and r["passed"] is False
        }
        if repeat
        else set()
    )
    study = records.robust
    audit = (
        robustness.Phase(study, records, folder, candidate, phase, repeat, geometry)
        if study
        else None
    )
    labels = study.grid.points if study else c["loads"]
    folder = folder / phase
    records.directory(folder)
    values = []
    fails = []
    measures = {}
    ranks = []
    for load in labels:
        start = len(fails)
        if audit:
            env = study.grid.prepare(environment, load)
            audit.begin(load, env)
        else:
            env = environment.copy()
            for k, v in c["loads"][load].items():
                bind(env, k, qty(*v))
        loc = folder / load
        records.directory(loc)
        limits = list(
            decision_integrity.domains(integrity, phase, env, candidate, load, "baseline")
        )
        if not repeat:
            records.model_checks.extend(limits)
        outside = [v["id"] for v in limits if not v["passed"]]
        if outside:
            reason = "outside domain " + ", ".join(outside)
            fails.append(load + " " + reason)
            if audit:
                audit.current["reason"] = reason
            if not repeat:
                records.model_checks.extend(
                    decision_integrity.comparisons(
                        c, phase, env, candidate, load, "baseline", reason, blocked=True
                    )
                )
            continue
        source = None
        resolved = geometry
        if audit and geometry is not None:
            source, resolved = audit.geometry(env)
            if resolved["verification_failures"]:
                reason = "changed assembly failed " + audit.current["assembly"]
                audit.current.update(status="BLOCKED", reason=reason)
                fails.append(load + " " + reason)
                records.model_checks.extend(
                    decision_integrity.comparisons(
                        c, phase, env, candidate, load, "baseline", reason, blocked=True
                    )
                )
                continue
        guard = numerical.Guard(records, candidate, phase, load, repeat)
        analyses = spec.get("analyses", [])
        for index, a in enumerate(analyses):
            # These analyses retain valid measurements after a limit failure.
            # Keep the rejection and show the actual demand, without sending
            # an invalid candidate into a downstream solver.
            if a["solver"] in study_links.COUPLED:
                a = study_links.expand(a, c)
            last = index == len(analyses) - 1
            diagnostics = last and a["solver"] in (
                "process",
                "transmission",
                "loadpath",
                "component",
                "variation",
                "route",
                "routing",
            )
            error = analysis(
                a,
                env,
                loc,
                resolved,
                records,
                diagnostics=diagnostics,
                audit=audit,
                source=source,
                guard=guard,
            )
            if error:
                fails.append(load + "." + a["id"] + " (" + error + ")")
                if not diagnostics:
                    if not repeat:
                        records.model_checks.extend(
                            decision_integrity.comparisons(
                                c, phase, env, candidate, load, "baseline", fails[-1]
                            )
                        )
                    break
        else:
            key = (phase, load)
            if phase in c and (key not in records.samples or validation or repeat):
                records.samples[key] = (candidate, env)
            scores = {}
            for r in spec["requirements"]:
                actual = score(r, env)
                limit = scalar(r["limit"])
                uncertainty = r.get("uncertainty", {})
                bound = uncertainty.get("bound", 0)
                margin = margin_to_limit(actual, limit, r["op"], bound)
                key = r["id"]
                guard.compare(key, margin, guard.estimate(r, env), r["unit"])
                scores[key] = actual
                measures.setdefault(key, []).append(actual)
                values.append(
                    dict(
                        phase=phase,
                        load=load,
                        id=key,
                        unit=r["unit"],
                        actual=actual,
                        op=r["op"],
                        limit=limit,
                        nominal_margin=margin_to_limit(actual, limit, r["op"]),
                        uncertainty=bound,
                        uncertainty_basis=uncertainty.get("basis", ""),
                        margin=margin,
                        passed=margin >= 0,
                    )
                )
                if margin < 0:
                    suffix = (
                        " (uncertainty bound)"
                        if bound and values[-1]["nominal_margin"] >= 0
                        else ""
                    )
                    fails.append(load + "." + key + suffix)
            comparisons = decision_integrity.comparisons(
                c, phase, env, candidate, load, "repeat" if repeat else "baseline", scores=scores
            )
            # Keep repeat disagreements. A second pass must not inflate search coverage.
            records.model_checks.extend(
                x
                for x in comparisons
                if not repeat
                or (not x["passed"] and (load, x["id"], x.get("reason")) not in prior_failures)
            )
            if not validation:
                if not repeat:
                    for obj in c["objectives"]:
                        error = guard.estimate(obj, env)
                        if error:
                            records.ranking.allow(candidate, obj["id"], error)
                ranks.append([cost(o, env) for o in c["objectives"]])
                if audit:
                    audit.objectives[load] = ranks[-1]
            if audit:
                audit.current["status"] = "REJECTED" if len(fails) > start else "PASSED"
        if audit:
            audit.current["reason"] = " ".join(fails[start:])
    if audit:
        study.capture(audit, values)
    records.checks(folder, values)
    metrics = {
        r["id"]: float((min if r["op"] == ">=" else max)(measures[r["id"]]))
        for r in spec["requirements"]
        if len(measures.get(r["id"], [])) == len(labels)
    }
    ranking = [max(v) for v in zip(*ranks)] if len(ranks) == len(labels) else []
    return fails, metrics, ranking


def validate(c):
    fields(
        c,
        IDENTITY + " basis parameters constants loads screen objectives",
        "definitions assembly validation resources catalog_file catalog_issue choices redesign integrity robustness",
    )
    check(acceptance.ADAPTERS == STUDY | GEOMETRY, "incomplete adapter policies")
    for k in IDENTITY.split() + ["basis"]:
        txt(c[k])
    check(c["loads"] and isinstance(c["loads"], dict), "at least one load case")
    seen = set()
    signature = None
    for key, v in c["loads"].items():
        name(unique(key, seen))
        sig = {k: str(unit(u)) for k, (_, u) in v.items()}
        check(signature is None or signature == sig, "vary values only across loads")
        signature = sig
    ids = set()
    for phase in ["screen", "validation"]:
        if phase not in c:
            continue
        spec = c[phase]
        fields(spec, "requirements", "analyses")
        for r in rows(spec["requirements"]):
            fields(r, "id expr unit op limit", "uncertainty intent")
            requirement_review.validate_intent(r)
            acceptance.validate_uncertainty(r)
            name(unique(r["id"], ids))
            check(r["op"] in ("<=", ">="), "use one-sided requirements")
            scalar(r["limit"])
            unit(r["unit"])
        seen = set()
        for a in spec.get("analyses", []):
            fields(a, "id solver case read", "capacities")
            acceptance.validate_capacity(a)
            name(unique(a["id"], seen))
            check(a["solver"] in STUDY | GEOMETRY, "unregistered adapter")
            if a["solver"] == "routing":
                import routing

                routing.validate_axes(a["case"], redesign.axes(c), c.get("definitions", {}))
                routing.check_units(a["case"])
            if (
                a["solver"] in GEOMETRY
                or (a["solver"] in ("member", "rotor") and "occurrence" in a["case"])
                or (a["solver"] == "spur" and "occurrences" in a["case"])
                or (a["solver"] == "convergence" and a["case"]["solver"] == "solid")
            ):
                check(
                    phase == "validation" and "assembly" in c,
                    "geometry analysis needs a generated assembly and validation phase",
                )
    for o in rows(c["objectives"]):
        fields(o, "id expr unit sense", "uncertainty")
        acceptance.validate_uncertainty(o)
        name(unique(o["id"], ids))
        check(o["sense"] in ("min", "max"), "objective sense")
        unit(o["unit"])
    from mounts import validate_bindings

    validate_bindings(c)
    study_links.links(c)
    redesign.axes(c)
    model_integrity.validate(c)
    if "robustness" in c:
        robustness.Grid(c)
    check(not c.get("resources") or "assembly" in c, "unused CAD resources")
    check(
        isinstance(c["parameters"], dict) and isinstance(c["constants"], dict),
        "expected named parameters and constants",
    )


def nondominated(ranked):
    """Yield every tied frontier ID. The input is sorted by cost vector then ID."""
    frontier = []
    best = math.inf
    previous = None
    keep = False
    for costs, key, *_ in ranked:
        if costs != previous:
            if len(costs) == 1:
                keep = previous is None
            elif len(costs) == 2:
                # Earlier rows are no worse on axis one. Only a strict improvement
                # on axis two can escape domination by an earlier distinct point.
                keep = costs[1] < best
                best = min(best, costs[1])
            else:
                keep = not any(all(a <= b for a, b in zip(q, costs)) for q in frontier)
                if keep:
                    frontier.append(costs)
            previous = costs
        if keep:
            yield key


def explore(c, out, base, records):
    """Apply the same search policy to live calculations and recorded measurements."""
    validate(c)
    review = acceptance.require_clear(c)
    search = out / "search"
    records.directory(search)
    records.model_checks = []
    records.robust = robustness.Study(c) if "robustness" in c else None
    records.ranking = comparison = decision_integrity.Ranking(c["objectives"])
    history = []
    admitted = []
    for i, (env, params) in enumerate(combinations(c, base), 1):
        k = f"D{i:04d}"
        folder = search / k
        records.directory(folder)
        records.selection(folder, params)
        failures, metrics, ranking = evaluate(c, env, folder, records)
        scores = {
            o["id"]: float(v) * (1 if o["sense"] == "min" else -1)
            for o, v in zip(c["objectives"], ranking)
        }
        row = dict(
            id=k,
            status="REJECTED" if failures else "SCREENED",
            reasons=" ".join(failures),
            screen_rank=None,
            rejected_at="screen" if failures else "",
            **{"parameter_" + a: b for a, b in params.items()},
            **{"worst_" + a: b for a, b in metrics.items()},
            **{"objective_" + a: b for a, b in scores.items()},
        )
        row["comparison"] = "REJECTED" if failures else "PENDING"
        if failures and comparison.declared and ranking:
            comparison.interval(ranking, row)
        history.append(row)
        if not failures:
            admitted.append((ranking, k, row, params, env, metrics))
    ranked = sorted(admitted, key=lambda x: (x[0], x[1]))
    front = set(nondominated(ranked))
    for rank, (_, _, row, *_) in enumerate(ranked, 1):
        row["screen_rank"] = rank
    chosen = None
    trial = cad = None
    for ranks, k, row, params, env, expected in ranked:
        best, worst = comparison.interval(ranks, row) if comparison.declared else (ranks, ranks)
        if not comparison.investigate(best, row):
            continue
        trial = search / k
        cad = None
        if "assembly" in c:
            cad = records.assembly(trial / "assembly", resolve(c["assembly"], env))
            if cad["verification_failures"]:
                row.update(
                    status="REJECTED",
                    rejected_at="assembly",
                    reasons="assembly "
                    + ",".join(
                        [
                            f"{source}.{v['id']}({v['failed']})"
                            for source in ("mates", "part_mates")
                            for v in cad[source]
                            if not v["passed"]
                        ]
                        + ["/".join(v["pair"]) for v in cad["interference_mm3"]]
                        + [f"coupling.{v['id']}({v['failed']})" for v in cad.get("coupling_checks",[]) if not v["passed"]]
                        + [
                            f"mount.{v['bolt']}({v['failed']})"
                            for v in cad.get("mount_checks", [])
                            if not v["passed"]
                        ]
                        + [
                            f"access.{v['source']}.{v['bolt']}.{v['side']}({v['nearest']})"
                            for v in cad.get("access", [])
                            if not v["passed"]
                        ]
                        + [
                            f"tooling.{row['part']}.{row['id']}"
                            for row in cad.get("tooling", [])
                            if not row["passed"]
                        ]
                    ),
                )
                continue
        result = {}
        if "validation" in c or (records.robust and cad is not None):
            failed, result, _ = evaluate(c, env, trial, records, True, cad)
            if failed:
                row.update(status="REJECTED", rejected_at="validation", reasons=" ".join(failed))
                continue
        if chosen:
            comparison.rivals.append(k)
            continue
        replay = trial / "repeat"
        records.directory(replay)
        failed, repeat, repeat_rank = evaluate(c, env, replay, records)
        check(
            not failed
            and expected.keys() == repeat.keys()
            and all(
                math.isclose(expected[t], repeat[t], rel_tol=1e-8, abs_tol=1e-12) for t in expected
            )
            and len(ranks) == len(repeat_rank)
            and all(
                math.isclose(x, y, rel_tol=1e-8, abs_tol=1e-12) for x, y in zip(ranks, repeat_rank)
            ),
            "selected design changed on repeat",
        )
        row["status"] = "SELECTED"
        chosen = dict(id=k, parameters=params, metrics={**expected, **result}, folder=f"search/{k}")
        if cad:
            chosen.update(
                solid_count=cad["solids"],
                assembly=f"search/{k}/assembly/assembly.step",
                viewer=f"search/{k}/assembly/viewer.html",
                known_mass_kg=cad["known_mass_kg"],
                total_mass_kg=cad["total_mass_kg"],
                unweighed=cad["unweighed"],
            )
        row["comparison"] = "FIRST_ACROSS_CONDITIONS" if records.robust else "NOMINAL_FIRST"
        comparison.worst = worst
        winner = (
            row,
            trial,
            env,
            cad,
            records.samples.copy(),
            getattr(records, "interfaces", None),
        )
    if chosen:
        selected_row, trial, env, cad, records.samples, interfaces = winner
        if interfaces is not None:
            records.interfaces = interfaces
    for option in history:
        if option["rejected_at"] in ("assembly", "validation"):
            if option["comparison"] in ("POSSIBLE_TIE", "CAN_OVERTAKE"):
                comparison.excluded += 1
                option["comparison"] = "OVERLAP_REJECTED"
            else:
                option["comparison"] = "REJECTED"
    integrity = model_integrity.assess(
        c,
        chosen,
        trial,
        env if chosen else None,
        cad,
        records,
        review["integrity"],
        comparison.summarize(),
        history,
    )
    if records.robust:
        integrity["robustness"] = records.robust.finish(history)
    if integrity["failed"]:
        if chosen:
            selected_row.update(
                status="HELD", reasons="model check failed " + ", ".join(integrity["failed"])
            )
        chosen = None
    for row in history:
        row["screen_frontier"] = row["id"] in front
    units = {
        r["id"]: r["unit"]
        for phase in ("screen", "validation")
        if phase in c
        for r in c[phase]["requirements"]
    }
    records.probes = list(requirement_review.diagnose(c, records.samples))
    result = dict(
        requirement_probes=dict(
            count=len(records.probes),
            attention=sum(
                v["response"] not in ("INCREASING", "DECREASING") for v in records.probes
            ),
        ),
        integrity=integrity,
        status="MODEL_REVIEW_REQUIRED"
        if integrity["failed"]
        else "CHECKED_WITHIN_MODEL"
        if chosen
        else "NO_FEASIBLE_OPTION",
        selected=chosen,
        verification_failures=0 if chosen else 1,
        solver_check_count=len(records.gates),
        candidate_count=len(history),
        screen_pass_count=len(admitted),
        baseline=history[0],
        metric_units=units,
        screen_frontier=sorted(front),
        scope="Discrete options and declared models only. SCREENED rows have no final selection. Inspect comparison and model_checks for coverage. No fabrication, safety or controller approval.",
    )
    return result, history


def solve(c, out, base):
    """Enumerate the approved discrete domain, rank by worst load, retry rejected geometry and verify."""
    from design_report import publish

    backend = Generate(resources(c, base))
    result, history = explore(c, out, base, backend)
    output(out, "candidates.csv", history)
    publish(
        c,
        out,
        result,
        history,
        base,
        backend.gates,
        backend.probes,
        backend.model_checks,
        backend.robust,
    )
    return result


if __name__ == "__main__":
    run(solve)
