"""Implicit gyroid solid, binary STL topology and integral of independent horizontal sections."""

import math, struct
import numpy as np
from skimage.measure import marching_cubes
from caseio import run, check, fields, scalar, count
from dfx_common import output
from stlcheck import inspect


def solve(c, out, base):
    fields(c, "cell_mm cells level samples_per_cell layers max_volume_error_ratio")
    a = scalar(c["cell_mm"], 0)
    cells = count(c["cells"], 1, 8)
    level = scalar(c["level"], -0.5, 0.5)
    n = count(c["samples_per_cell"], 12, 96) * cells
    check(n <= 140, "split large studies into smaller domains")
    layers = count(c["layers"], 8, 500)
    L = a * cells
    dx = L / n
    s = (np.arange(n + 2) - 0.5) * dx
    v = math.tau * s / a
    x, y, z = np.meshgrid(v, v, v, indexing="ij", sparse=True)
    phi = np.sin(x) * np.cos(y) + np.sin(y) * np.cos(z) + np.sin(z) * np.cos(x) - level
    inward = np.minimum(s, L - s) * math.tau / a
    for wall in (inward[:, None, None], inward[None, :, None], inward[None, None, :]):
        np.minimum(phi, wall, out=phi)
    xyz, indices, _, _ = marching_cubes(phi, level=0.0, spacing=(dx,) * 3, allow_degenerate=False)
    xyz = (xyz - dx / 2).astype("<f4")
    tris = xyz[indices].astype(float)
    normal = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    if np.einsum("ij,ij", tris[:, 0], normal) < 0:
        tris = tris[:, ::-1]
        normal = -normal
    norms = np.linalg.norm(normal, axis=1)
    check(np.min(norms) > 0, "degenerate isosurface")
    records = np.zeros(
        len(tris), dtype=[("normal", "<f4", 3), ("vertices", "<f4", (3, 3)), ("attribute", "<u2")]
    )
    records["normal"] = normal / norms[:, None]
    records["vertices"] = tris
    file = out / "gyroid.stl"
    with file.open("wb") as fp:
        fp.write(struct.pack("<80sI", b"Gyroid in mm", len(tris)))
        records.tofile(fp)
    mesh = inspect(file)
    # Orient triangle cuts by upward/downward edge crossings. Signed polygon areas
    # cancel internal loops. Use a half-open interval at a vertex.
    A = tris.reshape(-1, 3)
    B = tris[:, [1, 2, 0]].reshape(-1, 3)
    slices = []
    dz = L / layers
    check(len(tris) * layers <= 35000000, "reduce layer count or resolution")
    for j in range(layers):
        h = (j + 0.5) * dz
        asc = (A[:, 2] <= h) & (B[:, 2] > h)
        desc = (B[:, 2] <= h) & (A[:, 2] > h)

        def intersect(mask):
            start = A[mask]
            delta = B[mask] - start
            return start[:, :2] + delta[:, :2] * ((h - start[:, 2]) / delta[:, 2])[:, None]

        check(
            np.array_equal(asc.reshape(-1, 3).any(1), desc.reshape(-1, 3).any(1)),
            "section mismatch",
        )
        u = intersect(asc)
        w = intersect(desc)
        area = abs(np.sum(u[:, 0] * w[:, 1] - u[:, 1] * w[:, 0])) / 2
        slices.append(
            dict(height_mm=h, area_mm2=area, perimeter_mm=np.linalg.norm(u - w, axis=1).sum())
        )
    output(out, "layers.csv", slices)
    integrated = sum(r["area_mm2"] * dz for r in slices)
    error = abs(integrated / mesh["signed_volume_mm3"] - 1)
    return dict(
        mesh,
        solid_fraction=mesh["signed_volume_mm3"] / L**3,
        section_volume_mm3=integrated,
        relative_error=error,
        verification_failures=int(error > scalar(c["max_volume_error_ratio"], 0, 1)),
        scope="Finite sampled gyroid. Sections cross-check this tessellation only. Independently refine the grid and check print process, powder escape and wall thickness. No printer commands.",
    )


if __name__ == "__main__":
    run(solve)
