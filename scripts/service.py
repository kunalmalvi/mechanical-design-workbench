"""Order-sensitive withdrawal, reverse installation and tool access on positioned STEP parts."""

import numpy as np
from caseio import check, count, fields, run, scalar, sha
from dfx_common import nn, output, rows, unique
from sweep import bound_paths, xyz


def pose_data(part, points):
    return (
        part,
        np.zeros(3),
        np.array([0, 0, 1.0]),
        np.column_stack((points, np.zeros(len(points)))),
        0.0,
    )


def routes(c):
    ids = set()
    seen = set()
    plans = []
    for b in rows(c["bodies"]):
        fields(b, "id step")
        unique(b["id"], ids)
    remaining = {b["id"] for b in c["bodies"]}
    for job in rows(c["steps"]):
        key = unique(job["id"], seen)
        kind = job["kind"]
        check(kind in ("remove", "tool"), "expected remove or tool")
        fields(job, "id kind path_mm " + ("body" if kind == "remove" else "envelope"))
        if kind == "remove":
            active = job["body"]
            check(active in remaining, "unknown or previously removed body")
            remaining.remove(active)
            check(remaining, "leave a fixed reference body")
        else:
            env = job["envelope"]
            check(env["shape"] in ("cylinder", "box"), "tool envelope must be a cylinder or box")
            fields(
                env,
                "shape at_mm " + ("size_mm" if env["shape"] == "box" else "diameter_mm length_mm"),
                "rotate_deg",
            )
        path = np.array([xyz(x) for x in rows(job["path_mm"])])
        check(
            2 <= len(path) <= 100
            and np.all(path[0] == 0)
            and np.all(np.linalg.norm(np.diff(path, axis=0), axis=1) > 0),
            key + " needs nonzero segments starting at zero displacement",
        )
        plans.append((job, path, sorted(remaining)))
    return plans


def solve(c, out, base):
    from assembly import primitive
    from cad import inspect_step, metrics

    fields(c, "bodies steps clearance_mm", "max_depth max_evaluations tolerance_mm")
    plans = routes(c)
    gap = nn(c["clearance_mm"])
    eps = scalar(c.get("tolerance_mm", 1e-5), 0)
    limit = count(c.get("max_evaluations", 1500), 3, 100000)
    depth = count(c.get("max_depth", 15), 1, 28)
    parts = {}
    hashes = {}
    bounds = []
    for b in c["bodies"]:
        src = base / b["step"]
        bodies = inspect_step(src)
        check(len(bodies) == 1, "one solid per service body")
        parts[b["id"]] = bodies[0]
        hashes[b["id"]] = sha(src)
        bounds.append(metrics(bodies[0])["bounds_mm"])
    lo = np.min(np.array(bounds)[:, 0], axis=0)
    hi = np.max(np.array(bounds)[:, 1], axis=0)
    results = []
    checks = []
    failures = []
    trace = []
    reverse = []
    for job, path, remaining in plans:
        key = job["id"]
        remove = job["kind"] == "remove"
        if remove:
            active = job["body"]
            moving = parts[active]
        else:
            active = "@tool"
            while active in parts:
                active += "@"
            moving = primitive(job["envelope"], {})
        end_lo, end_hi = np.array(metrics(moving)["bounds_mm"]) + path[-1]
        outside = bool(np.any(end_lo > hi + gap + eps) or np.any(end_hi < lo - gap - eps))
        if not outside:
            failures.append(key + " endpoint still inside service envelope")
        segment_lengths = np.linalg.norm(np.diff(path, axis=0), axis=1)
        arc = np.r_[0.0, np.cumsum(segment_lengths)]
        for other in remaining:
            pair = {
                active: pose_data(moving, path),
                other: pose_data(parts[other], np.zeros_like(path)),
            }
            tests, history = bound_paths(pair, arc, gap, eps, limit, depth, {})
            itr = iter(history)
            for index, test in enumerate(tests, 1):
                for _ in range(test["evaluations"]):
                    h = next(itr)
                    trace.append(
                        dict(
                            step=key,
                            against=other,
                            segment=index,
                            travel_mm=float(h["time_s"]),
                            gap_mm=h["gap_mm"],
                        )
                    )
                state = test["status"]
                checks.append(
                    dict(
                        step=key,
                        against=other,
                        segment=index,
                        status=state,
                        sample_min_mm=test["sample_min_mm"],
                        bound_mm=test["lower_bound_mm"],
                        travel_mm=float(test["sample_time_s"]),
                        evaluations=test["evaluations"],
                    )
                )
                if state != "CLEAR":
                    failures.append(f"{key} vs {other} segment {index} {state}")
        results.append(
            dict(
                step=key,
                kind=job["kind"],
                moving=active,
                against=" ".join(remaining),
                travel_mm=float(arc[-1]),
                outside=outside,
            )
        )
        if failures:
            break
        if remove:
            reverse.insert(0, dict(body=active, offsets_mm=path[::-1].tolist()))
    output(out, "sequence.csv", results)
    output(out, "segments.csv", checks)
    output(out, "distances.csv", trace)
    return dict(
        steps=results,
        checks=checks,
        source_sha256=hashes,
        status="REVIEW_REQUIRED" if failures else "BOUNDED_CLEAR",
        reverse_installation=[] if failures else reverse,
        failed=failures,
        verification_failures=len(failures),
        step_count=len(results),
        minimum_sampled_gap_mm=min(t["sample_min_mm"] for t in checks),
        clearance_bound_mm=None if failures else min(t["bound_mm"] for t in checks),
        scope="Reversible translation routes relative to installed coordinates. Tool starts in working pose. Remove completed parts from the work zone. Scalar clearance, no contact allowance, deformation, reach ergonomics or handling beyond the envelope.",
    )


if __name__ == "__main__":
    run(solve)
