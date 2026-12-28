"""Independent references, installation boundaries and durable review records."""

import importlib.util
import math
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tools")]
import workbench as wb
from caseio import dump, load
from handoff import quote_bom
from independent import peak
from install_skill import install


class Workspace(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def study(self, example="thermal", name="example"):
        plan = wb.seed(self.root, name, example)
        result = wb.solve(self.root, name, plan["input_sha256"])
        record = wb.inspect(self.root, name, result["run_id"], result["record_sha256"])
        self.assertTrue(record["pinned"])
        return record, self.root / "runs" / name / result["run_id"]

    def test_extract_and_route(self):
        text = "Heat in the motor. Keep temperature below 65 °C. Deflection ≤ 0.35 mm under 5 kN. PLC timeout 20 ms."
        info = wb.brief(text)
        self.assertEqual(
            [r["unit"] for r in info["quantities"]], ["°C", "mm", "kN", "ms"]
        )
        self.assertEqual([r["operator"] for r in info["quantities"]][:2], ["<", "<="])
        for r in info["quantities"]:
            self.assertEqual(text[slice(*r["span"])], r["source"])
        self.assertTrue(
            {"controls", "structure", "thermal", "drives"}
            <= {r["domain"] for r in info["disciplines"]}
        )
        self.assertFalse(info["approved"])
        self.assertTrue(wb.brief("clearance 1–3 mm")["flags"])
        self.assertTrue(wb.brief("No numeric limits")["flags"])
        self.assertEqual(
            wb.brief("force at least 3 kN")["quantities"][0]["operator"], ">="
        )

    def test_grouped_quantities_and_inclusive_limits(self):
        text = "The ambient can be 27 or 44 degrees C. Choose 1.5, 2, 2.5, 3 or 4 W/K. Keep it at or below 74 °C."
        a = wb.brief(text)["quantities"]
        self.assertEqual(
            [r["value_text"] for r in a],
            ["27", "44", "1.5", "2", "2.5", "3", "4", "74"],
        )
        self.assertEqual(a[-1]["operator"], "<=")
        self.assertTrue(a[0]["shared_unit"])
        self.assertEqual([r["unit"] for r in a[2:7]], ["W/K"] * 5)
        self.assertEqual(wb.brief("at or above 3 N")["quantities"][0]["operator"], ">=")
        for r in a:
            self.assertEqual(text[slice(*r["span"])], r["source"])

    def test_legacy_backup(self):
        old = self.root / ".agents/skills/mechanical-machine-design"
        old.mkdir(parents=True)
        (old / "local.txt").write_text("custom")
        with self.assertRaises(ValueError):
            install(self.root, "codex")
        r = install(self.root, "codex", migrate=True)
        self.assertFalse(old.exists())
        self.assertEqual((Path(r["backup"]) / "local.txt").read_text(), "custom")
        self.assertEqual(r["name"], "mechanical-design-workbench")
        self.assertEqual(install(self.root, "codex", True)["status"], "VERIFIED")

    def test_pins_history_and_delta(self):
        first, folder = self.study()
        summary = load(folder / "review/summary.json")
        self.assertEqual(summary["holds"], [])
        # Independent steady solution with an infinite train of heat pulses.
        a, b = math.exp(-180 / 120), math.exp(-90 / 120)
        peak_temp = 42 + (75 * (1 - a) + a * 8 * (1 - b)) / (2 * (1 - a * b))
        self.assertAlmostEqual(
            first["details"]["governing"][0]["actual"], peak_temp, places=8
        )
        self.assertEqual(first["selected"], "D0003")
        source = self.root / "inputs/example/case.json"
        case = load(source)
        case["revision"] = "02"
        case["loads"]["hot"]["ambient"] = [45, "degC"]
        dump(source, case)
        with self.assertRaisesRegex(ValueError, "digest changed"):
            wb.solve(self.root, "example", first["input_sha256"])
        second = wb.solve(
            self.root, "example", wb.plan(self.root, "example")["input_sha256"]
        )
        self.assertEqual(second["selected"], "D0004")
        diff = wb.compare(self.root, "example", first["run_id"], second["run_id"])
        self.assertEqual(len(diff["case_changes"]), 2)
        self.assertEqual(diff["parameter_changes"][0]["current"], 3.0)
        self.assertNotEqual(diff["metrics"][0]["delta_actual"], 0)
        (folder / "review/cross-checks.csv").write_text("changed")
        with self.assertRaisesRegex(ValueError, "inventory"):
            wb.inspect(self.root, "example", first["run_id"], first["record_sha256"])
        self.assertIn(
            "UNVERIFIED",
            [r["status"] for r in wb.history(self.root, "example")["records"]],
        )

    def test_infeasible_is_a_record(self):
        wb.seed(self.root, "x", "thermal")
        src = self.root / "inputs/x/case.json"
        c = load(src)
        c["screen"]["requirements"][0]["limit"] = 20
        dump(src, c)
        run = wb.solve(self.root, "x", wb.plan(self.root, "x")["input_sha256"])
        self.assertEqual(run["status"], "NO_FEASIBLE_OPTION")
        self.assertEqual(run["review"]["state"], "HOLD")
        self.assertIsNone(run["selected"])
        self.assertTrue((self.root / run["entry"]).is_file())

    def test_reference_failure_holds(self):
        wb.seed(self.root, "x", "thermal")
        p = self.root / "inputs/x/handoff.json"
        dump(
            p,
            dict(
                checks=[
                    dict(
                        metric="hotspot",
                        method="reference",
                        tolerance=0.1,
                        basis="Reference experiment",
                        values=dict(shop=[20, "degC"], hot=[22, "degC"]),
                    )
                ]
            ),
        )
        run = wb.solve(self.root, "x", wb.plan(self.root, "x")["input_sha256"])
        self.assertEqual(run["status"], "CHECKED_WITHIN_MODEL")
        self.assertEqual(run["review"]["state"], "HOLD")
        self.assertIn("Independent comparison failed.", run["review"]["holds"])

    def test_boundaries(self):
        with self.assertRaises(ValueError):
            wb.plan(self.root, "../x")
        wb.seed(self.root, "x", "thermal")
        src = self.root / "inputs/x/case.json"
        c = load(src)
        c["basis_files"] = ["../../other.json"]
        dump(src, c)
        with self.assertRaises(ValueError):
            wb.plan(self.root, "x")
        if os.name != "nt":
            (self.root / "inputs/alias").symlink_to(
                src.parent, target_is_directory=True
            )
            with self.assertRaises(ValueError):
                wb.plan(self.root, "alias")

    def test_incomplete_quote(self):
        bom = [dict(part="A", qty=3), dict(part="B", qty=1)]
        prices = dict(
            currency="EUR", items=dict(A=dict(unit_cost=0.1, source="Synthetic"))
        )
        self.assertIsNone(quote_bom(bom, prices, self.root)["parts_total"])
        prices["items"]["B"] = dict(unit_cost=0.02, source="Synthetic")
        self.assertEqual(quote_bom(bom, prices, self.root)["parts_total"], "0.32")
        prices["items"]["A"]["unit_cost"] = -1
        with self.assertRaises(ValueError):
            quote_bom(bom, prices, self.root)

    def test_steady_limit(self):
        cfg = dict(
            nodes=["a"],
            links=[],
            ambient_C=18,
            ambient_W_K=[2],
            capacitance_J_K=[345],
            phases=[dict(duration_s=0.001, heat_W=[10])],
        )
        self.assertAlmostEqual(peak(cfg), 23)
        cfg["initial_C"] = [18]
        with self.assertRaises(ValueError):
            peak(cfg)

    @unittest.skipUnless(importlib.util.find_spec("cadquery"), "CAD profile")
    def test_plate_handoff(self):
        import pymupdf
        import ezdxf

        r, folder = self.study("panel")
        review = folder / "review"
        self.assertEqual(r["selected"], "D0003")
        self.assertEqual(r["review"]["state"], "HOLD")
        report = load(review / "summary.json")
        self.assertEqual(report["cost"]["parts_total"], "175")
        self.assertEqual(report["open_risks"], ["R01"])
        self.assertEqual(report["stack"]["worst_case_mm"], [23.9, 24.1])
        self.assertTrue(report["stack"]["inside_limits"])
        self.assertEqual(report["plate"]["verification_failures"], 0)
        self.assertEqual(report["plate"]["hole_count"], 7)
        self.assertEqual(report["plate"]["mode"], "inspect")
        for path in [review / "arrangement.pdf", review / "plate/detail.pdf"]:
            with pymupdf.open(path) as pdf:
                self.assertIn("PNL01", pdf[0].get_text())
        circles = (
            ezdxf.readfile(review / "plate/profile.dxf").modelspace().query("CIRCLE")
        )
        self.assertEqual(len(circles), 7)
        self.assertAlmostEqual(max(c.dxf.radius for c in circles), 12)
        self.assertAlmostEqual(
            r["details"]["assembly"]["total_mass_kg"],
            (160 * 96 - math.pi * (4 * 4.5**2 + 2 * 4**2 + 12**2)) * 3 * 7850e-9,
        )
