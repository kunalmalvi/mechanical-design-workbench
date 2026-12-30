"""Run and verify offline design studies. See references/operations.md."""

import argparse
from importlib.metadata import version, PackageNotFoundError
import json
import os
import platform
from pathlib import Path
import shutil
import subprocess
import sys
from caseio import check, load
from runcheck import binding, verify, SOLVER

ROOT = SOLVER.parents[1]
INFO = load(ROOT / "assets/runtime.json")
VERSION = INFO["version"]


def doctor(profile):
    problems = []
    actual = platform.python_version()
    if ".".join(actual.split(".")[:2]) != INFO["python"]:
        problems.append("Use Python " + INFO["python"])
    packages = INFO["profiles"][profile]
    for k, expected in packages.items():
        try:
            installed = version(k)
        except PackageNotFoundError:
            installed = "missing"
        if expected != installed:
            problems.append(f"{k} requires {expected}, found {installed}")
    tools = {}
    modules = ["numpy", "pint", "scipy", "rainflow", "simpy"]
    if profile == "engineering":
        modules += [
            "cadquery",
            "ezdxf",
            "pymupdf",
            "PIL",
            "reportlab",
            "mujoco",
            "skimage",
            "pyvista",
            "openmdao",
            "SALib",
            "meshio",
        ]
        tools = {
            "CalculiX": shutil.which("ccx"),
            "MatIEC": shutil.which("iec2c"),
            "compiler": shutil.which("gcc") or shutil.which("clang"),
        }
        for name, location in tools.items():
            if not location:
                problems.append(name + " executable missing")
        lib = os.environ.get("MATIEC_LIB")
        if not lib or not all((Path(lib) / f).is_file() for f in ("ieclib.txt", "C/iec_std_lib.h")):
            problems.append("Set MATIEC_LIB to the matching runtime lib directory")
    if not problems:
        for group in [modules] + ([["gmsh"]] if profile == "engineering" else []):
            proc = subprocess.run(
                [sys.executable, "-I", "-c", "import " + ", ".join(group)],
                capture_output=True,
                text=True,
                timeout=90,
            )
            if proc.returncode:
                problems.append("Import failed for " + ", ".join(group) + " " + proc.stderr[-400:])
    return dict(
        status="MISSING_REQUIREMENTS" if problems else "PROFILE_AVAILABLE",
        profile=profile,
        python=actual,
        platform=[platform.system(), platform.machine()],
        packages_checked=len(packages),
        tools=tools,
        problems=problems,
    )


def arguments():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version", action="version", version=VERSION)
    sub = p.add_subparsers(dest="action", required=True)
    d = sub.add_parser("doctor", help="check the runtime environment")
    d.add_argument("--profile", choices=sorted(INFO["profiles"]), default="core")
    sub.add_parser("examples", help="list design cases")
    sub.add_parser(
        "preflight", help="review decision coverage without running solvers"
    ).add_argument("case", type=Path)
    lib = sub.add_parser("catalogue", help="search offline component records")
    lib.add_argument("--file", type=Path)
    lib.add_argument("--family")
    lib.add_argument("--query")
    lib.add_argument(
        "--limit", action="append", default=[], nargs=4, metavar=("FIELD", "OP", "VALUE", "UNIT")
    )
    for cmd, desc in [
        ("run", "solve into a fresh folder and verify"),
        ("verify", "verify an existing decision record"),
    ]:
        q = sub.add_parser(cmd, help=desc)
        q.add_argument("case", type=Path, help="original design JSON")
        q.add_argument("folder", type=Path, help="run directory")
        q.add_argument("--contract", type=Path, help="independently retained evidence contract")
        q.add_argument(
            "--details",
            action="store_true",
            help="include checked governing loads, margins, parameters and evidence paths in JSON",
        )
        if cmd == "verify":
            q.add_argument("--sha256", help="independently retained manifest digest")
    return p.parse_args()


def entry(args):
    if args.action == "doctor":
        r = doctor(args.profile)
        return (4 if r["problems"] else 0), r
    if args.action == "catalogue":
        import catalogue

        return 0, catalogue.find(
            args.file or catalogue.DEFAULT, args.family, args.limit, args.query
        )
    if args.action == "examples":
        examples = []
        for path in sorted((ROOT / "assets/cases").glob("design-*.json")):
            case = load(path)
            if "screen" in case:
                examples.append(
                    dict(
                        title=case["machine"],
                        file=str(path.relative_to(ROOT)),
                        loads=list(case["loads"]),
                    )
                )
        return 0, dict(status="EXAMPLES", examples=examples)
    check(args.case.is_file(), "case file not found")

    def review():
        import design, acceptance

        c = load(args.case)
        design.validate(
            {k: v for k, v in c.items() if k not in ("basis_files", "evidence_identity")}
        )
        return acceptance.coverage(c)

    from requirement_review import held

    if args.action == "preflight":
        try:
            results = review()
        except Exception as exc:
            return 2, dict(status="INVALID_REQUEST", reason=str(exc))
        if results["holds"]:
            return 6, held(results)
        return 0, dict(status="PLAN_FOR_REVIEW", coverage=results)
    expected = None
    if args.contract is not None:
        try:
            expected = load(args.contract)
            check(
                expected and expected == binding(args.case.resolve())[-1],
                "case, dependencies or implementation differ from contract",
            )
        except Exception as exc:
            return 5, dict(status="CONTRACT_REJECTED", reason=str(exc))
    if args.action == "run":
        check(
            not args.folder.exists() and not args.folder.is_symlink(), "use a new output directory"
        )
        try:
            results = review()
        except Exception as exc:
            return 4, dict(status="EXECUTION_FAILED", reason=str(exc))
        if results["holds"]:
            return 6, held(results)
        proc = subprocess.run(
            [
                sys.executable,
                "-B",
                str(SOLVER),
                str(args.case.resolve()),
                str(args.folder.resolve()),
            ],
            stdout=sys.stderr,
            stderr=sys.stderr,
        )
        if proc.returncode:
            return 4, dict(
                status="EXECUTION_FAILED", runner_exit=proc.returncode, folder=str(args.folder)
            )
    try:
        r = verify(
            args.case, args.folder, expected, getattr(args, "sha256", None), details=args.details
        )
    except Exception as exc:
        return 5, dict(status="VERIFICATION_FAILED", reason=str(exc))
    if r["status"] == "MODEL_REVIEW_REQUIRED":
        return 6, r
    return (0 if r["checked"] else 3), r


def main():
    args = arguments()
    try:
        code, record = entry(args)
    except (ValueError, TypeError, KeyError, IndexError) as exc:
        code, record = 2, dict(status="INVALID_REQUEST", reason=str(exc))
    except (OSError, subprocess.SubprocessError) as exc:
        code, record = 4, dict(status="EXECUTION_FAILED", reason=str(exc))
    print(json.dumps(dict(record, version=VERSION), allow_nan=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
