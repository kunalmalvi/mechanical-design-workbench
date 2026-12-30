"""Describe changed engineering evidence by stable domain identifiers across two verified designs."""

import csv
from caseio import load

ACTIONS = {
    "identity": "Confirm effectivity, approvals and superseded records",
    "parameter": "Recheck downstream dimensions and purchased items",
    "condition": "Recheck joint variation, exclusions and worst-case margins",
    "load": "Revisit duty assumptions, durability and acceptance test conditions",
    "source": "Confirm supplier revision, qualification and substitution limits",
    "dependency": "Review the changed input file and regenerate its dependent records",
    "part": "Revise drawings, material, tooling and inspection instructions as applicable",
    "occurrence": "Recheck fit, service access, travel and guards in installed coordinates",
    "mate": "Review mating parts, tolerances and assembly sequence",
    "article": "Reconcile the bill of materials, mass and cost",
    "tooling": "Requalify cutter diameter, reach and fixture access",
    "analysis": "Recheck assumptions, boundary conditions and verification evidence",
    "criterion": "Review the limit, unit, achieved margin and test coverage",
    "motion": "Revisit stops, controls, PLC interlocks, guarding and DFMEA",
}


def evidence(root, case, selection, manifest):
    records = {}

    def add(domain, key, value):
        records[(domain, key)] = value

    add(
        "identity",
        "baseline",
        [case[k] for k in ("revision", "component_revision", "configuration")],
    )
    for domain, group in [
        ("parameter", selection["parameters"]),
        ("load", case["loads"]),
        ("dependency", manifest["inputs_sha256"]),
    ]:
        for key, value in group.items():
            add(domain, key, value)
    for domain, file, keys in [
        ("source", "sources.csv", ("id",)),
        ("criterion", "requirements.csv", ("phase", "load", "id")),
    ]:
        if (root / file).is_file():
            with (root / file).open(encoding="utf-8-sig", newline="") as fp:
                for row in csv.DictReader(fp):
                    add(domain, "/".join(row[k] for k in keys), row)
    labels = list(case["loads"])
    if "robustness" in case:
        add("condition", "plan", case["robustness"])
        labels = []
        with (root / "conditions.csv").open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                add("condition", row["load"], row)
                if not row["exclusion"]:
                    labels.append(row["load"])
    folder = root / selection["folder"]
    if "assembly" in selection:
        model = load(folder / "assembly/model.json")
        for field, domain in (
            ("definitions", "part"),
            ("occurrences", "occurrence"),
            ("mates", "mate"),
        ):
            for item in model.get(field, []):
                add(domain, item["id"], item)
        cad = load(folder / "assembly/output.json")
        for row in cad["articles"]:
            add("article", row["part"], row)
        for row in cad.get("tooling", []):
            add("tooling", row["part"] + "/" + row["id"], row)
    for phase in ("screen", "validation"):
        for analysis in case.get(phase, {}).get("analyses", []):
            for label in labels:
                path = folder / phase / label / analysis["id"]
                if (path / "input.json").is_file():
                    domain = (
                        "motion"
                        if analysis["solver"]
                        in ("kinematics", "articulation", "sweep", "cam", "twin", "robot")
                        else "analysis"
                    )
                    add(
                        domain,
                        "/".join((phase, label, analysis["id"])),
                        [analysis["solver"], load(path / "input.json")],
                    )
    return records


def compare(before, after):
    rows = []
    for key in sorted(before.keys() | after.keys()):
        if key in before and key in after and before[key] == after[key]:
            continue
        domain, item = key
        change = "added" if key not in before else "removed" if key not in after else "modified"
        rows.append(dict(domain=domain, item=item, change=change, action=ACTIONS[domain]))
    return rows
