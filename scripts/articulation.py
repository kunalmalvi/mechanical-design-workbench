"""Bind a planar linkage to installed STEP occurrences and bound interpolated rigid motion."""

import math
from itertools import combinations
from caseio import fields, check, count, scalar, sha, load
from dfx_common import nn, rows, txt, output
import kinematics
from sweep import bound_segment

GROUND = "ground"
ZERO = [0, 0, 0, 0]


def bind_assembly(c, geometry):
    fields(
        c, "motion fixed clearance_mm max_joint_error_mm", "exclusions max_evaluations max_depth"
    )
    moving = rows(c["motion"]["moving"])
    fixed = c["fixed"]
    check(
        isinstance(fixed, list)
        and len(fixed + moving) == len(set(fixed + moving))
        and set(fixed + moving) == set(geometry["parts"])
        and GROUND not in geometry["parts"],
        "partition every assembly occurrence into moving or fixed",
    )
    c["bounds_mm"] = {
        k: [list(row) for row in p["bounds_mm"]] for k, p in geometry["parts"].items()
    }
    c["fit_sources"] = {}
    for j in rows(c["motion"]["joints"]):
        if "fit" not in j:
            continue
        fields(j, "id fit", "limits_deg")
        matches = [
            i for i, m in enumerate(geometry["mates"]) if m["id"] == j["fit"] and m["kind"] == "fit"
        ]
        check(len(matches) == 1, "select one cylindrical fit")
        ix = matches[0]
        m = geometry["mates"][ix]
        origins = []
        for label in ("parts", "assembly"):
            facts = geometry["mate_measurements"][label][ix]
            check("shaft_origin_mm" in facts, "enable joint_axis on the selected fit")
            u = facts["shaft_direction"]
            check(
                math.hypot(*u[:2]) < 1e-9
                and facts["axis_offset_mm"] < 1e-6
                and facts["axis_sine"] < 1e-9,
                "automatic hinge needs concentric Z-parallel measured axes",
            )
            origins.append(facts["shaft_origin_mm"][:2])
        check(math.dist(*origins) < 1e-5, "shaft centers differ across exports")
        a, b = [GROUND if m[k] in fixed else m[k] for k in ("a", "b")]
        c["fit_sources"][j["id"]] = j.pop("fit")
        j.update(kind="pin", a=a, b=b, point_mm=origins[0])
    return c


def sources(c, base):
    return {k: sha(base / "parts" / (k + ".step")) for k in c["bounds_mm"]}


def chord_error(c, r, i):
    """Bound point drift between stations by the second derivative interpolation remainder."""

    def terms(body, p):
        if body == GROUND:
            return 0, 0, 0
        a, b = [r["poses"][k][body] for k in (i, i + 1)]
        w = abs(math.radians(b[3] - a[3]))
        arm = math.dist(p, r["origins_mm"][body])
        return math.dist(a[:2], b[:2]) + arm * w, arm * w * w, w

    # The driven solver scales point residuals by a characteristic length.
    residual = max(h["scaled_residual"] for h in r["frames"][i : i + 2])
    allowance = math.sqrt(2) * r["length_scale_mm"] * residual
    bound = allowance
    for j in c["motion"]["joints"]:
        if j["kind"] == "gear":
            continue
        p = j["point_mm"]
        va, aa, w = terms(j["a"], p)
        vb, ab, _ = terms(j["b"], p)
        curvature = aa + ab
        if j["kind"] == "slide":
            # Relative motion along a rotating guide has two product-rule terms.
            def xy(body):
                if body == GROUND:
                    return p
                q = r["poses"][i][body]
                o = r["origins_mm"][body]
                v = kinematics.rotate([x - y for x, y in zip(p, o)], math.radians(q[3]))
                return [float(v[k] + o[k] + q[k]) for k in range(2)]

            distance = math.dist(xy(j["a"]), xy(j["b"]))
            curvature += 2 * w * (va + vb) + w * w * (distance + va + vb)
        bound = max(bound, allowance + curvature / 8)
    return bound


def inspect_path(c, r, measure):
    fixed = set(c["fixed"])
    gap = nn(c["clearance_mm"])
    allowed = nn(c["max_joint_error_mm"])
    depth = count(c.get("max_depth", 14), 1, 24)
    budget = count(c.get("max_evaluations", 500), 3, 20000)
    pairs = {(a, b) for a, b in combinations(sorted(c["bounds_mm"]), 2) if not {a, b} <= fixed}
    for exclusion in c.get("exclusions", []):
        fields(exclusion, "pair reason")
        txt(exclusion["reason"])
        check(isinstance(exclusion["pair"], list), "name an excluded pair")
        pair = tuple(sorted(exclusion["pair"]))
        check(pair in pairs, "unknown, repeated or inactive exclusion")
        pairs.remove(pair)
    check(pairs, "need an active clearance pair")
    radii = {}
    for k, bounds in c["bounds_mm"].items():
        p = r["origins_mm"].get(k, [0, 0])
        radii[k] = 2e-5 + math.hypot(*(max(abs(row[j] - p[j]) for row in bounds) for j in range(2)))
    tests = []
    failed = []
    times = [h["time_s"] for h in r["frames"]]
    max_drift = 0
    for ix, (t0, t1) in enumerate(zip(times, times[1:])):
        drift = chord_error(c, r, ix)
        max_drift = max(max_drift, drift)
        if drift > allowed:
            failed.append(f"segment {ix} joint interpolation bound above limit")
        for a, b in sorted(pairs):
            shifts = []
            for k in (a, b):
                q0, q1 = [r["poses"][j].get(k, ZERO) for j in (ix, ix + 1)]
                shifts.append([v - u for u, v in zip(q0, q1)])
            speed = math.dist(shifts[0][:2], shifts[1][:2]) + sum(
                abs(math.radians(d[3])) * radii[k] for d, k in zip(shifts, (a, b))
            )

            def sample(u):
                return measure(ix, a, b, u, t0 + u * (t1 - t0), speed)

            record = bound_segment(t0, t1, speed, gap, 1e-5, budget, depth, sample)
            tests.append(dict(segment=ix, body_a=a, body_b=b, joint_error_bound_mm=drift, **record))
            if record["status"] != "CLEAR":
                failed.append(f"{a}/{b} segment {ix} " + record["status"])
    return dict(
        clearance_mm=gap,
        tests=tests,
        failed=failed,
        verification_failures=len(failed),
        status="REVIEW_REQUIRED" if failed else "INTERPOLATED_PATH_CLEAR",
        max_joint_error_bound_mm=max_drift,
        clearance_bound_mm=None if failed else min(row["lower_bound_mm"] for row in tests),
        minimum_sampled_gap_mm=min(row["sample_min_mm"] for row in tests),
        exclusions=c.get("exclusions", []),
        scope="Synchronized, piecewise linear translation and unwrapped rotation on installed STEP solids. Distance bounds apply to that interpolated path. Joint residuals do not bound differences from a physical path. Fixed pairs, declared exclusions, deformation and tolerances need separate review.",
    )


def solve(c, out, base):
    from cad import inspect_step, metrics
    from viewer import render
    from selected_checks import same

    r = kinematics.solve(c["motion"], out, base)
    if r["failed"]:
        return r
    r["source_sha256"] = sources(c, base)
    parts = {}
    for k, bounds in c["bounds_mm"].items():
        solids = inspect_step(base / "parts" / (k + ".step"))
        check(
            len(solids) == 1
            and same([list(x) for x in metrics(solids[0])["bounds_mm"]], bounds, 1e-5),
            "articulation STEP bounds differ",
        )
        parts[k] = solids[0]
    samples = []

    def place(k, i, u):
        s = parts[k]
        if k not in r["origins_mm"]:
            return s
        q0, q1 = [r["poses"][j][k] for j in (i, i + 1)]
        x, y, _, angle = [a + u * (b - a) for a, b in zip(q0, q1)]
        p = r["origins_mm"][k]
        if angle:
            s = s.rotate((*p, 0), (*p, 1), angle)
        return s.translate((x, y, 0))

    def measure(i, a, b, u, t, speed):
        d = float(place(a, i, u).distance(place(b, i, u)))
        samples.append(dict(segment=i, body_a=a, body_b=b, fraction=u, time_s=t, gap_mm=d))
        return d

    r.update(inspect_path(c, r, measure))
    output(out, "segments.csv", r["tests"])
    output(out, "distances.csv", samples)
    occurrences = load(base / "model.json")["occurrences"]
    render(
        parts,
        out / "playback.html",
        {o["id"]: o.get("explode_mm", [0, 0, 0]) for o in occurrences},
        {o["id"]: o.get("color", "#497997") for o in occurrences},
        motion=r,
    )
    return r


def verify(c, r, predicted, folder, base):
    """Replay the entire subdivision tree without importing the geometry kernel."""
    from runcheck import rows as read
    from selected_checks import same, table

    if predicted["failed"]:
        check(same(predicted, r), "incorrect failed mechanism")
        return
    check(
        same(predicted["poses"], r["poses"]) and same(predicted["frames"], r["frames"]),
        "motion trajectory differs",
    )
    # Use saved stations to preserve round-off in recorded sample times across runtimes.
    data = iter(read(folder / "distances.csv"))
    by_pair = {}

    def measure(i, a, b, u, t, speed):
        row = next(data, None)
        check(
            row is not None
            and set(row) == {"segment", "body_a", "body_b", "fraction", "time_s", "gap_mm"}
            and (int(row["segment"]), row["body_a"], row["body_b"]) == (i, a, b)
            and scalar(float(row["fraction"])) == u
            and scalar(float(row["time_s"])) == t,
            "path sample mismatch",
        )
        d = nn(float(row["gap_mm"]))
        by_pair.setdefault((i, a, b), []).append((u, d, speed))
        return d

    path = inspect_path(c, r, measure)
    check(next(data, None) is None, "extra sweep samples")
    for (i, a, b), points in by_pair.items():
        points.sort()
        for (u, x, v), (w, y, _) in zip(points, points[1:]):
            check(abs(y - x) <= v * (w - u) + 1e-6, "impossible change in gap")
        if i:
            prev = by_pair[i - 1, a, b][-1]
            check(abs(prev[1] - points[0][1]) <= 1e-6, "shared endpoint mismatch")
    expected = dict(predicted, source_sha256=sources(c, base))
    expected.update(path)
    check(same(expected, r), "motion clearance replay mismatch")
    table(folder / "segments.csv", r["tests"])
    from viewer import verify_playback

    verify_playback(folder / "playback.html", r, base)
