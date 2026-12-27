"""Timestamped one-axis vibration screening with fixed-speed order and trend analysis."""

import csv, math
import numpy as np
from caseio import fields, scalar, count, check, run
from dfx_common import output, txt


def solve(c, out, base):
    fields(c, "file rpm window_samples rms_limit_m_s2 basis")
    txt(c["basis"])
    speed = scalar(c["rpm"], 0) / 60
    limit = scalar(c["rms_limit_m_s2"], 0)
    n = count(c["window_samples"], 32, 1000000)
    with (base / c["file"]).open(encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        check(
            next(reader, []) == ["time_s", "acceleration_m_s2"], "require time_s,acceleration_m_s2"
        )
        data = np.array([(scalar(float(t)), scalar(float(a))) for t, a in reader])
    check(len(data) >= 3 * n and len(data) % n == 0, "require at least three complete windows")
    dt = np.diff(data[:, 0])
    step = dt.mean()
    fs = 1 / step if step > 0 else 0
    check(
        fs > 6 * speed and n / fs * speed >= 4 and np.allclose(dt, step, rtol=1e-5, atol=0),
        "verify uniform timestamps, at least four turns and Nyquist margin above third order",
    )
    t = np.arange(n) * step
    design = np.column_stack(
        [np.ones(n)]
        + [fun(2 * math.pi * f * speed * t) for f in (1, 2, 3) for fun in (np.cos, np.sin)]
    )
    log = []
    for segment in data.reshape(-1, n, 2):
        y = segment[:, 1]
        u = y - y.mean()
        rms = float(np.sqrt(np.mean(u * u)))
        coeff = np.linalg.lstsq(design, y, rcond=None)[0][1:].reshape(3, 2)
        amps = np.linalg.norm(coeff, axis=1) / math.sqrt(2)
        log.append(
            dict(
                midpoint_s=float(segment[:, 0].mean()),
                rms_m_s2=rms,
                order1_rms_m_s2=float(amps[0]),
                order2_rms_m_s2=float(amps[1]),
                order3_rms_m_s2=float(amps[2]),
                over=rms >= limit,
            )
        )
    slope, intercept = np.polyfit([r["midpoint_s"] for r in log], [r["rms_m_s2"] for r in log], 1)
    output(out, "vibration.csv", log)
    return dict(
        windows=len(log),
        rms_growth_m_s3=float(slope),
        peak_rms_m_s2=max(r["rms_m_s2"] for r in log),
        readings=log,
        verification_failures=sum(x["over"] for x in log),
        scope="Single channel at constant speed. AC RMS, least-squares first three orders and linear trend. No remaining-life prediction or fault diagnosis. Require calibrated data, anti-alias filtering and operating-state baselines.",
    )


if __name__ == "__main__":
    run(solve)
