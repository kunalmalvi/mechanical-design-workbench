"""Offline PLC-in-the-loop simulation of one spring-return, metered electrohydraulic axis."""

from pathlib import Path
import math, os, shutil, subprocess, threading
from scipy.integrate import solve_ivp
from caseio import check, count, scalar, fields, run, sha
from dfx_common import output
from plc import execute
from plc_sequence import render, validate


def solve(c, out, base):
    """Run the actual generated ST host at a fixed scan interval. Integrate mechanics between calls."""
    fields(
        c,
        "scan_ms scans timeout_ms area_m2 stroke_m mass_kg dead_m3 bulk_Pa supply_Pa conductance_m3_s_sqrtPa spring_N_m drag_Ns_m coil_V resistance_ohm inductance_H sensor_band_m stop_N_m stop_Ns_m",
        "injections expected_alarm substeps",
    )
    ms = count(c["scan_ms"], 1, 500)
    dt = ms / 1000
    total = count(c["scans"], 4, 20000)
    substeps = count(c.get("substeps", 4), 1, 100)
    A, L, m, V, B, P, K, k, d, U, R, H, b, ks, ds = [
        scalar(c[x], 0)
        for x in "area_m2 stroke_m mass_kg dead_m3 bulk_Pa supply_Pa conductance_m3_s_sqrtPa spring_N_m drag_Ns_m coil_V resistance_ohm inductance_H sensor_band_m stop_N_m stop_Ns_m".split()
    ]
    check(2 * b < L, "overlapping feedback bands")
    config = dict(
        scan_ms=ms,
        steps=[
            dict(
                name="Advance", feedback="Extended", outputs=["Supply"], timeout_ms=c["timeout_ms"]
            ),
            dict(name="Return", feedback="Home", outputs=["Vent"], timeout_ms=c["timeout_ms"]),
        ],
        exclusive_outputs=[["Supply", "Vent"]],
    )
    inputs, outputs = validate(config)
    render(config, inputs, outputs, out)
    inject = c.get("injections", {})
    fields(inject, "", "drop_permit stop device_fault stuck_extended blocked_supply")
    for value in inject.values():
        count(value, 0, total - 1)

    def on(key, i):
        return i >= inject.get(key, total)

    expected = count(c.get("expected_alarm", 0), 0, 32767)
    cc = shutil.which("gcc") or shutil.which("clang")
    iec = shutil.which("iec2c")
    lib = Path(os.environ.get("MATIEC_LIB", "")).resolve()
    check(
        cc and iec and (lib / "C/iec_std_lib.h").exists(),
        "MatIEC, MATIEC_LIB and host compiler required",
    )
    history = []
    done = False
    peak = 0.0
    y = [0.0, 0.0, 0.0, 0.0]

    def host(exe, log):
        nonlocal done, peak, y
        with subprocess.Popen(
            [exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True
        ) as proc:
            watchdog = threading.Timer(180, proc.kill)
            watchdog.start()
            try:
                for i in range(total):
                    x, v, p, amp = y
                    signals = dict(
                        PermitOK=not on("drop_permit", i),
                        StartReq=i == 1,
                        StopReq=on("stop", i),
                        ResetReq=False,
                        DeviceFault=on("device_fault", i),
                        In_Extended=on("stuck_extended", i) or x >= L - b,
                        In_Home=x <= b,
                    )
                    iv = [int(signals[name]) for name in inputs]
                    print(int(i == 0), *iv, file=proc.stdin, flush=True)
                    vals = [int(z) for z in proc.stdout.readline().split()]
                    status = dict(zip(outputs, vals, strict=True))
                    supply = status["Cmd_Supply"]
                    vent = status["Cmd_Vent"]
                    check(not supply * vent, "opposing commands")
                    if status["DoneStatus"]:
                        done = True
                    history.append(
                        dict(
                            scenario="Cylinder",
                            scan=i,
                            time_s=i * dt,
                            position_m=x,
                            speed_m_s=v,
                            pressure_Pa=p,
                            current_A=amp,
                            **dict(zip(inputs, iv)),
                            **status,
                        )
                    )
                    if i + 1 == total:
                        break

                    def rhs(t, state):
                        x, v, p, amp = state
                        spool = max(-1.0, min(1.0, amp * R / U))
                        chamber = V + A * x
                        check(chamber > 0, "nonpositive chamber volume")
                        qin = (
                            K
                            * max(spool, 0.0)
                            * math.sqrt(max(P - p, 0.0))
                            * (not on("blocked_supply", i))
                        )
                        qout = K * max(-spool, 0.0) * math.sqrt(max(p, 0.0))
                        dp = B * (qin - qout - A * v) / chamber
                        # Ideal tank makeup at zero gauge pressure.
                        if p <= 0 and dp < 0:
                            dp = 0.0
                        stop = (
                            ks * max(-x, 0.0)
                            - ks * max(x - L, 0.0)
                            - ds * (min(0.0, v) if x < 0 else max(0.0, v) if x > L else 0.0)
                        )
                        return [
                            v,
                            (A * max(0.0, p) - d * v - k * x + stop) / m,
                            dp,
                            (U * (supply - vent) - R * amp) / H,
                        ]

                    sol = solve_ivp(
                        rhs,
                        [0, dt],
                        y,
                        method="LSODA",
                        rtol=1e-6,
                        atol=[1e-10, 1e-8, 1.0, 1e-7],
                        max_step=dt / substeps,
                    )
                    check(
                        sol.success and sol.y[2].min() >= -50.0,
                        "integration or pressure floor failure",
                    )
                    peak = max(peak, float(sol.y[2].max()))
                    y = sol.y[:, -1].tolist()
                    y[2] = max(0.0, y[2])
                proc.stdin.close()
                check(proc.wait(timeout=10) == 0, "PLC host failed")
            finally:
                watchdog.cancel()
                if proc.poll() is None:
                    proc.kill()

    execute(out.resolve(), inputs, outputs, cc, iec, lib, interactive=host)
    output(out, "hmi.csv", history)
    output(
        out,
        "trace.csv",
        [{k: r[k] for k in ["scenario", "scan"] + inputs + outputs} for r in history],
    )
    alarm = history[-1]["AlarmCode"]
    stopped = "stop" in inject and not any(
        r["Cmd_Supply"] or r["Cmd_Vent"] for r in history[inject["stop"] :]
    )
    passed = alarm == expected and (expected != 0 or (stopped if "stop" in inject else done))
    return dict(
        scans=total,
        cycle_observed=done,
        alarm=alarm,
        verification_failures=int(not passed),
        peak_pressure_Pa=peak,
        peak_sampled_position_m=max(r["position_m"] for r in history),
        final_position_m=y[0],
        iec2c_sha256=sha(iec),
        compiler_sha256=sha(cc),
        scope="Compiled host logic, ideal signed spool coil, chamber compressibility, single mass, spring, penalty end stops and tank makeup. Verify physical envelopes separately. No physical PLC or HIL.",
    )


if __name__ == "__main__":
    run(solve)
