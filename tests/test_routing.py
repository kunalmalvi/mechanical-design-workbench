"""Process physics, stage economics and independently replayed decisions."""

import csv
from copy import deepcopy
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import dump, execute, load, sha
from engineering_math import qty
import acceptance, design, routing, runcheck, solver_records

CASES = ROOT / "assets/cases"


def case(kind="routing"):
    return load(CASES / ("design-" + kind + ".json"))


def process(kind="routing", index=8):
    c = case(kind)
    env, _ = list(design.combinations(c, CASES))[index - 1]
    return design.analysis_inputs(c["screen"]["analyses"][0], env, None)


def choice(c, i):
    op = c["stages"][i]
    return op["options"][int(op["pick"]) - 1]


class Operations(unittest.TestCase):
    def test_turn_and_grind_same_volume(self):
        a = routing.compute(process())["process"][0]
        b = routing.compute(process(index=12))["process"][0]
        for r in (a, b):
            self.assertAlmostEqual(r["volume_mm3"], math.pi * 24 * (15.16**2 - 15**2))
        self.assertAlmostEqual(a["active_s"], 27 / (0.06 * 1600) * 60)
        force = 2100 * 0.16 * 0.06 * 1.3
        self.assertAlmostEqual(a["equivalent_force_N"], force)
        self.assertAlmostEqual(a["torque_Nm"], force * 0.01516)
        self.assertAlmostEqual(b["active_s"], 0.16 / 0.012 + 3)
        speed = math.pi * 0.2 * 2800 / 60
        self.assertAlmostEqual(b["wheel_m_s"], speed)
        self.assertAlmostEqual(b["input_kW"], math.pi * 30.32 * 24 * 0.012 * 45 / 820)
        self.assertAlmostEqual(b["torque_Nm"], b["input_kW"] * 820 / speed * 0.1)

    def test_multiple_passes_and_peaks(self):
        c = process()
        op = choice(c, 0)
        op.update(passes=4, max_depth_mm=0.04)
        r = routing.compute(c)
        self.assertFalse(r["failed"])
        turn = r["process"][0]
        self.assertAlmostEqual(turn["radial_or_axial_depth_mm"], 0.04)
        self.assertAlmostEqual(turn["cut_path_mm"], 108)
        self.assertAlmostEqual(turn["auxiliary_s"], 4.8)
        op["max_depth_mm"] = 0.0399
        self.assertIn("Journal.radial_depth", routing.compute(c)["failed"])

    def test_raster_rounds_up_both_axes(self):
        p = routing.compute(process(index=6))["process"][1]
        self.assertEqual((p["lanes"], p["levels"], p["moves"]), (3, 2, 6))
        self.assertAlmostEqual(p["cut_path_mm"], 6 * 46)
        self.assertAlmostEqual(p["active_s"], 60 * 276 / 476)
        self.assertAlmostEqual(p["removal_mm3_s"], 6 * 0.6 * 476 / 60)
        self.assertAlmostEqual(p["input_kW"], 2100 * 1.3 * 6 * 0.6 * 476 / 60e6 / 0.82)
        self.assertAlmostEqual(p["volume_mm3"], 34 * 18 * 1.2)

    def test_drill_point_and_synchronous_reversal(self):
        c = process()
        drill, tap = routing.compute(c)["process"][2:]
        point = 2.5 * math.tan(math.radians(25))
        path = 2 * (2 + 9 + 1 + point)
        self.assertAlmostEqual(drill["cut_path_mm"], path)
        self.assertAlmostEqual(drill["active_s"], 60 * path / 255)
        self.assertAlmostEqual(drill["auxiliary_s"], 60 * path / 1400)
        self.assertAlmostEqual(drill["volume_mm3"], 2 * 9 * math.pi * 2.5**2)
        self.assertAlmostEqual(tap["active_s"], 2 * (1.5 + 1.125))
        self.assertAlmostEqual(tap["input_kW"], 4.2 * 2 * math.pi * (800 / 60) / 780)
        self.assertAlmostEqual(tap["pilot_min_mm"], 4.978)
        choice(c, 3).update(return_rpm=1500)
        self.assertTrue(
            {"Threads.rpm", "Threads.feed"} <= set(routing.compute(c)["failed"])
        )

    def test_pilot_guard_blocks_nominally_correct_hole(self):
        c = process()
        d = choice(c, 2)
        d["error_mm"] = 0.038
        self.assertFalse(routing.compute(c)["failed"])
        d["error_mm"] = 0.03801
        r = routing.compute(c)
        self.assertTrue(r["operations"][2]["passed"])
        self.assertEqual(r["failed"], ["Threads.pilot_min", "Threads.pilot_max"])

    def test_sheet_neutral_axis_force_and_profile(self):
        cut = routing.compute(process("fabrication", 5))["process"][0]
        blank = 77 + math.pi * 2.6
        self.assertAlmostEqual(cut["blank_mm"], blank)
        self.assertAlmostEqual(cut["active_s"], 120 * (blank + 80) / 1120)
        self.assertAlmostEqual(cut["press_kN"], 18.9)
        self.assertAlmostEqual(cut["auxiliary_s"], 3.65)

    def test_weld_volume_heat_loss_and_shrinkage(self):
        r = routing.compute(process("fabrication", 5))
        w = r["process"][1]
        self.assertAlmostEqual(w["active_s"], 35)
        self.assertAlmostEqual(w["heat_kJ_mm"], 21 * 140 * 35 * 0.8 / 140000)
        self.assertAlmostEqual(w["deposit_kg"], 0.63 * 7.85 / 1000)
        self.assertAlmostEqual(w["filler_kg"], 0.63 * 7.85 / 900)
        self.assertAlmostEqual(w["variable_consumables"], 0.005495 * 320)
        self.assertEqual((w["after_min_mm"], w["after_max_mm"]), (79.64, 79.88))
        self.assertEqual(
            routing.compute(process("fabrication", 1))["failed"],
            ["Shell.press_force", "Seam.heat_min"],
        )

    def test_machine_and_access_limits(self):
        for index, step, key, value, expected in [
            (8, 0, "max_input_kW", 0.08, "Journal.drive_input"),
            (8, 0, "max_torque_Nm", 0.39, "Journal.torque"),
            (8, 0, "speed_m_min", [50, 151], "Journal.cutting_speed_max"),
            (8, 0, "tool_life_s", 16, "Journal.continuous_cut"),
            (8, 1, "stepover_mm", 26, "Flat.stepover"),
            (8, 2, "flute_mm", 11, "Pilots.flute_length"),
            (8, 2, "max_thrust_N", 300, "Pilots.thrust"),
            (8, 3, "usable_mm", 12, "Threads.thread_reach"),
            (12, 0, "wheel_width_mm", 22, "Journal.wheel_width"),
            (12, 0, "max_wheel_m_s", 29, "Journal.wheel_speed"),
            (12, 0, "max_removal_mm3_s", 27, "Journal.removal_rate"),
        ]:
            with self.subTest(key=key):
                c = process(index=index)
                choice(c, step)[key] = value
                self.assertIn(expected, routing.compute(c)["failed"])

    def test_fabrication_limits(self):
        for i, k, v, reason in [
            (0, "max_thickness_mm", 2, "Shell.thickness"),
            (0, "min_radius_mm", 5, "Shell.bend_radius"),
            (0, "min_leg_mm", 33, "Shell.short_leg"),
            (0, "max_blank_mm", 85, "Shell.flat_length"),
            (0, "max_width_mm", 79, "Shell.flat_width"),
            (0, "angle_error_deg", 0.61, "Shell.angle_error"),
            (1, "max_current_A", 130, "Seam.current"),
            (1, "max_deposit_kg_h", 0.5, "Seam.deposit_rate"),
            (1, "travel_mm_min", 150, "Seam.heat_max"),
            (1, "shrink_mm", [0, 0.51], "Seam.after_weld_min"),
        ]:
            c = process("fabrication", 5)
            choice(c, i)[k] = v
            self.assertIn(reason, routing.compute(c)["failed"])

    def test_scrap_and_setup_reconciliation(self):
        c = process("fabrication", 5)
        c.update(good_units=90, stock_cost=11)
        choice(c, 0)["shop"].update(
            yield_ratio=0.8, rate_per_h=3600, setup_s=240, consumables=2
        )
        choice(c, 1)["shop"].update(
            yield_ratio=0.9, rate_per_h=1800, setup_s=100, consumables=3
        )
        r = routing.compute(c)
        a, b = r["operations"]
        self.assertEqual((a["expected_starts"], b["expected_starts"]), (125, 100))
        first = 120 * (157 + math.pi * 2.6) / 1120 + 3.65 + 9
        last = 35 + 3 + 14
        self.assertAlmostEqual(r["batch_s"], 340 + 125 * first + 100 * last)
        total = 125 * (11 + first + 2) + 100 * (last / 2 + 3 + 320 * 0.005495) + 290
        self.assertAlmostEqual(r["total_cost"], total)
        self.assertAlmostEqual(r["unit_cost"], total / 90)
        self.assertAlmostEqual(r["overall_yield_ratio"], 0.72)
        c["good_units"] = 180
        self.assertAlmostEqual(
            routing.compute(c)["unit_cost"], r["unit_cost"] - 290 / 180
        )

    def test_malformed_inputs(self):
        for i, key, value in [
            (0, "rpm", True),
            (0, "passes", 1.5),
            (0, "efficiency", 0),
            (0, "peak_factor", 0.999),
            (1, "teeth", 0),
            (1, "max_depth_mm", 0),
            (1, "stepover_mm", math.nan),
            (2, "point_deg", 180),
            (3, "pilot_mm", [5, 4]),
            (3, "pilot_mm", [4, 6]),
        ]:
            c = process()
            choice(c, i)[key] = value
            with self.assertRaises(ValueError):
                routing.compute(c)
        for k, v in [("yield_ratio", 0), ("setup_s", -1), ("rate_per_h", False)]:
            c = process()
            choice(c, 1)["shop"][k] = v
            with self.assertRaises(ValueError):
                routing.compute(c)

    def test_graph_and_process_contract(self):
        for action in range(8):
            c = process()
            steps = c["stages"]
            if action == 0:
                steps[3]["after"] = []
            if action == 1:
                steps[0]["after"] = ["Flat"]
            if action == 2:
                steps[3]["material"] = "Aluminum"
            if action == 3:
                steps.append(dict(deepcopy(steps[3]), id="DuplicateTap"))
            if action == 4:
                steps[0]["options"][1]["method"] = "drill"
            if action == 5:
                steps[0]["pick"] = 0
            if action == 6:
                steps[0]["options"][0]["id"] = "finishturn"
            if action == 7:
                steps[3]["spec"]["pilot"] = "Flat"
            with self.assertRaises(ValueError):
                routing.compute(c)

    def test_decision_must_cover_all_choices(self):
        for action in range(4):
            c = case()
            spec = c["screen"]["analyses"][0]["case"]
            if action == 0:
                c["parameters"]["finish"] = ["1", 1, 3]
            if action == 1:
                spec["stages"][0]["pick"]["calc"] = "finish+0"
            if action == 2:
                spec["stages"][1]["spec"]["length_mm"] = dict(
                    calc="mill * length", unit="mm"
                )
            if action == 3:
                spec["stages"][2]["pick"] = 1
            with self.assertRaises(ValueError):
                design.validate(c)

    def test_dimensions_and_currency(self):
        c = case("fabrication")
        env, _ = list(design.combinations(c, CASES))[4]
        a = c["screen"]["analyses"][0]
        env.update(
            price=qty(0.32, "INR/g"), rate=qty(4, "mm/s"), minimum=qty(350, "J/mm")
        )
        weld = a["case"]["stages"][1]
        opt = weld["options"][1]
        opt["travel_mm_min"] = dict(calc="rate", unit="mm/min")
        opt["filler_per_kg"] = dict(calc="price", unit="INR/kg")
        weld["spec"]["heat_kJ_mm"][0] = dict(calc="minimum", unit="kJ/mm")
        p = design.analysis_inputs(a, env, None)
        self.assertEqual(choice(p, 1)["travel_mm_min"], 240)
        self.assertAlmostEqual(choice(p, 1)["filler_per_kg"], 320)
        self.assertAlmostEqual(p["stages"][1]["spec"]["heat_kJ_mm"][0], 0.35)
        opt["filler_per_kg"]["unit"] = "INR/g"
        with self.assertRaises(ValueError):
            design.analysis_inputs(a, env, None)
        opt["filler_per_kg"]["unit"] = "USD/kg"
        with self.assertRaises(ValueError):
            design.analysis_inputs(a, env, None)

    def test_cannot_relax_drawing_through_definition(self):
        c = case()
        c["definitions"] = dict(a=["finish * length", "mm"], b=["a * 2", "mm"])
        c["constants"]["length"] = [0.01, "mm"]
        c["screen"]["analyses"][0]["case"]["stages"][0]["spec"]["tolerance_mm"] = dict(
            calc="b", unit="mm"
        )
        with self.assertRaisesRegex(ValueError, "cannot set drawing"):
            design.validate(c)

    def test_grinding_energy_units(self):
        c = case()
        env, _ = list(design.combinations(c, CASES))[11]
        env.update(energy=qty(45000, "J/cm^3"))
        a = c["screen"]["analyses"][0]
        a["case"]["stages"][0]["options"][2]["specific_J_mm3"] = dict(
            calc="energy", unit="J/mm^3"
        )
        r = design.analysis_inputs(a, env, None)
        self.assertAlmostEqual(choice(r, 0)["specific_J_mm3"], 45)

    def test_rejected_record_integrity(self):
        c = process(index=3)
        with TemporaryDirectory() as temp:
            root = Path(temp)
            r = routing.solve(c, root, None)
            solver_records.verify("routing", c, r, root)
            self.assertTrue(acceptance.verdict("routing", c, r))
            for k in solver_records.TABLES["routing"]:
                f = root / k
                orig = f.read_bytes()
                f.write_bytes(orig + orig.splitlines(keepends=True)[-1])
                with self.assertRaises(ValueError):
                    solver_records.verify("routing", c, r, root)
                f.write_bytes(orig)
            r.update(status="CHECKED", verification_failures=0, failed=[])
            with self.assertRaises(ValueError):
                acceptance.verdict("routing", c, r)


class RoutingStudy(unittest.TestCase):
    def run_study(self, kind, qty):
        t = TemporaryDirectory()
        self.addCleanup(t.cleanup)
        dest = Path(t.name) / "out"
        source = dest.parent / "case.json"
        c = case(kind)
        c["screen"]["analyses"][0]["case"]["good_units"] = qty
        dump(source, c)
        execute(design.solve, source, dest)
        receipt = runcheck.verify(
            source, dest, pin=sha(dest / "manifest.json"), details=True
        )
        self.assertTrue(receipt["receipt_checked"])
        with (dest / "routes.csv").open(encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), receipt["candidates"])
        for row in rows:
            self.assertTrue((dest / row["limits"]).is_file())
        self.assertIn("routes.csv", (dest / "report.html").read_text(encoding="utf-8"))
        return receipt, rows, dest, source

    def test_size_changes_process(self):
        for qty, expected, method, cost in [
            (120, "D0008", "FinishTurn", 136.1109068716),
            (200, "D0012", "PlungeGrind", 134.39793),
        ]:
            r, rows, _, _ = self.run_study("routing", qty)
            self.assertEqual(r["selected"], expected)
            selected = r["details"]["routing"][0]
            self.assertEqual(selected["choices"]["Journal"], method)
            self.assertAlmostEqual(selected["unit_cost"], cost, places=4)
            self.assertLess(float(rows[3]["unit_cost"]), cost)
            self.assertEqual(rows[3]["status"], "REJECTED")

    def test_weld_and_press_choices_change(self):
        for qty, expected in [(60, "D0005"), (120, "D0006"), (300, "D0009")]:
            r, rows, _, _ = self.run_study("fabrication", qty)
            self.assertEqual(r["selected"], expected)
            self.assertIn("Seam.heat_min", rows[0]["process_failures"])
            self.assertIn("Shell.press_force", rows[0]["process_failures"])

    def test_no_feasible_route(self):
        r, rows, _, _ = self.run_study("routing", 30)
        self.assertFalse(r["checked"])
        self.assertIsNone(r["selected"])
        self.assertTrue(all(row["status"] == "REJECTED" for row in rows))
        self.assertIn("timeLimit", rows[7]["decision"])

    def test_resealed_comparison_must_replay(self):
        _, _, dest, source = self.run_study("fabrication", 60)
        out = dest / "routes.csv"
        out.write_bytes(out.read_bytes().replace(b"Manual", b"Edited"))
        manifest = load(dest / "manifest.json")
        manifest["files_sha256"]["routes.csv"] = sha(out)
        dump(dest / "manifest.json", manifest)
        with self.assertRaisesRegex(ValueError, "routes.csv"):
            runcheck.verify(source, dest, pin=sha(dest / "manifest.json"))
