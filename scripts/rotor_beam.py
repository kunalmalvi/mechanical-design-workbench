"""Euler-Bernoulli shaft on two ideal radial supports. N, mm, seconds, tonnes."""

import math
import numpy as np
from caseio import check, scalar


def bending_speed(spans, supports, masses, E, rho, order):
    """Gauss-distributed shaft mass, explicit disks, exact unit-load flexibility integrals."""
    nodes, weights = np.polynomial.legendre.leggauss(order)
    stations = []
    mass = []
    for a, b, d, dm in spans:
        # dm bounds the mass diameter, d is the bending core.
        stations.extend((a + b + (b - a) * nodes) / 2)
        mass.extend(weights * (b - a) / 2 * math.pi / 4 * dm**2 * rho * 1e-12)
    for z, kg in masses:
        stations.append(z)
        mass.append(kg / 1000)
    z = np.asarray(stations)
    A, B = supports
    alpha = (B - z) / (B - A)
    beta = (z - A) / (B - A)
    # Unit transverse loads at all inertial points. Overhang reactions can be negative.
    grid = np.unique(np.r_[z, A, B, [a for a, b, d, dm in spans], spans[-1][1]])
    x = grid[:, None]
    m = np.maximum(0, x - z) - np.maximum(0, x - A) * alpha - np.maximum(0, x - B) * beta
    m *= np.sqrt(mass)
    d = np.asarray([s[2] for s in spans])[
        np.searchsorted([s[1] for s in spans], grid[:-1], side="right")
    ]
    weight = np.diff(grid) * 64 / (E * math.pi * d**4)
    # Simpson integration is exact on each interval for the product of two linear moments.
    u, v = m[:-1], m[1:]
    gram = (
        u.T @ (weight[:, None] * u)
        + (u + v).T @ (weight[:, None] * (u + v))
        + v.T @ (weight[:, None] * v)
    ) / 6
    gram = (gram + gram.T) / 2
    from scipy.linalg import eigh

    n = len(z)
    lam = scalar(float(eigh(gram, eigvals_only=True, subset_by_index=[n - 1, n - 1])[0]), 0)
    return scalar(60 / math.tau / math.sqrt(lam), 0)


def reactions(forces, A, B):
    sides = []
    for support, other in ((A, B), (B, A)):
        sides.append(
            [math.fsum(f[i] * (f[0] - other) for f in forces) / (other - support) for i in (1, 2)]
        )
    return sides


def peak(coeff):
    """All stationary points of squared radial travel on normalized [0,1]."""
    from numpy.polynomial import polynomial as poly

    magnitude2 = poly.polyadd(*(poly.polymul(v, v) for v in coeff.T))
    roots = poly.polyroots(poly.polyder(magnitude2))
    points = [0.0, 1.0] + [float(z.real) for z in roots if abs(z.imag) < 1e-7 and 0 < z.real < 1]
    return max((math.hypot(*poly.polyval(x, coeff)), x) for x in points)


def response(spans, forces, A, B, E, G, *, stations=None):
    """Integrate curvature twice, then solve for the two rigid-body constants."""
    v = np.zeros(2)
    slope = np.zeros(2)
    twist = 0.0
    values = {0: v.copy()}
    pieces = []
    energy = 0.0
    for a, b, d, _ in spans:
        h = b - a
        loads = [f for f in forces if f[0] <= a]
        V = np.array([math.fsum(f[i] for f in loads) for i in (1, 2)])
        bend = np.array([math.fsum(f[i] * (a - f[0]) for f in loads) for i in (1, 2)])
        torque = -math.fsum(f[3] for f in loads)
        I = math.pi * d**4 / 64
        EI = E * I
        coef = np.array([v, slope * h, bend * h**2 / (2 * EI), V * h**3 / (6 * EI)])
        change = torque * h / (2 * G * I)
        pieces.append((a, b, bend, bend + V * h, torque, twist, twist + change, coef))
        energy += float(h / EI * (bend @ bend + h * (bend @ V) + h * h * (V @ V) / 3))
        v = coef.sum(axis=0)
        slope = slope + (bend * h + V * h**2 / 2) / EI
        twist += change
        values[b] = v
    tilt = (values[B] - values[A]) / (B - A)
    offset = values[A] - A * tilt
    work = math.fsum(float((values[f[0]] - offset - f[0] * tilt) @ f[1:3]) for f in forces)
    check(math.isclose(work, energy, rel_tol=1e-7, abs_tol=1e-7), "shaft virtual work mismatch")
    traces = []
    for a, b, M, N, T, p, q, coef in pieces:
        coef[0] -= offset + a * tilt
        coef[1] -= (b - a) * tilt
        if stations is not None:
            # Endpoint displacements and slopes after imposing both support constraints.
            stations[a] = (coef[0].tolist(), (coef[1] / (b - a)).tolist())
            stations[b] = (
                coef.sum(axis=0).tolist(),
                ((coef[1] + 2 * coef[2] + 3 * coef[3]) / (b - a)).tolist(),
            )
        value, x = peak(coef)
        traces.append(
            dict(
                start_mm=a,
                end_mm=b,
                torque_Nmm=T,
                start_mx_Nmm=-float(M[1]),
                start_my_Nmm=float(M[0]),
                end_mx_Nmm=-float(N[1]),
                end_my_Nmm=float(N[0]),
                twist_start_rad=p,
                twist_end_rad=q,
                peak_mm=value,
                peak_at_mm=a + x * (b - a),
            )
        )
    return traces
