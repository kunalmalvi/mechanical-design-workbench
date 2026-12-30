"""Disconnected loads, physical interventions and corrupted model evidence."""

import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import execute, dump, load, sha
import acceptance, design, runcheck, workbench


def thermal():
    return load(ROOT / "assets/cases/design-thermal.json")


def challenge(**kw):
    item = dict(
        id="rise",
        input="ambient",
        unit="degC",
        value=43,
        load="hot",
        requirement="hotspot",
        expect="reject",
        basis="Translation of the periodic thermal solution by 1 K",
    )
    return item | kw


def codes(case):
    return {h["code"] for h in acceptance.coverage(case)["holds"]}


class Integrity(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root / "case.json"
        self.out = self.root / "run"

    def study(self, c):
        dump(self.src, c)
        execute(design.solve, self.src, self.out)
        return runcheck.verify(self.src, self.out, details=True)

    def edit_and_reseal(self, file, before, after):
        p = self.out / file
        old = p.read_bytes()
        self.assertIn(before, old)
        p.write_bytes(old.replace(before, after, 1))
        m = load(self.out / "manifest.json")
        m["files_sha256"][file] = sha(p)
        dump(self.out / "manifest.json", m)
        with self.assertRaises(ValueError):
            runcheck.verify(self.src, self.out)

    def test_constant_ambient_cannot_hide_declared_hot_duty(self):
        c = thermal()
        c["screen"]["analyses"][0]["case"]["ambient_C"] = 25
        dump(self.src, c)
        for args in (["preflight", self.src], ["run", self.src, self.out]):
            p = subprocess.run(
                [sys.executable, ROOT / "scripts/machine.py", *args], text=True, capture_output=True
            )
            self.assertEqual(p.returncode, 6, p.stdout + p.stderr)
            self.assertIn(
                "DISCONNECTED_LOAD", {h["code"] for h in json.loads(p.stdout)["coverage"]["holds"]}
            )
        self.assertFalse(self.out.exists())
        with patch("thermal.solve", side_effect=AssertionError("solver ran")):
            with self.assertRaisesRegex(ValueError, "DISCONNECTED_LOAD"):
                self.study(c)

    def test_objective_and_cancelled_paths_are_not_load_coverage(self):
        c = thermal()
        a = c["screen"]["analyses"][0]
        a["case"]["ambient_C"] = 25
        c["objectives"].append(dict(id="order", expr="ambient", sense="min", unit="degC"))
        self.assertIn("DISCONNECTED_LOAD", codes(c))
        a["case"]["ambient_C"] = dict(calc="ambient-ambient+cool", unit="degC")
        c["constants"]["cool"] = [25, "degC"]
        self.assertIn("DISCONNECTED_LOAD", codes(c))

    def test_duplicate_labels_and_missing_mandatory_duty(self):
        c = thermal()
        c["loads"]["second"] = copy.deepcopy(c["loads"]["shop"])
        c["integrity"] = {"required_loads": ["shop", "hot", "overload"]}
        self.assertIn("MISSING_LOAD", codes(c))
        del c["integrity"]
        plan = acceptance.coverage(c)
        self.assertEqual(plan["holds"], [])
        self.assertIn("DUPLICATE_LOAD", {r["code"] for r in plan["integrity"]["warnings"]})

    def test_dead_definition_and_fixed_boundary(self):
        c = thermal()
        c["definitions"] = {"unused": ["spare*2", "mm"]}
        c["parameters"]["spare"] = ["mm", 1, 2]
        self.assertIn("DISCONNECTED_PARAMETER", codes(c))
        del c["parameters"]["spare"], c["definitions"]
        c["loads"] = {"steady": {}}
        c["screen"]["analyses"][0]["case"]["ambient_C"] = 25
        self.assertFalse(codes(c))

    def test_deliberate_failure_keeps_candidate_and_replays(self):
        c = thermal()
        c["integrity"] = dict(
            required_loads=["shop", "hot"], challenges=[challenge(min_delta=0.999, max_delta=1.001)]
        )
        record = self.study(c)
        self.assertEqual(record["selected"], "D0003")
        integrity = record["integrity"]
        self.assertEqual(integrity["state"], "CHECKS_PASSED")
        self.assertEqual(integrity["rerun"], 1)
        row = next(
            v for v in runcheck.rows(self.out / "model-checks.csv") if v["kind"] == "challenge"
        )
        self.assertEqual(row["candidate"], "D0003")
        self.assertAlmostEqual(float(row["baseline"]), 75.09134482)
        self.assertAlmostEqual(float(row["actual"]), 76.09134482)
        self.assertEqual(row["passed"], "True")
        self.assertIn("model-checks.csv", (self.out / "report.html").read_text())
        self.edit_and_reseal("model-checks.csv", b"76.091", b"75.091")

    def test_incorrect_oracle_withholds_selection_and_replays(self):
        c = thermal()
        c["integrity"] = dict(challenges=[challenge(value=42.1)])
        r = self.study(c)
        self.assertEqual(r["status"], "MODEL_REVIEW_REQUIRED")
        self.assertFalse(r["checked"])
        self.assertIsNone(r["selected"])
        self.assertEqual(r["integrity"]["failed"], ["rise"])
        self.assertFalse((self.out / "requirements.csv").exists())
        self.assertIn("D0003", r["details"]["search"]["explanation"])
        p = subprocess.run(
            [sys.executable, ROOT / "scripts/machine.py", "verify", self.src, self.out],
            capture_output=True,
            text=True,
        )
        self.assertEqual(p.returncode, 6, p.stdout + p.stderr)

    def test_invariant_and_unaffected_solver_reuse(self):
        c = thermal()
        other = copy.deepcopy(c["screen"]["analyses"][0])
        other.update(id="reference", read={"referenceTemp": ["peak_upper_bound_C.0", "degC"]})
        other["case"]["ambient_C"] = 25
        c["screen"]["analyses"].append(other)
        c["integrity"] = dict(
            challenges=[challenge(expect="increase")],
            balances=[
                dict(
                    id="translation",
                    phase="screen",
                    left="peak-ambient",
                    right="referenceTemp-baseTemp",
                    unit="K",
                    tolerance=1e-8,
                    basis="Identical periodic thermal networks",
                )
            ],
        )
        c["constants"]["baseTemp"] = [25, "degC"]
        r = self.study(c)
        self.assertTrue(r["checked"])
        self.assertEqual(r["integrity"]["rerun"], 1)
        self.assertEqual(r["integrity"]["reused"], 1)
        self.assertEqual(r["integrity"]["balances"], 11)
        self.assertEqual(
            len(list((self.out / "search/D0003/challenges").rglob("temperatures.csv"))), 1
        )
        self.edit_and_reseal(
            "search/D0003/challenges/rise/analyses/thermalCycle/input.json", b"43", b"42"
        )

    def test_wrong_cross_model_balance_is_a_hold(self):
        c = thermal()
        c["integrity"] = dict(
            balances=[
                dict(
                    id="temperature",
                    phase="screen",
                    left="peak",
                    right="ambient",
                    unit="degC",
                    tolerance=1,
                    basis="Deliberately false isothermal assumption",
                )
            ]
        )
        r = self.study(c)
        self.assertEqual(r["status"], "MODEL_REVIEW_REQUIRED")
        self.assertIn("temperature", r["integrity"]["failed"])

    def test_recomputed_definitions_loads_and_validation(self):
        c = thermal()
        c["parameters"] = {"size": ["W/K", 1, 2, 3]}
        c["definitions"] = {"conductance": ["size*scale", "W/K"]}
        c["constants"]["scale"] = [1, "1"]
        c["validation"] = c.pop("screen")
        c["screen"] = dict(
            requirements=[dict(id="bound", expr="size", op=">=", unit="W/K", limit=1)]
        )
        c["objectives"] = c["objectives"][:1]
        c["integrity"] = dict(
            challenges=[
                challenge(input="size", unit="mW/K", value=3000, expect="decrease"),
                challenge(id="factor", input="scale", unit="1", value=1.5, expect="decrease"),
            ]
        )
        r = self.study(c)
        self.assertTrue(r["checked"])
        rows = [v for v in runcheck.rows(self.out / "model-checks.csv") if v["kind"] == "challenge"]
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertAlmostEqual(float(row["actual"]), 65.353964, places=5)

    def test_reject_invalid_and_no_op_probes(self):
        for item in (
            challenge(value=42),
            challenge(input="peak"),
            challenge(unit="mm"),
            challenge(requirement="absent"),
            challenge(max_delta=-2, min_delta=1),
            challenge(basis="TBD"),
        ):
            c = thermal()
            c["integrity"] = {"challenges": [item]}
            with self.subTest(item=item), self.assertRaises(ValueError):
                design.validate(c)
                acceptance.require_clear(c)

    def test_failed_search_has_no_challenge_evidence(self):
        c = thermal()
        c["screen"]["requirements"][0]["limit"] = 20
        c["integrity"] = dict(challenges=[challenge()])
        r = self.study(c)
        self.assertEqual(r["status"], "NO_FEASIBLE_OPTION")
        self.assertEqual(r["integrity"]["state"], "NOT_EVALUATED")
        self.assertFalse((self.out / "model-checks.csv").exists())

    def test_workbench_keeps_a_review_record_on_bad_challenge(self):
        c = thermal()
        c["integrity"] = dict(challenges=[challenge(expect="decrease")])
        folder = self.root / "inputs/check"
        folder.mkdir(parents=True)
        dump(folder / "case.json", c)
        plan = workbench.plan(self.root, "check")
        r = workbench.solve(self.root, "check", plan["input_sha256"])
        self.assertEqual(r["status"], "MODEL_REVIEW_REQUIRED")
        self.assertEqual(r["review"]["state"], "HOLD")
        v = workbench.inspect(self.root, "check", r["run_id"], r["record_sha256"])
        self.assertIsNone(v["selected"])

    def test_coupled_hydraulic_heat_transfer(self):
        c = load(ROOT / "assets/cases/design-cooling.json")
        r = self.study(c)
        self.assertEqual(r["selected"], "D0003")
        summary = r["integrity"]
        self.assertEqual((summary["rerun"], summary["reused"], summary["balances"]), (3, 1, 10))
        rows = runcheck.rows(self.out / "model-checks.csv")
        self.assertEqual({row["passed"] for row in rows}, {"True"})
        expected = 40 + 5.2 * 3.141592653589793 * (400 + 364) * 100 / 1000 * (1 / 0.85 - 1) / 2 / 4
        hot = next(row for row in rows if row["id"] == "hotRoom")
        self.assertAlmostEqual(float(hot["baseline"]), expected)
        self.assertAlmostEqual(float(hot["actual"]), expected + 6)
        self.assertEqual(hot["reused"], "actuator")

    def test_failed_upstream_check_is_not_a_successful_fault_test(self):
        c = load(ROOT / "assets/cases/design-cooling.json")
        c["integrity"]["challenges"] = [challenge(input="supply", unit="MPa", value=9)]
        r = self.study(c)
        self.assertFalse(r["checked"])
        row = runcheck.rows(self.out / "model-checks.csv")[-1]
        self.assertIn("capacity", row["reason"])
        self.assertEqual(row["rerun"], "actuator")

    def test_global_thermal_energy_and_elapsed_time(self):
        import thermal as model
        import numpy as np

        c = thermal()["screen"]["analyses"][0]["case"]
        c.update(ambient_C=23, capacitance_J_K=[240], ambient_W_K=[2], initial_C=[21])
        r = json.loads(json.dumps(model.compute(c)[0], default=lambda x: np.asarray(x).tolist()))
        self.assertFalse(acceptance.verdict("thermal", c, r))
        for key in ("cycle_s", "mean_power_W", "heat_to_ambient_J", "cycle_storage_change_J"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "thermal"):
                acceptance.verdict("thermal", c, r | {key: r[key] + 10})

    def test_renamed_signal_is_not_independent(self):
        c = thermal()
        c["screen"]["analyses"][0]["read"]["alias"] = ["peak_upper_bound_C.0", "degC"]
        c["integrity"] = {
            "balances": [
                dict(
                    id="fake",
                    phase="screen",
                    left="alias",
                    right="peak",
                    unit="K",
                    tolerance=1,
                    basis="Wrong reference",
                )
            ]
        }
        self.assertIn("DEPENDENT_BALANCE", codes(c))

    def test_parameter_intervention_equal_to_winner_is_inconclusive(self):
        c = thermal()
        c["integrity"] = {
            "challenges": [challenge(input="conductance", unit="W/K", value=2, expect="unchanged")]
        }
        r = self.study(c)
        self.assertFalse(r["checked"])
        self.assertIn("No input change", runcheck.rows(self.out / "model-checks.csv")[0]["reason"])

    def test_flat_load_observation_is_reported(self):
        c = thermal()
        c["screen"]["analyses"][0]["case"]["ambient_C"] = {
            "calc": "min(ambient,cap)",
            "unit": "degC",
        }
        c["constants"]["cap"] = [24, "degC"]
        info = self.study(c)["integrity"]
        self.assertEqual(info["unchanged_across_loads"], ["hotspot"])
        self.assertEqual(info["identical_solver_inputs"], ["screen.thermalCycle"])

    @unittest.skipUnless(importlib.util.find_spec("cadquery"), "CAD required")
    def test_geometry_rebuilt_on_dimension_change(self):
        c = load(ROOT / "assets/cases/design-link.json")
        c["validation"]["requirements"].append(
            dict(id="stressCheck", expr="vm", unit="MPa", op="<=", limit=11)
        )
        c["integrity"] = dict(
            challenges=[
                challenge(
                    input="depth",
                    unit="mm",
                    value=12,
                    load="peak",
                    requirement="stressCheck",
                    expect="decrease",
                )
            ]
        )
        r = self.study(c)
        self.assertTrue(r["checked"])
        row = runcheck.rows(self.out / "model-checks.csv")[0]
        self.assertEqual(row["rebuilt_assembly"], "True")
        self.assertAlmostEqual(float(row["actual"]), 1000 / 120, places=3)
        self.assertEqual(row["rerun"], "tetra")
