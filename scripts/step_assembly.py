"""Inspect STEP occurrences, check fits and gaps and plan reversible service motions."""

from math import fsum

from caseio import check, fields, scalar, sha
from dfx_common import rows, txt
from identity import fingerprint
from interfaces import assess
from step_features import inspection_cli, sheet, tidy, verify_inspection

REVIEW = [
    "Match the occurrence paths, units, pose and interface IDs to the controlled assembly and part drawings.",
    "Confirm which faces are intended mates. Review all other contacts, unresolved geometry and limits that have not been supplied.",
    "Check locating datums, material, process capability, finish, inspection, retention and tool access separately.",
    "This static rigid assembly does not establish assembly order, motion clearance, contact pressure or manufacturing approval.",
]


def evaluate(requests, mates):
    """Evaluate a reviewed subset using the existing finite fit and distance equations."""
    available = {m["id"]: m for m in mates}
    results = []
    for req in rows(requests):
        check(isinstance(req, dict), "expected an interface check")
        key = req.get("interface")
        check(
            isinstance(key, str) and key in available, "unknown or repeated interface"
        )
        m = available.pop(key)
        fit = m["kind"] == "fit"
        required = (
            "clearance_mm max_offset_mm min_overlap_mm" if fit else "min_mm max_mm"
        )
        fields(req, "interface basis variation " + required)
        basis = txt(req["basis"])
        check(not m.get("blocked_by"), "cannot bind an obstructed plane gap")
        spec = dict(
            id=key,
            a=m["a"],
            b=m["b"],
            kind="fit" if fit else "distance",
            variation=req["variation"],
            **{k: req[k] for k in required.split()},
        )
        if fit:
            spec.update(shaft_mm=m["shaft_mm"], bore_mm=m["bore_mm"])
            facts = {
                k: m[k]
                for k in (
                    "id",
                    "shaft_mm",
                    "bore_mm",
                    "axis_offset_mm",
                    "axis_sine",
                    "shaft_length_mm",
                    "bore_start_mm",
                    "bore_end_mm",
                )
            }
        else:
            facts = dict(id=key, gap_mm=m["gap_mm"])
        result = assess(spec, facts)
        results.append(dict(**result, source=basis, limits=req))
    return results, list(available)


def verify(case, out, digest):
    return verify_inspection(case, out, digest, solve)


def solve(c, out, base):
    fields(
        c,
        "step"
        + (" step_sha256 register_sha256" if "checks" in c or "service" in c else ""),
        "step_sha256 search_mm checks service",
    )
    source = base / c["step"]
    digest = sha(source)
    check(c.get("step_sha256", digest) == digest, "STEP revision changed")
    search = scalar(c.get("search_mm", 0.5), 0)

    from assembly_geometry import inspect
    from feature_report import render

    parts, pairs, mates, unresolved, bodies, faces = inspect(source, search)
    register = fingerprint(
        dict(step=digest, search_mm=search, geometry=tidy([parts, pairs, mates]))
    )
    results = []
    unbound = [m["id"] for m in mates]
    if "checks" in c or "service" in c:
        check(c["register_sha256"] == register, "assembly register changed")
    if "checks" in c:
        results, unbound = evaluate(c["checks"], mates)
    collisions = [pair["id"] for pair in pairs if pair["interferes"]]
    failed = [r["id"] for r in results if not r["passed"]]
    blocked = [m["id"] for m in mates if m.get("blocked_by")]
    unmatched = [
        p["id"] for p in pairs if not p["interfaces"] and p["distance_mm"] <= search
    ]
    for part in parts:
        part["interfaces"] = [m["id"] for m in mates if part["id"] in (m["a"], m["b"])]
    counts = dict(
        parts=len(parts),
        pairs=len(pairs),
        fits=sum(m["kind"] == "fit" for m in mates),
        plane_gaps=sum(m["kind"] == "plane_gap" for m in mates),
        interferences=len(collisions),
        checked=len(results),
        failed=len(failed),
        unbound=len(unbound),
        blocked=len(blocked),
    )
    status = (
        "INTERFERENCE"
        if collisions
        else "LIMIT_MISMATCH"
        if failed
        else "REVIEW_REQUIRED"
    )
    bounds = [
        [pick(p["bounds_mm"][j][i] for p in parts) for i in range(3)]
        for j, pick in enumerate((min, max))
    ]
    report = tidy(
        dict(
            status=status,
            step_sha256=digest,
            register_sha256=register,
            counts=counts,
            occurrences=parts,
            pairs=pairs,
            interfaces=mates,
            bounds_mm=bounds,
            sum_volume_mm3=fsum(p["volume_mm3"] for p in parts),
            unresolved=unresolved,
            unbound=unbound,
            obstructed=blocked,
            unmatched_nearby_pairs=unmatched,
            interferences=collisions,
            failed=failed,
            review=REVIEW,
        )
    )
    # Retain user-supplied limits and signed reserves at full recorded precision.
    report.update(search_mm=search, checks=results)
    sheet(
        out / "parts.csv",
        [
            {
                k: v
                for k, v in p.items()
                if k not in {"features", "planes", "operations", "unresolved"}
            }
            for p in report["occurrences"]
        ],
    )
    sheet(
        out / "features.csv",
        [
            dict(part=p["id"], **f)
            for p in report["occurrences"]
            for f in p["features"] + p["planes"]
        ],
    )
    sheet(out / "pairs.csv", report["pairs"])
    sheet(out / "interfaces.csv", report["interfaces"])
    if results:
        # Keep free text inside JSON cells in CSV to prevent spreadsheet evaluation.
        sheet(
            out / "checks.csv",
            [{k: v for k, v in row.items() if k != "source"} for row in results],
        )
    if "service" in c:
        from service_plan import evaluate as plan

        service, tools = plan(c["service"], bodies, collisions, out)
        report["service"] = service
        report["counts"].update(
            routes=len(service["routes"]),
            removals=len(service["removals"]),
            tool_envelopes=len(tools),
        )
        if status == "REVIEW_REQUIRED" and service["status"] != "SEQUENCE_FOUND":
            report["status"] = service["status"]
        report["review"] = REVIEW[:-1] + [
            "Check the removal and installation sequence, required supports, fasteners and tool engagement separately.",
            "The model covers reversible rigid translations and declared tools. Review starting seats, allowances, access outside the envelope and physical feasibility before work.",
        ]
        for key, tool in tools.items():
            bodies[key] = tool
            faces.update({f"{key}.{i}": face for i, face in enumerate(tool.Faces())})
    render(out / "report.html", report, list(bodies.values()), faces)
    return report


if __name__ == "__main__":
    raise SystemExit(inspection_cli(solve, __doc__))
