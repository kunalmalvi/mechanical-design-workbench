"""Balanced crossed ANOVA gauge R&R or Phase II subgroup mean and range monitoring."""

import csv, math
import numpy as np
from caseio import check, scalar, fields, run
from dfx_common import txt, output


def solve(c, out, base):
    """Read measurements_csv with named measurement unit and sampling basis."""
    fields(
        c,
        "model measurements_csv unit basis",
        "tolerance baseline_mean baseline_sigma range_limits",
    )
    txt(c["basis"])
    unit = txt(c["unit"])
    with (base / c["measurements_csv"]).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        names = reader.fieldnames
        data = list(reader)
    check(
        data and all(None not in r and None not in r.values() for r in data),
        "empty or malformed data",
    )
    if c["model"] == "grr":
        fields(c, "model measurements_csv unit basis tolerance")
        check(names == ["part", "operator", "trial", "value"], "expected part,operator,trial,value")
        x = {}
        for r in data:
            key = tuple(txt(r[n]) for n in names[:3])
            check(key not in x, "duplicate repeat")
            x[key] = scalar(float(r["value"]))
        a, b, t = [sorted({k[i] for k in x}) for i in range(3)]
        n, m, r = map(len, (a, b, t))
        check(min(n, m, r) >= 2 and len(x) == n * m * r, "require complete balanced crossed design")
        y = np.array([[[x[i, j, k] for k in t] for j in b] for i in a])
        cell = y.mean(axis=2)
        avg = y.mean()
        ms_p = m * r * np.var(cell.mean(axis=1), ddof=1)
        ms_o = n * r * np.var(cell.mean(axis=0), ddof=1)
        ms_e = np.square(y - cell[:, :, None]).sum() / (n * m * (r - 1))
        ms_i = (
            r
            * np.square(cell - cell.mean(0)[None, :] - cell.mean(1)[:, None] + avg).sum()
            / ((n - 1) * (m - 1))
        )
        raw = dict(
            part=(ms_p - ms_i) / (m * r),
            operator=(ms_o - ms_i) / (n * r),
            interaction=(ms_i - ms_e) / r,
            repeatability=ms_e,
        )
        sd = {k: math.sqrt(max(v, 0)) for k, v in raw.items()}
        grr = math.sqrt(sum(sd[k] ** 2 for k in ("operator", "interaction", "repeatability")))
        total = math.hypot(grr, sd["part"])
        check(total > 0, "no measurable variation")
        output(
            out,
            "components.csv",
            [dict(component=k, raw_variance=float(v), estimated_sd=sd[k]) for k, v in raw.items()],
        )
        return dict(
            unit=unit,
            parts=n,
            operators=m,
            repeats=r,
            grr_sd=grr,
            study_percent=100 * grr / total,
            tolerance_percent=600 * grr / scalar(c["tolerance"], 0),
            truncated_components=[k for k, v in raw.items() if v < 0],
            ndc=max(1, int(1.41 * sd["part"] / grr)) if grr else None,
            scope="Random effects, interaction retained, negative components clipped to zero. Assess resolution, bias, stability and uncertainty independently.",
        )
    fields(c, "model measurements_csv unit basis baseline_mean baseline_sigma", "range_limits")
    check(c["model"] == "spc" and names == ["group", "value"], "expected spc and group,value")
    groups = {}
    last = None
    for row in data:
        k = txt(row["group"])
        check(k == last or k not in groups, "noncontiguous subgroup")
        groups.setdefault(k, []).append(scalar(float(row["value"])))
        last = k
    center = scalar(c["baseline_mean"])
    sigma = scalar(c["baseline_sigma"], 0)
    limits = c.get("range_limits")
    if limits is not None:
        lo, hi = map(scalar, limits)
        check(
            0 <= lo < hi and len({len(x) for x in groups.values()}) == 1,
            "check range limits and sizes",
        )
    points = []
    for k, x in groups.items():
        check(len(x) >= 2, "need repeated observations")
        delta = 3 * sigma / math.sqrt(len(x))
        mean = math.fsum(x) / len(x)
        span = max(x) - min(x)
        points.append(
            dict(
                group=k,
                n=len(x),
                mean=mean,
                lcl=center - delta,
                ucl=center + delta,
                span=span,
                mean_signal=abs(mean - center) > delta,
                range_signal=not lo <= span <= hi if limits else None,
            )
        )
    output(out, "control_chart.csv", points)
    return dict(
        unit=unit,
        groups=len(points),
        signal_count=sum(bool(p["mean_signal"] or p["range_signal"]) for p in points),
        range_assessed=limits is not None,
        scope="Phase II, supplied in-control individual sigma, three-sigma subgroup means. No automatic process acceptance.",
    )


if __name__ == "__main__":
    run(solve)
