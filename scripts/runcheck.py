"""Verify a design study against the original inputs and per-load decision records."""

import csv
from decimal import Decimal
import json
import math
import os
from pathlib import Path
from caseio import check, count, dependencies, inventory, load, scalar, script_files, sha
from identity import contract, validate
from selected_checks import table, artifacts
import robustness

SOLVER = Path(__file__).resolve().with_name("design.py")


def output_set(folder, m):
    found = inventory(folder)
    check(
        "FAILED.json" not in found and {"case.json", "result.json"} <= found,
        "failed or incomplete run",
    )
    diff = found.symmetric_difference(m["files_sha256"])
    check(not diff, "changed output inventory " + str(sorted(diff)[:4]))


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        check(
            reader.fieldnames and len(set(reader.fieldnames)) == len(reader.fieldnames),
            "invalid CSV header",
        )
        return list(reader)


def measurements(path, phase, case):
    from engineering_math import margin_to_limit

    specs = case[phase]["requirements"]
    criteria = {r["id"]: r for r in specs}
    expected = {(k, key) for k in robustness.Grid(case).points for key in criteria}
    data = rows(path)
    check(
        expected and len(criteria) == len(specs) and len(data) == len(expected),
        "incomplete load coverage",
    )
    values = {}
    for r in data:
        key = r["id"]
        pair = (r["load"], key)
        check(pair in expected and r["phase"] == phase, "unexpected or repeated load")
        expected.remove(pair)
        ref = criteria[key]
        actual = scalar(float(r["actual"]))
        limit = scalar(ref["limit"])
        op = ref["op"]
        check(
            op in (">=", "<=")
            and r["unit"] == ref["unit"]
            and r["op"] == op
            and float(r["limit"]) == limit,
            "criterion differs from input",
        )
        uncertainty = ref.get("uncertainty", {}).get("bound", 0)
        nominal = margin_to_limit(Decimal(r["actual"]), limit, op)
        margin = margin_to_limit(Decimal(r["actual"]), limit, op, uncertainty)
        check(
            r["passed"] == "True"
            and margin >= 0
            and float(r["margin"]) == margin
            and float(r["uncertainty"]) == uncertainty
            and float(r["nominal_margin"]) == nominal,
            "inconsistent acceptance margin",
        )
        values[pair] = actual
    return data, values


def summarize(case, result, options, checks):
    """Summarize records already checked by decision(). Never rank different units together."""
    chosen = result["selected"]
    files = dict(
        case="case.json",
        report="report.html",
        candidates="candidates.csv",
        verification_plan="verification-plan.csv",
        result="result.json",
        manifest="manifest.json",
    )
    from design_report import search_summary
    from acceptance import coverage

    rejected = [row for row in options if row["status"] == "REJECTED"]
    summary = dict(
        identity={
            key: case[key]
            for key in ("machine", "component", "revision", "component_revision", "configuration")
        },
        scope=result["scope"],
        search=search_summary(case, options),
        coverage=coverage(case),
        loads=list(robustness.Grid(case).points),
        rejected=len(rejected),
        screened_only=sum(row["status"] == "SCREENED" for row in options),
        rejection_examples=[dict(id=row["id"], reasons=row["reasons"]) for row in rejected[:3]],
        parameters={},
        governing=[],
        evidence=files,
    )
    summary["integrity"] = result["integrity"]
    for path in result["integrity"].get("robustness", {}).get("evidence", []):
        files[path.split(".")[0]] = path
    if result["integrity"]["checks"]:
        files["model_checks"] = "model-checks.csv"
    files["requirement_trace"] = "requirement-trace.csv"
    summary["requirement_probes"] = result["requirement_probes"]
    if result["requirement_probes"]["count"]:
        files["requirement_probes"] = "requirement-probes.csv"
    if result["solver_check_count"]:
        files["solver_checks"] = "solver-checks.csv"
    if "redesign" in case:
        files["adjustments"] = "redesign.csv"
        summary["redesign"] = dict(
            baseline=options[0]["id"],
            baseline_status=options[0]["status"],
            reason=options[0]["reasons"],
            changes={}
            if chosen is None
            else {
                k: dict(
                    initial=case["parameters"][k][1],
                    selected=chosen["parameters"][k],
                    unit=spec["unit"],
                )
                for k, spec in case["redesign"]["adjustable"].items()
            },
        )
    if chosen is None:
        return summary
    files["requirements"] = "requirements.csv"
    files["trial"] = chosen["folder"]
    for key, value in chosen["parameters"].items():
        units = case["parameters"][key][0] if key in case["parameters"] else None
        summary["parameters"][key] = dict(value=value, unit=units)
    groups = {}
    for row in checks:
        groups.setdefault(row["id"], []).append(row)
    for key, group in groups.items():
        top = chosen["metrics"][key]
        extreme = min if group[0]["op"] == ">=" else max
        demand = extreme(Decimal(row["actual"]) for row in group)
        worst = [row for row in group if Decimal(row["actual"]) == demand]
        r = worst[0]
        summary["governing"].append(
            dict(
                id=key,
                phase=r["phase"],
                loads=[row["load"] for row in worst],
                actual=top,
                unit=r["unit"],
                op=r["op"],
                limit=float(r["limit"]),
                margin=float(r["margin"]),
                nominal_margin=float(r["nominal_margin"]),
                uncertainty=float(r["uncertainty"]),
                uncertainty_basis=r["uncertainty_basis"],
            )
        )
    if "assembly" in case:
        files.update(step=chosen["assembly"], viewer=chosen["viewer"])
        summary["assembly"] = {
            k: chosen[k] for k in ("solid_count", "known_mass_kg", "total_mass_kg", "unweighed")
        }
    return summary


def verify_interfaces(folder, model, cad, *, allow_rejected=False):
    """Replay both measurement sets without loading a CAD kernel or trusting stored pass flags."""
    from interfaces import assess
    from dfx_common import unique
    from assembly_records import articles_from_measurements, failure_count
    from engineering_math import name

    import mounts
    import couplings

    model, seats = couplings.expand(model)
    model, plans = mounts.expand(model)
    check(exact(seats, cad.get("couplings", {})), "coupling specification mismatch")
    if seats:
        evidence = couplings.assess(model, seats, cad, cad["coupling_measurements"])
        for k, data in evidence.items():
            check(exact(cad[k], data), "coupling evidence mismatch")
            table(folder / (k + ".csv"), data)
    else:
        check(
            "coupling_measurements" not in cad
            and all(
                k not in cad and not (folder / (k + ".csv")).exists() for k in couplings.TABLES
            ),
            "unexpected coupling evidence",
        )
    check(exact(plans, cad.get("mounts", {})), "mount specification mismatch")
    from rotor_profile import records as rotor_records

    check(exact(rotor_records(model, cad), cad.get("rotors", {})), "rotor profile mismatch")
    from gear_profile import records as gear_records

    check(exact(gear_records(model, cad), cad.get("gears", {})), "gear profile mismatch")
    expected = model["mates"]
    check(isinstance(expected, list), "missing mate list")
    ids = set()
    for m in expected:
        unique(m["id"], ids)
        check(m["a"] in cad["parts"] and m["b"] in cad["parts"], "unknown interface occurrence")

    occurrence_ids = [name(o["id"]) for o in model["occurrences"]]
    check(
        occurrence_ids == list(cad["parts"])
        and count(cad["solids"], 1, 10**9) == len(occurrence_ids),
        "assembly occurrence mismatch",
    )
    pairs = set()
    for overlap in cad["interference_mm3"]:
        a, b = overlap["pair"]
        pair = frozenset((a, b))
        check(
            len(pair) == 2 and pair <= cad["parts"].keys() and pair not in pairs,
            "invalid interfering pair",
        )
        pairs.add(pair)
        volume = scalar(overlap["volume_mm3"], 1e-6)
        check(
            volume <= min(cad["parts"][k]["volume_mm3"] for k in pair) * (1 + 1e-8) + 1e-6,
            "invalid overlap volume",
        )
    articles, missing, mass = articles_from_measurements(model, cad)
    check(
        exact(articles, cad["articles"])
        and missing == cad["unweighed"]
        and exact(cad["known_mass_kg"], mass)
        and exact(cad["total_mass_kg"], None if missing else mass),
        "assembly mass or quantities mismatch",
    )
    check(
        math.isclose(
            scalar(cad["round_trip_volume_mm3"], 0),
            sum(p["volume_mm3"] for p in cad["parts"].values()),
            rel_tol=1e-12,
        ),
        "assembly volume mismatch",
    )
    table(folder / "articles.csv", articles)
    for file in [
        folder / "assembly.step",
        folder / "viewer.html",
        *(folder / "parts" / (key + ".step") for key in occurrence_ids),
    ]:
        check(
            file.is_file() and file.stat().st_size > 0, "missing assembly deliverable " + file.name
        )
    records = cad["mate_measurements"]
    check(set(records) == {"assembly", "parts"}, "missing STEP measurement set")
    for source, key in (("assembly", "mates"), ("parts", "part_mates")):
        facts = records[source]
        check(len(facts) == len(expected), "incomplete interface measurements")
        replay = [assess(m, f, cad.get("gears")) for m, f in zip(expected, facts, strict=True)]
        check(exact(replay, cad[key]), "interface check mismatch")
        if replay:
            table(folder / (key + ".csv"), replay)
    import manufacturing

    reports = manufacturing.evidence(expected, records, seats)
    for k in manufacturing.TABLES:
        if k in reports:
            check(exact(cad[k], reports[k]), "manufacturing evidence mismatch")
            table(folder / (k + ".csv"), reports[k])
        else:
            check(k not in cad and not (folder / (k + ".csv")).exists(),
                  "unexpected manufacturing evidence")
    from features import plan

    tooling = plan(model)
    check(exact(tooling, cad.get("tooling", [])), "tooling evidence mismatch")
    if tooling:
        table(folder / "tooling.csv", tooling)
    else:
        check(not (folder / "tooling.csv").exists(), "unexpected cutter records")
    if plans:
        for facts in records.values():
            mounts.check_positions(plans, facts)
        checks, access = mounts.assess(plans, cad["parts"], cad["mount_measurements"])
        for key, data in (("mount_checks", checks), ("access", access)):
            check(exact(cad[key], data), "mount evidence mismatch")
            table(folder / (key + ".csv"), data)
    else:
        check(
            not {"mount_measurements", "mount_checks", "access"}.intersection(cad)
            and not any((folder / p).exists() for p in ("mount_checks.csv", "access.csv")),
            "unexpected mount evidence",
        )
    failures = failure_count(cad, cad["mates"], cad["part_mates"])
    check(
        exact(failures, cad["verification_failures"]) and (allow_rejected or not failures),
        "assembly verification count mismatch",
    )
    return [
        {
            k: row[k]
            for k in (
                "id", "kind", "basis", "limiting", "margin_mm",
                "governing_corner", "radial_margin_mm", "inspection",
                "stations", "expected_gap_mm", "max_difference_mm", "min_gap_mm",
            )
            if k in row and (k != "min_gap_mm" or row["kind"] == "roll")
        } | {"source": source}
        for source, key in (("assembly", "mates"), ("parts", "part_mates"))
        for row in cad[key]
    ]


def exact(a, b):
    """Keep boolean flags distinct from numbers, including inside resolved solver inputs."""
    return json.dumps(a, sort_keys=True, allow_nan=False) == json.dumps(
        b, sort_keys=True, allow_nan=False
    )


class Replay:
    """Consume solver artifacts without importing or executing a native solver."""

    def __init__(self):
        self.gates = []
        self.samples = {}
        self.directories = {}
        self.interfaces = []

    def directory(self, path):
        if path.parent in self.directories:
            self.directories[path.parent].add(path.name)
        self.directories[path] = set()

    def selection(self, folder, params):
        check(
            exact(load(folder / "selection.json"), params),
            f"{folder.name} differs from design grid",
        )

    def analysis(self, solver, params, location, assembly):
        from selected_checks import numerical, plate_evidence, service_evidence

        self.directories[location.parent].add(location.name)
        check(
            exact(load(location / "input.json"), params), f"analysis input mismatch at {location}"
        )
        r = load(location / "output.json")
        check(isinstance(r, dict), "invalid solver record")
        import solver_records

        if solver in solver_records.TABLES and (solver != "joint" or params["model"] == "preload"):
            solver_records.verify(solver, params, r, location)
        elif solver in ("kinematics", "articulation"):
            import kinematics
            from selected_checks import same

            motion = params if solver == "kinematics" else params["motion"]
            predicted = kinematics.solve(motion, None, None)
            if solver == "articulation":
                from articulation import verify

                verify(params, r, predicted, location, assembly)
            else:
                check(same(predicted, r), "joint solution differs")
            for filename, data in kinematics.tables(r).items():
                table(location / filename, data)
        elif solver in ("transmission", "loadpath"):
            numerical(solver, params, r, location)
        elif solver in ("variation", "route", "component"):
            import variation, route, component

            module = {"variation": variation, "route": route, "component": component}[solver]
            expected = module.solve(params, None, None)
            check(exact(expected, r), solver + " replay mismatch")
            if solver == "variation":
                table(location / "bounds.csv", list(expected["responses"].values()))
                table(location / "sensitivity.csv", expected["sensitivity"])
            elif solver == "route":
                table(location / "route.csv", expected["operations"])
            else:
                table(location / "capacity.csv", expected["checks"])
        elif solver == "convergence":
            import convergence

            check(
                exact(convergence.study(params, location, assembly or location, replay=True), r),
                "mesh refinement replay mismatch",
            )
        elif solver == "plate":
            plate_evidence(params, r, location, assembly)
        elif solver == "service":
            service_evidence(params, r, location, assembly)
        return r

    def reuse(self, solver, params, location, assembly, source):
        result = self.analysis(solver, params, location, assembly)
        check(exact(result, load(source / "output.json")), "reused solver result changed")
        return result

    def checks(self, folder, values):
        if values:
            table(folder / "checks.csv", values)
        else:
            check(not (folder / "checks.csv").exists(), f"unexpected checks in {folder}")

    def assembly(self, folder, model):
        self.directories[folder.parent].add(folder.name)
        check(exact(load(folder / "model.json"), model), f"resolved model mismatch at {folder}")
        cad = load(folder / "output.json")
        interfaces = verify_interfaces(folder, model, cad, allow_rejected=True)
        if folder.parent.parent.name not in ("challenges", "variants"):
            self.interfaces = interfaces
        return cad

    def finish(self):
        for folder, expected in self.directories.items():
            # Extraction may omit an empty folder for a formula-only load.
            if not folder.exists() and not expected:
                continue
            actual = {p.name for p in folder.iterdir() if p.is_dir()}
            missing = {k for k in expected - actual if self.directories.get(folder / k) != set()}
            check(
                not missing and actual <= expected,
                f"unexpected or missing search stages at {folder}",
            )


def replay_search(folder, case, result, source_dir):
    from design import explore
    from design_report import render

    study = {k: v for k, v in case.items() if k not in ("basis_files", "evidence_identity")}
    check(source_dir is not None or "catalog_file" not in study, "missing catalogue base")
    backend = Replay()
    expected, history = explore(study, folder, source_dir or folder, backend)
    backend.finish()
    table(folder / "candidates.csv", history)
    check(
        exact(result, expected), "search result differs from replayed ranking, counts or selection"
    )
    page, tables = render(
        study,
        folder,
        expected,
        history,
        source_dir or folder,
        backend.gates,
        backend.probes,
        backend.model_checks,
        backend.robust,
    )
    for filename in (
        "decision.csv",
        "sources.csv",
        "requirements.csv",
        "verification-plan.csv",
        "solver-checks.csv",
        "requirement-trace.csv",
        "requirement-probes.csv",
        "model-checks.csv",
        "redesign.csv",
        "routes.csv",
        *robustness.TABLES,
    ):
        if filename in tables:
            table(folder / filename, tables[filename])
        else:
            check(not (folder / filename).exists(), "unexpected " + filename)
    check((folder / "report.html").read_text(encoding="utf-8") == page, "design report mismatch")
    return backend.interfaces


def decision(folder, case, result, details=None, *, source_dir=None):
    n = count(result["candidate_count"], 1, 5000)
    options = rows(folder / "candidates.csv")
    check(
        len(options) == n and all(r["id"] == f"D{i:04d}" for i, r in enumerate(options, 1)),
        "candidate sequence mismatch",
    )
    check(
        all(r["status"] in ("SCREENED", "SELECTED", "REJECTED", "HELD") for r in options),
        "unknown decision",
    )
    selected = [r for r in options if r["status"] == "SELECTED"]
    a = result["selected"]
    failures = count(result["verification_failures"], 0, 10**9)
    check((folder / "report.html").stat().st_size > 0, "empty report")
    if a is None:
        check(
            failures
            and not selected
            and (
                (
                    result["status"] == "NO_FEASIBLE_OPTION"
                    and all(r["status"] == "REJECTED" for r in options)
                )
                or (
                    result["status"] == "MODEL_REVIEW_REQUIRED"
                    and result["integrity"]["failed"]
                    and (
                        sum(r["status"] == "HELD" for r in options) == 1
                        or all(r["status"] == "REJECTED" for r in options)
                    )
                )
            ),
            "inconsistent rejection record",
        )
        replay_search(folder, case, result, source_dir)
        if details is not None:
            details.update(summarize(case, result, options, []))
        return False
    check(
        result["status"] == "CHECKED_WITHIN_MODEL"
        and not failures
        and len(selected) == 1
        and selected[0]["id"] == a["id"],
        "invalid selected option",
    )
    trial = folder / "search" / a["id"]
    check(
        a["folder"] == "search/" + a["id"] and load(trial / "selection.json") == a["parameters"],
        "wrong trial parameters",
    )
    declared = {}
    labels = robustness.Grid(case).points
    actuals = {}
    combined = []
    for phase in ("screen", "validation"):
        if phase not in case:
            continue
        data, values = measurements(trial / phase / "checks.csv", phase, case)
        combined.extend(data)
        for r in case[phase]["requirements"]:
            key = r["id"]
            check(key not in declared, "duplicate criterion")
            declared[key] = r["unit"]
            fn = min if r["op"] == ">=" else max
            actuals[key] = fn(values[load_name, key] for load_name in labels)
        if phase == "screen":
            _, repeat = measurements(trial / "repeat/screen/checks.csv", phase, case)
            check(
                all(
                    math.isclose(repeat[k], v, rel_tol=1e-8, abs_tol=1e-12)
                    for k, v in values.items()
                ),
                "repeat mismatch",
            )
    check(
        result["metric_units"] == declared and a["metrics"] == actuals,
        "selected metrics disagree with the load cases",
    )
    check(rows(folder / "requirements.csv") == combined, "requirements summary differs")
    interfaces = replay_search(folder, case, result, source_dir)
    proof = artifacts(case | dict(loads=labels), trial)
    if details is not None:
        details.update(summarize(case, result, options, combined))
        if proof:
            details["analyses"] = proof
            for phase in ("screen", "validation"):
                for spec in case.get(phase, {}).get("analyses", []):
                    if spec["solver"] == "rotor":
                        from rotor import summary

                        group = "rotors"
                    elif spec["solver"] == "routing":
                        from routing import summary

                        group = "routing"
                    elif spec["solver"] == "boring":
                        from boring import summary

                        group = "boring"
                    elif spec["solver"] == "drivetrain":
                        from drivetrain import summary

                        group = "drivetrains"
                    elif spec["solver"] == "spur":
                        from spur import summary

                        group = "gears"
                    else:
                        continue
                    for label in labels:
                        data = load(trial / phase / label / spec["id"] / "output.json")
                        details.setdefault(group, []).append(
                            dict(phase=phase, analysis=spec["id"], load=label, **summary(data))
                        )
            for label in labels:
                for spec in case.get("validation", {}).get("analyses", []):
                    if spec["solver"] == "loadpath" and "return_loads" in spec["case"]:
                        data = load(trial / "validation" / label / spec["id"] / "output.json")
                        details.setdefault("preload_windows", []).extend(
                            dict(load=label, analysis=spec["id"], **w)
                            for w in data["preload_windows"]
                        )
        if "assembly" in case:
            details["assembly"]["interfaces"] = interfaces
            if any("manufacturing" in m for m in case["assembly"]["mates"]):
                import manufacturing

                installed = load(trial / "assembly/output.json")
                for key in manufacturing.TABLES:
                    details["evidence"][key] = a["folder"] + "/assembly/" + key + ".csv"
                details["assembly"]["bore_access"] = installed["bore_access"]
                details["assembly"]["fit_limits"] = installed["fit_limits"]
            if "couplings" in case["assembly"]:
                from couplings import TABLES

                installed = load(trial / "assembly/output.json")
                for key in ("coupling_checks", "service_routes", "constraint_stages"):
                    details["assembly"][key] = installed[key]
                for key in TABLES:
                    details["evidence"][key] = a["folder"] + "/assembly/" + key + ".csv"
            if "mounts" in case["assembly"]:
                for key in ("mount_checks", "access"):
                    details["evidence"][key] = a["folder"] + "/assembly/" + key + ".csv"
            if interfaces:
                for table in ("mates", "part_mates"):
                    details["evidence"][table] = a["folder"] + "/assembly/" + table + ".csv"
    return True


def binding(source):
    case = load(source)
    check(isinstance(case, dict), "expected case object")
    paths = dependencies(case, source.parent, SOLVER.name)
    inputs = {p: sha(p) for p in paths}
    scripts = script_files(SOLVER)
    ident = case.get("evidence_identity")
    evidence = None
    if ident is not None:
        validate(ident, case, SOLVER.name)
        evidence = contract(
            ident,
            sha(source),
            {os.path.relpath(p, source.parent): h for p, h in inputs.items()},
            scripts,
        )
    return case, inputs, scripts, evidence


def verify(source, folder, expected=None, pin=None, *, details=False):
    source = Path(source).resolve()
    folder = Path(folder).resolve()
    manifest = folder / "manifest.json"
    digest = sha(manifest)
    if pin is not None:
        check(pin == digest, "manifest receipt mismatch")
    m = load(manifest)
    check(m["format"] == 2 and m["solver"] == SOLVER.name, "requires a format 2 design run")
    output_set(folder, m)
    check(sha(source) == sha(folder / "case.json"), "original case changed")
    case, inputs, scripts, evidence = binding(source)
    check(
        m["inputs_sha256"] == {os.path.relpath(p, folder): h for p, h in inputs.items()},
        "input dependencies changed",
    )
    check(m["scripts_sha256"] == scripts, "implementation changed")
    check(
        m["evidence"] == evidence and (expected is None or expected == evidence),
        "contract mismatch",
    )
    for rel, h in m["files_sha256"].items():
        check(sha(folder / rel) == h, "changed output " + rel)
    result = load(folder / "result.json")
    summary = {} if details else None
    ok = decision(folder, case, result, summary, source_dir=source.parent)
    check(sha(manifest) == digest, "manifest changed during verification")
    record = dict(
        status=result["status"],
        checked=ok,
        selected=result["selected"]["id"] if ok else None,
        candidates=result["candidate_count"],
        requirement_probes=result["requirement_probes"],
        integrity=result["integrity"],
        manifest_sha256=digest,
        contract_checked=expected is not None,
        receipt_checked=pin is not None,
    )
    if details:
        record["details"] = summary
    return record
