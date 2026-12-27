"""Offline numerical and file contract tests for the machine design skill."""
import ast
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


def examples(reference):
    source = (ROOT / "references" / reference).read_text(encoding="utf-8")
    return [json.loads(case) for case in re.findall(r"```json\n(.*?)\n```", source, re.S)]


class EngineeringTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def run_case(self, tool, case, *, reject=False):
        src = self.work / f"{tool}.json"
        src.write_text(json.dumps(case), encoding="utf-8")
        out = self.work / tool
        proc = subprocess.run([sys.executable, str(SCRIPTS / f"{tool}.py"), str(src), str(out)],
                              capture_output=True, text=True, timeout=120)
        if reject:
            self.assertNotEqual(proc.returncode, 0)
            self.assertTrue((out / "FAILED.json").is_file(), proc.stderr)
            self.assertFalse((out / "manifest.json").exists())
            return
        self.assertEqual(proc.returncode, 0, proc.stderr)
        manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["solver"], f"{tool}.py")
        self.assertTrue({"case.json", "result.json"} <= manifest["files_sha256"].keys())
        for name, checksum in manifest["files_sha256"].items():
            self.assertEqual(hashlib.sha256((out / name).read_bytes()).hexdigest(), checksum)
        return json.loads((out / "result.json").read_text(encoding="utf-8"))

    def test_source_and_references(self):
        for path in SCRIPTS.glob("*.py"):
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for path in [ROOT / "SKILL.md", ROOT / "README.md", *(ROOT / "references").glob("*.md")]:
            for link in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
                if not link.startswith(("https:", "http:", "#")):
                    self.assertTrue((path.parent / link.split("#")[0]).is_file(), link)

    def test_signed_clearance(self):
        case = examples("design.md")[0]
        r = self.run_case("stack", case)
        self.assertTrue(r["inside_limits"])
        self.assertEqual(r["worst_case_mm"], [0.05, 0.11])
        self.assertEqual(r["nominal_mm"], 0.08)

    def test_cost_and_assembly(self):
        r = self.run_case("dfma", examples("dfx-tools.md")[0])
        self.assertAlmostEqual(r["volumes"][0]["unit_cost"], 8800 / 90)
        self.assertEqual(r["precedence_lower_bound_s"], 150)
        self.assertEqual(r["fastener_count"], 4)

    def test_incomplete_bom_has_no_total(self):
        case = examples("dfx-tools.md")[0]
        case["parts"][0]["unit_cost"] = None
        r = self.run_case("dfma", case)
        self.assertEqual(r["missing_price_count"], 1)
        self.assertIsNone(r["volumes"][0]["unit_cost"])

    def test_cyclic_routing_rejected(self):
        case = examples("dfx-tools.md")[0]
        case["operations"][0]["after"] = ["Fit"]
        self.run_case("dfma", case, reject=True)

    def test_reliability_prediction_and_evidence(self):
        r = self.run_case("reliability", examples("dfx-tools.md")[1])
        survival = math.exp(-0.1)
        expected = survival * (1 - (1 - survival) ** 2)
        self.assertAlmostEqual(r["predicted_survival"], expected)
        self.assertAlmostEqual(r["demonstrated_lower_bound"], 0.05 ** (1 / 29))
        self.assertEqual(r["zero_failure_trials_required"], 29)

    def test_service_and_small_usability_sample(self):
        r = self.run_case("human", examples("dfx-tools.md")[2])
        self.assertEqual(r["service"]["annual_crew_h"], 8)
        self.assertEqual(r["service"]["annual_outage_h"], 6)
        self.assertEqual(r["usability"]["tasks"][0]["status"], "INSUFFICIENT")

    def test_missing_domains_remain_open(self):
        case = examples("dfx-tools.md")[3]
        case["scope"] = "all"
        r = self.run_case("dfx", case)
        self.assertEqual(r["unresolved_count"], 8)
        self.assertIn("safety", r["missing_domains"])
        self.assertIn("security", r["missing_domains"])

    def test_io_and_scaling(self):
        r = self.run_case("plc_io", examples("plc.md")[0])
        self.assertEqual(r["issue_count"], 0)
        self.assertEqual(r["out_of_span_count"], 1)

    def test_plc_exchange_without_compiler(self):
        case = examples("plc.md")[1]
        case["compile"] = "off"
        r = self.run_case("plc", case)
        self.assertFalse(r["compiled"])
        self.assertEqual(r["executed_scans"], 0)
        self.assertGreater(r["planned_scans"], 100)
        parsed = self.run_case("plc_xml", {"file": "plc/sequence.xml"})
        self.assertEqual(parsed["languages"], {"ST": 1})
        self.assertEqual(parsed["symbol_count"], 18)

    def test_trace_disagreement(self):
        (self.work / "spec.csv").write_text("scenario,scan,Run\nStop,0,0\n")
        (self.work / "trace.csv").write_text("scenario,scan,Drive\nStop,0,TRUE\n")
        case = {"expected": "spec.csv", "observed": "trace.csv", "columns": {"Run": "Drive"}}
        r = self.run_case("plc_trace", case)
        self.assertEqual(r["status"], "TRACE_MISMATCH")
        self.assertEqual(r["mismatch_count"], 1)


if __name__ == "__main__":
    unittest.main()
