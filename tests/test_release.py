"""Independent benchmarks and regression checks. Never connect these tests to live hardware."""

import importlib.util
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import load, dump
import project, units, quality, production, topology, fault, toolpath, lifecycle, convergence, multibody, structural


def available(name):
    return importlib.util.find_spec(name) is not None


def sample(name):
    return load(ROOT / "assets" / "cases" / (name + ".json"))


class Benchmarks(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)

    def solve(self, runner, case):
        folder = self.base / runner.__name__
        folder.mkdir(exist_ok=True)
        return runner.solve(case, folder, ROOT / "assets" / "cases")

    def test_stale_trace_invalidates_decision(self):
        root = self.base / "case"
        spec = dict(machine="Software fixture", revision="T", basis="Regression", checks=[])
        for _, tags in project.STAGES:
            for tag in tags.split():
                row = dict(id=tag, topic=tag, criterion="Regression " + tag, basis="Software test")
                if tag in ("controls", "bom", "dfx_review"):
                    row.update(
                        metric={
                            "controls": "mismatch_count",
                            "bom": "issue_count",
                            "dfx_review": "unresolved_count",
                        }[tag],
                        unit="count",
                        op="==",
                        limit=0,
                    )
                spec["checks"].append(row)
        prep = self.base / "inputs"
        prep.mkdir()
        for f in ("expected.csv", "record.csv"):
            (prep / f).write_text("scenario,scan,Run\nStop,0,0\n")
        dump(prep / "source.json", dict(expected="expected.csv", observed="record.csv"))
        from identity import freeze

        lock = freeze(
            prep / "source.json",
            dict(
                machine=spec["machine"],
                revision="T",
                component="PLC",
                component_revision="1",
                configuration="Trace",
                solver="plc_trace.py",
            ),
            prep / "test.json",
        )
        next(r for r in spec["checks"] if r["topic"] == "controls")["evidence"] = lock
        project.start(root, spec)
        shutil.copytree(prep, root, dirs_exist_ok=True)
        subprocess.run(
            [sys.executable, str(ROOT / "scripts/plc_trace.py"), "test.json", "trace"],
            check=True,
            cwd=root,
            capture_output=True,
            timeout=90,
        )
        self.assertEqual(len(load(root / "trace/manifest.json")["inputs_sha256"]), 2)
        (root / "fixture.txt").write_text("Software-only gate fixture")
        dump(root / "state/standard_catalog_db.json", {"fixture": True})
        dump(root / project.STAGES[2][0] / "master_params.json", {"fixture": True})
        state = load(root / project.STATE)
        for i, (_, tags) in enumerate(project.STAGES[:5], 1):
            e = {
                k: dict(decision="PASS", note="Software fixture", files=["fixture.txt"])
                for k in tags.split()
            }
            if i == 5:
                e["controls"] = {"run": "trace"}
            project.submit(root, state, spec, i, e)
            project.refresh(root, state)
        self.assertEqual(state["summary"][4]["status"], "PASS")
        (root / "record.csv").write_text("scenario,scan,Run\nStop,0,1\n")
        project.refresh(root, state)
        self.assertEqual(state["summary"][4]["status"], "STALE")
        self.assertEqual(state["next_gate"], 5)

    def test_convert_and_reject_incompatible_units(self):
        self.assertAlmostEqual(
            units.gate_value(dict(metric="stress_MPa", unit="Pa"), {}, 2), 2000000.0
        )
        with self.assertRaises(ValueError):
            units.gate_value(dict(metric="stress_MPa", unit="mm"), {}, 5)
        with self.assertRaises(ValueError):
            units.gate_value(dict(metric="unit_cost", unit="EUR"), {"currency": "INR"}, 5)

    def test_repeated_fault_event(self):
        r = self.solve(fault, sample("fault"))
        self.assertAlmostEqual(r["top_event_probability"], 0.02 + 0.98 * 0.01)
        self.assertAlmostEqual(math.prod(r["series_targets"].values()), 0.99)
        self.assertEqual(len(r["minimal_cut_sets"]), 2)

    def test_balanced_grr(self):
        r = self.solve(quality, sample("quality"))
        self.assertAlmostEqual(
            r["grr_sd"], math.sqrt(0.0002 + 0.00005)
        )  # repeatability plus operator variance
        self.assertEqual(r["parts"], 2)

    def test_spc_signal(self):
        (self.base / "sample.csv").write_text("group,value\nA,9\nA,11\nB,14\nB,16\n")
        c = dict(
            model="spc",
            measurements_csv="sample.csv",
            basis="Software test",
            unit="mm",
            baseline_mean=10,
            baseline_sigma=1,
            range_limits=[0, 4],
        )
        self.assertEqual(quality.solve(c, self.base, self.base)["signal_count"], 1)

    def test_no_unsubstantiated_quality_closure(self):
        r = self.solve(lifecycle, sample("lifecycle"))
        self.assertIn("P1", r["findings"])
        self.assertIn("missing:validation", r["findings"])

    def test_fatigue_exact_count(self):
        r = self.solve(structural, sample("fatigue"))
        self.assertAlmostEqual(r["damage"], 10 / 100000)

    def test_production_cycle_and_drain(self):
        r = self.solve(production, sample("production"))
        self.assertAlmostEqual(r["mean_accepted_per_h"], 36000 / 310)

    def test_joint_energy_closure(self):
        r = self.solve(multibody, sample("multibody"))
        self.assertLess(r["energy_closure_J"], 1e-6)
        self.assertGreater(r["dissipated_J"], 0)

    def test_cam_fixture_collision(self):
        c = sample("toolpath")
        self.assertEqual(self.solve(toolpath, c)["verification_failures"], 0)
        c["fixtures_mm"] = [[[45, 0, -5], [60, 50, 10]]]
        self.assertGreater(self.solve(toolpath, c)["verification_failures"], 0)

    def test_flow_refinement(self):
        r = self.solve(convergence, sample("flow"))
        self.assertEqual(r["verification_failures"], 0)
        errors = [item["reference_error"] for item in r["history"]["bulk_velocity_m_s"]]
        self.assertAlmostEqual(errors[0] / errors[1], 4.0, places=4)

    def test_topology_reduction_and_volume(self):
        r = self.solve(topology, sample("top"))
        self.assertEqual(r["verification_failures"], 0)
        self.assertLess(r["compliance_Nmm"], r["initial_compliance_Nmm"])
        self.assertAlmostEqual(r["fraction"], 0.5, places=5)

    @unittest.skipUnless(available("cadquery"), "requires CAD profile")
    def test_roundtrip_geometry_and_path(self):
        import align, cad, cadquery as cq, motion

        original = cq.Workplane("XY").box(20, 10, 4).val()
        for bad in (original.translate((50, 0, 0)), cq.Workplane("XY").box(10, 10, 8).val()):
            bad.exportStep(str(self.base / "bad.step"))
            with self.assertRaises(ValueError):
                cad.verify(self.base / "bad.step", dict(reference=original))
        body = cq.Solid.makeBox(2, 2, 2)
        body.exportStep(str(self.base / "moving.step"))
        body.translate((17, 0, 0)).exportStep(str(self.base / "fixture.step"))
        placement = sample("align")
        fit = align.solve(placement, self.base, self.base)
        self.assertAlmostEqual(fit["translation_mm"][0], 1.0)
        self.assertAlmostEqual(fit["rotation"][1, 0], 1.0)
        self.assertLess(max(fit["datum_residuals_mm"]), 1e-10)
        placement["local_mm"][2] = [5, 0, 0]
        with self.assertRaisesRegex(ValueError, "degenerate"):
            align.solve(placement, self.base, self.base)
        c = sample("motion")
        self.assertEqual(motion.solve(c, self.base, self.base)["status"], "CLEARANCE_VIOLATION")
        c["travel_mm"] = [0, 30, 0]
        self.assertEqual(motion.solve(c, self.base, self.base)["status"], "BOUNDED_CLEAR")

    @unittest.skipUnless(
        available("openmdao") and available("SALib"), "requires optimization profile"
    )
    def test_sizing_and_sensitivity(self):
        import optimize

        r = self.solve(optimize, sample("beam"))
        self.assertAlmostEqual(r["optimized_height_mm"], r["analytical_height_mm"], places=5)
        self.assertEqual(len(r["tip_sensitivity"]), 5)

    @unittest.skipUnless(
        available("cadquery") and (available("gmsh") or shutil.which("gmsh")),
        "requires CAD and Gmsh",
    )
    def test_axial_bar(self):
        import cadquery as cq

        cq.Solid.makeBox(60, 10, 10).exportStep(str(self.base / "bar.step"))
        r = convergence.solve(sample("bar"), self.base, self.base)
        self.assertEqual(r["verification_failures"], 0)
        self.assertAlmostEqual(r["final"]["peak_gauss_vm_MPa"], 10, places=5)
        if available("pyvista"):
            c = sample("field")
            c["file"] = "grid_01/field.vtk"
            self.assertAlmostEqual(
                structural.solve(c, self.base, self.base)["maximum"], 10, places=5
            )

    @unittest.skipUnless(shutil.which("ccx"), "requires CalculiX")
    def test_column_and_coupon(self):
        for mode in ("column", "coupon"):
            folder = self.base / mode
            folder.mkdir()
            r = structural.solve(sample(mode), folder, self.base)
            if mode == "column":
                self.assertLess(r["relative_error"], 0.01)
            else:
                self.assertGreater(r["peak_plastic_strain"], 0.003)

    @unittest.skipUnless(shutil.which("iec2c") and os.environ.get("MATIEC_LIB"), "requires MatIEC")
    def test_plc_conflict(self):
        import plc

        ports = [
            "PermitOK",
            "StartReq",
            "StopReq",
            "ResetReq",
            "DeviceFault",
            "In_AtEnd",
            "Cmd_Feed",
        ]
        tags = [
            dict(
                name=k,
                description=k,
                kind="DO" if k.startswith("Cmd_") else "DI",
                active_high=True,
                byte=0,
                bit=1 if k == "StopReq" else i,
            )
            for i, k in enumerate(ports)
        ]
        r = self.solve(
            plc,
            dict(
                scan_ms=10,
                compile="required",
                steps=[dict(name="Feed", feedback="AtEnd", outputs=["Feed"], timeout_ms=100)],
                bindings={k: k for k in ports},
                tags=tags,
            ),
        )
        self.assertEqual(r["logic_status"], "HOST_MATCH")
        self.assertGreater(r["verification_failures"], 0)
        self.assertEqual(r["status"], "IO_REVIEW_REQUIRED")

    @unittest.skipUnless(shutil.which("iec2c") and os.environ.get("MATIEC_LIB"), "requires MatIEC")
    def test_closed_loop_and_faults(self):
        import twin

        for key, event, alarm in [
            ("normal", {}, 0),
            ("blocked", {"blocked_supply": 0}, 100),
            ("trip", {"drop_permit": 8}, 2),
        ]:
            folder = self.base / key
            folder.mkdir()
            r = twin.solve(
                dict(sample("twin"), injections=event, expected_alarm=alarm), folder, self.base
            )
            self.assertEqual(r["verification_failures"], 0)
            self.assertEqual(r["alarm"], alarm)


if __name__ == "__main__":
    unittest.main()
