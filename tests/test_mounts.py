"""Mounting interface synthesis, load binding and dual representation replay."""

import importlib.util
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import execute, load, sha
from copy import deepcopy
import design, runcheck, mounts
from engineering_math import resolve

SRC = ROOT / "assets/cases/design-mount.json"


class MountContract(unittest.TestCase):
    def test_cannot_omit_load_transfer(self):
        c = load(SRC)
        del c["validation"]
        with self.assertRaisesRegex(ValueError, "loadpath"):
            design.validate(c)

    def test_no_override_or_detached_interface(self):
        for change in ({"at_mm": [0, 0, 0]}, {"bolts": {}}, {"mount": "Ghost"}):
            c = load(SRC)
            c["validation"]["analyses"][0]["case"]["nodes"][0].update(change)
            with self.assertRaises(ValueError):
                design.validate(c)

    def model(self):
        c = load(SRC)
        env, _ = list(design.combinations(c, SRC.parent))[-1]
        return resolve(c["assembly"], env)

    def test_world_coordinates_and_local_cuts(self):
        m = self.model()
        for o in m["occurrences"]:
            x, y, z = o.get("at_mm", [0] * 3)
            o["at_mm"] = [x + 11, y - 3, z + 29]
        m["mounts"][0]["xy_mm"] = [[11, -3], [31, -5], [4, 14]]
        before = deepcopy(m)
        expanded, plans = mounts.expand(m)
        self.assertEqual(m, before)
        self.assertEqual(expanded["definitions"][0]["features"][1]["at_mm"], [45, 32, -1])
        self.assertEqual(expanded["definitions"][1]["features"][1]["at_mm"], [0, 0, -11])
        self.assertEqual(expanded["occurrences"][3]["at_mm"], [11, -3, 35])
        params = mounts.bind(
            {"nodes": [dict(id="N", parent=None, mount="Clamp")]}, {"mounts": plans}
        )
        n = params["nodes"][0]
        self.assertEqual(n["at_mm"], [0, 0, 29])
        self.assertEqual(n["bolts"]["xy_mm"], m["mounts"][0]["xy_mm"])
        self.assertEqual(n["bolts"]["occurrences"], ["ClampBolt1", "ClampBolt2", "ClampBolt3"])

    def test_reject_incomplete_or_ambiguous_stock(self):
        for problem in ("gap", "rotation", "duplicate", "outside", "shared", "mass", "overlap"):
            m = self.model()
            upper = m["occurrences"][0]
            xy = m["mounts"][0]["xy_mm"]
            if problem == "gap":
                upper["at_mm"][2] += 0.001
            if problem == "rotation":
                upper["rotate_deg"] = [0, 0, 90]
            if problem == "duplicate":
                xy.append(xy[0])
            if problem == "outside":
                xy[0][0] = -43
            if problem == "shared":
                m["occurrences"].append(dict(upper, id="Twin"))
            if problem == "mass":
                m["definitions"][0]["unit_kg"] = 4
            if problem == "overlap":
                xy.append([27, 15])
            with self.subTest(problem=problem), self.assertRaises(ValueError):
                mounts.expand(m)

    def test_reject_inactive_or_forged_node(self):
        for issue in ("unused", "duplicate", "forged"):
            c = load(SRC)
            path = c["validation"]["analyses"][0]["case"]
            n = dict(id="Extra", parent="Foundation", at_mm=[0, 0, 0])
            if issue == "unused":
                n.update(parent=None)
                path["nodes"][0]["parent"] = "Extra"
                path["loads"][0]["node"] = "Extra"
            if issue == "duplicate":
                n = dict(id="Extra", parent="Foundation", mount="Clamp")
            if issue == "forged":
                n["bolts"] = {"occurrences": ["ClampBolt1"]}
            path["nodes"].append(n)
            with self.subTest(issue=issue), self.assertRaises(ValueError):
                design.validate(c)

    def test_bounded_margins_and_projection(self):
        m = self.model()
        j = m["mounts"][0]
        j["limits"].update(
            min_edge_mm=13,
            min_web_mm=22,
            min_seat_mm=2,
            min_projection_mm=3,
            max_projection_mm=4,
            drill_depth_mm=9,
            nut_tool_mm=14,
        )
        j["limits"]["stack_pm_mm"] = 0.5
        expanded, plans = mounts.expand(m)
        ids = [o["id"] for o in expanded["occurrences"]]
        facts = [
            dict(bolt=p["bolt"], side=p["side"], gaps_mm={k: 1.0 for k in targets})
            for p, targets in mounts.corridors(plans, ids)
        ]
        checks, access = mounts.assess(plans, ids, dict(assembly=facts, parts=facts))
        self.assertTrue(all(x["passed"] for x in access))
        row = checks[0]
        self.assertEqual(row["projection_mm"], 3.5)
        self.assertEqual(row["projection_min_margin_mm"], 0)
        self.assertEqual(row["projection_max_margin_mm"], 0)
        self.assertAlmostEqual(row["edge_margin_mm"], 17 - 0.1 - 4.425 - 13)
        self.assertAlmostEqual(row["web_margin_mm"], 30 - 2 * (4.425 + 0.1) - 22)
        self.assertAlmostEqual(row["seat_margin_mm"], 6.5 - 4.425 - 0.1 - 2)
        self.assertEqual(
            set(row["failed"].split()), {"drill_depth", "nut_socket", "seat", "edge", "web"}
        )
        plans["Clamp"]["limits"]["stack_pm_mm"] += 0.01
        bad, _ = mounts.assess(plans, ids, dict(assembly=facts, parts=facts))
        self.assertIn("projection_min", bad[0]["failed"])
        self.assertIn("projection_max", bad[0]["failed"])

    def test_hardware_mass_only_with_supplied_values(self):
        m = self.model()
        trial, _ = mounts.expand(m)
        self.assertNotIn("unit_kg", trial["definitions"][-2])
        kit = m["mounts"][0]["hardware"]
        kit.update(bolt_kg=0.025, nut_kg=0.006)
        fixed, _ = mounts.expand(m)
        self.assertEqual([p["unit_kg"] for p in fixed["definitions"][-2:]], [0.025, 0.006])
        kit["nut_kg"] = 0
        with self.assertRaises(ValueError):
            mounts.expand(m)

    def test_workspace_seed_and_units(self):
        import workbench

        with TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            workbench.seed(workspace, "review", "mount")
            self.assertEqual(
                sha(workspace / "inputs/review/mount-kits.json"),
                sha(SRC.with_name("mount-kits.json")),
            )
        c = load(SRC)
        env, _ = next(design.combinations(c, SRC.parent))
        c["assembly"]["mounts"][0]["hardware"]["length_mm"]["unit"] = "m"
        with self.assertRaisesRegex(ValueError, "wrong input unit"):
            resolve(c["assembly"], env)

    def test_unphysical_limits(self):
        for field, value in (
            ("shaft_pm_mm", 8),
            ("bore_pm_mm", 8.8),
            ("max_projection_mm", 1),
            ("drill_depth_mm", -1),
            ("nut_tool_mm", True),
        ):
            m = self.model()
            m["mounts"][0]["limits"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                mounts.expand(m)


@unittest.skipUnless(importlib.util.find_spec("cadquery"), "engineering profile")
class MountEngineering(unittest.TestCase):
    def test_search_and_replay(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            execute(design.solve, SRC, out)
            r = runcheck.verify(SRC, out, pin=sha(out / "manifest.json"), details=True)
            self.assertEqual(r["selected"], "D0004")
            self.assertEqual(
                r["details"]["search"]["rejected_at"], {"screen": 0, "assembly": 2, "validation": 1}
            )
            selected = out / "search/D0004"
            folder = selected / "assembly"
            info = load(folder / "output.json")
            self.assertEqual(info["solids"], 11)
            self.assertEqual(len(info["mates"]), 12)
            self.assertEqual(len(info["part_mates"]), 12)
            self.assertEqual(len(info["access"]), 16)
            self.assertEqual([r["qty"] for r in info["articles"]], [1, 1, 1, 4, 4])
            self.assertIsNone(info["total_mass_kg"])
            for row in info["access"]:
                if row["side"] == "head":
                    self.assertEqual(row["nearest"], "Stop")
                    self.assertAlmostEqual(row["residual_mm"], 25 - 6 - 10.6, places=6)
            rejected = load(out / "search/D0001/assembly/output.json")
            self.assertFalse(rejected["interference_mm3"])
            self.assertEqual(rejected["verification_failures"], 4)
            self.assertTrue(all(x["passed"] == (x["side"] == "nut") for x in rejected["access"]))
            for condition, factor in (("pull", 1), ("returnStroke", -0.6)):
                r = load(selected / "validation" / condition / "support/output.json")
                self.assertEqual(r["root_reaction_Nmm"], [0, -20000 * factor, 0])
                for i, row in enumerate(r["sites"], 1):
                    self.assertEqual(row["occurrence"], "ClampBolt" + str(i))
                    self.assertAlmostEqual(row["fx_N"], 250 * factor)
                    self.assertAlmostEqual(row["normal_N"], -200 * factor * row["x_mm"] / 25)
                    self.assertAlmostEqual(
                        row["utilization_ratio"], abs(factor) * (250 / 450 + 200 / 1000)
                    )
            weak = load(out / "search/D0003/validation/pull/support/output.json")
            self.assertAlmostEqual(weak["peak_bolt_ratio"], 1.45)
            html = (out / "report.html").read_text()
            self.assertIn("assembly/access.csv", html)
            self.assertIn("utilization ratio", html)
            model = load(folder / "model.json")
            for tamper in ("target", "side", "decision", "rating", "length", "swapped"):
                bad = deepcopy(info)
                rec = bad["mount_measurements"]["parts"]
                if tamper == "target":
                    del rec[0]["gaps_mm"]["Stop"]
                if tamper == "side":
                    rec.pop()
                if tamper == "decision":
                    bad["mount_checks"][0]["passed"] = False
                if tamper == "rating":
                    bad["mounts"]["Clamp"]["ratings"]["shear_limit_N"] += 1
                if tamper == "length":
                    bad["mate_measurements"]["assembly"][0]["shaft_length_mm"] += 1
                if tamper == "swapped":
                    rec.reverse()
                with self.subTest(tamper=tamper), self.assertRaises(ValueError):
                    runcheck.verify_interfaces(folder, model, bad)
            (folder / "access.csv").write_text("garbled\n")
            with self.assertRaises(ValueError):
                runcheck.verify_interfaces(folder, model, info)

    def test_lower_access_enclosed_and_touching(self):
        import cadquery as cq
        import assembly

        m = MountContract().model()
        m["mounts"][0]["xy_mm"] = [[0, 0]]
        _, plans = mounts.expand(m)
        # Part completely inside the swept cylinder and a second one tangent to it.
        parts = {
            "Inside": cq.Solid.makeBox(1, 1, 1, (0, 0, -70)),
            "Tangent": cq.Solid.makeBox(1, 1, 1, (10.6, 0, 60)),
        }
        observed = assembly.tool_gaps(plans, parts)
        _, results = mounts.assess(plans, parts, dict(assembly=observed, parts=observed))
        self.assertEqual([v["nearest"] for v in results], ["Tangent", "Inside"] * 2)
        self.assertFalse(any(v["passed"] for v in results))
