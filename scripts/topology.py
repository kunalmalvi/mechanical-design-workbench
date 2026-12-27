"""SIMP plane-stress cantilever with four-node bilinear elements and physical-density filter."""

import math
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree
from caseio import run, check, count, fields, scalar
from dfx_common import output


def solve(c, out, base):
    """Clamp left, downward force at right mid-node. Use an even number of element rows."""
    fields(
        c, "nx ny pitch_mm thickness_mm E_MPa nu load_N fraction filter_mm iterations change_tol"
    )
    nx = count(c["nx"], 2, 250)
    ny = count(c["ny"], 2, 200)
    check(ny % 2 == 0 and nx * ny <= 12000, "require even rows and at most 12000 elements")
    pitch, t, E, P, radius = [
        scalar(c[k], 0) for k in ("pitch_mm", "thickness_mm", "E_MPa", "load_N", "filter_mm")
    ]
    nu = scalar(c["nu"], -1, 0.5)
    frac = scalar(c["fraction"], 0.01, 1)
    tol = scalar(c["change_tol"], 0, 0.2)
    limit = count(c["iterations"], 2, 500)
    check(1 < radius / pitch <= 8, "use a filter between one and eight pitches")
    C = E / (1 - nu**2) * np.array([[1, nu, 0], [nu, 1, 0], [0, 0, (1 - nu) / 2]])
    ke = np.zeros((8, 8))
    corners = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]])
    for xi in (-1 / math.sqrt(3), 1 / math.sqrt(3)):
        for eta in (-1 / math.sqrt(3), 1 / math.sqrt(3)):
            dx = corners[:, 0] * (1 + corners[:, 1] * eta) / (2 * pitch)
            dy = corners[:, 1] * (1 + corners[:, 0] * xi) / (2 * pitch)
            B = np.zeros((3, 8))
            B[0, 0::2] = dx
            B[1, 1::2] = dy
            B[2, 0::2] = dy
            B[2, 1::2] = dx
            ke += t * pitch**2 / 4 * B.T @ C @ B
    y, x = np.indices((ny, nx)).reshape(2, -1)
    a = (nx + 1) * y + x
    nodes = np.stack([a, a + 1, a + nx + 2, a + nx + 1], axis=1)
    ed = (2 * nodes[:, :, None] + [0, 1]).reshape(-1, 8)
    ii = np.repeat(ed, 8, axis=1).ravel()
    jj = np.tile(ed, (1, 8)).ravel()
    tree = cKDTree(np.c_[x, y] * pitch)
    dist = tree.sparse_distance_matrix(tree, radius, output_type="coo_matrix")
    dist.data = radius - dist.data
    W = dist.tocsr()
    W = W.multiply(1 / np.asarray(W.sum(axis=1))).tocsr()
    nd = 2 * (nx + 1) * (ny + 1)
    free = np.flatnonzero(np.arange(nd) // 2 % (nx + 1) != 0)
    F = np.zeros(nd)
    tip = 2 * ((ny // 2) * (nx + 1) + nx) + 1
    F[tip] = -P
    floor = 1.0e-8
    rho = np.full(nx * ny, frac)
    vol = W.T @ np.ones_like(rho)
    history = []
    change = 1.0
    for iteration in range(limit + 1):
        physical = W @ rho
        stiff = floor + (1 - floor) * physical**3
        K = coo_matrix(
            ((stiff[:, None] * ke.reshape(1, -1)).ravel(), (ii, jj)), shape=(nd, nd)
        ).tocsc()
        u = np.zeros(nd)
        u[free] = spsolve(K[free, :][:, free], F[free])
        energy = np.einsum("ni,ij,nj->n", u[ed], ke, u[ed])
        obj = float(F @ u)
        check(
            obj > 0
            and np.linalg.norm((K @ u - F)[free]) / P < 1e-5
            and math.isclose(obj, float(stiff @ energy), rel_tol=1e-5),
            "equilibrium or compliance failure",
        )
        history.append(
            dict(
                iteration=iteration,
                compliance_Nmm=obj,
                fraction=physical.mean(),
                design_change=change,
            )
        )
        if iteration == limit or change <= tol:
            break
        sensitivity = np.maximum(1e-24, W.T @ (3 * (1 - floor) * physical**2 * energy)) / vol
        lo = 0.0
        hi = float(sensitivity.max()) * 1e6
        for _ in range(90):
            mid = (lo + hi) / 2
            trial = np.clip(
                rho * np.sqrt(sensitivity / mid),
                np.maximum(0.001, rho - 0.15),
                np.minimum(1, rho + 0.15),
            )
            if vol @ trial > frac * len(trial):
                lo = mid
            else:
                hi = mid
        change = float(abs(trial - rho).max())
        rho = trial
    output(out, "history.csv", history)
    np.savetxt(out / "density.csv", physical.reshape(ny, nx)[::-1], delimiter=",")
    with (out / "density.svg").open("w") as f:
        print(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {nx} {ny}" shape-rendering="crispEdges">',
            file=f,
        )
        for i, j, r in zip(x, y, physical):
            print(
                f'<rect x="{i}" y="{ny - j - 1}" width="1" height="1" fill="#113d53" opacity="{r:.5f}"/>',
                file=f,
            )
        print("</svg>", file=f)
    return dict(
        compliance_Nmm=obj,
        initial_compliance_Nmm=history[0]["compliance_Nmm"],
        fraction=float(physical.mean()),
        iterations=iteration,
        design_change=change,
        verification_failures=int(change > tol or abs(physical.mean() - frac) > 1e-6),
        scope="Fixed grid density relaxation, cubic stiffness penalty. Reconstruct geometry and verify stress, buckling, mesh, connectivity and manufacturability before use.",
    )


if __name__ == "__main__":
    run(solve)
