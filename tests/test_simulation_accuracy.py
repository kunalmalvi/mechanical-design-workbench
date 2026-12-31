"""Decision-level accuracy regressions with independent mechanics and range checks."""

from pathlib import Path
import sys
import math
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import load, dump, execute, sha
import design, runcheck, dynamics, variation, solver_records


def release(samples=301):
    return dict(
        M_kg=[[1]],
        C_Ns_m=[[0]],
        K_N_m=[[10000]],
        x0_m=[0],
        v0_m_s=[0.6],
        forces_s_N=[[0, 0], [math.pi / 5, 0]],
        samples=samples,
    )


def study(full=False):
    c = load(ROOT / "assets/cases/design-isolator.json")
    c["loads"] = {"release": {"mass": [1, "kg"]}}
    c["parameters"]["stiffness"] = ["N/m", 10000, 40000]
    c["screen"]["requirements"][0]["limit"] = 5.98
    a = c["screen"]["analyses"][0]["case"]
    a.update({k: v for k, v in release().items() if k not in ("M_kg", "K_N_m")})
    if not full:
        a["forces_s_N"][-1][0] = math.pi / 50
    return c


class Accuracy(unittest.TestCase):
    def setUp(self):
        td = TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.src = self.root / "case.json"
        self.out = self.root / "run"

    def run_case(self, c):
        dump(self.src, c)
        execute(design.solve, self.src, self.out)
        return runcheck.verify(
            self.src, self.out, pin=sha(self.out / "manifest.json"), details=True
        )

    def test_missed_peak_changes_choice_and_replays(self):
        c = study(True)
        self.assertEqual(c["screen"], load(ROOT / "assets/cases/design-peak.json")["screen"])
        r = self.run_case(c)
        self.assertEqual(r["selected"], "D0002")
        key = "search/D0001/screen/release/transient/"
        a = load(self.out / key / "output.json")
        self.assertLess(a["sampled_max_abs_x_m"][0], 0.00598)
        self.assertAlmostEqual(a["max_abs_x_m"][0], 0.006, places=11)
        self.assertAlmostEqual(a["max_abs_a_m_s2"][0], 60, places=7)
        self.assertEqual(a["analytical"]["method"], "free_linear_sdof")
        for name in ("peaks.csv", "integration.csv"):
            file = self.out / key / name
            original = file.read_bytes()
            file.write_bytes(original.splitlines(keepends=True)[0])
            manifest = load(self.out / "manifest.json")
            manifest["files_sha256"][key + name] = sha(file)
            dump(self.out / "manifest.json", manifest)
            with self.assertRaises(ValueError):
                runcheck.verify(self.src, self.out)
            file.write_bytes(original)
            manifest["files_sha256"][key + name] = sha(file)
            dump(self.out / "manifest.json", manifest)

    def test_close_limit_and_physical_allowance_block_fallback(self):
        c = study()
        c["screen"]["requirements"][0].update(
            expr="abs(2*motion)",
            limit=12.1,
            uncertainty=dict(bound=0.1, basis="Independent fixture allowance in mm"),
        )
        r = self.run_case(c)
        self.assertIsNone(r["selected"])
        self.assertIn("D0001", r["integrity"]["failed_candidates"])
        self.assertTrue(
            any(
                v["kind"] == "numerical" and v["id"] == "travel"
                for v in runcheck.rows(self.out / "model-checks.csv")
            )
        )

    def test_refinement_exhaustion_is_a_hold(self):
        c = study()
        c["screen"]["analyses"][0]["case"]["peak_control"] = dict(
            relative_tol=1e-16, max_refinements=1
        )
        r = self.run_case(c)
        self.assertIsNone(r["selected"])
        self.assertEqual(r["integrity"]["state"], "HOLD")

    def test_short_transient_and_force_corner(self):
        c = release(3) | dict(forces_s_N=[[0, 0], [0.001, 0]])
        r = dynamics.solve(c, self.root, None)
        self.assertAlmostEqual(r["max_abs_x_m"][0], 0.006 * math.sin(0.1), places=12)
        self.assertAlmostEqual(r["analytical"]["max_abs_x_m"], 0.006 * math.sin(0.1), places=12)
        c.update(K_N_m=[[0]], v0_m_s=[0], forces_s_N=[[0, 0], [0.13, 4], [0.2, 0], [1, 0]])
        r = dynamics.solve(c, self.root, None)
        self.assertAlmostEqual(r["max_abs_a_m_s2"][0], 4)
        self.assertAlmostEqual(r["max_abs_v_m_s"][0], 0.4)

    def test_narrow_resonance_and_singular_response(self):
        c = release(3) | dict(
            C_Ns_m=[[0.02]], frequency_response=dict(low_Hz=1, high_Hz=31, force_N=[2], points=9)
        )
        r = dynamics.solve(c, self.root, None)
        z = 0.02 / 200
        self.assertAlmostEqual(
            r["peak_frequency_Hz"][0], 100 * math.sqrt(1 - 2 * z * z) / (2 * math.pi), places=5
        )
        self.assertAlmostEqual(
            r["peak_harmonic_m"][0], 2 / (20000 * z * math.sqrt(1 - z * z)), places=6
        )
        self.assertEqual(r["verification_failures"], 0)
        solver_records.verify("dynamics", c, r, self.root)
        c["C_Ns_m"] = [[0]]
        self.assertEqual(dynamics.solve(c, self.root, None)["status"], "NUMERICALLY_UNRESOLVED")

    def test_adaptive_boxes_proof_witness_and_budget(self):
        c = dict(
            basis="Normalized sensitivity",
            inputs=dict(x=dict(low=0, nominal=0.1, high=1, unit="1")),
            responses=[dict(id="response", expr="x*(1-x)", unit="1", max=0.26)],
            refinement=dict(max_boxes=255),
        )

        def response():
            return variation.solve(c, None, None)["responses"]["response"]

        r = response()
        self.assertEqual(r["classification"], "BOUNDED")
        self.assertGreaterEqual(r["upper"], 0.25)
        self.assertLess(r["boxes"], 255)
        c["refinement"]["max_boxes"] = 3
        self.assertEqual(response()["classification"], "UNRESOLVED")
        c["responses"][0]["max"] = 0.249
        self.assertEqual(response()["classification"], "VIOLATION")
        self.assertTrue(response()["witness"])

    def test_output_resolution_and_independent_methods(self):
        for samples, method in ((3, "DOP853"), (301, "RK45"), (601, "Radau")):
            c = release(samples) | dict(method=method, forces_s_N=[[0, 0], [math.pi / 50, 0]])
            r = dynamics.solve(c, self.root, None)
            self.assertEqual(r["status"], "CONVERGED")
            self.assertAlmostEqual(r["max_abs_x_m"][0], 0.006, places=10)
            self.assertAlmostEqual(r["max_abs_v_m_s"][0], 0.6, places=8)
            self.assertEqual(len(runcheck.rows(self.root / "response.csv")), samples)

    def test_coupled_off_diagonal_and_cubic(self):
        c = dict(
            M_kg=[[2, 1], [1, 2]],
            C_Ns_m=[[0, 0], [0, 0]],
            K_N_m=[[20, -10], [-10, 20]],
            x0_m=[0, 0],
            v0_m_s=[1, -1],
            forces_s_N=[[0, 0, 0], [1, 0, 0]],
            samples=3,
        )
        r = dynamics.solve(c, self.root, None)
        self.assertEqual(r["status"], "CONVERGED")
        for x in r["max_abs_x_m"]:
            self.assertAlmostEqual(x, 1 / math.sqrt(30), places=9)
        d = release(7) | dict(K_N_m=[[0]], cubic_N_m3=[1e8], forces_s_N=[[0, 0], [0.1, 0]])
        r = dynamics.solve(d, self.root, None)
        self.assertAlmostEqual(r["max_abs_x_m"][0], (2 * 0.6**2 / 1e8) ** 0.25, places=9)
        self.assertIsNone(r["analytical"])

    def test_peak_capacity_ambiguity(self):
        c = study()
        c["screen"]["analyses"][0]["capacities"] = {
            "max_abs_v_m_s.0": dict(unit="m/s", basis="Numerical exercise", limit=0.6)
        }
        r = self.run_case(c)
        self.assertIsNone(r["selected"])
        self.assertEqual(r["integrity"]["state"], "HOLD")

    def test_objective_overlap_prevents_ranking(self):
        c = study()
        c["parameters"]["stiffness"] = ["N/m", 40000, 40000.0001]
        c["objectives"] = [dict(id="smallest", expr="motion", unit="mm", sense="min")]
        r = self.run_case(c)
        self.assertIsNone(r["selected"])
        self.assertEqual(r["integrity"]["ranking"]["state"], "AMBIGUOUS")

    def test_mesh_changes_matter_at_the_limit(self):
        c = load(ROOT / "assets/cases/design-channel.json")
        c["parameters"]["height"] = ["mm", 10]
        c["validation"]["analyses"][0]["case"]["require_contraction"] = True
        c["validation"]["requirements"][0]["limit"] = 11.37
        r = self.run_case(c)
        self.assertIsNone(r["selected"])
        self.assertEqual(r["integrity"]["state"], "HOLD")
        mesh = load(self.out / "search/D0001/validation/cold/mesh/output.json")
        self.assertGreater(mesh["numerical_allowances"]["final.bulk_velocity_m_s"], 0)

    def test_reject_invalid_controls_and_diagnostic_aliases(self):
        for kw in (
            dict(peak_control=dict(max_refinements=True)),
            dict(peak_control=dict(relative_tol=-1)),
            dict(frequency_response=dict(low_Hz=3, high_Hz=1, force_N=[1])),
            dict(frequency_response=dict(low_Hz=1, high_Hz=3, force_N=[1]), cubic_N_m3=[2]),
        ):
            with self.assertRaises(ValueError):
                dynamics.solve(
                    release() | kw | dict(forces_s_N=[[0, 0], [0.001, 0]]), self.root, None
                )
        for metric in ("sampled_max_abs_x_m.0", "max_abs_x_m.00", "analytical.max_abs_x_m"):
            a = study()["screen"]["analyses"][0]
            a.update(case=release(), read=dict(travel=[metric, "m"]))
            with self.assertRaises(ValueError):
                design.analysis_inputs(a, {}, None)

    def test_exact_decimal_interval_and_nonzero_offset(self):
        spec = dict(
            basis="Decimal response",
            inputs=dict(x=dict(unit="1", low=0, high=1, nominal=0)),
            responses=[dict(id="out", unit="1", expr="x+0.00000000000000001", max=1)],
            refinement={},
        )
        self.assertEqual(
            variation.solve(spec, None, None)["responses"]["out"]["classification"], "VIOLATION"
        )
        spec["responses"][0]["expr"] = "x*1.00000000000000001"
        self.assertEqual(
            variation.solve(spec, None, None)["responses"]["out"]["classification"], "VIOLATION"
        )

    def test_adaptive_range_unresolved_stops_design(self):
        c = load(ROOT / "assets/cases/design-spring.json")
        v = c["validation"]["analyses"][0]["case"]
        v["refinement"] = dict(max_boxes=3)
        v["responses"].append(dict(id="cancellation", expr="coil-coil", unit="mm", max=0.001))
        r = self.run_case(c)
        self.assertEqual(r["integrity"]["state"], "HOLD")
        self.assertIsNone(r["selected"])
        self.assertIn(
            "UNRESOLVED_RANGE", (self.out / "model-checks.csv").read_text(encoding="utf-8-sig")
        )

    def test_undamped_pole_stops_design_without_binding_invalid_amplitudes(self):
        c = study()
        a = c["screen"]["analyses"][0]
        a["case"].update(frequency_response=dict(low_Hz=15, high_Hz=17, force_N=[1], points=7))
        a["read"]["forced"] = ["peak_harmonic_m.0", "m"]
        c["screen"]["requirements"].append(
            dict(id="forcedMotion", expr="forced", unit="mm", op="<=", limit=20)
        )
        r = self.run_case(c)
        self.assertIsNone(r["selected"])
        self.assertIn("D0001", r["integrity"]["failed_candidates"])
        folder = self.out / "search/D0001/screen/release/transient"
        self.assertIsNone(load(folder / "output.json")["peak_harmonic_m"])

    def test_flow_and_solid_refinement_policy_is_explicit(self):
        import convergence

        spec = load(ROOT / "assets/cases/bar.json")
        with self.assertRaisesRegex(ValueError, "boundary_limits"):
            convergence.solve(spec | dict(require_contraction=True), self.root, self.root)
        with self.assertRaisesRegex(ValueError, "boolean"):
            convergence.solve(spec | dict(require_contraction=1), self.root, self.root)
