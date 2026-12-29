"""Generate an approved neighborhood about a fixed baseline and trace proposed changes."""

from fractions import Fraction
from caseio import fields, scalar, check
from dfx_common import txt


def numerical(x):
    return Fraction(str(scalar(x)))


def axes(c):
    original = c["parameters"]
    if "redesign" not in c:
        return original
    spec = c["redesign"]
    fields(spec, "basis adjustable")
    txt(spec["basis"])
    adjust = spec["adjustable"]
    check(
        isinstance(adjust, dict) and adjust and adjust.keys() <= original.keys(),
        "declare adjustable baseline dimensions",
    )
    check(
        all(len(values) == 2 for values in original.values())
        and all(len(o["allow"]) == 1 for o in c.get("choices", [])),
        "redesign needs exactly one starting value for every variable and component",
    )
    first = c["objectives"][0]
    check(
        first["expr"] == "editPenalty" and first["unit"] == "1" and first["sense"] == "min",
        "minimize editPenalty first, then list tie breakers",
    )
    expanded = dict(original)
    for key, item in adjust.items():
        fields(item, "min max step weight unit")
        u, x = original[key]
        check(u == item["unit"], "use baseline unit for " + key)
        lo, hi, step, b = [numerical(t) for t in (item["min"], item["max"], item["step"], x)]
        check(
            lo <= b <= hi and lo < hi and step > 0 and scalar(item["weight"], 0) > 0,
            "invalid adjustment domain for " + key,
        )
        n, m = int((b - lo) // step), int((hi - b) // step)
        check(1 <= n + m < 5000, "need 1 to 4999 permitted changes per axis")
        vals = [b] + [
            b + j * step for i in range(1, max(n, m) + 1) for j in (-i, i) if -n <= j <= m
        ]
        check(
            all(numerical(float(v)) == v for v in vals),
            "grid not representable as distinct decimal inputs",
        )
        expanded[key] = [u, *map(float, vals)]
    return expanded


def penalty(c, params):
    score = Fraction(0)
    for k, a in c["redesign"]["adjustable"].items():
        count = abs(numerical(params[k]) - numerical(c["parameters"][k][1])) / numerical(a["step"])
        check(count.denominator == 1, "off-grid redesign")
        score += count * numerical(a["weight"])
    return scalar(float(score))


def proposal(c, history):
    if "redesign" not in c:
        return []
    answer = []
    for row in history:
        data = {k: row["parameter_" + k] for k in c["redesign"]["adjustable"]}
        for k, v in data.items():
            u, b = c["parameters"][k]
            answer.append(
                dict(
                    candidate=row["id"],
                    parameter=k,
                    unit=u,
                    baseline=b,
                    value=v,
                    change=float(numerical(v) - numerical(b)),
                    total_penalty=penalty(c, data),
                    status=row["status"],
                    reason=row["reasons"],
                )
            )
    return answer
