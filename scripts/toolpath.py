"""Generate or audit a restricted three-axis linear milling study. No machine or controller interface."""

import math, re
from caseio import check, count, scalar, fields, run
from dfx_common import output


def vec(v):
    check(isinstance(v, list) and len(v) == 3, "expected XYZ")
    return list(map(scalar, v))


def box(v):
    a, b = map(vec, v)
    check(all(x < y for x, y in zip(a, b)), "invalid XYZ bounds")
    return a, b


def hits(a, b, lo, hi):
    left, right = 0.0, 1.0
    for x, y, l, h in zip(a, b, lo, hi):
        if y == x:
            if x < l or x > h:
                return False
        else:
            t, u = sorted(((l - x) / (y - x), (h - x) / (y - x)))
            left = max(left, t)
            right = min(right, u)
            if left > right:
                return False
    return True


def solve(c, out, base):
    """Preview rectangular facing passes or inspect explicit XYZ G0/G1 records. Feed in mm/min."""
    fields(
        c, "start_mm travel_mm clearance_z_mm radius_mm tool_length_mm fixtures_mm", "file facing"
    )
    check(("file" in c) != ("facing" in c), "choose a facing operation or reviewed motion file")
    start = vec(c["start_mm"])
    lo, hi = box(c["travel_mm"])
    z = scalar(c["clearance_z_mm"])
    radius = scalar(c["radius_mm"], 0)
    length = scalar(c["tool_length_mm"], 0)
    check(start[2] >= z and all(l <= x <= h for x, l, h in zip(start, lo, hi)), "initial position")
    fixtures = [box(v) for v in c["fixtures_mm"]]
    if "facing" in c:
        op = c["facing"]
        fields(op, "stock_mm depth_mm stepover_mm feed_mm_min plunge_mm_min")
        a, b = box(op["stock_mm"])
        cut = b[2] - scalar(op["depth_mm"], 0)
        step = scalar(op["stepover_mm"], 0)
        feed = scalar(op["feed_mm_min"], 0)
        plunge = scalar(op["plunge_mm_min"], 0)
        check(
            z > b[2] and cut > a[2] and step < 2 * radius,
            "check stock, depth, clearance and stepover",
        )
        n = count(math.ceil((b[1] - a[1]) / step), 1, 20000)
        x1, x2 = a[0] - radius, b[0] + radius
        path = ["G21 G90 G94", f"G0 X{x1} Y{a[1]} Z{z}", f"G1 X{x1} Y{a[1]} Z{cut} F{plunge}"]
        for i in range(n + 1):
            y = a[1] + (b[1] - a[1]) * i / n
            if i:
                path.append(f"G1 X{x1} Y{y} Z{cut} F{feed}")
            path.append(f"G1 X{x2} Y{y} Z{cut} F{feed}")
            x1, x2 = x2, x1
        path.append(f"G0 X{x1} Y{y} Z{z}")
        # No controller program, spindle, offsets, machine-specific commands or automatic transfer.
        (out / "preview.txt").write_text("\n".join(path) + "\n", encoding="ascii")
    else:
        path = [
            s.strip().upper()
            for s in (base / c["file"]).read_text(encoding="ascii").splitlines()
            if s.strip()
        ]
    check(
        len(path) > 1 and path[0] == "G21 G90 G94",
        "require explicit metric, absolute and feed-per-minute header",
    )
    num = r"([-+]?(?:\d+\.?\d*|\.\d+)(?:E[+-]?\d+)?)"
    moves = []
    issues = []
    cutting = rapid = minutes = 0.0
    p = start
    for i, line in enumerate(path[1:], 2):
        m = re.fullmatch(r"G([01]) X" + num + " Y" + num + " Z" + num + "(?: F" + num + ")?", line)
        check(m, f"unsupported or incomplete motion line {i}")
        linear = m[1] == "1"
        end = vec([float(x) for x in m.groups()[1:4]])
        check((m[5] is not None) == linear, "give feed only on G1")
        distance = math.dist(p, end)
        if not all(l <= x <= h for x, l, h in zip(end, lo, hi)):
            issues.append(f"line {i} travel envelope")
        if not linear:
            if min(p[2], end[2]) < z and (p[:2] != end[:2] or end[2] < p[2]):
                issues.append(f"line {i} rapid below clearance")
            rapid += distance
        else:
            cutting += distance
            minutes += distance / scalar(float(m[5]), 0)
        for j, (a, b) in enumerate(fixtures):
            if hits(
                p,
                end,
                [a[0] - radius, a[1] - radius, a[2] - length],
                [b[0] + radius, b[1] + radius, b[2]],
            ):
                issues.append(f"line {i} tool envelope intersects fixture {j + 1}")
        moves.append(
            dict(line=i, mode=m[1], x_mm=end[0], y_mm=end[1], z_mm=end[2], length_mm=distance)
        )
        p = end
    if p[2] < z:
        issues.append("end below clearance")
    output(out, "motion.csv", moves)
    return dict(
        feed_travel_mm=cutting,
        rapid_travel_mm=rapid,
        nominal_feed_min=minutes,
        issues=issues,
        verification_failures=len(issues),
        scope="Offline linear tip travel and conservative tool-box screen only. No offsets, holders, stock removal, rapid doglegs, machine kinematics, controller post or authorization.",
    )


if __name__ == "__main__":
    run(solve)
