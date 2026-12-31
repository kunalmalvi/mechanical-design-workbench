"""Replay component calculations and examine the recorded CAD evidence without OpenCascade."""

import math
from collections import defaultdict
from solver_records import TABLES
from caseio import check, count, scalar, sha

METHODS = {
    **TABLES,
    "kinematics": ["motion.csv", "joints.csv"],
    "articulation": ["motion.csv", "joints.csv", "segments.csv", "distances.csv", "playback.html"],
    "variation": ["bounds.csv", "sensitivity.csv"],
    "route": ["route.csv"],
    "component": ["capacity.csv"],
    "convergence": ["refinement.csv", "trends.csv", "boundary_drift.csv"],
    "transmission": ["shafts.csv", "bearings.csv", "interfaces.csv", "bolt_sites.csv"],
    "loadpath": [
        "interfaces.csv",
        "bolt_sites.csv",
        "return_interfaces.csv",
        "return_bolt_sites.csv",
        "joint_checks.csv",
        "preload_windows.csv",
    ],
    "plate": ["detail.pdf", "holes.csv", "rules.csv", "profile.dxf"],
    "service": ["sequence.csv", "segments.csv", "distances.csv"],
}


def artifacts(case, trial):
    files = {}
    for phase in ("screen", "validation"):
        for spec in case.get(phase, {}).get("analyses", []):
            if spec["solver"] not in METHODS:
                continue
            for load_id in case["loads"]:
                extra = []
                if spec["solver"] == "member" and "fea" in spec["case"]:
                    from member_fea import files as native_files

                    extra = native_files(spec["case"]["fea"]["elements"])
                for leaf in ["output.json", *METHODS[spec["solver"]], *extra]:
                    path = trial / phase / load_id / spec["id"] / leaf
                    if path.is_file():
                        key = " / ".join((phase, load_id, spec["id"], leaf))
                        files[key] = path.relative_to(trial.parent.parent).as_posix()
    return files


def same(a, b, tol=1e-9):
    if type(a) in (float, int):
        return type(b) in (float, int) and math.isclose(a, b, rel_tol=1e-11, abs_tol=tol)
    if type(a) != type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k], tol) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(same(x, y, tol) for x, y in zip(a, b))
    return a == b


def table(path, data):
    from runcheck import rows

    def cell(v):
        if v is None:
            return ""
        if isinstance(v, str) and v.lstrip().startswith(("=", "-", "+", "@")):
            return "'" + v
        return str(v)

    keys = {k for row in data for k in row}
    actual = rows(path)
    check(len(actual) == len(data), f"inconsistent row count in {path}")
    for i, (got, row) in enumerate(zip(actual, data), 2):
        expected = {k: cell(row.get(k)) for k in keys}
        if got != expected:
            fields = sorted(
                str(k)
                for k in got.keys() | keys
                if k not in got or k not in keys or got[k] != expected[k]
            )
            raise ValueError(f"inconsistent {path} row {i}, fields {fields[:4]}")


def service_evidence(params, r, folder, asm):
    from service import routes
    from sweep import bound_segment
    from runcheck import rows
    import numpy as np

    sources = {b["id"]: sha(asm / b["step"]) for b in params["bodies"]}
    check(r["source_sha256"] == sources, "service STEP mismatch")
    data = defaultdict(list)
    for h in rows(folder / "distances.csv"):
        data[h["step"], h["against"], int(h["segment"])].append(
            (scalar(float(h["travel_mm"])), scalar(float(h["gap_mm"])))
        )
    plan = routes(params)
    check(
        r["step_count"] == len(r["steps"]) and 0 < len(r["steps"]) <= len(plan),
        "incomplete service plan",
    )
    gap = params["clearance_mm"]
    eps = params.get("tolerance_mm", 1e-5)
    limit = params.get("max_evaluations", 1500)
    depth = params.get("max_depth", 15)
    failures = []
    reverse = []
    checks = iter(r["checks"])
    for (job, path, remaining), item in zip(plan, r["steps"]):
        check(not failures, "continued past failed service step")
        travel = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
        check(
            item["step"] == job["id"]
            and item["kind"] == job["kind"]
            and type(item["outside"]) is bool
            and item["against"] == " ".join(remaining)
            and same(item["travel_mm"], float(travel[-1])),
            "service sequence mismatch",
        )
        if not item["outside"]:
            failures.append(job["id"] + " endpoint still inside service envelope")
        if job["kind"] == "remove":
            check(job["body"] == item["moving"], "wrong service body")
            reverse.insert(0, dict(body=job["body"], offsets_mm=path[::-1].tolist()))
        else:
            active = "@tool"
            while active in sources:
                active += "@"
            check(item["moving"] == active, "wrong service tool")
        for other in remaining:
            for i, (lo, hi) in enumerate(zip(travel, travel[1:]), 1):
                row = next(checks, None)
                key = (job["id"], other, i)
                check(
                    row and (row["step"], row["against"], row["segment"]) == key,
                    "missing service segment",
                )
                # Use the CSV form of a free-text step identifier for the sample lookup.
                step = job["id"]
                if step.lstrip().startswith(("=", "-", "+", "@")):
                    step = "'" + step
                samples = data.pop((step, other, i), [])
                check(
                    len(samples) == count(row["evaluations"], 3, limit),
                    "missing service measurements",
                )
                points = iter(samples)

                def distance(u):
                    point = next(points, None)
                    check(
                        point is not None and abs(point[0] - (lo + u * (hi - lo))) <= 1e-9,
                        "wrong service sampling location",
                    )
                    return point[1]

                length = np.linalg.norm(path[i] - path[i - 1])
                test = bound_segment(lo, hi, length, gap, eps, limit, depth, distance)
                check(
                    next(points, None) is None
                    and row["status"] == test["status"]
                    and row["sample_min_mm"] == test["sample_min_mm"]
                    and same(row["bound_mm"], test["lower_bound_mm"])
                    and same(row["travel_mm"], float(test["sample_time_s"])),
                    "wrong service witness or clearance bound",
                )
                if test["status"] != "CLEAR":
                    failures.append(f"{job['id']} vs {other} segment {i} {test['status']}")
                else:
                    scalar(row["bound_mm"], gap + eps)
                ordered = sorted(samples)
                for (a, d), (b, e) in zip(ordered, ordered[1:]):
                    check(b > a and abs(d - e) <= b - a + 1e-6, "inconsistent service distances")
                    if test["status"] == "CLEAR":
                        check(
                            min(d, e) - (b - a) / 2 >= row["bound_mm"] - 1e-9,
                            "unproved service clearance",
                        )
    check(
        not data
        and next(checks, None) is None
        and (bool(failures) or len(plan) == len(r["steps"]))
        and ([] if failures else reverse) == r["reverse_installation"]
        and failures == r["failed"]
        and len(failures) == r["verification_failures"]
        and r["status"] == ("REVIEW_REQUIRED" if failures else "BOUNDED_CLEAR"),
        "unexpected service records",
    )
    bound = None if failures else min(row["bound_mm"] for row in r["checks"])
    check(
        bound == r["clearance_bound_mm"]
        and min(row["sample_min_mm"] for row in r["checks"]) == r["minimum_sampled_gap_mm"],
        "wrong service aggregate",
    )
    table(folder / "segments.csv", r["checks"])
    table(folder / "sequence.csv", r["steps"])


def plate_evidence(params, r, folder, asm):
    from plate import describe, screen

    *dims, holes = describe(params)
    check(
        r["source_sha256"] == sha(asm / params["step"]),
        "plate STEP mismatch",
    )
    check(
        same(dims, r["size_mm"], 1e-5)
        and same(holes, r["holes"], 2e-5)
        and r["hole_count"] == len(holes),
        "wrong plate measurements",
    )
    volume = math.prod(r["size_mm"])
    for h in r["holes"]:
        d = h["diameter_mm"]
        volume -= (
            math.pi
            / 4
            * (
                d * d * h["depth_mm"]
                + ((h["counterbore_mm"] or d) ** 2 - d * d) * (h["counterbore_depth_mm"] or 0)
            )
        )
    check(
        math.isclose(volume, scalar(r["volume_mm3"], 0), rel_tol=1e-8, abs_tol=1e-6),
        "plate volume mismatch",
    )
    rules = screen(params["process"], r["size_mm"], r["holes"])
    violations = [row for row in rules if not row["passed"]]
    check(
        len(rules) == r["rules_checked"]
        and same(violations, r["violations"])
        and len(violations) == r["verification_failures"]
        and r["status"] == ("REVIEW_REQUIRED" if violations else "CHECKED"),
        "inconsistent manufacturing rules",
    )
    table(folder / "rules.csv", rules)
    table(folder / "holes.csv", r["holes"])


def numerical(solver, params, r, folder):
    import transmission, loadpath

    expected = {"loadpath": loadpath, "transmission": transmission}[solver].solve(
        params, None, None
    )
    check(same(expected, r), "load calculation replay mismatch")
    path = r
    if solver == "loadpath":
        import fasteners

        for key in fasteners.TABLES:
            file = folder / (key + ".csv")
            if key in expected:
                table(file, r[key])
            else:
                check(not file.exists(), "unexpected joint evidence")
    if solver == "transmission":
        table(
            folder / "shafts.csv",
            [
                dict(member=k, **{a: b for a, b in r[k].items() if a != "bearings"})
                for k in ("pinion", "wheel")
            ],
        )
        table(
            folder / "bearings.csv",
            [
                dict(id=f"{k}_{i}", **b)
                for k in ("pinion", "wheel")
                for i, b in enumerate(r[k]["bearings"], 1)
            ],
        )
        path = r["mounts"]
    if path:
        table(folder / "interfaces.csv", path["interfaces"])
        if path["sites"]:
            table(folder / "bolt_sites.csv", path["sites"])
