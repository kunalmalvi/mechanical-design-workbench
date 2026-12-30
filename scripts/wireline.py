"""Find feasible progressive drawing paths through an explicit stock of dies."""

import math
from caseio import run, check, fields, scalar, count
from dfx_common import rows, unique, txt, nn


def solve(c, out, base):
    from solver_records import Evidence

    return compute(c, Evidence(out))


def compute(c, evidence):
    required = "entry_mm exit_mm final_m_s reduction_limit flow_ratio_limit max_pull_N max_drive_kW"
    fields(c, required + " dies basis max_passes")
    txt(c["basis"])
    initial, final, speed, limit, max_ratio, pull, power = [
        scalar(c[k], 0) for k in required.split()
    ]
    check(
        final < initial and limit < 1 and max_ratio < 1,
        "reduce section with explicit positive margins",
    )
    maximum = count(c["max_passes"], 1, 100)
    dies = rows(c["dies"])
    seen = set()
    check(len(dies) <= 300, "split large catalogues")
    for item in dies:
        fields(
            item,
            "id bore_mm mean_flow_MPa exit_flow_MPa half_angle_deg mu redundant_factor efficiency back_MPa",
        )
        unique(item["id"], seen)
        check(
            final <= scalar(item["bore_mm"]) < initial and scalar(item["redundant_factor"]) >= 1,
            "die geometry",
        )
        scalar(item["mean_flow_MPa"], 0)
        scalar(item["exit_flow_MPa"], 0)
        scalar(item["half_angle_deg"], 0, 90)
        nn(item["mu"])
        nn(item["back_MPa"])
        check(scalar(item["efficiency"], 0) <= 1, "invalid efficiency")
    Q = math.pi * final**2 / 4 * speed
    states = {initial: (0, 0.0, [])}
    edges = []
    for die in sorted(dies, key=lambda q: -q["bore_mm"]):
        d = die["bore_mm"]
        A = math.pi * d * d / 4
        v = Q / A
        for start, (n, peak, history) in list(states.items()):
            if start <= d or n >= maximum:
                continue
            strain = 2 * math.log(start / d)
            reduction = 1 - (d / start) ** 2
            stress = (
                die["mean_flow_MPa"]
                * strain
                * die["redundant_factor"]
                * (1 + die["mu"] / math.tan(math.radians(die["half_angle_deg"])))
                + die["back_MPa"]
            )
            P = stress * A
            kw = P * v / (1000 * die["efficiency"])
            ratio = stress / die["exit_flow_MPa"]
            bad = [
                k
                for k, ok in dict(
                    reduction=reduction <= limit,
                    flow=ratio <= max_ratio,
                    pull=P <= pull,
                    power=kw <= power,
                ).items()
                if not ok
            ]
            step = dict(
                die=die["id"],
                entry_mm=start,
                exit_mm=d,
                exit_m_s=v,
                area_reduction=reduction,
                pull_N=P,
                stress_MPa=stress,
                flow_ratio=ratio,
                gross_drive_kW=kw,
                rejected=" ".join(bad),
            )
            edges.append(step)
            score = (n + 1, max(peak, kw))
            if not bad and (d not in states or score < states[d][:2]):
                states[d] = (*score, history + [step])
    evidence.records("transitions.csv", edges)
    if final not in states:
        return dict(verification_failures=1, status="NO_FEASIBLE_PATH", transitions=len(edges))
    n, peak, path = states[final]
    evidence.records("schedule.csv", path)
    return dict(
        pass_count=n,
        peak_gross_drive_kW=peak,
        volume_rate_mm3_s=1000 * Q,
        schedule=path,
        verification_failures=0,
        status="SCREENED",
        scope="Fewest dies then least peak gross power. Each destination die assumes fixed material state independent of route. Re-evaluate actual hardening, interstand tension, cooling, capstan traction and individual drives.",
    )


if __name__ == "__main__":
    run(solve)
