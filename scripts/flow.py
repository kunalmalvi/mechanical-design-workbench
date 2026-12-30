"""Steady 2-D incompressible Navier-Stokes on a periodic staggered finite-volume grid."""

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve, MatrixRankWarning
from scipy.ndimage import label
import warnings
from zipfile import ZipFile
from caseio import run, fields, scalar, count, check, dump, load
from solver_records import Evidence


def solve(c, out, base):
    return evaluate(c, out, replay=False)


def verify(c, out, record):
    from runcheck import exact

    check(exact(evaluate(c, out, replay=True), record), "flow result differs from saved field")


def read_field(out, shape):
    """Bound archive expansion and validate every grid before using its values."""
    path = out / "flow.npz"
    names = {"x_m", "y_m", "u_left_m_s", "v_bottom_m_s", "p_Pa", "fluid", "div_s_inv"}
    with ZipFile(path) as archive:
        entries = archive.infolist()
        check(
            len(entries) == len(names)
            and set(archive.namelist()) == {k + ".npy" for k in names}
            and all(e.file_size <= 8 * np.prod(shape) + 1024 for e in entries),
            "invalid flow archive",
        )
    with np.load(path, allow_pickle=False) as archive:
        arrays = {key: archive[key] for key in names}
    for key, value in arrays.items():
        check(
            value.shape == shape
            and value.dtype == (bool if key == "fluid" else np.float64)
            and np.isfinite(value).all(),
            "invalid grid in " + key,
        )
    return arrays


def evaluate(c, out, *, replay):
    """Solve a pressure-driven planar channel, optionally with rectangular blockages. SI units."""
    fields(
        c, "length_m height_m rho_kg_m3 mu_Pa_s drop_Pa nx ny", "blocks_m relaxation tol iterations"
    )
    L, H, rho, mu, dp = [
        scalar(c[k], 0) for k in "length_m height_m rho_kg_m3 mu_Pa_s drop_Pa".split()
    ]
    nx = count(c["nx"], 4, 500)
    ny = count(c["ny"], 4, 500)
    check(nx * ny <= 16000, "over 16,000 cells, use a larger solver")
    dx = L / nx
    dy = H / ny
    alpha = scalar(c.get("relaxation", 0.75), 0, 1.0000001)
    tol = scalar(c.get("tol", 1.0e-8), 0, 1.0e-3)
    limit = count(c.get("iterations", 80), 1, 1000)
    fluid = np.ones((ny, nx), bool)
    for block in c.get("blocks_m", []):
        r = np.array([scalar(z) for z in block]) / [dx, dy, dx, dy]
        a, b, d, e = np.rint(r).astype(int)
        check(
            np.max(np.abs(r - [a, b, d, e])) < 1e-6 and 0 < a < d < nx and 0 <= b < e <= ny,
            "block must align to cell edges and stay away from periodic seam",
        )
        fluid[b:e, a:d] = False
    check(label(fluid)[1] == 1 and fluid.any(0).all(), "need connected fluid path")
    # u(j,i) is the left face, v(j,i) the bottom. p is a periodic correction.
    uopen = fluid & np.roll(fluid, 1, axis=1)
    vopen = fluid & np.roll(fluid, 1, axis=0)
    vopen[0] = False
    lookup = np.full((3, ny, nx), -1, int)
    active = np.stack([uopen, vopen, fluid])
    active[2, 0, 0] = False  # eliminate one continuity equation and set pressure datum
    n = int(active.sum())
    lookup[active] = np.arange(n)

    def at(k, j, i):
        return int(lookup[k, j, i % nx]) if 0 <= j < ny else -1

    rows = []
    cols = []
    vals = []
    rhs = np.zeros(n)

    def add(row, col, v):
        if col >= 0:
            rows.append(row)
            cols.append(col)
            vals.append(v)

    adv = []
    for row, (k, j, i) in enumerate(np.argwhere(active).tolist()):
        if k == 2:
            for m, (a, b, h) in enumerate(((0, 1, dx), (1, 0, dy))):
                add(row, at(m, j + a, i + b), 1 / h)
                add(row, at(m, j, i), -1 / h)
            continue
        rhs[row] = dp / L if k == 0 else 0
        add(row, at(2, j, i), 1 / (dx, dy)[k])
        add(row, at(2, j - k, i - (1 - k)), -1 / (dx, dy)[k])
        for m, (a, b, h) in enumerate(((0, 1, dx), (1, 0, dy))):
            for s in [-1, 1]:
                near = at(k, j + s * a, i + s * b)
                # Zero normal component on blocked face, tangential ghost at half spacing.
                add(row, row, mu / h**2 * (2 if near < 0 and k != m else 1))
                add(row, near, -mu / h**2)
                if m == k:
                    q1, q2 = row, near
                else:
                    J = j + (s > 0) * a
                    I = i + (s > 0) * b
                    q1, q2 = at(m, J, I), at(m, J - k, I - (1 - k))
                    if near < 0:
                        continue
                adv.append((row, near, q1, q2, 0.5 * s * rho / h))
    K = coo_matrix((vals, (rows, cols)), shape=(n, n)).tocsc()
    ar, nb, l, r = np.array(adv, dtype=int)[:, :4].T
    mult = np.array(adv)[:, 4]

    def system(w):
        padded = np.r_[w, 0.0]
        flux = mult * (padded[l] + padded[r])
        donor = np.where(flux >= 0, ar, nb)
        ok = donor >= 0
        return K + coo_matrix((flux[ok], (ar[ok], donor[ok])), shape=K.shape).tocsc()

    X, Y = np.meshgrid((np.arange(nx) + 0.5) * dx, (np.arange(ny) + 0.5) * dy)
    vel = lookup[:2][active[:2]]
    if replay:
        saved = read_field(out, fluid.shape)
        history = load(out / "iterations.json")
        it = count(len(history), 1, limit)
        for i, pair in enumerate(history, 1):
            check(
                isinstance(pair, list) and len(pair) == 2 and count(pair[0], 1, limit) == i,
                "invalid flow iteration index",
            )
            res = scalar(pair[1])
            check(res >= 0 and (res < tol) == (i == it), "invalid flow stopping history")
        # Undo the mean pressure gradient to recover the periodic pressure
        # correction and reconstruct the staggered unknown vector.
        w = np.stack([saved["u_left_m_s"], saved["v_bottom_m_s"], saved["p_Pa"] + dp * X / L])[
            active
        ]
        actual = np.linalg.norm((system(w) @ w - rhs)[vel]) / np.linalg.norm(rhs)
        check(
            actual < tol and abs(actual - res) <= 1e-11 + 1e-6 * res,
            "flow field fails discrete momentum balance",
        )
    else:
        w = np.zeros(n)
        history = []
        with warnings.catch_warnings():
            warnings.simplefilter("error", MatrixRankWarning)
            M = system(w)
            for it in range(1, limit + 1):
                new = spsolve(M, rhs)
                check(np.isfinite(new).all(), "singular flow system")
                w = new if it == 1 else alpha * new + (1 - alpha) * w
                M = system(w)
                res = np.linalg.norm((M @ w - rhs)[vel]) / np.linalg.norm(rhs)
                history.append([it, float(res)])
                if res < tol:
                    break
        dump(out / "iterations.json", history)
        check(res < tol, "steady momentum did not converge; inspect iterations.json")
    u, v, p = np.r_[w, 0.0][lookup]
    uR = np.roll(u, -1, axis=1)
    vT = np.roll(v, -1, axis=0)
    div = (uR - u) / dx + (vT - v) / dy
    Q = u.sum(axis=0) * dy
    U = Q.mean() / H
    check(U > 0, "nonpositive flow")
    error = np.ptp(Q) / abs(Q.mean())
    local = np.max(np.abs(div)) * H / U
    check(max(error, local) < 1e-6, "continuity failure")
    P = p - dp * X / L
    arrays = dict(x_m=X, y_m=Y, u_left_m_s=u, v_bottom_m_s=v, p_Pa=P, fluid=fluid, div_s_inv=div)
    if replay:
        for key, array in arrays.items():
            check(np.array_equal(saved[key], array), "inconsistent flow field " + key)
    else:
        np.savez_compressed(out / "flow.npz", **arrays)
    cells = np.column_stack([z[fluid] for z in (X, Y, 0.5 * (u + uR), 0.5 * (v + vT), P, div)])
    Evidence(out, replay=replay).numeric(
        "cells.csv", "x_m,y_m,u_m_s,v_m_s,p_gauge_Pa,div_s_inv", cells
    )
    result = dict(
        model="2D steady laminar Newtonian, periodic x, no slip, first-order upwind",
        flow_per_depth_m2_s=Q.mean(),
        bulk_velocity_m_s=U,
        re_based_on_H=rho * U * H / mu,
        iterations=it,
        momentum_relative_L2=res,
        flux_spread_ratio=error,
        max_div_H_over_U=local,
        cell_count=int(fluid.sum()),
        check="Confirm laminar steady assumptions, periodicity, aspect ratio and grid independence.",
    )
    if fluid.all():
        ref = dp * H**2 / (12 * mu * L)
        result.update(poiseuille_m_s=ref, relative_error=abs(U / ref - 1))
    return result


if __name__ == "__main__":
    run(solve)
