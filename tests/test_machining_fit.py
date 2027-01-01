"""Manufacturing decisions, independently bounded fit extremes and reopened CAD evidence."""

import importlib.util
import sys
import unittest
from copy import deepcopy
from fractions import Fraction
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import load, dump, execute, sha
from engineering_math import resolve, qty
from interfaces import assess
import design, manufacturing, runcheck

SOURCE = ROOT / "assets/cases/design-machining.json"


def model():
    case = load(SOURCE)
    env, _ = list(design.combinations(case, SOURCE.parent))[5]
    return resolve(case["assembly"], env)


def observation():
    return dict(
        id="Left",
        shaft_mm=10.0,
        bore_mm=10.08,
        axis_offset_mm=0.004,
        axis_sine=0.0,
        shaft_length_mm=14.0,
        bore_start_mm=1.0,
        bore_end_mm=13.0,
        shaft_origin_mm=[-20, 0, -1],
        shaft_direction=[0, 0, 1],
        access=dict(
            entry_mm=[-19.996, 0, 12],
            direction=[0, 0, -1],
            depth_mm=12.0,
            throat_radius_mm=5.04,
            holder_gap_mm=2.9,
        ),
    )


class ProductionFit(unittest.TestCase):
    def setUp(self):
        self.m = model()["mates"][0]
        self.s = self.m["manufacturing"]
        self.f = observation()
        self.pin, self.hole = self.s["shaft"], self.s["bore"]

    def result(self):
        return assess(self.m, self.f)

    def test_size_and_position_at_temperature(self):
        # In micrometres. A cold bore at largest size gets 20 extra µm of position.
        gap = (
            (10092 * Fraction(9996, 10000) - 10006 * Fraction(10006, 10000)) / 2
            - 23
            - 2
        )
        r = self.result()
        self.assertAlmostEqual(1000 * r["min_radial_gap_mm"], float(gap))
        self.assertAlmostEqual(r["min_diametral_mm"], 0.0559676)
        self.assertAlmostEqual(r["max_diametral_mm"], 0.0980184)
        self.assertEqual(r["governing_corner"], 16)
        self.assertTrue(r["passed"])
        self.assertEqual(r["inspection"], "plan_only")
        self.assertAlmostEqual(r["margin_mm"], 0.00005)

    def test_interior_grid_all_material_modifiers(self):
        for a, b in product(("RFS", "MMC"), repeat=2):
            self.pin["condition"], self.hole["condition"] = a, b
            r = self.result()
            gaps = []
            for pin, hole, t1, t2 in product(
                range(9996, 10007, 2),
                range(10072, 10093, 4),
                [0, 15, 50],
                [-20, -3, 0, 10],
            ):
                delta = hole - pin + hole * t2 / 50000 - pin * t1 * 12e-6
                used = (10006 - pin if a == "MMC" else 0) + (
                    hole - 10072 if b == "MMC" else 0
                )
                gaps.append((delta - used) / 2 - 15)
            self.assertAlmostEqual(r["min_radial_gap_mm"] * 1000, min(gaps))

    def test_reference_even_if_hotter_only(self):
        self.hole["delta_K"] = [50, 100]
        self.pin["delta_K"] = [-50, -5]
        self.assertAlmostEqual(self.result()["min_radial_gap_mm"], 0.018)
        self.assertIn("maximum_diametral", self.result()["failed"])

    def test_separate_size_and_radial_governors(self):
        self.m["clearance_mm"] = [0.056, 0.098]
        self.s["min_radial_gap_mm"] = 0.013
        self.assertEqual(
            self.result()["failed"], "minimum_diametral maximum_diametral radial_gap"
        )

    def test_offset_and_engagement(self):
        self.m["max_offset_mm"] = 0.022
        self.s["axial_shift_mm"] = 1.501
        r = self.result()
        self.assertEqual(r["failed"], "axis_offset axial_overlap")
        self.assertAlmostEqual(r["min_overlap_mm"], 11.499)

    def test_form_separate_from_ra(self):
        gap = self.result()["min_radial_gap_mm"]
        self.pin["ra_process_max_um"] = 0.701
        self.assertEqual(self.result()["failed"], "shaft_finish")
        self.assertEqual(gap, self.result()["min_radial_gap_mm"])
        self.pin["form_radial_mm"] += 0.006
        self.assertIn("radial_gap", self.result()["failed"])

    def test_guard_bands_can_close(self):
        self.pin.update(size_uncertainty_mm=0.006, position_uncertainty_mm=0.007)
        self.assertEqual(
            self.result()["failed"], "shaft_size_window shaft_position_window"
        )

    def readings(self):
        self.pin["reading"] = dict(
            trace="Pin number 31", size_mm=10, position_diameter_mm=0.005, ra_um=0.7
        )
        self.hole["reading"] = dict(
            trace="Bore number 31", size_mm=10.08, position_diameter_mm=0.014, ra_um=0.7
        )

    def test_credit_only_guaranteed_departure(self):
        self.readings()
        r = self.result()
        self.assertTrue(r["passed"])
        self.assertEqual(r["inspection"], "paired")
        self.hole["reading"]["position_diameter_mm"] += 0.0001
        self.assertEqual(self.result()["failed"], "bore_position_reading")

    def test_no_rfs_bonus_or_size_escape(self):
        self.readings()
        self.pin["reading"].update(position_diameter_mm=0.0051, ra_um=0.71)
        self.hole["reading"]["size_mm"] = 10.0911
        self.assertEqual(
            set(self.result()["failed"].split()),
            {"shaft_position_reading", "shaft_ra_reading", "bore_size_reading"},
        )

    def test_external_mmc_sign(self):
        self.readings()
        self.pin["condition"] = "MMC"
        self.pin["reading"]["position_diameter_mm"] = 0.010
        self.assertTrue(self.result()["passed"])
        self.pin["reading"]["size_mm"] += 0.001
        self.assertIn("shaft_position_reading", self.result()["failed"])

    def test_paired_readings_only(self):
        self.readings()
        del self.hole["reading"]
        with self.assertRaisesRegex(ValueError, "paired"):
            self.result()

    def test_incompatible_budgets(self):
        for key in ("variation", "thermal"):
            with self.assertRaisesRegex(ValueError, "replaces"):
                assess(self.m | {key: {}}, self.f)

    def test_invalid_controls(self):
        for k, v in [
            ("process", "TBD"),
            ("condition", "LMC"),
            ("datum_frame", ""),
            ("delta_K", [0, -10]),
            ("deviation_mm", [-11, 0]),
            ("ppm_K", True),
            ("form_radial_mm", -1),
            ("ra_limit_um", 0),
            ("delta_K", [0, 1, 2]),
            ("ra_process_max_um", float("nan")),
            ("position", 0.01),
        ]:
            with self.subTest(k=k), self.assertRaises(ValueError):
                s = self.s | {"shaft": self.pin | {k: v}}
                assess(self.m | dict(manufacturing=s), self.f)

    def test_dimensions_in_micrometres(self):
        env = dict(r=qty(0.0008, "mm"))
        r = resolve(dict(ra_limit_um=dict(calc="r", unit="um")), env)
        self.assertEqual(r["ra_limit_um"], 0.8)
        for k, u in (("ra_limit_um", "mm"), ("ppm_K", "K"), ("form_radial_mm", "um")):
            with self.assertRaisesRegex(ValueError, "wrong input unit"):
                resolve({k: dict(calc="r", unit=u)}, env)

    def test_corner_count_and_boundary(self):
        data = manufacturing.evidence(
            [self.m], dict(assembly=[self.f], parts=[self.f]), {}
        )
        self.assertEqual([len(data[k]) for k in manufacturing.TABLES], [4, 40, 2])
        self.assertAlmostEqual(data["fit_limits"][1]["boundary_mm"], 10.064)
        self.assertAlmostEqual(data["fit_limits"][0]["boundary_mm"], 10.012)
        self.assertEqual(data["fit_corners"][-1]["source"], "parts")

    def test_pose_reconstructed(self):
        for change in (
            dict(bore_end_mm=13.1),
            dict(axis_offset_mm=0),
            dict(shaft_origin_mm=[-20, 1, -1]),
        ):
            with self.assertRaises(ValueError):
                assess(self.m, self.f | change)
        self.f["access"]["entry_mm"][1] = 0.2
        with self.assertRaisesRegex(ValueError, "selector"):
            self.result()

    def test_both_exports_must_agree(self):
        other = deepcopy(self.f)
        other["access"]["holder_gap_mm"] -= 0.001
        with self.assertRaisesRegex(ValueError, "STEP access"):
            manufacturing.evidence([self.m], dict(assembly=[self.f], parts=[other]), {})

    def test_opaque_limits_rejected(self):
        for change in [
            dict(direction=[0, 0, 1]),
            dict(direction=[0, 0, 2]),
            dict(min_gap_mm=0),
            dict(usable_mm=-1),
            dict(holder_diameter_mm=7),
        ]:
            with self.assertRaises(ValueError):
                assess(
                    self.m
                    | dict(
                        manufacturing=self.s | dict(boring=self.s["boring"] | change)
                    ),
                    self.f,
                )

    def test_bar_reach_and_holder(self):
        self.s["boring"].update(bar_diameter_mm=9.8, usable_mm=13)
        self.f["access"]["holder_gap_mm"] = 0.239
        self.assertEqual(
            self.result()["failed"], "bar_clearance holder_clearance tool_reach"
        )

    def test_shoulder_inside_bore(self):
        self.f["access"]["throat_radius_mm"] = 5
        self.assertEqual(self.result()["failed"], "through_path")

    def test_profile_control_is_required(self):
        self.f["access"]["throat_radius_mm"] = 5.1
        with self.assertRaisesRegex(ValueError, "impossible"):
            self.result()

    def test_misidentified_measurement_rejected(self):
        self.f["id"] = "Right"
        with self.assertRaises(ValueError):
            manufacturing.evidence(
                [self.m], dict(assembly=[self.f], parts=[self.f]), {}
            )

    def test_wrong_direction_and_impossible_strain(self):
        self.hole["ppm_K"] = 50000
        with self.assertRaises(ValueError):
            self.result()
        self.hole["ppm_K"] = 20
        self.f["access"]["direction"] = [0, 0, 1]
        with self.assertRaisesRegex(ValueError, "cutting direction"):
            self.result()

    def test_cannot_use_interrupted_pilot(self):
        with self.assertRaisesRegex(ValueError, "complete cylinders"):
            manufacturing.evidence([self.m], {}, {"lock": {"fit": self.m["id"]}})

    def test_ordinary_fit_records_unchanged(self):
        self.m.pop("manufacturing")
        for key in ("access", "shaft_direction", "shaft_origin_mm"):
            self.f.pop(key)
        self.assertEqual(self.result()["basis"], "nominal")
        self.assertEqual(manufacturing.evidence([self.m], {}, {}), {})


@unittest.skipUnless(importlib.util.find_spec("cadquery"), "engineering profile")
class MachiningEngineering(unittest.TestCase):
    def test_decision_and_review(self):
        import workbench as wb

        with TemporaryDirectory() as temp:
            root = Path(temp)
            plan = wb.seed(root, "fixture", "machining")
            receipt = wb.solve(root, "fixture", plan["input_sha256"])
            r = wb.inspect(root, "fixture", receipt["run_id"], receipt["record_sha256"])
            self.assertEqual(r["selected"], "D0006")
            self.assertIn("Boring access", r["review"]["artifacts"])
            self.assertEqual(r["review"]["state"], "HOLD")
            self.assertEqual(len(r["details"]["assembly"]["fit_limits"]), 8)
            folder = root / "runs/fixture" / receipt["run_id"] / "study"
            checks = runcheck.rows(folder / "candidates.csv")
            self.assertIn("radial_gap", checks[3]["reasons"])
            self.assertNotIn("holder_clearance", checks[3]["reasons"])
            self.assertIn("holder_clearance", checks[4]["reasons"])
            self.assertNotIn("radial_gap", checks[4]["reasons"])
            self.assertIn("Holder reserve", (folder / "report.html").read_text())
            path = folder / "search/D0006/assembly"
            output = load(path / "output.json")
            self.assertEqual(len(output["fit_corners"]), 80)
            self.assertAlmostEqual(output["bore_access"][0]["holder_gap_mm"], 2.9)
            for file in manufacturing.TABLES:
                bad = deepcopy(output)
                bad[file].pop()
                with self.assertRaisesRegex(ValueError, "manufacturing evidence"):
                    runcheck.verify_interfaces(path, model(), bad)
                data = path / (file + ".csv")
                contents = data.read_bytes()
                data.write_bytes(contents.replace(b"Left", b"Right", 1))
                with self.assertRaisesRegex(ValueError, "inconsistent"):
                    runcheck.verify_interfaces(path, model(), output)
                data.write_bytes(contents)

    def test_no_feasible_replay(self):
        c = load(SOURCE)
        c["parameters"] = dict(bore=["mm", 10.06], stickout=["mm", 16, 21])
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "tight.json"
            dump(source, c)
            out = root / "study"
            execute(design.solve, source, out)
            r = runcheck.verify(
                source, out, pin=sha(out / "manifest.json"), details=True
            )
            self.assertIsNone(r["selected"])
            self.assertIn("radial gap", (out / "report.html").read_text())
            rejected = out / "search/D0002/assembly"
            bad = load(rejected / "output.json")
            bad["mate_measurements"]["parts"][0]["access"]["holder_gap_mm"] = 0
            with self.assertRaises(ValueError):
                runcheck.verify_interfaces(
                    rejected, load(rejected / "model.json"), bad, allow_rejected=True
                )

    def test_reverse_approach_avoids_fence(self):
        import assembly

        c = model()
        for m in c["mates"]:
            m["manufacturing"]["boring"].update(direction=[0, 0, 1], usable_mm=16)
        with TemporaryDirectory() as temp:
            path = Path(temp)
            r = assembly.generate(c, path, {})
            self.assertEqual(r["verification_failures"], 0)
            for row in r["bore_access"]:
                self.assertAlmostEqual(row["entry_z_mm"], 0)
                self.assertAlmostEqual(row["holder_gap_mm"], 2.9)
            runcheck.verify_interfaces(path, c, r)

    def test_inspection_rejects_one_part(self):
        import assembly

        c = model()
        for m in c["mates"]:
            spec = m["manufacturing"]
            spec["shaft"]["reading"] = dict(
                trace="Pin " + m["id"],
                size_mm=10,
                position_diameter_mm=0.004,
                ra_um=0.45,
            )
            spec["bore"]["reading"] = dict(
                trace="Bore " + m["id"],
                size_mm=10.08,
                position_diameter_mm=0.011,
                ra_um=0.71 if m["id"] == "Right" else 0.6,
            )
        with TemporaryDirectory() as temp:
            path = Path(temp)
            r = assembly.generate(c, path, {})
            self.assertEqual(r["verification_failures"], 1)
            self.assertEqual([v["failed"] for v in r["mates"]], ["", "bore_ra_reading"])
            runcheck.verify_interfaces(path, c, r, allow_rejected=True)

    def test_rotated_approach(self):
        import assembly
        from cad import inspect_step

        c = model()
        for o in c["occurrences"]:
            o["rotate_deg"] = [0, 90, 0]
        for m in c["mates"]:
            m["manufacturing"]["boring"]["direction"] = [-1, 0, 0]
            for k in ("shaft_axis_mm", "bore_axis_mm"):
                x, y, z = m[k]
                m[k] = [
                    z + (0 if k.startswith("shaft") else 0.004),
                    y,
                    -x + (0 if k.startswith("shaft") else 0.004),
                ]
        with TemporaryDirectory() as temp:
            r = assembly.generate(c, Path(temp), {})
            self.assertEqual(r["verification_failures"], 0)
            self.assertAlmostEqual(r["bore_access"][0]["entry_x_mm"], 12.004)
            c["mates"][0]["manufacturing"]["boring"]["direction"] = [0, 0, -1]
            with self.assertRaisesRegex(ValueError, "off bore axis"):
                assembly.audit(
                    {
                        "Tool": inspect_step(Path(temp) / "parts/Tool.step")[0],
                        "Receiver": inspect_step(Path(temp) / "parts/Receiver.step")[0],
                    },
                    c["mates"],
                )

    def test_blind_floor_blocks_through_bar(self):
        import assembly

        c = model()
        for f in c["definitions"][1]["features"][1:3]:
            f["at_mm"][2] = 0.5
        with TemporaryDirectory() as temp:
            r = assembly.generate(c, Path(temp), {})
            self.assertTrue(all("through_path" in x["failed"] for x in r["mates"]))

    def test_service_allowances_from_swept_geometry(self):
        import assembly
        from test_couplings import shaft_hub

        c = shaft_hub()
        c["couplings"][0]["path_allowance"] = dict(
            basis="Study",
            moving_mm=0.04,
            obstacle_mm=0.05,
            setup_mm=0.01,
            min_gap_mm=0.12,
        )
        c["definitions"].append(
            dict(
                id="Wall",
                features=[dict(shape="box", size_mm=[8, 10, 120])],
                material="Steel",
                revision="A",
            )
        )
        c["occurrences"].append(dict(id="Wall", part="Wall", at_mm=[20.2, -5, 0]))
        for gap, passed in ((0.12, False), (0.09, True)):
            c["couplings"][0]["path_allowance"]["min_gap_mm"] = gap
            with TemporaryDirectory() as temp:
                path = Path(temp)
                r = assembly.generate(c, path, {})
                self.assertFalse(r["interference_mm3"])
                self.assertEqual(r["verification_failures"], int(not passed))
                for row in r["service_routes"]:
                    self.assertEqual(row["passed"], passed)
                    self.assertEqual(row["nearest"], "withdraw/Wall")
                    self.assertAlmostEqual(row["closest_mm"], 0.2)
                runcheck.verify_interfaces(path, c, r, allow_rejected=True)
