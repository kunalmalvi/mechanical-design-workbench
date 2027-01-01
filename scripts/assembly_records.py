"""CAD-independent material and quantity reconciliation for positioned occurrences."""

import math
from caseio import check, scalar


def failure_count(cad, mates, part_mates):
    """Count one failed interface even when both STEP representations fail."""
    return (
        sum(not r["passed"] for r in cad.get("tooling", []))
        + len(cad["interference_mm3"])
        + sum(not r["passed"] for r in cad.get("coupling_checks", []))
        + sum(not x["passed"] for x in cad.get("mount_checks", []))
        + len({(x["bolt"], x["side"]) for x in cad.get("access", []) if not x["passed"]})
        + sum(
            not (m["passed"] and other["passed"])
            for m, other in zip(mates, part_mates, strict=True)
        )
    )


def articles_from_measurements(model, cad):
    definitions = {p["id"]: p for p in model["definitions"]}
    groups = {}
    for occurrence in model["occurrences"]:
        groups.setdefault(occurrence["part"], []).append(occurrence["id"])
    check(
        len(definitions) == len(model["definitions"]) and groups.keys() == definitions.keys(),
        "part definition mismatch",
    )
    bom = []
    missing = []
    mass = 0
    for k, names in groups.items():
        n = len(names)
        part = definitions[k]
        volumes = [scalar(cad["parts"][s]["volume_mm3"], 0) for s in names]
        check(
            math.isclose(min(volumes), max(volumes), rel_tol=1e-7),
            "part volumes differ",
        )
        kg = None
        if "density_kg_m3" in part:
            kg = scalar(part["density_kg_m3"], 0) * sum(volumes) * 1e-9
        elif "unit_kg" in part:
            kg = scalar(part["unit_kg"], 0) * n
        if kg is None:
            missing.append(k)
        else:
            mass += kg
        bom.append(
            dict(
                part=k,
                revision=part["revision"],
                qty=n,
                occurrences=" ".join(names),
                material=part["material"],
                volume_mm3=sum(volumes),
                mass_kg=kg,
                source=part.get("source", ""),
            )
        )
    return bom, missing, mass
