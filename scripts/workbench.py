"""Study workspace. Plan, run, verify and compare immutable engineering snapshots."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import sys
from uuid import uuid4

from caseio import atomic_publish, check, execute, load, sha
from intake import brief
import brief_map

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "assets/cases"
VERSION = load(ROOT / "assets/runtime.json")["version"]
EXAMPLES = {p.stem[7:]: p for p in CASES.glob("design-*.json") if "screen" in load(p)}


def key(x):
    check(
        isinstance(x, str)
        and re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", x)
        and not re.fullmatch("con|aux|prn|nul|lpt[1-9]|com[1-9]", x),
        "use a short lowercase identifier",
    )
    return x


def child(root, *names):
    p = Path(root).resolve(strict=True)
    check(p.is_dir(), "workspace must be a directory")
    for name in names:
        p = p / key(name)
        check(
            not p.is_symlink() and (not hasattr(p, "is_junction") or not p.is_junction()),
            "linked path",
        )
        check(
            not p.exists() or (p.is_dir() and p.resolve() == p),
            "invalid workspace folder",
        )
    return p


def inventory(folder):
    def fail(error):
        raise error

    result = {}
    for root, dirs, files in os.walk(folder, onerror=fail):
        for name in dirs + files:
            p = Path(root) / name
            check(
                not p.is_symlink() and (not hasattr(p, "is_junction") or not p.is_junction()),
                "linked workspace entry",
            )
        for name in files:
            p = Path(root) / name
            check(
                p.is_file() and p.stat().st_nlink == 1,
                "require regular, unlinked files",
            )
            result[p.relative_to(folder).as_posix()] = sha(p)
    return result


def fingerprint(mapping):
    return hashlib.sha256(
        json.dumps(mapping, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def inputs(folder):
    files = inventory(folder)
    check("case.json" in files, "case.json required")
    c = load(folder / "case.json")
    check(isinstance(c, dict), "expected a design object")
    refs = c.get("basis_files", [])
    check(isinstance(refs, list), "basis_files must be a list")
    refs = refs + list(c.get("resources", {}).values())
    if "catalog_file" in c:
        refs.append(c["catalog_file"])
    for rel in refs:
        check(
            isinstance(rel, str) and rel in files and "\\" not in rel and ":" not in rel,
            "input dependencies must be files inside the study folder",
        )
    check(
        set(files) <= set(refs) | {"case.json", "handoff.json", "brief.txt", "brief-map.json"},
        "remove unreferenced input files before archiving",
    )
    return c, files


def seed(workspace, study, example):
    check(example in EXAMPLES, "unknown example")
    folder = child(workspace, "inputs", study)
    folder.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(EXAMPLES[example], folder / "case.json")
    opt = ROOT / "assets/handoffs" / (example + ".json")
    if opt.is_file():
        shutil.copyfile(opt, folder / "handoff.json")
    cat = load(folder / "case.json").get("catalog_file")
    if cat:
        check(Path(cat).name == cat, "unsupported sample catalogue")
        shutil.copyfile(CASES / cat, folder / cat)
    for suffix in ("txt", "json"):
        example_path = ROOT / "assets/briefs" / (example + "." + suffix)
        if example_path.is_file():
            shutil.copyfile(
                example_path, folder / ("brief.txt" if suffix == "txt" else "brief-map.json")
            )
    return plan(workspace, study)


def plan(workspace, study):
    import design, acceptance

    src = child(workspace, "inputs", study)
    case, files = inputs(src)
    design.validate(
        {k: v for k, v in case.items() if k not in ("basis_files", "evidence_identity")}
    )
    methods = [
        a["solver"] for p in ("screen", "validation") for a in case.get(p, {}).get("analyses", [])
    ]
    if "assembly" in case:
        methods.append("assembly")
    optional = load(src / "handoff.json") if "handoff.json" in files else {}
    for phase in ("validation", "screen"):
        for a in case.get(phase, {}).get("analyses", []):
            if a["solver"] == "convergence":
                methods.append(a["case"]["solver"])
    from redesign import axes

    quantity = math.prod(len(axis) - 1 for axis in axes(case).values())
    quantity *= math.prod(len(choice["allow"]) for choice in case.get("choices", []))
    check(
        0 < quantity * len(case["loads"]) <= 5000,
        "use 1–5000 candidate/load combinations",
    )
    coverage = acceptance.coverage(case)
    parsed, source_review = brief_map.review(case, src)
    if source_review:
        coverage["holds"].extend(source_review["holds"])
    check(fingerprint(inventory(src)) == fingerprint(files), "inputs changed while planning")
    return dict(
        study=study,
        status="REVIEW_REQUIRED" if coverage["holds"] else "PLAN_FOR_REVIEW",
        coverage=coverage,
        input_sha256=fingerprint(files),
        files=sorted(files),
        basis=case["basis"],
        candidates=quantity,
        loads=list(case["loads"]),
        methods=methods or ["dimensioned expressions"],
        handoff=sorted(optional),
        profile="engineering"
        if "assembly" in case
        or set(methods) & {"plc", "commission", "twin", "robot"}
        or any(
            (a["solver"] == "cam" and a["case"].get("export_step", True))
            or (a["solver"] == "member" and "fea" in a["case"])
            or (a["solver"] == "joint" and a["case"].get("model") == "contact")
            for phase in ("screen", "validation")
            for a in case.get(phase, {}).get("analyses", [])
        )
        else "core",
        requirements=[
            r for p in ("screen", "validation") for r in case.get(p, {}).get("requirements", [])
        ],
        objectives=case["objectives"],
        brief=parsed,
        source_review=source_review,
    )


def draft(workspace, study):
    p = plan(workspace, study)
    src = child(workspace, "inputs", study)
    candidate = brief_map.proposal(load(src / "case.json"), p["source_review"])
    check(fingerprint(inventory(src)) == p["input_sha256"], "inputs changed while drafting")
    return dict(
        status="DRAFT_FOR_REVIEW",
        approved=False,
        input_sha256=p["input_sha256"],
        case=candidate,
        source_review=p["source_review"],
    )


def solve(workspace, study, pin):
    import design, handoff, runcheck

    src = child(workspace, "inputs", study)
    selected = plan(workspace, study)
    check(pin == selected["input_sha256"], "review inputs again, digest changed")
    if selected["coverage"]["holds"]:
        from requirement_review import held

        return dict(study=study, input_sha256=pin, **held(selected["coverage"]))
    rid = "r" + uuid4().hex
    dest = child(workspace, "runs", study, rid)
    dest.mkdir(parents=True, exist_ok=False)
    try:
        snap = dest / "inputs"
        shutil.copytree(src, snap, symlinks=True)
        _, files = inputs(snap)
        check(fingerprint(files) == pin, "snapshot mismatch")
        source = snap / "case.json"
        execute(design.solve, source, dest / "study")
        receipt = runcheck.verify(source, dest / "study", details=True)
        report = handoff.prepare(dest, receipt, source_review=selected["source_review"])
        check(
            fingerprint(inputs(src)[1]) == pin == fingerprint(inputs(snap)[1]),
            "inputs changed during study",
        )
        result = dict(
            study=study,
            run_id=rid,
            version=VERSION,
            created=datetime.now(timezone.utc).isoformat(),
            input_sha256=pin,
            manifest_sha256=receipt["manifest_sha256"],
            status=receipt["status"],
            selected=receipt["selected"],
            review=report,
            entry=f"runs/{study}/{rid}/index.html",
        )
        atomic_publish(dest / "record.json", dict(result, files=inventory(dest)))
        return dict(result, record_sha256=sha(dest / "record.json"), details=receipt["details"])
    except Exception as exc:
        if not (dest / "record.json").exists():
            atomic_publish(dest / "FAILED.json", dict(error=type(exc).__name__, reason=str(exc)))
        raise


def inspect(workspace, study, run_id, pin=None):
    import runcheck

    root = child(workspace, "runs", study, run_id)
    actual = inventory(root)
    digest = actual.pop("record.json", None)
    check(
        digest and (pin is None or digest == pin),
        "missing or mismatched record receipt",
    )
    record = load(root / "record.json")
    check(
        actual == record.pop("files") and "FAILED.json" not in actual,
        "changed record inventory",
    )
    check(
        record["study"] == study and record["run_id"] == run_id,
        "record identity mismatch",
    )
    case, files = inputs(root / "inputs")
    _, review = brief_map.review(case, root / "inputs")
    check(
        bool(review) == (root / "review/source-review.json").is_file()
        and bool(review) == ("source_status" in record["review"]),
        "source review missing or unexpected",
    )
    if review:
        from runcheck import exact

        check(
            not review["holds"]
            and exact(load(root / "review/source-review.json"), review)
            and record["review"].get("source_status") == review["status"],
            "source review mismatch",
        )
    check(record["input_sha256"] == fingerprint(files), "snapshot changed")
    verified = runcheck.verify(
        root / "inputs/case.json",
        root / "study",
        pin=record["manifest_sha256"],
        details=True,
    )
    check(
        all(verified[k] == record[k] for k in ("status", "selected")),
        "decision mismatch",
    )
    check(
        record["review"]["requirement_probes"] == verified["requirement_probes"],
        "formula response summary mismatch",
    )
    check(
        record["review"]["integrity"] == verified["integrity"], "model integrity summary mismatch"
    )
    return dict(
        record,
        record_sha256=digest,
        pinned=pin is not None,
        details=verified["details"],
    )


def history(workspace, study):
    runs = child(workspace, "runs", study)
    entries = []
    if runs.is_dir():
        for folder in sorted(runs.iterdir()):
            try:
                result = inspect(workspace, study, folder.name)
                entries.append(
                    {
                        k: result[k]
                        for k in (
                            "run_id",
                            "created",
                            "record_sha256",
                            "selected",
                            "status",
                            "input_sha256",
                        )
                    }
                )
            except Exception as exc:
                entries.append(dict(run_id=folder.name, status="UNVERIFIED", reason=str(exc)))
    return dict(
        study=study,
        records=sorted(entries, key=lambda x: x.get("created", ""), reverse=True),
        note="Local consistency only. Verify against an independently retained record digest.",
    )


def compare(workspace, study, prior, current):
    from design_audit import changes

    check(prior != current, "choose different records")
    a, b = [inspect(workspace, study, k) for k in (prior, current)]
    x, y = [load(child(workspace, "runs", study, k) / "inputs/case.json") for k in (prior, current)]
    check(
        all(x[k] == y[k] for k in ("machine", "component", "configuration")),
        "different design identities",
    )

    def metrics(r):
        return {(i["phase"], i["id"], i["unit"], i["op"]): i for i in r["details"]["governing"]}

    before, after = metrics(a), metrics(b)
    delta = []
    for k in sorted(before.keys() & after.keys()):
        old, new = before[k], after[k]
        delta.append(
            dict(
                id=k[1],
                unit=k[2],
                prior=old,
                current=new,
                delta_actual=new["actual"] - old["actual"],
                delta_margin=new["margin"] - old["margin"],
            )
        )
    return dict(
        study=study,
        prior=prior,
        current=current,
        case_changes=list(changes(x, y)),
        selected_options=dict(prior=a["selected"], current=b["selected"]),
        selected_parameters=dict(
            prior=a["details"]["parameters"], current=b["details"]["parameters"]
        ),
        parameter_changes=list(changes(a["details"]["parameters"], b["details"]["parameters"])),
        prior_holds=a["review"]["holds"],
        current_holds=b["review"]["holds"],
        metrics=delta,
        unmatched=sorted(before.keys() ^ after.keys()),
        files_changed=list(
            changes(
                *[
                    inventory(child(workspace, "runs", study, k) / "inputs")
                    for k in (prior, current)
                ]
            )
        ),
        note="Recheck load envelopes, formulas and limits before interpreting changes.",
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--workspace", type=Path, default=Path.cwd())
    sub = cli.add_subparsers(dest="command", required=True)
    sub.add_parser("brief").add_argument("text")
    for name, args in dict(
        seed=["example"],
        plan=[],
        draft=[],
        solve=["input_sha256"],
        verify=["run_id", "record_sha256"],
        history=[],
        compare=["prior", "current"],
    ).items():
        p = sub.add_parser(name)
        p.add_argument("study")
        for arg in args:
            p.add_argument(arg)
        if name == "seed":
            p.epilog = "Examples: " + ", ".join(sorted(EXAMPLES))
    args = vars(cli.parse_args())
    command = args.pop("command")
    work = args.pop("workspace")
    try:
        if command == "brief":
            data = brief(**args)
        else:
            func = dict(
                seed=seed,
                plan=plan,
                draft=draft,
                solve=solve,
                verify=inspect,
                history=history,
                compare=compare,
            )[command]
            if "input_sha256" in args:
                args["pin"] = args.pop("input_sha256")
            if "record_sha256" in args:
                args["pin"] = args.pop("record_sha256")
            data = func(work, **args)
        print(json.dumps(data, allow_nan=False))
        if data.get("status") in ("REVIEW_REQUIRED", "MODEL_REVIEW_REQUIRED"):
            return 6
        return 3 if data.get("status") == "NO_FEASIBLE_OPTION" else 0
    except Exception as exc:
        print(json.dumps(dict(status="ERROR", reason=str(exc), kind=type(exc).__name__)))
        return 2


if __name__ == "__main__":
    sys.exit(main())
