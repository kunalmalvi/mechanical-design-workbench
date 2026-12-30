"""Independent stepped Euler-Bernoulli check. Loads in N, geometry in mm, output in mm and Hz."""

import math
import numpy as np
from scipy.integrate import quad
from scipy.linalg import eigh, solve as linear_solve
from caseio import check


def stepped(span, barrel, width, journal, diameter, E, density, force, divisions):
    """Piecewise constant sections with nodes at both shoulders and load edges."""
    check(0 < width <= barrel < span and divisions >= 1, "invalid beam partitions")
    L = span / 2
    shoulder = (span - barrel) / 2
    edge = L - width / 2
    points = sorted(set([0, shoulder, edge, L, span - edge, span - shoulder, span]))
    nodes = np.r_[
        np.concatenate(
            [np.linspace(a, b, divisions, endpoint=False) for a, b in zip(points, points[1:])]
        ),
        span,
    ]
    nd = 2 * len(nodes)
    K = np.zeros((nd, nd))
    M = np.zeros_like(K)
    f = np.zeros(nd)

    def section(x):
        return diameter if shoulder <= x <= span - shoulder else journal

    for i, (a, b) in enumerate(zip(nodes, nodes[1:])):
        h = b - a
        x = (a + b) / 2
        d = section(x)
        stiffness = E * math.pi * d**4 / 64
        # N, mm, s require mass in tonnes (1 tonne * 1 mm/s² = 1 N).
        linear_mass = density * 1e-12 * math.pi * d * d / 4
        sl = slice(2 * i, 2 * i + 4)
        K[sl, sl] += (
            stiffness
            / h**3
            * np.array(
                [
                    [12, 6 * h, -12, 6 * h],
                    [6 * h, 4 * h * h, -6 * h, 2 * h * h],
                    [-12, -6 * h, 12, -6 * h],
                    [6 * h, 2 * h * h, -6 * h, 4 * h * h],
                ]
            )
        )
        M[sl, sl] += (
            linear_mass
            * h
            / 420
            * np.array(
                [
                    [156, 22 * h, 54, -13 * h],
                    [22 * h, 4 * h * h, 13 * h, -3 * h * h],
                    [54, 13 * h, 156, -22 * h],
                    [-13 * h, -3 * h * h, -22 * h, 4 * h * h],
                ]
            )
        )
        if edge < x < span - edge:
            f[sl] += force / width * h / 12 * np.array([6, h, 6, -h])
    dof = np.delete(np.arange(nd), [0, nd - 2])
    ix = np.ix_(dof, dof)
    displ = np.zeros(nd)
    displ[dof] = linear_solve(K[ix], f[dof], assume_a="pos")
    reactions = (f - K @ displ)[[0, nd - 2]]
    check(np.allclose(reactions, force / 2, rtol=1e-6), "unbalanced support reactions")
    eigen = eigh(K[ix], M[ix], subset_by_index=[0, 0], eigvals_only=True)[0]
    check(eigen > 0, "nonpositive mode")

    # Unit load at midspan. Double the half-span integral of M*m/EI.
    def work(x):
        moment = force * x / 2 - force / (2 * width) * max(0, x - edge) ** 2
        return moment * x / (E * math.pi * section(x) ** 4 / 64)

    ref = quad(work, 0, L, points=sorted({edge, shoulder}))[0]
    mid = displ[2 * np.argmin(abs(nodes - L))]
    check(math.isclose(mid, ref, rel_tol=1e-6, abs_tol=1e-10), "stepped beam compliance mismatch")
    return dict(
        elements=len(nodes) - 1,
        center_mm=float(mid),
        reference_mm=ref,
        reactions_N=reactions.tolist(),
        mode_Hz=math.sqrt(eigen) / (2 * math.pi),
    )


def solve(c, out, base):
    from solver_records import Evidence

    return compute(c, Evidence(out))


def compute(c, evidence):
    """Uniform centered load on a symmetric three-section stepped shaft or beam."""
    from caseio import fields, scalar

    keys = "span_mm center_length_mm load_width_mm end_diameter_mm center_diameter_mm E_MPa density_kg_m3 force_N"
    fields(c, keys)
    args = [scalar(c[k], 0) for k in keys.split()]
    coarse, fine = [stepped(*args, n) for n in (2, 4)]
    delta = abs(coarse["mode_Hz"] / fine["mode_Hz"] - 1)
    evidence.records("refinement.csv", [coarse, fine])
    return dict(
        coarse=coarse,
        fine=fine,
        mode_change_ratio=delta,
        verification_failures=int(delta > 0.005),
        scope="Simply supported span only. Thick-section shear, rotary inertia, overhangs and support compliance excluded. No critical-speed prediction.",
    )


if __name__ == "__main__":
    from caseio import run

    run(solve)
