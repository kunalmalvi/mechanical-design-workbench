"""Install one project-local engineering skill from a reviewed checkout or source archive."""

import argparse
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
NAME = "mechanical-design-workbench"
TARGETS = {
    "codex": ".agents",
    "claude": ".claude",
    "copilot": ".github",
    "agents": ".agents",
    "cursor": ".cursor",
}
TOP = {"SKILL.md", "LICENSE", "requirements.lock", "engineering.lock"}
DIRECTORIES = {"agents", "assets", "references", "scripts"}


def inventory(root):
    paths = (root / "tools/skill-files.txt").read_text(encoding="utf-8").splitlines()
    required = TOP | {
        "scripts/machine.py",
        "assets/runtime.json",
        "references/operations.md",
        "agents/openai.yaml",
    }
    if sorted(set(paths)) != paths or not required.issubset(paths):
        raise ValueError("Incomplete or duplicate file list")
    for name in paths:
        path = PurePosixPath(name)
        if (
            not re.fullmatch(r"[a-zA-Z0-9._/-]+", name)
            or path.as_posix() != name
            or path.is_absolute()
            or any(part.startswith(".") for part in path.parts)
            or (name not in TOP and path.parts[0] not in DIRECTORIES)
        ):
            raise ValueError(f"Unexpected skill path {name}")
        source = root / name
        if source.resolve() != source or not source.is_file():
            raise ValueError(f"Missing or linked source {name}")
    return paths


def compare(source, destination, paths):
    found = set()
    for p in destination.rglob("*"):
        rel = p.relative_to(destination)
        if p.is_symlink():
            raise ValueError(f"Linked installation entry {rel}")
        if p.is_dir():
            continue
        if rel.parent.name == "__pycache__" and p.suffix == ".pyc":
            continue
        found.add(rel.as_posix())
    difference = found.symmetric_difference(paths)
    if difference:
        raise ValueError(
            "Unexpected or missing skill files " + str(sorted(difference)[:4])
        )
    for name in paths:
        file = destination / name
        if not file.is_file() or file.read_bytes() != (source / name).read_bytes():
            raise ValueError(f"Modified installation file {name}")


def install(project, harness, check=False, source=ROOT, migrate=False):
    project = project.resolve(strict=True)
    if not project.is_dir():
        raise ValueError("Choose an existing project directory")
    paths = inventory(source)
    destination = project / TARGETS[harness] / "skills" / NAME
    for p in (destination.parent.parent, destination.parent, destination):
        if p.is_symlink() or (p.exists() and not p.is_dir()):
            raise ValueError(
                f"Use a real project directory without linked skill paths: {p}"
            )
    legacy = destination.with_name("mechanical-machine-design")
    backup = project / (".workbench-backup-" + TARGETS[harness].lstrip(".") + "-6.1")
    if legacy.is_symlink() or (legacy.exists() and not legacy.is_dir()):
        raise ValueError("Linked or invalid legacy skill")
    if any(
        hasattr(d, "is_junction") and d.is_junction()
        for d in (destination.parent.parent, destination.parent, destination, legacy)
    ):
        raise ValueError("Redirected installation directory")
    if legacy.exists() and not migrate:
        raise ValueError(
            "Review the legacy skill, then pass --migrate to preserve it outside agent discovery"
        )
    if migrate and (
        check
        or destination.exists()
        or not legacy.is_dir()
        or backup.exists()
        or backup.is_symlink()
    ):
        raise ValueError(
            "Migration needs a single existing legacy folder and unused backup and target paths"
        )
    if destination.exists():
        compare(source, destination, paths)
        status = "VERIFIED" if check else "UNCHANGED"
    elif check:
        raise ValueError(f"No skill at {destination}")
    else:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
            stage = Path(tmp) / "build"
            for name in paths:
                output = stage / name
                output.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source / name, output)
            compare(source, stage, paths)
            if destination.exists() or destination.is_symlink():
                raise ValueError("Destination appeared during installation")
            if migrate:
                legacy.rename(backup)
            try:
                stage.rename(destination)
            except OSError:
                if migrate and not legacy.exists():
                    backup.rename(legacy)
                raise
        status = "MIGRATED" if migrate else "INSTALLED"
    version = json.loads(
        (destination / "assets/runtime.json").read_text(encoding="utf-8")
    )["version"]
    return dict(
        status=status,
        name=NAME,
        harness=harness,
        path=str(destination),
        version=version,
        files=len(paths),
        backup=str(backup) if migrate else None,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--project", required=True, type=Path, help="existing target project"
    )
    parser.add_argument("--harness", required=True, choices=sorted(TARGETS))
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify the installed files without writing",
    )
    parser.add_argument(
        "--migrate",
        action="store_true",
        help="preserve legacy skill in a separate local backup",
    )
    args = parser.parse_args()
    try:
        result = install(args.project, args.harness, args.check, migrate=args.migrate)
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        print(json.dumps(dict(status="INSTALLATION_ERROR", reason=str(exc))))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
