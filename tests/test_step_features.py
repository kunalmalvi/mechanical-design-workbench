"""Exercise independent exported solids, adverse geometry and pinned routing comparisons."""

from copy import deepcopy
from importlib.util import find_spec
from math import pi, dist
from pathlib import Path
import sys
import unittest
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import dump, execute, load, sha
import step_features as scan

STUDY = ROOT / "assets/cases/design-routing.json"


class RoutingGeometry(unittest.TestCase):
    def setUp(self):
        self.study = load(STUDY)
        self.stages = self.study["screen"]["analyses"][0]["case"]["stages"]
        self.group = [
            dict(
                id="R0001",
                kind="drill",
                members=["G0001", "G0002"],
                spec=dict(diameter_mm=5, thickness_mm=9, holes=2),
            )
        ]

    def compare(self, **bindings):
        return scan.reconcile(self.study, "estimate", bindings, self.group)

    def test_targets_preserved_and_other_work_unbound(self):
        original = deepcopy(self.study)
        result = self.compare(Pilots="R0001")
        self.assertTrue(all(c["matches"] for c in result["comparisons"]))
        self.assertEqual(result["unbound_stages"], ["Journal", "Flat", "Threads"])
        self.assertEqual(self.study, original)

    def test_difference_is_not_absorbed_by_drawing_tolerance(self):
        self.stages[2]["spec"]["diameter_mm"] = 5.0001
        self.assertFalse(self.compare(Pilots="R0001")["comparisons"][0]["matches"])

    def test_face_at_nominal_boundary_and_outside_diameter(self):
        self.group = scan.proposals(
            [dict(id="G1", kind="outside_cylinder", diameter_mm=30.000011, span_mm=24)],
            [
                dict(
                    id="F1",
                    outline=dict(
                        profile="rectangle", length_mm=34.00001, width_mm=17.99999
                    ),
                )
            ],
        )
        rows = self.compare(Flat="R0002", Journal="R0001")["comparisons"]
        self.assertEqual(
            [(r["field"], r["matches"]) for r in rows],
            [
                ("length_mm", True),
                ("width_mm", True),
                ("diameter_mm", False),
                ("length_mm", True),
            ],
        )

    def test_drill_group_does_not_round_away_mismatch(self):
        self.group = scan.proposals(
            [
                dict(
                    id="G1",
                    kind="through_hole",
                    diameter_mm=5.00001004,
                    span_mm=9,
                    ends=["A", "B"],
                )
            ],
            [],
        )
        row = self.compare(Pilots="R0001")["comparisons"][0]
        self.assertFalse(row["matches"])
        self.assertEqual(row["step"], 5.00001004)

    def test_no_reuse_or_wrong_kind(self):
        duplicate = deepcopy(self.stages[2])
        duplicate["id"] = "Extra"
        self.stages.append(duplicate)
        for bindings in [
            dict(Pilots="R0001", Extra="R0001"),
            dict(Flat="R0001"),
            dict(Pilots="missing"),
            dict(Other="R0001"),
            {},
        ]:
            with self.subTest(bindings=bindings), self.assertRaises(ValueError):
                self.compare(**bindings)

    def test_non_literal_target_rejected(self):
        for value in (False, 1.2, dict(calc="q", unit="1")):
            self.stages[2]["spec"]["holes"] = value
            with self.assertRaises(ValueError):
                self.compare(Pilots="R0001")

    def test_holes_grouped_by_face_pair_and_size(self):
        holes = [
            dict(id=f"G{i}", kind="through_hole", diameter_mm=d, span_mm=9, ends=ends)
            for i, (d, ends) in enumerate(
                [(5, "AB"), (5, "BA"), (5, "CD"), (5.1, "AB")]
            )
        ]
        holes.append(dict(kind="blind_hole"))
        self.assertEqual(
            [g["members"] for g in scan.proposals(holes, [])],
            [["G0", "G1"], ["G2"], ["G3"]],
        )


@unittest.skipUnless(find_spec("cadquery"), "engineering profile")
class FeatureEngineering(unittest.TestCase):
    def setUp(self):
        import cadquery as cq

        self.cq = cq
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.file = self.base / "unit.stp"
        self.case = self.base / "job.json"
        self.out = self.base / "review"
        self.top = cq.Workplane("XY").box(50, 30, 14).faces(">Z").workplane()

    def inspect(self, part):
        from step_geometry import recognize, import_body

        part.val().exportStep(str(self.file))
        facts, features, planes, holds, _ = recognize(import_body(self.file))
        self.facts, self.planes, self.holds = facts, planes, holds
        return scan.tidy(features)

    def pad(self):
        self.inspect(
            self.cq.Workplane("XY")
            .box(34, 18, 9)
            .faces(">Z")
            .workplane()
            .pushPoints([(-9, 0), (9, 0)])
            .hole(5)
        )
        dump(self.case, dict(step=self.file.name))
        return load(execute(scan.solve, self.case, self.out))

    def bind(self, result):
        return dict(
            step=self.file.name,
            step_sha256=sha(self.file),
            register_sha256=result["register_sha256"],
            file=str(STUDY),
            file_sha256=sha(STUDY),
            analysis="estimate",
            bindings={"Pilots": "R0001"},
        )

    def test_repeated_holes_and_net_faces(self):
        result = self.pad()
        self.assertEqual(result["counts"], {"through_hole": 2})
        self.assertEqual(
            result["route_candidates"][0]["spec"],
            dict(diameter_mm=5, thickness_mm=9, holes=2),
        )
        self.assertAlmostEqual(
            result["part"]["volume_mm3"], 9 * (34 * 18 - 2 * pi * 2.5**2), places=5
        )
        surfaces = [p for p in result["planes"] if p["inner_loops"]]
        self.assertEqual(len(surfaces), 2)
        for p in surfaces:
            self.assertAlmostEqual(p["area_mm2"], 34 * 18 - 2 * pi * 2.5**2, places=5)
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertTrue((self.out / "features.csv").stat().st_size)
        page = (self.out / "report.html").read_text(encoding="utf-8")
        self.assertIn(result["step_sha256"], page)
        self.assertNotIn("<script src", page)
        self.assertNotIn("@PAYLOAD@", page)

    def test_tilted_translated_blind_hole(self):
        part = (
            self.top.hole(6, 9)
            .rotate((0, 0, 0), (1, 0, 0), 30)
            .translate((40, 20, -80))
        )
        (f,) = self.inspect(part)
        self.assertEqual(f["kind"], "blind_hole")
        self.assertLess(dist(f["axis"], [0, 0.5, -(3**0.5) / 2]), 1e-7)
        self.assertLess(dist(f["start_mm"], [40, 16.5, -80 + 7 * 3**0.5 / 2]), 1e-7)
        self.assertAlmostEqual(f["span_mm"], 9)

    def test_semicircles_are_one_full_wall(self):
        part = (
            self.top.moveTo(0, 5)
            .threePointArc((-5, 0), (0, -5))
            .threePointArc((5, 0), (0, 5))
            .close()
            .cutBlind(-14, clean=False)
        )
        (f,) = self.inspect(part)
        self.assertEqual(f["kind"], "through_hole")
        self.assertEqual(len(f["faces"]), 2)
        self.assertEqual(f["diameter_mm"], 10)

    def test_hollow_and_stepped_outside(self):
        part = (
            self.cq.Workplane("XY")
            .circle(17)
            .extrude(12)
            .faces(">Z")
            .workplane()
            .circle(11)
            .extrude(25)
            .faces(">Z")
            .workplane()
            .hole(9)
        )
        fs = self.inspect(part)
        self.assertCountEqual(
            [(f["kind"], f["diameter_mm"], f["span_mm"]) for f in fs],
            [
                ("outside_cylinder", 34, 12),
                ("outside_cylinder", 22, 25),
                ("through_hole", 9, 37),
            ],
        )

    def test_boss_never_drill(self):
        (f,) = self.inspect(self.top.circle(4).extrude(10))
        self.assertEqual(f["kind"], "outside_cylinder")
        self.assertIn("boss", scan.guidance(f))

    def test_through_and_blind_counterbore(self):
        for depth, name in [(None, "through_counterbore"), (9, "blind_counterbore")]:
            (f,) = self.inspect(
                self.top.cboreHole(6, 10, 3, depth=depth).rotate(
                    (0, 0, 0), (2, 1, 4), 57
                )
            )
            self.assertEqual(
                (
                    f["kind"],
                    f["span_mm"],
                    f["diameter_mm"],
                    f["recess_mm"],
                    f["recess_depth_mm"],
                ),
                (name, depth or 14, 6, 10, 3),
            )
            self.assertFalse(scan.proposals([f], []))
            self.assertFalse(self.holds)

    def test_pocket_area_and_corner_radius(self):
        (f,) = self.inspect(
            self.top.sketch().rect(25, 16).vertices().fillet(3).finalize().cutBlind(-6)
        )
        self.assertEqual(
            (
                f["kind"],
                f["profile"],
                f["length_mm"],
                f["width_mm"],
                f["corner_radius_mm"],
            ),
            ("pocket", "rounded_rectangle", 25, 16, 3),
        )
        self.assertAlmostEqual(
            self.facts["volume_mm3"],
            50 * 30 * 14 - (25 * 16 - (4 - pi) * 9) * 6,
            places=5,
        )

    def test_square_window_keeps_sharp_corner_warning(self):
        (f,) = self.inspect(self.top.rect(14, 14).cutThruAll())
        self.assertEqual((f["kind"], f["span_mm"]), ("window", 14))
        self.assertIn("Sharp", scan.guidance(f))

    def test_rotated_slot(self):
        (f,) = self.inspect(self.top.slot2D(18, 6, 25).cutBlind(-10))
        self.assertEqual(
            (f["kind"], f["profile"], f["length_mm"], f["width_mm"]),
            ("pocket", "slot", 18, 6),
        )

    def test_cross_bores_not_independent_drills(self):
        self.assertFalse(
            self.inspect(
                self.top.hole(6)
                .faces(">X")
                .workplane(centerOption="CenterOfMass")
                .hole(5)
            )
        )
        self.assertTrue(self.holds)

    def test_cone_is_not_a_counterbore(self):
        self.assertFalse(self.inspect(self.top.cskHole(6, 10, 90)))
        self.assertTrue(any("cone" in row["reason"] for row in self.holds))

    def test_open_slot_and_interrupted_floor_held(self):
        for p in [
            self.top.center(24, 0).rect(10, 8).cutBlind(-6),
            self.top.rect(24, 15).cutBlind(-6).faces("<Z").workplane().hole(5),
        ]:
            self.assertFalse(self.inspect(p))
            self.assertTrue(self.holds)

    def test_obstruction_across_open_mouth(self):
        bridge = self.cq.Workplane("XY").box(50, 30, 4).translate((0, 0, 21))
        web = self.cq.Workplane("XY").box(5, 30, 14).translate((22, 0, 13))
        self.assertFalse(self.inspect(self.top.hole(8).union(web).union(bridge)))
        self.assertTrue(self.holds)

    def test_sealed_void_and_multiple_solids_rejected(self):
        cube = self.cq.Workplane("XY").box(4, 4, 4)
        for part in [self.top.cut(cube), self.top.union(cube.translate((0, 0, 20)))]:
            with self.assertRaises(ValueError):
                self.inspect(part)

    def test_pinned_binding_and_replay(self):
        job = self.bind(self.pad())
        dump(self.case, job)
        out = self.base / "comparison"
        result = load(execute(scan.solve, self.case, out))
        self.assertTrue(all(r["matches"] for r in result["routing"]["comparisons"]))
        self.assertIn("Threads", result["routing"]["unbound_stages"])
        self.assertEqual(
            scan.verify(self.case, out, sha(out / "manifest.json")), result
        )
        self.assertTrue((out / "comparison.csv").is_file())

    def test_wrong_quantity_reported_and_replayed(self):
        job = self.bind(self.pad())
        p = self.base / "changed.json"
        c = load(STUDY)
        c["screen"]["analyses"][0]["case"]["stages"][2]["spec"]["holes"] = 3
        dump(p, c)
        job.update(file=p.name, file_sha256=sha(p))
        dump(self.case, job)
        out = self.base / "mismatch"
        result = load(execute(scan.solve, self.case, out))
        self.assertEqual(result["status"], "DIMENSION_MISMATCH")
        self.assertEqual(
            scan.verify(self.case, out, sha(out / "manifest.json")), result
        )
        self.assertEqual(
            [r["field"] for r in result["routing"]["comparisons"] if not r["matches"]],
            ["holes"],
        )

    def test_all_three_pins_required(self):
        job = self.bind(self.pad())
        for key in ["step_sha256", "file_sha256", "register_sha256"]:
            wrong = dict(job)
            wrong[key] = "0" * 64
            dump(self.case, wrong)
            with self.assertRaises(ValueError):
                execute(scan.solve, self.case, self.base / key)
            self.assertTrue((self.base / key / "FAILED.json").is_file())
            self.assertFalse((self.base / key / "manifest.json").exists())

    def test_tamper_or_replaced_input_rejected(self):
        self.pad()
        pin = sha(self.out / "manifest.json")
        with self.assertRaises(ValueError):
            scan.verify(self.case, self.out, "0" * 64)
        path = self.out / "report.html"
        original = path.read_bytes()
        path.write_bytes(original + b" ")
        with self.assertRaisesRegex(ValueError, "report file"):
            scan.verify(self.case, self.out, pin)
        path.write_bytes(original)
        self.file.write_bytes(self.file.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "changed input"):
            scan.verify(self.case, self.out, pin)
