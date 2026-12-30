"""Independent oracles for automatic rejection, coverage, capacities and guard bands."""

import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import dump, execute, load, sha
import design, process, runcheck, workbench


def cylinder():
    phases = [
        dict(
            name=d,
            direction=d,
            travel_mm=100,
            duration_s=1,
            supply_MPa=5,
            return_MPa=0,
            seal_N=0,
            required_N=f,
        )
        for d, f in (("extend", 5000), ("retract", 500))
    ]
    return dict(
        model="cylinder",
        bore_mm={"calc": "bore", "unit": "mm"},
        rod_mm=12,
        stroke_mm=100,
        pump_efficiency=0.85,
        phases=phases,
    )


def study():
    return dict(
        machine="Linear press fixture",
        component="axis",
        revision="B",
        component_revision="B",
        configuration="Offline",
        basis="Analytical regression, no supplier claims",
        parameters={"bore": ["mm", 32, 40]},
        constants={},
        loads={"work": {}},
        screen=dict(
            analyses=[
                dict(id="axis", solver="process", case=cylinder(), read={"cycle": ["cycle_s", "s"]})
            ],
            requirements=[dict(id="duration", expr="cycle", unit="s", op="<=", limit=2)],
        ),
        objectives=[dict(id="smallest", expr="bore", unit="mm", sense="min")],
    )


def formula():
    c = study()
    c["screen"] = dict(
        requirements=[
            dict(
                id="force",
                expr="bore",
                unit="mm",
                op=">=",
                limit=31,
                uncertainty=dict(bound=1.25, basis="Fixed regression allowance"),
            )
        ]
    )
    return c


class Selection(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.src = self.root / "case.json"
        self.out = self.root / "run"

    def evaluate(self, c):
        dump(self.src, c)
        execute(design.solve, self.src, self.out)
        return runcheck.verify(self.src, self.out, details=True)

    def test_omitted_force_criterion(self):
        r = self.evaluate(study())
        self.assertEqual(r["selected"], "D0002")
        a, b = runcheck.rows(self.out / "candidates.csv")
        self.assertIn("extend", a["reasons"])
        self.assertEqual(a["screen_rank"], "")
        self.assertEqual(b["screen_rank"], "1")
        rows = runcheck.rows(self.out / "solver-checks.csv")
        force = [x for x in rows if x["metric"] == "force_margin_N" and x["location"] == "1 extend"]
        self.assertEqual([x["passed"] for x in force], ["False", "True", "True"])
        self.assertAlmostEqual(float(force[0]["margin"]), 5 * math.pi * 16**2 - 5000)
        self.assertIn("solver-checks.csv", (self.out / "report.html").read_text())

    def test_validation_fallback_and_retract(self):
        c = study()
        c["validation"] = c.pop("screen")
        c["screen"] = dict(
            requirements=[dict(id="minimum", expr="bore", unit="mm", op=">=", limit=31)]
        )
        p = c["validation"]["analyses"][0]["case"]["phases"]
        p[0]["required_N"] = 3000
        p[1].update(required_N=3800, return_MPa=1, seal_N=25)
        r = self.evaluate(c)
        self.assertEqual(r["selected"], "D0002")
        self.assertEqual(r["details"]["search"]["selected_rank"], 2)
        self.assertIn("retract", runcheck.rows(self.out / "candidates.csv")[0]["reasons"])

    def test_failed_phase_stops_downstream_and_all_fail(self):
        c = study()
        c["screen"]["analyses"].append(dict(id="later", solver="thermal", case={}, read={}))
        c["loads"] = {"cold": {"pressure": [2, "MPa"]}, "hot": {"pressure": [3, "MPa"]}}
        c["screen"]["analyses"][0]["case"]["phases"][0]["supply_MPa"] = {
            "calc": "pressure",
            "unit": "MPa",
        }
        with patch("thermal.solve", side_effect=AssertionError("should skip downstream solve")):
            r = self.evaluate(c)
        self.assertIsNone(r["selected"])
        self.assertEqual(r["details"]["search"]["ranked"], 0)
        self.assertEqual(
            {x["load"] for x in runcheck.rows(self.out / "solver-checks.csv")}, {"cold", "hot"}
        )

    def test_resealed_guard_record(self):
        self.evaluate(study())
        p = self.out / "solver-checks.csv"
        data = p.read_bytes()
        self.assertIn(b"False", data)
        p.write_bytes(data.replace(b"False", b"True"))
        m = load(self.out / "manifest.json")
        m["files_sha256"][p.name] = sha(p)
        dump(self.out / "manifest.json", m)
        with self.assertRaisesRegex(ValueError, "solver-checks"):
            runcheck.verify(self.src, self.out)

    def test_capacity_blocks_without_read(self):
        c = study()
        c["constants"] = {"pump": [0.6, "kW"]}
        c["screen"]["analyses"][0]["capacities"] = {
            "peak_pump_kW": dict(
                limit={"calc": "pump", "unit": "kW"}, unit="kW", basis="Test pump rating"
            )
        }
        r = self.evaluate(c)
        self.assertFalse(r["checked"])
        self.assertIn("peak_pump_kW", runcheck.rows(self.out / "candidates.csv")[1]["reasons"])

    def test_invalid_capacity_and_uncertainty(self):
        for key, value in (("bound", True), ("bound", -1), ("basis", " ")):
            c = formula()
            c["screen"]["requirements"][0]["uncertainty"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                design.validate(c)
        for key, u, limit in (
            ("peak_pump_kW", "W", 1000),
            ("peak_pump_kW", "kW", -1),
            ("unknown", "N", 0),
            ("cycle_s", "s", dict(calc="bore", unit="mm")),
        ):
            c = study()
            c["screen"]["analyses"][0]["capacities"] = {
                key: dict(limit=limit, unit=u, basis="Regression")
            }
            with self.subTest(key=key, u=u), self.assertRaises(ValueError):
                design.validate(c)

    def test_guard_band_lower_and_nominal_margin(self):
        r = self.evaluate(formula())
        self.assertEqual(r["selected"], "D0002")
        gov = r["details"]["governing"][0]
        self.assertEqual(
            (gov["nominal_margin"], gov["uncertainty"], gov["margin"]), (9, 1.25, 7.75)
        )
        checks = runcheck.rows(self.out / "search/D0001/screen/checks.csv")
        self.assertEqual(float(checks[0]["margin"]), -0.25)
        self.assertIn("Fixed regression allowance", (self.out / "report.html").read_text())

    def test_upper_guard_inclusive_decimal_and_load(self):
        c = formula()
        c["loads"] = {"cold": {"shift": [0.1, "mm"]}, "hot": {"shift": [0.2, "mm"]}}
        c["screen"]["requirements"][0].update(
            expr="bore+shift",
            limit=32.3,
            op="<=",
            uncertainty={"bound": 0.1, "basis": "Input bound"},
        )
        r = self.evaluate(c)
        self.assertEqual(r["selected"], "D0001")
        g = r["details"]["governing"][0]
        self.assertEqual((g["margin"], g["loads"]), (0, ["hot"]))

    def test_plan_reports_missing_capacity_without_solving(self):
        c = study()
        d = self.root / "inputs/axis"
        d.mkdir(parents=True)
        dump(d / "case.json", c)
        with patch("process.solve", side_effect=AssertionError("preflight solved")):
            info = workbench.plan(self.root, "axis")["coverage"]
        self.assertIn("peak_pump_kW", info["analyses"][0]["open_metrics"])
        self.assertEqual(info["nominal_only"], ["duration"])
        self.assertEqual(info, self.evaluate(c)["details"]["coverage"])


class PhysicalChecks(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.folder = Path(t.name)

    def run_model(self, c):
        return process.solve(c, self.folder, None)

    def test_exact_force_boundary_and_energy(self):
        c = cylinder() | dict(bore_mm=40)
        c["phases"][0]["required_N"] = 5 * (math.pi * 40 * 40 / 4)
        r = self.run_model(c)
        self.assertEqual(r["verification_failures"], 0)
        self.assertAlmostEqual(r["input_J"] * 0.85, r["available_work_J"], places=9)
        self.assertAlmostEqual(r["required_work_J"], (c["phases"][0]["required_N"] + 500) * 0.1)
        self.assertEqual(r["minimum_force_margin_N"], 0)

    def test_rolling_and_drawing_failures(self):
        rolling = dict(
            model="rolling",
            entry_mm=3,
            exit_mm=2,
            width_mm=10,
            radius_mm=50,
            mean_plane_flow_MPa=200,
            pressure_factor=1,
            lever_fraction=0.4,
            roll_rpm=20,
            bite_mu=0.02,
            efficiency=0.8,
        )
        r = self.run_model(rolling)
        self.assertEqual(r["verification_failures"], 1)
        self.assertAlmostEqual(
            r["two_roll_input_kW"] * 0.8 * 1000, 2 * r["per_roll_Nm"] * math.tau / 3
        )
        self.assertEqual(self.run_model(rolling | dict(bite_mu=0.3))["verification_failures"], 0)
        d = dict(
            model="drawing",
            entry_mm=10,
            exit_mm=9,
            final_m_s=1,
            reduction_limit=0.2,
            passes=[
                dict(
                    mean_flow_MPa=500,
                    exit_flow_MPa=600,
                    half_angle_deg=8,
                    mu=0.04,
                    redundant_factor=1.1,
                    back_MPa=600,
                    efficiency=0.9,
                )
            ],
        )
        self.assertEqual(self.run_model(d)["verification_failures"], 1)
        d["passes"][0]["back_MPa"] = 0
        self.assertEqual(self.run_model(d)["verification_failures"], 0)

    def test_drive_regeneration_and_screw_power(self):
        d = dict(
            model="drive",
            ratio=4,
            efficiency=0.8,
            segments=[
                dict(duration_s=2, output_rpm=60, demand_Nm=10),
                dict(duration_s=3, output_rpm=-60, demand_Nm=10),
            ],
        )
        r = self.run_model(d)
        self.assertAlmostEqual(r["peak_abs_motor_W"], 10 * math.tau / 0.8)
        self.assertAlmostEqual(r["net_motor_J"], 10 * math.tau * (2 / 0.8 - 3 * 0.8))
        self.assertAlmostEqual(r["braking_J"], 30 * math.tau * 0.8)
        s = dict(
            model="screw",
            lead_mm=10,
            travel_speed_mm_s=100,
            translating_kg=50,
            acceleration_mm_s2=200,
            ratio=2,
            motor_inertia_kg_m2=0.001,
            external_N=500,
            screw_inertia_kg_m2=0.002,
            screw_efficiency=0.9,
            gear_efficiency=0.8,
        )
        r = self.run_model(s)
        self.assertAlmostEqual(r["steady_motor_W"] * 0.9 * 0.8, 50)
        self.assertAlmostEqual(
            r["accelerating_motor_W"], r["accelerating_motor_Nm"] * 20 * math.tau
        )

    def test_missing_verdict_cannot_pass(self):
        with patch("process.solve", return_value={"cycle_s": 2, "model": "cylinder"}):
            with self.assertRaises(ValueError):
                design.solve(study(), self.folder, self.folder)


class Policy(unittest.TestCase):
    def test_every_adapter_fails_closed_on_empty_output(self):
        import acceptance

        self.assertEqual(acceptance.ADAPTERS, design.STUDY | design.GEOMETRY)
        self.assertEqual(len(acceptance.ADAPTERS), 27)
        for solver in sorted(acceptance.ADAPTERS):
            with self.subTest(solver=solver), self.assertRaises(ValueError):
                acceptance.verdict(solver, {}, {})

    def test_bad_status_and_boolean_count(self):
        import acceptance

        for solver in acceptance.COUNTED:
            with self.subTest(solver=solver), self.assertRaises(ValueError):
                acceptance.verdict(solver, {}, {"verification_failures": False})
        for status in ("REVIEW_REQUIRED", "UNKNOWN", "NOT_CHECKED"):
            self.assertTrue(
                acceptance.verdict(
                    "component", {}, dict(status=status, failed=[], verification_failures=0)
                )
            )

    def test_contradictory_native_records(self):
        import acceptance

        good = dict(max_relative_residual=1e-7, mass_orthogonality_error=1e-8, first_Hz=25)
        self.assertFalse(acceptance.verdict("modal", {}, good))
        self.assertTrue(acceptance.verdict("modal", {}, good | dict(first_Hz=-25)))
        sweep = dict(
            verification_failures=0,
            status="BOUNDED_CLEAR",
            tests=[dict(status="UNRESOLVED", unresolved_intervals_s=[[0, 1]])],
        )
        self.assertTrue(acceptance.verdict("sweep", {}, sweep))
        r = dict(
            status="HOST_MATCH",
            verification_failures=0,
            compiled=True,
            io_status="UNMAPPED",
            io_issue_count=0,
            logic_status="HOST_MATCH",
            planned_scans=50,
            executed_scans=49,
            mismatch_count=0,
        )
        self.assertTrue(acceptance.verdict("plc", {}, r))
        self.assertFalse(acceptance.verdict("plc", {}, r | dict(executed_scans=50)))
        robot = dict(verification_failures=0, max_tip_error_m=0.02)
        self.assertTrue(acceptance.verdict("robot", dict(max_tip_error_m=0.01), robot))
        solid = dict(
            imbalance_ratio=0,
            moment_error_ratio=0,
            free_residual_ratio=1e-6,
            minimum_tet_volume_mm3=0.1,
        )
        self.assertTrue(acceptance.verdict("solid", {}, solid))

    def test_inconsistent_power_rejected(self):
        import process_checks

        params = dict(
            model="drive",
            ratio=3,
            efficiency=0.9,
            segments=[dict(output_rpm=100, duration_s=1, demand_Nm=20)],
        )
        with tempfile.TemporaryDirectory() as d:
            r = process.solve(params, Path(d), None)
            r["segments"][0]["motor_W"] *= 0.7
            with self.assertRaisesRegex(ValueError, "balance"):
                process_checks.assess(params, r)

    def test_dynamic_capacity_units_and_guard(self):
        import acceptance
        from engineering_math import qty

        a = dict(
            capacities={
                "segments.0.motor_Nm": dict(
                    limit={"calc": "rated", "unit": "Nm"},
                    unit="Nm",
                    basis="Test variant",
                    uncertainty=dict(bound=0.2, basis="Torque scatter"),
                )
            }
        )
        acceptance.validate_capacity(a)
        for size, passed in ((10100, False), (10200, True)):
            row = acceptance.capacities(
                a,
                {"rated": qty(size, "Nmm")},
                {"segments": [{"motor_Nm": -10}]},
                design.read_metric,
            )[0]
            self.assertEqual(row["passed"], passed)
            self.assertEqual(row["actual"], 10)

    def test_worked_force_handoff(self):
        with tempfile.TemporaryDirectory() as d:
            workspace = Path(d)
            plan = workbench.seed(workspace, "check", "force")
            self.assertEqual(plan["coverage"]["analyses"][0]["open_metrics"], [])
            r = workbench.solve(workspace, "check", plan["input_sha256"])
            self.assertEqual(r["selected"], "D0003")
            self.assertEqual(r["review"]["holds"], [])
            self.assertEqual(r["details"]["governing"][0]["loads"], ["low"])
            self.assertAlmostEqual(r["details"]["governing"][0]["margin"], 5 * math.pi * 400 - 5150)
            rows = runcheck.rows(workspace / "runs/check" / r["run_id"] / "study/candidates.csv")
            for row, reason in zip(
                rows, ("force_margin_N", "uncertainty bound", "", "peak_pump_kW"), strict=True
            ):
                self.assertIn(reason, row["reasons"])

    def test_preflight_command_is_read_only(self):
        import subprocess, json

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "input.json"
            dump(path, study())
            p = subprocess.run(
                [sys.executable, str(ROOT / "scripts/machine.py"), "preflight", str(path)],
                check=True,
                capture_output=True,
                text=True,
            )
            data = json.loads(p.stdout)
            self.assertEqual(data["status"], "PLAN_FOR_REVIEW")
            self.assertIn("peak_inlet_L_min", data["coverage"]["analyses"][0]["open_metrics"])
            self.assertEqual(list(Path(d).iterdir()), [path])
