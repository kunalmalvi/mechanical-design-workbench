"""Fixed-free member analysis, signed stress histories and external solver replay."""

import importlib.util
import math
from types import SimpleNamespace
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import load, execute, sha, dump
import design, runcheck
import member, member_fea, structural, solver_records, numerical, acceptance
from engineering_math import resolve

SRC = ROOT / "assets/cases/design-member.json"


class MemberTests(unittest.TestCase):
    def test_member_in_design_registry(self):
        design.validate(load(SRC))

    def test_uncompressed_biaxial_response(self):
        import member

        case = dict(
            basis="independent nominal cantilever",
            length_mm=600,
            width_mm=18,
            depth_mm=12,
            E_MPa=200000,
            proportional_MPa=210,
            yield_MPa=270,
            factor=1.5,
            Kt=1.4,
            Kts=1.2,
            max_slope_rad=0.06,
            history_N=[[0, 20, -30]],
        )
        r = member.solve(case, None, None)
        self.assertAlmostEqual(
            r["max_lateral_mm"],
            ((20 * 600**3 / (3 * 200000 * 5832)) ** 2 + (30 * 600**3 / (3 * 200000 * 2592)) ** 2)
            ** 0.5,
        )
        self.assertAlmostEqual(r["peak_normal_MPa"], 1.4 * (12000 * 9 / 5832 + 18000 * 6 / 2592))

    def case(self, **updates):
        c = dict(
            basis="test cantilever",
            length_mm=600,
            width_mm=18,
            depth_mm=12,
            E_MPa=200000,
            proportional_MPa=210,
            yield_MPa=270,
            factor=1.5,
            Kt=1.4,
            Kts=1.2,
            max_slope_rad=0.06,
            history_N=[[0, 20, -30]],
        )
        return {**c, **updates}

    def spec(self, **updates):
        f = dict(
            basis="test amplitudes",
            Kf=1,
            ultimate_MPa=500,
            repeats=10,
            damage_limit=1,
            curve_MPa_cycles=[[50, 1e6], [100, 1e5], [200, 1e4]],
        )
        return {**f, **updates}

    def test_individual_loads_pass_combination_fails(self):
        for force, failures in [
            ([0, 20, 0], []),
            ([0, 0, -30], []),
            ([0, 20, -30], ["yield_ratio"]),
        ]:
            c = self.case(proportional_MPa=90, yield_MPa=100, history_N=[force])
            result = member.solve(c, None, None)
            self.assertEqual(result["failed"], failures)
            self.assertEqual(bool(acceptance.verdict("member", c, result)), bool(failures))

    def test_axial_force_changes_displacement_and_equilibrium(self):
        y = member.axis(1, 0, 1, 1)
        self.assertEqual(y, (1 / 3, 0.5, 1, 1))
        for magnitude in (1e-7, 1e-4, 1):
            for sign in (1, -1):
                p = sign * magnitude
                u, s, m, v = member.axis(1, p, 1, 1)
                self.assertAlmostEqual(m, 1 + p * u)
                self.assertGreater(sign * (u - y[0]), 0)
                self.assertGreater(sign * (s - y[1]), 0)
                self.assertAlmostEqual(v, max(1, 1 + p * s))
        self.assertAlmostEqual(member.axis(1, 1, 1, 1)[2], math.tan(1))
        self.assertAlmostEqual(member.axis(1, -1, 1, 1)[2], math.tanh(1))

    def test_tensile_and_compressive_critical_load_domain(self):
        p = math.pi**2 * 200000 * 2592 / 1200**2
        for load in (-p, -2 * p, p):
            c = self.case(history_N=[[load, 0, 1]], factor=1)
            r = member.solve(c, None, None)
            self.assertAlmostEqual(r["critical_N"], p)
            self.assertEqual("max_lateral_mm" in r, load > 0)
            self.assertEqual(bool(acceptance.verdict("member", c, r)), load < 0)

    def test_stocky_column_outside_elastic_buckling(self):
        c = self.case(length_mm=40, history_N=[[-1, 0, 0]])
        r = member.solve(c, None, None)
        self.assertEqual(r["failed"], ["elastic_range_ratio"])
        self.assertNotIn("max_lateral_mm", r)
        member.validate_checks(c, r)

    def test_slope_or_elastic_violation_stops_fatigue_and_fea(self):
        spec = load(SRC)["validation"]["analyses"][0]["case"]
        for change in (dict(max_slope_rad=0.001), dict(proportional_MPa=50)):
            c = self.case(
                history_N=[[0, 0, 0], [0, 20, -30], [0, 0, 0]],
                fatigue=self.spec(),
                fea=spec["fea"],
                **change,
            )
            with TemporaryDirectory() as tmp:
                r = member.solve(c, Path(tmp), None)
            self.assertEqual((r["fea_status"], r["fatigue_status"]), ("BLOCKED", "BLOCKED"))
            self.assertTrue(acceptance.verdict("member", c, r))

    def test_geometry_filled_box_only(self):
        box = dict(
            bounds_mm=[[15, 10, -1], [615, 28, 11]],
            face_types={"PLANE": 6},
            volume_mm3=600 * 18 * 12,
        )

        def bind(part, **kw):
            return member.bind(dict(occurrence="test", **kw), dict(parts=dict(test=part)))

        self.assertEqual(bind(box), dict(length_mm=600, width_mm=18, depth_mm=12))
        for bad in (
            dict(volume_mm3=8000),
            dict(face_types={"PLANE": 7}),
            dict(bounds_mm=[[0, 0, 0], [18, 12, 602]]),
        ):
            with self.assertRaises(ValueError):
                bind({**box, **bad})
        with self.assertRaises(ValueError):
            bind(box, width_mm=18)

    def test_member_input_and_metric_units(self):
        for target in ("history_N", "curve_MPa_cycles", "Kts", "damage_limit"):
            v = dict(calc="1", unit="s")
            with self.assertRaises(ValueError):
                resolve({target: [[v, 1]]}, {})
        with self.assertRaises(ValueError):
            design.analysis_inputs(
                dict(
                    solver="member",
                    id="test",
                    case=self.case(),
                    read={"x": ["fea_levels.0.tip_y_mm", "mm"]},
                ),
                {},
                None,
            )
        with self.assertRaises(ValueError):
            design.bind_results(dict(read={"x": ["max_damage", "N"]}), {"max_damage": 0.5}, {})

    def test_finite_rainflow_exact_cycles_and_no_rounding(self):
        spec = self.spec()
        data = member.fatigue([-100, 100, -100], "x", 1, spec, spec["curve_MPa_cycles"])
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["cycles"], 10)
        self.assertAlmostEqual(data[0]["damage"], 0.0001)

    def test_carryover_matches_independent_ungrouped_history(self):
        stress = [0, 110, -80, 40, -20, 0]
        f = self.spec(repeats=7, curve_MPa_cycles=[[1, 1e8], [120, 3e4], [200, 1e4]])
        rows = member.fatigue(stress, "x", 1, f, f["curve_MPa_cycles"])
        with TemporaryDirectory() as tmp:
            ref = structural.solve(
                dict(
                    model="fatigue",
                    stress_MPa=stress,
                    **{k: f[k] for k in ("repeats", "curve_MPa_cycles", "ultimate_MPa", "basis")},
                ),
                Path(tmp),
                None,
            )
        self.assertEqual(sum(v["cycles"] for v in rows), ref["cycles"])
        self.assertAlmostEqual(math.fsum(v["damage"] for v in rows), ref["damage"], places=14)
        self.assertTrue(any(v["half_cycles"] for v in rows))

    def test_mean_stress_and_amplitude_concentrations(self):
        f = self.spec(Kf=1.2)
        for mean in (-50, 50):
            seq = [mean - 75, mean + 75, mean - 75]
            rows = member.fatigue(seq, "x", 2, f, f["curve_MPa_cycles"])
            self.assertEqual(rows[0]["local_mean_MPa"], 2 * mean)
            self.assertAlmostEqual(rows[0]["corrected_amplitude_MPa"], 112.5 if mean > 0 else 90)

    def test_signed_corner_identity_under_reversal(self):
        f = self.spec(curve_MPa_cycles=[[5, 1e8], [100, 1e5]])
        c = self.case(history_N=[[0, 0, -30], [0, 0, 30], [0, 0, -30]], fatigue=f)
        r = member.solve(c, None, None)
        self.assertEqual(len(r["corners"]), 4)
        for site in r["corners"]:
            self.assertEqual(site["cycles"], 10)
            self.assertAlmostEqual(site["maximum_MPa"], 30 * 600 * 6 / 2592)
            self.assertAlmostEqual(site["maximum_MPa"], -site["minimum_MPa"])
        self.assertEqual(r["max_damage"], r["corners"][0]["damage"])
        member.validate_checks(c, r)

    def test_bounds_and_extrapolation_policy(self):
        f = self.spec()
        for amp in (10, 220):
            with self.assertRaisesRegex(ValueError, "outside S-N"):
                member.fatigue([-amp, amp, -amp], "x", 1, f, f["curve_MPa_cycles"])
        f["below_curve"] = "bound"
        row = member.fatigue([-10, 10, -10], "x", 1, f, f["curve_MPa_cycles"])[0]
        self.assertTrue(row["below_curve_bound"])
        self.assertEqual(row["life_cycles"], 1e6)
        with self.assertRaises(ValueError):
            member.fatigue([-210, 210, -210], "x", 1, f, f["curve_MPa_cycles"])

    def test_invalid_histories_and_material_parameters(self):
        c = self.case(history_N=[[0, 1, 0], [0, 0, 0], [0, 1, 0]], fatigue=self.spec())
        for bad in (
            dict(history_N=[[0, 1, 0], [0, 0, 0], [1, 1, 0]]),
            dict(history_N=[[0, 1]]),
            dict(Kt=0.5),
            dict(yield_MPa=150),
            dict(max_slope_rad=1),
            dict(factor=True),
            dict(E_MPa=float("inf")),
            *(
                dict(fatigue=self.spec(**m))
                for m in (
                    dict(repeats=1100000),
                    dict(damage_limit=0),
                    dict(Kf=1.5),
                    dict(curve_MPa_cycles=[[1, 1], [2, 2]]),
                    dict(ultimate_MPa=200),
                )
            ),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                member.validate({**c, **bad})

    def test_unresolved_mesh_and_stability_allowance(self):
        log = SimpleNamespace(model_checks=[])
        g = numerical.Guard(log, "D0001", "validation", "duty", False)
        a = dict(id="check", case={}, solver="member", read={"tip": ["max_lateral_mm", "mm"]})
        g.adapter(
            a,
            dict(
                fea_status="UNRESOLVED",
                failed=["fea_change_ratio"],
                buckling_ratio=0.99,
                numerical_allowances={"max_lateral_mm": 0.3, "buckling_ratio": 0.02},
            ),
            [],
        )
        self.assertEqual(
            [r["reason"] for r in log.model_checks],
            ["NUMERICALLY_UNRESOLVED", "NUMERICAL_LIMIT_OVERLAP"],
        )
        self.assertEqual(g.errors["tip"], 0.3)

    def test_gate_summary_cannot_disagree(self):
        c = self.case()
        r = member.solve(c, None, None)
        for change in (
            dict(checks=r["checks"][:-1]),
            dict(fea_status="AGREED"),
            dict(yield_ratio=0),
        ):
            with self.assertRaises(ValueError):
                acceptance.verdict("member", c, {**r, **change})

    def test_no_fea_on_missing_solver_or_bad_mesh_request(self):
        from unittest.mock import patch

        spec = load(SRC)["validation"]["analyses"][0]["case"]["fea"]
        for levels in ([12], [12, 12], [12, 8], [1, 12], [10, True]):
            with self.assertRaises(ValueError):
                member_fea.validate({**spec, "elements": levels})
        with (
            patch("shutil.which", return_value=None),
            TemporaryDirectory() as tmp,
            self.assertRaisesRegex(ValueError, "ccx required"),
        ):
            member.solve(self.case(fea=spec), Path(tmp), None)

    def test_step_and_increment_formats(self):
        prefix = "   S T E P       1\n\n"
        eigen = "B U C K L I N G   F A C T O R   O U T P U T\n MODE NO BUCKLING\n FACTOR\n 1 12.3\n 2 31.2"
        head = "displacements (vx,vy,vz) for set TIP and time "
        a = head + "0.5\n25 0.0 0.1 0.2\n"
        b = head + "1.0\n25 -0.1 0.2 0.4\n"
        numbered = prefix + "INCREMENT 1\n" + a + "INCREMENT 2\n" + b
        for data in (eigen, prefix + eigen):
            self.assertEqual(member_fea.parse(data, 12, "eigen"), 12.3)
        for data in (a + b, numbered):
            self.assertEqual(member_fea.parse(data, 12, "tip"), [-0.1, 0.2, 0.4])
        for data in (
            prefix + b,
            numbered.replace("INCREMENT 2", "INCREMENT 3"),
            numbered.replace("INCREMENT 1", "INCREMENT 2"),
            numbered.replace("S T E P       1", "S T E P 2"),
            numbered.replace("INCREMENT 2", ""),
            prefix + prefix + a + b,
        ):
            with self.assertRaises(ValueError):
                member_fea.parse(data, 12, "tip")

    def test_reject_partial_or_ambiguous_solver_data(self):
        head = "displacements (vx,vy,vz) for set TIP and time "
        for text in (
            head + "0.5\n25 1 2 3",
            head + "1\n24 1 2 3",
            head + "1\n25 1 NaN 3",
            (head + "1\n25 1 2 3\n") * 2,
        ):
            with self.assertRaises(ValueError):
                member_fea.parse(text, 12, "tip")
        for data in ("1 -1\n2 2", "1 1", "1 2\n1 3", "1 1\n2 inf"):
            with self.assertRaises(ValueError):
                member_fea.parse(
                    "BUCKLINGFACTOROUTPUT\nMODE NO BUCKLING\nFACTOR\n" + data, 12, "eigen"
                )


@unittest.skipUnless(
    shutil.which("ccx") and importlib.util.find_spec("cadquery"), "engineering profile"
)
class MemberEngineering(unittest.TestCase):
    def test_recorded_selection_and_native_artifacts(self):
        with TemporaryDirectory() as tmp:
            c = load(SRC)
            c["parameters"]["depth"] = ["mm", 12, 13]
            f = c["validation"]["analyses"][0]["case"]["fatigue"]
            f.update(repeats=500, damage_limit=0.0032)
            src = Path(tmp) / "study.json"
            dump(src, c)
            out = Path(tmp) / "study"
            execute(design.solve, src, out)
            reviewed = runcheck.verify(src, out, pin=sha(out / "manifest.json"), details=True)
            self.assertEqual(reviewed["selected"], "D0002")
            self.assertIn("damage_ratio", runcheck.rows(out / "candidates.csv")[0]["reasons"])
            for file in (
                "member_cycles.csv",
                "member_fea.csv",
                "tip_02.inp",
                "eigen_01.dat",
                "member_solver.json",
            ):
                self.assertTrue(
                    any(v.endswith("/" + file) for v in reviewed["details"]["analyses"].values())
                )
            self.assertIn("Fatigue damage by root corner", (out / "report.html").read_text())
            path = out / "search/D0002/validation/duty/dutyCheck"
            params = load(path / "input.json")
            r = load(path / "output.json")
            self.assertEqual(r["fea_status"], "AGREED")
            self.assertAlmostEqual(r["max_lateral_mm"], 4.38923, places=4)
            self.assertLess(r["fea_levels"][-1]["tip_error_ratio"], 0.025)
            self.assertLess(r["fea_levels"][-1]["buckling_error_ratio"], 0.025)
            for leaf in (
                "tip_02.inp",
                "tip_01.dat",
                "eigen_02.dat",
                "member_cycles.csv",
                "member_fea.csv",
                "tip_02.log",
            ):
                p = path / leaf
                original = p.read_bytes()
                p.write_bytes(original + (b"\n*WARNING" if leaf.endswith(".log") else b"\n0,0"))
                with self.subTest(leaf=leaf), self.assertRaises(ValueError):
                    solver_records.verify("member", params, r, path)
                p.write_bytes(original)

    def test_refuse_false_agreement_under_tight_mesh_limits(self):
        c = MemberTests().case()
        c["fea"] = load(SRC)["validation"]["analyses"][0]["case"]["fea"]
        c["fea"].update(max_error_ratio=1e-6, max_change_ratio=1e-6)
        with TemporaryDirectory() as tmp:
            r = member.solve(c, Path(tmp), None)
            self.assertEqual(r["failed"], ["fea_error_ratio", "fea_change_ratio"])
            self.assertEqual(r["fea_status"], "UNRESOLVED")
            self.assertTrue(acceptance.verdict("member", c, r))
            solver_records.verify("member", c, r, Path(tmp))
