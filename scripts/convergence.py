"""Sequential real CFD or structural solves with mesh change, analytical references and quantity checks."""

import copy, math
from caseio import fields, run, count, check, scalar, dump, load, sha
from dfx_common import output, rows, unique


def trend(values, ratio=None):
    """Evaluate the last three levels. A nominal tet mesh size is not a measured grid ratio."""
    a, b, c = values[-3:]
    left, right = b - a, c - b
    result = dict(trend="UNRESOLVED", observed_order=None, extrapolated=None, estimated_error=None)
    if left == 0 or right == 0:
        result["trend"] = "FLAT" if left == right else "PLATEAU"
    elif (left < 0) != (right < 0):
        result["trend"] = "OSCILLATORY"
    elif abs(right) >= abs(left):
        result["trend"] = "NONCONTRACTING"
    else:
        result["trend"] = "MONOTONE"
        if ratio:
            factor = abs(left / right)
            if math.isfinite(factor) and factor > 1:
                error = right / (factor - 1)
                result.update(
                    observed_order=math.log(factor) / math.log(ratio),
                    extrapolated=scalar(c + error),
                    estimated_error=abs(error),
                )
    return result


def physics(kind, d, folder, base, r):
    if kind == "flow":
        iterations = load(folder / "iterations.json")
        check(
            len(iterations) == r["iterations"]
            and iterations[-1] == [len(iterations), r["momentum_relative_L2"]],
            "flow iteration record differs",
        )
        check(
            0 <= scalar(r["momentum_relative_L2"]) < d.get("tol", 1e-8)
            and all(0 <= scalar(r[k]) < 1e-6 for k in ("flux_spread_ratio", "max_div_H_over_U")),
            "flow residual or continuity check failed",
        )
        check(
            math.isclose(
                scalar(r["bulk_velocity_m_s"], 0) * d["height_m"],
                r["flow_per_depth_m2_s"],
                rel_tol=1e-12,
            ),
            "velocity and flow disagree",
        )
        if not d.get("blocks_m"):
            reference = d["drop_Pa"] * d["height_m"] ** 2 / (12 * d["mu_Pa_s"] * d["length_m"])
            check(
                r["cell_count"] == d["nx"] * d["ny"]
                and math.isclose(reference, r["poiseuille_m_s"], rel_tol=1e-12)
                and math.isclose(
                    abs(r["bulk_velocity_m_s"] / reference - 1), r["relative_error"], abs_tol=1e-12
                ),
                "analytical channel mismatch",
            )
        return []
    check(sha(base / d["step"]) == r["source_sha256"], "refinement STEP differs")
    check(
        all(
            0 <= scalar(r[k]) < 1e-6
            for k in ("imbalance_ratio", "moment_error_ratio", "free_residual_ratio")
        ),
        "force, moment or residual check failed",
    )
    boundaries = load(folder / "boundaries.json")
    check(
        [b["selection"] for b in boundaries] == d["supports"] + d["loads"],
        "boundary selection changed",
    )
    for b in boundaries:
        scalar(b["area_mm2"], 0)
        check(
            len(b["centroid_mm"]) == 3 and b["surface_ids"] and b["triangles"] > 0,
            "invalid boundary measurements",
        )
        for v in b["centroid_mm"]:
            scalar(v)
    applied = [item["force_N"] for item in d["loads"]]
    scale = sum(math.hypot(*f) for f in applied)
    check(len(r["force_N"]) == len(r["reaction_N"]) == 3 and scale > 0, "invalid load vector")
    for i in range(3):
        target = sum(f[i] for f in applied)
        check(
            abs(scalar(r["force_N"][i]) - target) <= scale * 1e-9
            and abs(scalar(r["reaction_N"][i]) + target) <= scale * 1e-6,
            "load resultant mismatch",
        )
    return boundaries


def study(c, out, base, *, replay=False):
    fields(c, "solver model levels metrics", "refinement boundary_limits require_contraction")
    kind = c["solver"]
    check(kind in ("flow", "solid"), "use flow or solid")
    if not replay:
        if kind == "flow":
            from flow import solve as evaluate
        else:
            from solid import solve as evaluate
    limits = c.get("boundary_limits")
    if "boundary_limits" in c:
        fields(limits, "area_ratio centroid_mm")
        check(
            kind == "solid"
            and 0 <= scalar(limits["area_ratio"]) < 1
            and scalar(limits["centroid_mm"]) >= 0,
            "boundary limits require structural selectors and nonnegative limits",
        )
    strict = c.get("require_contraction", False)
    check(type(strict) is bool, "require_contraction must be boolean")
    if strict and kind == "solid":
        check(limits is not None, "strict structural refinement requires boundary_limits")
    drift = []
    n = count(c["levels"], 3, 8)
    ratio = count(c.get("refinement", 2), 2, 4)
    specs = rows(c["metrics"])
    seen = set()
    trace = []
    previous = {}
    prev_size = 0
    history = {}
    for m in specs:
        fields(m, "name abs_tol rel_tol", "reference reference_abs_tol max_estimated_error")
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
        if "max_estimated_error" in m:
            check(
                kind == "flow" and scalar(m["max_estimated_error"]) >= 0,
                "extrapolation requires uniform flow grids",
            )
        history[name] = []
    for i in range(n):
        d = copy.deepcopy(c["model"])
        if kind == "flow":
            d["nx"] *= ratio**i
            d["ny"] *= ratio**i
        else:
            check(not d.get("mesh_only"), "actual solution required")
            check(
                all("surfaces" not in b for b in d["supports"] + d["loads"]),
                "surface numbers can change on remesh, use a plane or a checked box_mm",
            )
            d["h_mm"] /= ratio**i
        folder = out / f"grid_{i + 1:02d}"
        if not replay:
            folder.mkdir()
            dump(folder / "parameters.json", d)
            dump(folder / "solution.json", evaluate(d, folder, base))
        check(load(folder / "parameters.json") == d, "refinement parameters changed")
        r = load(folder / "solution.json")
        boundaries = physics(kind, d, folder, base, r)
        if replay and kind == "flow":
            from flow import verify

            verify(d, folder, r)
        if i == 0:
            original = boundaries
        for j, (first, current) in enumerate(zip(original, boundaries, strict=True)):
            area = abs(current["area_mm2"] / first["area_mm2"] - 1)
            shift = math.dist(current["centroid_mm"], first["centroid_mm"])
            drift.append(
                dict(
                    level=i + 1,
                    selection=j + 1,
                    area_mm2=current["area_mm2"],
                    area_change_ratio=area,
                    centroid_shift_mm=shift,
                    within=None
                    if limits is None
                    else area <= limits["area_ratio"] and shift <= limits["centroid_mm"],
                )
            )
        size = count(r["cell_count" if kind == "flow" else "elements"], 1, 10**9)
        check(not i or size > prev_size, "refinement produced no additional cells")
        if i and kind == "flow":
            check(size == prev_size * ratio**2, "fluid area changed across grids")
        prev_size = size
        for m in specs:
            name = m["name"]
            value = scalar(r[name])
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
    failed = [k for k, h in history.items() if not all(v["within"] for v in h[-2:])]
    analysis = {
        k: trend([v["value"] for v in h], ratio if kind == "flow" else None)
        for k, h in history.items()
    }
    allowances = {}
    for m in specs:
        k = m["name"]
        info = analysis[k]
        last = history[k][-1]
        if strict and info["trend"] not in ("MONOTONE", "FLAT"):
            failed.append(k + " " + info["trend"])
        allowance = max(last["change"], info["estimated_error"] or 0, last["reference_error"] or 0)
        if kind == "flow" and not d.get("blocks_m"):
            exact = r["poiseuille_m_s"] * (1 if k == "bulk_velocity_m_s" else d["height_m"])
            allowance = max(allowance, abs(exact - last["value"]))
        info["numerical_allowance"] = allowance
        allowances["final." + k] = allowance
        if "max_estimated_error" in m:
            estimate = analysis[k]["estimated_error"]
            if estimate is None or estimate > m["max_estimated_error"]:
                failed.append(k + " extrapolation")
    if any(r["within"] is False for r in drift):
        failed.append("boundary drift")
    files = {
        "refinement.csv": trace,
        "trends.csv": [dict(metric=k, **v) for k, v in analysis.items()],
    }
    if drift:
        files["boundary_drift.csv"] = drift
    if replay:
        from selected_checks import table

        for f, records in files.items():
            table(out / f, records)
        check(
            {p.name for p in out.glob("grid_*")} == {f"grid_{i + 1:02d}" for i in range(n)},
            "wrong refinement levels",
        )
    else:
        for f, records in files.items():
            output(out, f, records)
    return dict(
        trends=analysis,
        numerical_allowances=allowances,
        boundary_drift=drift,
        status="REVIEW_REQUIRED" if failed else "WITHIN_STATED_LIMITS",
        failed=failed,
        verification_failures=len(failed),
        final=previous,
        levels=n,
        history=history,
        scope="Two successive changes on finer meshes, with optional independent reference. Inspect singularities, mesh quality, domain, model error and the entire history.",
    )


def solve(c, out, base):
    """Refine a flow or solid model and record physics checks and convergence evidence."""
    return study(c, out, base)


if __name__ == "__main__":
    run(solve)
