"""Adaptive swept-clearance screen for a prescribed rigid translation and fixed-axis rotation."""

import math
import numpy as np
from caseio import check, count, scalar, run, fields
from dfx_common import nn, output
from cad import inspect_step, metrics


def solve(c, out, base):
    """Compare a moving STEP solid against fixed STEP solids. Translation follows rotation in world coordinates."""
    fields(
        c,
        "moving_step fixed_step axis pivot_mm travel_mm angle_deg clearance_mm",
        "max_depth max_evaluations tolerance_mm",
    )
    moving = inspect_step(base / c["moving_step"])
    fixed = inspect_step(base / c["fixed_step"])
    check(len(moving) == 1, "supply one moving solid")
    item = moving[0]

    def vector(k):
        check(len(c[k]) == 3, "supply three coordinates")
        return np.array([scalar(v) for v in c[k]], float)

    axis = vector("axis")
    pivot = vector("pivot_mm")
    shift = vector("travel_mm")
    check(np.linalg.norm(axis) > 0, "zero axis")
    axis /= np.linalg.norm(axis)
    angle = scalar(c["angle_deg"])
    clearance = nn(c["clearance_mm"])
    eps = scalar(c.get("tolerance_mm", 1.0e-5), 0)
    depth = count(c.get("max_depth", 15), 1, 30)
    budget = count(c.get("max_evaluations", 2048), 3, 100000)
    bounds = np.array(metrics(item)["bounds_mm"])
    radius = np.linalg.norm(np.max(abs(bounds - pivot), axis=0))
    speed = float(np.linalg.norm(shift) + abs(math.radians(angle)) * radius)
    samples = {}
    pending = [(0.0, 1.0, 0)]
    unresolved = []
    violation = None

    def sample(t):
        if t not in samples:
            s = item.rotate(tuple(pivot), tuple(pivot + axis), angle * t) if angle else item
            s = s.translate(tuple(shift * t))
            gap, j = min((s.distance(part), i) for i, part in enumerate(fixed))
            check(math.isfinite(gap) and gap >= 0, "invalid CAD distance")
            samples[t] = dict(fraction=t, gap_mm=gap, obstacle=j + 1)
        return samples[t]["gap_mm"]

    while pending:
        l, r, k = pending.pop()
        mid = (l + r) / 2
        if len(samples) + sum(t not in samples for t in (l, mid, r)) > budget:
            unresolved.append([l, r])
            continue
        distances = [sample(t) for t in (l, mid, r)]
        if min(distances) <= clearance + eps:
            violation = [l, mid, r][distances.index(min(distances))]
            break
        # Every pose lies within (r-l)/4 of at least one of these three samples.
        if min(distances) - speed * (r - l) / 4 > clearance + eps:
            continue
        if k >= depth:
            unresolved.append([l, r])
            continue
        pending.extend([(mid, r, k + 1), (l, mid, k + 1)])
    output(out, "clearances.csv", [samples[k] for k in sorted(samples)])
    status = (
        "CLEARANCE_VIOLATION"
        if violation is not None
        else "UNRESOLVED"
        if unresolved
        else "BOUNDED_CLEAR"
    )
    return dict(
        status=status,
        verification_failures=int(status != "BOUNDED_CLEAR"),
        evaluations=len(samples),
        minimum_sampled_gap_mm=min(s["gap_mm"] for s in samples.values()),
        violation_fraction=violation,
        uncertain_intervals=unresolved,
        motion_bound_mm=speed,
        scope="Prescribed single-axis rotation plus translation only. CAD kernel tolerance, fixture location and deformation require separate validation.",
    )


if __name__ == "__main__":
    run(solve)
