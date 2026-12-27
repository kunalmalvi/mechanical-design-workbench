"""Audit raw binary STL triangle records without changing coordinates, repairing or reorienting faces."""

import struct
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from caseio import check, fields, run, scalar, sha


def components(n, src, dst):
    graph = coo_matrix((np.ones(len(src), dtype=np.int8), (src, dst)), shape=(n, n))
    return int(connected_components(graph, directed=False, return_labels=False))


def inspect(path):
    with path.open("rb") as f:
        header = f.read(84)
        check(len(header) == 84, "missing binary STL header")
        n = struct.unpack_from("<I", header, 80)[0]
        check(
            n >= 4 and path.stat().st_size == 84 + 50 * n,
            "binary STL size or triangle count is wrong",
        )
        a = np.fromfile(
            f, dtype=[("normal", "<f4", 3), ("v", "<f4", (3, 3)), ("attr", "<u2")], count=n
        )
    xyz = a["v"].astype(float)
    check(
        len(xyz) == n and np.isfinite(xyz).all() and np.isfinite(a["normal"]).all(),
        "bad STL record",
    )
    vertices, ids = np.unique(xyz.reshape(-1, 3), axis=0, return_inverse=True)
    ids = ids.reshape(-1, 3)
    cross = np.cross(xyz[:, 1] - xyz[:, 0], xyz[:, 2] - xyz[:, 0])
    areas = np.linalg.norm(cross, axis=1) / 2
    check(np.all(areas > 0), "collapsed triangle")
    check(len(np.unique(np.sort(ids, axis=1), axis=0)) == n, "duplicate triangle")
    start = ids.ravel()
    finish = np.roll(ids, -1, axis=1).ravel()
    lo = np.minimum(start, finish)
    hi = np.maximum(start, finish)
    order = np.lexsort((hi, lo))
    check(len(order) % 2 == 0, "open mesh")
    p, q = order[::2], order[1::2]
    check(
        np.all(start[p] == finish[q]) and np.all(start[q] == finish[p]),
        "open or inconsistently wound mesh",
    )
    check(np.all((lo[p][1:] != lo[p][:-1]) | (hi[p][1:] != hi[p][:-1])), "non-manifold edge")
    # At a manifold vertex all incident corners form one fan via shared sides.
    nxt = np.roll(np.arange(n * 3).reshape(-1, 3), -1, axis=1).ravel()
    fans = components(3 * n, np.r_[p, q], np.r_[nxt[q], nxt[p]])
    check(fans == len(vertices), "non-manifold vertex")
    shells = components(n, p // 3, q // 3)
    check(
        shells == 1,
        "require one connected shell, separate nested or disconnected shells for review",
    )
    origin = vertices.mean(axis=0)
    vol = np.einsum("ij,ij->i", xyz[:, 0] - origin, cross) / 6
    total = float(vol.sum())
    check(total > 0, "reversed winding or non-positive enclosed volume")
    center = origin + (vol @ (xyz.mean(1) - origin)) * 0.75 / total
    wrong = np.einsum("ij,ij->i", a["normal"], cross) < 0
    check(not wrong.any(), "stored normals oppose triangle winding")
    return dict(
        triangles=n,
        vertices=len(vertices),
        shells=shells,
        signed_volume_mm3=total,
        centroid_mm=center.tolist(),
        area_mm2=float(areas.sum()),
        sha256=sha(path),
        bounds_mm=[vertices.min(0).tolist(), vertices.max(0).tolist()],
    )


def solve(c, out, base):
    """Audit raw binary STL data with explicit unit assumption, optional build envelope and STEP limits."""
    fields(c, "file unit", "build_mm step bounds_tol_mm volume_rel_tol")
    check(c["unit"] == "mm", "STL has no inherent units, confirm millimetres")
    src = base / c["file"]
    check(src.suffix.lower() == ".stl", "STL expected")
    r = inspect(src)
    issues = []
    if "build_mm" in c:
        size = [scalar(v, 0) for v in c["build_mm"]]
        check(len(size) == 3, "XYZ envelope required")
        extent = np.ptp(r["bounds_mm"], axis=0)
        r["build_spare_mm"] = (size - extent).tolist()
        if min(r["build_spare_mm"]) < 0:
            issues.append("build_envelope")
    limits = {"step", "bounds_tol_mm", "volume_rel_tol"}
    if limits.intersection(c):
        check(limits <= c.keys(), "supply STEP and both comparison limits together")
        from cad import inspect_step, metrics

        solids = inspect_step(base / c["step"])
        check(len(solids) == 1, "one STEP solid required")
        ref = metrics(solids[0])
        r["bounds_error_mm"] = float(np.max(abs(np.array(ref["bounds_mm"]) - r["bounds_mm"])))
        r["volume_rel_error"] = abs(r["signed_volume_mm3"] / ref["volume_mm3"] - 1)
        if r["bounds_error_mm"] > scalar(c["bounds_tol_mm"], 0):
            issues.append("bounds")
        if r["volume_rel_error"] > scalar(c["volume_rel_tol"], 0, 1):
            issues.append("volume")
    return dict(
        r,
        violations=issues,
        verification_failures=len(issues),
        status="REVIEW_REQUIRED" if issues else "CHECKED",
        scope="Topology and signed volume of one binary shell. No self-intersection test, shape equivalence, print support, material, shrinkage or process validation.",
    )


if __name__ == "__main__":
    run(solve)
