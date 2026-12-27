"""Independent raster of a flat end mill sweeping level feeds or vertical plunges."""

import numpy as np
import math
from caseio import run, fields, check, count, scalar
from toolpath import solve as audit, box


def solve(c, out, base):
    fields(c, "operation grid_mm")
    op = c["operation"]
    check("facing" in op, "stock verification requires a planar facing operation")
    info = audit(op, out, base)
    low, high = map(np.asarray, box(op["facing"]["stock_mm"]))
    pitch = scalar(c["grid_mm"], 0)
    nx, ny = [count(math.ceil(s / pitch), 1, 5000) for s in (high - low)[:2]]
    check(nx * ny <= 2000000, "limit raster size")
    dx, dy = (high - low)[:2] / [nx, ny]
    x = low[0] + dx * (0.5 + np.arange(nx))
    y = low[1] + dy * (0.5 + np.arange(ny))
    top = np.full((ny, nx), high[2], float)
    r = op["radius_mm"]
    start = np.array(op["start_mm"], float)
    import csv

    with (out / "motion.csv").open(encoding="utf-8-sig") as f:
        for m in csv.DictReader(f):
            end = np.array([float(m[k + "_mm"]) for k in "xyz"])
            if m["mode"] == "1":
                delta = end[:2] - start[:2]
                length2 = delta @ delta
                check(length2 == 0 or start[2] == end[2], "non-level feed")
                x0, y0 = np.minimum(start, end)[:2] - r
                x1, y1 = np.maximum(start, end)[:2] + r
                ix = slice(*np.searchsorted(x, [x0, x1], side="left"))
                iy = slice(np.searchsorted(y, y0), np.searchsorted(y, y1, side="right"))
                ix = slice(ix.start, np.searchsorted(x, x1, side="right"))
                X = x[ix][None, :] - start[0]
                Y = y[iy][:, None] - start[1]
                s = np.clip((X * delta[0] + Y * delta[1]) / length2, 0, 1) if length2 else 0
                mask = (X - delta[0] * s) ** 2 + (Y - delta[1] * s) ** 2 <= r**2
                z = min(start[2], end[2])
                patch = top[iy, ix]
                patch[mask] = np.minimum(patch[mask], z)
            start = end
    target = high[2] - op["facing"]["depth_mm"]
    np.savez_compressed(out / "stock.npz", x_mm=x, y_mm=y, z_mm=top)
    removed = float(np.sum(high[2] - top) * dx * dy)
    planned = float(np.prod((high - low)[:2]) * op["facing"]["depth_mm"])
    error = float(abs(top - target).max())
    return dict(
        removed_mm3=removed,
        planned_mm3=planned,
        max_surface_error_mm=error,
        issues=info["issues"],
        verification_failures=info["verification_failures"] + int(error > 1e-6),
        scope="Cell-center height map for a flat cutter and planar facing only. No shank, runout, rapid stock cutting, undercuts or controller output.",
    )


if __name__ == "__main__":
    run(solve)
