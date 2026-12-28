"""Check local documentation, version pins, study examples and adapter inventory."""

import ast
from pathlib import Path
import json
import re
import sys
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import check, load


def verify_locks():
    profiles = load(ROOT / "assets/runtime.json")["profiles"]
    for profile, source, lock in [
        ("core", "requirements.txt", "requirements.lock"),
        ("engineering", "engineering.in", "engineering.lock"),
        ("tools", "tools/requirements.in", "tools/requirements.lock"),
    ]:
        text = (ROOT / lock).read_text()
        pinned = {}
        for line in text.replace(chr(92) + chr(10), " ").splitlines():
            if line.strip().startswith("#") or not line.strip():
                continue
            fields = line.split()
            key, version = fields[0].split("==")
            check(
                key not in pinned
                and len(fields) > 1
                and all(re.fullmatch(r"--hash=sha256:[0-9a-f]{64}", f) for f in fields[1:]),
                "review " + lock + " " + key,
            )
            pinned[key] = version
        if profile != "tools":
            check(pinned == profiles[profile], "sync assets/runtime.json with " + lock)
        direct = (ROOT / source).read_text()
        if profile == "engineering":
            direct += "\n" + (ROOT / "requirements.txt").read_text()
        for package, value in re.findall(r"^([A-Za-z0-9_.-]+)==(\S+)", direct, re.M):
            check(pinned.get(package.lower()) == value, "unmatched direct pin " + package)


def main():
    verify_locks()
    schema = load(ROOT / "assets/schemas/design.schema.json")
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    solvers = set()
    for node in ast.parse((ROOT / "scripts/design.py").read_text()).body:
        if (
            isinstance(node, ast.Assign)
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id in ("STUDY", "GEOMETRY")
        ):
            solvers.update(ast.literal_eval(node.value))
    options = schema["$defs"]["phase"]["properties"]["analyses"]["items"]["properties"]["solver"][
        "enum"
    ]
    check(solvers == set(options), "update adapter schema")
    cases = []
    for path in (ROOT / "assets").rglob("*.json"):
        case = load(path)
        if path.name.startswith("design-") and path.name != "design-sources.json":
            validator.validate(case)
            cases.append(path)
    check(len(cases) >= 8, "missing study fixtures")
    invalid = load(cases[0])
    invalid["screen"]["requirements"][0]["op"] = "="
    check(not validator.is_valid(invalid), "invalid comparison accepted")
    docs = [
        p for folder in (".", "references", "docs", ".github") for p in (ROOT / folder).glob("*.md")
    ]
    fence = chr(96) * 3
    for p in docs:
        body = p.read_text(encoding="utf-8")
        check(body.count(fence) % 2 == 0, "unclosed block " + str(p))
        for target in re.findall(r"\]\(([^)]+)\)", body):
            if target.startswith(("https://", "http://", "#")):
                continue
            ref = (p.parent / target.split("#")[0]).resolve()
            check(ref.is_relative_to(ROOT) and ref.is_file(), f"{p.name} broken link {target}")
        for snippet in re.findall(fence + r"json\n(.*?)\n" + fence, body, re.S):
            data = json.loads(snippet)
            if isinstance(data, dict) and "screen" in data:
                validator.validate(data)
    for p in (ROOT / "scripts").glob("*.py"):
        ast.parse(p.read_text(encoding="utf-8"))
    print(
        f"Checked {len(docs)} guides, {len(cases)} design cases, {len(solvers)} adapters and three locked profiles"
    )


if __name__ == "__main__":
    main()
