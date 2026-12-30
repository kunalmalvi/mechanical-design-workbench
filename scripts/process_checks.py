"""Independent force, power, travel and work identities for the five process models."""

import math
from caseio import check, scalar
from dfx_common import txt


def agrees(actual, expected, quantity):
    # Numerical consistency only. No tolerance is applied to acceptance margins.
    check(
        math.isclose(scalar(actual), scalar(expected), rel_tol=2e-11, abs_tol=1e-10),
        "process balance mismatch for " + quantity,
    )


def assess(c, r):
    checks = []

    def minimum(metric, location, value, unit, basis):
        v = scalar(value)
        checks.append(
            dict(
                metric=metric,
                location=location,
                actual=v,
                op=">=",
                limit=0,
                margin=v,
                unit=unit,
                passed=v >= 0,
                basis=basis,
            )
        )

    kind = c["model"]
    if kind == "cylinder":
        piston = math.pi * (c["bore_mm"] / 2) ** 2
        annulus = piston - math.pi * (c["rod_mm"] / 2) ** 2
        input_energy = work = required = position = 0.0
        margins = []
        for i, (p, row) in enumerate(zip(c["phases"], r["phases"], strict=True), 1):
            extending = p["direction"] == "extend"
            area, back = (piston, annulus) if extending else (annulus, piston)
            travel = p["travel_mm"]
            position += travel if extending else -travel
            dt = p["duration_s"]
            inlet = area * travel
            exhaust = back * travel
            thrust = p["supply_MPa"] * area - p["return_MPa"] * back - p["seal_N"]
            agrees(row["available_N"], thrust, "axial thrust")
            agrees(row["position_mm"], position, "cumulative travel")
            agrees(row["inlet_L_min"] * dt / 60, inlet / 1e6, "inlet volume")
            agrees(row["return_L_min"] * dt / 60, exhaust / 1e6, "return volume")
            agrees(row["force_margin_N"], thrust - p["required_N"], "force margin")
            hydraulic = p["supply_MPa"] * inlet / 1000
            agrees(row["pump_input_kW"] * dt * 1000 * c["pump_efficiency"], hydraulic, "pump work")
            input_energy += hydraulic / c["pump_efficiency"]
            work += hydraulic - (p["return_MPa"] * exhaust + p["seal_N"] * travel) / 1000
            required += p["required_N"] * travel / 1000
            margins.append(row["force_margin_N"])
            minimum(
                "force_margin_N",
                f"{i} {txt(p['name'])}",
                margins[-1],
                "N",
                "Available thrust minus required force",
            )
        agrees(r["minimum_force_margin_N"], min(margins), "minimum force margin")
        agrees(r["input_J"], input_energy, "cycle input")
        agrees(r["available_work_J"], work, "chamber work")
        agrees(r["average_loss_W"] * r["cycle_s"] + work, input_energy, "cycle balance")
        r["required_work_J"] = required
    elif kind == "rolling":
        minimum("bite_margin", "entry", r["bite_margin"], "1", "No-tension bite condition")
        agrees(
            r["per_roll_Nm"],
            r["separating_N"] * r["contact_mm"] * c["lever_fraction"] / 1000,
            "roll moment",
        )
        agrees(
            r["two_roll_input_kW"] * 1000 * c["efficiency"],
            2 * r["per_roll_Nm"] * math.tau * c["roll_rpm"] / 60,
            "roll power",
        )
    elif kind == "drawing":
        flux = c["exit_mm"] ** 2 * c["final_m_s"]
        for j, p in enumerate(r["passes"], 1):
            die = c["passes"][0 if len(c["passes"]) == 1 else j - 1]
            agrees(p["exit_mm"] ** 2 * p["exit_m_s"], flux, "volume flow")
            agrees(
                p["gross_pull_input_kW"] * 1000 * die["efficiency"],
                p["pull_N"] * p["exit_m_s"],
                "pull power",
            )
            minimum(
                "exit_flow_margin_MPa",
                f"pass {j}",
                die["exit_flow_MPa"] - p["stress_MPa"],
                "MPa",
                "Exit flow stress minus draw stress",
            )
        r["peak_pull_N"] = max(p["pull_N"] for p in r["passes"])
        r["peak_pull_input_kW"] = max(p["gross_pull_input_kW"] for p in r["passes"])
    elif kind == "drive":
        energy = []
        for s, row in zip(c["segments"], r["segments"], strict=True):
            agrees(row["motor_rpm"], s["output_rpm"] * c["ratio"], "drive speed")
            agrees(
                row["motor_W"], row["motor_Nm"] * math.tau * row["motor_rpm"] / 60, "shaft power"
            )
            load = s["demand_Nm"] * math.tau * s["output_rpm"] / 60
            power = load * c["efficiency"] if load < 0 else load / c["efficiency"]
            agrees(row["motor_W"], power, "drive efficiency")
            energy.append(power * s["duration_s"])
        agrees(r["net_motor_J"], math.fsum(energy), "drive work")
        agrees(r["braking_J"], -math.fsum(min(x, 0) for x in energy), "braking work")
        r["peak_abs_motor_W"] = max(abs(row["motor_W"]) for row in r["segments"])
    else:
        check(kind == "screw", "unknown process")
        omega = r["motor_rpm"] * math.tau / 60
        velocity = c["travel_speed_mm_s"] / 1000
        acceleration = c["acceleration_mm_s2"] / 1000
        agrees(r["screw_rpm"] * c["lead_mm"] / 60000, velocity, "screw velocity")
        agrees(
            r["steady_motor_W"] * c["gear_efficiency"] * c["screw_efficiency"],
            c["external_N"] * velocity,
            "steady screw power",
        )
        agrees(
            r["axial_thrust_N"],
            c["external_N"] + acceleration * c["translating_kg"],
            "screw thrust",
        )
        # Instantaneous power at the requested speed, including d(0.5 J omega²)/dt.
        rotor = c["motor_inertia_kg_m2"] * omega**2 * acceleration / velocity
        screw = c["screw_inertia_kg_m2"] * (omega / c["ratio"]) ** 2 * acceleration / velocity
        expected = (
            rotor
            + (screw + r["axial_thrust_N"] * velocity / c["screw_efficiency"])
            / c["gear_efficiency"]
        )
        r["accelerating_motor_W"] = omega * r["accelerating_motor_Nm"]
        agrees(r["accelerating_motor_W"], expected, "accelerating screw power")
    failed = [
        f"{v['location']} {v['metric']} {v['margin']:.8g} {v['unit']}"
        for v in checks
        if not v["passed"]
    ]
    return dict(r, checks=checks, failed=failed, verification_failures=len(failed))
