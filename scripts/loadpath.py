"""Resolve applied forces and free couples through a tree of statically determined interfaces."""

import numpy as np
from caseio import check, fields, run, scalar
from dfx_common import output, rows, txt, unique


def vector(x, n=3):
    check(isinstance(x, list) and len(x) == n, f"require {n} coordinates")
    return np.array([scalar(k) for k in x], dtype=float)


def balance(actual, expected, scale):
    check(
        np.isfinite(actual).all()
        and np.isfinite(expected).all()
        and np.isfinite(scale)
        and np.linalg.norm(actual - expected) <= 1e-9 * max(1.0, scale),
        "load path equilibrium failed",
    )


def bolts(group, node, force, moment):
    """Transfer demand at a local origin to equal-stiffness sites in its XY plane."""
    fields(
        group,
        "xy_mm shear_limit_N tension_limit_N compression_limit_N basis",
        "occurrences connection",
    )
    check("connection" not in group or "occurrences" in group, "joint needs generated occurrences")
    txt(group["basis"])
    shear, tension, compression = (
        scalar(group[k + "_limit_N"], 0) for k in ("shear", "tension", "compression")
    )
    xy = np.array([vector(x, 2) for x in rows(group["xy_mm"])])
    n = len(xy)
    check(1 <= n <= 1000 and len(set(map(tuple, xy))) == n, "invalid or duplicate bolt coordinates")
    if "occurrences" in group:
        from engineering_math import name

        ids = set()
        check(len(rows(group["occurrences"])) == n, "one bolt occurrence per site")
        for k in group["occurrences"]:
            name(unique(k, ids))
    center = xy.mean(axis=0)
    r = xy - center
    m = moment - np.cross([*center, 0], force)
    polar = float((r * r).sum())
    v = np.tile(force[:2] / n, (n, 1))
    if polar:
        v += m[2] / polar * np.column_stack((-r[:, 1], r[:, 0]))
    else:
        check(m[2] == 0, "single bolt cannot react a torsional couple")
    # A rigid plate, equal signed normal springs. Use the full inertia tensor
    # via the minimum-norm solution, including the product of inertia.
    A = np.vstack((r[:, 1], -r[:, 0]))
    normal, _, _, _ = np.linalg.lstsq(A, m[:2], rcond=1e-12)
    balance(A @ normal, m[:2], np.linalg.norm(m[:2]))
    reactions = np.column_stack((v, normal + force[2] / n))
    moments = np.cross(np.column_stack((xy, np.zeros(n))), reactions)
    balance(reactions.sum(axis=0), force, np.abs(reactions).sum())
    balance(moments.sum(axis=0), moment, np.abs(moments).sum())
    result = []
    for i, ((x, y), (fx, fy, z)) in enumerate(zip(xy, reactions, strict=True), 1):
        s = float(np.hypot(fx, fy))
        use = s / shear + max(z / tension, -z / compression)
        result.append(
            dict(
                node=node,
                site=i,
                x_mm=float(x),
                y_mm=float(y),
                fx_N=float(fx),
                fy_N=float(fy),
                normal_N=float(z),
                shear_N=s,
                utilization_ratio=scalar(float(use)),
                passed=bool(use <= 1),
            )
        )
        if "occurrences" in group:
            result[-1]["occurrence"] = group["occurrences"][i - 1]
    return result


def state(c, out):
    fields(c, "nodes loads")
    ids = set()
    nodes = {}
    for spec in rows(c["nodes"]):
        fields(spec, "id parent at_mm", "bolts")
        k = unique(spec["id"], ids)
        nodes[k] = spec
    check(len(nodes) <= 2000, "split large load trees")
    roots = [k for k, v in nodes.items() if v["parent"] is None]
    check(len(roots) == 1, "one root with null parent required")
    root = roots[0]
    children = {k: [] for k in nodes}
    locations = {k: vector(v["at_mm"]) for k, v in nodes.items()}
    for k, v in nodes.items():
        if k != root:
            p = v["parent"]
            check(p in nodes, "unknown parent")
            children[p].append(k)
    order = [root]
    for k in order:
        order.extend(children[k])
    check(len(order) == len(nodes), "cycle or disconnected load path")
    forces = {k: np.zeros(3) for k in nodes}
    moments = {k: np.zeros(3) for k in nodes}
    external = []
    labels = set()
    for load in rows(c["loads"]):
        fields(load, "id node at_mm force_N couple_Nmm")
        unique(load["id"], labels)
        k = load["node"]
        check(k in nodes, "unknown load destination")
        p = vector(load["at_mm"])
        f = vector(load["force_N"])
        m = vector(load["couple_Nmm"])
        forces[k] += f
        moments[k] += m + np.cross(p - locations[k], f)
        external.append((f, m + np.cross(p - locations[root], f)))
    records = []
    sites = []
    for k in reversed(order):
        f, m = forces[k], moments[k]
        check(np.isfinite(f).all() and np.isfinite(m).all(), "nonfinite resultant")
        p = nodes[k]["parent"]
        records.append(
            dict(
                node=k,
                parent=p or "",
                fx_N=float(f[0]),
                fy_N=float(f[1]),
                fz_N=float(f[2]),
                mx_Nmm=float(m[0]),
                my_Nmm=float(m[1]),
                mz_Nmm=float(m[2]),
            )
        )
        if "bolts" in nodes[k]:
            sites.extend(bolts(nodes[k]["bolts"], k, f, m))
        if p is not None:
            forces[p] += f
            moments[p] += m + np.cross(locations[k] - locations[p], f)
    for actual, terms in zip((forces[root], moments[root]), zip(*external), strict=True):
        balance(actual, np.sum(terms, axis=0), np.abs(terms).sum())
    if out is not None:
        output(out, "interfaces.csv", records)
        if sites:
            output(out, "bolt_sites.csv", sites)
    failures = [
        f"{x['node']} bolt {x['site']} exceeds load envelope" for x in sites if not x["passed"]
    ]
    worst = max(sites, key=lambda r: r["utilization_ratio"], default=None)
    return dict(
        root=root,
        interfaces=records,
        sites=sites,
        root_reaction_N=(-forces[root]).tolist(),
        root_reaction_Nmm=(-moments[root]).tolist(),
        peak_bolt_ratio=worst["utilization_ratio"] if worst else None,
        critical_site=worst,
        failed=failures,
        verification_failures=len(failures),
        scope="Known load splits and rigid transfers only. Bolt sites are equal-stiffness signed supports in XY. Review joint opening, preload, prying, slip, fatigue and substrate separately.",
    )


def trace(c, out):
    paired = any("connection" in n.get("bolts", {}) for n in rows(c["nodes"]))
    if not paired:
        return state(c, out)
    import fasteners

    fields(c, "nodes loads return_loads")
    first = state(dict(nodes=c["nodes"], loads=c["loads"]), out)
    second = state(dict(nodes=c["nodes"], loads=c["return_loads"]), None)
    checks, windows = fasteners.evaluate(c["nodes"], first["sites"], second["sites"])
    first.update(
        return_interfaces=second["interfaces"],
        return_bolt_sites=second["sites"],
        return_root_reaction_N=second["root_reaction_N"],
        return_root_reaction_Nmm=second["root_reaction_Nmm"],
        joint_checks=checks,
        preload_windows=windows,
        minimum_preload_reserve_N=min(w["reserve_N"] for w in windows),
    )
    reverse = second["peak_bolt_ratio"] > first["peak_bolt_ratio"]
    first["critical_endpoint"] = "return_loads" if reverse else "loads"
    if reverse:
        first["peak_bolt_ratio"] = second["peak_bolt_ratio"]
        first["critical_site"] = second["critical_site"]
    first["failed"] = (
        ["loads " + v for v in first["failed"]]
        + ["return_loads " + v for v in second["failed"]]
        + [r["occurrence"] + " " + r["failed"] for r in checks if not r["passed"]]
    )
    first["verification_failures"] = len(first["failed"])
    first["scope"] = (
        "Both endpoints use rigid equal-stiffness support groups. Only listed joint sites "
        "include the preload, slip, thread and two-state axial fatigue checks. "
        "Windows assume closed elastic contact. Optional torque bounds require measured nut factors. No prying, torsional stress, fatigue life or post-slip prediction."
    )
    if out is not None:
        for k in fasteners.TABLES:
            output(out, k + ".csv", first[k])
    return first


def solve(c, out, base):
    return trace(c, out)


if __name__ == "__main__":
    run(solve)
