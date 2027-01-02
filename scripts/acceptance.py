"""Design admission policy, shared by live calculations and read-only replay."""

import math
import requirement_review
import re

from caseio import check, count, fields, scalar
from dfx_common import rows, txt
from engineering_math import calc, converted, margin_to_limit, report_number, tree, unit
from units import unit_of

# Each adapter has one explicit contract. Adding an adapter must extend this inventory.
COUNTED = {
    "kinematics": "SOLVED_AT_STATIONS",
    "variation": "BOUNDED",
    "component": "CHECKED",
    "member": "CHECKED",
    "rotor": "CHECKED",
    "spur": "CHECKED",
    "drivetrain": "CHECKED",
    "boring": "CHECKED",
    "route": "CHECKED",
    "routing": "CHECKED",
    "transmission": None,
    "loadpath": None,
    "process": None,
    "joint": None,
    "wireline": "SCREENED",
    "commission": None,
    "plc": "HOST_MATCH",
    "twin": None,
    "robot": None,
    "stepped_beam": None,
    "convergence": "WITHIN_STATED_LIMITS",
    "articulation": "INTERPOLATED_PATH_CLEAR",
    "sweep": "BOUNDED_CLEAR",
    "service": "BOUNDED_CLEAR",
    "plate": "CHECKED",
}
OTHER = {"stack", "servo", "cam", "dynamics", "thermal", "flow", "solid", "modal"}
ADAPTERS = COUNTED.keys() | OTHER
PROCESS_RATINGS = {
    "cylinder": ("peak_pump_kW", "peak_inlet_L_min", "peak_return_L_min"),
    "rolling": ("separating_N", "per_roll_Nm", "two_roll_input_kW"),
    "drawing": ("peak_pull_N", "peak_pull_input_kW"),
    "screw": ("axial_thrust_N", "motor_rpm", "accelerating_motor_Nm", "accelerating_motor_W"),
    "drive": ("peak_abs_motor_Nm", "rms_motor_Nm", "peak_abs_motor_rpm", "peak_abs_motor_W"),
}


def validate_capacity(a):
    caps = a.get("capacities", {})
    check(isinstance(caps, dict), "capacities must map demand metrics to ratings")
    for path, spec in caps.items():
        check(
            isinstance(path, str)
            and re.fullmatch(r"[A-Za-z]\w*(?:\.(?:[A-Za-z]\w*|[0-9]+))*", path),
            "invalid capacity metric",
        )
        fields(spec, "unit limit basis", "uncertainty")
        txt(spec["basis"])
        native = unit_of(path, {})
        check(
            native and native != "C" and unit(native) == unit(spec["unit"]),
            "use a known native demand unit for " + path,
        )
        limit = spec["limit"]
        if isinstance(limit, dict):
            fields(limit, "calc unit")
            check(unit(limit["unit"]) == unit(native), "wrong capacity expression unit for " + path)
            tree(limit["calc"])
        else:
            scalar(limit, 0)
        if "uncertainty" in spec:
            validate_uncertainty(spec)


def validate_uncertainty(r):
    if "uncertainty" in r:
        u = r["uncertainty"]
        fields(u, "bound basis")
        scalar(u["bound"], 0)
        txt(u["basis"])


def targets(a):
    kind, case = a["solver"], a["case"]
    targets = ()
    if kind == "process":
        targets = PROCESS_RATINGS.get(case.get("model"), ())
    elif kind == "thermal":
        targets = [f"peak_upper_bound_C.{i}" for i in range(len(case.get("nodes", [])))]
    elif kind == "dynamics":
        targets = [f"max_abs_x_m.{i}" for i in range(len(case.get("x0_m", [])))]
    elif kind == "solid":
        targets = ["peak_gauss_vm_MPa", "max_displacement_mm"]
    elif kind == "servo":
        targets = ["peak_force_N", "final_error_m"]
    return targets


def coverage(c):
    import robustness

    report = robustness.preflight(c, requirement_review.Review(c).analyze(targets))
    mounts = c.get("assembly", {}).get("mounts", [])
    if mounts:
        report["mounts"] = {
            "paired_cycle": [m["id"] for m in mounts if "joint" in m],
            "support_limits_only": [m["id"] for m in mounts if "joint" not in m],
        }
    return report


def require_clear(c):
    review = coverage(c)
    issues = review["holds"]
    if issues:
        raise ValueError(
            "REVIEW_REQUIRED "
            + " | ".join(h["code"] + " " + h["id"] + " " + h["message"] for h in issues)
        )
    return review


def thermal_balance(c, r):
    """Independent cycle totals from input powers and durations, including heat storage."""
    durations = [scalar(p["duration_s"], 0) for p in c["phases"]]
    elapsed = math.fsum(durations)
    check(
        elapsed > 0 and math.isclose(elapsed, scalar(r["cycle_s"]), rel_tol=1e-12),
        "thermal cycle duration mismatch",
    )
    loads = [
        dt * scalar(q) for dt, p in zip(durations, c["phases"], strict=True) for q in p["heat_W"]
    ]
    energy = math.fsum(loads)
    scale = max(1.0, math.fsum(map(abs, loads)))
    check(
        abs(scalar(r["mean_power_W"]) * elapsed - energy) <= 1e-10 * scale,
        "thermal source energy mismatch",
    )
    storage = scalar(r["cycle_storage_change_J"])
    rejected = scalar(r["heat_to_ambient_J"])
    check(
        abs(energy - rejected - storage) <= 1e-8 * (scale + abs(storage) + abs(rejected)),
        "thermal global energy mismatch",
    )


def verdict(kind, c, r):
    """Missing or contradictory evidence stops the run. A known failure rejects one option."""
    check(kind in ADAPTERS and isinstance(r, dict), "missing adapter policy or evidence")
    reasons = []
    check(isinstance(r.get("status", ""), str), "invalid adapter status")
    if (
        kind not in COUNTED
        and "verification_failures" in r
        and count(r["verification_failures"], 0, 10**9)
    ):
        reasons.append("solver check failed")
    if not COUNTED.get(kind) and r.get("status") in (
        "NOT_CHECKED",
        "REVIEW_REQUIRED",
        "FAILED",
        "NO_FEASIBLE_PATH",
    ):
        reasons.append(r["status"])

    def require(ok, reason):
        if not ok:
            reasons.append(reason)

    def number(key):
        return scalar(r.get(key))

    def nonnegative(key):
        value = number(key)
        check(value >= 0, "negative " + key)
        return value

    if kind in COUNTED:
        failures = count(r.get("verification_failures"), 0, 10**9)
        status = COUNTED[kind]
        if status:
            check(isinstance(r.get("status"), str), "missing status for " + kind)
            require(r["status"] == status, r["status"] or "invalid status")
        if kind in {
            "process",
            "component",
            "member",
            "rotor",
            "spur",
            "drivetrain",
            "boring",
            "loadpath",
            "transmission",
            "route",
            "routing",
            "kinematics",
            "variation",
            "service",
            "articulation",
            "convergence",
        }:
            check(
                isinstance(r.get("failed"), list) and len(r["failed"]) == failures,
                "inconsistent failure count for " + kind,
            )
        if failures:
            reasons.extend(str(v) for v in r.get("failed", []))
            if kind == "plate":
                reasons.extend(v["feature"] + "." + v["rule"] for v in r["violations"])
            if kind == "commission":
                reasons.extend(s["id"] for s in r["scenarios"] if not s["passed"])
            if not reasons:
                reasons.append("solver check failed")
    if kind == "routing":
        from routing import compute
        from runcheck import exact

        check(exact(compute(c), r), "inconsistent routing evidence")
    if kind == "boring":
        from boring import validate_checks

        validate_checks(c, r)
    if kind == "drivetrain":
        from drivetrain import validate_checks

        validate_checks(c, r)
    if kind == "spur":
        from spur import validate_checks

        validate_checks(c, r)
    if kind == "rotor":
        from rotor import validate_checks

        validate_checks(c, r)
    if kind == "member":
        from member import validate_checks

        validate_checks(c, r)
    if kind == "process":
        check(
            r.get("model") == c["model"] and isinstance(r.get("checks"), list),
            "missing process checks",
        )
        expected = {
            "cylinder": len(c.get("phases", [])),
            "rolling": 1,
            "drawing": r.get("pass_count"),
        }.get(c["model"], 0)
        check(
            len(r["checks"]) == expected
            and all(v["passed"] is (scalar(v["margin"]) >= 0) for v in r["checks"])
            and sum(not v["passed"] for v in r["checks"]) == failures,
            "invalid process evidence",
        )
        if c["model"] == "cylinder":
            require(number("minimum_force_margin_N") >= 0, "force shortfall")
        if c["model"] == "rolling":
            require(number("bite_margin") >= 0, "insufficient bite")
        if c["model"] == "drawing":
            require(number("max_flow_ratio") <= 1, "draw stress exceeds exit flow")
    elif kind == "stack":
        check(
            type(r.get("inside_limits")) is bool
            and r["inside_limits"] == (number("minimum_margin_mm") >= 0),
            "inconsistent stack verdict",
        )
        require(r["inside_limits"], "tolerance stack outside limits")
    elif kind == "servo":
        check(
            type(r.get("linear_stable")) is bool
            and r["linear_stable"] == (nonnegative("spectral_radius") < 1),
            "inconsistent stability verdict",
        )
        require(r["linear_stable"], "unstable linear servo")
        require(nonnegative("peak_force_N") <= c["force_limit_N"], "actuator force limit")
    elif kind == "cam":
        check(
            isinstance(r.get("issues"), list)
            and count(r.get("issue_count"), 0, 10**9) == len(r["issues"]),
            "invalid cam issue count",
        )
        reasons.extend(r["issues"])
        require(
            number("pressure_margin_deg") >= 0
            and number("undercut_margin_mm") > 0
            and number("minimum_normal_N") > 0,
            "cam geometry or contact",
        )
        if not reasons:
            require(r.get("step_exported") is c.get("export_step", True), "missing cam export")
    elif kind == "solid":
        for key in ("imbalance_ratio", "moment_error_ratio", "free_residual_ratio"):
            require(nonnegative(key) < 1e-6, key)
        check(number("minimum_tet_volume_mm3") > 0, "invalid elements")
    elif kind == "modal":
        require(
            nonnegative("max_relative_residual") < 1e-5
            and nonnegative("mass_orthogonality_error") < 1e-6
            and number("first_Hz") > 0,
            "modal residual or frequency",
        )
    elif kind == "sweep":
        require(
            all(
                v["status"] == "CLEAR" and not v["unresolved_intervals_s"]
                for v in rows(r.get("tests"))
            ),
            "unresolved or colliding path",
        )
    elif kind == "plc":
        require(
            r.get("compiled") is True
            and r.get("logic_status") == "HOST_MATCH"
            and r.get("io_status") in ("UNMAPPED", "IO_AUDIT_CLEAR"),
            "PLC host or I/O check",
        )
        require(
            count(r.get("planned_scans"), 1, 10**9) == count(r.get("executed_scans"), 0, 10**9),
            "incomplete PLC scans",
        )
        require(
            count(r.get("mismatch_count"), 0, 10**9) == 0
            and count(r.get("io_issue_count"), 0, 10**9) == 0,
            "PLC mismatches",
        )
    elif kind == "twin":
        require(
            count(r.get("alarm"), 0, 32767) == c.get("expected_alarm", 0)
            and count(r.get("scans"), 1, 20000) == c["scans"],
            "twin alarm or scan count",
        )
        if not c.get("expected_alarm") and "stop" not in c.get("injections", {}):
            require(r.get("cycle_observed") is True, "incomplete cycle")
    elif kind == "commission":
        for spec, v in zip(c["scenarios"], rows(r.get("scenarios")), strict=True):
            check(
                spec["id"] == v["id"] and spec["expected_alarm"] == v["expected"],
                "scenario mismatch",
            )
            require(
                v["passed"] is True
                and v["outputs_off_after_trip"] is True
                and v["alarm_trace_ok"] is True
                and v["actual"] == spec["expected_alarm"]
                and scalar(v["peak_Pa"]) <= c["peak_limit_Pa"],
                spec["id"],
            )
    elif kind == "robot":
        require(nonnegative("max_tip_error_m") <= c["max_tip_error_m"], "tip error")
    elif kind == "joint" and c["model"] == "contact":
        require(
            nonnegative("max_error_ratio") <= c["max_error_ratio"]
            and nonnegative("imbalance_ratio") <= 1e-5,
            "contact reference or balance",
        )
    elif kind == "stepped_beam":
        require(nonnegative("mode_change_ratio") <= 0.005, "mode refinement")
    elif kind == "flow":
        require(
            nonnegative("momentum_relative_L2") < c.get("tol", 1e-8)
            and max(nonnegative("flux_spread_ratio"), nonnegative("max_div_H_over_U")) < 1e-6,
            "momentum or continuity",
        )
    elif kind == "thermal":
        nonnegative("max_abs_energy_balance_J")
        thermal_balance(c, r)
        check(len(r.get("peak_upper_bound_C", [])) == len(c["nodes"]), "missing temperature bounds")
    elif kind == "dynamics":
        nonnegative("max_abs_energy_balance_J")
        check(len(r.get("max_abs_x_m", [])) == len(c["x0_m"]), "missing peak displacement")
        require(
            r.get("status") == "CONVERGED" and r.get("verification_failures") == 0,
            "unresolved numerical peaks",
        )
    return list(dict.fromkeys(reasons))


def capacities(a, env, r, read_metric):
    records = []
    for path, spec in a.get("capacities", {}).items():
        limit = spec["limit"]
        if isinstance(limit, dict):
            limit = converted(calc(limit["calc"], env), spec["unit"]).magnitude
            scalar(report_number(limit), 0)
        actual = abs(read_metric(r, path))
        bound = spec.get("uncertainty", {}).get("bound", 0)
        margin = margin_to_limit(actual, limit, "<=", bound)
        records.append(
            dict(
                metric=path,
                location="capacity",
                actual=actual,
                unit=spec["unit"],
                op="<=",
                limit=limit,
                uncertainty=bound,
                margin=margin,
                passed=margin >= 0,
                basis=spec["basis"],
                uncertainty_basis=spec.get("uncertainty", {}).get("basis", ""),
            )
        )
    return records


def record(target, location, a, r, reasons, ratings):
    phase = location.parents[1]
    repeat = phase.parent.name == "repeat"
    candidate = phase.parents[1].name if repeat else phase.parent.name
    shared = dict(
        candidate=candidate,
        phase=phase.name,
        repeat=repeat,
        load=location.parent.name,
        analysis=a["id"],
        solver=a["solver"],
    )
    base = dict(
        metric="solver",
        location="analysis",
        actual=None,
        unit="",
        op="",
        limit=None,
        uncertainty=0,
        margin=None,
        passed=not reasons,
        basis=", ".join(reasons) or "Built-in checks completed",
        uncertainty_basis="",
    )
    target.append(shared | base)
    for row in (r["checks"] if a["solver"] == "process" else []) + ratings:
        target.append(shared | base | row)
