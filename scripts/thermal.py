"""Capacity-scaled modal solution of a piecewise constant thermal network."""

import numpy as np
from caseio import run, fields, count, check, scalar


def average_fractions(x):
    """Average weights of initial state and steady forcing over a phase."""
    initial = -np.expm1(-x) / x
    forced = 1 - initial
    # Evaluate 1 - (1 - exp(-x))/x without cancellation on short phases.
    small = x < 1e-3
    u = x[small]
    forced[small] = u * (1 / 2 - u * (1 / 6 - u * (1 / 24 - u / 120)))
    return initial, forced


def compute(c):
    """Return node temperatures, heat balance and a trace without writing files."""
    fields(
        c, "nodes ambient_C capacitance_J_K ambient_W_K links phases", "initial_C points_per_phase"
    )
    names = c["nodes"]
    n = count(len(names), 1, 60)
    check(
        isinstance(names, list)
        and all(isinstance(k, str) and k.isidentifier() for k in names)
        and len(set(names)) == n,
        "unique node names required",
    )

    def vector(a):
        check(isinstance(a, list) and len(a) == n, "one value per node required")
        return np.array([scalar(v) for v in a], float)

    ambient = scalar(c["ambient_C"])
    capacity = vector(c["capacitance_J_K"])
    h = vector(c["ambient_W_K"])
    check(
        ambient >= -273.15 and np.all(capacity > 0) and np.all(h >= 0),
        "invalid ambient, capacity or conductance",
    )
    H = np.diag(h)
    for i, j, k in c["links"]:
        check(i != j, "self link")
        a, b = names.index(i), names.index(j)
        value = scalar(k, 0)
        H[a, a] += value
        H[b, b] += value
        H[a, b] -= value
        H[b, a] -= value
    check(np.linalg.cond(H) < 1e12, "thermal network disconnected from ambient or ill-conditioned")
    root = np.sqrt(capacity)
    rates, modes = np.linalg.eigh(H / root[:, None] / root[None, :])
    check(
        np.all(np.isfinite(rates)) and rates[0] > 0 and rates[-1] / rates[0] < 1e12,
        "unresolved thermal time scales",
    )
    basis = modes / root[:, None]
    m = count(c.get("points_per_phase", 100), 2, 5000)
    check(
        0 < len(c["phases"]) <= 1000 and m * n * len(c["phases"]) <= 3000000,
        "empty or oversized cycle",
    )
    heat = np.zeros(n)
    forced_end = np.zeros(n)
    duration = 0.0
    steps = []
    for p in c["phases"]:
        fields(p, "duration_s heat_W")
        dt = scalar(p["duration_s"], 0)
        q = vector(p["heat_W"])
        x = rates * dt
        check(np.isfinite(x).all() and x.min() > 0, "unresolved phase duration")
        steady = (basis.T @ q) / rates
        forced_end = np.exp(-x) * forced_end - np.expm1(-x) * steady
        steps.append((dt, steady))
        duration += dt
        heat += q * dt

    periodic = "initial_C" not in c
    if periodic:
        z = forced_end / (-np.expm1(-rates * duration))
    else:
        z = modes.T @ (root * (vector(c["initial_C"]) - ambient))
    start = z.copy()
    data = np.empty((len(steps) * m + 1, n + 1))
    data[0, 0] = 0
    data[0, 1:] = basis @ start + ambient
    upper = data[0, 1:].copy()
    integral = np.zeros(n)
    change = np.zeros(n)
    elapsed = 0.0
    positive = np.maximum(basis, 0)
    negative = np.minimum(basis, 0)
    for i, (dt, steady) in enumerate(steps):
        times = np.linspace(0, dt, m + 1)
        x = times[:, None] * rates
        amplitudes = np.exp(-x) * z - np.expm1(-x) * steady
        block = data[i * m : (i + 1) * m + 1]
        block[1:, 0] = elapsed + times[1:]
        block[1:, 1:] = amplitudes[1:] @ basis.T + ambient
        # Each modal contribution is monotonic over a phase. Sum its larger
        # endpoint per interval, allowing different modes to peak at different ends.
        dz = np.diff(amplitudes, axis=0)
        rise = np.maximum(dz, 0) @ positive.T + np.minimum(dz, 0) @ negative.T
        upper = np.maximum(upper, (block[:-1, 1:] + rise).max(axis=0))
        w0, w1 = average_fractions(x[-1])
        integral += dt * (w0 * z + w1 * steady)
        change += -np.expm1(-x[-1]) * (steady - z)
        z = amplitudes[-1]
        elapsed += dt
    check(
        np.isfinite(data).all() and np.all(np.diff(data[:, 0]) > 0),
        "unresolved time or temperature",
    )
    check(data[:, 1:].min() >= -273.15, "temperature below absolute zero")
    if periodic:
        check(np.allclose(basis @ (z - start), 0, atol=1e-7), "periodic closure failed")
    integrated = basis @ integral
    storage = root * (modes @ change)
    residual = heat - H @ integrated - storage
    scale = np.maximum(1, abs(heat) + abs(H) @ abs(integrated) + abs(storage))
    check(np.all(abs(residual) <= 1e-8 * scale), "node energy balance failed")
    sampled = data[:, 1:].max(axis=0)
    upper = np.maximum(upper, sampled)
    result = dict(
        nodes=names,
        cycle_s=duration,
        periodic=periodic,
        mean_power_W=heat.sum() / duration,
        equilibrium_at_mean_load_C=np.linalg.solve(H, heat / duration) + ambient,
        initial_C=data[0, 1:],
        final_C=data[-1, 1:],
        sampled_peak_C=sampled,
        peak_upper_bound_C=upper,
        peak_gap_K=upper - sampled,
        cycle_storage_change_J=storage.sum(),
        heat_to_ambient_J=h @ integrated,
        node_energy_balance_J=residual,
        max_abs_energy_balance_J=abs(residual).max(),
        scope="Linear lumped nodes. Modal bounds cover time between samples within this model. Check spatial hot spots, losses and input uncertainty independently.",
    )
    return result, "time_s," + ",".join(k + "_C" for k in names), data


def solve(c, out, base):
    result, header, data = compute(c)
    np.savetxt(out / "temperatures.csv", data, delimiter=",", comments="", header=header)
    return result


if __name__ == "__main__":
    run(solve)
