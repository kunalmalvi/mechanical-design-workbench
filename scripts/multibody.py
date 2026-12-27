"""Two planar uniform rigid links with gravity, compliant elbow and viscous damping."""

import numpy as np
from caseio import run, fields, count, scalar
from dynamics import integrate
from dfx_common import nn


def solve(c, out, base):
    """Absolute angles measured from downward vertical. Base fixed. Consistent SI units."""
    fields(
        c,
        "lengths_m masses_kg initial_rad initial_rad_s joint_Nm_rad damping_Nms_rad duration_s samples gravity_m_s2",
    )
    l, r = map(lambda x: scalar(x, 0), c["lengths_m"])
    m, n = map(lambda x: scalar(x, 0), c["masses_kg"])
    a, b = map(scalar, c["initial_rad"])
    v, w = map(scalar, c["initial_rad_s"])
    k = nn(c["joint_Nm_rad"])
    d = nn(c["damping_Nms_rad"])
    g = nn(c["gravity_m_s2"])
    A = (m / 3 + n) * l * l
    B = n * r * r / 3
    C = n * l * r / 2
    D = (m / 2 + n) * g * l
    E = n * g * r / 2

    def rhs(t, y):
        q, s, u, z, lost = y
        diff = q - s
        cross = C * np.cos(diff)
        spring = k * diff + d * (u - z)
        p = -D * np.sin(q) - spring - C * np.sin(diff) * z * z
        h = -E * np.sin(s) + spring + C * np.sin(diff) * u * u
        det = A * B - cross * cross
        return u, z, (B * p - cross * h) / det, (A * h - cross * p) / det, d * (u - z) ** 2

    N = count(c["samples"], 3, 100000)
    duration = scalar(c["duration_s"], 0)
    t, state = integrate(rhs, [a, b, v, w, 0], duration, N, duration / (N - 1))
    q, s, u, z, lost = state.T
    energy = (
        0.5 * (A * u * u + B * z * z)
        + C * np.cos(q - s) * u * z
        + D * (1 - np.cos(q))
        + E * (1 - np.cos(s))
        + 0.5 * k * (q - s) ** 2
    )
    error = float(np.max(abs(energy + lost - energy[0])))
    x = l * np.sin(q) + r * np.sin(s)
    y = -l * np.cos(q) - r * np.cos(s)
    np.savetxt(
        out / "trajectory.csv",
        np.c_[t, q, s, u, z, x, y, energy, lost],
        delimiter=",",
        comments="",
        header="s,base_rad,link_rad,base_rad_s,link_rad_s,tip_x_m,tip_y_m,mechanical_J,dissipated_J",
    )
    return dict(
        energy_closure_J=error,
        initial_J=float(energy[0]),
        dissipated_J=float(lost[-1]),
        verification_failures=int(error > 1.0e-6 * max(abs(energy[0]), 1.0e-6)),
        scope="Two uniform planar bars. Joint compliance only. No distributed link flexure, impacts or drives.",
    )


if __name__ == "__main__":
    run(solve)
