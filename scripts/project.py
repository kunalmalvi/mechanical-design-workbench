"""Sequential engineering reviews. Track evidence against frozen criteria, never grant manufacturing release."""

import argparse, csv, json, operator, os, re, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path
from identity import verify as verify_binding, validate_contract
from contextlib import contextmanager
from runcheck import decision, output_set, verify_interfaces
from caseio import check, fields, load, scalar, sha

LEGACY = [
    ("01_process_physics_kinematics", "requirements process kinematics"),
    ("02_power_transmission_fluid", "drive elements fluid catalog"),
    ("03_structural_frame_mcad", "geometry interference service"),
    ("04_multiphysics_fea_thermal", "strength stiffness dynamics thermal convergence"),
    ("05_electrical_controls_plc", "power controls functional_safety"),
    ("06_dfm_gdt_manufacturing", "tolerance routing drawings"),
    ("07_bom_assembly_commissioning", "bom assembly hazards acceptance"),
]
EXTRA = {4: "reliability", 5: "security", 6: "dfma", 7: "cost usability dfx_review"}
STAGES = [
    (path, (topics + " " + EXTRA.get(i, "")).strip()) for i, (path, topics) in enumerate(LEGACY, 1)
]
OPS = {"<=": operator.le, ">=": operator.ge, "<": operator.lt, ">": operator.gt, "==": operator.eq}
STATE = "state/project_state.json"
REQ = "state/machine_requirements.json"


def text(v):
    check(
        isinstance(v, str)
        and v.strip().lower() not in ("", "-", "tbd", "todo", "unknown", "n/a", "none"),
        "provide specific text, source, or rationale",
    )
    return v


@contextmanager
def writer(root):
    lock = root / "state/.writer.lock"
    check(not lock.is_symlink(), "invalid lock")
    with lock.open("a+b") as stream:
        try:
            if os.name == "nt":
                import msvcrt

                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as err:
            raise RuntimeError("project busy or filesystem locking unavailable") from err
        yield


def write(path, data):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf8") as f:
        json.dump(data, f, indent=2, allow_nan=False, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def check_spec(spec, stages=STAGES):
    fields(spec, "machine revision basis checks")
    for k in ("machine", "revision", "basis"):
        text(spec[k])
    topics = {x for _, ts in stages for x in ts.split()}
    seen = set()
    covered = set()
    for r in spec["checks"]:
        fields(r, "id topic criterion basis", "metric unit op limit source_unit evidence")
        for k in ("id", "topic", "criterion", "basis"):
            text(r[k])
        check(
            re.fullmatch(r"[a-zA-Z0-9_-]+", r["id"]) and r["id"] not in seen,
            "duplicate or invalid ID",
        )
        seen.add(r["id"])
        covered.add(r["topic"])
        if set(r).intersection(("metric", "unit", "op", "limit")):
            for k in ("metric", "unit", "op"):
                text(r[k])
            check(r["op"] in OPS, "unsupported comparator")
            scalar(r["limit"])
        if "evidence" in r:
            check("metric" in r, "contracts bind numeric checks only")
            validate_contract(r["evidence"], spec)
        if "source_unit" in r:
            text(r["source_unit"])
            check("metric" in r, "source_unit requires a metric")
        if r["topic"] == "dfx_review":
            check(
                (r.get("metric"), r.get("op"), r.get("limit")) == ("unresolved_count", "==", 0),
                "DfX integration check requires unresolved_count == 0 from a full dfx.py register",
            )
        if r["topic"] == "bom":
            check(
                (r.get("metric"), r.get("op"), r.get("limit")) == ("issue_count", "==", 0),
                "BOM check requires issue_count == 0 from reconcile.py",
            )
    check(
        covered == topics, f"missing {sorted(topics - covered)}, extra {sorted(covered - topics)}"
    )


def start(root, spec):
    check_spec(spec)
    root.mkdir(parents=True, exist_ok=False)
    (root / "state").mkdir()
    for dirname, _ in STAGES:
        (root / dirname).mkdir()
    (root / STAGES[2][0] / "exports").mkdir()
    write(root / REQ, spec)
    write(root / "state/standard_catalog_db.json", {})
    write(root / STAGES[2][0] / "master_params.json", {})
    write(
        root / STATE,
        {
            "review_schema": "dfx-1",
            "spec_sha256": sha(root / REQ),
            "gates": {},
            "history": [],
            "purpose": "Evidence for the named digital design revision only. No authorization to build or operate.",
        },
    )


def source(root, relative, allow_empty=False):
    p = (root / text(relative)).resolve()
    check(
        not Path(relative).is_absolute()
        and p.is_relative_to(root)
        and p.is_file()
        and (allow_empty or p.stat().st_size > 0),
        "missing, empty or external evidence " + relative,
    )
    check(
        p != root / STATE and p != root / "state/ledger.csv",
        "do not cite the live ledger as evidence",
    )
    return p


def case_value(root, row, ev, record):
    fields(ev, "run", "files")
    name = text(ev["run"])
    check(not Path(name).is_absolute(), "use a project-relative run directory")
    folder = (root / name).resolve()
    check(
        folder.is_relative_to(root) and not (folder / "FAILED.json").exists(),
        "failed or external run",
    )
    m = load(record(str(Path(name) / "manifest.json")))
    check({"case.json", "result.json"} <= m["files_sha256"].keys(), "incomplete manifest")
    check(
        bool(m.get("scripts_sha256")) and m.get("solver") in m["scripts_sha256"], "untracked solver"
    )
    output_set(folder, m)
    verify_binding(root, row, folder, m, load(root / REQ), record)
    if m["solver"] in ("dfx.py", "lifecycle.py"):
        evidence = load(folder / "case.json")
        spec = load(root / REQ)
        check(
            all(evidence[k] == spec[k] for k in ("machine", "revision")),
            "DfX machine or revision mismatch",
        )
    if row["topic"] == "dfx_review":
        check(m["solver"] == "dfx.py" and evidence["scope"] == "all", "require full dfx.py scope")
        check(not load(folder / "result.json")["out_of_scope"], "partial DfX coverage")
    if row["topic"] == "bom":
        check(m["solver"] == "reconcile.py", "require reconcile.py")
        case = load(folder / "case.json")
        # Locate the exact upstream result by its manifest identity, even in nested run directories.
        inputs = m.get("inputs_sha256", {})
        matches = [
            (folder / p).resolve() for p in inputs if Path(p).name == Path(case["cad_result"]).name
        ]
        check(len(matches) == 1, "bind one CAD result to each reconciliation")
        cad = matches[0]
        check(cad.is_relative_to(root), "external CAD")
        upstream = load(record(str(cad.with_name("manifest.json").relative_to(root))))
        output_set(cad.parent, upstream)
        for f, digest in upstream["files_sha256"].items():
            linked = (cad.parent / f).resolve()
            check(
                linked.is_relative_to(cad.parent)
                and sha(record(str(linked.relative_to(root)))) == digest,
                "CAD file changed since generation",
            )
    for rel, digest in m["files_sha256"].items():
        p = record(str(Path(name) / rel))
        check(p.is_relative_to(folder) and sha(p) == digest, "changed output " + rel)
    for rel, digest in m.get("inputs_sha256", {}).items():
        p = record(str(Path(name) / rel))
        check(sha(p) == digest, "changed upstream input " + rel)
    result = load(folder / "result.json")
    if m["solver"] in (
        "design.py",
        "design_audit.py",
        "assembly.py",
        "stepped_beam.py",
        "transmission.py",
        "loadpath.py",
        "service.py",
        "plate.py",
        "kinematics.py",
        "component.py",
        "variation.py",
        "route.py",
        "convergence.py",
    ):
        check(result.get("verification_failures") == 0, "unresolved design or audit evidence")
    if m["solver"] == "assembly.py":
        verify_interfaces(folder, load(folder / "case.json"), result)
    if m["solver"] == "design.py":
        study = load(folder / "case.json")
        if m.get("format") == 2:
            base = None
            if "catalog_file" in study:
                check(m.get("case_source"), "catalogue study needs original case")
                original = record(str(Path(name) / m["case_source"]))
                check(sha(original) == sha(folder / "case.json"), "catalogue source mismatch")
                base = original.resolve().parent
            decision(folder, study, result, source_dir=base)
        if row["metric"].startswith("selected.metrics."):
            key = row["metric"].removeprefix("selected.metrics.")
            directions = [
                r["op"]
                for phase in ("screen", "validation")
                for r in study.get(phase, {}).get("requirements", [])
                if r["id"] == key
            ]
            check(
                (directions == ["<="] and row.get("op") in ("<", "<="))
                or (directions == [">="] and row.get("op") in (">", ">=")),
                "project comparator must match the study bound across all loads",
            )
        check(
            result.get("status") == "CHECKED_WITHIN_MODEL"
            and result.get("selected")
            and (
                row["metric"].startswith("selected.metrics.")
                or row["metric"]
                in ("selected.total_mass_kg", "selected.solid_count", "verification_failures")
            ),
            "bind the selected design measurement, not a trial value",
        )
    if m["solver"] == "design_audit.py":
        check(
            result.get("origin") == "measured" and row["metric"] == "failed_count",
            "require a measured correlation check",
        )
    if m["solver"] in ("cad.py", "slider.py"):
        check(
            not result.get("overlaps")
            and not result.get("interference_mm3")
            and not result.get("poses_with_clashes"),
            "unresolved assembly interference",
        )
    check(result.get("status") != "NOT_CHECKED", "measurement outside supported scope")
    if "verification_failures" in result and row["metric"] != "verification_failures":
        check(
            result["verification_failures"] == 0,
            "resolve verification failures before using this measurement",
        )
    if m["solver"] == "plc_trace.py":
        check(
            all(
                k in m.get("inputs_sha256", {}).values()
                for k in (result["observed_sha256"], result["expected_sha256"])
            ),
            "rerun trace comparison to track source CSVs",
        )
    if m["solver"] == "plc.py":
        check(
            result.get("compiled")
            and result.get("verification_failures") == 0
            and result.get("io_issue_count") == 0,
            "unverified PLC logic or I/O conflict",
        )
    value = result
    for field in row["metric"].split("."):
        value = value[int(field)] if isinstance(value, list) else value[field]
    from units import gate_value

    return gate_value(row, result, scalar(value))


def submit(root, state, spec, n, entries):
    check(
        load(root / REQ) == spec and sha(root / REQ) == state["spec_sha256"], "requirements changed"
    )
    stages = STAGES if state.get("review_schema") == "dfx-1" else LEGACY
    topics = stages[n - 1][1].split()
    rows = [r for r in spec["checks"] if r["topic"] in topics]
    check(
        isinstance(entries, dict)
        and set(entries) <= {r["id"] for r in rows}
        and all(isinstance(v, dict) for v in entries.values()),
        "unexpected evidence ID or malformed decision",
    )
    hashes = {}

    def record(rel):
        path = source(root, rel, allow_empty=True)
        hashes[str(path.relative_to(root))] = sha(path)
        return path

    default_files = {2: "state/standard_catalog_db.json", 3: STAGES[2][0] + "/master_params.json"}
    items = []
    if n in default_files:
        rel = default_files[n]
        if n == 3 or any(
            r["topic"] == "catalog" and (entries.get(r["id"]) or {}).get("decision") != "NA"
            for r in rows
        ):
            if not load(record(rel)):
                items.append(dict(id="state_data", status="OPEN", note="missing " + rel))
    for r in rows:
        ev = entries.get(r["id"])
        item = dict(r, status="OPEN")
        if ev is None:
            item["note"] = "evidence missing"
        else:
            try:
                check(isinstance(ev.get("files", []), list), "files must be a list")
                if "metric" in r:
                    actual = case_value(root, r, ev, record)
                    ok = OPS[r["op"]](actual, r["limit"])
                    item.update(actual=actual, status="PASS" if ok else "FAIL", note=ev["run"])
                else:
                    fields(ev, "decision note files")
                    decision = ev["decision"]
                    check(decision in ("PASS", "FAIL", "OPEN", "NA"), "invalid decision")
                    check(
                        decision != "NA"
                        or r["topic"]
                        in (
                            "fluid",
                            "power",
                            "controls",
                            "thermal",
                            "dynamics",
                            "functional_safety",
                            "catalog",
                            "drive",
                            "kinematics",
                            "elements",
                        ),
                        "this topic requires review",
                    )
                    check(bool(ev["files"]), "manual decision requires supporting evidence")
                    item.update(status=decision, note=text(ev["note"]))
                for f in ev.get("files", []):
                    source(root, f)
                    record(f)
            except (KeyError, ValueError, IndexError, TypeError, OSError, OverflowError) as err:
                item.update(status="OPEN", note=f"evidence error: {err}")
        items.append(item)
    statuses = [r["status"] for r in items]
    status = (
        "FAIL"
        if "FAIL" in statuses
        else "OPEN"
        if "OPEN" in statuses
        else "NA"
        if set(statuses) == {"NA"}
        else "PASS"
    )
    attempt = 1 + sum(a["gate"] == n for a in state["history"])
    result = dict(
        evidence_schema=2,
        checked_load_bounds=True,
        gate=n,
        attempt=attempt,
        status=status,
        items=items,
        files=hashes,
        evidence=entries,
        time_utc=datetime.now(timezone.utc).isoformat(),
    )
    state["history"].append(result)
    state["gates"] = {k: v for k, v in state["gates"].items() if int(k) < n}
    state["gates"][str(n)] = len(state["history"]) - 1


def refresh(root, state):
    current = 8
    summary = []
    ledger = []
    for i, (directory, _) in enumerate(STAGES, 1):
        idx = state["gates"].get(str(i))
        reason = ""
        if current < i:
            status = "BLOCKED"
        elif idx is None:
            status = "OPEN"
        else:
            result = state["history"][idx]
            status = result["status"]
            if result.get("evidence_schema") != 2 and any(
                "metric" in item for item in result["items"]
            ):
                status = "STALE"
                reason = "Prior numeric review requires bound evidence"
            if result.get("checked_load_bounds") is not True and any(
                item.get("metric", "").startswith("selected.metrics.") for item in result["items"]
            ):
                status = "STALE"
                reason = "Review all-load comparator again"
            for rel, digest in result["files"].items():
                try:
                    matches = sha(source(root, rel, allow_empty=True)) == digest
                except (ValueError, OSError):
                    matches = False
                if not matches:
                    status = "STALE"
                    reason = rel
                    break
            if status in ("PASS", "NA"):
                for rel in result["files"]:
                    if Path(rel).name != "manifest.json":
                        continue
                    try:
                        mf = source(root, rel)
                        meta = load(mf)
                        if isinstance(meta, dict) and "files_sha256" in meta:
                            output_set(mf.parent, meta)
                    except (ValueError, OSError, KeyError, TypeError):
                        status = "STALE"
                        reason = rel + " inventory"
                        break
            for item in result["items"]:
                ledger.append(
                    [
                        i,
                        status,
                        item["id"],
                        "STALE" if status == "STALE" else item["status"],
                        item.get("actual", ""),
                        item.get("unit", ""),
                        item.get("op", ""),
                        item.get("limit", ""),
                        item.get("note", ""),
                    ]
                )
        if status not in ("PASS", "NA") and current == 8:
            current = i
        summary.append(dict(gate=i, stage=directory, status=status, changed_file=reason))
    state.update(next_gate=current if current <= 7 else None, summary=summary)
    write(root / STATE, state)
    with tempfile.NamedTemporaryFile(
        "w", newline="", encoding="utf-8", delete=False, dir=root / "state"
    ) as f:
        w = csv.writer(f)
        w.writerow(
            ["gate", "gate_status", "id", "check", "actual", "unit", "op", "limit", "evidence"]
        )
        for row in ledger:
            w.writerow(
                [
                    "'" + s
                    if isinstance(s, str) and s.lstrip().startswith(("=", "+", "-", "@"))
                    else s
                    for s in row
                ]
            )
    os.replace(f.name, root / "state/ledger.csv")
    return current


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["init", "review", "status", "check", "topics"])
    p.add_argument("root", type=Path, nargs="?")
    p.add_argument("input", type=Path, nargs="?")
    p.add_argument("--gate", type=int, choices=range(1, 8))
    args = p.parse_args()
    if args.action == "topics":
        for i, (directory, topics) in enumerate(STAGES, 1):
            print(i, directory, topics)
        return 0
    if not args.root or (args.action in ("init", "review") and not args.input):
        p.error("missing project or input")
    root = args.root.resolve()
    if args.action == "init":
        draft = load(args.input)
        for row in draft["checks"]:
            if "evidence_file" in row:
                check("evidence" not in row, "duplicate contract sources")
                row["evidence"] = load(args.input.resolve().parent / row.pop("evidence_file"))
        start(root, draft)
    with writer(root):
        return operate(root, args)


def operate(root, args):
    state = load(root / STATE)
    check(state["spec_sha256"] == sha(root / REQ), "requirements changed; create a new revision")
    spec = load(root / REQ)
    if state.get("review_schema") == "dfx-1":
        check_spec(spec)
    else:
        check_spec(spec, LEGACY)
        print("Legacy project. No integrated DfX review in this revision.", file=sys.stderr)
    current = refresh(root, state)
    if args.action == "review":
        check(
            args.gate is not None and args.gate <= current,
            "review only the current or an earlier gate",
        )
        submit(root, state, spec, args.gate, load(args.input))
        refresh(root, state)
    print(json.dumps(state["summary"], indent=2))
    if args.action == "check" and current <= 7:
        return 3
    return (
        2 if args.action == "review" and state["history"][-1]["status"] not in ("PASS", "NA") else 0
    )


if __name__ == "__main__":
    sys.exit(main())
