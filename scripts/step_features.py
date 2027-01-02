"""Inspect a STEP part or replay an earlier inspection against an independent digest."""

import argparse
import csv
import json
import re
import tempfile
from collections import Counter
from decimal import Decimal
from pathlib import Path

from caseio import check, execute, fields, inventory, load, scalar, sha
from identity import fingerprint

REGISTER_DIGITS = 9
NOMINAL_LIMIT_MM = Decimal("0.00001")

REVIEW = [
    "Confirm units, revision, datums, tolerances, threads, surface texture and inspection method against the controlled drawing.",
    "Identify stock, material, condition, setups, workholding, tool and holder clearances and process capability.",
    "Review open cuts, unassigned geometry and intended function. No manufacturing or machining authorization.",
]


def guidance(f):
    k = f["kind"]
    if k == "plane":
        return "Check datum, face extent, stock allowance, flatness and clamp access."
    if k == "outside_cylinder":
        return "Confirm shaft, shoulder or boss function. Check stock, runout, end access and retention."
    if k in ("pocket", "window"):
        corner = (
            "Check cutter radius against the internal corners."
            if f["corner_radius_mm"]
            else "Sharp internal corners need relief or a separate process."
        )
        return corner + (
            " Verify entry, reach and floor allowance."
            if k == "pocket"
            else " Check breakout and part support."
        )
    end = (
        "Check exit clearance, breakthrough and burr removal."
        if k.startswith("through")
        else "Check drill point allowance and the flat floor requirement."
    )
    if "counterbore" in k:
        end += " Check concentricity, seat depth and shoulder finish."
    return end + " Confirm tool reach, diameter limits and any thread callout."


def annotate(features, planes):
    """Provide identical register fields for isolated and installed parts."""
    for f in features + planes:
        f["review"] = guidance(f)
    for f in features:
        f["span_to_size"] = f["span_mm"] / (f.get("diameter_mm") or f["width_mm"])


def proposals(features, planes):
    """Group equal holes only between the same pair of planar faces."""
    rows = []

    def add(kind, f, **spec):
        rows.append(
            dict(id=f"R{len(rows) + 1:04d}", kind=kind, members=[f["id"]], spec=spec)
        )

    groups = {}
    for f in features:
        if f["kind"] == "outside_cylinder":
            add("outside", f, diameter_mm=f["diameter_mm"], length_mm=f["span_mm"])
        if f["kind"] == "through_hole":
            key = (
                *sorted(f["ends"]),
                round(f["diameter_mm"], REGISTER_DIGITS),
                round(f["span_mm"], REGISTER_DIGITS),
            )
            if key in groups:
                groups[key]["members"].append(f["id"])
                groups[key]["spec"]["holes"] += 1
            else:
                add("drill", f, diameter_mm=key[2], thickness_mm=key[3], holes=1)
                groups[key] = rows[-1]
    for p in planes:
        o = p["outline"]
        if o and o["profile"] == "rectangle":
            add("face", p, length_mm=o["length_mm"], width_mm=o["width_mm"])
    # All comparisons must use the dimensions visible in the pinned register.
    return tidy(rows)


def reconcile(study, analysis, bindings, geometry):
    """Compare a reviewed subset only. A stage must identify exactly one candidate."""
    choices = [a for a in study["screen"]["analyses"] if a["id"] == analysis]
    check(
        len(choices) == 1 and choices[0]["solver"] == "routing",
        "need one routing screen analysis",
    )
    stages = choices[0]["case"]["stages"]
    index = {s["id"]: s for s in stages}
    check(len(index) == len(stages), "ambiguous stage")
    available = {g["id"]: g for g in geometry}
    check(isinstance(bindings, dict) and bindings, "provide explicit stage bindings")
    comparisons = []
    for key, ref in bindings.items():
        check(
            re.fullmatch("[A-Za-z][A-Za-z0-9_-]*", key) and key in index,
            "unknown or invalid routing stage",
        )
        check(isinstance(ref, str) and ref in available, "unknown or reused candidate")
        g = available.pop(ref)
        stage = index[key]
        check(stage["kind"] == g["kind"], "incompatible operation")
        for field, actual in g["spec"].items():
            target = scalar(stage["spec"][field], 0)
            if field == "holes":
                check(target == int(target), "whole hole count required")
            comparisons.append(
                dict(
                    stage=key,
                    candidate=ref,
                    field=field,
                    step=actual,
                    target=target,
                    matches=actual == target
                    if field == "holes"
                    else abs(Decimal(str(actual)) - Decimal(str(target)))
                    <= NOMINAL_LIMIT_MM,
                )
            )
    return dict(
        comparisons=comparisons,
        unbound_stages=[k for k in index if k not in bindings],
        unbound_candidates=list(available),
    )


def tidy(x):
    if isinstance(x, float):
        return round(x, REGISTER_DIGITS) or 0.0
    if isinstance(x, dict):
        return {k: tidy(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [tidy(v) for v in x]
    return x


def sheet(path, items):
    columns = list(dict.fromkeys(k for item in items for k in item)) or [
        "id",
        "kind",
        "faces",
    ]
    with path.open("w", encoding="utf-8", newline="") as stream:
        table = csv.DictWriter(stream, columns)
        table.writeheader()
        for item in items:
            table.writerow(
                {
                    k: json.dumps(v, allow_nan=False)
                    if isinstance(v, (list, dict))
                    else v
                    for k, v in item.items()
                }
            )


def solve(c, out, base):
    """Measure analytic geometry and optionally compare frozen routing targets."""
    from step_geometry import import_body, recognize
    from feature_report import render

    fields(
        c,
        "step"
        + (
            " step_sha256 file file_sha256 register_sha256 analysis bindings"
            if "file" in c
            else ""
        ),
        "step_sha256",
    )
    path = base / c["step"]
    digest = sha(path)
    check(c.get("step_sha256", digest) == digest, "STEP revision changed")
    body = import_body(path)
    facts, features, planes, holds, faces = recognize(body)
    annotate(features, planes)
    candidates = proposals(features, planes)
    register = fingerprint(tidy([digest, features, planes, holds, candidates]))
    route = None
    if "file" in c:
        check(c["register_sha256"] == register, "feature register changed")
        study = base / c["file"]
        check(sha(study) == c["file_sha256"], "routing study changed")
        route = reconcile(load(study), c["analysis"], c["bindings"], candidates)
    mismatch = route and any(not row["matches"] for row in route["comparisons"])
    result = tidy(
        dict(
            status="DIMENSION_MISMATCH" if mismatch else "REVIEW_REQUIRED",
            step_sha256=digest,
            part=facts,
            counts=dict(Counter(f["kind"] for f in features)),
            features=features,
            planes=planes,
            unresolved=holds,
            review=REVIEW,
            route_candidates=candidates,
            register_sha256=register,
        )
    )
    result["routing"] = route
    sheet(out / "features.csv", result["features"] + result["planes"])
    if route:
        sheet(out / "comparison.csv", route["comparisons"])
    render(out / "report.html", result, body, faces)
    return result


def verify(case, out, digest):
    """Reimport, recompute and reproduce the complete report in the same runtime."""
    return verify_inspection(case, out, digest, solve)


def verify_inspection(case, out, digest, solver):
    """Keep the expected solver under caller control, independent of the manifest."""
    manifest = out / "manifest.json"
    check(
        not manifest.is_symlink() and sha(manifest) == digest,
        "manifest digest mismatch",
    )
    m = load(manifest)
    check(
        m["solver"] == Path(solver.__code__.co_filename).name
        and inventory(out) == set(m["files_sha256"]),
        "unexpected report inventory",
    )
    check(
        all(sha(out / p) == v for p, v in m["files_sha256"].items()),
        "changed report file",
    )
    check(
        all(sha(out / p) == v for p, v in m["inputs_sha256"].items()), "changed input"
    )
    with tempfile.TemporaryDirectory() as tmp:
        rerun = Path(tmp) / "review"
        execute(solver, case, rerun)
        repeated = load(rerun / "manifest.json")
        for field in (
            "files_sha256",
            "scripts_sha256",
            "packages",
            "python",
            "evidence",
        ):
            check(m[field] == repeated[field], "replay differs in " + field)
        check(
            {(rerun / p).resolve(): v for p, v in repeated["inputs_sha256"].items()}
            == {(out / p).resolve(): v for p, v in m["inputs_sha256"].items()},
            "source path changed",
        )
        verified_result = load(rerun / "result.json")
    check(sha(manifest) == digest, "manifest changed during replay")
    check(
        inventory(out) == set(m["files_sha256"])
        and all(sha(out / p) == v for p, v in m["files_sha256"].items()),
        "report changed during replay",
    )
    return verified_result


def inspection_cli(solver, description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("case", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--verify", metavar="MANIFEST_SHA256")
    a = parser.parse_args()
    try:
        if a.verify is not None:
            result = verify_inspection(a.case, a.out, a.verify, solver)
        else:
            result = load(execute(solver, a.case, a.out))
        print(
            json.dumps(
                dict(
                    status=result["status"],
                    verified=a.verify is not None,
                    **(
                        dict(
                            service_status=result["service"]["status"],
                            removals=result["service"]["removals"],
                        )
                        if "service" in result else {}
                    ),
                    step_sha256=result["step_sha256"],
                    register_sha256=result["register_sha256"],
                    counts=result["counts"],
                    unresolved=len(result["unresolved"]),
                    manifest_sha256=sha(a.out / "manifest.json"),
                )
            )
        )
        return 0 if result["status"] == "REVIEW_REQUIRED" else 3
    except Exception as e:
        parser.exit(2, f"Inspection failed: {e}\n")


def main():
    return inspection_cli(solve, __doc__)


if __name__ == "__main__":
    raise SystemExit(main())
