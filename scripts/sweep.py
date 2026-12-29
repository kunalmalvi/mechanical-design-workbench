"""Conservative full-path pair checks for synchronized rigid bodies with piecewise screw motions."""

from itertools import combinations
import math
import numpy as np
from caseio import run, fields, check, scalar, count
from dfx_common import rows, unique, nn, output, txt


def xyz(v):
    check(isinstance(v, list) and len(v) == 3, "expected three coordinates")
    return np.array([scalar(x) for x in v], float)


def solve(c, out, base):
    from cad import inspect_step, metrics
    fields(c, "bodies times_s clearance_mm", "exclusions max_depth max_evaluations tolerance_mm")
    gap = nn(c["clearance_mm"])
    eps = scalar(c.get("tolerance_mm", 1e-5), 0)
    times = [nn(t) for t in rows(c["times_s"])]
    check(
        len(times) >= 2 and all(y > x for x, y in zip(times, times[1:])),
        "strictly increasing time required",
    )
    names = set()
    bodies = {}
    for b in rows(c["bodies"]):
        fields(b, "id step", "axis pivot_mm poses")
        name = unique(b["id"], names)
        parts = inspect_step(base / b["step"])
        check(len(parts) == 1, "one installed solid per body")
        part = parts[0]
        pivot = xyz(b.get("pivot_mm", [0, 0, 0]))
        axis = xyz(b.get("axis", [0, 0, 1]))
        check(0 < np.linalg.norm(axis) < math.inf, "invalid axis")
        axis /= np.linalg.norm(axis)
        poses = b.get("poses", [[0, 0, 0, 0]] * len(times))
        check(
            len(poses) == len(times) and all(len(q) == 4 for q in poses),
            "one [x,y,z,deg] per key time",
        )
        poses = np.array([[scalar(z) for z in q] for q in poses], float)
        radius = np.linalg.norm(np.max(abs(np.asarray(metrics(part)["bounds_mm"]) - pivot), axis=0))
        bodies[name] = (part, pivot, axis, poses, radius)
    skips = {}
    for x in c.get("exclusions", []):
        fields(x, "pair reason")
        pair = tuple(sorted(x["pair"]))
        check(
            len(set(pair)) == len(pair) == 2 and set(pair) <= bodies.keys() and pair not in skips,
            "invalid exclusion",
        )
        skips[pair] = txt(x["reason"])
    limit = count(c.get("max_evaluations", 1500), 3, 100000)
    depth = count(c.get("max_depth", 15), 1, 28)
    tests, history = bound_paths(bodies, times, gap, eps, limit, depth, skips)
    check(tests, "no active pairs")
    output(out, "distances.csv", history)
    failed = sum(r["status"] != "CLEAR" for r in tests)
    return dict(
        status="REVIEW_REQUIRED" if failed else "BOUNDED_CLEAR",
        verification_failures=failed,
        tests=tests,
        exclusions=c.get("exclusions", []),
        minimum_sampled_gap_mm=min(h["gap_mm"] for h in history),
        scope="Per segment, each STEP rotates about its fixed base axis then translates in world XYZ. Linear interpolation of unwrapped angle and translation only. Validate assumptions, excluded interfaces and tolerances.",
    )


def bound_paths(bodies, times, gap, eps, limit, depth, skips):
    """Pairwise relative travel bound with cached endpoint and midpoint measurements."""
    tests = []
    history = []
    for a, b in combinations(sorted(bodies), 2):
        if (a, b) in skips:
            continue
        for idx, (t0, t1) in enumerate(zip(times, times[1:])):
            deltas = [bodies[name][3][idx + 1] - bodies[name][3][idx] for name in (a, b)]
            speed = np.linalg.norm(deltas[0][:3] - deltas[1][:3]) + sum(
                abs(math.radians(d[3])) * bodies[name][4] for d, name in zip(deltas, (a, b))
            )

            def pose(name, u):
                part, p, axis, poses, _ = bodies[name]
                q = (1 - u) * poses[idx] + u * poses[idx + 1]
                if q[3]:
                    part = part.rotate(tuple(p), tuple(p + axis), float(q[3]))
                return part.translate(tuple(q[:3]))

            cache = {}
            pending = [(0.0, 1.0, 0)]
            state = "CLEAR"
            unresolved = []
            worst = None
            while pending:
                l, r, k = pending.pop()
                mid = (l + r) / 2
                points = (l, mid, r)
                if len(cache) + sum(u not in cache for u in points) > limit:
                    unresolved.append((l, r))
                    continue
                for u in points:
                    if u not in cache:
                        p, q = pose(a, u), pose(b, u)
                        d = nn(float(p.distance(q)))
                        cache[u] = d
                        history.append(
                            dict(body_a=a, body_b=b, time_s=t0 + u * (t1 - t0), gap_mm=d)
                        )
                d = min(cache[u] for u in points)
                if d <= gap + eps:
                    state = "VIOLATION"
                    break
                lower = float(d - speed * (r - l) / 4)
                if lower > gap + eps:
                    worst = lower if worst is None else min(worst, lower)
                elif k >= depth:
                    unresolved.append((l, r))
                else:
                    pending.extend([(mid, r, k + 1), (l, mid, k + 1)])
            if unresolved and state == "CLEAR":
                state = "UNRESOLVED"
            witness = min(cache, key=cache.get)
            tests.append(
                dict(
                    body_a=a,
                    body_b=b,
                    start_s=t0,
                    end_s=t1,
                    status=state,
                    evaluations=len(cache),
                    sample_min_mm=cache[witness],
                    sample_time_s=t0 + witness * (t1 - t0),
                    lower_bound_mm=worst if state == "CLEAR" else None,
                    unresolved_intervals_s=[
                        [t0 + x * (t1 - t0), t0 + y * (t1 - t0)] for x, y in unresolved
                    ],
                )
            )
    return tests, history


if __name__ == "__main__":
    run(solve)
