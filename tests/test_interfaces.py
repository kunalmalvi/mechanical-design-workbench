"""Check signed fit margins, real STEP exports, repeated features and decision replay."""

import importlib.util
import itertools
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import dump, load, sha
from interfaces import assess
import runcheck

FIXTURE = ROOT / "assets/cases/design-pattern.json"
CAD = importlib.util.find_spec("cadquery") is not None


class Bounds(unittest.TestCase):
    def setUp(self):
        self.spec = dict(
            id="mount",
            kind="fit",
            a="shaft",
            b="support",
            shaft_mm=10,
            bore_mm=10.06,
            clearance_mm=[0.02, 0.08],
            max_offset_mm=0.02,
            min_overlap_mm=11.5,
            variation=dict(
                shaft_pm_mm=0.006,
                bore_pm_mm=0.01,
                radial_shift_mm=0.007,
                axial_shift_mm=0.5,
                min_radial_gap_mm=0.008,
            ),
        )
        self.raw = dict(
            id="mount",
            shaft_mm=10,
            bore_mm=10.06,
            axis_offset_mm=0.004,
            axis_sine=0,
            shaft_length_mm=14,
            bore_start_mm=1,
            bore_end_mm=13,
        )

    def test_corners_and_engagement(self):
        r = assess(self.spec, self.raw)
        gaps = [
            (10.06 + i * 0.01 - (10 + j * 0.006)) / 2 - abs(0.004 + k * 0.007)
            for i, j, k in itertools.product([-1, 1], repeat=3)
        ]
        self.assertAlmostEqual(r["min_radial_gap_mm"], min(gaps))
        self.assertAlmostEqual(r["margin_mm"], 0.003)
        self.assertEqual(r["min_overlap_mm"], 12)
        self.assertTrue(r["passed"])
        self.spec["variation"]["axial_shift_mm"] = 1.5
        self.assertTrue(assess(self.spec, self.raw)["passed"])
        self.spec["variation"]["axial_shift_mm"] = 1.6
        r = assess(self.spec, self.raw)
        self.assertFalse(r["passed"])
        self.assertEqual(r["failed"], "axial_overlap")
        self.assertAlmostEqual(r["min_overlap_mm"], 11.4)

    def test_variation_limits(self):
        for key, value, reason in [
            ("shaft_pm_mm", 0.011, "maximum_diametral"),
            ("radial_shift_mm", 0.018, "axis_offset"),
            ("min_radial_gap_mm", 0.0111, "radial_gap"),
        ]:
            candidate = self.spec | {"variation": self.spec["variation"] | {key: value}}
            r = assess(candidate, self.raw)
            self.assertFalse(r["passed"])
            self.assertIn(reason, r["failed"])
        for err in [
            {"axial_shift_mm": -1},
            {"shaft_pm_mm": True},
            {"bore_pm_mm": 11},
            {"radial_shift_mm": float("nan")},
        ]:
            with self.assertRaises(ValueError):
                assess(self.spec | {"variation": self.spec["variation"] | err}, self.raw)
        with self.assertRaises(ValueError):
            assess(self.spec | {"variation": {}}, self.raw)
        self.assertFalse(assess(self.spec, self.raw | {"axis_sine": 0.001})["passed"])

    def test_bidirectional_gap(self):
        m = dict(
            id="space",
            kind="distance",
            a="fixed",
            b="moving",
            min_mm=0,
            max_mm=2,
            variation=dict(closing_mm=0.5, opening_mm=1.5),
        )
        self.assertTrue(assess(m, dict(id="space", gap_mm=0.5))["passed"])
        for gap, fail in [(0.4, "minimum_gap"), (0.6, "maximum_gap")]:
            r = assess(m, dict(id="space", gap_mm=gap))
            self.assertFalse(r["passed"])
            self.assertEqual(r["failed"], fail)
            self.assertAlmostEqual(r["margin_mm"], -0.1)
        with self.assertRaises(ValueError):
            assess(m, dict(id="space", gap_mm=-1))

    def test_legacy_nominal_and_mislabeled_diameter(self):
        self.spec.pop("variation")
        self.spec["clearance_mm"] = [0.06, 0.09]
        r = assess(self.spec, self.raw)
        self.assertTrue(r["passed"])
        self.assertEqual(r["basis"], "nominal")
        self.assertFalse(assess(self.spec, self.raw | {"shaft_mm": 10.0000008})["passed"])
        with self.assertRaises(ValueError):
            assess(self.spec, self.raw | {"bore_mm": 10.5})


@unittest.skipUnless(CAD, "CAD profile")
class Exported(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_pattern_search_and_replay(self):
        import workbench as wb

        plan = wb.seed(self.root, "plate", "pattern")
        receipt = wb.solve(self.root, "plate", plan["input_sha256"])
        checked = wb.inspect(self.root, "plate", receipt["run_id"], receipt["record_sha256"])
        self.assertEqual(checked["selected"], "D0002")
        self.assertEqual(checked["review"]["state"], "REVIEW_REQUIRED")
        self.assertIn("Part interfaces", checked["review"]["artifacts"])
        study = self.root / "runs" / "plate" / receipt["run_id"] / "study"
        selected = study / "search/D0002/assembly"
        self.assertEqual(len(checked["details"]["assembly"]["interfaces"]), 4)
        self.assertIn("radial_gap", runcheck.rows(study / "candidates.csv")[0]["reasons"])
        self.assertTrue((selected / "profiles/Guide/profile.dxf").is_file())
        for csv in ["mates.csv", "part_mates.csv"]:
            records = runcheck.rows(selected / csv)
            self.assertEqual([r["id"] for r in records], ["Left", "Right"])
            for row in records:
                self.assertAlmostEqual(float(row["min_radial_gap_mm"]), 0.011)
                self.assertEqual(row["passed"], "True")
        # A clean inventory alone must not turn an inconsistent measurement into a pass.
        file = selected / "output.json"
        original = load(file)

        def rewrite(path, data):
            dump(path, data)
            m = load(study / "manifest.json")
            m["files_sha256"][path.relative_to(study).as_posix()] = sha(path)
            dump(study / "manifest.json", m)

        source = study.parent / "inputs/case.json"
        for collection in ("parts", "assembly"):
            cad = load(file)
            cad["mate_measurements"][collection][0]["axis_offset_mm"] = 0.02
            rewrite(file, cad)
            with self.assertRaisesRegex(ValueError, "interface check"):
                runcheck.verify(source, study)
            rewrite(file, original)
        model = load(selected / "model.json")
        model["mates"][0]["variation"]["min_radial_gap_mm"] = 0
        rewrite(selected / "model.json", model)
        with self.assertRaisesRegex(ValueError, "resolved model"):
            runcheck.verify(source, study)

    def test_rotated_repeated_holes_and_axial_selection(self):
        import cadquery as cq
        import assembly
        from cad import inspect_step

        def cylinder(x, diameter):
            return cq.Solid.makeCylinder(diameter / 2, 16, (x, 0, -2))

        pin = cylinder(0, 20.0000008)
        plate = (
            cq.Solid.makeBox(80, 34, 12, (-20, -17, 0)).cut(cylinder(0, 20.01)).cut(cylinder(40, 20.01))
        )
        parts = {}
        for key, shape in [("pin", pin), ("plate", plate)]:
            step = self.root / (key + ".step")
            shape.rotate((0, 0, 0), (1, 0, 0), 90).translate((1, 2, 3)).exportStep(str(step))
            parts[key] = inspect_step(step)[0]
        spec = dict(
            id="seat",
            kind="fit",
            a="pin",
            b="plate",
            shaft_mm=20,
            bore_mm=20.01,
            clearance_mm=[0.01, 0.02],
            max_offset_mm=0.001,
            min_overlap_mm=10,
        )
        for locator in [{}, {"bore_axis_mm": [1, -40, 3]}, {"bore_axis_mm": [1, -2, 4]}]:
            with self.assertRaisesRegex(ValueError, "bore_axis_mm"):
                assembly.audit(parts, [spec | locator])
        spec["bore_axis_mm"] = [1, -3, 3]
        r = assembly.audit(parts, [spec])[0]
        self.assertFalse(r["passed"])
        self.assertAlmostEqual(r["diametral_mm"], 0.0099992, places=9)
        self.assertAlmostEqual(r["overlap_mm"], 12)
        spec["clearance_mm"] = [0.009, 0.02]
        self.assertTrue(assembly.audit(parts, [spec])[0]["passed"])
        spec["bore_axis_mm"] = [41, -3, 3]
        self.assertFalse(assembly.audit(parts, [spec])[0]["passed"])

    def test_sweep_matches_exhaustive(self):
        import cadquery as cq
        import cad

        rng = random.Random(860)
        for axis in range(3):
            parts = {}
            for i in range(65):
                p = [rng.randrange(-5, 6) for _ in range(3)]
                p[axis] *= 3
                parts[str(i)] = cq.Solid.makeBox(3, 4, 5, p)
            boxes = [p.BoundingBox() for p in parts.values()]
            expected = {
                (i, j)
                for i, j in itertools.combinations(range(len(boxes)), 2)
                if all(
                    min(getattr(boxes[k], ax + "max") for k in (i, j))
                    - max(getattr(boxes[k], ax + "min") for k in (i, j))
                    > 1e-7
                    for ax in "xyz"
                )
            }
            self.assertEqual(sorted(cad.candidate_pairs(parts)), sorted(expected))
        block = cq.Solid.makeBox(2, 2, 2)
        r = cad.clashes(dict(a=block, b=block.translate((2, 0, 0)), c=block.translate((1, 0, 0))))
        self.assertEqual([hit["pair"] for hit in r], [["a", "c"], ["b", "c"]])
        for hit in r:
            self.assertAlmostEqual(hit["volume_mm3"], 4)

    def test_one_to_one_step_assignment(self):
        import cadquery as cq
        import cad

        a = cq.Solid.makeBox(2, 2, 2)
        b = a.translate((5, 0, 0))
        with patch.object(cad, "inspect_step", return_value=[b, a]):
            self.assertEqual(cad.verify(None, dict(first=a, second=b)), [a, b])
            with self.assertRaisesRegex(ValueError, "mismatch"):
                cad.verify(None, dict(first=a, second=a))
        with patch.object(cad, "inspect_step", return_value=[a, a]):
            self.assertEqual(len(cad.verify(None, dict(first=a, second=a))), 2)
