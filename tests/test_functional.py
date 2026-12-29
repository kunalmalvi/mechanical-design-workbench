"""Independent equilibrium, option selection, manufacturing and service regressions."""

import importlib.util
import math
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import load, dump, sha
import loadpath, transmission, workbench, runcheck, design
from engineering_math import bind, qty
from selected_checks import service_evidence

CASES = ROOT / "assets/cases"


def stage():
    case = load(CASES / "design-drive.json")
    env = next(
        e
        for e, p in design.combinations(case, CASES)
        if p == dict(width=12, setA="Set20", fix="Mount600")
    )
    for k, v in case["loads"]["heavy"].items():
        bind(env, k, qty(*v))
    return design.analysis_inputs(case["screen"]["analyses"][0], env, None)


def study(t, example):
    tmp = tempfile.TemporaryDirectory()
    t.addCleanup(tmp.cleanup)
    root = Path(tmp.name).resolve()
    p = workbench.seed(root, example, example)
    a = workbench.solve(root, example, p["input_sha256"])
    v = workbench.inspect(root, example, a["run_id"], a["record_sha256"])
    t.assertTrue(v["pinned"])
    t.assertFalse(v["review"]["holds"])
    return v, root / "runs" / example / a["run_id"] / "study"


def reseal(folder, path):
    m = load(folder / "manifest.json")
    m["files_sha256"][path.relative_to(folder).as_posix()] = sha(path)
    dump(folder / "manifest.json", m)


class Mechanics(unittest.TestCase):
    def test_tree_and_base_equilibrium(self):
        c = load(CASES / "loadpath.json")
        r = loadpath.trace(c, None)
        self.assertEqual(r["root_reaction_N"], [0, -100, 250])
        self.assertEqual(r["root_reaction_Nmm"], [8000, -26000, -13000])
        self.assertEqual(r["interfaces"][0]["my_Nmm"], 4000)
        self.assertAlmostEqual(r["sites"][0]["normal_N"], -250 / 4 + 8000 / 80 + 26000 / 120)
        self.assertEqual(r["verification_failures"], 0)
        c["nodes"][0]["bolts"]["compression_limit_N"] = 100
        self.assertGreater(loadpath.trace(c, None)["verification_failures"], 0)

    def test_skew_pattern_and_shift_of_origin(self):
        c = load(CASES / "loadpath.json")
        c["nodes"][0]["bolts"]["xy_mm"] = [[-10, -4], [20, 6], [11, 15], [30, 8]]
        first = loadpath.trace(c, None)
        for item in c["nodes"] + c["loads"]:
            item["at_mm"] = [v + 1000 for v in item["at_mm"]]
        second = loadpath.trace(c, None)
        self.assertEqual(first, second)
        s = first["sites"]
        self.assertAlmostEqual(sum(b["normal_N"] for b in s), -250)
        self.assertAlmostEqual(sum(b["normal_N"] * b["y_mm"] for b in s), -8000)
        self.assertAlmostEqual(sum(b["x_mm"] * b["fy_N"] - b["y_mm"] * b["fx_N"] for b in s), 13000)

    def test_bad_trees_and_unsupported_moment(self):
        for mode in ("cycle", "missing", "singular", "duplicate", "multiple"):
            c = load(CASES / "loadpath.json")
            if mode == "cycle":
                c["nodes"][1]["parent"] = "Arm"
            if mode == "missing":
                c["loads"][0]["node"] = "missing"
            if mode == "singular":
                c["nodes"][0]["bolts"]["xy_mm"] = [[1, 0], [-1, 0]]
            if mode == "duplicate":
                c["nodes"][0]["bolts"]["xy_mm"] = [[0, 0], [0, 0]]
            if mode == "multiple":
                c["nodes"][1]["parent"] = None
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                loadpath.trace(c, None)

    def test_stage_from_pitch_and_beam_formulas(self):
        c = stage()
        r = transmission.solve(c, None, None)
        self.assertEqual(r["verification_failures"], 0)
        self.assertEqual(r["tangential_N"], 900)
        self.assertAlmostEqual(r["output_Nm"], 51.3)
        self.assertAlmostEqual(r["output_rpm"], 250)
        self.assertAlmostEqual(r["output_W"], 51.3 * 250 * math.pi / 30)
        self.assertAlmostEqual(r["input_W"], r["loss_W"] + r["output_W"])
        self.assertAlmostEqual(r["mounts"]["root_reaction_Nmm"][2], -72000)
        self.assertAlmostEqual(
            r["mounts"]["peak_bolt_ratio"], 72000 / (4 * math.hypot(50, 25) * 600)
        )
        self.assertAlmostEqual(r["pinion"]["tooth_MPa"], 117.1875)
        self.assertAlmostEqual(r["contact_ratio"], 1.6708, places=3)
        load = 900 / math.cos(math.pi / 9)
        self.assertAlmostEqual(
            r["max_deflection_mm"], load * 120**3 / (48 * 210000 * math.pi * 10**4 / 4)
        )
        self.assertAlmostEqual(r["min_life_h"], (6200 * 2 / load) ** 3 * 1e6 / 45000)
        self.assertAlmostEqual(r["max_twist_rad"], 54000 * 70 / (80000 * math.pi * 10**4 / 2))

    def test_reversal_asymmetric_supports_and_rollers(self):
        c = stage()
        c.update(input_Nm=-18, mesh_z_mm=30)
        c["pinion"]["bearings"][0]["kind"] = "roller"
        r = transmission.solve(c, None, None)
        a, b = r["pinion"]["bearings"]
        self.assertAlmostEqual(a["radial_N"], 3 * b["radial_N"])
        self.assertAlmostEqual(a["force_N"][1], 675)
        self.assertLess(a["force_N"][0], 0)
        self.assertAlmostEqual(a["life_h"], (6200 / a["radial_N"]) ** (10 / 3) * 1e6 / 45000)
        self.assertAlmostEqual(r["mounts"]["root_reaction_Nmm"][2], 72000)

    def test_drive_rejections_and_input_guards(self):
        c = stage()
        c["pinion"]["teeth"] = 14
        c["wheel"]["bearings"][1]["limiting_rpm"] = 150
        c["pinion"]["bearings"][0]["static_N"] = 10
        r = transmission.solve(c, None, None)
        for term in ("undercut", "speed_ratio", "static_ratio"):
            self.assertIn(term, " ".join(r["failed"]))
        for k, v in [
            ("input_Nm", 0),
            ("efficiency", 1.1),
            ("mesh_z_mm", 119),
            ("input_rpm", False),
        ]:
            with self.subTest(k=k), self.assertRaises(ValueError):
                transmission.solve(stage() | {k: v}, None, None)
        c = stage()
        c["pinion"]["bearings"][0]["bore_mm"] = 10
        with self.assertRaisesRegex(ValueError, "nominal size"):
            transmission.solve(c, None, None)
        c = stage()
        c["wheel"]["teeth"] = 20.5
        with self.assertRaisesRegex(ValueError, "integer"):
            transmission.solve(c, None, None)

    def test_design_and_misreported_force(self):
        v, folder = study(self, "drive")
        self.assertEqual(v["selected"], "D0010")
        options = runcheck.rows(folder / "candidates.csv")
        self.assertEqual(len(options), 18)
        self.assertEqual(options[0]["status"], "REJECTED")
        self.assertAlmostEqual(
            float(options[0]["worst_mount"]), 72000 / (4 * math.hypot(50, 25) * 280)
        )
        path = folder / "search/D0010/screen/heavy/stage/output.json"
        a = load(path)
        a["wheel"]["bearings"][0]["radial_N"] += 1
        dump(path, a)
        reseal(folder, path)
        with self.assertRaisesRegex(ValueError, "replay mismatch"):
            runcheck.verify(folder.parent / "inputs/case.json", folder)

    def test_vectors_and_support_brief(self):
        text = "Bracket at [10, 25, 80] mm, force [150,-250,−400] N, free torque [0,0,3000] N mm. Support x = ±50, y = ±30 mm."
        b = workbench.brief(text)
        self.assertIn("loadpath", str(b["disciplines"]))
        self.assertFalse(b["approved"])
        values = b["quantities"]
        self.assertEqual(
            [r["value_text"] for r in values],
            ["10", "25", "80", "150", "-250", "−400", "0", "0", "3000", "50", "30"],
        )
        self.assertEqual(
            [r["unit"] for r in values], ["mm"] * 3 + ["N"] * 3 + ["N mm"] * 3 + ["mm"] * 2
        )
        for r in values:
            self.assertEqual(text[slice(*r["span"])], r["source"])
        self.assertFalse(workbench.brief("Use [1,2,3] for the direction")["quantities"])

    def test_route_and_units(self):
        plan = workbench.brief("Remove the bearing and check mounting bolts under torque")
        solvers = str(plan)
        for s in ("service", "loadpath", "transmission"):
            self.assertIn(s, solvers)
        case = load(CASES / "design-drive.json")
        a = case["screen"]["analyses"][0]
        a["case"]["input_Nm"] = {"calc": "width", "unit": "mm"}
        with self.assertRaisesRegex(ValueError, "wrong input unit"):
            design.analysis_inputs(a, {}, None)
        case["screen"]["analyses"][0]["solver"] = "service"
        with self.assertRaisesRegex(ValueError, "geometry analysis"):
            design.validate(case)


@unittest.skipUnless(importlib.util.find_spec("cadquery"), "CAD profile")
class Access(unittest.TestCase):
    def setUp(self):
        import cadquery as cq

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for k, x in (("a", 0), ("b", 5), ("c", 14)):
            cq.Solid.makeBox(1, 1, 1, (x, 0, 0)).exportStep(str(self.root / (k + ".step")))
        self.spec = dict(
            bodies=[dict(id=k, step=k + ".step") for k in ("a", "b", "c")],
            clearance_mm=0.2,
            steps=[dict(kind="remove", id="out", body="a", path_mm=[[0, 0, 0], [20, 0, 0]])],
        )

    def run_route(self):
        import service

        return service.solve(self.spec, self.root, self.root)

    def test_between_samples_and_budget(self):
        r = self.run_route()
        self.assertIn("VIOLATION", " ".join(r["failed"]))
        self.assertFalse(r["reverse_installation"])
        self.spec["max_evaluations"] = 3
        self.assertIn("UNRESOLVED", " ".join(self.run_route()["failed"]))

    def test_order_and_waypoints(self):
        self.spec["steps"].insert(
            0, dict(kind="remove", id="up", body="b", path_mm=[[0, 0, 0], [0, 2, 0]])
        )
        self.spec["steps"][1]["path_mm"] = [[0, 0, 0], [4, 0, 0], [7, 0, 0], [7, 3, 0]]
        r = self.run_route()
        self.assertEqual(r["status"], "BOUNDED_CLEAR")
        self.assertEqual([item["body"] for item in r["reverse_installation"]], ["a", "b"])
        self.assertEqual(r["reverse_installation"][0]["offsets_mm"][0], [7, 3, 0])
        service_evidence(self.spec, r, self.root, self.root)
        self.spec["steps"].reverse()
        self.assertGreater(self.run_route()["verification_failures"], 0)

    def test_short_exit_and_repeated_removal(self):
        self.spec["steps"][0]["path_mm"][-1] = [2, 0, 0]
        self.assertIn("endpoint", self.run_route()["failed"][0])
        self.spec["steps"].append(self.spec["steps"][0] | dict(id="again"))
        with self.assertRaisesRegex(ValueError, "already|previously"):
            self.run_route()

    def test_process_and_tool_redesign(self):
        v, folder = study(self, "access")
        self.assertEqual(v["selected"], "D0007")
        opts = runcheck.rows(folder / "candidates.csv")
        self.assertIn("bending", opts[0]["reasons"])
        self.assertIn("diameter_mm", opts[4]["reasons"])
        self.assertIn("gauge vs Deck", opts[5]["reasons"])
        validation = folder / "search/D0007/validation/working"
        self.assertTrue((validation / "process/detail.pdf").is_file())
        p = validation / "withdraw/distances.csv"
        text = p.read_text(encoding="utf-8-sig").splitlines()
        p.write_text("\n".join(text[:-1]) + "\n", encoding="utf-8-sig")
        reseal(folder, p)
        with self.assertRaisesRegex(ValueError, "missing service measurements"):
            runcheck.verify(folder.parent / "inputs/case.json", folder)
