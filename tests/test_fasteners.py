"""Reversing joint loads, guaranteed overlap, service reserves and evidence."""

from copy import deepcopy
import importlib.util
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import dump, execute, load, sha
from engineering_math import resolve
import design, loadpath, mounts, runcheck

SRC = ROOT / "assets/cases/design-fastener.json"


def model(option=3):
    c = load(SRC)
    env, _ = list(design.combinations(c, SRC.parent))[option]
    return resolve(c["assembly"], env)


def cycle(assembly=None):
    _, plans = mounts.expand(assembly or model())
    path = load(SRC)["validation"]["analyses"][0]["case"]
    path["loads"][0]["force_N"][0] = 1500
    path["return_loads"][0]["force_N"][0] = -1000
    return mounts.bind(path, {"mounts": plans})


class JointTests(unittest.TestCase):
    def test_explicit_cycle_required(self):
        c = load(SRC)
        del c["validation"]["analyses"][0]["case"]["return_loads"]
        with self.assertRaisesRegex(ValueError, "return_loads"):
            design.validate(c)

    def test_independent_cycle_and_window(self):
        result = loadpath.trace(cycle(), None)
        self.assertFalse(result["failed"])
        self.assertAlmostEqual(result["minimum_preload_reserve_N"], 655)
        for x in result["joint_checks"]:
            side = 1 if x["occurrence"] in ("ClampBolt1", "ClampBolt3") else -1
            self.assertAlmostEqual(x["normal_N"], side * 360)
            self.assertAlmostEqual(x["return_normal_N"], -side * 240)
            self.assertAlmostEqual(x["alternating_MPa"], 75 / 36)
            self.assertAlmostEqual(x["mean_MPa"], (4200 + side * 15) / 36)
            self.assertAlmostEqual(
                x["fatigue_ratio"], 1.2 * (75 / (36 * 9) + (4200 + side * 15) / (36 * 600))
            )
            self.assertEqual(x["full_turns"], 4)
        w = result["preload_windows"][0]
        self.assertAlmostEqual(w["lower_exclusive_N"], 2345)
        self.assertAlmostEqual(w["upper_exclusive_N"], 7410)

    def test_elastic_limits_and_blocked_fatigue(self):
        for edit, reason in (
            ({"preload_range_N": [470, 4200]}, "separation"),
            ({"preload_range_N": [260, 4200]}, "slack"),
            ({"preload_range_N": [2345, 4200]}, "slip"),
            ({"preload_range_N": [3000, 7410]}, "bolt_strip"),
            ({"preload_range_N": [3000, 7910]}, "nut_strip"),
            ({"preload_range_N": [3000, 13590]}, "proof"),
            ({"loss_N": 3000}, "preload_loss"),
        ):
            c = cycle()
            c["nodes"][0]["bolts"]["connection"]["joint"].update(edit)
            result = loadpath.trace(c, None)
            row = result["joint_checks"][0]
            with self.subTest(reason=reason):
                self.assertIn(reason, row["failed"].split())
                self.assertEqual(row["fatigue_status"], "BLOCKED")
                self.assertIsNone(row["fatigue_ratio"])
                self.assertGreater(result["verification_failures"], 0)

    def test_whole_turn_and_partial_thread(self):
        import fasteners

        t = cycle()["nodes"][0]["bolts"]["connection"]
        spec = t["joint"]["thread"]
        spec.update(min_turns=4)
        for loss, turns in ((4.0, 4), (4.001, 3), (10, 0)):
            spec["tip_loss_mm"] = loss
            info, reserves = fasteners.engagement(t)
            self.assertEqual(info["full_turns"], turns)
            self.assertEqual(reserves["engagement"] >= 0, turns >= 4)

    def test_thread_start_at_grip_tolerance(self):
        import fasteners

        t = cycle()["nodes"][0]["bolts"]["connection"]
        for x in (15.5, 15.501):
            t["joint"]["thread"]["start_mm"] = x
            _, margin = fasteners.engagement(t)
            self.assertAlmostEqual(margin["runout"], 15.5 - x)
            self.assertEqual(margin["runout"] >= 0, x == 15.5)

    def test_nonpositive_preload_window(self):
        data = loadpath.trace(cycle(model(2)), None)
        w = data["preload_windows"][0]
        self.assertEqual(w["upper_limit"], "fatigue")
        self.assertAlmostEqual(w["upper_exclusive_N"], 985)
        self.assertAlmostEqual(w["width_N"], -1360)
        self.assertFalse(w["passed"])
        self.assertGreater(data["joint_checks"][0]["fatigue_ratio"], 1)

    def test_reverse_endpoint_controls_limit_and_support(self):
        c = cycle()
        c["return_loads"][0]["force_N"][0] = -3000
        r = loadpath.trace(c, None)
        self.assertEqual(r["critical_endpoint"], "return_loads")
        self.assertEqual(r["preload_windows"][0]["lower_limit"], "return_slip")
        self.assertAlmostEqual(r["peak_bolt_ratio"], 750 / 800 + 720 / 1800)
        self.assertTrue(any("return_loads Foundation" in msg for msg in r["failed"]))
        self.assertTrue(any("return_slip" in msg for msg in r["failed"]))

    def test_mean_stress_uses_same_physical_preload(self):
        c = cycle()
        c["return_loads"] = deepcopy(c["loads"])
        r = loadpath.trace(c, None)
        for row in r["joint_checks"]:
            self.assertEqual(row["alternating_MPa"], 0)
            self.assertAlmostEqual(row["mean_MPa"], (4200 + row["normal_N"] / 4) / 36)

    def test_slip_bound_does_not_credit_compression(self):
        r = loadpath.trace(cycle(), None)
        row = r["joint_checks"][1]
        self.assertLess(row["normal_N"], 0)
        self.assertAlmostEqual(row["slip_margin_N"], 0.2 * 2800 - 375)

    def test_nut_failure_even_if_bolt_holds(self):
        c = cycle()
        c["nodes"][0]["bolts"]["connection"]["joint"]["thread"]["nut_strip_N_mm"] = 850
        r = loadpath.trace(c, None)
        row = r["joint_checks"][0]
        self.assertEqual(row["failed"], "nut_strip")
        self.assertGreater(row["bolt_strip_margin_N"], 0)
        self.assertAlmostEqual(row["nut_strip_margin_N"], -40)

    def test_preload_bounds_intersect_all_sites(self):
        c = cycle()
        c["return_loads"][0].update(force_N=[100, 0, 0], at_mm=[0, 0, 0])
        c["loads"][0].update(force_N=[1200, 0, 0], at_mm=[0, 0, 0], couple_Nmm=[0, 36000, 12000])
        r = loadpath.trace(c, None)
        w = r["preload_windows"][0]
        self.assertEqual(
            w["lower_exclusive_N"], max(x["lower_exclusive_N"] for x in r["joint_checks"])
        )
        self.assertEqual(
            w["upper_exclusive_N"], min(x["upper_exclusive_N"] for x in r["joint_checks"])
        )
        self.assertEqual(w["lower_bolt"], "ClampBolt1")

    def test_unknown_or_inconsistent_specification(self):
        for k, value in (
            ("friction_min", 0),
            ("loss_N", -10),
            ("basis", "TBD"),
            ("bolt_stiffness_N_mm", 0),
            ("fatigue_factor", 0.9),
            ("preload_range_N", [4200, 3000]),
            ("proof_MPa", 605),
            ("tensile_area_mm2", 51),
            ("member_stiffness_N_mm", True),
            ("grip_mm", 99),
        ):
            m = model()
            m["mounts"][0]["joint"][k] = value
            with self.subTest(key=k), self.assertRaises(ValueError):
                mounts.expand(m)
        for k, value in (
            ("pitch_mm", 0),
            ("entry_mm", 7),
            ("tip_loss_mm", 15),
            ("min_turns", 2.8),
            ("bolt_strip_N_mm", 0),
        ):
            m = model()
            m["mounts"][0]["joint"]["thread"][k] = value
            with self.subTest(key=k), self.assertRaises(ValueError):
                mounts.expand(m)

    def test_incomplete_paths_or_unreviewed_inputs(self):
        for change in ("empty", "unloaded", "override", "unpaired", "loss", "shape"):
            c = load(SRC)
            path = c["validation"]["analyses"][0]["case"]
            mount = c["assembly"]["mounts"][0]
            if change == "empty":
                path["return_loads"] = []
            if change == "unloaded":
                path["nodes"][0]["parent"] = "Root"
                path["nodes"].append(dict(id="Root", parent=None, at_mm=[0, 0, 0]))
                path["return_loads"][0]["node"] = "Root"
            if change == "override":
                path["nodes"].append(
                    dict(id="A", parent="Foundation", at_mm=[0, 0, 0], bolts={"connection": {}})
                )
            if change == "unpaired":
                del mount["joint"]
            if change == "loss":
                del mount["joint"]["loss_N"]
            if change == "shape":
                mount["joint"]["thread"]["unknown"] = 5
            with self.subTest(change=change), self.assertRaises(ValueError):
                design.validate(c)

    def test_wrong_quantity_rejected_before_loading(self):
        c = load(SRC)
        env, _ = next(design.combinations(c, SRC.parent))
        for k, unit in (
            ("bolt_stiffness_N_mm", "N"),
            ("friction_min", "mm"),
            ("fatigue_factor", "mm"),
            ("tensile_area_mm2", "m2"),
        ):
            m = deepcopy(c["assembly"])
            m["mounts"][0]["joint"][k] = dict(calc="kit_area", unit=unit)
            with self.subTest(key=k), self.assertRaisesRegex(ValueError, "wrong input unit"):
                resolve(m, env)

    def test_preserve_unpaired_behavior(self):
        data = load(SRC.parent / "loadpath.json")
        result = loadpath.trace(data, None)
        self.assertNotIn("joint_checks", result)
        data["return_loads"] = data["loads"]
        with self.assertRaises(ValueError):
            loadpath.trace(data, None)

    def test_joint_report_replays_rejected_calculations(self):
        from selected_checks import numerical

        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            c = cycle(model(1))
            r = loadpath.trace(c, folder)
            numerical("loadpath", c, r, folder)
            for table in (
                "return_interfaces",
                "return_bolt_sites",
                "joint_checks",
                "preload_windows",
            ):
                path = folder / (table + ".csv")
                raw = path.read_bytes()
                path.write_bytes(b"changed\n")
                with self.subTest(table=table), self.assertRaises(ValueError):
                    numerical("loadpath", c, r, folder)
                path.write_bytes(raw)
            bad = deepcopy(r)
            bad["joint_checks"][0]["failed"] = ""
            with self.assertRaisesRegex(ValueError, "replay mismatch"):
                numerical("loadpath", c, bad, folder)

    def test_support_only_and_paired_coverage(self):
        import acceptance

        self.assertEqual(
            acceptance.coverage(load(SRC))["mounts"],
            dict(paired_cycle=["Clamp"], support_limits_only=[]),
        )
        other = load(SRC.parent / "design-mount.json")
        self.assertEqual(
            acceptance.coverage(other)["mounts"],
            dict(paired_cycle=[], support_limits_only=["Clamp"]),
        )

    def test_no_shear_no_spurious_slip_at_separation(self):
        c = cycle()
        c["loads"][0]["force_N"] = [0, 0, 1200]
        c["return_loads"][0]["force_N"] = [0, 0, 0]
        c["nodes"][0]["bolts"]["connection"]["joint"]["preload_range_N"] = [425, 4200]
        result = loadpath.trace(c, None)
        for x in result["joint_checks"]:
            self.assertEqual(x["failed"], "separation")
            self.assertAlmostEqual(x["clamp_min_N"], 0)

    def test_fatigue_exact_boundary_never_passes(self):
        c = cycle()
        j = c["nodes"][0]["bolts"]["connection"]["joint"]
        j["endurance_MPa"] = (75 / 36) / (1 / 1.2 - 4215 / (36 * 600))
        r = loadpath.trace(c, None)
        x = r["joint_checks"][0]
        self.assertAlmostEqual(x["fatigue_ratio"], 1)
        self.assertEqual(x["failed"], "fatigue")
        self.assertFalse(r["preload_windows"][0]["passed"])

    def test_two_groups_use_independent_ranges(self):
        c = cycle()
        parent = deepcopy(c["nodes"][0])
        parent["id"] = "Frame"
        parent["bolts"]["occurrences"] = ["Tie" + str(i) for i in range(4)]
        parent["bolts"]["connection"]["joint"]["preload_range_N"] = [2400, 4100]
        c["nodes"][0]["parent"] = "Frame"
        c["nodes"].append(parent)
        r = loadpath.trace(c, None)
        self.assertEqual(len(r["joint_checks"]), 8)
        self.assertEqual(len(r["preload_windows"]), 2)
        self.assertAlmostEqual(r["minimum_preload_reserve_N"], 55)
        self.assertTrue(all(w["passed"] for w in r["preload_windows"]))
        parent["bolts"]["occurrences"][0] = "ClampBolt1"
        with self.assertRaisesRegex(ValueError, "cycle occurrence"):
            loadpath.trace(c, None)

    def test_no_mixing_distinct_pairs(self):
        import fasteners

        c = cycle()
        r = loadpath.trace(c, None)
        r["return_bolt_sites"][0]["occurrence"] = "Swapped"
        with self.assertRaisesRegex(ValueError, "cycle occurrence"):
            fasteners.evaluate(c["nodes"], r["sites"], r["return_bolt_sites"])
        with self.assertRaisesRegex(ValueError, "cycle site coverage"):
            fasteners.evaluate(c["nodes"], r["sites"], r["return_bolt_sites"][1:])


@unittest.skipUnless(importlib.util.find_spec("cadquery"), "engineering profile")
class JointEngineering(unittest.TestCase):
    def test_hardware_selection_and_resealed_tamper(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "study"
            execute(design.solve, SRC, out)
            reviewed = runcheck.verify(SRC, out, pin=sha(out / "manifest.json"), details=True)
            self.assertEqual(reviewed["selected"], "D0004")
            w = reviewed["details"]["preload_windows"][0]
            self.assertEqual(w["load"], "workingCycle")
            self.assertAlmostEqual(w["reserve_N"], 655)
            candidates = runcheck.rows(out / "candidates.csv")
            for row, reason in zip(candidates[:3], ("runout", "slip", "fatigue"), strict=True):
                self.assertIn(reason, row["reasons"])
            self.assertTrue(
                any("preload_windows.csv" in v for v in reviewed["details"]["analyses"].values())
            )
            self.assertIn("Installed preload bounds", (out / "report.html").read_text())
            chosen = out / "search/D0004"
            joint = chosen / "validation/workingCycle/support"
            input_case = load(joint / "input.json")
            conn = input_case["nodes"][0]["bolts"]["connection"]
            self.assertEqual(conn["shaft_mm"], 8)
            self.assertEqual(conn["grip_mm"], 16)
            self.assertEqual(conn["length_mm"], 26)
            for path in (
                out / "search/D0002/validation/workingCycle/support/joint_checks.csv",
                joint / "input.json",
                chosen / "assembly/output.json",
            ):
                original = path.read_bytes()
                if path.suffix == ".csv":
                    path.write_bytes(original.replace(b"BLOCKED", b"PASSED"))
                else:
                    data = load(path)
                    if path.name == "input.json":
                        data["return_loads"][0]["force_N"][0] = 0
                    else:
                        data["mounts"]["Clamp"]["connection"]["joint"]["thread"]["start_mm"] = 1
                    dump(path, data)
                manifest = out / "manifest.json"
                orig = manifest.read_bytes()
                meta = load(manifest)
                meta["files_sha256"][path.relative_to(out).as_posix()] = sha(path)
                dump(manifest, meta)
                with self.subTest(path=path), self.assertRaises(ValueError):
                    runcheck.verify(SRC, out)
                path.write_bytes(original)
                manifest.write_bytes(orig)
