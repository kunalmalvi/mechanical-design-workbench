"""Cross-domain, adversarial and hand-checkable design studies. No connected equipment."""

import csv
import importlib.util
import math
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import dump, load, run, dependencies
import design, design_audit, identity, project, stepped_beam, units
from engineering_math import calc, qty, number, resolve

ASSETS = ROOT / "assets" / "cases"


def sample(k):
    return load(ASSETS / ("design-" + k + ".json"))


def profile(module):
    return importlib.util.find_spec(module) is not None


def ident(c):
    return {k: c[k] for k in design.IDENTITY.split()}


class Study(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def folder(self, k):
        p = self.root / k
        p.mkdir()
        return p

    def execute(self, source, key, engine=design):
        with patch.object(sys, "argv", [engine.__name__, str(source), str(self.root / key)]):
            run(engine.solve)
        return load(self.root / key / "result.json")

    def test_formula_controls_and_unit_conversion(self):
        self.assertAlmostEqual(
            number(calc("F / (pi * r**2)", dict(F=qty(2, "kN"), r=qty(5, "mm"))), "MPa"),
            2000 / (math.pi * 25),
        )
        self.assertAlmostEqual(number(calc("sin(angle)", {"angle": qty(30, "deg")}), "1"), 0.5)
        for expression in (
            "F + r",
            "__import__('os')",
            "F.magnitude",
            "F[0]",
            "10**200",
            "missing",
            "1/0",
        ):
            with self.assertRaises(ValueError):
                calc(expression, dict(F=qty(100, "N"), r=qty(5, "mm")))
        for key, declared in [
            ("rpm", "rad/s"),
            ("K_N_m", "m"),
            ("temperature_C", "K"),
            ("pressure_MPa", "Pa"),
        ]:
            with self.assertRaisesRegex(ValueError, "wrong input unit"):
                resolve({key: dict(calc="v", unit=declared)}, {"v": qty(1, declared)})
        self.assertEqual(units.unit_of("density_kg_m3", {}), "kg_m3")

    def test_no_feasible_design_or_permitted_code_execution(self):
        c = sample("thermal")
        c["screen"]["requirements"][0]["limit"] = 30
        r = design.solve(c, self.folder("rejected"), self.root)
        self.assertIsNone(r["selected"])
        self.assertEqual(r["verification_failures"], 1)
        self.assertFalse(list(self.root.rglob("*.step")))
        c["screen"]["analyses"][0]["solver"] = "batch"
        with self.assertRaisesRegex(ValueError, "unregistered"):
            design.validate(c)

    def test_thermal_rejects_hot_corner_and_uses_priority(self):
        c = sample("thermal")
        r = design.solve(c, self.folder("hot"), self.root)
        self.assertEqual(r["selected"]["parameters"]["conductance"], 2)
        self.assertEqual(len(r["screen_frontier"]), 3)
        self.assertLess(r["selected"]["metrics"]["hotspot"], 76)
        c["objectives"].reverse()
        self.assertEqual(
            design.solve(c, self.folder("cool"), self.root)["selected"]["parameters"]["conductance"], 5
        )

    def test_cold_flow_mesh_agreement(self):
        r = design.solve(sample("channel"), self.root, self.root)
        self.assertEqual(r["selected"]["parameters"]["height"], 10)
        self.assertLess(r["selected"]["metrics"]["flowError"], 0.001)

    def test_load_energy_balance(self):
        r = design.solve(sample("isolator"), self.root, self.root)
        self.assertEqual(r["selected"]["parameters"]["stiffness"], 40000)
        self.assertLess(r["selected"]["metrics"]["residual"], 1e-5)

    def test_loaded_beam_uniform_section_and_mode(self):
        L, b, d = 600, 200, 30
        E, rho, P = 200000, 7800, 500
        r = stepped_beam.stepped(L, 300, b, d, d, E, rho, P, 5)
        I = math.pi * d**4 / 64
        center = P * (8 * L**3 - 4 * L * b**2 + b**3) / (384 * E * I)
        hz = math.pi / (2 * L**2) * math.sqrt(E * I / (rho * 1e-12 * math.pi * d**2 / 4))
        self.assertAlmostEqual(r["center_mm"], center, places=7)
        self.assertAlmostEqual(r["mode_Hz"] / hz, 1, places=5)
        self.assertAlmostEqual(sum(r["reactions_N"]), P, places=5)

    def test_catalogue_policy_and_identity(self):
        c = sample("stand")
        self.assertEqual(len(list(design.combinations(c, ASSETS))), 44)
        self.assertEqual(
            dependencies(c, ASSETS, "design.py"), {(ASSETS / "design-sources.json").resolve()}
        )
        c["choices"][0]["basis"] = ["published"]
        with self.assertRaisesRegex(ValueError, "unapproved"):
            list(design.combinations(c, ASSETS))
        with self.assertRaisesRegex(ValueError, "mismatch"):
            identity.validate(dict(ident(c), solver="design.py", component="another"), c, "design.py")

    def test_frozen_measurement_and_changed_report(self):
        c = sample("thermal")
        (self.root / "state").mkdir()
        dump(self.root / project.REQ, dict(machine=c["machine"], revision=c["revision"]))
        path = self.root / "study.json"
        dump(path, c)
        locked = self.root / "locked.json"
        lock = identity.freeze(path, dict(ident(c), solver="design.py"), locked)
        r = self.execute(locked, "result")
        row = dict(
            metric="selected.metrics.hotspot", op="<=", unit="degC", topic="thermal", evidence=lock
        )

        def get():
            return project.case_value(
                self.root, row, dict(run="result"), lambda p: project.source(self.root, p)
            )

        self.assertEqual(get(), r["selected"]["metrics"]["hotspot"])
        row["metric"] = "baseline.worst_hotspot"
        with self.assertRaisesRegex(ValueError, "selected design"):
            get()
        row["metric"] = "selected.metrics.hotspot"
        (self.root / "result/report.html").write_text("modified", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "changed output"):
            get()

    def test_change_and_measurement_discrepancy(self):
        c = sample("thermal")
        src = self.root / "spec.json"
        dump(src, c)
        self.execute(src, "old")
        c["revision"] = "02"
        c["loads"]["hot"]["ambient"][0] = 44
        dump(src, c)
        self.execute(src, "new")
        spec = dict(ident(c), current="new")
        audit = self.root / "review.json"
        dump(audit, dict(spec, prior="old", reason="Higher ambient"))
        r = self.execute(audit, "delta", design_audit)
        self.assertGreater(r["change_count"], 1)
        self.assertEqual(r["status"], "REVIEW_REQUIRED")
        datum = self.root / "data.csv"
        with datum.open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(
                [*ident(c), "load", "id", "unit", "observed", "uncertainty", "instrument", "record"]
            )
            w.writerow(
                [*ident(c).values(), "hot", "hotspot", "degC", 95, 0.4, "simulation exercise", "R1"]
            )
        dump(
            audit,
            dict(
                spec,
                measurements_csv="data.csv",
                origin="exercise",
                basis="test only",
                limits=[dict(load="hot", id="hotspot", unit="degC", max_error=1)],
            ),
        )
        r = self.execute(audit, "compare", design_audit)
        self.assertEqual(r["failed_count"], 1)
        datum.write_text(datum.read_text().replace(",02,", ",01,"))
        with self.assertRaisesRegex(ValueError, "identity mismatch"):
            self.execute(audit, "wrong", design_audit)

    @unittest.skipUnless(profile("ezdxf"), "DXF profile")
    def test_cam_solver_defect_cannot_pass(self):
        c = sample("cam")
        r = design.solve(c, self.root, self.root)
        self.assertEqual(r["selected"]["parameters"]["radius"], 44)
        self.assertIn("pressure angle", r["baseline"]["reasons"])
        c["screen"]["analyses"][0]["case"]["rpm"]["unit"] = "rad/s"
        with self.assertRaisesRegex(ValueError, "wrong input unit"):
            design.solve(c, self.folder("bad"), self.root)

    @unittest.skipUnless(profile("cadquery"), "CAD profile")
    def test_cad_interference_forces_next_option(self):
        c = sample("fit")
        c["screen"]["requirements"][0]["limit"] = -1
        r = design.solve(c, self.root, self.root)
        self.assertIn("Rod/Sleeve", r["baseline"]["reasons"])
        self.assertEqual(r["selected"]["parameters"]["bore"], 20.02)
        self.assertGreater(r["selected"]["total_mass_kg"], 0)
        folder = self.root / r["selected"]["folder"] / "assembly"
        self.assertTrue(load(folder / "output.json")["mates"][0]["passed"])
        self.assertTrue((folder / "viewer.html").is_file())

    @unittest.skipUnless(profile("cadquery"), "CAD profile")
    def test_external_step_and_bad_blind_cut(self):
        import assembly
        import cadquery as cq

        ref = self.root / "part.step"
        cq.Solid.makeBox(10, 10, 10).exportStep(str(ref))
        c = sample("link")["assembly"]
        c["resources"] = {"source": "part.step"}
        features = [dict(shape="step", resource="source")]
        c["definitions"][0].update(features=features, source="generated cube")
        a = assembly.solve(c, self.folder("native"), self.root)
        self.assertTrue(a["profiles"]["Link"]["step_match"])
        self.assertEqual(dependencies(c, self.root, "assembly.py"), {ref})
        features.append(
            dict(shape="cylinder", diameter_mm=3, length_mm=5, at_mm=[5, 5, 6], action="cut")
        )
        with self.assertRaisesRegex(ValueError, "mismatch"):
            assembly.solve(c, self.folder("blind"), self.root)

    @unittest.skipUnless(profile("cadquery") and profile("gmsh"), "CAD and FEA profile")
    def test_generated_step_is_the_analysis_input(self):
        r = design.solve(sample("link"), self.root, self.root)
        self.assertEqual(r["selected"]["parameters"]["depth"], 10)
        d = self.root / r["selected"]["folder"]
        from caseio import sha

        for loadcase in ["service", "peak"]:
            v = load(d / "validation" / loadcase / "tetra/output.json")
            self.assertEqual(v["source_sha256"], sha(d / "assembly/parts/Tie.step"))
        self.assertLess(r["selected"]["metrics"]["stressAgreement"], 1e-6)

    @unittest.skipUnless(profile("cadquery"), "CAD profile")
    def test_system_redesign_and_reopened_dxf(self):
        c = sample("stand")
        r = design.solve(c, self.root, ASSETS)
        self.assertEqual(r["candidate_count"], 44)
        self.assertEqual(r["selected"]["parameters"]["span"], 148)
        self.assertGreater(r["baseline"]["worst_nominalBow"], 0.045)
        self.assertLess(r["selected"]["metrics"]["worstBow"], 0.045)
        self.assertIsNone(r["selected"]["total_mass_kg"])
        k = self.root / r["selected"]["folder"] / "assembly"
        a = load(k / "output.json")
        self.assertEqual(a["solids"], 31)
        self.assertEqual(a["verification_failures"], 0)
        self.assertEqual(a["profiles"]["Frame"]["pierce_count"], 7)
        self.assertTrue(a["profiles"]["Panel"]["step_match"])

    @unittest.skipUnless(shutil.which("iec2c") and os.getenv("MATIEC_LIB"), "offline PLC profile")
    def test_actuator_retries_failed_virtual_commissioning(self):
        r = design.solve(sample("actuator"), self.root, self.root)
        self.assertEqual(r["selected"]["parameters"]["flowGain"], 1)
        self.assertEqual(r["screen_pass_count"], 3)
        self.assertEqual(r["baseline"]["status"], "REJECTED")
        a = load(self.root / r["selected"]["folder"] / "validation/reference/faults/output.json")
        self.assertEqual([v["actual"] for v in a["scenarios"]], [0, 100, 2, 0])


if __name__ == "__main__":
    unittest.main()
