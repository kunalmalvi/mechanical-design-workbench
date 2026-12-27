"""Sequential real CFD or structural solves with mesh change, analytical references and quantity checks."""

import copy
from caseio import fields, run, count, check, scalar, dump
from dfx_common import output, rows, unique


def solve(c, out, base):
    """Select flow or solid, a complete base case, mesh levels and metrics with absolute and relative tolerances."""
    fields(c, "solver model levels metrics", "refinement")
    kind = c["solver"]
    check(kind in ("flow", "solid"), "use flow or solid")
    if kind == "flow":
        from flow import solve as evaluate
    else:
        from solid import solve as evaluate
    n = count(c["levels"], 3, 8)
    ratio = count(c.get("refinement", 2), 2, 4)
    specs = rows(c["metrics"])
    seen = set()
    trace = []
    previous = {}
    prev_size = 0
    history = {}
    for m in specs:
        fields(m, "name abs_tol rel_tol", "reference reference_abs_tol")
        name = unique(m["name"], seen)
        check(
            name
            in (
                ("bulk_velocity_m_s", "flow_per_depth_m2_s")
                if kind == "flow"
                else (
                    "peak_gauss_vm_MPa",
                    "max_displacement_mm",
                    "work_compliance_Nmm",
                    "mesh_volume_mm3",
                )
            ),
            "unsupported quantity",
        )
        check(scalar(m["abs_tol"]) >= 0 and 0 <= scalar(m["rel_tol"]) < 1, "invalid tolerance")
        if "reference" in m or "reference_abs_tol" in m:
            scalar(m["reference"])
            check(scalar(m["reference_abs_tol"]) >= 0, "reference tolerance required")
        history[name] = []
    for i in range(n):
        d = copy.deepcopy(c["model"])
        if kind == "flow":
            d["nx"] *= ratio**i
            d["ny"] *= ratio**i
        else:
            check(not d.get("mesh_only"), "actual solution required")
            check(all("surfaces" not in b for b in d["supports"]+d["loads"]),
                  "surface numbers can change on remesh, use a plane or a checked box_mm")
            d["h_mm"] /= ratio**i
        folder = out / f"grid_{i + 1:02d}"
        folder.mkdir()
        dump(folder / "parameters.json", d)
        r = evaluate(d, folder, base)
        dump(folder / "solution.json", r)
        size = int(r["cell_count" if kind == "flow" else "elements"])
        check(not i or size > prev_size, "refinement produced no additional cells")
        prev_size = size
        for m in specs:
            name = m["name"]
            value = float(r[name])
            scalar(value)
            diff = abs(value - previous[name]) if i else None
            allowed = m["abs_tol"] + m["rel_tol"] * abs(value)
            reference = m.get("reference")
            referror = abs(value - reference) if reference is not None else None
            ok = bool(
                i and diff <= allowed and (reference is None or referror <= m["reference_abs_tol"])
            )
            rec = dict(
                level=i + 1,
                cells=size,
                metric=name,
                value=value,
                change=diff,
                limit=allowed,
                reference_error=referror,
                within=ok,
            )
            trace.append(rec)
            history[name].append(rec)
            previous[name] = value
    output(out, "refinement.csv", trace)
    failed = [k for k, h in history.items() if not all(v["within"] for v in h[-2:])]
    return dict(
        status="REVIEW_REQUIRED" if failed else "WITHIN_STATED_LIMITS",
        failed=failed,
        verification_failures=len(failed),
        final=previous,
        levels=n,
        history=history,
        scope="Two successive changes on finer meshes, with optional independent reference. Inspect singularities, mesh quality, domain, model error and the entire history.",
    )


if __name__ == "__main__":
    run(solve)
