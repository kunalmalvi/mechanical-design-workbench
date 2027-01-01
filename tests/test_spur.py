"""Independent checks for external involutes and measured, mounted gear meshes."""

import cmath
import importlib.util
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import acceptance, design, gear_profile as profile, interfaces, runcheck, solver_records, spur
from caseio import load, execute, sha, dump
from engineering_math import resolve

SRC = ROOT / "assets/cases/design-gear.json"


def case(index=1):
    study = load(SRC)
    env, _ = list(design.combinations(study, SRC.parent))[index]
    env.update({k: design.qty(*v) for k, v in study["loads"]["running"].items()})
    return resolve(study["screen"]["analyses"][0]["case"], env)


def mount(c, angle=0, delta=0):
    center = cmath.rect(c["center_mm"], math.radians(angle))
    return dict(
        gears=dict(
            A=dict(at_mm=[0, 0, 0], profile=c["pinion"], phase_deg=angle),
            B=dict(
                at_mm=[center.real, center.imag, c["axial_offset_mm"]],
                profile=c["wheel"],
                phase_deg=angle + 180 - 180 / c["wheel"]["teeth"] + delta,
            ),
        )
    )


class SpurTests(unittest.TestCase):
    def test_registered(self):
        self.assertIn("spur", design.STUDY)
        design.validate(load(SRC))
        self.assertTrue(spur.METRICS <= spur.compute(case()).keys())

    def test_ratio_force_triangle_and_signed_output(self):
        r = spur.compute(case())
        self.assertEqual((r["status"], r["speed_ratio"], r["output_rpm"]), ("CHECKED", 1.5, -1000))
        for row in r["mesh"]:
            self.assertAlmostEqual(math.hypot(row["tangential_N"], row["radial_N"]), r["normal_N"])
            self.assertAlmostEqual(row["tangential_N"] * row["center_mm"] * 27 / 45, 12000)
        self.assertAlmostEqual(r["mesh"][1]["radial_N"], 8000 / 18 * math.tan(math.radians(20)))

    def test_involute_curve_and_blend(self):
        for z in (18, 27, 50, 200):
            p = dict(case()["pinion"], teeth=z)
            g = profile.describe(p)
            points = profile.controls(g)
            n = len(points) - 1
            for i in range(101):
                u = i / 100
                pnt = sum(
                    math.comb(n, k) * (1 - u) ** (n - k) * u**k * v for k, v in enumerate(points)
                )
                t = g["start_roll"] + u * (g["end_roll"] - g["start_roll"])
                theta = g["base_angle_rad"] - t + math.atan(t)
                self.assertLess(
                    abs(pnt - cmath.rect(g["base_mm"] * math.hypot(1, t), theta)), 1.1e-6
                )
            center = cmath.rect(g["root_mm"] + 0.34, g["root_angle_rad"])
            end = (
                cmath.rect(g["blend_end_mm"], g["base_angle_rad"])
                if not g["start_roll"]
                else points[0]
            )
            self.assertAlmostEqual(abs(center - end), 0.34)
            self.assertAlmostEqual(((center - end) / (points[1] - points[0])).real, 0, delta=1e-3)

    def test_pitch_thickness_and_tip(self):
        p = case()["pinion"]
        g = profile.describe(p)
        alpha = math.radians(20)
        half = g["base_angle_rad"] - math.tan(alpha) + alpha
        self.assertAlmostEqual(2 * 18 * half, math.pi - 0.06)
        # Double involute thickness at a second radius, independently from reference pitch.
        a = math.acos(18 * math.cos(alpha) / 20)
        self.assertAlmostEqual(
            g["land_mm"], 40 * (half + math.tan(alpha) - alpha - math.tan(a) + a)
        )

    def test_backlash_over_tolerance_rectangle(self):
        c = case()
        r = spur.compute(c)
        self.assertAlmostEqual(r["mesh"][1]["nominal_backlash_mm"], 0.12)
        base = math.cos(math.radians(20))
        samples = []
        for i in range(41):
            center = 44.975 + 0.05 * i / 40
            angle = math.acos(45 * base / center)
            for thin in (0.05, 0.06, 0.07):
                for second in (0.05, 0.06, 0.07):
                    tooth = 0
                    for z, d in [(18, thin), (27, second)]:
                        h = profile.describe(dict(c["pinion"], teeth=z, thin_mm=d))[
                            "base_angle_rad"
                        ]
                        tooth += 2 * center * z / 45 * (h + angle - math.tan(angle))
                    samples.append(math.tau * center / 45 - tooth)
        self.assertAlmostEqual(min(samples), r["min_backlash_mm"])
        self.assertAlmostEqual(max(samples), r["max_backlash_mm"])

    def test_contact_ratio_from_approach_and_recess(self):
        r = spur.compute(case())
        a = math.radians(20)
        path = sum(
            math.sqrt((z + 2) ** 2 - (z * math.cos(a)) ** 2) - z * math.sin(a) for z in (18, 27)
        )
        self.assertAlmostEqual(path / (2 * math.pi * math.cos(a)), r["mesh"][1]["contact_ratio"])
        self.assertEqual(r["min_contact_ratio"], min(x["contact_ratio"] for x in r["mesh"]))

    def test_hertz_at_pitch_and_endpoints(self):
        r = spur.compute(case())
        a = math.radians(20)
        inverse_radius = (1 / 18 + 1 / 27) / math.sin(a)
        expected = math.sqrt(
            1.4
            * (8000 / 18 / math.cos(a))
            * 205000
            * inverse_radius
            / (2 * (1 - 0.3**2) * math.pi * 16)
        )
        self.assertAlmostEqual(expected, r["contact"][4]["pressure_MPa"])
        self.assertGreater(r["max_contact_MPa"], expected)
        self.assertEqual(r["governing_contact"]["point"], "approach")
        self.assertEqual(r["governing_contact"]["station"], "tight")

    def test_bending_and_contact_scale(self):
        c = case()
        r = spur.compute(c)
        self.assertAlmostEqual(r["max_bending_MPa"], 1.4 * 8000 * 2.5 / 44.975 / (16 * 2 * 0.29))
        heavy = spur.compute(dict(c, input_Nm=32))
        self.assertAlmostEqual(heavy["max_bending_MPa"] / r["max_bending_MPa"], 4)
        self.assertAlmostEqual(heavy["max_contact_MPa"] / r["max_contact_MPa"], 2)
        self.assertIn("wheel.bending_ratio", heavy["failed"])

    def test_unequal_materials_and_output_gear_limit(self):
        c = case()
        c["wheel_material"].update(nu=0.25, E_MPa=100000, contact_limit_MPa=450)
        r = spur.compute(c)
        self.assertEqual(r["failed"], ["wheel.surface_ratio"])
        self.assertLess(r["max_contact_MPa"], spur.compute(case())["max_contact_MPa"])

    def test_face_overlap_across_offsets(self):
        c = case()
        c["wheel"]["face_mm"] = 12
        for dz, b in ((2, 12), (-4, 8), (8, 8), (16, 0), (-13, 0)):
            r = spur.compute(dict(c, axial_offset_mm=dz))
            self.assertEqual(r["overlap_mm"], b)
            if not b:
                self.assertIn("no_face_overlap", r["failed"])
                self.assertNotIn("max_contact_MPa", r)

    def test_invalid_or_mismatched_profile(self):
        c = case()
        for change in (
            dict(teeth=18.1),
            dict(teeth=True),
            dict(module_mm=2.1),
            dict(pressure_deg=25),
            dict(bore_mm=31),
            dict(thin_mm=2),
            dict(fillet_mm=1.99),
            dict(face_mm=0),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                spur.compute(dict(c, pinion={**c["pinion"], **change}))

    def test_invalid_rating_inputs(self):
        c = case()
        for change in (
            dict(load_factor=0.8),
            dict(center_tolerance_mm=-1),
            dict(max_error_ratio=1),
            dict(input_Nm=float("nan")),
            dict(min_contact_ratio=1),
            dict(max_backlash_mm=0.01),
            dict(wheel_material=dict(c["wheel_material"], nu=0.5)),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                spur.compute({**c, **change})

    def test_interference_blocks_contact(self):
        for center, reason in [
            (42, "no_common_tangent"),
            (44.5, "involute_interference"),
            (44.8, "tip_blend_envelope"),
            (46, "contact_continuity"),
            (53, "pitch_outside_flank"),
        ]:
            r = spur.compute(dict(case(), center_mm=center))
            self.assertIn(reason, r["failed"])
            self.assertEqual(r["contact"], [])

    def test_undercut_screen(self):
        c = case()
        c["pinion"]["teeth"] = 17
        c["center_mm"] = 44
        self.assertIn("pinion.rack_undercut", spur.compute(c)["failed"])

    def test_rejections_are_distinct(self):
        c = case()
        for k, v, reason in (
            ("min_backlash_mm", 0.09, "tight_backlash"),
            ("max_backlash_mm", 0.15, "loose_backlash"),
            ("min_rim_mm", 10, "pinion.rim"),
            ("min_land_mm", 1.3, "pinion.tip_land"),
            ("min_clearance_mm", 0.48, "root_clearance"),
            ("target_ratio", 2, "ratio_error"),
        ):
            r = spur.compute({**c, k: v})
            self.assertIn(reason, r["failed"])
            self.assertTrue(acceptance.verdict("spur", {**c, k: v}, r))

    def test_mesh_phase_general_centerline_and_period(self):
        c = case()
        for angle in (-133, 0, 64, 180):
            for shift in (0, 360 / 27, -360 / 27):
                actual = profile.bind(dict(occurrences=["A", "B"]), mount(c, angle, shift))
                self.assertAlmostEqual(actual["phase_rad"], 0)
                self.assertAlmostEqual(actual["center_mm"], 45)
        actual = profile.bind(dict(occurrences=["A", "B"]), mount(c, 33, 0.1))
        self.assertIn("phase_or_binding", spur.compute({**c, **actual})["failed"])

    def test_mount_substitutions_and_unbound_reads(self):
        c = case()
        for keys in (["A", "A"], ["A", "C"], ["A"], "AB"):
            with self.assertRaises(ValueError):
                profile.bind(dict(occurrences=keys), mount(c))
        for field in ("pinion", "wheel", "phase_rad", "axial_offset_mm", "center_mm"):
            with self.assertRaises(ValueError):
                profile.bind(dict(occurrences=["A", "B"], **{field: 0}), mount(c))
        a = dict(id="X", solver="spur", case=c, read={"x": ["mesh.0.tangential_N", "N"]})
        with self.assertRaisesRegex(ValueError, "decision metric"):
            design.analysis_inputs(a, {}, None)

    def test_cad_required_for_occurrences(self):
        study = load(SRC)
        study["screen"]["analyses"][0]["case"] = dict(occurrences=["Pinion", "Wheel"])
        with self.assertRaisesRegex(ValueError, "geometry analysis"):
            design.validate(study)

    def test_roll_uses_all_samples_and_requires_overlap(self):
        c = case()
        m = dict(
            id="Mesh", a="A", b="B", kind="roll", stations=8, min_gap_mm=0.03, min_overlap_mm=10
        )
        f = dict(id="Mesh", gaps_mm=[0.06 * math.cos(math.radians(20))] * 8)
        self.assertTrue(interfaces.assess(m, f, mount(c)["gears"])["passed"])
        self.assertFalse(
            interfaces.assess(m, f, mount(dict(c, axial_offset_mm=7))["gears"])["passed"]
        )
        f["gaps_mm"][4] += 0.001
        self.assertFalse(interfaces.assess(m, f, mount(c)["gears"])["passed"])
        f["gaps_mm"].pop()
        with self.assertRaisesRegex(ValueError, "rolling observations"):
            interfaces.assess(m, f, mount(c)["gears"])

    def test_altered_result_and_traces(self):
        c = case()
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            r = spur.solve(c, folder, None)
            for edit in (
                dict(surface_ratio=0),
                dict(max_contact_MPa=1),
                dict(geometry=[]),
                dict(status="FAILED"),
            ):
                with self.assertRaises(ValueError):
                    acceptance.verdict("spur", c, {**r, **edit})
            for file in solver_records.TABLES["spur"]:
                path = folder / file
                raw = path.read_bytes()
                path.write_bytes(raw + b"0,1\n")
                with self.assertRaises(ValueError):
                    solver_records.verify("spur", c, r, folder)
                path.write_bytes(raw)
            solver_records.verify("spur", c, r, folder)

    def test_no_credit_for_false_pass(self):
        c = case(0)
        r = spur.compute(c)
        self.assertEqual(r["verification_failures"], 2)
        with self.assertRaises(ValueError):
            acceptance.verdict(
                "spur", c, dict(r, status="CHECKED", failed=[], verification_failures=0)
            )


@unittest.skipUnless(importlib.util.find_spec("cadquery"), "engineering profile")
class SpurEngineering(unittest.TestCase):
    def test_direct_fillet_join_at_large_count(self):
        from cad import inspect_step

        p = dict(case()["wheel"], teeth=50)
        self.assertGreater(profile.describe(p)["start_roll"], 0)
        with TemporaryDirectory() as d:
            path = Path(d) / "gear.step"
            profile.solid(p).exportStep(str(path))
            (body,) = inspect_step(path)
            self.assertAlmostEqual(body.Volume() / profile.volume(p), 1, delta=2e-7)
            arcs = profile.measure(body, [0, 0, 0])
            profile.verify_arcs(p, [0, 0, 0], 0, arcs)
            with self.assertRaisesRegex(ValueError, "indexing"):
                profile.verify_arcs(p, [0, 0, 0], 1, arcs)

    def test_assembly_rejects_untracked_profile_edits(self):
        c = load(SRC)
        env, _ = list(design.combinations(c, SRC.parent))[1]
        model = resolve(c["assembly"], env)
        model["occurrences"][0]["rotate_deg"] = [1, 0, 0]
        with self.assertRaisesRegex(ValueError, "place gear"):
            profile.records(model, {})
        model["definitions"][0]["features"].append(
            dict(shape="cylinder", action="cut", diameter_mm=4, length_mm=30)
        )
        with self.assertRaisesRegex(ValueError, "complete part"):
            profile.records(model, {})

    def test_gear_selection_step_and_replay(self):
        from cad import inspect_step

        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "study"
            execute(design.solve, SRC, out)
            v = runcheck.verify(SRC, out, pin=sha(out / "manifest.json"), details=True)
            self.assertTrue(v["receipt_checked"])
            self.assertEqual((v["selected"], v["candidates"]), ("D0002", 50))
            self.assertEqual(v["details"]["search"]["ranked"], 9)
            self.assertIn("surface_ratio", runcheck.rows(out / "candidates.csv")[0]["reasons"])
            a, b = v["details"]["gears"]
            self.assertTrue(b["mounted"] and not a["mounted"])
            self.assertEqual(a["teeth"], [18, 27])
            self.assertAlmostEqual(b["min_backlash_mm"], 0.081794256)
            self.assertAlmostEqual(b["max_contact_MPa"], 1127.839638, places=5)
            for k in spur.METRICS:
                self.assertAlmostEqual(a[k], b[k])
            self.assertIn(
                "Backlash and active contact", (out / "report.html").read_text(encoding="utf-8")
            )
            for leaf in solver_records.TABLES["spur"]:
                self.assertTrue(
                    any(p.endswith("/" + leaf) for p in v["details"]["analyses"].values())
                )
            folder = out / "search/D0002/assembly"
            self.assertEqual(len(inspect_step(folder / "assembly.step")), 4)
            path = folder / "output.json"
            data = load(path)
            self.assertEqual(data["interference_mm3"], [])
            for key in ("mates", "part_mates"):
                fits = data[key]
                self.assertTrue(all(row["passed"] for row in fits))
                self.assertEqual(fits[-1]["stations"], 16)
                self.assertLess(fits[-1]["max_difference_mm"], 1e-5)
                self.assertAlmostEqual(fits[-1]["min_gap_mm"], 0.05638155, places=6)
            for key, side in (("Pinion", "pinion"), ("Wheel", "wheel")):
                (body,) = inspect_step(folder / "parts" / (key + ".step"))
                self.assertAlmostEqual(body.Volume() / profile.volume(case()[side]), 1, delta=2e-7)
            data["gears"]["Wheel"]["arcs"]["parts"][0]["radius_mm"] += 0.1
            dump(path, data)
            manifest = load(out / "manifest.json")
            manifest["files_sha256"][path.relative_to(out).as_posix()] = sha(path)
            dump(out / "manifest.json", manifest)
            with self.assertRaisesRegex(ValueError, "STEP|gear"):
                runcheck.verify(SRC, out)
