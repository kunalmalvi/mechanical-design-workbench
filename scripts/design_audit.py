"""Compare two controlled designs or correlate a selected load-case prediction with external measurements."""

import csv
from pathlib import Path
from caseio import check, fields, load, run, scalar, sha
from dfx_common import txt, rows, output, nn
from engineering_math import unit


def originals(c, base, out=None):
    paths = []
    for key in ("current", "prior"):
        if key not in c:
            continue
        raw = Path(c[key])
        folder = (base / raw).resolve()
        check(
            not raw.is_absolute()
            and folder.is_relative_to(base.resolve())
            and folder.is_dir()
            and (out is None or not out.resolve().is_relative_to(folder)),
            "use a separate complete design run",
        )
        m = load(folder / "manifest.json")
        for rel in m["inputs_sha256"]:
            item = (folder / rel).resolve()
            check(
                item.is_relative_to(base.resolve()) and item.is_file(),
                "preserve local input records",
            )
            paths.append(item)
        for path in folder.rglob("*"):
            check(not path.is_symlink(), "linked file in evidence")
            if path.is_file():
                paths.append(path)
    return paths


def read(folder, base):
    m = load(folder / "manifest.json")
    check(
        m["solver"] == "design.py" and not (folder / "FAILED.json").exists(),
        "successful design study required",
    )
    trace = {
        str(p.relative_to(folder))
        for p in folder.rglob("*")
        if p.is_file() and p != folder / "manifest.json"
    }
    check(trace == set(m["files_sha256"]), "missing or untracked design files")
    check(
        {"result.json", "case.json", "requirements.csv", "candidates.csv"}
        <= set(m["files_sha256"]),
        "missing decision records",
    )
    for name, digest in m["files_sha256"].items():
        p = (folder / name).resolve()
        check(p.is_relative_to(folder.resolve()) and sha(p) == digest, "modified evidence " + name)
    for name, digest in m["inputs_sha256"].items():
        p = (folder / name).resolve()
        check(
            p.is_relative_to(base.resolve()) and sha(p) == digest,
            "modified or external source " + name,
        )
    result = load(folder / "result.json")
    check(result["verification_failures"] == 0 and result["selected"], "no selected option")
    from caseio import script_files
    from runcheck import SOLVER, decision

    check(
        m["format"] == 2 and m["scripts_sha256"] == script_files(SOLVER),
        "rebuild with the current implementation before comparing decisions",
    )
    case = load(folder / "case.json")
    source_dir = None
    if "catalog_file" in case:
        # An exploratory run may have no separately archived original case path.
        # Use only dependencies that have already passed boundary and digest checks.
        relative = Path(case["catalog_file"])
        check(
            relative.parts and not relative.is_absolute() and ".." not in relative.parts,
            "invalid catalogue path",
        )
        paths = [(folder / rel).resolve() for rel in m["inputs_sha256"]]
        matches = [p for p in paths if p.parts[-len(relative.parts) :] == relative.parts]
        check(len(matches) == 1, "missing or ambiguous catalogue in audit dependencies")
        source_dir = matches[0].parents[len(relative.parts) - 1]
    check(decision(folder, case, result, source_dir=source_dir), "unverified decision")
    return case, result["selected"], m


def changes(old, new, key=""):
    if type(old) == type(new) and isinstance(old, (dict, list)):
        a, b = (old, new) if isinstance(old, dict) else (dict(enumerate(old)), dict(enumerate(new)))
        for k in sorted(a.keys() | b.keys()):
            path = key + "/" + str(k)
            if k not in a or k not in b:
                yield dict(field=path, prior=a.get(k), current=b.get(k))
            else:
                yield from changes(a[k], b[k], path)
    elif type(old) != type(new) or old != new:
        yield dict(field=key, prior=old, current=new)


def solve(c, out, base):
    common = "machine component revision component_revision configuration current"
    check(("prior" in c) != ("measurements_csv" in c), "choose a change or measurement study")
    fields(
        c, common + (" prior reason" if "prior" in c else " measurements_csv basis origin limits")
    )
    current = base / c["current"]
    case, chosen, manifest = read(current, base)
    for k in common.split()[:-1]:
        check(case[k] == txt(c[k]), "wrong design identity " + k)
    if "prior" in c:
        txt(c["reason"])
        old, former, archive = read(base / c["prior"], base)
        check(all(old[k] == case[k] for k in ("machine", "component")), "unrelated design")
        check(
            any(old[k] != case[k] for k in ("revision", "component_revision", "configuration")),
            "give the new baseline a distinct identity",
        )
        diffs = list(
            changes(
                dict(
                    case=old,
                    selection=former,
                    inputs=archive["inputs_sha256"],
                    scripts=archive["scripts_sha256"],
                ),
                dict(
                    case=case,
                    selection=chosen,
                    inputs=manifest["inputs_sha256"],
                    scripts=manifest["scripts_sha256"],
                ),
            )
        )
        output(out, "changes.csv", diffs)
        impacted = sorted(set(former["metrics"]) | set(chosen["metrics"]))
        uold = load(base / c["prior"] / "result.json")["metric_units"]
        unew = load(current / "result.json")["metric_units"]
        output(
            out,
            "recheck.csv",
            [
                dict(
                    id=k,
                    prior=former["metrics"].get(k),
                    current=chosen["metrics"].get(k),
                    prior_unit=uold.get(k),
                    current_unit=unew.get(k),
                    action="Review again",
                )
                for k in impacted
            ],
        )
        return dict(
            change_count=len(diffs),
            affected_count=len(impacted),
            status="REVIEW_REQUIRED",
            verification_failures=1,
            scope="Conservative recheck list. Review changed drawings, limits, loads, PLC and unmodeled dependencies separately.",
        )
    txt(c["basis"])
    check(c["origin"] in ("measured", "exercise"), "identify the observation origin")
    with (current / "requirements.csv").open(encoding="utf-8-sig") as f:
        reference = {(r["load"], r["id"]): r for r in csv.DictReader(f)}
    accepted = {}
    for r in rows(c["limits"]):
        fields(r, "load id unit max_error")
        k = (r["load"], r["id"])
        check(
            k not in accepted and k in reference and unit(r["unit"]) == unit(reference[k]["unit"]),
            "unknown, repeated or mislabeled criterion",
        )
        accepted[k] = nn(r["max_error"])
    records = []
    seen = set()
    with (base / c["measurements_csv"]).open(encoding="utf-8-sig") as f:
        table = csv.DictReader(f)
        check(
            table.fieldnames
            == "machine revision component component_revision configuration load id unit observed uncertainty instrument record".split(),
            "unexpected observation columns",
        )
        for r in table:
            check(
                all(r[k] == case[k] for k in common.split()[:-1]), "measurement identity mismatch"
            )
            key = (r["load"], r["id"])
            check(
                key in accepted and (key, txt(r["record"])) not in seen,
                "duplicate or wrong observation",
            )
            seen.add((key, r["record"]))
            ref = reference[key]
            u = ref["unit"]
            check(
                unit(u) == unit(r["unit"]),
                "report measurement and absolute uncertainty in the declared unit",
            )
            predicted = scalar(float(ref["actual"]))
            actual = scalar(float(r["observed"]))
            uncertainty = nn(float(r["uncertainty"]))
            error = actual - predicted
            bound = abs(error) + uncertainty
            records.append(
                dict(
                    load=key[0],
                    id=key[1],
                    instrument=txt(r["instrument"]),
                    record=r["record"],
                    unit=u,
                    predicted=predicted,
                    observed=actual,
                    error=error,
                    bound=bound,
                    allowed=accepted[key],
                    passed=bound <= accepted[key],
                )
            )
    check({k for k, record in seen} == set(accepted), "incomplete measurement coverage")
    output(out, "residuals.csv", records)
    failures = sum(not r["passed"] for r in records)
    return dict(
        observation_count=len(records),
        failed_count=failures,
        origin=c["origin"],
        verification_failures=failures + int(c["origin"] == "exercise"),
        scope="Absolute discrepancy plus reported uncertainty. Check calibration, sampling and traceability independently. Exercises cannot qualify physical results.",
    )


if __name__ == "__main__":
    run(solve)
