"""Independent positive checks and realistic negative cases for machine design revisions."""

import sys, tempfile, unittest, shutil, math, importlib.util, os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
S = ROOT / "scripts"
sys.path.insert(0, str(S))
from caseio import load, dump
from identity import freeze
import project


def sample(k):
    return load(ROOT / "assets" / "cases" / (k + ".json"))


def installed(name):
    return importlib.util.find_spec(name) is not None


class Upgrade(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def folder(self, name):
        p = self.root / name
        p.mkdir()
        return p

    def job(self, tool, case, out):
        from caseio import run

        args = sys.argv
        try:
            sys.argv = [str(S / (tool + ".py")), str(self.root / case), str(self.root / out)]
            run(importlib.import_module(tool).solve)
        finally:
            sys.argv = args
        return load(self.root / out / "result.json")

    def value(self, row, run):
        return project.case_value(
            self.root, row, dict(run=run), lambda k: project.source(self.root, k)
        )

    def identity(self, tool):
        (self.root / "state").mkdir()
        spec = dict(machine="Mill", revision="3")
        dump(self.root / project.REQ, spec)
        return dict(
            spec,
            component="PL-104",
            component_revision="B",
            configuration="nominal",
            solver=tool + ".py",
        )

    @unittest.skipUnless(installed("cadquery"), "CAD profile")
    def test_revision_contract_catches_equal_hole_count(self):
        ident = self.identity("plate")
        for name, case, meta in [
            ("right", sample("locator"), ident),
            ("wrong", sample("panel"), dict(ident, component="PL-105", component_revision="A")),
            ("prior", dict(sample("locator"), revision="A"), dict(ident, component_revision="A")),
            ("option", sample("locator"), dict(ident, configuration="option-2")),
            ("sameid", dict(sample("locator"), size_mm=[165, 96, 12]), ident),
        ]:
            dump(self.root / "source.json", case)
            contract = freeze(self.root / "source.json", meta, self.root / (name + ".json"))
            if name == "right":
                row = dict(topic="geometry", metric="hole_count", unit="count", evidence=contract)
            r = self.job("plate", name + ".json", name)
            self.assertEqual(r["hole_count"], 7)
            if name == "right":
                self.assertEqual(self.value(row, name), 7)
            else:
                with self.assertRaises(ValueError):
                    self.value(row, name)
        dump(self.root / "source.json", sample("panel"))
        with self.assertRaisesRegex(ValueError, "drawing"):
            freeze(self.root / "source.json", ident, self.root / "mislabel.json")
        with self.assertRaisesRegex(ValueError, "missing frozen"):
            self.value(dict(topic="geometry", metric="hole_count", unit="count"), "right")

    def test_new_evidence_cannot_substitute_changed_input(self):
        ident = self.identity("quality")
        c = sample("quality")
        source = ROOT / "assets" / "cases" / c["measurements_csv"]
        path = self.root / c["measurements_csv"]
        shutil.copy(source, path)
        dump(self.root / "source.json", c)
        contract = freeze(self.root / "source.json", ident, self.root / "test.json")
        row = dict(topic="dfma", metric="parts", unit="count", evidence=contract)
        path.write_bytes(path.read_bytes() + b"\n")
        self.job("quality", "test.json", "other")
        with self.assertRaisesRegex(ValueError, "contract mismatch"):
            self.value(row, "other")
        shutil.copy(source, path)
        self.job("quality", "test.json", "valid")
        self.assertEqual(self.value(row, "valid"), 2)
        with self.assertRaises(ValueError):
            self.value(
                dict(row, evidence=dict(contract, identity=dict(ident, revision="5"))), "valid"
            )
        (self.root / "test.json").write_text("{}")
        with self.assertRaises(ValueError):
            self.value(row, "valid")

    def test_legacy_ledger_needs_fresh_evidence(self):
        (self.root / "state").mkdir()
        state = dict(
            gates={"1": 0},
            history=[
                dict(status="PASS", files={}, items=[dict(id="X", metric="x", status="PASS")])
            ],
        )
        project.refresh(self.root, state)
        self.assertEqual(state["summary"][0]["status"], "STALE")

    def test_joint_opening_is_piecewise(self):
        import joint

        c = sample("preload")
        r = joint.solve(c, self.root, self.root)
        self.assertAlmostEqual(r["minimum_clamp_N"], 2800)
        self.assertAlmostEqual(r["peak_MPa"], 296)
        c["max_load_N"] = 32000
        r = joint.solve(c, self.root, self.root)
        self.assertEqual(r["verification_failures"], 2)
        self.assertAlmostEqual(r["peak_MPa"], 640)

    @unittest.skipUnless(shutil.which("ccx"), "CalculiX")
    def test_nonlinear_contact_against_series_compliance(self):
        import joint

        r = joint.solve(sample("contact"), self.root, self.root)
        self.assertAlmostEqual(r["reference_N"], 100 * 0.001 / (10 / 200000 + 1 / 2e6))
        self.assertLess(abs(r["force_N"] / r["reference_N"] - 1), 0.01)
        self.assertEqual(r["verification_failures"], 0)

    @unittest.skipUnless(installed("cadquery"), "CAD profile")
    def test_rejected_drive_candidates_and_verified_stand(self):
        import mill

        c = sample("mill")
        r = mill.solve(c, self.root, self.root)
        self.assertEqual((r["solids"], r["attempts"], r["feasible_count"]), (6, 6, 1))
        self.assertEqual(r["selected"]["journal_mm"], 45)
        self.assertAlmostEqual(r["gap_mm"], 2.5)
        self.assertFalse(r["interference_mm3"])
        html = (self.root / "viewer.html").read_text(encoding="utf-8")
        self.assertIn("UpperLeft", html)
        self.assertNotIn("https://", html)
        c["allowable_MPa"] = 1
        f = self.folder("impossible")
        self.assertEqual(mill.solve(c, f, self.root)["status"], "NO_FEASIBLE_OPTION")
        self.assertFalse((f / "assembly.step").exists())

    def test_wireline_continuity_and_rejected_die(self):
        import wireline

        c = sample("wireline")
        r = wireline.solve(c, self.root, self.root)
        self.assertEqual(r["pass_count"], 6)
        for row in r["schedule"]:
            self.assertAlmostEqual(row["exit_mm"] ** 2 * row["exit_m_s"], 36)
            self.assertLessEqual(row["area_reduction"], 0.25)
        c["dies"] = c["dies"][-1:]
        self.assertEqual(wireline.solve(c, self.root, self.root)["status"], "NO_FEASIBLE_PATH")

    @unittest.skipUnless(installed("cadquery"), "CAD profile")
    def test_moving_pair_collision_and_unresolved_budget(self):
        import sweep, cadquery as cq

        for name, x in (("moving", 0), ("fixture", 17)):
            cq.Solid.makeBox(2, 2, 2, (x, 0, 0)).exportStep(str(self.root / (name + ".step")))
        c = sample("sweep")

        def check_status():
            return sweep.solve(c, self.root, self.root)["tests"][0]["status"]

        self.assertEqual(check_status(), "VIOLATION")
        c["max_evaluations"] = 3
        self.assertEqual(check_status(), "UNRESOLVED")
        c["bodies"][1]["poses"][1] = [40, 0, 0, 0]
        self.assertEqual(check_status(), "CLEAR")
        c["exclusions"] = [dict(pair=["Head", "Carriage"], reason="all")]
        with self.assertRaisesRegex(ValueError, "no active pairs"):
            check_status()

    @unittest.skipUnless(installed("mujoco"), "MuJoCo")
    def test_arm_ik_and_numerical_crosscheck(self):
        import robot

        c = sample("robot")
        r = robot.solve(c, self.root, self.root)
        self.assertEqual(r["verification_failures"], 0)
        self.assertLess(r["max_tip_error_m"], 1e-6)
        c["target_xz_m"] = [1, 0]
        with self.assertRaisesRegex(ValueError, "unreachable"):
            robot.solve(c, self.root, self.root)

    @unittest.skipUnless(installed("cadquery"), "CAD profile")
    def test_unchanged_volume_redesign(self):
        import change, cadquery as cq

        c = dict(
            component="P",
            old_revision="A",
            new_revision="B",
            request="Move bore",
            owner="Design",
            impacted_checks=["Assembly"],
            volume_tol_mm3=0.001,
            old_step="before.step",
            new_step="after.step",
        )
        for key, x in (("before", 5), ("after", 15)):
            p = cq.Solid.makeBox(20, 10, 5).cut(cq.Solid.makeCylinder(2, 7, (x, 5, -1)))
            p.exportStep(str(self.root / (key + ".step")))
        r = change.solve(c, self.root, self.root)
        self.assertAlmostEqual(r["changed_volume_mm3"], 40 * math.pi)
        self.assertEqual(r["verification_failures"], 1)
        c["new_step"] = "before.step"
        self.assertEqual(
            change.solve(c, self.folder("equal"), self.root)["verification_failures"], 0
        )

    @unittest.skipUnless(installed("cadquery"), "CAD profile")
    def test_bend_uses_tangent_lengths(self):
        import bending

        r = bending.solve(sample("bending"), self.root, self.root)
        self.assertAlmostEqual(r["flat_length_mm"], 80 + 1.9 * math.pi)
        self.assertAlmostEqual(r["flat_area_mm2"], 50 * r["flat_length_mm"])

    @unittest.skipUnless(installed("skimage"), "Implicit geometry profile")
    def test_gyroid_integral(self):
        import lattice

        r = lattice.solve(sample("lattice"), self.root, self.root)
        self.assertTrue(0.45 < r["solid_fraction"] < 0.5)
        self.assertEqual(r["shells"], 1)
        self.assertEqual(r["verification_failures"], 0)

    def test_planar_stock_reconciles(self):
        import stock

        r = stock.solve(sample("stock"), self.root, self.root)
        self.assertEqual(r["removed_mm3"], 5000)
        self.assertEqual(r["verification_failures"], 0)

    def test_condition_observes_speed_orders_and_timestamp_errors(self):
        import condition

        path = self.root / "accel.csv"
        with path.open("w") as f:
            f.write("time_s,acceleration_m_s2\n")
            for i in range(300):
                t = i / 100
                f.write(f"{t},{(i // 100 + 1) * math.sqrt(2) * math.cos(2 * math.pi * 5 * t)}\n")
        c = dict(
            file=path.name, rpm=300, window_samples=100, rms_limit_m_s2=2.5, basis="Analytical test"
        )
        r = condition.solve(c, self.root, self.root)
        self.assertAlmostEqual(r["readings"][-1]["order1_rms_m_s2"], 3)
        self.assertAlmostEqual(r["rms_growth_m_s3"], 1)
        self.assertEqual(r["verification_failures"], 1)
        path.write_text(path.read_text().replace("0.01,", "0.0,", 1))
        with self.assertRaises(ValueError):
            condition.solve(c, self.root, self.root)

    @unittest.skipUnless(shutil.which("iec2c") and os.environ.get("MATIEC_LIB"), "PLC profile")
    def test_offline_matrix_checks_fault_windows(self):
        import commission

        c = sample("commission")
        r = commission.solve(c, self.root, self.root)
        self.assertEqual(r["verification_failures"], 0)
        self.assertEqual(r["scenarios"][2]["first_alarm_scan"], 8)
        c["scenarios"] = c["scenarios"][::2]
        c["scenarios"][1]["alarm_window"] = [9, 10]
        self.assertEqual(
            commission.solve(c, self.folder("late"), self.root)["verification_failures"], 1
        )
