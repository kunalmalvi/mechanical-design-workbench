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
        "FAILED.json" not in found and {"case.json", "result.json"} <= found, "failed or incomplete run"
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


def decision(folder, case, result):
    n = count(result["candidate_count"], 1, 5000)
    options = rows(folder / "candidates.csv")
    check(
        len(options) == n and all(r["id"] == f"D{i:04d}" for i, r in enumerate(options, 1)),
        "candidate sequence mismatch",
    )
    check(all(r["status"] in ("SCREENED", "SELECTED", "REJECTED") for r in options), "unknown decision")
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
                all(math.isclose(repeat[k], v, rel_tol=1e-8, abs_tol=1e-12) for k, v in values.items()),
                "repeat mismatch",
            )
    check(
        result["metric_units"] == declared and a["metrics"] == actuals,
        "selected metrics disagree with the load cases",
    )
    check(rows(folder / "requirements.csv") == combined, "requirements summary differs")
    if "assembly" in case:
        cad = load(trial / "assembly/output.json")
        check(
            cad["verification_failures"] == 0
            and a["solid_count"] == cad["solids"]
            and all(a[k] == cad[k] for k in ("known_mass_kg", "total_mass_kg", "unweighed")),
            "assembly mismatch",
        )
        for key, filename in [("assembly", "assembly.step"), ("viewer", "viewer.html")]:
            p = trial / "assembly" / filename
            check(
                a[key] == p.relative_to(folder).as_posix() and p.stat().st_size > 0,
                "missing assembly deliverable",
            )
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


def verify(source, folder, expected=None, pin=None):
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
    check(m["evidence"] == evidence and (expected is None or expected == evidence), "contract mismatch")
    for rel, h in m["files_sha256"].items():
        check(sha(folder / rel) == h, "changed output " + rel)
    result = load(folder / "result.json")
    ok = decision(folder, case, result)
    check(sha(manifest) == digest, "manifest changed during verification")
    return dict(
        status=result["status"],
        checked=ok,
        selected=result["selected"]["id"] if ok else None,
        candidates=result["candidate_count"],
        manifest_sha256=digest,
        contract_checked=expected is not None,
        receipt_checked=pin is not None,
    )
