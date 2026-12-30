"""Smoke tests, independent evidence checks and recovery cases."""

import json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import caseio, design, design_audit, identity, project, runcheck


class Operations(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()
        self.src = self.root / "specification.json"
        self.out = self.root / "result"
        self.c = caseio.load(ROOT / "assets/cases/design-thermal.json")
        self.c["parameters"]["conductance"] = ["W/K", 1, 2, 3]
        caseio.dump(self.src, self.c)

    def cli(self, *args, code=0):
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "machine.py"), *map(str, args)],
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=180,
        )
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def freeze(self):
        info = {k: self.c[k] for k in design.IDENTITY.split()}
        self.locked = self.root / "locked.json"
        self.contract = identity.freeze(self.src, dict(info, solver="design.py"), self.locked)
        caseio.dump(self.root / "contract.json", self.contract)

    def test_bound_run(self):
        self.freeze()
        r = self.cli("run", self.locked, self.out, "--contract", "contract.json")
        self.assertTrue(r["contract_checked"])
        v = self.cli(
            "verify",
            self.locked,
            self.out,
            "--contract",
            "contract.json",
            "--sha256",
            r["manifest_sha256"],
        )
        self.assertTrue(v["receipt_checked"])
        self.assertEqual(v["selected"], "D0002")
        self.cli("verify", self.locked, self.out, "--sha256", "a" * 64, code=5)
        self.cli("run", self.src, self.out, code=2)
        self.assertEqual(caseio.sha(self.out / "manifest.json"), r["manifest_sha256"])

    def test_source_rejected_before_execution(self):
        self.freeze()
        self.locked.write_bytes(self.locked.read_bytes() + b" ")
        r = self.cli("run", self.locked, self.out, "--contract", "contract.json", code=5)
        self.assertEqual(r["status"], "CONTRACT_REJECTED")
        self.assertFalse(self.out.exists())

    def test_engineering_rejection(self):
        self.c["screen"]["requirements"][0]["limit"] = 22
        caseio.dump(self.src, self.c)
        self.assertIsNone(self.cli("run", self.src, self.out, code=3)["selected"])
        self.assertFalse(runcheck.verify(self.src, self.out)["checked"])

    def test_interrupted_or_invalid_case(self):
        for i, bad in enumerate(['{"a":1,"a":2}', '{"a":1e9999}', "[]", '{"partial"']):
            self.src.write_text(bad)
            folder = self.root / str(i)
            with self.assertRaises(ValueError):
                caseio.execute(design.solve, self.src, folder)
            self.assertTrue((folder / "FAILED.json").exists())
            self.assertFalse((folder / "manifest.json").exists())
        self.cli("run", self.src, self.out, code=4)

    def test_changed_inputs(self):
        basis = self.root / "conditions.txt"
        basis.write_text("regulated temperature input")
        caseio.dump(self.src, dict(self.c, basis_files=[basis.name]))
        caseio.execute(design.solve, self.src, self.out)
        for extra in ("FAILED.json", "other.csv"):
            p = self.out / extra
            p.write_text("{}")
            with self.assertRaises(ValueError):
                runcheck.verify(self.src, self.out)
            p.unlink()
        basis.write_text("changed")
        with self.assertRaisesRegex(ValueError, "dependencies"):
            runcheck.verify(self.src, self.out)

    def test_false_aggregate(self):
        caseio.execute(design.solve, self.src, self.out)
        result = caseio.load(self.out / "result.json")
        result["selected"]["metrics"]["hotspot"] -= 15
        caseio.dump(self.out / "result.json", result)
        m = caseio.load(self.out / "manifest.json")
        m["files_sha256"]["result.json"] = caseio.sha(self.out / "result.json")
        caseio.dump(self.out / "manifest.json", m)
        with self.assertRaisesRegex(ValueError, "load cases"):
            runcheck.verify(self.src, self.out)

    def test_implementation_drift(self):
        caseio.execute(design.solve, self.src, self.out)
        m = caseio.load(self.out / "manifest.json")
        del m["scripts_sha256"]["design.py"]
        caseio.dump(self.out / "manifest.json", m)
        with self.assertRaisesRegex(ValueError, "implementation"):
            runcheck.verify(self.src, self.out)
        inventory = ROOT / "tools/skill-files.txt"
        expected = [
            k
            for k in inventory.read_text().splitlines()
            if k.startswith("assets/cases/design-")
            and k.endswith(".json")
            and k != "assets/cases/design-sources.json"
        ]
        self.assertIn("assets/cases/design-robust.json", expected)
        self.assertEqual(
            [Path(row["file"]).as_posix() for row in self.cli("examples")["examples"]], expected
        )

    def test_single_writer_and_stale_record(self):
        self.freeze()
        spec = dict(
            machine=self.c["machine"], revision=self.c["revision"], basis="test only", checks=[]
        )
        for _, names in project.STAGES:
            for k in names.split():
                item = dict(id=k, topic=k, criterion="Check " + k, basis="test exercise")
                if k == "process":
                    item.update(
                        metric="selected.metrics.hotspot",
                        unit="degC",
                        op="<=",
                        limit=76,
                        evidence=self.contract,
                    )
                if k in ("dfx_review", "bom"):
                    item.update(
                        metric="issue_count" if k == "bom" else "unresolved_count",
                        unit="count",
                        op="==",
                        limit=0,
                    )
                spec["checks"].append(item)
        root = self.root / "review"
        project.start(root, spec)
        with project.writer(root):
            with self.assertRaisesRegex(RuntimeError, "busy"):
                with project.writer(root):
                    self.fail("concurrent write")
        shutil.copyfile(self.locked, root / "locked.json")
        (root / "scope.txt").write_text("Numerical exercise")
        caseio.execute(design.solve, root / "locked.json", root / "thermal")
        entries = {
            k: dict(decision="PASS", note="fixture", files=["scope.txt"])
            for k in ("requirements", "kinematics")
        }
        entries["process"] = dict(run="thermal")
        state = caseio.load(root / project.STATE)
        project.submit(root, state, spec, 1, entries)
        self.assertEqual(project.refresh(root, state), 2)
        del state["history"][0]["checked_load_bounds"]
        self.assertEqual(project.refresh(root, state), 1)
        state["history"][0]["checked_load_bounds"] = True
        (root / "thermal" / "extra.txt").write_text("{}")
        self.assertEqual(project.refresh(root, state), 1)
        self.assertEqual(state["summary"][0]["status"], "STALE")
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS / "project.py"), "check", str(root)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 3, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)[1]["status"], "BLOCKED")

    def test_all_load_bound_direction(self):
        self.c["screen"]["requirements"].append(
            dict(id="lowest", expr="peak", op=">=", unit="degC", limit=0)
        )
        caseio.dump(self.src, self.c)
        self.freeze()
        (self.root / "state").mkdir()
        caseio.dump(self.root / project.REQ, {k: self.c[k] for k in ("machine", "revision")})
        caseio.execute(design.solve, self.locked, self.out)
        self.assertIn("objective smallest (W/K, min)", (self.out / "report.html").read_text())

        def read_bound(name, op):
            row = dict(
                metric="selected.metrics." + name,
                unit="degC",
                topic="thermal",
                evidence=self.contract,
                op=op,
            )
            return project.case_value(
                self.root, row, dict(run="result"), lambda p: project.source(self.root, p)
            )

        self.assertLess(read_bound("lowest", ">="), 65)
        self.assertGreater(read_bound("hotspot", "<="), 65)
        for name, op in [("lowest", "<="), ("hotspot", ">="), ("hotspot", "==")]:
            with self.assertRaisesRegex(ValueError, "comparator"):
                read_bound(name, op)

    def test_nested_audit_and_input_boundary(self):
        data = self.root / "inputs"
        data.mkdir()
        basis = data / "loads.md"
        basis.write_text("Controlled exercise")
        stage = self.root / project.STAGES[0][0]
        for rev in ("01", "02"):
            src = data / (rev + ".json")
            self.c["revision"] = rev
            caseio.dump(src, dict(self.c, basis_files=[basis.name]))
            caseio.execute(design.solve, src, stage / rev)
        info = {k: self.c[k] for k in design.IDENTITY.split()}
        caseio.dump(
            self.src,
            dict(
                info, current=stage.name + "/02", prior=stage.name + "/01", reason="revision review"
            ),
        )
        caseio.execute(design_audit.solve, self.src, self.out)
        self.assertEqual(caseio.load(self.out / "result.json")["status"], "REVIEW_REQUIRED")
        with self.assertRaisesRegex(ValueError, "external source"):
            design_audit.read(stage / "01", stage)
        basis.write_text("Changed exercise")
        with self.assertRaisesRegex(ValueError, "modified"):
            caseio.execute(design_audit.solve, self.src, self.root / "other")
