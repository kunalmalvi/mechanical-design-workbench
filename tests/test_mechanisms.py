"""Independent kinematic oracles, design iteration, geometry and replay failures."""

import importlib.util
import math
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import kinematics
from caseio import load, dump, execute, sha

CASES = ROOT / "assets/cases"


def slide():
    return dict(
        basis="In-line crank and crosshead",
        moving=["crank", "rod", "shoe"],
        joints=[
            dict(id="motor", kind="pin", a="ground", b="crank", point_mm=[0, 0]),
            dict(id="big", kind="pin", a="crank", b="rod", point_mm=[20, 0]),
            dict(id="small", kind="pin", a="rod", b="shoe", point_mm=[100, 0]),
            dict(
                id="rail", kind="slide", a="ground", b="shoe", point_mm=[100, 0], direction=[1, 0]
            ),
        ],
        drive=dict(joint="motor", travel_deg=360, steps=72, duration_s=2),
        probe=dict(body="shoe", point_mm=[100, 0], direction=[1, 0], force_N=150),
    )


class Planar(unittest.TestCase):
    def test_closed_chain_against_analytical_displacement(self):
        r = kinematics.solve(slide(), None, None)
        self.assertFalse(r["failed"])
        self.assertEqual(r["dof"], 1)
        self.assertAlmostEqual(r["stroke_mm"], 40, places=7)
        self.assertEqual(len(r["frames"]), 73)
        for i, row in enumerate(r["frames"]):
            angle = math.radians(i * 5)
            x = 20 * math.cos(angle) + math.sqrt(80**2 - (20 * math.sin(angle)) ** 2)
            self.assertAlmostEqual(row["x_mm"], x, places=7)
        self.assertAlmostEqual(r["frames"][18]["effort_Nm"], 3)
        self.assertAlmostEqual(r["frames"][18]["velocity_mm_s"], -20 * math.pi)

    def test_signed_gear_ratio_and_velocity(self):
        c = slide()
        c["moving"] = ["crank", "shoe"]
        c["joints"] = [
            c["joints"][0],
            dict(id="output", kind="pin", a="ground", b="shoe", point_mm=[70, 0]),
            dict(id="mesh", kind="gear", a="crank", b="shoe", ratio=-0.5),
        ]
        c["probe"]["direction"] = [0, 1]
        result = kinematics.solve(c, None, None)
        self.assertAlmostEqual(result["poses"][-1]["shoe"][3], -180)
        self.assertAlmostEqual(result["frames"][0]["effort_Nm"], 2.25)
        self.assertAlmostEqual(result["frames"][0]["velocity_mm_s"], -15 * math.pi)

    def test_gear_requires_grounded_centres(self):
        c = slide()
        c["joints"].append(dict(id="mesh", kind="gear", a="crank", b="rod", ratio=-1))
        with self.assertRaisesRegex(ValueError, "fixed center"):
            kinematics.solve(c, None, None)

    def test_fixed_tool_on_reverse_linear_guide(self):
        c = slide()
        c.update(
            moving=["shoe", "tool"],
            joints=[
                c["joints"][-1],
                dict(id="weld", kind="fixed", a="shoe", b="tool", point_mm=[104, 4]),
            ],
            drive=dict(joint="rail", travel_mm=-25, steps=10, duration_s=5),
        )
        c["probe"].update(body="tool", direction=[3, 4])
        result = kinematics.solve(c, None, None)
        self.assertAlmostEqual(result["peak_effort_N"], 90)
        self.assertAlmostEqual(result["frames"][-1]["x_mm"], 75)
        self.assertAlmostEqual(result["frames"][-1]["velocity_mm_s"], -3)

    def test_free_and_redundant_constraints(self):
        c = slide()
        c["joints"].pop()
        self.assertGreater(kinematics.solve(c, None, None)["dof"], 1)
        c = slide()
        c["joints"].append(dict(c["joints"][0], id="duplicate"))
        self.assertEqual(kinematics.solve(c, None, None)["redundant_count"], 2)

    def test_dead_centre_drive_is_singular(self):
        c = slide()
        c["drive"] = dict(joint="rail", travel_mm=-15, steps=20, duration_s=1)
        r = kinematics.solve(c, None, None)
        self.assertIn("singular", r["failed"][0])
        self.assertNotIn("stroke_mm", r)

    def test_joint_stops_and_coarse_steps_reject_incomplete_strokes(self):
        for attr in ("travel", "rotation", "coarse"):
            c = slide()
            if attr == "travel":
                c["joints"][-1]["limits_mm"] = [-30, 0]
            if attr == "rotation":
                c["joints"][0]["limits_deg"] = [0, 45]
            if attr == "coarse":
                c["drive"]["steps"] = 4
            r = kinematics.solve(c, None, None)
            self.assertTrue(r["verification_failures"])
            self.assertNotIn("peak_effort_Nm", r)

    def test_invalid_joint_inputs_and_dimensioned_direction(self):
        from engineering_math import qty, resolve

        c = slide()
        c["joints"][-1]["direction"] = [0, 0]
        with self.assertRaises(ValueError):
            kinematics.solve(c, None, None)
        with self.assertRaisesRegex(ValueError, "wrong input unit"):
            resolve({"direction": [{"calc": "radius", "unit": "mm"}, 1]}, {"radius": qty(2, "mm")})

    def test_curved_interpolation_bound_is_not_station_residual(self):
        from articulation import chord_error

        c = slide()
        r = kinematics.solve(c, None, None)
        bound = chord_error(dict(motion=c), r, 0)
        self.assertGreater(bound, 0.01)
        self.assertLess(bound, 0.1)


class Evidence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def study(self, c, label="trial"):
        import design

        src = self.root / (label + ".json")
        dump(src, c)
        dest = self.root / label
        execute(design.solve, src, dest)
        return src, dest

    def tamper(self, src, dest, path, old, new):
        import runcheck

        p = dest / path
        data = p.read_bytes()
        self.assertIn(old, data)
        p.write_bytes(data.replace(old, new, 1))
        m = load(dest / "manifest.json")
        m["files_sha256"][path] = sha(p)
        dump(dest / "manifest.json", m)
        with self.assertRaises(ValueError):
            runcheck.verify(src, dest)

    def test_weighted_edits_decimal_endpoints(self):
        import redesign

        c = load(CASES / "design-linkage.json")
        c["parameters"]["rise"] = ["mm", 0.3]
        c["redesign"]["adjustable"]["rise"] = dict(
            min=0.1, max=0.5, step=0.1, unit="mm", weight=2.5
        )
        self.assertEqual(redesign.axes(c)["rise"], ["mm", 0.3, 0.2, 0.4, 0.1, 0.5])
        self.assertEqual(redesign.penalty(c, dict(rise=0.1, radius=20)), 6)

    def test_invalid_adjustment_bounds(self):
        import redesign

        for patch in [dict(step=0), dict(weight=-1), dict(unit="m"), dict(min=20), dict(step=1e-9)]:
            c = load(CASES / "design-linkage.json")
            c["redesign"]["adjustable"]["radius"].update(patch)
            with self.assertRaises(ValueError):
                redesign.axes(c)
        c = load(CASES / "design-linkage.json")
        c["objectives"].reverse()
        with self.assertRaises(ValueError):
            redesign.axes(c)

    def test_linkage_and_guide_workspace_receipts(self):
        import workbench

        for key, expected, n in [("linkage", "D0003", 5), ("guide", "D0002", 2)]:
            plan = workbench.seed(self.root, key, key)
            self.assertEqual(plan["candidates"], n)
            result = workbench.solve(self.root, key, plan["input_sha256"])
            receipt = workbench.inspect(self.root, key, result["run_id"], result["record_sha256"])
            self.assertTrue(receipt["pinned"])
            self.assertEqual(receipt["selected"], expected)
            if key == "linkage":
                change = receipt["details"]["redesign"]["changes"]["radius"]
                self.assertEqual((change["initial"], change["selected"]), (15, 20))

    def test_no_feasible_option_when_allowed_edits_are_exhausted(self):
        import runcheck

        c = load(CASES / "design-linkage.json")
        c["redesign"]["adjustable"]["radius"]["max"] = 17
        src, dest = self.study(c)
        checked = runcheck.verify(src, dest, details=True)
        self.assertEqual(checked["status"], "NO_FEASIBLE_OPTION")
        self.assertEqual(checked["details"]["redesign"]["changes"], {})

    def test_change_review_scoped_to_actual_edited_load(self):
        import design_audit, csv

        c = load(CASES / "design-linkage.json")
        self.study(c, "prior")
        c["revision"] = "02"
        c["loads"]["light"]["demand"][0] = 85
        self.study(c, "current")
        args = {
            k: c[k]
            for k in ("machine", "component", "revision", "component_revision", "configuration")
        }
        report = self.root / "review"
        report.mkdir()
        result = design_audit.solve(
            dict(args, prior="prior", current="current", reason="Updated light load"),
            report,
            self.root,
        )
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        with (report / "impact.csv").open(encoding="utf-8-sig") as f:
            records = list(csv.DictReader(f))
        self.assertEqual(len(records), result["impact_count"])
        self.assertEqual(
            [r["item"] for r in records if r["domain"] == "motion"], ["screen/light/mechanism"]
        )
        self.assertEqual(
            [r["item"] for r in records if r["domain"] == "criterion"], ["screen/light/torque"]
        )

    def test_rehashed_motion_rows_are_replayed(self):
        src, dest = self.study(load(CASES / "design-linkage.json"))
        self.tamper(src, dest, "search/D0003/screen/full/mechanism/motion.csv", b"100.0", b"110.0")

    def test_catalogue_unit_filter_and_missing_field(self):
        import catalogue

        r = catalogue.find(family="guide", limits=[("static", "min", 26000, "N")])
        self.assertEqual([a["id"] for a in r["matches"]], ["HIWINHGW20CB"])
        self.assertEqual([a["id"] for a in r["excluded"]], ["HIWINHGW15CB"])
        self.assertFalse(
            catalogue.find(query="pololu", limits=[("static", "min", 0, "N")])["matches"]
        )

    def test_duplicate_published_part_rejected(self):
        import catalogue

        cat = load(catalogue.DEFAULT)
        cat["items"].append(dict(cat["items"][0], id="Copy"))
        with self.assertRaisesRegex(ValueError, "duplicate published"):
            catalogue.validate(cat)

    def test_feature_tool_width_and_reach(self):
        import features

        f = dict(shape="slot", action="cut", width_mm=0.3, depth_mm=3)
        tool = dict(tool_mm=0.1, stock_allowance_mm=0.1, usable_mm=3)
        self.assertTrue(features.tooling(f, tool)["passed"])
        for k, v in [("tool_mm", 0.11), ("usable_mm", 2.9)]:
            self.assertFalse(features.tooling(f, {**tool, k: v})["passed"])


@unittest.skipUnless(importlib.util.find_spec("cadquery"), "CAD profile")
class SolidMotion(unittest.TestCase):
    setUp = Evidence.setUp
    study = Evidence.study
    tamper = Evidence.tamper

    def test_eight_cad_features_and_thread_on_stock(self):
        from assembly import primitive, build
        from cad import inspect_step
        import features

        dims = {
            "slot": [20, 6, 3],
            "keyway": [20, 6, 3],
            "counterbore": [5, 10, 20, 5],
            "countersink": [5, 10, 20, 90],
            "groove": [15, 20, 2],
            "boss": [12, 6, 8],
            "rib": [20, 8, 3],
            "thread": [9, 10, 1.5, 4, 60, 0.25],
        }
        for op, values in dims.items():
            f = dict(shape=op, **dict(zip(features.SPEC[op].split(), values, strict=True)))
            s = primitive(f, {})
            path = self.root / (op + ".step")
            s.exportStep(str(path))
            solids = inspect_step(path)
            self.assertEqual(len(solids), 1)
            self.assertTrue(math.isclose(solids[0].Volume(), s.Volume(), rel_tol=1e-5))
            if op == "thread":
                bolt = build(
                    [dict(shape="cylinder", diameter_mm=9.1, length_mm=9, at_mm=[0, 0, -1]), f], {}
                )
                path = self.root / "shaft.step"
                bolt.exportStep(str(path))
                self.assertEqual(len(inspect_step(path)), 1)

    def test_impossible_feature_dimensions(self):
        import features

        for op, values in [
            ("thread", [9, 10, 0.4, 4, 60, 0.25]),
            ("slot", [5, 6, 2]),
            ("countersink", [4, 20, 2, 90]),
        ]:
            f = dict(shape=op, **dict(zip(features.SPEC[op].split(), values, strict=True)))
            with self.assertRaises(ValueError):
                features.solid(f)

    def test_impossible_machining_rejects_before_motion(self):
        import runcheck

        c = load(CASES / "design-swing.json")
        del c["redesign"]
        c["objectives"][0].update(expr="radius", unit="mm")
        c["assembly"]["definitions"][0]["tooling"][0]["tool_mm"] = 7
        src, dest = self.study(c)
        self.assertEqual(runcheck.verify(src, dest)["status"], "NO_FEASIBLE_OPTION")
        self.assertIn("tooling.Arm.SlotFinish", (dest / "candidates.csv").read_text())
        self.assertFalse((dest / "search/D0001/validation").exists())

    def test_step_hinge_sweep_repair_and_replay(self):
        import runcheck

        src, dest = self.study(load(CASES / "design-swing.json"))
        self.assertEqual(runcheck.verify(src, dest)["selected"], "D0003")
        for key in ("D0001", "D0002", "D0003"):
            where = "search/" + key + "/validation/sweep/path/"
            r = load(dest / where / "output.json")
            self.assertEqual(r["tests"][0]["status"], "CLEAR")
            self.assertEqual(r["tests"][-1]["status"], "CLEAR")
            if key == "D0003":
                self.assertGreater(r["clearance_bound_mm"], 2.14)
                self.assertLess(r["clearance_bound_mm"], 2.16)
            else:
                self.assertLess(r["minimum_sampled_gap_mm"], 1e-6)
        self.tamper(
            src,
            dest,
            where + "playback.html",
            b"Interpolated path clear",
            b"Approved for production",
        )

    def test_rehashed_distance_sequence_is_rejected(self):
        c = load(CASES / "design-swing.json")
        c["parameters"]["radius"][1] = 68
        src, dest = self.study(c)
        self.tamper(
            src,
            dest,
            "search/D0001/validation/sweep/path/distances.csv",
            b"Arm,Post,0.0,",
            b"Arm,Post,0.2,",
        )
