"""Crossed operating conditions, traceable exclusions, CAD and replay."""

from pathlib import Path
import importlib.util
import math
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import execute, dump, load, sha
import acceptance, design, runcheck, workbench


def example(k="thermal"):
    return load(ROOT / f"assets/cases/design-{k}.json")


def factor(key, changes, **options):
    return dict(
        id=key, basis="Illustrative simultaneous change", levels={"adverse": changes}, **options
    )


def robust():
    return example() | dict(
        robustness=dict(
            factors=[
                factor("room", dict(ambient={"add": [0.6, "K"]})),
                factor("loss", dict(conductance={"scale": 0.98})),
            ]
        )
    )


def temp(h, t):
    a, b = math.exp(-h * 180 / 240), math.exp(-h * 90 / 240)
    return t + ((1 - a) * 75 + a * (1 - b) * 8) / (h * (1 - a * b))


class Robust(unittest.TestCase):
    def setUp(self):
        td = TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.src = self.root / "case.json"
        self.out = self.root / "study"

    def study(self, c):
        dump(self.src, c)
        execute(design.solve, self.src, self.out)
        return runcheck.verify(
            self.src, self.out, pin=sha(self.out / "manifest.json"), details=True
        )

    def rows(self, k):
        return runcheck.rows(self.out / k)

    def reseal(self, k):
        file = self.out / k
        lines = file.read_bytes().splitlines(keepends=True)
        file.write_bytes(b"".join(lines[:-1]))
        m = load(self.out / "manifest.json")
        m["files_sha256"][k] = sha(file)
        dump(self.out / "manifest.json", m)
        with self.assertRaises(ValueError):
            runcheck.verify(self.src, self.out)

    def test_joint_failure_changes_winner_and_replays_all_temperatures(self):
        c = robust()
        r = self.study(c)
        self.assertEqual(r["selected"], "D0004")
        summary = r["integrity"]["robustness"]
        self.assertEqual(summary["candidate_loads"], 40)
        self.assertEqual(summary["screened"], 40)
        self.assertEqual(summary["combined_failures"], 1)
        self.assertTrue(r["receipt_checked"])
        conditions = {row["load"]: row for row in self.rows("conditions.csv")}
        self.assertEqual(len(conditions), 8)
        for i, h in enumerate(c["parameters"]["conductance"][1:], 1):
            checks = self.rows(f"search/D{i:04d}/screen/checks.csv")
            self.assertEqual(len(checks), 8)
            for check in checks:
                scenario = conditions[check["load"]]
                t = c["loads"][scenario["base"]]["ambient"][0]
                if scenario["factor_room"] == "adverse":
                    t += 0.6
                k = h * (0.98 if scenario["factor_loss"] == "adverse" else 1)
                self.assertAlmostEqual(float(check["actual"]), temp(k, t), places=9)
        item = next(row for row in self.rows("robustness.csv") if row["candidate"] == "D0003")
        self.assertAlmostEqual(float(item["original_duty_margin"]), 0.90865518)
        self.assertAlmostEqual(float(item["worst_margin"]), -0.26746160)
        self.assertEqual(item["combined_only"], "True")
        self.assertEqual(r["details"]["governing"][0]["loads"], [item["worst_load"]])
        self.reseal("conditions.csv")

    def test_sensitivity_compares_matched_pairs(self):
        self.study(robust())
        group = {
            row["factor"]: row
            for row in self.rows("sensitivity.csv")
            if row["candidate"] == "D0003"
        }
        self.assertAlmostEqual(float(group["room"]["span"]), 0.6)
        self.assertAlmostEqual(float(group["loss"]["span"]), temp(1.96, 42) - temp(2, 42))
        self.assertEqual(group["room"]["groups"], "4")
        self.reseal("sensitivity.csv")

    def test_linked_inputs_only_move_together(self):
        c = robust()
        c["robustness"]["factors"] = [
            factor("joint", dict(ambient=dict(add=[0.6, "K"]), conductance=dict(scale=0.98)))
        ]
        r = self.study(c)
        self.assertEqual(r["selected"], "D0004")
        self.assertEqual(r["integrity"]["robustness"]["combined_failures"], 0)
        self.assertEqual(len(self.rows("conditions.csv")), 4)

    def test_supported_exclusion_kept_with_reason(self):
        c = robust()
        c["robustness"]["exclude"] = [
            dict(when=dict(room="adverse", loss="adverse"), basis="Synthetic modes locked apart")
        ]
        r = self.study(c)
        self.assertEqual(r["selected"], "D0003")
        self.assertEqual(r["integrity"]["robustness"]["excluded_loads"], 2)
        rows = self.rows("conditions.csv")
        self.assertEqual(sum(x["exclusion"] == "Synthetic modes locked apart" for x in rows), 2)
        self.assertEqual(len(self.rows("requirements.csv")), 6)
        self.reseal("robustness.csv")

    def test_midpoint_finds_interior_violation(self):
        c = example()
        c.update(
            parameters={"x": ["1", 0]},
            constants={},
            loads={"run": {}},
            screen=dict(
                requirements=[dict(id="peak", expr="x*(2-x)", op="<=", limit=0.9, unit="1")]
            ),
            objectives=[dict(id="cost", expr="x", sense="min", unit="1")],
        )
        c["robustness"] = dict(
            factors=[factor("shift", dict(x=dict(add=[2, "1"])), subdivisions=2)]
        )
        r = self.study(c)
        self.assertEqual(r["status"], "NO_FEASIBLE_OPTION")
        self.assertEqual(len(self.rows("conditions.csv")), 3)
        self.assertEqual(float(self.rows("robustness.csv")[0]["worst_margin"]), -0.1)

    def test_derived_input_recomputed_and_solver_reused(self):
        import thermal

        c = robust()
        c["constants"]["extra"] = [0.1, "K"]
        c["definitions"] = dict(reserve=["extra*2", "K"])
        c["screen"]["requirements"].append(
            dict(id="spare", expr="reserve", op="<=", unit="K", limit=1)
        )
        c["robustness"]["factors"] = [factor("margin", dict(extra=dict(add=[0.1, "K"])))]
        with patch.object(thermal, "solve", wraps=thermal.solve) as fn:
            r = self.study(c)
            calls = [
                a for a in fn.call_args_list if len(a.args) > 1 and isinstance(a.args[1], Path)
            ]
            self.assertEqual(len(calls), 12)
        self.assertEqual(r["integrity"]["robustness"]["screen_reused"], 10)
        self.assertEqual(
            next(v["actual"] for v in r["details"]["governing"] if v["id"] == "spare"), 0.4
        )
        self.reseal("scenarios.csv")

    def test_budgets_stop_before_artifacts(self):
        c = robust()
        c["robustness"]["budget"] = 39
        folder = self.root / "inputs" / "bounded"
        folder.mkdir(parents=True)
        dump(folder / "case.json", c)
        p = workbench.plan(self.root, "bounded")
        self.assertEqual(p["status"], "REVIEW_REQUIRED")
        self.assertIn("ROBUST_BUDGET", {v["code"] for v in p["coverage"]["holds"]})
        self.assertEqual(p["coverage"]["robustness"]["candidate_loads"], 40)
        self.assertFalse((self.root / "runs").exists())

    def test_workspace_reports_and_replays_grid(self):
        folder = self.root / "inputs" / "grid"
        folder.mkdir(parents=True)
        dump(folder / "case.json", robust())
        p = workbench.plan(self.root, "grid")
        self.assertEqual(p["coverage"]["robustness"]["loads"], 8)
        r = workbench.solve(self.root, "grid", p["input_sha256"])
        verified = workbench.inspect(self.root, "grid", r["run_id"], r["record_sha256"])
        self.assertEqual(verified["selected"], "D0004")
        self.assertEqual(verified["review"]["integrity"]["robustness"]["screened"], 40)
        self.assertIn("study/conditions.csv", r["review"]["artifacts"].values())

    def test_invalid_factors_rejected(self):
        c = robust()
        valid = c["robustness"]["factors"]
        for item in [
            factor("unknown", dict(peak=dict(scale=1.1))),
            factor("unitMismatch", dict(ambient=dict(add=[1, "mm"]))),
            factor("absolute", dict(ambient=dict(add=[1, "degC"]))),
            factor("offsetScale", dict(ambient=dict(scale=1.1))),
            factor("empty", dict(ambient=dict(add=[0, "K"]))),
            factor("inert", dict(conductance=dict(scale=1))),
            factor("double", dict(conductance=dict(scale=1.1, add=[1, "W/K"]))),
            factor("bad", dict(ambient=dict(add=[1, "K"])), subdivisions=True),
            factor("bad", dict(ambient=dict(add=[1, "K"])), subdivisions=33),
            factor("path", {"../x": dict(scale=2)}),
        ]:
            with self.subTest(item=item), self.assertRaises(ValueError):
                design.validate(c | {"robustness": dict(factors=[item])})
        for fs in [[], valid + [valid[0]], valid + [valid[0] | dict(id="alsoRoom")]]:
            with self.assertRaises(ValueError):
                design.validate(c | {"robustness": dict(factors=fs)})

    def test_invalid_exclusion_and_budget(self):
        c = robust()
        for rule in [
            dict(when={"room": "missing", "loss": "adverse"}, basis="test"),
            dict(when={"room": "adverse"}, basis="test"),
            dict(when={"room": "nominal", "loss": "nominal"}, basis="test"),
            dict(when={"room": "adverse", "loss": "adverse"}, basis=""),
        ]:
            with self.assertRaises(ValueError):
                design.validate(c | {"robustness": c["robustness"] | dict(exclude=[rule])})
        for n in (0, 5001, True):
            with self.assertRaises(ValueError):
                design.validate(c | {"robustness": c["robustness"] | dict(budget=n)})

    def test_varying_domain_stops_and_reports_unreached(self):
        c = robust()
        c["integrity"] = dict(
            domains=[
                dict(
                    id="roomTest",
                    phase="screen",
                    expr="ambient",
                    unit="degC",
                    max=42,
                    basis="Calibration range",
                )
            ]
        )
        r = self.study(c)
        self.assertEqual(r["status"], "MODEL_REVIEW_REQUIRED")
        self.assertEqual(r["integrity"]["robustness"]["unreached"], 10)
        self.assertEqual(sum(row["status"] == "BLOCKED" for row in self.rows("scenarios.csv")), 10)
        self.assertIsNone(r["selected"])

    def test_rerun_control_uses_unperturbed_candidate(self):
        c = robust()
        c["integrity"] = dict(
            challenges=[
                dict(
                    id="warm",
                    input="ambient",
                    unit="degC",
                    value=43,
                    load="hot",
                    requirement="hotspot",
                    expect="increase",
                    min_delta=0.99999,
                    max_delta=1.00001,
                    basis="Translation by one kelvin",
                )
            ]
        )
        r = self.study(c)
        self.assertEqual(r["selected"], "D0004")
        self.assertAlmostEqual(float(self.rows("model-checks.csv")[-1]["baseline"]), temp(3, 42))

    def test_validation_rejects_nominal_winner(self):
        c = robust()
        c["screen"]["requirements"][0]["limit"] = 100
        c["validation"] = dict(
            requirements=[dict(id="minimum", expr="conductance", op=">=", unit="W/K", limit=2)]
        )
        r = self.study(c)
        self.assertEqual(r["selected"], "D0004")
        self.assertEqual(self.rows("candidates.csv")[2]["rejected_at"], "validation")
        self.assertEqual(len(self.rows("requirements.csv")), 16)
        self.assertEqual(len(self.rows("verification-plan.csv")), 16)

    def test_objective_bounds_and_conditions_together(self):
        c = robust()
        c["objectives"][0]["uncertainty"] = dict(bound=1.1, basis="Deliberate ranking overlap")
        r = self.study(c)
        self.assertEqual(r["integrity"]["ranking"]["rivals"], ["D0005"])
        self.assertEqual(r["integrity"]["candidate"], "D0004")
        self.assertIsNone(r["selected"])

    @unittest.skipUnless(importlib.util.find_spec("cadquery"), "engineering")
    def test_rebuilds_changed_assembly_and_reuses_nominal(self):
        c = example("panel")
        c["robustness"] = dict(factors=[factor("cut", dict(port=dict(add=[100, "um"])))])
        r = self.study(c)
        self.assertEqual(r["selected"], "D0002")
        self.assertEqual(r["integrity"]["robustness"]["variant_assemblies"], 1)
        trial = self.out / "search/D0002"
        variants = list((trial / "variants").glob("*/assembly/assembly.step"))
        self.assertEqual(len(variants), 1)
        self.assertNotEqual(
            load(variants[0].parent / "model.json"), load(trial / "assembly/model.json")
        )
        self.assertTrue((trial / "assembly/assembly.step").exists())

    @unittest.skipUnless(importlib.util.find_spec("cadquery"), "engineering")
    def test_validation_uses_changed_step_for_service_gauge(self):
        c = example("access")
        c["parameters"] = dict(thickness=["mm", 6], port=["mm", 22, 24])
        c["robustness"] = dict(factors=[factor("cut", dict(port=dict(add=[-1.5, "mm"])))])
        r = self.study(c)
        self.assertEqual(r["selected"], "D0002")
        self.assertEqual(r["integrity"]["robustness"]["variant_assemblies"], 2)
        bad = next(v for v in self.rows("scenarios.csv") if v["status"] == "BLOCKED")
        self.assertEqual(bad["candidate"], "D0001")
        self.assertIn("gauge vs Deck", bad["reason"])
        self.assertTrue((self.out / "search/D0001" / bad["assembly"] / "assembly.step").is_file())
        self.assertEqual(self.rows("candidates.csv")[0]["rejected_at"], "validation")

    def test_handoff_audits_every_condition(self):
        workbench.seed(self.root, "multi", "thermal")
        dump(self.root / "inputs/multi/case.json", robust())
        p = workbench.plan(self.root, "multi")
        r = workbench.solve(self.root, "multi", p["input_sha256"])
        self.assertFalse(r["review"]["holds"])
        review = (self.root / r["entry"]).read_text(encoding="utf8")
        self.assertIn("Margins across operating conditions", review)
        self.assertIn("S00008", review)
        checks = runcheck.rows(self.root / "runs/multi" / r["run_id"] / "review/cross-checks.csv")
        self.assertEqual(len(checks), 8)
        self.assertTrue(all(x["passed"] == "True" for x in checks))

    def test_nominal_rank_shown_separately(self):
        r = self.study(robust())
        summary = r["integrity"]["robustness"]
        self.assertEqual(summary["nominal_screen_first"], "D0003")
        self.assertEqual(summary["robust_screen_first"], "D0004")
        self.assertEqual(summary["nominal_screen_pass"], 3)
        choices = self.rows("candidates.csv")
        self.assertEqual(choices[2]["nominal_screen_rank"], "1")
        self.assertEqual(choices[2]["screen_rank"], "")
        self.assertAlmostEqual(float(choices[2]["nominal_objective_coolest"]), temp(2, 42))
        self.assertEqual(choices[3]["screen_rank"], "1")
        self.assertEqual(choices[3]["comparison"], "FIRST_ACROSS_CONDITIONS")

    def test_multiple_levels_and_scaled_output(self):
        c = robust()
        c["robustness"]["factors"][1]["levels"]["cleaner"] = dict(conductance=dict(scale=1.04))
        r = self.study(c)
        self.assertEqual(r["integrity"]["robustness"]["loads"], 12)
        self.assertAlmostEqual(float(self.rows("candidates.csv")[3]["objective_smallest"]), 3.12)
        self.assertEqual(len(self.rows("requirements.csv")), 12)

    def test_no_inert_or_disconnected_factor(self):
        c = robust()
        c["constants"]["unused"] = [1, "mm"]
        c["robustness"]["factors"] = [factor("fixture", dict(unused=dict(scale=2)))]
        self.assertIn(
            "DISCONNECTED_VARIATION", {h["code"] for h in acceptance.coverage(c)["holds"]}
        )
        c["constants"]["unused"][0] = 0
        with self.assertRaises(ValueError):
            design.validate(c)

    def test_duplicate_subdivision_and_load_collision(self):
        c = robust()
        item = c["robustness"]["factors"][0]
        item.update(subdivisions=2)
        item["levels"]["duplicate"] = dict(ambient=dict(add=[0.3, "K"]))
        with self.assertRaises(ValueError):
            design.validate(c)
        c = robust()
        c["loads"]["s00003"] = c["loads"].pop("shop")
        with self.assertRaises(ValueError):
            design.validate(c)

    def test_robustness_on_catalogue_screen_preserves_choice(self):
        c = example("guide")
        first_load = next(iter(c["loads"].values()))
        target = next(k for k, v in first_load.items() if v[0])
        c["robustness"] = dict(factors=[factor("service", {target: dict(scale=1.01)})])
        import shutil

        shutil.copy(ROOT / "assets/cases" / c["catalog_file"], self.root / c["catalog_file"])
        r = self.study(c)
        self.assertEqual(r["integrity"]["robustness"]["loads"], 4)
        self.assertEqual(r["integrity"]["robustness"]["screened"], 4 * r["candidates"])

    def test_scaled_quantity_cannot_hide_zero_conversion(self):
        c = robust()
        c["robustness"]["factors"][1]["levels"]["adverse"]["conductance"] = dict(add=[0, "W/K"])
        with self.assertRaises(ValueError):
            design.validate(c)

    def test_real_inputs_in_axial_independent_check(self):
        import independent

        c = example()
        c.update(
            parameters=dict(width=["mm", 3]),
            constants=dict(depth=[2, "mm"]),
            loads=dict(duty=dict(force=[60, "N"])),
            screen=dict(
                requirements=[
                    dict(id="stress", expr="force/(width*depth)", unit="MPa", op="<=", limit=15)
                ]
            ),
            objectives=[dict(id="stock", expr="width", unit="mm", sense="min")],
        )
        c["robustness"] = dict(
            factors=[
                factor("cut", dict(width=dict(add=[-500, "um"]))),
                factor("peak", dict(force=dict(scale=1.1))),
            ]
        )
        r = self.study(c)
        evidence = independent.audit(
            c, self.out, r, [dict(method="axial_stress", metric="stress", tolerance=1e-9)]
        )
        self.assertEqual(len(evidence), 4)
        self.assertTrue(all(q["passed"] for q in evidence))
        self.assertAlmostEqual(max(q["expected"] for q in evidence), 13.2)

    def test_study_preserves_excluded_and_unattempted_regions(self):
        c = robust()
        c["validation"] = dict(
            requirements=[dict(id="floor", expr="conductance", op=">=", limit=1, unit="W/K")]
        )
        r = self.study(c)
        self.assertEqual(r["integrity"]["robustness"]["downstream_not_run"], 32)
        self.assertEqual(sum(row["status"] == "NOT_RUN" for row in self.rows("scenarios.csv")), 32)

    def test_compact_plan_includes_reviewable_variations(self):
        c = example("robust")
        p = acceptance.coverage(c)["robustness"]
        self.assertEqual(p["specification"], c["robustness"])
        self.assertEqual(p["candidate_loads"], 40)
