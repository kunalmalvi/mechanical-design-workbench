"""Mechanical interface regression and independent dimensional checks."""

import math
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import importlib.util

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import load
from engineering_math import resolve, qty
import design, drive_model, drivetrain, fasteners, interfaces, runcheck


def fit():
    return dict(
        id="Journal",
        kind="fit",
        a="Axle",
        b="Hub",
        shaft_mm=20,
        bore_mm=20,
        max_offset_mm=0,
        min_overlap_mm=10,
        clearance_mm=[0, 0],
        thermal=dict(
            basis="Independent measured bounds at assembly",
            shaft_delta_K=[0, 10],
            bore_delta_K=[0, 40],
            shaft_ppm_K=12,
            bore_ppm_K=23,
            free_clearance_mm=[0.01, 0.02],
            allowed_mm=[0.005, 0.035],
        ),
    )


def observed():
    return dict(
        id="Journal",
        shaft_mm=20,
        bore_mm=20,
        axis_offset_mm=0,
        axis_sine=0,
        shaft_length_mm=30,
        bore_start_mm=10,
        bore_end_mm=20,
    )


class FitLimits(unittest.TestCase):
    def test_hot_hub_too_loose(self):
        result = interfaces.assess(fit(), observed())
        self.assertFalse(result["passed"])
        self.assertAlmostEqual(result["hot_max_mm"], 0.0384)
        self.assertAlmostEqual(result["hot_min_mm"], 0.0076)
        self.assertEqual(result["failed"], "thermal_maximum")

    def test_temperature_can_erase_interference(self):
        m = fit()
        m["thermal"].update(free_clearance_mm=[-0.015, -0.010], allowed_mm=[-0.025, -0.004])
        result = interfaces.assess(m, observed())
        self.assertAlmostEqual(result["hot_max_mm"], 0.0084)
        self.assertFalse(result["passed"])

    def test_negative_thermal_coefficient(self):
        m = fit()
        m["thermal"]["bore_ppm_K"] = -23
        result = interfaces.assess(m, observed())
        self.assertAlmostEqual(result["hot_min_mm"], -0.0108)
        self.assertAlmostEqual(result["hot_max_mm"], 0.02)
        self.assertEqual(result["failed"], "thermal_minimum")

    def test_thermal_and_installed_constraints_are_cumulative(self):
        m = fit()
        m["thermal"]["allowed_mm"] = [0, 0.050]
        m["max_offset_mm"] = 0.1
        r = interfaces.assess(m, dict(observed(), axis_offset_mm=0.01))
        self.assertEqual(r["failed"], "radial_gap")

    def test_invalid_temperature_interval(self):
        m = fit()
        m["thermal"]["shaft_delta_K"] = [30, 10]
        with self.assertRaises(ValueError):
            interfaces.assess(m, observed())

    def test_thermal_coefficient_units(self):
        p = dict(shaft_ppm_K=dict(calc="cte", unit="ppm/K"))
        self.assertAlmostEqual(resolve(p, {"cte": qty(0.000012, "1/K")})["shaft_ppm_K"], 12)
        p["shaft_ppm_K"]["unit"] = "K"
        with self.assertRaises(ValueError):
            resolve(p, {"cte": qty(12, "K")})

    def test_press_load_must_cover_thermal_fit(self):
        p = study(ROOT / "assets/cases/design-drivetrain.json", 18)
        t = fit()["thermal"]
        t.update(free_clearance_mm=[-0.014, -0.011], allowed_mm=[-0.040, 0.04])
        p["model"]["mates"][0]["thermal"] = t
        self.assertIn("DriverShaft.pressure_range", drivetrain.compute(p)["failed"])
        t.update(shaft_delta_K=[0, 0], bore_delta_K=[0, 0])
        self.assertEqual(drivetrain.compute(p)["status"], "CHECKED")


def tool():
    return dict(
        basis="Synthetic torque calibration",
        target_Nm=6,
        error_ratio=0.05,
        nut_factor=[0.18, 0.21],
        prevailing_Nm=[0.1, 0.2],
    )


class TorqueWindows(unittest.TestCase):
    def test_independent_extremes_and_inverse_window(self):
        c = dict(shaft_mm=8, joint=dict(preload_range_N=[3200, 4400], tightening=tool()))
        t = fasteners.tightening(c)
        self.assertAlmostEqual(t["predicted_min_N"], 5.5 / 0.00168)
        self.assertAlmostEqual(t["predicted_max_N"], 6.2 / 0.00144)
        self.assertAlmostEqual(t["target_min_Nm"], (3200 * 0.00168 + 0.2) / 0.95)
        self.assertAlmostEqual(t["target_max_Nm"], (4400 * 0.00144 + 0.1) / 1.05)
        self.assertTrue(t["tightening_passed"])

    def test_impossible_torque_band(self):
        c = dict(shaft_mm=8, joint=dict(preload_range_N=[3700, 3800], tightening=tool()))
        t = fasteners.tightening(c)
        self.assertGreater(t["target_min_Nm"], t["target_max_Nm"])
        self.assertLess(t["torque_reserve_Nm"], 0)
        self.assertFalse(t["tightening_passed"])

    def test_torque_can_reject_acceptable_clamp(self):
        import loadpath
        from test_fasteners import cycle

        c = cycle()
        self.assertFalse(loadpath.trace(c, None)["failed"])
        k = next(
            n["bolts"]["connection"]
            for n in c["nodes"]
            if "bolts" in n and "connection" in n["bolts"]
        )
        k["joint"]["tightening"] = dict(tool(), target_Nm=1)
        result = loadpath.trace(c, None)
        self.assertFalse(result["preload_windows"][0]["passed"])
        self.assertTrue(all("tightening" in r["failed"] for r in result["joint_checks"]))
        self.assertTrue(all(r["fatigue_status"] == "BLOCKED" for r in result["joint_checks"]))
        self.assertGreater(result["verification_failures"], 0)

    def test_invalid_calibration(self):
        for k, v in (
            ("error_ratio", 1),
            ("nut_factor", [0, 0.2]),
            ("prevailing_Nm", [2, 1]),
            ("target_Nm", False),
        ):
            c = dict(
                shaft_mm=8, joint=dict(preload_range_N=[3250, 4400], tightening={**tool(), k: v})
            )
            with self.assertRaises(ValueError):
                fasteners.tightening(c)


SOURCE = ROOT / "assets/cases/design-coupling.json"


def study(src=SOURCE, n=6):
    case = load(src)
    env, _ = list(design.combinations(case, src.parent))[n - 1]
    env.update({k: qty(*v) for k, v in case["loads"]["normal"].items()})
    return resolve(drive_model.expand(case["screen"]["analyses"][0], case)["case"], env)


def shaft_hub(index=0):
    model = study()["model"]
    c = model["couplings"][index]
    ids = [c["shaft"], c["hub"]]
    model["definitions"] = [v for v in model["definitions"] if v["id"] in [k + "Part" for k in ids]]
    model["occurrences"] = [v for v in model["occurrences"] if v["id"] in ids]
    model["mates"] = [v for v in model["mates"] if v["b"] == ids[1] and v["a"] == ids[0]]
    model["couplings"] = [c]
    model["definitions"][1]["features"] = [
        dict(shape="boss", diameter_mm=40, bore_mm=20, height_mm=16)
    ]
    model["occurrences"][1]["rotate_deg"] = [0, 0, 0]
    return model


class SeatModel(unittest.TestCase):
    def test_flank_loads_and_engagement(self):
        r = drivetrain.compute(study())
        a, b = [x for x in r["connections"] if x["block"] == "Overload"]
        self.assertAlmostEqual(a["engaged_mm"], 14.5 - 5)
        self.assertAlmostEqual(a["flank_N"], 12100 / 7.5)
        self.assertAlmostEqual(a["contact_MPa"], 12100 / 7.5 / 9.5 / 2)
        self.assertAlmostEqual(b["flank_N"], 18150 / 10 / 4)
        self.assertEqual(b["root_mm"], 20)
        self.assertEqual(b["effective_teeth"], 4)
        self.assertEqual({a["endplay_mm"], b["endplay_mm"]}, {0.24})
        self.assertEqual(r["status"], "CHECKED")

    def test_key_corner_lash(self):
        a = drivetrain.compute(study())["connections"][0]
        t = math.radians(a["lash_deg"] / 2)
        self.assertAlmostEqual(12 * math.sin(t) + 2.5 * math.cos(t), 2.525)

    def test_lash_can_govern(self):
        c = study()
        c["model"]["couplings"][0]["max_lash_deg"] = 0.1
        self.assertIn("DriverShaft.flank_lash", drivetrain.compute(c)["failed"])

    def test_retainer_capacity_not_per_pair(self):
        c = study()
        c["model"]["couplings"][0]["rings"]["capacity_N"] = 100
        r = drivetrain.compute(c)
        self.assertEqual(r["connections"][0]["retention_ratio"], 1.5)
        self.assertIn("Start.DriverShaft.retention", r["failed"])

    def test_both_grooves_are_stress_sections(self):
        r = drivetrain.compute(study())
        for shaft in ("DriverShaft", "DrivenShaft"):
            sites = {x["notch"] for x in r["sections"] if x["shaft"] == shaft}
            self.assertTrue({"RingLeft", "HubRoot", "RingRight"} <= sites)
        c = study()
        c["model"]["couplings"][1]["rings"]["root_factor"] = 10
        self.assertIn("DrivenShaft.fatigue_ratio", drivetrain.compute(c)["failed"])

    def test_duplicate_geometry_rejected(self):
        for k in ("retention_capacity_N", "engaged_mm", "teeth", "shaft_depth_mm"):
            c = study()
            c["output"]["connection"][k] = 1
            with self.assertRaises(ValueError):
                drivetrain.compute(c)

    def test_smooth_seat_cannot_override_machining(self):
        c = study()
        c["input"]["connection"] = study(ROOT / "assets/cases/design-drivetrain.json", 18)["input"][
            "connection"
        ]
        with self.assertRaisesRegex(ValueError, "bind the machined"):
            drivetrain.compute(c)

    def test_incompatible_interfaces(self):
        for item in (
            dict(teeth=60),
            dict(teeth=5.25),
            dict(top_gap_mm=0.00001),
            dict(length_mm=17),
            dict(side_gap_mm=-0.1),
            dict(hub="Driver"),
        ):
            c = study()
            c["model"]["couplings"][1].update(item)
            with self.assertRaises(ValueError):
                drivetrain.compute(c)

    def test_mounting_variation_can_reject(self):
        for field, value, reason in (
            ("max_float_mm", 0.2, "endplay"),
            ("max_float_mm", 0.25, None),
        ):
            c = study()
            c["model"]["couplings"][0]["rings"][field] = value
            r = drivetrain.compute(c)
            self.assertEqual(bool(r["failed"]), bool(reason))

    def test_ring_and_key_volumes(self):
        import couplings

        m = shaft_hub()
        original = deepcopy(m)
        model, plans = couplings.expand(m)
        self.assertEqual(m, original)
        self.assertEqual(len(model["occurrences"]), 5)
        key, left, right = plans["DriverLock"]["aux"]
        self.assertAlmostEqual(key["volume_mm3"], 4.5 * (9.5 * 5 + math.pi * 2.5**2))
        for ring in (left, right):
            self.assertAlmostEqual(ring["volume_mm3"], 1.2 * math.pi * (12**2 - 9.4**2) * 336 / 360)

    def test_cannot_reuse_blank_or_collide_with_generated_names(self):
        import couplings

        for k in ("DriverLockKey", "Spare"):
            m = shaft_hub()
            m["occurrences"].append(dict(id=k, part="DriverPart" if k == "Spare" else "Other"))
            with self.assertRaises(ValueError):
                couplings.expand(m)

    def test_groove_cannot_cut_bearing(self):
        c = study()
        c["model"]["occurrences"][2]["at_mm"][2] = 30
        with self.assertRaisesRegex(ValueError, "seat overlap"):
            drivetrain.compute(c)

    def test_select_looser_and_tighter_thermal_limits(self):
        c = study()
        c["model"]["mates"][0]["thermal"]["allowed_mm"][1] = 0.017
        self.assertIn("DriverShaft.thermal_fit", drivetrain.compute(c)["failed"])
        c["model"]["mates"][0]["thermal"].update(
            free_clearance_mm=[0, 0.005], allowed_mm=[-0.02, 0.02]
        )
        self.assertIn("DriverShaft.pilot_interference", drivetrain.compute(c)["failed"])


@unittest.skipUnless(importlib.util.find_spec("cadquery"), "engineering profile")
class CouplingEngineering(unittest.TestCase):
    def test_detailed_drive_and_service_evidence(self):
        from caseio import execute, sha
        from cad import inspect_step

        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "run"
            execute(design.solve, SOURCE, folder)
            results = runcheck.verify(
                SOURCE, folder, pin=sha(folder / "manifest.json"), details=True
            )
            self.assertEqual(results["selected"], "D0006")
            self.assertEqual(results["details"]["search"]["ranked"], 1)
            path = folder / "search" / "D0006" / "assembly"
            cad = load(path / "output.json")
            self.assertEqual(len(inspect_step(path / "assembly.step")), 13)
            self.assertEqual(len(list((path / "parts").glob("*.step"))), 13)
            self.assertFalse(cad["interference_mm3"])
            self.assertEqual(cad["coupling_checks"][1]["exit"], "Right")
            self.assertEqual(
                [x["failed"] for x in cad["service_routes"] if not x["passed"]],
                ["withdraw/DriverNear"] * 2,
            )
            self.assertAlmostEqual(
                cad["total_mass_kg"], drivetrain.compute(study())["mass_kg"], delta=1e-6
            )
            self.assertIn("Machined shaft connections", (folder / "report.html").read_text())
            for src in ("parts", "assembly"):
                bad = deepcopy(cad)
                bad["coupling_measurements"][src]["DrivenLock"]["dimensions"]["rib8.width"] -= 0.03
                with self.assertRaisesRegex(ValueError, "STEP feature"):
                    runcheck.verify_interfaces(path, study()["model"], bad)
                bad = deepcopy(cad)
                del bad["coupling_measurements"][src]["DrivenLock"]["routes"]["Left"]["withdraw"][
                    "DriverNear"
                ]
                with self.assertRaisesRegex(ValueError, "unexamined obstacle"):
                    runcheck.verify_interfaces(path, study()["model"], bad)
            part = path / "parts" / "DriverLockRight.step"
            part.unlink()
            with self.assertRaisesRegex(ValueError, "missing assembly"):
                runcheck.verify_interfaces(path, study()["model"], cad)

    def test_service_blocked_by_both_shoulders(self):
        import assembly

        m = shaft_hub()
        s = m["definitions"][0]["features"][0]
        s.update(
            sections=[
                dict(id="A", diameter_mm=26, length_mm=15),
                dict(id="B", diameter_mm=20, length_mm=70),
                dict(id="C", diameter_mm=26, length_mm=27),
            ],
            fillets=[dict(id="Shoulder1", radius_mm=0.75), dict(id="Shoulder2", radius_mm=0.75)],
        )
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            cad = assembly.generate(m, path, {})
            self.assertEqual(cad["verification_failures"], 1)
            self.assertEqual(cad["coupling_checks"][0]["failed"], "service")
            self.assertTrue(all("shaft_step" in r["failed"] for r in cad["service_routes"]))
            runcheck.verify_interfaces(path, m, cad, allow_rejected=True)

    def test_hub_without_gears_and_spline_phase(self):
        import assembly
        from cad import inspect_step
        from coupling_cad import measure

        m = shaft_hub(1)
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            cad = assembly.generate(m, path, {})
            self.assertEqual(cad["verification_failures"], 0)
            self.assertEqual(cad["coupling_checks"][0]["exit"], "Left Right")
            runcheck.verify_interfaces(path, m, cad)
            parts = {k: inspect_step(path / "parts" / (k + ".step"))[0] for k in cad["parts"]}
            parts["Driven"] = parts["Driven"].rotate((50, 0, 0), (50, 0, 1), 1)
            with self.assertRaisesRegex(ValueError, "misclocked"):
                measure(parts, cad["couplings"]["DrivenLock"])

    def test_tool_collision_even_when_hub_fits(self):
        import assembly

        m = shaft_hub()
        m["couplings"][0]["rings"]["tool_mm"] = 52
        m["definitions"].append(
            dict(
                id="Wall",
                features=[dict(shape="box", size_mm=[10, 10, 120])],
                material="Steel",
                revision="A",
            )
        )
        m["occurrences"].append(dict(id="Wall", part="Wall", at_mm=[22, -5, 0]))
        with TemporaryDirectory() as tmp:
            cad = assembly.generate(m, Path(tmp), {})
            self.assertFalse(cad["interference_mm3"])
            self.assertEqual(cad["verification_failures"], 1)
            self.assertTrue(all(r["failed"] == "ring_tool/Wall" for r in cad["service_routes"]))


class ConstraintStages(unittest.TestCase):
    def test_two_axial_stations_remove_tilt(self):
        import couplings

        _, plans = couplings.expand(study()["model"])
        for plan in plans.values():
            stages = list(couplings.constraint_stages(plan))
            self.assertEqual([v["free_dof"] for v in stages], [2, 1, 0])
            degenerate = list(couplings.constraint_stages(dict(plan, face=0)))
            self.assertEqual(degenerate[-1]["free_dof"], 2)

    def test_closed_ring_gap_rejected(self):
        import couplings

        m = shaft_hub()
        m["couplings"][0]["rings"]["split_deg"] = 0
        with self.assertRaises(ValueError):
            couplings.expand(m)
