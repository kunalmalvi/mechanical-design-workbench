"""Decision evidence must include the alternatives that could change the answer."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import execute, dump, load, sha
import acceptance, design, runcheck


def cooling(fault=False):
    c = load(ROOT / "assets/cases/design-cooling.json")
    c["parameters"]["conductance"] = ["W/K", 2, 3, 3.95, 4, 5]
    c["screen"]["requirements"][0]["limit"] = 68
    c["loads"]["shop"]["ambient"] = [298.15, "K"]
    c["loads"]["hot"]["ambient"] = [313.15, "K"]
    del c["integrity"]["challenges"]
    if fault:
        c["constants"]["reference"] = [4, "W/K"]
        c["screen"]["analyses"][1]["case"]["phases"][0]["heat_W"][0]["calc"] = (
            "loss * reference / conductance"
        )
    return c


def reference(tolerance=1e-6):
    return dict(
        id="steady",
        requirement="hotspot",
        expr="ambient + (energy-useful)/(period*conductance)",
        tolerance=tolerance,
        basis="One node under constant heat, steady periodic solution",
    )


def domain(**kw):
    return (
        dict(
            id="flowRange",
            phase="screen",
            expr="conductance",
            unit="W/K",
            min=2,
            max=5,
            basis="Exercise calibration limits",
        )
        | kw
    )


def bounded(bound=0.03):
    c = cooling()
    c["objectives"][0]["uncertainty"] = dict(
        bound=bound, basis="Absolute variation in quoted index"
    )
    return c


class Decisions(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src = Path(tmp.name) / "study.json"
        self.out = Path(tmp.name) / "run"

    def study(self, c):
        dump(self.src, c)
        execute(design.solve, self.src, self.out)
        return runcheck.verify(self.src, self.out, details=True)

    def reseal(self, filename, old, new):
        path = self.out / filename
        data = path.read_bytes()
        self.assertIn(old, data)
        path.write_bytes(data.replace(old, new, 1))
        m = load(self.out / "manifest.json")
        m["files_sha256"][filename] = sha(path)
        dump(self.out / "manifest.json", m)
        with self.assertRaises(ValueError):
            runcheck.verify(self.src, self.out)

    def test_rejected_better_cooler_invalidates_nominal_selection(self):
        r = self.study(cooling(True))
        self.assertIsNone(r["selected"])
        self.assertEqual(r["status"], "MODEL_REVIEW_REQUIRED")
        s = r["integrity"]
        self.assertEqual(s["candidate"], "D0004")
        self.assertEqual(s["failed_candidates"], ["D0001", "D0002", "D0003", "D0005"])
        self.assertEqual(s["balances"], 10)
        rows = runcheck.rows(self.out / "model-checks.csv")
        rejected = next(x for x in rows if x["candidate"] == "D0003" and x["load"] == "hot")
        self.assertAlmostEqual(float(rejected["delta"]), 2.7879938855, places=7)
        self.reseal("model-checks.csv", b"D0003", b"D0004")

    def test_reference_including_rejected_and_unselected(self):
        c = cooling()
        c["integrity"] = dict(references=[reference()])
        r = self.study(c)
        self.assertEqual(r["selected"], "D0003")
        self.assertEqual(r["integrity"]["references"], 10)
        self.assertEqual(r["integrity"]["ranking"]["state"], "NOT_DECLARED")
        self.assertEqual(len(list(self.out.glob("search/*/screen/*/cooler/output.json"))), 10)

    def test_verdict_disagreement_even_inside_tolerance(self):
        c = cooling(True)
        c["integrity"] = dict(references=[reference(100)])
        r = self.study(c)
        self.assertEqual(r["integrity"]["failed_candidates"], ["D0002", "D0003"])
        self.assertEqual(r["integrity"]["false_rejections"], 2)
        self.assertEqual(r["integrity"]["false_acceptances"], 0)
        self.assertIn("FALSE_REJECTION", (self.out / "report.html").read_text())

    def test_false_acceptance_of_nominal_candidate(self):
        c = cooling(True)
        c["screen"]["requirements"][0]["limit"] = 60
        c["integrity"] = dict(references=[reference(100)])
        r = self.study(c)
        self.assertIsNone(r["selected"])
        self.assertEqual(r["integrity"]["false_acceptances"], 1)
        self.assertEqual(r["integrity"]["candidate"], "D0005")

    def test_conflict_even_when_every_option_rejected(self):
        c = cooling(True)
        c["screen"]["requirements"][0]["limit"] = 10
        c["integrity"] = dict(references=[reference()])
        r = self.study(c)
        self.assertEqual(r["status"], "MODEL_REVIEW_REQUIRED")
        self.assertIsNone(r["integrity"]["candidate"])
        self.assertIn("VALUE_MISMATCH", (self.out / "report.html").read_text())

    def test_honest_infeasibility_has_evidence(self):
        c = cooling()
        c["screen"]["requirements"][0]["limit"] = 10
        r = self.study(c)
        self.assertEqual(r["status"], "NO_FEASIBLE_OPTION")
        self.assertEqual(r["integrity"]["balances"], 10)
        self.assertEqual(r["integrity"]["state"], "CHECKS_PASSED")

    def test_domain_before_solver_inclusive(self):
        c = cooling()
        c["integrity"]["domains"] = [domain(min=3)]
        r = self.study(c)
        self.assertEqual(r["status"], "MODEL_REVIEW_REQUIRED")
        self.assertEqual(r["integrity"]["failed_candidates"], ["D0001"])
        self.assertEqual(r["integrity"]["unreached"], 2)
        self.assertFalse((self.out / "search/D0001/screen/hot/actuator").exists())
        self.assertTrue((self.out / "search/D0002/screen/hot/actuator").exists())

    def test_out_of_domain_challenge_cannot_pass(self):
        c = load(ROOT / "assets/cases/design-cooling.json")
        c["integrity"]["domains"] = [domain(expr="ambient", unit="degC", min=25, max=40)]
        r = self.study(c)
        self.assertEqual(r["integrity"]["failed"], ["flowRange", "hotRoom"])
        self.assertEqual(r["integrity"]["domains"], 10)

    def test_upstream_veto_records_missing_comparisons(self):
        c = cooling()
        c["loads"]["hot"]["supply"][0] = 9
        c["integrity"]["references"] = [reference()]
        r = self.study(c)
        self.assertEqual(r["integrity"]["unreached"], 10)
        self.assertEqual(r["integrity"]["state"], "PARTIAL")
        self.assertEqual(r["status"], "NO_FEASIBLE_OPTION")

    def test_self_reference_unknown_and_solver_domain_blocked(self):
        for k, expr, code in [
            ("references", "peak+0*heat", "DEPENDENT_REFERENCE"),
            ("references", "heat/conductance+ambient", "DEPENDENT_REFERENCE"),
            ("references", "missing", "UNBOUND_INPUT"),
            ("domains", "peak", "UNBOUND_INPUT"),
        ]:
            with self.subTest(expr=expr):
                c = cooling()
                c["integrity"] = {
                    k: [(domain() if k == "domains" else reference()) | dict(expr=expr)]
                }
                self.assertIn(code, {h["code"] for h in acceptance.coverage(c)["holds"]})

    def test_invalid_contracts(self):
        for key, item in [
            ("references", reference(-1)),
            ("references", reference() | dict(requirement="unknown")),
            ("domains", domain(min=6)),
            ("domains", {k: v for k, v in domain().items() if k not in ("min", "max")}),
            ("domains", domain(phase="validation")),
        ]:
            c = cooling()
            c["integrity"] = {key: [item]}
            with self.assertRaises(ValueError):
                design.validate(c)
        with self.assertRaises(ValueError):
            design.validate(bounded(0))

    def test_overlapping_rival_holds_selection(self):
        r = self.study(bounded())
        rank = r["integrity"]["ranking"]
        self.assertEqual(rank["state"], "AMBIGUOUS")
        self.assertEqual(rank["rivals"], ["D0004"])
        self.assertIsNone(r["selected"])
        rows = runcheck.rows(self.out / "candidates.csv")
        self.assertEqual(rows[2]["status"], "HELD")
        self.assertEqual(rows[3]["comparison"], "CAN_OVERTAKE")
        self.assertEqual(rows[4]["comparison"], "SEPARATED")
        self.reseal("candidates.csv", b"CAN_OVERTAKE", b"SEPARATED")

    def test_exact_touch_and_strict_separation(self):
        r = self.study(bounded(0.025))
        self.assertIsNone(r["selected"])
        self.assertEqual(
            runcheck.rows(self.out / "candidates.csv")[3]["comparison"], "POSSIBLE_TIE"
        )

    def test_maximize_and_separation(self):
        c = bounded(0.49)
        c["objectives"][0]["sense"] = "max"
        r = self.study(c)
        self.assertEqual(r["selected"], "D0005")
        self.assertEqual(r["integrity"]["ranking"]["state"], "SEPARATED")

    def test_secondary_objective_resolves_primary_boundary(self):
        c = bounded(0.025)
        c["objectives"].append(dict(id="rise", expr="peak", unit="degC", sense="max"))
        r = self.study(c)
        self.assertEqual(r["selected"], "D0003")
        self.assertEqual(r["integrity"]["ranking"]["state"], "SEPARATED")

    def test_rival_requires_downstream_evaluation(self):
        c = bounded()
        c["validation"] = dict(
            requirements=[dict(id="available", expr="conductance", op="<=", limit=3.96, unit="W/K")]
        )
        r = self.study(c)
        self.assertEqual(r["selected"], "D0003")
        opts = runcheck.rows(self.out / "candidates.csv")
        self.assertEqual(opts[3]["rejected_at"], "validation")
        self.assertFalse((self.out / "search/D0005/validation").exists())
        self.assertEqual(r["integrity"]["ranking"]["state"], "SEPARATED")

    def test_reference_uses_same_signed_allowance(self):
        c = cooling(True)
        c["integrity"] = dict(references=[reference(100)])
        c["screen"]["requirements"][0].update(
            limit=68.5, uncertainty=dict(bound=0.5, basis="Exercise allowance")
        )
        r = self.study(c)
        self.assertEqual(r["integrity"]["false_rejections"], 2)
        rows = runcheck.rows(self.out / "model-checks.csv")
        x = next(v for v in rows if v["candidate"] == "D0003" and v["load"] == "hot")
        self.assertAlmostEqual(float(x["margin"]), -0.23284947, places=6)
        self.assertAlmostEqual(float(x["reference_margin"]), 0.12006114, places=6)

    def test_validation_conflict_on_rejected_rival_holds_winner(self):
        c = bounded()
        c["validation"] = dict(
            requirements=[dict(id="available", expr="conductance", op="<=", limit=3.96, unit="W/K")]
        )
        c["constants"]["checkValue"] = [3.95, "W/K"]
        c["integrity"]["references"] = [
            dict(
                id="alternate",
                requirement="available",
                expr="checkValue",
                tolerance=0,
                basis="Deliberate conflict at the second option",
            )
        ]
        r = self.study(c)
        self.assertEqual(r["status"], "MODEL_REVIEW_REQUIRED")
        self.assertEqual(r["integrity"]["failed_candidates"], ["D0004"])
        self.assertEqual(r["integrity"]["false_rejections"], 2)
        self.assertEqual(r["integrity"]["ranking"]["excluded_after_overlap"], 1)

    def test_challenge_stays_on_first_candidate_after_rival(self):
        c = bounded()
        c["integrity"]["challenges"] = [
            dict(
                id="hotter",
                load="hot",
                requirement="hotspot",
                input="ambient",
                unit="degC",
                value=41,
                expect="reject",
                basis="The same option exceeds the limit with 1 K more ambient.",
            )
        ]
        r = self.study(c)
        self.assertEqual(r["integrity"]["failed"], ["AMBIGUOUS_RANKING"])
        self.assertEqual(r["integrity"]["candidate"], "D0003")
        self.assertTrue((self.out / "search/D0003/challenges/hotter/analyses/cooler").is_dir())
        self.assertFalse((self.out / "search/D0004/challenges").exists())

    def test_larger_is_better_can_reverse(self):
        c = bounded(0.51)
        c["objectives"][0]["sense"] = "max"
        r = self.study(c)
        self.assertEqual(r["integrity"]["ranking"]["rivals"], ["D0004"])
        rows = runcheck.rows(self.out / "candidates.csv")
        self.assertEqual((rows[4]["lower_smallest"], rows[4]["upper_smallest"]), ("4.49", "5.51"))
        self.assertEqual(rows[2]["comparison"], "SEPARATED")

    def test_disconnected_reference_via_downstream_analysis(self):
        c = cooling()
        c["screen"]["requirements"].append(
            dict(id="power", expr="loss", unit="W", op="<=", limit=200)
        )
        c["integrity"] = dict(
            references=[
                dict(
                    id="indirect",
                    requirement="power",
                    expr="heat",
                    tolerance=1,
                    basis="Cannot rely on copied input",
                )
            ]
        )
        self.assertIn("DEPENDENT_REFERENCE", {h["code"] for h in acceptance.coverage(c)["holds"]})

    def test_domain_veto_guards_reference_calculations(self):
        c = cooling()
        c["parameters"]["conductance"].insert(1, 0)
        c["constants"].update(capacity=[5, "J"], checkEnergy=[6, "J"])
        c["integrity"]["domains"] = [domain()]
        c["integrity"]["balances"][0].update(
            left="bore*capacity/conductance",
            right="bore*checkEnergy/conductance",
            unit="mm*J*K/W",
            tolerance=10000,
        )
        r = self.study(c)
        self.assertEqual(r["integrity"]["unreached"], 2)
        self.assertEqual(r["integrity"]["failed"], ["flowRange"])
