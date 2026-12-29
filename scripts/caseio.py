"""Shared, strict case-file runner. Keep failed runs distinct from successful output."""

import argparse, os, hashlib, importlib.metadata, json, math, platform, shutil, tempfile
from datetime import datetime, timezone
from pathlib import Path


def check(ok, message):
    if not ok:
        raise ValueError(message)


def fields(d, required, optional=""):
    check(isinstance(d, dict), "expected an object")
    missing = set(required.split()) - d.keys()
    extra = d.keys() - set((required + " " + optional).split())
    check(not missing and not extra, f"missing {sorted(missing)}, unexpected {sorted(extra)}")


def scalar(v, lower=None, upper=None):
    check(
        type(v) in (int, float)
        and math.isfinite(v)
        and (lower is None or v > lower)
        and (upper is None or v < upper),
        f"invalid number {v}, require {lower} < value < {upper}",
    )
    return v


def count(v, lo, hi):
    check(type(v) is int and lo <= v <= hi, f"require integer in [{lo}, {hi}]")
    return v


def distinct(pairs):
    d = dict(pairs)
    check(len(d) == len(pairs), "duplicate JSON key")
    return d


def load(path):
    return json.loads(
        Path(path).read_text(encoding="utf-8-sig"),
        object_pairs_hook=distinct,
        parse_constant=lambda x: scalar(x),
        parse_float=lambda x: scalar(float(x)),
    )


def sha(path):
    with open(path, "rb") as f:
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(1048576), b""):
            h.update(chunk)
        return h.hexdigest()


def dump(path, obj):
    Path(path).write_text(
        json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False, default=lambda x: x.tolist())
        + "\n",
        encoding="utf-8",
    )


def script_files(main):
    return {p.name: sha(p) for p in [*sorted(Path(__file__).parent.glob("*.py")), main]}


def dependencies(cfg, base, solver_name, out=None):
    fields_for_inputs = (
        "step",
        "file",
        "cad_result",
        "schematic",
        "board",
        "measurements_csv",
        "catalog_file",
    )
    paths = cfg.get("basis_files", [])
    check(isinstance(paths, list), "basis_files must be a list of file paths")
    paths = paths + [v for k, v in cfg.items() if k in fields_for_inputs and isinstance(v, str)]
    if solver_name in ("design.py", "assembly.py"):
        from engineering_math import resources

        paths.extend(resources(cfg, base).values())
    if solver_name == "design_audit.py":
        from design_audit import originals

        paths.extend(originals(cfg, base, out))
    if solver_name == "plc_trace.py":
        paths.extend([cfg["expected"], cfg["observed"]])
    if solver_name in ("align.py", "motion.py"):
        paths.extend([cfg["moving_step"], cfg["fixed_step"]])
    if solver_name == "convergence.py" and "step" in cfg["model"]:
        paths.append(cfg["model"]["step"])
    if solver_name == "lifecycle.py":
        paths.extend(cfg.get("attachments", {}).values())
    if solver_name == "dfma.py" and "bom_run" in cfg:
        paths.extend(
            Path(cfg["bom_run"]) / k
            for k in ("manifest.json", "case.json", "result.json", "master_bom.csv")
        )
    if solver_name == "dfx.py":
        paths.extend(cfg.get("attachments", {}).values())
    if solver_name in ("sweep.py", "service.py"):
        paths.extend(p["step"] for p in cfg["bodies"])
    if solver_name in ("viewer.py", "studio.py"):
        paths.extend(p["step"] for p in cfg["parts"])
    if solver_name == "change.py":
        paths.extend([cfg["old_step"], cfg["new_step"]])
    for key in ("project_dir", "case_dir"):
        if key not in cfg:
            continue
        root = (base / cfg[key]).resolve()
        check(
            root.is_dir() and (out is None or not out.resolve().is_relative_to(root)),
            "use a separate source folder",
        )
        for f in root.rglob("*"):
            if set(f.relative_to(root).parts).intersection({".git", ".pio"}):
                continue
            check(not f.is_symlink(), "input tree must be self-contained")
            if f.is_file():
                paths.append(f)
    return {(base / r).resolve() for r in paths}


def atomic_publish(path, data):
    with tempfile.NamedTemporaryFile(
        dir=path.parent, delete=False, mode="w", encoding="utf-8"
    ) as stream:
        json.dump(data, stream, allow_nan=False, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(stream.name, path)


def inventory(folder):
    names = set()

    def fail(error):
        raise error

    for root, dirs, files in os.walk(folder, onerror=fail):
        for name in dirs + files:
            p = Path(root) / name
            check(not p.is_symlink(), "linked output " + name)
        for name in files:
            p = Path(root) / name
            check(p.is_file(), "nonregular output")
            if p != folder / "manifest.json":
                names.add(str(p.relative_to(folder)))
    return names


def run(solve):
    ap = argparse.ArgumentParser(description=solve.__doc__)
    ap.add_argument("case", type=Path)
    ap.add_argument("out", type=Path, help="new output directory")
    a = ap.parse_args()
    print(execute(solve, a.case, a.out))


def execute(solve, case, output):
    a = argparse.Namespace(case=Path(case), out=Path(output))
    started = datetime.now(timezone.utc)
    a.out.mkdir(parents=True, exist_ok=False)
    try:
        before = sha(a.case)
        shutil.copyfile(a.case, a.out / "case.json")
        cfg = load(a.out / "case.json")
        check(isinstance(cfg, dict), "case must be a JSON object")
        main = Path(solve.__code__.co_filename).resolve()
        solver_name = main.name
        paths = dependencies(cfg, a.case.resolve().parent, solver_name, a.out)
        cfg.pop("basis_files", None)
        identity = cfg.pop("evidence_identity", None)
        if identity is not None:
            from identity import validate, contract

            validate(identity, cfg, solver_name)
        inputs = {
            os.path.relpath((a.case.resolve().parent / r).resolve(), a.out.resolve()) for r in paths
        }
        digests = {r: sha(a.out / r) for r in sorted(inputs)}
        check(sha(a.out / "case.json") == before == sha(a.case), "case changed during read")
        source_hashes = script_files(main)
        evidence = None
        if identity is not None:
            bindings = {
                os.path.relpath((a.out / r).resolve(), a.case.resolve().parent): v
                for r, v in digests.items()
            }
            evidence = contract(identity, before, bindings, source_hashes)
        result = solve(cfg, a.out, a.case.resolve().parent)
        check(isinstance(result, dict), "missing result")
        dump(a.out / "result.json", result)
        versions = {}
        for dep in (
            "gmsh",
            "meshio",
            "mujoco",
            "scikit-image",
            "simpy",
            "SALib",
            "openmdao",
            "pyvista",
            "rainflow",
            "pint",
            "numpy",
            "scipy",
            "cadquery",
            "ezdxf",
            "PyMuPDF",
            "reportlab",
            "Pillow",
            "skidl",
            "platformio",
        ):
            try:
                versions[dep] = importlib.metadata.version(dep)
            except importlib.metadata.PackageNotFoundError:
                pass
        check(
            all(sha(a.out / r) == digest for r, digest in digests.items()),
            "input changed during execution",
        )
        check(source_hashes == script_files(main), "solver changed during execution")
        check(sha(a.case) == sha(a.out / "case.json") == before, "case changed during execution")
        check(
            paths == dependencies(load(a.case), a.case.resolve().parent, solver_name, a.out),
            "input set changed during execution",
        )
        check(
            not (a.out / "FAILED.json").exists() and not (a.out / "manifest.json").exists(),
            "reserved completion marker",
        )
        files = {name: sha(a.out / name) for name in sorted(inventory(a.out))}
        atomic_publish(
            a.out / "manifest.json",
            {
                "format": 2,
                "started_utc": started.isoformat(),
                "finished_utc": datetime.now(timezone.utc).isoformat(),
                "platform": dict(system=platform.system(), machine=platform.machine()),
                "python": platform.python_version(),
                "packages": versions,
                "solver": Path(solve.__code__.co_filename).name,
                "inputs_sha256": digests,
                "scripts_sha256": source_hashes,
                "evidence": evidence,
                "case_source": os.path.relpath(a.case.resolve(), a.out.resolve()) if identity else None,
                "files_sha256": files,
            },
        )
        return (a.out / "result.json").resolve()
    except Exception as exc:
        atomic_publish(a.out / "FAILED.json", dict(kind=type(exc).__name__, error=str(exc)))
        raise
