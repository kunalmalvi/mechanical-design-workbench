"""Requirement semantics and independent injected faults across public entry points."""

import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import acceptance, design, runcheck, workbench
from caseio import dump, execute, load, sha


def pump(expr="power", op="<=", limit=0.7):
    case = load(ROOT / "assets/cases/design-force.json")
    case["parameters"]["bore"] = ["mm", 40]
    case["constants"]["pumpRating"] = [700, "W"]
    axis = case["screen"]["analyses"][0]
    del axis["capacities"]["peak_pump_kW"]
    axis["read"]["power"] = ["peak_pump_kW", "kW"]
    case["screen"]["requirements"].append(dict(id="pump", expr=expr, unit="kW", op=op, limit=limit))
    return case


def codes(c):
    return {h["code"] for h in acceptance.coverage(c)["holds"]}


class RequirementReview(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.source = self.root / "case.json"
        self.out = self.root / "study"

    def study(self, c):
        dump(self.source, c)
        execute(design.solve, self.source, self.out)
        return runcheck.verify(self.source, self.out, details=True)

    def test_wrong_way_blocks_every_entry_before_solving(self):
        c = pump(op=">=")
        dump(self.source, c)
        for args in (["preflight", self.source], ["run", self.source, self.out]):
            proc = subprocess.run(
                [sys.executable, ROOT / "scripts/machine.py", *args], capture_output=True, text=True
            )
            self.assertEqual(proc.returncode, 6, proc.stdout + proc.stderr)
            r = json.loads(proc.stdout)
            self.assertEqual(r["status"], "REVIEW_REQUIRED")
            self.assertFalse(r["checked"])
            self.assertIn("peak_pump_kW", r["coverage"]["analyses"][0]["open_metrics"])
        self.assertFalse(self.out.exists())
        path = self.root / "inputs/test"
        path.mkdir(parents=True)
        dump(path / "case.json", c)
        with patch("process.solve", side_effect=AssertionError("analysis ran")):
            plan = workbench.plan(self.root, "test")
            self.assertEqual(plan["status"], "REVIEW_REQUIRED")
            self.assertEqual(
                workbench.solve(self.root, "test", plan["input_sha256"])["status"],
                "REVIEW_REQUIRED",
            )
            self.assertFalse((self.root / "runs/test").exists())
            with self.assertRaisesRegex(ValueError, "REVERSED_DEMAND"):
                execute(design.solve, self.source, self.out)

    def test_mixed_units_and_signs(self):
        for expr, op in (("pumpRating-power", ">="), ("power-pumpRating", "<="), ("-power", ">=")):
            c = pump(expr, op, -0.7 if expr == "-power" else 0)
            review = acceptance.coverage(c)
            self.assertEqual(review["holds"], [])
            self.assertEqual(review["analyses"][0]["open_metrics"], [])
        self.assertIn("REVERSED_DEMAND", codes(pump("pumpRating-power", "<=", 0)))
        self.assertEqual(
            self.study(pump("pumpRating-power", ">=", 0))["status"], "NO_FEASIBLE_OPTION"
        )

    def test_intent_is_specific_and_never_fills_a_missing_upper_limit(self):
        c = pump(op=">=")
        r = c["screen"]["requirements"][-1]
        r["intent"] = dict(input="power", direction="maximum", basis="Power budget")
        self.assertIn("INTENT_MISMATCH", codes(c))
        r["intent"]["direction"] = "minimum"
        review = acceptance.coverage(c)
        self.assertEqual(review["holds"], [])
        self.assertIn("peak_pump_kW", review["analyses"][0]["open_metrics"])
        self.assertIn("peak_pump_kW", review["analyses"][0]["minimum_metrics"])
        self.assertTrue(self.study(c)["checked"])
        r["intent"]["basis"] = " "
        with self.assertRaises(ValueError):
            design.validate(c)

    def test_cancelled_terms_and_duplicate_channels(self):
        for expr in (
            "power-power",
            "2*power-power-power",
            "power*0",
            "power/power",
            "power**0",
            "power-alias+pumpRating",
            "sqrt(power)-sqrt(alias)",
        ):
            with self.subTest(expr=expr):
                c = pump(expr)
                c["screen"]["analyses"][0]["read"]["alias"] = ["peak_pump_kW", "kW"]
                self.assertIn("CANCELLED_INPUT", codes(c))
        self.assertFalse(codes(pump("1.0000000000000000001*power-power")))

    def test_incompatible_intervals_after_allowance_and_conversion(self):
        c = pump()
        c["screen"]["requirements"].append(
            dict(id="floor", expr="power", unit="W", op=">=", limit=700)
        )
        self.assertEqual(codes(c), set())
        c["screen"]["requirements"][-1]["uncertainty"] = dict(bound=0.001, basis="Exercise")
        self.assertIn("CONFLICTING_LIMITS", codes(c))
        c["screen"]["requirements"][-1].update(expr="2*power", limit=1500)
        self.assertIn("CONFLICTING_LIMITS", codes(c))

    def test_order_cycles_and_load_visibility(self):
        c = pump()
        c["definitions"] = {"dia": ["later", "mm"], "later": ["bore", "mm"]}
        self.assertIn("FORWARD_REFERENCE", codes(c))
        c["definitions"]["later"] = ["dia", "mm"]
        self.assertIn("CIRCULAR_REFERENCE", codes(c))
        c["definitions"] = {"dia": ["supply", "mm"]}
        self.assertIn("UNBOUND_INPUT", codes(c))
        c = pump()
        c["screen"]["analyses"][0]["capacities"]["peak_pump_kW"] = dict(
            limit=dict(calc="power", unit="kW"), unit="kW", basis="Circular rating"
        )
        self.assertIn("CIRCULAR_REFERENCE", codes(c))

    def test_transitive_sources_and_opaque_relations(self):
        c = pump("max(power,pumpRating)")
        c["definitions"] = {"dia": ["2*bore/2", "mm"]}
        a = c["screen"]["analyses"][0]
        a["case"]["bore_mm"]["calc"] = "dia"
        review = acceptance.coverage(c)
        self.assertIn("peak_pump_kW", review["analyses"][0]["open_metrics"])
        trace = review["requirements"][-1]
        self.assertIn("screen.actuator.peak_pump_kW", trace["sources"])
        self.assertIn("definition.dia", trace["sources"])
        self.assertIn("parameter.bore", trace["sources"])
        self.assertIn("load.supply", trace["sources"])
        self.assertIn("constant.pumpRating", trace["sources"])
        self.assertEqual(trace["directions"]["power"], "unresolved")

    def test_replay_reconstructs_probes_and_trace(self):
        c = pump("pumpRating-power", ">=", 0)
        c["constants"]["pumpRating"][0] = 850
        record = self.study(c)
        self.assertTrue(record["checked"])
        probes = runcheck.rows(self.out / "requirement-probes.csv")
        peak = next(v for v in probes if v["input"] == "power" and v["load"] == "high")
        self.assertEqual(peak["response"], "DECREASING")
        self.assertAlmostEqual(
            float(peak["nominal"]), 0.85 - 5.2 * 3.141592653589793 * 400 * 0.1 / 850
        )
        for name in ("requirement-probes.csv", "requirement-trace.csv"):
            p = self.out / name
            original = p.read_bytes()
            p.write_bytes(original.replace(b"power", b"fake", 1))
            m = load(self.out / "manifest.json")
            m["files_sha256"][name] = sha(p)
            dump(self.out / "manifest.json", m)
            with self.assertRaisesRegex(ValueError, name):
                runcheck.verify(self.source, self.out)
            p.write_bytes(original)
            m["files_sha256"][name] = sha(p)
            dump(self.out / "manifest.json", m)

    def test_saturated_local_response_is_advisory(self):
        r = self.study(pump("min(power,pumpRating)"))
        self.assertTrue(r["checked"])
        self.assertGreater(r["requirement_probes"]["attention"], 0)
        power = [
            p for p in runcheck.rows(self.out / "requirement-probes.csv") if p["input"] == "power"
        ]
        self.assertEqual({p["response"] for p in power}, {"FLAT_LOCAL"})

    def test_derived_identity_and_distinct_solver_phases(self):
        c = pump()
        c["definitions"] = {"dia": ["bore", "mm"], "diameter": ["dia", "mm"]}
        c["screen"]["requirements"].append(
            dict(id="circular", expr="diameter-bore", op="<=", limit=0, unit="mm")
        )
        self.assertIn("CANCELLED_INPUT", codes(c))
        c = pump()
        c["validation"] = copy.deepcopy(c["screen"])
        c["validation"]["requirements"] = [
            dict(
                id="other",
                expr="power",
                op=">=",
                limit=1,
                unit="kW",
                intent=dict(input="power", direction="minimum", basis="Independent duty"),
            )
        ]
        self.assertEqual(codes(c), set())

    def test_requirement_conflicts_with_fixed_rating(self):
        c = pump(op=">=", limit=0.71)
        a = c["screen"]["analyses"][0]
        a["capacities"]["peak_pump_kW"] = dict(
            limit=dict(calc="pumpRating", unit="kW"), unit="kW", basis="Exercise"
        )
        self.assertIn("CONFLICTING_LIMITS", codes(c))
        a["capacities"]["peak_pump_kW"]["limit"] = 0.71
        self.assertFalse(codes(c))
        a["capacities"]["peak_pump_kW"]["uncertainty"] = dict(bound=0.001, basis="Loss")
        self.assertIn("CONFLICTING_LIMITS", codes(c))

    def test_upstream_demand_does_not_inherit_downstream_acceptance(self):
        c = pump()
        axis = c["screen"]["analyses"][0]
        second = copy.deepcopy(axis)
        second.update(id="slave", read={"output": ["minimum_force_margin_N", "N"]})
        second["case"]["phases"][0]["required_N"] = dict(calc="reserve", unit="N")
        c["screen"]["analyses"].append(second)
        c["screen"]["requirements"] = [dict(id="force", expr="output", op=">=", unit="N", limit=0)]
        review = acceptance.coverage(c)
        self.assertFalse(review["holds"])
        self.assertIn("minimum_force_margin_N", review["analyses"][0]["indirect_metrics"])
        self.assertIn(
            "screen.actuator.minimum_force_margin_N", review["requirements"][0]["sources"]
        )
        self.assertEqual(review["analyses"][0]["requirement_metrics"], [])
        axis["case"]["phases"][0]["required_N"] = dict(calc="output", unit="N")
        self.assertIn("CIRCULAR_REFERENCE", codes(c))

    def test_probe_domain_error_and_zero_step(self):
        c = pump()
        c["constants"]["offset"] = [0, "1"]
        c["screen"]["requirements"] = [
            dict(id="root", expr="sqrt(offset)", op="<=", unit="1", limit=1)
        ]
        result = self.study(c)
        self.assertTrue(result["checked"])
        rows = runcheck.rows(self.out / "requirement-probes.csv")
        self.assertEqual({r["response"] for r in rows}, {"UNRESOLVED"})
        self.assertEqual(float(rows[0]["step"]), 1e-6)
        self.assertEqual(rows[0]["low"], "")
        self.assertAlmostEqual(float(rows[0]["high"]), 0.001)

    def test_failed_candidate_has_no_fabricated_measurements(self):
        c = pump()
        c["parameters"]["bore"] = ["mm", 32]
        c["screen"]["analyses"].append(dict(id="later", solver="stack", case={}, read={}))
        record = self.study(c)
        self.assertFalse(record["checked"])
        self.assertEqual(record["requirement_probes"]["count"], 0)
        self.assertFalse((self.out / "requirement-probes.csv").exists())
        self.assertTrue((self.out / "requirement-trace.csv").exists())

    def test_injected_failure_flips_the_decision(self):
        c = pump(limit=0.77)
        self.assertTrue(self.study(c)["checked"])
        self.source = self.root / "fault.json"
        self.out = self.root / "fault"
        c["screen"]["requirements"][-1]["limit"] = 0.76
        record = self.study(c)
        self.assertFalse(record["checked"])
        self.assertIn("high.pump", record["details"]["rejection_examples"][0]["reasons"])
