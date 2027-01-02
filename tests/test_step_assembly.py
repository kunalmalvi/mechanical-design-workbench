"""Reopen located STEP solids and exercise the manufacturing review against known answers."""

from copy import deepcopy
from importlib.util import find_spec
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "assets/cases"))
from caseio import dump, execute, load, sha
import step_assembly as scan
import step_features
from locator_assembly import fixture


def pin(key):
    return dict(
        interface=key,
        basis="Synthetic locating pin drawing A",
        clearance_mm=[0.03, 0.1],
        max_offset_mm=0.03,
        min_overlap_mm=13.9,
        variation=dict(
            shaft_pm_mm=0.008,
            bore_pm_mm=0.008,
            radial_shift_mm=0.005,
            axial_shift_mm=0.05,
            min_radial_gap_mm=0.01,
        ),
    )


def face(key):
    return dict(
        interface=key,
        basis="Synthetic shim limits B",
        min_mm=0.1,
        max_mm=0.4,
        variation=dict(closing_mm=0.1, opening_mm=0.15),
    )


class LimitChecks(unittest.TestCase):
    def setUp(self):
        self.gap = dict(id="M1", kind="plane_gap", a="P1", b="P2", gap_mm=0.2, blocked_by=[])
        self.fit = dict(
            id="M2",
            kind="fit",
            a="P2",
            b="P1",
            shaft_mm=11.94,
            bore_mm=12,
            axis_offset_mm=0,
            axis_sine=0,
            shaft_length_mm=20,
            bore_start_mm=0,
            bore_end_mm=14,
        )
        self.mates = [self.gap, self.fit]

    def test_one_inclusive_limit_unbound_remainder(self):
        req = face("M1")
        source = deepcopy(req)
        (r,), rest = scan.evaluate([req], self.mates)
        self.assertEqual(rest, ["M2"])
        self.assertTrue(r["passed"])
        self.assertAlmostEqual(r["margin_mm"], 0)
        self.assertEqual(source, req)

    def test_negative_closure_margin(self):
        self.gap["gap_mm"] = 0.15
        (r,), _ = scan.evaluate([face("M1")], self.mates)
        self.assertAlmostEqual(r["min_gap_mm"], 0.05)
        self.assertAlmostEqual(r["margin_mm"], -0.05)
        self.assertFalse(r["passed"])

    def test_offset_and_size_budgets(self):
        self.fit["axis_offset_mm"] = 0.015
        (r,), _ = scan.evaluate([pin("M2")], self.mates)
        self.assertAlmostEqual(r["min_overlap_mm"], 13.95)
        self.assertAlmostEqual(r["min_diametral_mm"], 0.044)
        self.assertAlmostEqual(r["min_radial_gap_mm"], 0.002)
        self.assertEqual(r["failed"], "radial_gap")
        self.assertAlmostEqual(r["margin_mm"], -0.008)

    def test_no_implicit_or_duplicate_binding(self):
        for req in [
            [],
            [pin("X")],
            [pin("M1")],
            [face("M2")],
            [face("M1")] * 2,
            [dict(pin("M2"), basis="TBD")],
            [dict(face("M1"), gap_mm=9)],
        ]:
            with self.subTest(req=req), self.assertRaises(ValueError):
                scan.evaluate(req, self.mates)

    def test_variation_required_and_nonnegative(self):
        incomplete = pin("M2")
        del incomplete["variation"]
        for req in [
            incomplete,
            dict(pin("M2"), clearance_mm=[0.08, 0.04]),
            dict(face("M1"), variation=dict(closing_mm=-1, opening_mm=0)),
            dict(face("M1"), max_mm=True),
        ]:
            with self.subTest(req=req), self.assertRaises(ValueError):
                scan.evaluate([req], self.mates)

    def test_obstructed_plane_cannot_be_bound(self):
        self.gap["blocked_by"] = ["P3"]
        with self.assertRaisesRegex(ValueError, "obstructed"):
            scan.evaluate([face("M1")], self.mates)


@unittest.skipUnless(find_spec("cadquery"), "engineering profile")
class AssemblyInspection(unittest.TestCase):
    def setUp(self):
        import cadquery as cq

        self.cq = cq
        t = TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.step = self.root / "installed.stp"
        self.job = self.root / "job.json"
        self.out = self.root / "run"

    def write(self, *solids):
        self.cq.Compound.makeCompound([s.val() for s in solids]).exportStep(str(self.step))

    def scan(self, *solids, search=0.5):
        from assembly_geometry import inspect

        if solids:
            self.write(*solids)
        self.parts, self.pairs, self.mates, self.holds, _, _ = inspect(self.step, search)
        return self.mates

    def box(self, x=20, y=12, z=4):
        return self.cq.Workplane("XY").box(x, y, z)

    def circle(self, r, h):
        return self.cq.Workplane("XY").circle(r).extrude(h)

    def run_job(self, **kw):
        dump(self.job, dict(step=self.step.name, **kw))
        return load(execute(scan.solve, self.job, self.out))

    def bind(self):
        fixture().export(str(self.step), exportType="STEP")
        initial = self.run_job()
        self.out = self.root / "review"
        pins = [
            m["id"] for m in initial["interfaces"] if m["kind"] == "fit" and m["bore_mm"] == 12
        ]
        return dict(
            step_sha256=initial["step_sha256"],
            register_sha256=initial["register_sha256"],
            checks=[pin(k) for k in pins],
        )

    def test_repeated_occurrences_and_nested_paths(self):
        fixture().export(str(self.step), exportType="STEP")
        self.scan()
        self.assertEqual(len(self.parts), 4)
        self.assertEqual(len(self.pairs), 6)
        left, right = self.parts[1:3]
        self.assertEqual(left["path"][:-1], right["path"][:-1])
        self.assertNotEqual(left["path"], right["path"])
        self.assertAlmostEqual(left["center_mm"][0], -36)
        self.assertAlmostEqual(right["center_mm"][0], 36.015)
        self.assertEqual(left["names"][-1], "Left pin")
        self.assertEqual(right["names"][-1], "Right pin")
        fits = [m for m in self.mates if m["kind"] == "fit"]
        self.assertEqual(len(fits), 3)
        self.assertAlmostEqual(fits[1]["radial_gap_mm"], 0.015)
        self.assertFalse(any(p["interferes"] for p in self.pairs))

    def test_trimmed_shoulder_area_excludes_hole(self):
        fixture().export(str(self.step), exportType="STEP")
        self.scan()
        seats = [m for m in self.mates if m["kind"] == "plane_gap"]
        self.assertEqual(len(seats), 3)
        for seat, area in zip(seats, [45 * math.pi, 45 * math.pi, 145 * math.pi], strict=True):
            self.assertAlmostEqual(seat["projected_area_mm2"], area, places=5)
            self.assertAlmostEqual(seat["gap_mm"], 0)

    def test_nested_rigid_pose_keeps_overlap_and_offset(self):
        loc = self.cq.Location((13, 47, -23), (2, 1, 3), 43)
        self.cq.Assembly(name="Carrier").add(fixture(), loc=loc).export(
            str(self.step), exportType="STEP"
        )
        self.scan()
        fits = [m for m in self.mates if m["kind"] == "fit"]
        self.assertEqual(len(fits), 3)
        self.assertAlmostEqual(fits[1]["axis_offset_mm"], 0.015, places=7)
        self.assertAlmostEqual(fits[1]["overlap_mm"], 14, places=7)
        self.assertLess(abs(fits[1]["axis"][2]), 0.99)

    def test_disjoint_and_edge_only_contacts_do_not_create_planes(self):
        for x in (20, 20.1):
            self.assertFalse(self.scan(self.box(), self.box().translate((x, 0, 4))))
            self.assertFalse(self.pairs[0]["interferes"])

    def test_parallel_gap_and_search_boundary(self):
        b = self.box(6, 4, 2).translate((0, 0, 3.25))
        (gap,) = self.scan(self.box(), b, search=0.25)
        self.assertAlmostEqual(gap["gap_mm"], 0.25)
        self.assertAlmostEqual(gap["projected_area_mm2"], 24)
        self.assertFalse(self.scan(search=0.249))

    def test_gap_obstruction_detects_third_solid(self):
        self.scan(
            self.box(),
            self.box().translate((0, 0, 4.4)),
            self.box(4, 3, 0.2).translate((0, 0, 2.2)),
        )
        (m,) = [m for m in self.mates if m["a"] == "P001" and m["b"] == "P002"]
        self.assertEqual(m["blocked_by"], ["P003"])
        self.assertFalse(any(p["interferes"] for p in self.pairs))

    def test_full_containment_is_interference(self):
        self.scan(self.box(), self.box(2, 3, 1))
        self.assertTrue(self.pairs[0]["interferes"])
        self.assertAlmostEqual(self.pairs[0]["interference_mm3"], 6)

    def test_nominal_interference_never_passes(self):
        self.write(
            self.box().faces(">Z").workplane().hole(6),
            self.circle(3.1, 6).translate((0, 0, -3)),
        )
        result = self.run_job()
        self.assertEqual(result["status"], "INTERFERENCE")
        self.assertAlmostEqual(
            result["pairs"][0]["interference_mm3"], math.pi * (3.1**2 - 3**2) * 4, places=6
        )
        self.assertAlmostEqual(result["interfaces"][0]["radial_gap_mm"], -0.1)

    def test_counterbore_does_not_inflate_engagement(self):
        plate = self.box(30, 24, 12).faces(">Z").workplane().cboreHole(8, 14, 4)
        mates = self.scan(plate, self.circle(3.9, 14).translate((0, 0, -7)))
        (fit,) = [m for m in mates if m["kind"] == "fit"]
        self.assertAlmostEqual(fit["overlap_mm"], 8)
        self.assertAlmostEqual(fit["bore_mm"], 8)

    def test_coaxial_segments_need_positive_engagement(self):
        plate = self.box().faces(">Z").workplane().hole(6)
        for z in (2, 2.2):
            mates = self.scan(plate, self.circle(2.9, 2).translate((0, 0, z)))
            self.assertFalse([m for m in mates if m["kind"] == "fit"])

    def test_skew_and_outside_pairs_are_not_fits(self):
        rod = self.circle(2.95, 7).translate((0, 0, -3))
        plate = self.box().faces(">Z").workplane().hole(6)
        self.assertFalse(self.scan(plate, rod.rotate((0, 0, 0), (1, 0, 0), 0.1)))
        self.scan(rod, rod.translate((6, 0, 0)))
        self.assertFalse(any(m["kind"] == "fit" for m in self.mates))

    def test_blind_hole_bottom_and_shaft(self):
        block = self.box(20, 12, 10).faces(">Z").workplane().hole(6, 7)
        mates = self.scan(block, self.circle(2.9, 9).translate((0, 0, -1.8)))
        self.assertEqual(len(mates), 2)
        self.assertAlmostEqual(mates[0]["overlap_mm"], 6.8)
        self.assertAlmostEqual(mates[1]["gap_mm"], 0.2)
        self.assertAlmostEqual(mates[1]["projected_area_mm2"], math.pi * 2.9**2, places=6)

    def test_countersink_remains_unresolved(self):
        self.scan(
            self.box().faces(">Z").workplane().cskHole(5, 8, 90),
            self.circle(2.4, 8).translate((0, 0, -4)),
        )
        self.assertTrue(any("cone" in h["reason"] for h in self.holds))
        self.assertFalse(any(m["kind"] == "fit" for m in self.mates))

    def test_only_valid_solid_assemblies(self):
        self.box().val().exportStep(str(self.step))
        with self.assertRaisesRegex(ValueError, "at least two"):
            self.scan()
        with self.assertRaisesRegex(ValueError, "sealed void"):
            self.scan(self.box().cut(self.box(2, 2, 1)), self.box().translate((0, 0, 10)))
        with self.assertRaisesRegex(ValueError, "non-solid"):
            self.scan(
                self.box(),
                self.box().translate((0, 0, 10)),
                self.box().translate((0, 0, 20)).faces(">Z"),
            )

    def test_feature_register_has_display_dimensions_and_guidance(self):
        fixture().export(str(self.step), exportType="STEP")
        result = self.run_job()
        for part in result["occurrences"]:
            for f in part["features"]:
                size = f.get("diameter_mm") or f["width_mm"]
                self.assertAlmostEqual(f["span_to_size"], f["span_mm"] / size)
                self.assertTrue(f["review"])
            for plane in part["planes"]:
                self.assertTrue(plane["review"])

    def test_failed_check_survives_replay(self):
        job = self.bind()
        result = self.run_job(**job)
        self.assertEqual(result["status"], "LIMIT_MISMATCH")
        self.assertEqual(len(result["unbound"]), 4)
        self.assertEqual(result["failed"], [job["checks"][1]["interface"]])
        self.assertAlmostEqual(result["checks"][1]["margin_mm"], -0.008)
        digest = sha(self.out / "manifest.json")
        self.assertEqual(scan.verify(self.job, self.out, digest), result)
        with self.assertRaisesRegex(ValueError, "inventory"):
            step_features.verify(self.job, self.out, digest)
        for name in ["parts", "features", "pairs", "interfaces", "checks"]:
            self.assertTrue((self.out / (name + ".csv")).stat().st_size)
        (self.out / "pairs.csv").write_text("changed")
        with self.assertRaisesRegex(ValueError, "changed report"):
            scan.verify(self.job, self.out, digest)

    def test_centered_revision_and_same_limits(self):
        request = self.bind()
        fixture(0).export(str(self.step), exportType="STEP")
        new = self.run_job()
        self.assertNotEqual(request["register_sha256"], new["register_sha256"])
        self.out = self.root / "centered"
        keys = [m["id"] for m in new["interfaces"] if m["kind"] == "fit" and m["bore_mm"] == 12]
        result = self.run_job(
            step_sha256=new["step_sha256"],
            register_sha256=new["register_sha256"],
            checks=[pin(k) for k in keys],
        )
        self.assertEqual(result["counts"]["checked"], 2)
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        for row in result["checks"]:
            self.assertTrue(row["passed"])
            self.assertAlmostEqual(row["min_radial_gap_mm"], 0.017)

    def test_check_requires_source_and_register_pins(self):
        self.write(self.box(), self.box().translate((0, 0, 7)))
        for field in ["step_sha256", "register_sha256"]:
            req = dict(step_sha256="1" * 64, register_sha256="2" * 64, checks=[pin("M0001")])
            del req[field]
            self.out = self.root / field
            with self.assertRaisesRegex(ValueError, "missing"):
                self.run_job(**req)

    def test_new_search_or_revised_input_requires_rebinding(self):
        req = self.bind()
        with self.assertRaisesRegex(ValueError, "register changed"):
            self.run_job(search_mm=0.3, **req)
        self.out = self.root / "second"
        self.step.write_bytes(self.step.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "revision changed"):
            self.run_job(**req)
        self.assertFalse((self.out / "manifest.json").exists())

    def test_offline_viewer_preserves_component_identity(self):
        self.cq.Assembly(name="Stand").add(self.box(), name="Top </script>").add(
            self.box(), name="Base", loc=self.cq.Location((0, 0, -4))
        ).export(str(self.step), exportType="STEP")
        result = self.run_job()
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        html = (self.out / "report.html").read_text(encoding="utf-8")
        self.assertIn(result["register_sha256"], html)
        self.assertIn("P001.F", html)
        self.assertNotIn("Top </script>", html)
        self.assertNotIn("<script src", html)
