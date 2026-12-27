"""Freeze a numeric evidence contract before a calculation. Standalone cases remain usable."""

import argparse, hashlib, json, os, re
from pathlib import Path
from caseio import check, fields, load, sha
from dfx_common import txt

KEYS = "machine revision component component_revision configuration solver"


def validate(identity, case, solver):
    fields(identity, KEYS)
    for key, value in identity.items():
        check(value == txt(value) and value.isprintable(), "invalid identity value for " + key)
    check(
        re.fullmatch(r"[a-zA-Z0-9_-]+\.py", solver) and identity["solver"] == solver,
        "wrong evidence solver",
    )
    if solver in ("plate.py", "sheet.py"):
        check(
            (case.get("drawing"), case.get("revision"))
            == (identity["component"], identity["component_revision"]),
            "drawing or component revision differs from evidence identity",
        )
    if solver in ("dfx.py", "lifecycle.py"):
        check(
            (case.get("machine"), case.get("revision")) == (identity["machine"], identity["revision"]),
            "machine revision differs from evidence identity",
        )
    if solver in ("design.py", "design_audit.py"):
        check(
            all(case.get(k) == identity[k] for k in KEYS.split() if k != "solver"),
            "design component, machine revision or configuration mismatch",
        )
    if solver == "change.py":
        check(
            (case.get("component"), case.get("new_revision"))
            == (identity["component"], identity["component_revision"]),
            "change record does not match target component revision",
        )
    if solver == "cutcheck.py":
        check(bool(case.get("step")), "project DXF evidence requires an independent STEP")
    return identity


def fingerprint(table):
    payload = json.dumps(table, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf8")
    return hashlib.sha256(payload).hexdigest()


def contract(identity, case_hash, dependencies, scripts):
    check(identity["solver"] in scripts, "missing solver source in contract")
    return dict(
        identity=identity,
        case_sha256=case_hash,
        dependencies_sha256=fingerprint(dependencies),
        implementation_sha256=fingerprint(scripts),
    )


def validate_contract(lock, spec):
    fields(lock, "identity case_sha256 dependencies_sha256 implementation_sha256")
    ident = lock["identity"]
    fields(ident, KEYS)
    check(all(v == txt(v) for v in ident.values()), "empty evidence identity")
    check(
        ident["machine"] == spec["machine"] and ident["revision"] == spec["revision"],
        "wrong machine revision",
    )
    for key, value in lock.items():
        if key != "identity":
            check(
                isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value),
                "invalid contract digest",
            )


def freeze(case_path, identity, path):
    from caseio import dependencies, script_files

    case_path = case_path.resolve()
    check(path.parent.resolve() == case_path.parent, "keep locked case beside the design inputs")
    raw = load(case_path)
    check("evidence_identity" not in raw, "freeze the original unbound case")
    solver = identity["solver"]
    validate(identity, raw, solver)
    scripts = script_files(Path(__file__).resolve().with_name(solver))
    files = dependencies(raw, case_path.parent, solver)
    check(path.resolve() not in files, "cannot overwrite an input")
    deps = {os.path.relpath(f, case_path.parent): sha(f) for f in files}
    raw["evidence_identity"] = identity
    with path.open("x", encoding="utf8") as f:
        json.dump(raw, f, ensure_ascii=False, allow_nan=False, indent=2)
        f.write("\n")
    return contract(identity, sha(path), deps, scripts)


def verify(root, row, folder, manifest, spec, record):
    lock = row.get("evidence")
    check(lock is not None, "missing frozen evidence contract")
    validate_contract(lock, spec)
    case = load(folder / "case.json")
    ident = case.get("evidence_identity")
    check(
        ident == lock["identity"],
        "wrong or missing machine, revision, component, configuration or solver",
    )
    validate(ident, case, manifest["solver"])
    link = manifest.get("case_source")
    check(isinstance(link, str) and link, "missing original input location")

    def tracked(rel):
        check(not Path(rel).is_absolute(), "external project input")
        p = (folder / rel).resolve()
        check(
            p.is_relative_to(root) and not p.is_relative_to(folder),
            "input must be outside run and inside project",
        )
        return record(str(p.relative_to(root)))

    original = tracked(link)
    check(
        sha(original) == sha(folder / "case.json") == lock["case_sha256"],
        "unapproved or changed design case",
    )
    deps = {}
    for rel, digest in manifest["inputs_sha256"].items():
        p = tracked(rel)
        check(sha(p) == digest, "changed evidence dependency")
        deps[os.path.relpath(p, original.parent)] = digest
    from caseio import dependencies

    actual = {
        os.path.relpath(p, original.parent)
        for p in dependencies(case, original.parent, manifest["solver"])
    }
    check(actual == set(deps), "missing or unexpected input dependencies")
    reconstructed = contract(ident, sha(original), deps, manifest["scripts_sha256"])
    check(
        lock == manifest.get("evidence") == reconstructed,
        "evidence contract mismatch, check inputs and implementation",
    )
    if manifest["solver"] == "cutcheck.py":
        check(load(folder / "result.json").get("step_match") is True, "DXF has no STEP match")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "identity", "locked_case", "contract"):
        parser.add_argument(name, type=Path)
    a = parser.parse_args()
    check(
        not a.contract.exists() and a.contract.resolve() != a.locked_case.resolve(),
        "use separate new files",
    )
    r = freeze(a.source, load(a.identity), a.locked_case)
    with a.contract.open("x", encoding="utf8") as f:
        json.dump(r, f, indent=2)
        f.write("\n")
