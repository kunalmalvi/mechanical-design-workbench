"""Trace quantities from English source text to actual study values."""

from pathlib import Path
import sys
import unittest
from tempfile import TemporaryDirectory
import hashlib
import json
import subprocess

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import dump, load, sha
from intake import brief
import workbench as wb

SLED = (
    "A sensor sled of 2 kg starts at x=0 with v=0.45 m/s, negligible damping and no applied force. "
    "Compare spring rates 18000 and 32000 N/m over 0.4 seconds, allowed absolute motion 4.4 mm, prefer softest. I only want 11 chart samples."
)


class Intake(unittest.TestCase):
    def test_original_sled(self):
        info = brief(SLED)
        facts = info["quantities"]
        self.assertEqual(
            [x["value_text"] for x in facts], ["2", "0.45", "18000", "32000", "0.4", "4.4", "11"]
        )
        self.assertEqual([x["unit"] for x in facts[2:4]], ["N/m", "N/m"])
        self.assertIsNone(facts[4]["operator"])
        self.assertEqual(facts[4]["role"], "duration")
        self.assertEqual(facts[6]["role"], "sample_count")
        self.assertEqual(info["unparsed"][0]["source"], "0")
        self.assertFalse(info["approved"])
        self.assertEqual(info["groups"][0]["kind"], "list")
        self.assertEqual(info["brief_sha256"], hashlib.sha256(SLED.encode()).hexdigest())

    def test_condition_and_limit_have_different_meanings(self):
        p = brief(
            "Keep deflection below 0.5 mm under 5 kN. Run for 3 min at 1200 rpm. Timeout over 5 seconds. Pressure over 2 bar."
        )
        self.assertEqual(
            [q["operator"] for q in p["quantities"]], ["<", None, None, None, ">", ">"]
        )
        self.assertEqual(
            [q["role"] for q in p["quantities"][1:4]], ["condition", "duration", "condition"]
        )
        self.assertEqual(p["conditions"][0]["limits"], ["Q001"])

    def test_units_and_exact_character_offsets(self):
        text = "⚙ Rates 18,000 and 32,000 N / m. Damping 2 N·s/m. Torque 6 N m. Ramp at 1e−3 m/s². Viscosity 0.4 Pa·s."
        a = brief(text)["quantities"]
        self.assertEqual(
            [r["canonical_unit"] for r in a], ["N/m", "N/m", "N*s/m", "N*m", "m/s^2", "Pa*s"]
        )
        self.assertEqual(
            [r["normalized_value"] for r in a], ["18000", "32000", "2", "6", "0.001", "0.4"]
        )
        for q in a:
            self.assertEqual(text[slice(*q["span"])], q["source"])
            self.assertEqual(text[slice(*q["unit_span"])], q["unit"])
            self.assertEqual(text[slice(*q["value_span"])], q["value_text"])

    def test_groups_and_tolerance(self):
        r = brief(
            "Temperature from −15 to 45 °C. Force [−1, 0, 2] kN. Gap 1.25 ±0.05 mm. Options 4-7 mm."
        )
        self.assertEqual(
            [g["kind"] for g in r["groups"]], ["range", "vector", "tolerance", "range"]
        )
        self.assertEqual(r["quantities"][-1]["normalized_value"], "7")
        self.assertEqual(r["quantities"][6]["operator"], "±")
        self.assertEqual(len(set(v["id"] for v in r["quantities"])), 9)

    def test_ambiguous_numbers_do_not_become_shorter_values(self):
        for t in (
            "length 2,5 mm",
            "diameter 0,125 mm",
            "pressure 1,23,456 Pa",
            "damping 25 N / furlong",
            "load 1/2 kN",
            "length 1.2.3 mm",
        ):
            info = brief(t)
            self.assertFalse(info["quantities"], t)
            self.assertTrue(info["unparsed"], t)

    def test_negation_and_time(self):
        facts = brief(
            "Do not run above 70 °C. Do not exceed 80 °C. Maximum duration 4 s. Record over 8 s."
        )["quantities"]
        self.assertEqual([q["operator"] for q in facts], [None, "<=", "<=", None])
        self.assertEqual(facts[0]["role"], "ambiguous")

    def test_signed_limits_do_not_join_prior_number(self):
        facts = brief("Rev 2, load >= -2.5 kN. At 40 °C, stroke <= 0.1 mm.")["quantities"]
        self.assertEqual([q["value_text"] for q in facts], ["-2.5", "40", "0.1"])
        self.assertEqual(facts[0]["operator"], ">=")
        self.assertEqual(facts[2]["operator"], "<=")


class Binding(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        wb.seed(self.root, "job", "thermal")
        self.src = self.root / "inputs/job"
        self.case = load(self.src / "case.json")
        self.text = (
            "Room at 42 °C. Heat input 0.075 kW for 3 minutes. Keep temperature at most 76 °C."
        )
        self.mapping = {
            "Q001": "loads.hot.ambient",
            "Q002": "screen.analyses.thermalCycle.phases.0.heat_W.0",
            "Q003": "screen.analyses.thermalCycle.phases.0.duration_s",
            "Q004": "screen.requirements.hotspot",
        }

    def prepare(self, **kw):
        b = self.text.encode("utf8")
        (self.src / "brief.txt").write_bytes(b)
        dump(self.src / "case.json", self.case)
        dump(
            self.src / "brief-map.json",
            dict(
                brief_sha256=hashlib.sha256(b).hexdigest(),
                basis="Reviewed exercise",
                bindings=self.mapping,
            )
            | kw,
        )
        return wb.plan(self.root, "job")

    def held(self, plan, code):
        self.assertEqual(plan["status"], "REVIEW_REQUIRED")
        self.assertIn(code, {r["code"] for r in plan["coverage"]["holds"]})
        result = wb.solve(self.root, "job", plan["input_sha256"])
        self.assertFalse(result["checked"])
        self.assertFalse((self.root / "runs").exists())

    def test_mapping_converts_and_checks_actual_solver_inputs(self):
        p = self.prepare()
        self.assertEqual(p["source_review"]["status"], "MATCHED")
        self.assertEqual([r["expected"] for r in p["source_review"]["rows"]], [42, 75, 180, 76])
        self.case["screen"]["analyses"][0]["case"]["phases"][0]["duration_s"] = 3
        self.held(self.prepare(), "BRIEF_VALUE_MISMATCH")
        d = wb.draft(self.root, "job")
        self.assertEqual(d["case"]["screen"]["analyses"][0]["case"]["phases"][0]["duration_s"], 180)
        self.assertFalse(d["approved"])
        self.assertEqual(load(self.src / "case.json"), self.case)

    def test_missing_option_and_duplicate_target(self):
        self.text = "Select 1, 1.5, 2, 3 or 5 W/K."
        self.mapping = {f"Q{i + 1:03d}": f"parameters.conductance.{i}" for i in range(5)}
        self.assertEqual(self.prepare()["source_review"]["status"], "MATCHED")
        self.mapping["Q005"] = "parameters.conductance.3"
        self.held(self.prepare(), "BRIEF_TARGET")
        del self.mapping["Q005"]
        self.held(self.prepare(), "BRIEF_UNACCOUNTED")
        self.held(
            self.prepare(omissions={"Q005": "Optional catalogue entry"}), "BRIEF_PARTIAL_AXIS"
        )

    def test_changed_text_is_stale_even_if_spans_look_equivalent(self):
        original = self.prepare()
        (self.src / "brief.txt").write_bytes(self.text.replace("42", "44").encode())
        with self.assertRaisesRegex(ValueError, "digest changed"):
            wb.solve(self.root, "job", original["input_sha256"])
        self.held(wb.plan(self.root, "job"), "BRIEF_CHANGED")
        with self.assertRaisesRegex(ValueError, "mapping"):
            wb.draft(self.root, "job")

    def test_strict_reversed_and_implicit_limits_never_relaxed(self):
        for word in ("below", "more than", "at least", "exactly", ""):
            self.text = "Temperature " + word + " 76 °C."
            self.mapping = {"Q001": "screen.requirements.hotspot"}
            self.held(self.prepare(), "BRIEF_OPERATOR")
            with self.assertRaises(ValueError):
                wb.draft(self.root, "job")

    def test_units_and_nonrepresentable_precision_are_held(self):
        self.mapping = {"Q001": "loads.hot.ambient"}
        for self.text in ("42 mm", "42.00000000000000001 °C", "42 kN", "1e400 °C"):
            self.held(self.prepare(), "BRIEF_UNITS")
            with self.assertRaises(ValueError):
                wb.draft(self.root, "job")

    def test_mapping_rejects_calculated_and_non_numeric_paths(self):
        self.text = "Ambient 42 °C."
        for name in (
            "screen.analyses.thermalCycle.ambient_C",
            "../../files",
            "machine",
            "loads.hot.ambient.0",
        ):
            self.mapping = {"Q001": name}
            self.held(self.prepare(), "BRIEF_TARGET")

    def test_account_for_unknown_numbers_and_omissions(self):
        self.text = "Lot 41. Ambient 42 °C. Random seed 82."
        self.mapping = {"Q001": "loads.hot.ambient"}
        self.held(self.prepare(), "BRIEF_UNACCOUNTED")
        p = self.prepare(omissions={"Q002": "No Monte Carlo requested", "U001": "Lot identifier"})
        self.assertEqual(p["source_review"]["status"], "MATCHED")
        self.assertEqual(sum(r["state"] == "OMITTED" for r in p["source_review"]["rows"]), 2)
        with self.assertRaises(ValueError):
            self.prepare(omissions={"U001": " "})
        self.held(self.prepare(omissions={"U002": "Wrong source id"}), "BRIEF_UNKNOWN_FACT")

    def test_no_links_are_claimed_for_an_informal_brief(self):
        self.prepare()
        (self.src / "brief-map.json").unlink()
        p = wb.plan(self.root, "job")
        self.assertEqual(p["source_review"]["status"], "UNLINKED")
        done = wb.solve(self.root, "job", p["input_sha256"])
        self.assertEqual(done["review"]["state"], "HOLD")
        self.assertTrue(
            wb.inspect(self.root, "job", done["run_id"], done["record_sha256"])["pinned"]
        )

    def test_replay_rejects_resealed_source_comparison(self):
        self.text = (
            "Room at 42 °C.\r\nHeat input 0.075 kW for 3 minutes. Keep temperature at most 76 °C."
        )
        p = self.prepare()
        self.assertEqual(p["source_review"]["status"], "MATCHED")
        done = wb.solve(self.root, "job", p["input_sha256"])
        root = self.root / "runs/job" / done["run_id"]
        table = root / "review/source-review.json"
        self.assertEqual(load(table), p["source_review"])
        self.assertEqual(done["review"]["source_status"], "MATCHED")
        self.assertTrue(
            wb.inspect(self.root, "job", done["run_id"], done["record_sha256"])["pinned"]
        )
        obj = load(table)
        obj["rows"][0]["expected"] = 777
        dump(table, obj)
        record = load(root / "record.json")
        record["files"]["review/source-review.json"] = sha(table)
        dump(root / "record.json", record)
        with self.assertRaisesRegex(ValueError, "source review"):
            wb.inspect(self.root, "job", done["run_id"])

    def test_sled_reference_and_choice(self):
        plan = wb.seed(self.root, "sled", "sled")
        self.assertEqual(plan["source_review"]["status"], "MATCHED")
        self.assertEqual(len(plan["source_review"]["rows"]), 8)
        result = wb.solve(self.root, "sled", plan["input_sha256"])
        self.assertEqual(result["selected"], "D0002")
        self.assertEqual(result["review"]["holds"], [])
        self.assertTrue(
            wb.inspect(self.root, "sled", result["run_id"], result["record_sha256"])["pinned"]
        )

    def test_draft_cli_is_read_only_and_proposes_valid_case(self):
        self.case["screen"]["requirements"][0]["limit"] = 80
        p = self.prepare()
        args = [sys.executable, str(ROOT / "scripts/workbench.py"), "--workspace", str(self.root)]
        for cmd, expected in [("plan", 6), ("draft", 0)]:
            call = subprocess.run([*args, cmd, "job"], capture_output=True, encoding="utf-8")
            self.assertEqual(call.returncode, expected, call.stdout)
            if cmd == "draft":
                obj = json.loads(call.stdout)
                self.assertEqual(obj["case"]["screen"]["requirements"][0]["limit"], 76)
                self.assertEqual(obj["input_sha256"], p["input_sha256"])
        self.assertEqual(wb.plan(self.root, "job"), p)

    def test_ambiguous_equal_dimensions_do_not_cross(self):
        from brief_map import native

        for source, target in (
            ("3 Hz", "rpm"),
            ("2 J", "Nm"),
            ("5 N m", "J"),
            ("4 samples", "1"),
            ("12 °", "1"),
        ):
            with self.assertRaises(ValueError):
                native(brief(source)["quantities"][0], dict(unit=target))
        self.assertEqual(native(brief("32 °F")["quantities"][0], dict(unit="degC")), 0)
        self.assertEqual(native(brief("1 in")["quantities"][0], dict(unit="mm")), 25.4)

    def test_unmapped_orphan_and_malformed_maps(self):
        self.prepare()
        (self.src / "brief.txt").unlink()
        with self.assertRaises(ValueError):
            wb.plan(self.root, "job")
        with self.assertRaises(ValueError):
            self.prepare(bindings={"Q001": []})
        with self.assertRaises(ValueError):
            self.prepare(extra="unexpected")

    def test_multi_target_scope_and_ambiguous_inputs(self):
        self.text = "Ambient 42 °C."
        self.mapping = {"Q001": ["loads.hot.ambient", "loads.shop.ambient"]}
        self.held(self.prepare(), "BRIEF_VALUE_MISMATCH")
        self.assertEqual(wb.draft(self.root, "job")["case"]["loads"]["shop"]["ambient"][0], 42)
        self.text = "Never run above 42 °C."
        self.held(self.prepare(), "BRIEF_AMBIGUOUS")


class Language(unittest.TestCase):
    def test_explicit_units_between_and_suffixes(self):
        data = brief(
            "Between 5 and 10 mm. Pressure from 0.2 MPa to 5 bar. Torque 5 N·m min. Speed 100 rpm max."
        )
        self.assertEqual([g["kind"] for g in data["groups"]], ["range", "range"])
        self.assertEqual([v["operator"] for v in data["quantities"][-2:]], [">=", "<="])

    def test_adjacent_durations_keep_strict_requirements(self):
        a = brief(
            "The runtime must be over 30 s. Observe over 2 s. Run for over 5 min. Run for 0.5 hours."
        )["quantities"]
        self.assertEqual([v["operator"] for v in a], [">", None, ">", None])

    def test_si_exponents_and_torque(self):
        a = brief(
            "Density 7800 kg/m3, acceleration 9.81 m/s2, yield 250 N/mm², torque 3 kN·m, speed 1.0 rad/s."
        )
        self.assertEqual(
            [q["canonical_unit"] for q in a["quantities"]],
            ["kg/m^3", "m/s^2", "N/mm^2", "kN*m", "rad/s"],
        )
        self.assertFalse(a["unparsed"])

    def test_approximations_and_identifier_context(self):
        a = brief("Example 2, 42 N. Batch 12 and 4 kg. Around 7 mm. Roughly 0.8 s.")
        self.assertEqual([v["source"] for v in a["unparsed"]], ["2", "12"])
        self.assertEqual([v["role"] for v in a["quantities"][-2:]], ["ambiguous", "ambiguous"])

    def test_spans_preserve_units_across_shared_ranges_and_vectors(self):
        text = (
            "☀ Ambient −20 to 35 °C. Force [−1, 3, 4] N. Random seed 41. At 80 rpm, travel ≤ 5 mm."
        )
        a = brief(text)
        for q in a["quantities"]:
            self.assertEqual(q["source"], text[slice(*q["span"])])
            self.assertEqual(q["unit"], text[slice(*q["unit_span"])])
        self.assertEqual(a["conditions"][-1]["limits"], ["Q008"])
        self.assertEqual(a["conditions"][-1]["conditions"], ["Q007"])
