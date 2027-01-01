"""Check the stock, mechanics, cutting envelope and economic decision independently."""

import importlib.util
import math
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import dump, execute, load, sha
from engineering_math import resolve, qty
from units import unit_of
import boring, design, runcheck, solver_records, study_links

SOURCE = ROOT / "assets/cases/design-boring.json"


def plan(index=20):
    c = load(SOURCE)
    env, _ = list(design.combinations(c, SOURCE.parent))[index]
    a = study_links.expand(c["screen"]["analyses"][0], c)
    return design.analysis_inputs(a, env, None)


def failures(c):
    return {r["metric"] for r in boring.compute(c)["limits"] if not r["passed"]}


class ProcessTests(unittest.TestCase):
    def test_cut_extremes_and_spindle(self):
        r = boring.compute(plan())
        self.assertEqual(r["status"], "CHECKED")
        p = r["passes"][0]
        self.assertAlmostEqual(p["target_mm"], 10.082)
        self.assertAlmostEqual(p["min_cut_mm"], 0.261)
        self.assertAlmostEqual(p["max_cut_mm"], 0.321)
        force = 0.321 * 0.055 * 900
        self.assertAlmostEqual(p["tangential_N"], force)
        self.assertAlmostEqual(p["thrust_N"], 0.3 * force)
        self.assertAlmostEqual(p["torque_Nm"], 0.005046 * force)
        speed = math.pi * 0.010092 * (3200 / 60)
        self.assertAlmostEqual(p["input_kW"], force * speed / 800)
        self.assertAlmostEqual(p["removed_mm3"], math.pi * 12 * (5.046**2 - 4.725**2))

    def test_curvature_integration_and_diameter_guard(self):
        p = boring.compute(plan())["passes"][0]
        force = math.hypot(1, 0.45) * 15.8895
        moment = 5.046 * 0.3 * 15.8895

        # Unit-load integration along the bar. Simpson is exact for a quadratic.
        def work(x):
            return x * (moment + force * x) / (210000 * math.pi * 3.7**4 / 4)

        delta = 21 / 6 * (work(0) + 4 * work(10.5) + work(21)) + 12e-6 * force
        self.assertAlmostEqual(p["deflection_mm"], delta)
        self.assertAlmostEqual(p["size_margin_mm"], 0.010 - 0.001 - 0.003 - 2 * delta)
        self.assertAlmostEqual(
            boring.bending(1, 0, 42, 8, 1, 0), 8 * boring.bending(1, 0, 21, 8, 1, 0)
        )

    def test_corner_envelope_for_rough_and_finish(self):
        c = plan()
        c["passes"].insert(0, dict(c["passes"][0], leave_mm=0.16, diameter_pm_mm=0.015))
        r = boring.compute(c)
        self.assertFalse(r["failed"])
        self.assertEqual(len(r["passes"]), 4)
        rough, finish = r["passes"][:2]
        self.assertAlmostEqual(rough["target_mm"], 9.76)
        self.assertAlmostEqual(finish["min_cut_mm"], (10.072 - 9.775) / 2)
        self.assertAlmostEqual(finish["max_cut_mm"], (10.092 - 9.745) / 2)
        self.assertIsNone(rough["finish_um"])
        c["passes"][0]["leave_mm"] = 0.02
        self.assertIn("minimum_cut", failures(c))

    def test_texture_and_unsupported_nose(self):
        self.assertAlmostEqual(
            boring.texture(0.055, 0.8), 500 * (0.8 - math.sqrt(0.8**2 - 0.0275**2))
        )
        self.assertAlmostEqual(boring.texture(1.6, 0.8), 400)
        self.assertGreater(boring.texture(1e-10, 0.8), 0)
        c = plan()
        c["tool"]["nose_mm"] = 0.01
        self.assertIn("nose_feed", failures(c))
        self.assertIsNone(boring.compute(c)["max_finish_um"])
        self.assertTrue({"traverse", "finish", "finish_limit"} <= failures(plan(22)))

    def test_time_and_cost_per_conforming_receiver(self):
        c = plan()
        r = boring.compute(c)
        cut = 2 * 60 * 15 / 176
        starts = 20000 / 98
        cycle = cut + 10 + 3 + cut / 30
        self.assertAlmostEqual(r["stock_kg"], 0.081)
        self.assertAlmostEqual(r["cycle_s"], cycle)
        self.assertAlmostEqual(r["edge_equivalents"], starts * cut / 1800)
        total = (0.081 * 310 + 80 * cut / 1800 + cycle / 4) * starts + 300
        self.assertAlmostEqual(r["total_cost"], total)
        self.assertAlmostEqual(r["unit_cost"], total / 200)
        c["batch"]["good_units"] = 400
        self.assertAlmostEqual(boring.compute(c)["unit_cost"], r["unit_cost"] - 0.75)

    def test_grade_switch_changes_geometry_and_force_together(self):
        a, b = plan(), plan(21)
        self.assertNotEqual(a["stock"]["material"], b["stock"]["material"])
        self.assertEqual(b["model"]["definitions"][1]["density_kg_m3"], 7800)
        self.assertAlmostEqual(
            boring.compute(b)["max_cutting_N"] / boring.compute(a)["max_cutting_N"],
            19 / 9,
        )
        self.assertEqual(failures(b), {"diameter_error"})
        for k, v in (("material", "Unknown"), ("density_kg_m3", 8000), ("ppm_K", 16)):
            c = plan()
            c["stock"][k] = v
            with self.assertRaises(ValueError):
                boring.compute(c)

    def test_inputs_and_metric_dimensions(self):
        c = {
            "batch": dict(
                currency="INR",
                price_per_kg=dict(calc="stock", unit="INR/kg"),
                rate_per_h=dict(calc="rate", unit="INR/h"),
            )
        }
        env = dict(stock=qty(0.31, "INR/g"), rate=qty(15, "INR/min"))
        b = resolve(c, env)["batch"]
        self.assertAlmostEqual(b["price_per_kg"], 310)
        self.assertAlmostEqual(b["rate_per_h"], 900)
        c["batch"]["rate_per_h"]["unit"] = "INR/min"
        with self.assertRaises(ValueError):
            resolve(c, env)
        with self.assertRaises(ValueError):
            resolve(
                dict(feed_mm_rev=dict(calc="speed", unit="mm/s")),
                dict(speed=qty(1, "mm/s")),
            )
        for k in boring.METRICS:
            self.assertIsNotNone(unit_of(k, dict(currency="INR")), k)
        self.assertEqual(unit_of("max_finish_um", {}), "um")
        self.assertEqual(unit_of("edge_equivalents", {}), "1")

    def test_grade_selector_is_closed(self):
        for idx, grades in (
            (True, ["A"]),
            (0, ["A"]),
            (1.5, ["A", "B"]),
            (3, ["A", "B"]),
            (1, ["A", "a"]),
        ):
            with self.assertRaises(ValueError):
                resolve(dict(material=dict(grade_index=idx, grades=grades)), {})

    def test_limit_sensitivity(self):
        for group, key, v, gate in (
            ("machine", "max_input_kW", 0.02, "power"),
            ("machine", "max_torque_Nm", 0.05, "torque"),
            ("machine", "max_rpm", 3000, "rpm"),
            ("machine", "max_thrust_N", 4, "thrust"),
            ("tool", "max_projection_ratio", 2, "projection"),
            ("tool", "section_mm", 8.1, "section"),
            ("tool", "allowable_MPa", 10, "bar_stress"),
            ("tool", "edge_life_s", 5, "edge_duration"),
            ("stock", "speed_m_min", [50, 100], "maximum_speed"),
            ("stock", "speed_m_min", [105, 110], "minimum_speed"),
            ("tool", "radial_cut_mm", [0.1, 0.32], "maximum_cut"),
            ("tool", "feed_mm_rev", [0.06, 0.1], "minimum_feed"),
            ("tool", "feed_mm_rev", [0.03, 0.05], "maximum_feed"),
        ):
            c = plan()
            c[group][key] = v
            self.assertIn(gate, failures(c))
        c = plan()
        c["bores"][0]["prebore_mm"] = [8.2, 9.55]
        self.assertIn("shank_gap", failures(c))

    def test_invalid_numbers(self):
        for group, key, v in (
            ("machine", "efficiency", 0),
            ("machine", "efficiency", 1.01),
            ("stock", "kc_MPa", True),
            ("stock", "axial_ratio", -1),
            ("tool", "nose_mm", 0),
            ("tool", "E_MPa", math.nan),
            ("tool", "radial_cut_mm", [0.1, 0.01]),
            ("batch", "good_units", 0.5),
            ("batch", "yield_ratio", 0),
            ("batch", "edge_price", -1),
            ("batch", "setup_s", -1),
            ("batch", "currency", "no"),
        ):
            c = plan()
            c[group][key] = v
            with self.assertRaises(ValueError):
                boring.compute(c)

    def test_coverage_and_setup(self):
        for i in range(4):
            c = plan()
            if i == 0:
                c["bores"].pop()
            if i == 1:
                c["bores"][0]["fit"] = "Right"
            if i == 2:
                c["model"]["mates"][0]["manufacturing"]["boring"]["usable_mm"] = 25
            if i == 3:
                c["model"]["mates"][0]["manufacturing"]["boring"]["direction"] = [
                    0,
                    0,
                    1,
                ]
            with self.assertRaises(ValueError):
                boring.compute(c)

    def test_cannot_detach_process_or_substitute_results(self):
        c = load(SOURCE)
        study_links.links(c)
        v = c["validation"]["analyses"][0]
        v["case"]["from_screen"] = "other"
        with self.assertRaises(ValueError):
            study_links.links(c)
        v["case"] = {"from_screen": "estimate", "measured": {}}
        with self.assertRaises(ValueError):
            study_links.expand(v, c)
        c["validation"]["analyses"] = []
        with self.assertRaises(ValueError):
            study_links.links(c)
        a = c["screen"]["analyses"][0]
        a["case"]["model"] = {}
        with self.assertRaises(ValueError):
            study_links.expand(a, c)
        r = boring.compute(plan())
        r["unit_cost"] = 1
        with self.assertRaises(ValueError):
            boring.validate_checks(plan(), r)

    def test_export_envelopes_and_blank(self):
        c = plan()
        holes = [dict(fit=h["fit"], diameter_mm=10.08, depth_mm=12) for h in c["bores"]]
        c["measured"] = dict(volume_mm3=19900, assembly=holes, parts=deepcopy(holes))
        c["stock"]["blank_volume_mm3"] = 20000
        self.assertEqual(failures(c), {"stock_volume"})
        c["measured"]["parts"][0]["depth_mm"] = 10
        with self.assertRaises(ValueError):
            boring.compute(c)

    def test_each_rejected_trace_is_replayed(self):
        c = plan(22)
        with TemporaryDirectory() as temp:
            path = Path(temp)
            result = boring.solve(c, path, None)
            self.assertEqual(result["status"], "REJECTED")
            solver_records.verify("boring", c, result, path)
            for name in solver_records.TABLES["boring"]:
                f = path / name
                original = f.read_bytes()
                f.write_bytes(original + original.splitlines(keepends=True)[-1])
                with self.assertRaises(ValueError):
                    solver_records.verify("boring", c, result, path)
                f.write_bytes(original)


@unittest.skipUnless(importlib.util.find_spec("cadquery"), "engineering profile")
class BoringEngineering(unittest.TestCase):
    def test_selection_replay_and_depth_binding(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "trial"
            execute(design.solve, SOURCE, path)
            r = runcheck.verify(
                SOURCE, path, pin=sha(path / "manifest.json"), details=True
            )
            self.assertEqual((r["selected"], r["candidates"]), ("D0021", 24))
            self.assertEqual(
                [s["measured"] for s in r["details"]["boring"]], [False, True]
            )
            self.assertAlmostEqual(
                r["details"]["boring"][-1]["unit_cost"], 33.5985621521
            )
            report = (path / "report.html").read_text()
            self.assertIn("boring_costs.csv", report)
            self.assertIn(
                "holder_clearance",
                (path / "candidates.csv").read_text(encoding="utf-8-sig"),
            )
            cad = load(path / "search/D0021/assembly/output.json")
            c = plan()
            self.assertIn("measured", boring.bind(c, cad))
            c["bores"][0]["depth_mm"] = 11
            with self.assertRaisesRegex(ValueError, "reopened"):
                boring.bind(c, cad)
            records = cad["mate_measurements"]["parts"]
            records[1]["access"]["entry_mm"] = records[0]["access"]["entry_mm"]
            with self.assertRaisesRegex(ValueError, "twice"):
                boring.bind(plan(), cad)

    def test_no_affordable_cut_retains_limit_report(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            c = load(SOURCE)
            c["screen"]["analyses"][0]["case"]["machine"]["max_input_kW"] = 0.001
            dump(path / "case.json", c)
            dump(path / c["catalog_file"], load(SOURCE.parent / c["catalog_file"]))
            execute(design.solve, path / "case.json", path / "study")
            r = runcheck.verify(path / "case.json", path / "study", details=True)
            self.assertFalse(r["checked"])
            self.assertIsNone(r["selected"])
            report = (path / "study/report.html").read_text()
            self.assertIn("boring_limits.csv", report)
            self.assertIn("power", report)
