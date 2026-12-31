"""Transient machine dynamics with coupled masses, damping, stiffness and cubic springs."""

import numpy as np
from scipy.linalg import eigh, cho_factor, cho_solve
from scipy.integrate import solve_ivp, DOP853, Radau, RK45
from scipy.optimize import brentq
import math
from caseio import run, fields, scalar, count, check


def integrate(rhs, state, end, n, max_step, rtol=1e-8, method="DOP853"):
    """For custom models supply a trusted Python derivative function, in consistent units."""
    t = np.linspace(0, end, n)
    sol = solve_ivp(
        rhs,
        (0, end),
        state,
        t_eval=t,
        max_step=max_step,
        method=method,
        rtol=rtol,
        atol=rtol * 1e-4,
    )
    check(sol.success and len(sol.t) == n and np.isfinite(sol.y).all(), sol.message)
    return t, sol.y.T


def solve(c, out, base):
    from solver_records import Evidence

    return compute(c, Evidence(out))


def compute(c, evidence):
    """Integrate M x'' + C x' + K x + k3 x^3 = F(t). SI translational coordinates."""
    fields(
        c,
        "M_kg C_Ns_m K_N_m x0_m v0_m_s forces_s_N samples",
        "cubic_N_m3 max_step_s rtol method peak_control frequency_response",
    )
    n = count(len(c["x0_m"]), 1, 100)

    def arr(data, shape):
        raw = np.asarray(data, dtype=object)
        check(
            raw.shape == shape and all(type(v) in (int, float) for v in raw.flat),
            "expected numeric matrix or vector",
        )
        a = np.array(data, dtype=float)
        check(a.shape == shape and np.isfinite(a).all(), "bad matrix or vector")
        return a

    M, C, K = [arr(c[k], (n, n)) for k in ("M_kg", "C_Ns_m", "K_N_m")]
    for a in (M, C, K):
        check(
            np.allclose(a, a.T, atol=1e-12, rtol=1e-12) and np.linalg.eigvalsh(a).min() >= -1e-12,
            "matrices must be symmetric positive semidefinite",
        )
    chol = cho_factor(M)
    k3 = arr(c.get("cubic_N_m3", [0] * n), (n,))
    check(np.all(k3 >= 0), "nonnegative cubic stiffness required")
    X = arr(c["x0_m"], (n,))
    V = arr(c["v0_m_s"], (n,))
    f = arr(c["forces_s_N"], (len(c["forces_s_N"]), n + 1))
    check(
        len(f) >= 2 and f[0, 0] == 0 and np.all(np.diff(f[:, 0]) > 0),
        "use increasing force times starting at zero",
    )
    omega = np.sqrt(np.maximum(eigh(K, M, eigvals_only=True), 0))
    end = f[-1, 0]
    N = count(c["samples"], 3, 500000)
    check(n * N <= 5000000, "too many output values")
    # CSV sampling is independent of the integration mesh.
    step = min(end / 16, 2 * np.pi / (32 * max(omega[-1], 1e-16)))
    if "max_step_s" in c:
        step = min(step, scalar(c["max_step_s"], 0))
    method = c.get("method", "DOP853")
    methods = dict(DOP853=DOP853, Radau=Radau, RK45=RK45)
    check(method in methods, "unsupported method")
    rtol = scalar(c.get("rtol", 1.0e-8), 1e-13, 1e-3)
    control = c.get("peak_control", {})
    fields(control, "", "max_refinements relative_tol")
    refinements = count(control.get("max_refinements", 2), 1, 4)
    target = scalar(control.get("relative_tol", 1e-5), 0, 0.1)
    check(
        end / step <= 500000 and len(f) < 100000,
        "shorten interval or use a specialized stiff model",
    )
    t = np.linspace(0, end, N)
    keys = ("max_abs_x_m", "max_abs_v_m_s", "max_abs_a_m_s2")
    analytical = None
    if n == 1 and not (C.any() or k3.any() or f[:, 1:].any()):
        analytical = dict(
            method="free_linear_sdof", **dict(zip(keys, free_peaks(X[0], V[0], omega[0], end)))
        )
    # A bound for the largest instantaneous tangent frequency at the probes.
    inv_mass = 1 / np.linalg.eigvalsh(M)[0]

    def level(dt, tol):
        y = np.empty((N, 2 * n + 2))
        state = np.r_[X, V, 0.0, 0.0]
        peaks = np.zeros(3 * n)
        times = np.zeros(3 * n)
        sampled = peaks.copy()
        steps = index = 0
        phase = 0.0

        def update(ts, values):
            indices = np.argmax(abs(values), axis=1)
            candidate = abs(values[np.arange(3 * n), indices])
            mask = candidate > peaks
            peaks[mask] = candidate[mask]
            times[mask] = ts[indices[mask]]

        for first, last in zip(f, f[1:]):
            start, stop = first[0], last[0]
            slope = (last[1:] - first[1:]) / (stop - start)

            def force(time):
                return first[1:] + slope * (time - start)

            def rhs(time, z):
                x, v = z[:n], z[n : 2 * n]
                p = force(time)
                a = cho_solve(chol, p - C @ v - K @ x - k3 * x**3)
                return np.concatenate((v, a, [p @ v, v @ C @ v]))

            def signals(ts, z):
                x, v = z[:n], z[n : 2 * n]
                p = first[1:, None] + slope[:, None] * (ts - start)
                a = cho_solve(chol, p - C @ v - K @ x - k3[:, None] * x**3)
                j = cho_solve(chol, slope[:, None] - C @ a - K @ v - 3 * k3[:, None] * x**2 * v)
                return np.vstack((x, v, a, j))

            solver = methods[method](
                rhs,
                start,
                state,
                stop,
                max_step=min(dt, (stop - start) / 4),
                rtol=tol,
                atol=tol * 1.0e-6,
            )
            while solver.status == "running":
                message = solver.step()
                check(solver.status != "failed", message)
                steps += 1
                check(
                    steps <= 1000000 and n * steps <= 10000000,
                    "integration budget exceeded, shorten the interval",
                )
                dense = solver.dense_output()
                ts = np.linspace(solver.t_old, solver.t, 5)
                data = signals(ts, dense(ts))
                check(np.isfinite(data).all(), "invalid transient response")
                update(ts, data[: 3 * n])
                if k3.any():
                    tangent = omega[-1] ** 2 + inv_mass * np.max(3 * k3[:, None] * data[:n] ** 2)
                    phase = max(phase, solver.step_size * math.sqrt(tangent))
                # x, v and acceleration turn where v, acceleration and jerk vanish.
                d = data[n:]
                left, right = d[:, :-1], d[:, 1:]
                crossings = (np.signbit(left) != np.signbit(right)) & (left != 0) & (right != 0)
                for i, j in zip(*np.nonzero(crossings)):

                    def signal(s):
                        return signals(np.array([s]), dense(np.array([s])))[:, 0]

                    # Recheck the scalar bracket. BLAS may round vector probes differently near zero.
                    a, b = signal(ts[j])[i + n], signal(ts[j + 1])[i + n]
                    if np.signbit(a) == np.signbit(b):
                        continue
                    root = brentq(
                        lambda s: signal(s)[i + n],
                        ts[j],
                        ts[j + 1],
                        xtol=max(solver.step_size * 1e-12, np.finfo(float).tiny),
                        rtol=1e-14,
                        maxiter=240,
                    )
                    value = abs(signal(root)[i])
                    if value > peaks[i]:
                        peaks[i] = value
                        times[i] = root
                end_index = t.searchsorted(solver.t, side="right")
                if end_index > index:
                    s = t[index:end_index]
                    z = dense(s)
                    y[index:end_index] = z.T
                    values = signals(s, z)[: 3 * n]
                    sampled = np.maximum(sampled, abs(values).max(axis=1))
                    update(s, values)
                    index = end_index
            state = solver.y
        check(index == N and np.isfinite(y).all(), "incomplete transient response")
        return peaks, times, sampled, y, steps, phase

    trace = []
    previous = None
    resolved = False
    for i in range(refinements + 1):
        peaks, times, sampled, y, steps, phase = level(step, rtol)
        if previous is not None:
            drift = abs(peaks - previous)
            error = np.maximum(4 * drift, max(8 * rtol, 128 * np.finfo(float).eps) * peaks)
            if analytical:
                error = np.maximum(error, abs(peaks - np.array([analytical[k] for k in keys])))
            resolved = bool(np.all(error <= target * peaks) and phase <= np.pi / 12)
        trace.append(
            dict(
                level=i + 1,
                steps=steps,
                max_step_s=float(step),
                rtol=rtol,
                max_nonlinear_phase_rad=float(phase),
                within=resolved if i else None,
            )
        )
        trace[-1].update(
            {
                f"{key}.{axis}": float(peaks[g * n + axis])
                for g, key in enumerate(keys)
                for axis in range(n)
            }
        )
        if resolved or i == refinements or end / step > 500000:
            break
        previous = peaks
        step /= 2
        rtol = max(rtol / 8, 5e-14)
    check(len(trace) >= 2, "insufficient time step budget")
    result = {}
    rows = []
    errors = {}
    for group, key in enumerate(keys):
        sl = slice(group * n, (group + 1) * n)
        result[key] = peaks[sl].tolist()
        result["sampled_" + key] = sampled[sl].tolist()
        for axis in range(n):
            idx = group * n + axis
            path = f"{key}.{axis}"
            errors[path] = float(error[idx])
            rows.append(
                dict(
                    metric=path,
                    peak=float(peaks[idx]),
                    time_s=float(times[idx]),
                    sampled=float(sampled[idx]),
                    previous=float(previous[idx]),
                    change=float(drift[idx]),
                    numerical_allowance=errors[path],
                    analytical=analytical[key] if analytical else None,
                )
            )
    x, v = y[:, :n], y[:, n : 2 * n]
    energy = 0.5 * np.sum((v @ M) * v + (x @ K) * x, axis=1) + 0.25 * (x**4) @ k3
    err = energy - energy[0] - y[:, -2] + y[:, -1]
    labels = ["time_s"] + [
        f"{k}{j + 1}_{u}" for k, u in (("x", "m"), ("v", "m_s")) for j in range(n)
    ]
    header = ",".join(labels + ["work_J", "dissipation_J", "energy_J", "balance_error_J"])
    evidence.numeric("response.csv", header, np.c_[t, y, energy, err])
    evidence.records("integration.csv", trace)
    evidence.records("peaks.csv", rows)
    failed = [] if resolved else ["transient peak refinement"]
    if "frequency_response" in c:
        from harmonic import sweep

        check(not k3.any(), "frequency response requires linear stiffness")
        result.update(
            sweep(c["frequency_response"], M, C, K, omega, evidence, errors, failed, target)
        )
    return dict(
        **result,
        linear_natural_Hz=(omega / (2 * np.pi)).tolist(),
        max_abs_energy_balance_J=float(np.abs(err).max()),
        max_step_s=trace[-1]["max_step_s"],
        method=method,
        linear_samples_per_fastest_cycle=None
        if omega[-1] == 0
        else float(2 * np.pi * (N - 1) / (end * omega[-1])),
        numerical_allowances=errors,
        analytical=analytical,
        levels=len(trace),
        failed=failed,
        verification_failures=len(failed),
        status="NUMERICALLY_UNRESOLVED" if failed else "CONVERGED",
        interpretation="Refined transient extrema and sampled energy residual. Numerical allowances estimate discretization sensitivity. They do not bound model or input errors.",
    )


def free_peaks(x, v, w, end):
    """Finite window, undamped, free motion. Include the first stationary point if reached."""
    if w == 0:
        return [float(max(abs(x), abs(x + v * end))), float(abs(v)), 0.0]

    def extreme(a, b):
        if math.atan2(b, a) % math.pi <= w * end:
            return math.hypot(a, b)
        return float(max(abs(a), abs(a * math.cos(w * end) + b * math.sin(w * end))))

    displacement = extreme(x, v / w)
    return [displacement, extreme(v, -w * x), float(w * w * displacement)]


if __name__ == "__main__":
    run(solve)
