"""One driven planar degree of freedom, installed coordinates in mm, ideal joints."""

import math
import numpy as np
from caseio import check, count, fields, scalar, run
from dfx_common import rows, txt, unique, nn, output
from engineering_math import name


def vector(v):
    check(isinstance(v, list) and len(v) == 2, "expected two planar coordinates")
    return np.array([scalar(x) for x in v], dtype=float)


def direction(v):
    u = vector(v)
    return u / scalar(math.hypot(*u), 0)


def rotate(v, angle):
    x, y = v
    c, s = math.cos(angle), math.sin(angle)
    return np.array([c * x - s * y, s * x + c * y])


def normal(v):
    return np.array([-v[1], v[0]])


class Linkage:
    """Use zero displacement at the installed position, with body origins near the joints."""

    def __init__(self, c):
        fields(c, "basis moving joints drive probe", "min_condition_ratio")
        txt(c["basis"])
        self.bodies = rows(c["moving"])
        check(
            len(self.bodies) <= 24 and len(rows(c["joints"])) <= 64,
            "split large mechanisms",
        )
        seen = {"ground"}
        nodes = {name(unique(k, seen)): [] for k in self.bodies}
        self.n = 3 * len(nodes)
        self.joints = {}
        seen = set()
        pins = set()
        points = []
        self.stops = {}
        for j in c["joints"]:
            k = name(unique(j["id"], seen))
            a, b, t = j["a"], j["b"], j["kind"]
            check(a != b and {a, b} <= set(nodes) | {"ground"}, "invalid body pair")
            check(t in ("pin", "slide", "fixed", "gear"), "unknown joint kind")
            if t == "gear":
                fields(j, "id kind a b ratio")
                check(
                    scalar(j["ratio"]) != 0 and "ground" not in (a, b),
                    "use a signed gear ratio between rotating bodies",
                )
            else:
                stop = {"pin": "limits_deg", "slide": "limits_mm", "fixed": ""}[t]
                fields(
                    j,
                    "id kind a b point_mm" + (" direction" if t == "slide" else ""),
                    stop,
                )
                if stop in j:
                    lo, hi = vector(j[stop])
                    check(lo < hi, "reversed joint stops")
                    self.stops[k] = (lo, hi)
                point = vector(j["point_mm"])
                points.append(point)
                for body in (a, b):
                    if body != "ground":
                        nodes[body].append(point)
                if t == "pin" and "ground" in (a, b):
                    pins.add(a if b == "ground" else b)
                if t == "slide":
                    direction(j["direction"])
            self.joints[k] = j
        for j in self.joints.values():
            if j["kind"] == "gear":
                check({j["a"], j["b"]} <= pins, "gear relation requires fixed center pins")
        self.origins = {k: np.mean(p, axis=0) if p else np.zeros(2) for k, p in nodes.items()}
        self.drive = c["drive"]
        self.key = self.drive["joint"]
        check(
            self.key in self.joints and self.joints[self.key]["kind"] in ("pin", "slide"),
            "drive a pin or slide",
        )
        self.rotary = self.joints[self.key]["kind"] == "pin"
        travel = "travel_deg" if self.rotary else "travel_mm"
        fields(self.drive, "joint duration_s steps " + travel)
        self.duration = scalar(self.drive["duration_s"], 0)
        self.steps = count(self.drive["steps"], 1, 2000)
        self.travel = scalar(self.drive[travel])
        check(self.travel != 0, "nonzero travel required")
        self.probe = c["probe"]
        fields(self.probe, "body point_mm direction force_N")
        check(self.probe["body"] in nodes, "probe must be on a moving body")
        self.axis = direction(self.probe["direction"])
        self.tip = vector(self.probe["point_mm"])
        self.force = nn(self.probe["force_N"])
        # Normalize translations relative to a representative dimension, independent of world origin.
        coords = points + [self.tip]
        self.scale = max(
            1.0,
            float(np.max(np.ptp(coords, axis=0))),
            0 if self.rotary else abs(self.travel),
        )
        self.amount = math.radians(self.travel) if self.rotary else self.travel / self.scale
        self.minimum = scalar(c.get("min_condition_ratio", 1e-8), 0, 1)

    def equations(self, q, target):
        unit = np.eye(self.n)
        maps = {"ground": (np.zeros(2), np.zeros(2), 0, np.zeros((3, self.n)))}
        for i, k in enumerate(self.bodies):
            m = 3 * i
            maps[k] = (self.origins[k], q[m : m + 2], q[m + 2], unit[m : m + 3])

        def point(k, p):
            o, d, t, D = maps[k]
            v = rotate((p - o) / self.scale, t)
            return d + v - (p - o) / self.scale, D[:2] + np.outer(normal(v), D[2])

        f = []
        J = []
        positions = {}

        def append(x, dx):
            f.append(x)
            J.append(dx)

        for key, j in self.joints.items():
            a, b, t = j["a"], j["b"], j["kind"]
            ta, tb = maps[a][2], maps[b][2]
            A, B = maps[a][3][2], maps[b][3][2]
            if t == "gear":
                append(tb - j["ratio"] * ta, B - j["ratio"] * A)
                continue
            p = np.array(j["point_mm"])
            x, U = point(a, p)
            y, V = point(b, p)
            v, D = y - x, V - U
            if t == "slide":
                e = rotate(direction(j["direction"]), ta)
                h = normal(e)
                append(h @ v, h @ D - (e @ v) * A)
                positions[key] = (e @ v, e @ D + (h @ v) * A)
            else:
                f.extend(v)
                J.extend(D)
                if t == "pin":
                    positions[key] = (tb - ta, B - A)
            if t != "pin":
                append(tb - ta, B - A)
        z, dz = positions[self.key]
        append(z - target, dz)
        tip, T = point(self.probe["body"], self.tip)
        return np.array(f), np.array(J), positions, tip * self.scale, T * self.scale

    def solve(self):
        q = np.zeros(self.n)
        A = self.equations(q, 0)[1][:-1]
        rank = int(np.linalg.matrix_rank(A, tol=1e-10))
        dof = self.n - rank
        redundant = len(A) - rank
        frames = []
        poses = []
        stops = []
        failed = []
        if dof != 1:
            failed.append(f"expected one degree of freedom, found {dof}")
        if redundant:
            failed.append(f"{redundant} redundant or singular constraint rows")
        sign = None
        previous = q.copy()
        tangent = np.zeros_like(q)
        step = self.amount / self.steps
        for idx in range(self.steps + 1):
            if failed:
                break
            if idx:
                q = previous + step * tangent
            target = self.amount * idx / self.steps
            for iteration in range(24):
                f, J, positions, delta, T = self.equations(q, target)
                singular = np.linalg.svd(J, compute_uv=False)
                ratio = float(singular[-1] / singular[0])
                if ratio < self.minimum:
                    failed.append(f"singular or ill-conditioned drive at frame {idx}")
                    break
                residual = float(np.max(np.abs(f)))
                if residual <= 1e-11:
                    break
                q = q - np.linalg.solve(J, f)
            else:
                failed.append(f"closure did not converge at frame {idx}")
            if failed:
                break
            orientation = np.linalg.slogdet(J)[0]
            if sign is not None and sign != orientation:
                failed.append(f"possible branch change at frame {idx}")
                break
            sign = orientation
            if abs(q - previous).max() > 0.35:
                failed.append(f"large pose increment at frame {idx}, refine drive steps")
                break
            previous = q.copy()
            rhs = np.zeros(self.n)
            rhs[-1] = 1
            tangent = np.linalg.solve(J, rhs)
            gain = float(self.axis @ T @ tangent)
            speed = gain * self.amount / self.duration
            row = dict(
                frame=idx,
                time_s=self.duration * idx / self.steps,
                condition_ratio=ratio,
                scaled_residual=residual,
                x_mm=float(self.tip[0] + delta[0]),
                y_mm=float(self.tip[1] + delta[1]),
                displacement_mm=float(self.axis @ delta),
                velocity_mm_s=speed,
            )
            if self.rotary:
                row.update(
                    drive_deg=math.degrees(target),
                    lever_mm=gain,
                    effort_Nm=abs(gain) * self.force / 1000,
                )
            else:
                row.update(
                    drive_mm=target * self.scale,
                    velocity_ratio=gain / self.scale,
                    effort_N=abs(gain) * self.force / self.scale,
                )
            frames.append(row)
            pose = {}
            for i, k in enumerate(self.bodies):
                x, y, t = q[3 * i : 3 * i + 3]
                pose[k] = [
                    float(x * self.scale),
                    float(y * self.scale),
                    0,
                    math.degrees(t),
                ]
            poses.append(pose)
            for key, (value, _) in positions.items():
                pin = self.joints[key]["kind"] == "pin"
                v = math.degrees(value) if pin else float(value * self.scale)
                bound = self.stops.get(key)
                margin = min(v - bound[0], bound[1] - v) if bound is not None else None
                ok = margin is None or margin >= -1e-9
                stops.append(
                    dict(
                        frame=idx,
                        joint=key,
                        unit="deg" if pin else "mm",
                        value=v,
                        margin=None if margin is None else float(margin),
                        passed=bool(ok),
                    )
                )
                if not ok:
                    failed.append(f"{key} stop exceeded at frame {idx}")
        result = dict(
            dof=dof,
            length_scale_mm=self.scale,
            constraint_rank=rank,
            redundant_count=redundant,
            frames=frames,
            poses=poses,
            origins_mm={k: v.tolist() for k, v in self.origins.items()},
            positions=stops,
            status="REVIEW_REQUIRED" if failed else "SOLVED_AT_STATIONS",
            verification_failures=len(failed),
            failed=failed,
            scope="Ideal rigid planar joints, installed pose at zero input. Sampled motion and quasi-static projected load only. No elastic, frictional or inertial forces. Check continuity, stops and true extrema independently.",
        )
        if not failed:
            u = [h["displacement_mm"] for h in frames]
            effort = "effort_Nm" if self.rotary else "effort_N"
            result.update(
                stroke_mm=max(u) - min(u),
                min_displacement_mm=min(u),
                max_displacement_mm=max(u),
                max_speed_mm_s=max(abs(h["velocity_mm_s"]) for h in frames),
                minimum_condition_ratio=min(h["condition_ratio"] for h in frames),
                **{"peak_" + effort: max(h[effort] for h in frames)},
            )
        return result


def tables(result):
    return {
        key: result[field]
        for key, field in (("motion.csv", "frames"), ("joints.csv", "positions"))
        if result[field]
    }


def solve(c, out, base):
    result = Linkage(c).solve()
    if out is not None:
        for key, records in tables(result).items():
            output(out, key, records)
    return result


if __name__ == "__main__":
    run(solve)
