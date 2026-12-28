"""Project-local discovery, fresh installs and verified machine-readable handoffs."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "scripts"))
import caseio, design, install_skill, runcheck


class AgentWorkflow(unittest.TestCase):
    def setUp(self):
        space = tempfile.TemporaryDirectory()
        self.addCleanup(space.cleanup)
        self.project = Path(space.name).resolve() / "engineering project"
        self.project.mkdir()
        self.example = ROOT / "assets/cases/design-thermal.json"

    def run_command(self, script, *args, code=0):
        p = subprocess.run(
            [sys.executable, str(script), *map(str, args)],
            cwd=self.project,
            capture_output=True,
            text=True,
            timeout=180,
        )
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        return json.loads(p.stdout)

    def test_harness_paths(self):
        for harness, folder in (
            ("codex", ".agents"),
            ("claude", ".claude"),
            ("copilot", ".github"),
            ("cursor", ".cursor"),
        ):
            with self.subTest(harness=harness):
                r = install_skill.install(self.project, harness)
                path = Path(r["path"])
                self.assertEqual(
                    path,
                    self.project / folder / "skills" / "mechanical-design-workbench",
                )
                self.assertIn(
                    "name: mechanical-design-workbench", (path / "SKILL.md").read_text()
                )
                for n in [
                    "LICENSE",
                    "agents/openai.yaml",
                    "references/operations.md",
                    "assets/runtime.json",
                    "requirements.lock",
                    "engineering.lock",
                ]:
                    self.assertEqual((ROOT / n).read_bytes(), (path / n).read_bytes())
                self.assertEqual(
                    install_skill.install(self.project, harness, True)["status"],
                    "VERIFIED",
                )
        self.assertEqual(
            install_skill.install(self.project, "agents")["status"], "UNCHANGED"
        )

    def test_no_clobber_or_linked_target(self):
        path = Path(install_skill.install(self.project, "codex")["path"])
        (path / "SKILL.md").write_text("local customization")
        with self.assertRaisesRegex(ValueError, "Modified"):
            install_skill.install(self.project, "codex")
        self.assertEqual((path / "SKILL.md").read_text(), "local customization")
        if sys.platform != "win32":
            (self.project / ".github").symlink_to(
                self.project / ".agents", target_is_directory=True
            )
            with self.assertRaisesRegex(ValueError, "linked"):
                install_skill.install(self.project, "copilot")

    def test_check_only_and_untracked_files(self):
        with self.assertRaisesRegex(ValueError, "No skill"):
            install_skill.install(self.project, "codex", True)
        self.assertFalse((self.project / ".agents").exists())
        source = self.project / "source"
        for name in install_skill.inventory(ROOT) + ["tools/skill-files.txt"]:
            (source / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, source / name)
        (source / "scripts/private.txt").write_text("working note")
        p = Path(install_skill.install(self.project, "claude", source=source)["path"])
        self.assertFalse((p / "scripts/private.txt").exists())
        (p / "scripts/ad_hoc.py").write_text("pass")
        with self.assertRaisesRegex(ValueError, "Unexpected"):
            install_skill.install(self.project, "claude", True)

    def test_relocated_skill_and_receipt(self):
        tool = ROOT / "tools/install_skill.py"
        r = self.run_command(tool, "--project", ".", "--harness", "codex")
        s = Path(r["path"])
        cli = s / "scripts/machine.py"
        receipt = self.run_command(
            cli, "run", s / "assets/cases/design-thermal.json", "run one", "--details"
        )
        check = self.run_command(
            cli,
            "verify",
            s / "assets/cases/design-thermal.json",
            "run one",
            "--details",
            "--sha256",
            receipt["manifest_sha256"],
        )
        self.assertTrue(check["receipt_checked"])
        self.assertEqual(check["details"], receipt["details"])
        self.assertEqual(check["selected"], "D0003")
        detail = check["details"]
        self.assertEqual(detail["parameters"]["conductance"], dict(value=2, unit="W/K"))
        self.assertEqual((detail["rejected"], detail["screened_only"]), (2, 2))
        self.assertEqual(detail["governing"][0]["loads"], ["hot"])
        self.assertAlmostEqual(detail["governing"][0]["margin"], 0.90865518, places=6)
        for name in detail["evidence"].values():
            self.assertTrue((self.project / "run one" / name).exists())

    def fixture(self, loads):
        case = caseio.load(self.example)
        case.update(
            parameters={"diameter": ["mm", 8, 10, 12]},
            constants={},
            loads={k: {"offset": [v, "mm"]} for k, v in loads.items()},
            screen={
                "requirements": [
                    dict(id="low", expr="diameter+offset", unit="mm", op=">=", limit=8),
                    dict(
                        id="high", expr="diameter+offset", unit="mm", op="<=", limit=11
                    ),
                ]
            },
            objectives=[dict(id="smallest", expr="diameter", unit="mm", sense="min")],
        )
        src = self.project / "case.json"
        caseio.dump(src, case)
        folder = self.project / "run"
        caseio.execute(design.solve, src, folder)
        return src, folder

    def test_lower_upper_and_tied_loads(self):
        src, folder = self.fixture(dict(cold=-1, alsoCold=-1, hot=1))
        summary = runcheck.verify(src, folder, details=True)["details"]
        low, high = summary["governing"]
        self.assertEqual(low["loads"], ["cold", "alsoCold"])
        self.assertEqual(high["loads"], ["hot"])
        self.assertEqual(
            (low["actual"], low["margin"], high["actual"], high["margin"]),
            (9, 1, 11, 0),
        )
        self.assertNotIn("details", runcheck.verify(src, folder))

    def test_infeasible_summary(self):
        src, folder = self.fixture(dict(cold=-3, hot=3))
        response = self.run_command(
            ROOT / "scripts/machine.py", "verify", src, folder, "--details", code=3
        )
        self.assertIsNone(response["selected"])
        details = response["details"]
        self.assertEqual(details["governing"], [])
        self.assertEqual(details["parameters"], {})
        self.assertEqual(details["rejected"], 3)
        self.assertEqual(len(details["rejection_examples"]), 3)
        self.assertNotIn("requirements", details["evidence"])

    def test_no_details_for_altered_output(self):
        src, folder = self.fixture(dict(cold=-1, hot=1))
        (folder / "requirements.csv").write_text("changed")
        response = self.run_command(
            ROOT / "scripts/machine.py", "verify", src, folder, "--details", code=5
        )
        self.assertNotIn("details", response)
        self.assertEqual(response["status"], "VERIFICATION_FAILED")

    def test_missing_source_is_never_published(self):
        bad = self.project / "source"
        (bad / "tools").mkdir(parents=True)
        shutil.copyfile(ROOT / "tools/skill-files.txt", bad / "tools/skill-files.txt")
        with self.assertRaisesRegex(ValueError, "Missing"):
            install_skill.install(self.project, "codex", source=bad)
        self.assertFalse((self.project / ".agents").exists())
