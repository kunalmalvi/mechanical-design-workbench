"""Build and reopen reproducible software archives from a reviewed Git index."""

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import tempfile
import zipfile
from install_skill import inventory, DIRECTORIES, TOP as SKILL_TOP

ROOT = Path(__file__).resolve().parents[1]
NAME = "mechanical-design-workbench"
TOP = {
    ".dockerignore",
    ".gitattributes",
    ".gitignore",
    "Dockerfile",
    "LICENSE",
    "AGENTS.md",
    "CLAUDE.md",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "README.md",
    "SECURITY.md",
    "SKILL.md",
    "engineering.in",
    "engineering.lock",
    "requirements.lock",
    "requirements.txt",
}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def reviewed_files():
    tree = git("write-tree").decode().strip()
    git("diff", "--quiet", "--")
    files = {}
    for record in git("ls-tree", "-rz", tree).split(b"\0"):
        if not record:
            continue
        info, raw = record.split(b"\t", 1)
        mode, kind, oid = info.decode().split()
        name = raw.decode("utf-8")
        path = PurePosixPath(name)
        if (mode, kind) != ("100644", "blob") or not re.fullmatch(r"[A-Za-z0-9_./-]+", name):
            raise ValueError(f"Unexpected tree entry {name}")
        if path.is_absolute() or ".." in path.parts or (ROOT / name).resolve() != ROOT / name:
            raise ValueError(f"Unsafe path {name}")
        if name not in TOP and path.parts[0] not in DIRECTORIES | {".github", "docs", "tools", "tests"}:
            raise ValueError(f"Review distribution rules for {name}")
        files[name] = oid
    required = TOP | {
        "scripts/machine.py",
        "agents/openai.yaml",
        "assets/runtime.json",
        "references/operations.md",
        "tools/suite.py",
        "tools/install_skill.py",
        "tools/skill-files.txt",
        "tools/test-plan.txt",
    }
    if required - files.keys():
        raise ValueError(f"Incomplete distribution {sorted(required - files.keys())}")
    result = {}
    with subprocess.Popen(
        ["git", "cat-file", "--batch"], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as proc:
        for name, oid in files.items():
            proc.stdin.write((oid + "\n").encode())
            proc.stdin.flush()
            header = proc.stdout.readline().split()
            data = proc.stdout.read(int(header[2]))
            if proc.stdout.read(1) != b"\n" or data != (ROOT / name).read_bytes():
                raise ValueError(f"Working bytes differ from index for {name}")
            result[name] = data
        proc.stdin.close()
    if proc.returncode:
        raise ValueError("Git object read failed")
    return tree, result


def archive(path, files):
    with zipfile.ZipFile(path, "x") as bundle:
        for name in sorted(files):
            item = zipfile.ZipInfo(NAME + "/" + name, (1980, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            bundle.writestr(item, files[name])
    with zipfile.ZipFile(path) as bundle:
        if bundle.namelist() != [NAME + "/" + n for n in sorted(files)]:
            raise ValueError("Archive membership mismatch")
        for name, data in files.items():
            if bundle.read(NAME + "/" + name) != data:
                raise ValueError(f"Archive mismatch for {name}")
    return dict(files=len(files), sha256=digest(path.read_bytes()))


def build(destination):
    if destination.exists() or destination.is_symlink():
        raise ValueError("Specify a new package directory")
    tree, source = reviewed_files()
    info = json.loads(source["assets/runtime.json"])
    version = info["version"]
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Unexpected software version")
    paths = inventory(ROOT)
    expected = {n for n in source if n in SKILL_TOP or n.split("/")[0] in DIRECTORIES}
    if expected != set(paths):
        raise ValueError(
            "Update tools/skill-files.txt for " + str(sorted(expected.symmetric_difference(paths)))
        )
    skill = {n: source[n] for n in paths}
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        stage = Path(tmp) / "bundles"
        stage.mkdir()
        archives = {}
        for label, files in [("source", source), ("skill", skill)]:
            filename = f"{NAME}-{label}-{version}.zip"
            archives[filename] = archive(stage / filename, files)
        record = dict(
            info,
            source_tree=tree,
            archives=archives,
            members_sha256={n: digest(data) for n, data in source.items()},
        )
        (stage / "release.json").write_text(
            json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
        )
        sums = "".join(f"{digest(p.read_bytes())}  {p.name}\n" for p in sorted(stage.iterdir()))
        (stage / "SHA256SUMS").write_text(sums, encoding="utf-8", newline="\n")
        stage.rename(destination)
    print(json.dumps(dict(version=version, tree=tree, archives=archives)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    build(parser.parse_args().directory)
