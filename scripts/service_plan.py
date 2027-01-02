"""Plan reversible translations of placed STEP occurrences with explicit tool access."""

from collections import deque
from math import dist, isfinite

from caseio import check, count, fields, scalar
from dfx_common import nn, rows, txt
from step_features import sheet

GUARD = 1e-5  # mm, separate from the user's allowance
ZERO = [0, 0, 0]
AXES = ("+X", "-X", "+Y", "-Y", "+Z", "-Z")


def ids(values, allowed):
    check(
        isinstance(values, list)
        and all(isinstance(v, str) and v in allowed for v in values)
        and len(set(values)) == len(values),
        "unknown or repeated occurrence",
    )
    return values


def path_for(spec, box, world, gap):
    """A tool starts at its working pose. All declared offsets point outward."""
    if "axis" in spec:
        a = spec["axis"]
        check(a in AXES, "expected a signed world axis")
        j = "XYZ".index(a[1])
        side = int(a[0] == "+")
        end = ZERO.copy()
        end[j] = world[side][j] - box[1 - side][j] + (1 if side else -1) * (gap + 1)
        if end[j] * (1 if side else -1) < 1:
            end[j] = 1 if side else -1
        points = [ZERO, end]
    else:
        points = rows(spec["path_mm"])
    count(len(points), 2, 33)
    for p in points:
        check(isinstance(p, list) and len(p) == 3, "expected XYZ offsets")
        for v in p:
            scalar(v, -1e8, 1e8)
    check(
        points[0] == ZERO
        and all(dist(p, q) > GUARD for p, q in zip(points, points[1:])),
        "start at zero and supply distinct offsets",
    )
    return points


def box_gaps(a, b, p, q):
    """Signed lower separations on the six world half-spaces over one segment."""
    for j in range(3):
        yield a[0][j] - b[1][j] + min(p[j], q[j])
        yield b[0][j] - a[1][j] - max(p[j], q[j])


def segment(body, other, box, fixed, p, q, gap, seat, limit, budget):
    """Exclude by swept box or use the same adaptive distance bound as sweep.py."""
    from sweep import bound_segment

    length = dist(p, q)
    lower = max(box_gaps(box, fixed, p, q))
    if lower > gap + GUARD:
        return dict(status="CLEAR", method="box", bound_mm=lower, evaluations=0)
    if seat:
        # Only an explicitly named starting contact can open without a running gap.
        # One common world plane must separate the complete solids from u=0 onward.
        opens = any(
            x == 0 and y > gap + GUARD
            for x, y in zip(box_gaps(box, fixed, p, p), box_gaps(box, fixed, q, q))
        )
        if opens and nn(body.distance(other)) <= GUARD:
            return dict(
                status="CLEAR", method="seat_release", bound_mm=0, evaluations=1
            )
    if budget[0] < 3:
        return dict(
            status="UNRESOLVED",
            method="budget",
            evaluations=0,
            unresolved_mm=[[0, length]],
        )

    def distance(u):
        shift = tuple(x + u * (y - x) for x, y in zip(p, q))
        return nn(body.translate(shift).distance(other))

    r = bound_segment(
        0, length, length, gap, GUARD, min(limit, budget[0]), 20, distance
    )
    budget[0] -= r["evaluations"]
    return dict(
        status=r["status"],
        method="adaptive",
        bound_mm=r["lower_bound_mm"],
        sample_mm=r["sample_min_mm"],
        at_mm=r["sample_time_s"],
        evaluations=r["evaluations"],
        unresolved_mm=r["unresolved_intervals_s"],
    )


def search(routes, targets, limit):
    """Breadth first over remaining configurations. Retire only fully bounded moves."""
    # Removal is monotone. Parts outside the dependency closure cannot help.
    relevant = set(targets)
    while True:
        prior = len(relevant)
        for r in routes:
            if r["part"] in relevant and not r["issues"]:
                relevant.update(r["requires"])
        if len(relevant) == prior:
            break
    usable = [
        (r, frozenset(r["requires"]))
        for r in routes
        if r["part"] in relevant and not r["issues"]
    ]
    waiting = deque([(frozenset(), [])])
    seen = {frozenset()}
    while waiting:
        gone, steps = waiting.popleft()
        for r, needs in usable:
            key = r["part"]
            if key in gone or not needs <= gone:
                continue
            nxt = gone | {key}
            if nxt in seen:
                continue
            path = steps + [r]
            if len(seen) >= limit:
                return "SEARCH_LIMIT", [], len(seen)
            if targets <= nxt:
                return "SEQUENCE_FOUND", path, len(seen) + 1
            seen.add(nxt)
            waiting.append((nxt, path))
    pending = any(r["part"] in relevant and r["unresolved"] for r in routes)
    return ("UNRESOLVED" if pending else "NO_SEQUENCE"), [], len(seen)


def operations(selected):
    """Reverse every operation, including tool approach and return, in the same context."""
    gone = []
    steps = []
    for route in selected:
        for m in route["motions"]:
            tool = m["moving"] != route["part"]
            for action in ["approach", "withdraw"] if tool else ["remove"]:
                path = m["path_mm"]
                steps.append(
                    dict(
                        route=route["id"],
                        part=route["part"],
                        action=action,
                        moving=m["moving"],
                        absent=gone.copy(),
                        path_mm=path[::-1] if action == "approach" else path,
                        travel_mm=m["travel_mm"],
                    )
                )
        gone.append(route["part"])
    inverse = dict(remove="install", approach="withdraw", withdraw="approach")
    reverse = [
        dict(s, action=inverse[s["action"]], path_mm=s["path_mm"][::-1])
        for s in reversed(steps)
    ]
    return steps, reverse


def evaluate(spec, bodies, collisions, out):
    from assembly import primitive
    from cad import metrics
    from assembly_geometry import common, volume

    fields(spec, "basis targets routes clearance_mm", "max_states max_evaluations")
    basis = txt(spec["basis"])
    gap = nn(spec["clearance_mm"])
    limit = count(spec.get("max_evaluations", 1500), 3, 10000)
    states = count(spec.get("max_states", 10000), 1, 50000)
    targets = ids(rows(spec["targets"]), bodies)
    choices = rows(spec["routes"])
    count(len(choices), 1, 128)
    boxes = {k: metrics(v)["bounds_mm"] for k, v in bodies.items()}
    world = [
        [fn(box[j][i] for box in boxes.values()) for i in range(3)]
        for j, fn in enumerate((min, max))
    ]
    check(
        all(isfinite(v) and abs(v) < 1e8 for side in world for v in side),
        "check the location and scale of this assembly",
    )
    tools = {}
    trials = []
    records = []
    budget = [100000]
    for index, item in enumerate(choices, 1):
        fields(
            item,
            "part tools " + ("axis" if "axis" in item else "path_mm"),
            "seats after",
        )
        part = ids([item["part"]], bodies)[0]
        after = ids(item.get("after", []), bodies.keys() - {part})
        check(
            isinstance(item["tools"], list) and len(item["tools"]) <= 8,
            "supply a list of at most eight tools per route",
        )
        rid = f"R{index:03d}"
        motions, issues = [], []
        blocks, unresolved = set(), set()
        for job in item["tools"] + [item]:
            tool = job is not item
            if tool:
                fields(
                    job,
                    "reach_mm envelope " + ("axis" if "axis" in job else "path_mm"),
                    "seats",
                )
                env = job["envelope"]
                check(
                    isinstance(env, dict) and env.get("shape") in ("box", "cylinder"),
                    "expected a tool box or cylinder",
                )
                fields(
                    env,
                    "shape at_mm "
                    + ("size_mm" if env["shape"] == "box" else "diameter_mm length_mm"),
                    "rotate_deg",
                )
                check(len(tools) < 128, "reduce the tool count")
                moving = f"T{len(tools) + 1:03d}"
                body = tools[moving] = primitive(env, {})
                box = metrics(body)["bounds_mm"]
            else:
                moving = part
                box, body = boxes[part], bodies[part]
            seats = ids(job.get("seats", []), bodies.keys() - {moving})
            path = path_for(job, box, world, gap)
            outside = max(box_gaps(box, world, path[-1], path[-1])) > gap + GUARD
            if not outside:
                issues.append(moving + " endpoint inside service envelope")
            m = dict(
                moving=moving,
                path_mm=path,
                outside=outside,
                seats=seats,
                travel_mm=sum(dist(p, q) for p, q in zip(path, path[1:])),
            )
            if tool:
                reach = nn(job["reach_mm"])
                d = nn(body.distance(bodies[part]))
                m.update(envelope=env, reach_mm=reach, working_gap_mm=d)
                if d > reach:
                    issues.append(moving + " beyond stated reach")
            motions.append(m)
            for key, other in bodies.items():
                if key == moving:
                    continue
                fixed = boxes[key]
                # A wholly enclosed tool may have a positive boundary distance.
                nested = (
                    tool
                    and max(box_gaps(box, fixed, ZERO, ZERO)) <= 0
                    and volume(common(body, other)) > 0
                )
                for i, (p, q) in enumerate(zip(path, path[1:]), 1):
                    check(len(records) < 30000, "reduce the number of route segments")
                    if nested:
                        result = dict(
                            status="VIOLATION", method="initial_overlap", evaluations=0
                        )
                    else:
                        result = segment(
                            body,
                            other,
                            box,
                            fixed,
                            p,
                            q,
                            gap,
                            i == 1 and key in seats,
                            limit,
                            budget,
                        )
                    records.append(
                        dict(route=rid, moving=moving, against=key, segment=i, **result)
                    )
                    if result["status"] != "CLEAR":
                        (blocks if result["status"] == "VIOLATION" else unresolved).add(
                            key
                        )
                        break
        if part in blocks | unresolved:
            issues.append("tool path against serviced part is not clear")
        trials.append(
            dict(
                id=rid,
                part=part,
                motions=motions,
                after=after,
                blocked_by=sorted(blocks),
                unresolved=sorted(unresolved),
                issues=issues,
                requires=sorted((blocks | unresolved | set(after)) - {part}),
            )
        )
    movable = {r["part"] for r in trials}
    check(
        set(targets) <= movable and movable < bodies.keys(),
        "supply a route for each target and leave a fixed reference",
    )
    fixed = sorted(bodies.keys() - movable)
    if collisions:
        status, selected, seen = "INTERFERENCE", [], 0
    else:
        status, selected, seen = search(trials, set(targets), states)
    steps, reverse = operations(selected)
    removed = [r["part"] for r in selected]
    selected_ids = [r["id"] for r in selected]
    for r in trials:
        r["selected"] = r["id"] in selected_ids
        r["fixed_blockers"] = sorted(set(r["requires"]).intersection(fixed))
    # Use only pairs still present in the chosen configurations. Never quote a
    # running clearance across a deliberately released seat.
    active = {s["route"]: set(s["absent"]) for s in steps}
    for r in records:
        r["in_sequence"] = (
            r["route"] in active and r["against"] not in active[r["route"]]
        )
        if r["in_sequence"]:
            check(r["status"] == "CLEAR", "incomplete sequence evidence")
    running = [r for r in records if r["in_sequence"] and r["method"] != "seat_release"]
    governing = min(running, key=lambda r: r["bound_mm"], default=None)
    sheet(out / "routes.csv", trials)
    sheet(out / "segments.csv", records)
    if steps:
        sheet(out / "sequence.csv", steps)
        sheet(out / "installation.csv", reverse)
    return dict(
        status=status,
        basis=basis,
        targets=targets,
        clearance_mm=gap,
        guard_mm=GUARD,
        fixed=fixed,
        states=seen,
        governing_segment=governing,
        seat_releases=sum(
            r["method"] == "seat_release" and r["in_sequence"] for r in records
        ),
        routes=trials,
        segments=records,
        removals=removed,
        additional_removals=[k for k in removed if k not in targets],
        remaining=sorted(bodies.keys() - set(removed)),
        sequence=steps,
        installation=reverse,
    ), tools
