"""Fixed-command adapters for trusted, self-contained engineering cases. Never controls equipment."""

from pathlib import Path
import re, shutil, subprocess
from caseio import check, count, fields, run, sha
from dfx_common import txt, rows

# Executable, fixed arguments preceding the input, extension, validation-only.
PROFILES = {
    "elmer": ("ElmerSolver", [], (".sif",), False),
    "aster": ("run_aster", [], (".export",), False),
    "su2": ("SU2_CFD", [], (".cfg",), False),
    "openmodelica": ("omc", [], (".mos",), False),
    "gazebo_sdf": ("gz", ["sdf", "-k"], (".sdf",), True),
    "ros2_bag": ("ros2", ["bag", "info"], (".db3", ".mcap", ""), True),
    "linuxcnc_preview": ("rs274", ["-g", "-n", "2", "-t", "tool.tbl"], (".ngc",), True),
    "openfoam_mesh": ("checkMesh", ["-case"], ("",), True),
}


def solve(c, out, base):
    """Execute one installed offline tool in a fresh copy. Review all scripts, macros and references first."""
    fields(c, "profile case_dir input reviewed_by success_markers outputs", "timeout_s")
    txt(c["reviewed_by"])
    profile = c["profile"]
    check(profile in PROFILES, "unknown profile")
    name, prefix, suffixes, inspect = PROFILES[profile]
    exe = shutil.which(name)
    check(exe, f"{name} is not installed in this environment")
    folder = (base / c["case_dir"]).resolve()
    work = (out / "work").resolve()
    check(folder.is_dir() and not work.is_relative_to(folder), "source directory must be separate")
    check(not any(f.is_symlink() for f in folder.rglob("*")), "no links in cases")
    shutil.copytree(folder, work)

    def local(s):
        f = (work / txt(s)).resolve()
        check(f.is_relative_to(work) and not Path(s).is_absolute(), "use project-relative paths")
        return f

    src = local(c["input"])
    check(
        src.suffix.lower() in suffixes
        and (src.is_file() or (profile in ("ros2_bag", "openfoam_mesh") and src.is_dir())),
        "check case input",
    )
    check(
        isinstance(c["outputs"], list) and (inspect or c["outputs"]),
        "require output files for solves",
    )
    artifacts = [local(v) for v in c["outputs"]]
    check(all(not p.exists() for p in artifacts), "start with a clean case")
    markers = [txt(k) for k in rows(c["success_markers"])]
    args = [exe, *prefix, str(src)]
    if profile == "linuxcnc_preview":
        check(
            (work / "tool.tbl").is_file() and not (work / "listing.txt").exists(),
            "use a reviewed tool.tbl and a clean directory",
        )
        args.append("listing.txt")
        artifacts.append(work / "listing.txt")
    with (out / "console.log").open("w") as log:
        proc = subprocess.run(
            args,
            cwd=work,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            timeout=count(c.get("timeout_s", 300), 1, 7200),
        )
    log = (out / "console.log").read_text(errors="replace")
    if profile == "linuxcnc_preview" and (work / "listing.txt").is_file():
        log += "\n" + (work / "listing.txt").read_text(errors="replace")
        check("PROGRAM_END()" in log, "incomplete RS274 listing")
    check(
        proc.returncode == 0
        and all(k in log for k in markers)
        and not re.search(
            r"(?im)(?:^|\s)(?:fatal|error:|segmentation fault|floating point exception:)", log
        ),
        "inspect console.log",
    )
    for p in artifacts:
        check(
            p.resolve().is_relative_to(work)
            and p.is_file()
            and not p.is_symlink()
            and p.stat().st_size,
            "missing output " + str(p.relative_to(work)),
        )
    return dict(
        profile=profile,
        mode="inspection" if inspect else "execution",
        binary_sha256=sha(exe),
        outputs={str(p.relative_to(work)): sha(p) for p in artifacts},
        markers=markers,
        scope="Process, expected log text and new artifact checks. No physical acceptance, solver accuracy or target compatibility implied.",
    )


if __name__ == "__main__":
    run(solve)
