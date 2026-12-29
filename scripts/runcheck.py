"""Verify a design study against the original inputs and per-load decision records."""

import csv
import math
import os
from pathlib import Path
from caseio import check, count, dependencies, inventory, load, scalar, script_files, sha
from identity import contract, validate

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
    specs = case[phase]["requirements"]
    criteria = {r["id"]: r for r in specs}
    expected = {(k, key) for k in case["loads"] for key in criteria}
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
        margin = actual - limit if op == ">=" else limit - actual
        check(
            r["passed"] == "True"
            and margin >= 0
            and math.isclose(float(r["margin"]), margin, rel_tol=1e-12, abs_tol=1e-12),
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
        result="result.json",
        manifest="manifest.json",
    )
    rejected = [row for row in options if row["status"] == "REJECTED"]
    summary = dict(
        identity={
            key: case[key]
            for key in ("machine", "component", "revision", "component_revision", "configuration")
        },
        scope=result["scope"],
        loads=list(case["loads"]),
        rejected=len(rejected),
        screened_only=sum(row["status"] == "SCREENED" for row in options),
        rejection_examples=[dict(id=row["id"], reasons=row["reasons"]) for row in rejected[:3]],
        parameters={},
        governing=[],
        evidence=files,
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
        worst = [row for row in group if float(row["actual"]) == top]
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
            )
        )
    if "assembly" in case:
        files.update(step=chosen["assembly"], viewer=chosen["viewer"])
        summary["assembly"] = {
            k: chosen[k] for k in ("solid_count", "known_mass_kg", "total_mass_kg", "unweighed")
        }
    return summary


def verify_interfaces(folder, model, cad):
    """Replay both measurement sets without loading a CAD kernel or trusting stored pass flags."""
    from interfaces import assess
    from dfx_common import unique

    expected = model["mates"]
    check(isinstance(expected, list), "missing mate list")
    ids = set()
    for m in expected:
        unique(m["id"], ids)
        check(m["a"] in cad["parts"] and m["b"] in cad["parts"], "unknown interface occurrence")
    check(
        not cad["interference_mm3"] and len(cad["parts"]) == cad["solids"],
        "assembly interference or missing solid",
    )
    occurrence_ids = [o["id"] for o in model["occurrences"]]
    check(occurrence_ids == list(cad["parts"]), "assembly occurrence mismatch")
    records = cad["mate_measurements"]
    check(set(records) == {"assembly", "parts"}, "missing STEP measurement set")
    for source, key in (("assembly", "mates"), ("parts", "part_mates")):
        facts = records[source]
        check(len(facts) == len(expected), "incomplete interface measurements")
        replay = [assess(m, f) for m, f in zip(expected, facts, strict=True)]
        check(
            replay == cad[key] and all(row["passed"] for row in replay), "interface check mismatch"
        )
        if not replay:
            continue
        columns = {k for row in replay for k in row}

        def cell(v):
            if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")):
                return "'" + v
            return str(v)

        text = [{k: cell(r.get(k, "")) for k in columns} for r in replay]
        check(rows(folder / (key + ".csv")) == text, "interface table mismatch")
    return [
        {k: row[k] for k in ("id", "kind", "basis", "limiting", "margin_mm")} | {"source": source}
        for source, key in (("assembly", "mates"), ("parts", "part_mates"))
        for row in cad[key]
    ]


def selected_environment(case, selected, source_dir):
    """Bind the model to the selected combination, including any catalogue parameters."""
    from design import combinations
    from itertools import islice

    idx = int(selected["id"][1:]) - 1
    pair = next(islice(combinations(case, source_dir), idx, idx + 1), None)
    check(
        pair is not None and pair[1] == selected["parameters"],
        "selected parameters differ from design grid",
    )
    return pair[0]


def decision(folder, case, result, details=None, *, source_dir=None):
    n = count(result["candidate_count"], 1, 5000)
    options = rows(folder / "candidates.csv")
    check(
        len(options) == n and all(r["id"] == f"D{i:04d}" for i, r in enumerate(options, 1)),
        "candidate sequence mismatch",
    )
    check(
        all(r["status"] in ("SCREENED", "SELECTED", "REJECTED") for r in options),
        "unknown decision",
    )
    selected = [r for r in options if r["status"] == "SELECTED"]
    a = result["selected"]
    failures = count(result["verification_failures"], 0, 10**9)
    check((folder / "report.html").stat().st_size > 0, "empty report")
    if a is None:
        check(
            result["status"] == "NO_FEASIBLE_OPTION"
            and failures
            and all(r["status"] == "REJECTED" for r in options),
            "inconsistent rejection record",
        )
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
            actuals[key] = fn(values[load_name, key] for load_name in case["loads"])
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
    from selected_checks import review, METHODS
    from engineering_math import resolve

    special = any(
        spec["solver"] in METHODS
        for phase in ("screen", "validation")
        for spec in case.get(phase, {}).get("analyses", [])
    )
    cad = None
    if special or "assembly" in case:
        check(source_dir is not None or "catalog_file" not in case, "missing catalogue base")
        env = selected_environment(case, a, source_dir or folder)
    if "assembly" in case:
        cad = load(trial / "assembly/output.json")
        check(
            cad["verification_failures"] == 0
            and a["solid_count"] == cad["solids"]
            and all(a[k] == cad[k] for k in ("known_mass_kg", "total_mass_kg", "unweighed")),
            "assembly mismatch",
        )
        model = load(trial / "assembly/model.json")
        check(
            resolve(case["assembly"], env) == model,
            "resolved model differs from selected inputs",
        )
        interfaces = verify_interfaces(trial / "assembly", model, cad)
        for key, filename in [("assembly", "assembly.step"), ("viewer", "viewer.html")]:
            p = trial / "assembly" / filename
            check(
                a[key] == p.relative_to(folder).as_posix() and p.stat().st_size > 0,
                "missing assembly deliverable",
            )
    proof = review(case, env, trial, cad, combined) if special else {}
    if details is not None:
        details.update(summarize(case, result, options, combined))
        if proof:
            details["analyses"] = proof
        if "assembly" in case:
            details["assembly"]["interfaces"] = interfaces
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
        manifest_sha256=digest,
        contract_checked=expected is not None,
        receipt_checked=pin is not None,
    )
    if details:
        record["details"] = summary
    return record
