"""Replay selected component calculations and examine the recorded CAD evidence without OpenCascade."""

import math
from collections import defaultdict
from caseio import check, load, scalar, sha

METHODS = {
    "transmission": ["shafts.csv", "bearings.csv", "interfaces.csv", "bolt_sites.csv"],
    "loadpath": ["interfaces.csv", "bolt_sites.csv"],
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
                for leaf in ["output.json", *METHODS[spec["solver"]]]:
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

    check(
        rows(path) == [{k: cell(v) for k, v in row.items()} for row in data],
        "inconsistent " + path.name,
    )


def service_evidence(params, r, folder, asm):
    from service import routes
    from runcheck import rows
    import numpy as np

    sources = {b["id"]: sha(asm / b["step"]) for b in params["bodies"]}
    check(r["source_sha256"] == sources and r["status"] == "BOUNDED_CLEAR", "service STEP mismatch")
    data = defaultdict(list)
    for h in rows(folder / "distances.csv"):
        data[h["step"], h["against"], int(h["segment"])].append(
            (scalar(float(h["travel_mm"])), scalar(float(h["gap_mm"])))
        )
    plan = routes(params)
    check(r["step_count"] == len(plan) == len(r["steps"]), "incomplete service plan")
    limit = params["clearance_mm"] + params.get("tolerance_mm", 1e-5)
    reverse = []
    checks = iter(r["checks"])
    for (job, path, remaining), item in zip(plan, r["steps"]):
        travel = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
        check(
            item["step"] == job["id"]
            and item["kind"] == job["kind"]
            and item["outside"] is True
            and item["against"] == " ".join(remaining)
            and same(item["travel_mm"], float(travel[-1])),
            "service sequence mismatch",
        )
        if job["kind"] == "remove":
            check(job["body"] == item["moving"], "wrong service body")
            reverse.insert(0, dict(body=job["body"], offsets_mm=path[::-1].tolist()))
        for other in remaining:
            for i, (lo, hi) in enumerate(zip(travel, travel[1:]), 1):
                row = next(checks, None)
                key = (job["id"], other, i)
                check(
                    row
                    and (row["step"], row["against"], row["segment"]) == key
                    and row["status"] == "CLEAR",
                    "missing service segment",
                )
                points = sorted(data.pop(key, []))
                check(
                    len(points) == row["evaluations"] >= 3
                    and abs(points[0][0] - lo) < 1e-9
                    and abs(points[-1][0] - hi) < 1e-9,
                    "missing service measurements",
                )
                check(
                    min(g for _, g in points) == row["sample_min_mm"]
                    and (row["travel_mm"], row["sample_min_mm"]) in points,
                    "wrong service witness",
                )
                bound = scalar(row["bound_mm"], limit)
                # Separation changes by at most relative travel. Every point is within
                # half the adjacent sample spacing of a recorded location.
                for (a, d), (b, e) in zip(points, points[1:]):
                    check(
                        b > a
                        and abs(d - e) <= b - a + 1e-6
                        and min(d, e) - (b - a) / 2 >= bound - 1e-9,
                        "unproved service clearance",
                    )
    check(
        not data and next(checks, None) is None and reverse == r["reverse_installation"],
        "unexpected service records",
    )
    check(
        min(row["bound_mm"] for row in r["checks"]) == r["clearance_bound_mm"]
        and min(row["sample_min_mm"] for row in r["checks"]) == r["minimum_sampled_gap_mm"],
        "wrong service aggregate",
    )
    table(folder / "segments.csv", r["checks"])
    table(folder / "sequence.csv", r["steps"])


def plate_evidence(params, r, folder, asm):
    from plate import describe, screen

    *dims, holes = describe(params)
    check(
        r["status"] == "CHECKED" and r["source_sha256"] == sha(asm / params["step"]),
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
    check(
        all(row["passed"] for row in rules)
        and len(rules) == r["rules_checked"]
        and not r["violations"],
        "failed manufacturing rule",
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


def review(case, base_env, trial, cad, combined):
    from design import analysis_inputs, read_metric, score
    from engineering_math import bind, qty
    from units import unit_of
    from engineering_math import unit

    measured = {(r["phase"], r["load"], r["id"]): float(r["actual"]) for r in combined}
    for phase in ("screen", "validation"):
        specs = case.get(phase, {}).get("analyses", [])
        if not any(a["solver"] in METHODS for a in specs):
            continue
        for load_id, inputs in case["loads"].items():
            env = base_env.copy()
            for k, v in inputs.items():
                bind(env, k, qty(*v))
            for a in specs:
                solver = a["solver"]
                folder = trial / phase / load_id / a["id"]
                params = analysis_inputs(a, env, cad if phase == "validation" else None)
                check(params == load(folder / "input.json"), "selected analysis inputs changed")
                r = load(folder / "output.json")
                check(r.get("verification_failures", 0) == 0, "failed selected analysis")
                if solver in ("loadpath", "transmission"):
                    numerical(solver, params, r, folder)
                elif solver == "service":
                    service_evidence(params, r, folder, trial / "assembly")
                elif solver == "plate":
                    plate_evidence(params, r, folder, trial / "assembly")
                for k, (path, u) in a["read"].items():
                    native = unit_of(path, r)
                    check(not native or unit(native) == unit(u), "source unit mismatch")
                    bind(env, k, qty(read_metric(r, path), u))
            for spec in case[phase]["requirements"]:
                check(
                    same(score(spec, env), measured[phase, load_id, spec["id"]]),
                    "selected analysis metric mismatch",
                )
    return artifacts(case, trial)
