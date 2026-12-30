"""Independent ordering oracles and inconsistent records with internally current hashes."""

import importlib.util
import csv
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import design, design_audit, runcheck
from caseio import dump, execute, load, sha


CASES = ROOT / "assets/cases"


def offset():
    return dict(
        machine="Adjustment study",
        revision="01",
        component="slide",
        component_revision="A",
        configuration="cold and hot",
        basis="Signed offset exercise",
        parameters={"trim": ["mm", -2, -1, 0, 1, 2]},
        loads={"cold": {"shift": [-0.5, "mm"]}, "hot": {"shift": [0.5, "mm"]}},
        constants={},
        screen={
            "requirements": [
                dict(id="minimum", expr="trim + shift", unit="mm", op=">=", limit=-1.5),
                dict(id="maximum", expr="trim + shift", unit="mm", op="<=", limit=1.5),
            ]
        },
        objectives=[dict(id="travel", expr="abs(trim + shift)", unit="mm", sense="max")],
        validation={
            "requirements": [dict(id="stop", expr="trim + shift", unit="mm", op=">=", limit=-0.6)]
        },
    )


class Records(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.src = self.root / "spec.json"
        self.out = self.root / "study"

    def start(self, c):
        dump(self.src, c)
        execute(design.solve, self.src, self.out)
        return runcheck.verify(self.src, self.out, details=True)

    def write_rows(self, path, records):
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows(records)

    def reseal(self, *paths):
        manifest = self.out / "manifest.json"
        m = load(manifest)
        for p in paths:
            key = str(p.relative_to(self.out))
            if p.exists():
                m["files_sha256"][key] = sha(p)
            else:
                del m["files_sha256"][key]
        dump(manifest, m)

    def inconsistent(self, p, value, message):
        original = p.read_bytes()
        if isinstance(value, dict):
            dump(p, value)
        else:
            p.write_text(value, encoding="utf-8")
        self.reseal(p)
        try:
            with self.assertRaisesRegex(ValueError, message):
                runcheck.verify(self.src, self.out, details=True)
        finally:
            p.write_bytes(original)
            self.reseal(p)


class Decisions(Records):
    def test_inclusive_decimal_and_neighbouring_limits(self):
        # 2.8 - 2.0 is exactly 0.8 in the declared decimal model. A change
        # of one representable step either side of 2.0 must still matter.
        from math import nextafter

        c = offset()
        del c["validation"]
        c.update(
            parameters={"shim": ["mm", nextafter(2.0, 0), 2.0, nextafter(2.0, 3)]},
            loads={"cold": {"gap": [2.8, "mm"]}},
            objectives=[dict(id="min", expr="shim", unit="mm", sense="min")],
        )
        c["screen"]["requirements"] = [
            dict(id="lower", expr="gap-shim", unit="mm", op=">=", limit=0.8),
            dict(id="upper", expr="gap-shim", unit="mm", op="<=", limit=0.8),
        ]
        v = self.start(c)
        self.assertEqual(v["selected"], "D0002")
        self.assertEqual([r["margin"] for r in v["details"]["governing"]], [0, 0])
        self.assertEqual(
            [r["reasons"] for r in runcheck.rows(self.out / "candidates.csv")],
            ["cold.upper", "", "cold.lower"],
        )

    def test_decimal_formulas_and_scale_factors(self):
        from decimal import localcontext
        from engineering_math import qty, calc, number, margin_to_limit

        env = dict(length=qty(2.8, "mm"), trim=qty(2000, "um"), pressure=qty(1, "bar"))
        with localcontext() as context:
            context.prec = 4
            self.assertEqual(number(calc("sqrt((length-trim)**2)", env), "mm"), 0.8)
            self.assertEqual(number(calc("pressure", env), "MPa"), 0.1)
            self.assertEqual(number(calc("length / 3", env), "mm"), 14 / 15)
            self.assertEqual(number(calc("0.1+0.2", env), "1"), 0.3)
            self.assertEqual(margin_to_limit(1.1, 0.8, ">="), 0.3)
            self.assertEqual(context.prec, 4)

    def test_brief_shared_range_keeps_both_endpoints(self):
        from intake import brief

        for separator in (" through ", " to ", "–"):
            text = "Shim gap from 0.8" + separator + "2.3 mm inclusive."
            result = brief(text)
            values = result["quantities"]
            self.assertEqual([r["value_text"] for r in values], ["0.8", "2.3"])
            self.assertEqual([r["shared_unit"] for r in values], [True, False])
            self.assertEqual([text[slice(*r["span"])] for r in values], ["0.8", "2.3 mm"])
            self.assertTrue(result["flags"])
            self.assertIn("fit", [r["domain"] for r in result["disciplines"]])
            self.assertFalse(result["approved"])

    def test_ties_maximize_signed_and_fallback(self):
        c = offset()
        # Both end settings tie for travel. The negative one fails the cold stop.
        c["objectives"][0]["expr"] = "abs(trim)"
        v = self.start(c)
        search = v["details"]["search"]
        self.assertEqual(v["selected"], "D0004")
        self.assertEqual((search["ranked"], search["selected_rank"]), (3, 2))
        self.assertEqual(search["rejected_at"], dict(screen=2, assembly=0, validation=1))
        self.assertEqual(
            search["earlier_rejections"],
            [dict(id="D0002", rank=1, stage="validation", reasons="cold.stop")],
        )
        self.assertEqual(search["objectives"][0]["worst"], 1)
        self.assertEqual(load(self.out / "result.json")["screen_frontier"], ["D0002", "D0004"])
        self.assertIn("ranked 2 of 3", (self.out / "report.html").read_text(encoding="utf-8"))
        self.assertEqual(runcheck.rows(self.out / "requirements.csv")[0]["limit"], "-1.5")

    def test_negative_measurement_and_repeat(self):
        c = offset()
        del c["validation"]
        v = self.start(c)
        self.assertEqual(v["selected"], "D0002")
        self.assertEqual(v["details"]["search"]["objectives"][0]["worst"], 0.5)
        self.assertEqual(runcheck.rows(self.out / "requirements.csv")[0]["actual"], "-1.5")
        self.assertEqual(
            load(self.out / "result.json")["screen_frontier"], ["D0002", "D0003", "D0004"]
        )

    def test_frontier_against_pairwise_dominance(self):
        rng = random.Random(317)
        for dimensions in range(1, 6):
            points = [([rng.randrange(-3, 4) for _ in range(dimensions)], i) for i in range(125)]
            points += [(points[0][0], 125)]
            expected = {
                i
                for p, i in points
                if not any(p != q and all(x <= y for x, y in zip(q, p)) for q, _ in points)
            }
            self.assertEqual(set(design.nondominated(sorted(points))), expected)
        self.assertEqual(len(list(design.nondominated([([i, -i], i) for i in range(5000)]))), 5000)

    def test_contradictory_phases_stop_before_search(self):
        c = offset()
        c["validation"]["requirements"][0]["limit"] = 10
        with self.assertRaisesRegex(ValueError, "CONFLICTING_LIMITS"):
            self.start(c)
        self.assertFalse((self.out / "search").exists())

    def test_infeasible_coverage(self):
        c = offset()
        c["validation"]["requirements"][0]["limit"] = 1.4  # Compatible interval, no feasible option across both loads.
        v = self.start(c)
        self.assertFalse(v["checked"])
        s = v["details"]["search"]
        self.assertIsNone(s["selected_rank"])
        self.assertEqual(s["rejected_at"]["validation"], 3)
        self.assertIsNone(s["objectives"][0]["worst"])
        p = self.out / "search/D0004/validation/checks.csv"
        self.inconsistent(
            p, p.read_text(encoding="utf-8-sig").replace("False", "True"), "checks.csv"
        )

    def test_false_no_feasible_record(self):
        self.start(offset())
        p = self.out / "result.json"
        dump(p, load(p) | dict(status="NO_FEASIBLE_OPTION", selected=None, verification_failures=1))
        csv = self.out / "candidates.csv"
        data = runcheck.rows(csv)
        for row in data:
            row["status"] = "REJECTED"
        self.write_rows(csv, data)
        self.reseal(p, csv)
        with self.assertRaisesRegex(ValueError, "candidates.csv"):
            runcheck.verify(self.src, self.out)

    def test_changed_objective_reason_rank_and_stage(self):
        self.start(offset())
        p = self.out / "candidates.csv"
        original = p.read_bytes()
        for key, value in [
            ("objective_travel", "99"),
            ("reasons", "invented"),
            ("screen_rank", "3"),
            ("rejected_at", "assembly"),
            ("screen_frontier", "False"),
        ]:
            with self.subTest(key=key):
                data = runcheck.rows(p)
                data[1][key] = value
                self.write_rows(p, data)
                self.reseal(p)
                with self.assertRaisesRegex(ValueError, key):
                    runcheck.verify(self.src, self.out)
                # Restore the numeric cells without re-escaping negative text.
                p.write_bytes(original)
                self.reseal(p)

    def test_incorrect_search_summary(self):
        self.start(offset())
        p = self.out / "result.json"
        for k, v in [("baseline", {}), ("screen_pass_count", 0), ("screen_frontier", [])]:
            self.inconsistent(p, load(p) | {k: v}, "ranking")
        self.inconsistent(self.out / "report.html", "Different winning option", "report mismatch")
        self.inconsistent(
            self.out / "decision.csv", "parameter,selected\ntrim,25\n", "decision.csv"
        )

    def test_grid_and_skipped_trials(self):
        self.start(offset())
        for k in ("D0001", "D0003", "D0004"):
            self.inconsistent(
                self.out / f"search/{k}/selection.json", dict(trim=100), "grid|trial parameters"
            )
        extra = self.out / "search/D0004/validation"
        extra.mkdir()
        with self.assertRaisesRegex(ValueError, "search stages"):
            runcheck.verify(self.src, self.out)

    def test_recorded_analysis_inputs_and_complete_outcomes(self):
        self.start(load(CASES / "design-thermal.json"))
        for rel in ["D0001/screen", "D0003/screen", "D0003/repeat/screen", "D0005/screen"]:
            loc = self.out / "search" / rel / "hot/thermalCycle"
            data = load(loc / "input.json")
            self.inconsistent(
                loc / "input.json", data | dict(ambient_C=True), "analysis input mismatch"
            )
            result = load(loc / "output.json")
            self.inconsistent(loc / "output.json", result | dict(sampled_peak_C=[0]), "checks.csv")

    def test_verification_uses_read_only_records(self):
        v = self.start(load(CASES / "design-thermal.json"))

        def mtimes():
            return {p: p.stat().st_mtime_ns for p in self.out.rglob("*")}

        before = mtimes()
        with patch("thermal.solve", side_effect=AssertionError("unexpected solve")):
            receipt = runcheck.verify(self.src, self.out, pin=v["manifest_sha256"], details=True)
        self.assertTrue(receipt["receipt_checked"])
        self.assertEqual(receipt["details"], v["details"])
        self.assertEqual(mtimes(), before)

    def test_disagreement_reaches_measurement_audit(self):
        self.start(offset())
        p = self.out / "search/D0001/screen/checks.csv"
        p.write_text(p.read_text(encoding="utf-8-sig").replace("False", "True"), encoding="utf-8")
        self.reseal(p)
        with self.assertRaisesRegex(ValueError, "checks.csv"):
            design_audit.read(self.out, self.root)

    def test_unselected_load_calculation_and_source(self):
        from shutil import copyfile

        case = load(CASES / "design-drive.json")
        file = case["catalog_file"]
        copyfile(CASES / file, self.root / file)
        self.start(case)
        design_audit.read(self.out, self.root)
        p = self.out / "search/D0001/screen/heavy/stage/output.json"
        r = load(p)
        r["pinion"]["bearings"][0]["radial_N"] += 1
        self.inconsistent(p, r, "replay mismatch")
        p = self.out / "sources.csv"
        self.inconsistent(p, p.read_text(encoding="utf-8-sig") + "invented\n", "sources.csv")


@unittest.skipUnless(importlib.util.find_spec("cadquery"), "CAD profile")
class Geometry(Records):
    def test_rejected_fit_and_material_accounting(self):
        v = self.start(load(CASES / "design-pattern.json"))
        self.assertEqual(v["details"]["search"]["rejected_at"]["assembly"], 1)
        for key in ("D0001", "D0002"):
            p = self.out / f"search/{key}/assembly/output.json"
            r = load(p)
            self.inconsistent(p, r | dict(known_mass_kg=999), "assembly mass")
            r["articles"][0]["qty"] += 1
            self.inconsistent(p, r, "quantities")
        p = self.out / "search/D0001/assembly/output.json"
        self.inconsistent(p, load(p) | dict(verification_failures=0), "verification count")
        r = load(p)
        r["mate_measurements"]["parts"][0]["axis_offset_mm"] = 0.02
        self.inconsistent(p, r, "interface check")

    def test_rejected_machining_and_service_records(self):
        v = self.start(load(CASES / "design-access.json"))
        self.assertEqual(v["details"]["search"]["selected_rank"], 3)
        p = self.out / "search/D0005/validation/working/process/output.json"
        self.inconsistent(p, load(p) | dict(violations=[]), "manufacturing rules")
        p = self.out / "search/D0006/validation/working/withdraw/distances.csv"
        self.inconsistent(
            p,
            "\n".join(p.read_text(encoding="utf-8-sig").splitlines()[:-1]),
            "missing service measurements",
        )
