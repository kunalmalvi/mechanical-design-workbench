"""In-phase linear harmonic response. Resolve modal neighborhoods independently of the plot grid."""

import math
import numpy as np
from scipy.optimize import minimize_scalar
from caseio import fields, scalar, count, check


def sweep(spec, M, C, K, omega, evidence, errors, failed, target):
    fields(spec, "low_Hz high_Hz force_N", "points")
    low, high = scalar(spec["low_Hz"]), scalar(spec["high_Hz"], 0)
    check(0 <= low < high, "reversed or negative frequency range")
    n = len(M)
    count(len(spec["force_N"]), n, n)
    force = np.array([scalar(v) for v in spec["force_N"]], dtype=float)
    check(force.any(), "empty harmonic excitation")
    points = count(spec.get("points", 65), 5, 2049)
    tau = 2 * math.pi
    seeds = {low, high}
    seeds.update(float(w / tau) for w in omega if low <= w / tau <= high)
    # Damped poles locate thin peaks even for non-proportional damping.
    poles = np.linalg.eigvals(
        np.block([[np.zeros_like(K), np.eye(n)], [-np.linalg.solve(M, K), -np.linalg.solve(M, C)]])
    )
    for p in poles:
        if p.imag >= 0:
            center = p.imag / tau
            width = abs(p.real) / tau
            for q in (-4, -1, -0.25, 0, 0.25, 1, 4):
                f = float(center + q * width)
                if low <= f <= high:
                    seeds.add(f)
    if n == 1:
        w2 = K[0, 0] / M[0, 0] - 0.5 * (C[0, 0] / M[0, 0]) ** 2
        if w2 > 0 and low <= math.sqrt(w2) / tau <= high:
            seeds.add(math.sqrt(w2) / tau)
    cache = {}
    diagnostics = {}
    flags = set()

    def response(f):
        f = float(f)
        if f in cache:
            return cache[f]
        check(len(cache) < 50000, "split a large harmonic sweep into bands")
        w = tau * f
        dynamic = K - w * w * M + 1j * w * C
        scale = np.linalg.norm(K) + w * w * np.linalg.norm(M) + w * np.linalg.norm(C)
        sv = np.linalg.svd(dynamic, compute_uv=False)
        if sv[-1] <= 128 * np.finfo(float).eps * scale:
            flags.add("singular harmonic response")
            diagnostics[f] = (None, None)
            cache[f] = np.zeros(n)
        else:
            x = np.linalg.solve(dynamic, force)
            residual = float(np.linalg.norm(dynamic @ x - force) / np.linalg.norm(force))
            condition = float(scale / sv[-1])
            if residual > 1e-8 or condition * np.finfo(float).eps > target:
                flags.add("ill-conditioned harmonic response")
            cache[f] = np.abs(x)
            diagnostics[f] = (residual, condition)
        return cache[f]

    def refine(size):
        grid = sorted(seeds.union(map(float, np.linspace(low, high, size))))
        values = np.array([response(f) for f in grid])
        for axis in range(n):
            y = values[:, axis]
            for i in (
                np.flatnonzero(
                    (y[1:-1] >= y[:-2])
                    & (y[1:-1] >= y[2:])
                    & ((y[1:-1] > y[:-2]) | (y[1:-1] > y[2:]))
                )
                + 1
            ):
                left, right = grid[i - 1], grid[i + 1]
                opt = minimize_scalar(
                    lambda t: -response(left + t * (right - left))[axis],
                    bounds=(0.0, 1.0),
                    method="bounded",
                    options=dict(xatol=1e-12),
                )
                if not opt.success:
                    flags.add("harmonic refinement failed")
        freqs = np.array(list(cache))
        responses = np.array(list(cache.values()))
        return responses.max(axis=0), freqs[responses.argmax(axis=0)]

    coarse, coarse_frequencies = refine(points)
    coarse_cache = cache
    cache = {}
    fine, frequencies = refine(2 * points - 1)
    all_points = coarse_cache | cache
    allowance = np.maximum(
        4 * abs(fine - coarse),
        fine
        * max(128 * np.finfo(float).eps * max((c or 0) for _, c in diagnostics.values()), 1e-10),
    )
    if np.any(allowance > target * fine):
        flags.add("harmonic peak refinement")
    # Keep the largest actually observed response across both optimization histories.
    frequencies = np.where(coarse > fine, coarse_frequencies, frequencies)
    fine = np.maximum(coarse, fine)
    failed.extend(sorted(flags))
    evidence.records(
        "frequency.csv",
        [
            dict(
                frequency_Hz=f,
                relative_residual=diagnostics[f][0],
                condition_scale=diagnostics[f][1],
                singular=diagnostics[f][0] is None,
                **{
                    f"x{i + 1}_m": float(v) if diagnostics[f][0] is not None else None
                    for i, v in enumerate(all_points[f])
                },
            )
            for f in sorted(all_points)
        ],
    )
    for i, v in enumerate(allowance):
        errors[f"peak_harmonic_m.{i}"] = float(v)
    if "singular harmonic response" in flags:
        return dict(
            harmonic_evaluations=len(all_points), peak_harmonic_m=None, peak_frequency_Hz=None
        )
    return dict(
        harmonic_evaluations=len(all_points),
        peak_harmonic_m=fine.tolist(),
        peak_frequency_Hz=frequencies.tolist(),
    )
