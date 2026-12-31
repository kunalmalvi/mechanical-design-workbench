"""Rotating stepped shafts, keyed torque transfer, first bending mode and STEP evidence."""

import importlib.util
import math
from pathlib import Path
import sys
import unittest
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import load, execute, sha, dump
import design, runcheck, rotor, rotor_profile, rotor_beam, solver_records, numerical, acceptance
from engineering_math import resolve
from types import SimpleNamespace

SRC = ROOT / "assets/cases/design-rotor.json"


def case(index=2):
    c = load(SRC)
    env, _ = list(design.combinations(c, SRC.parent))[index]
    part = resolve(c["assembly"], env)["definitions"][0]
    env.update({k: design.qty(*v) for k, v in c["loads"]["running"].items()})
    spec = resolve(c["validation"]["analyses"][0]["case"], env)
    spec.pop("occurrence")
    return dict(spec, profile=part["features"][0], density_kg_m3=part["density_kg_m3"])


class RotorTests(unittest.TestCase):
    def test_rotor_registered(self):
        self.assertIn("rotor", design.STUDY)
        design.validate(load(SRC))

    def test_uniform_rotor_analytical_critical_speed(self):
        d, L, E, rho = 20, 600, 200000, 7800
        mode = rotor.bending_speed([(0, L, d, d)], (0, L), [], E, rho, 16)
        expected = math.pi**2 / L**2 * math.sqrt(E * d**2 / (16 * rho * 1e-12)) * 60 / math.tau
        self.assertAlmostEqual(mode / expected, 1, delta=1e-5)

    def test_point_mass_matches_static_compliance(self):
        L, d, E, kg = 500, 30, 205000, 18
        I = math.pi * d**4 / 64
        # Negligible shaft inertia, translational disk at midspan.
        speed = rotor.bending_speed([(0, L, d, d)], (0, L), [(L / 2, kg)], E, 1e-9, 6)
        expected = math.sqrt(48 * E * I / (L**3 * kg / 1000)) * 60 / math.tau
        self.assertAlmostEqual(speed / expected, 1, places=10)

    def test_first_speed_against_stepped_beam_finite_elements(self):
        from stepped_beam import stepped

        args = [500, 300, 80, 20, 32, 205000, 7850, 1200, 12]
        ref = stepped(*args)
        actual = rotor.bending_speed(
            [(0, 100, 20, 20), (100, 400, 32, 32), (400, 500, 20, 20)],
            (0, 500),
            [],
            205000,
            7850,
            12,
        )
        self.assertAlmostEqual(actual / (ref["mode_Hz"] * 60), 1, delta=2e-5)

    def test_uniform_center_force_and_constant_torque(self):
        L, d, E, G = 600, 20, 200000, 80000
        I = math.pi * d**4 / 64
        spans = [(0, 300, d, d), (300, 600, d, d)]
        forces = [(0, -30, 40, -40000), (300, 60, -80, 0), (600, -30, 40, 40000)]
        r = rotor_beam.response(spans, forces, 0, L, E, G)
        self.assertAlmostEqual(r[0]["peak_mm"], 100 * L**3 / (48 * E * I))
        self.assertAlmostEqual(r[0]["peak_at_mm"], 300)
        self.assertAlmostEqual(r[1]["twist_end_rad"], 40000 * L / (2 * G * I))
        self.assertEqual(r[0]["end_mx_Nmm"], -12000)
        self.assertEqual(r[0]["end_my_Nmm"], -9000)

    def test_peak_between_loads(self):
        L, a = 600, 120
        forces = [(0, -80, 0, 0), (a, 100, 0, 0), (L, -20, 0, 0)]
        res = rotor_beam.response([(0, a, 20, 20), (a, L, 20, 20)], forces, 0, L, 200000, 80000)
        self.assertAlmostEqual(res[1]["peak_at_mm"], L - math.sqrt((L**2 - a**2) / 3))
        self.assertGreater(res[1]["peak_mm"], res[0]["peak_mm"])

    def test_overhang_forces_can_reverse_a_reaction(self):
        forces = [(400, 120, -30, 0)]
        self.assertEqual(rotor.reactions(forces, 100, 300), [[60, -15], [-180, 45]])
        c = case()
        r = rotor.solve(c, None, None)
        for comp in ("fx_N", "fy_N"):
            sources = c["loads"] + r["bearings"]
            self.assertAlmostEqual(sum(s[comp] for s in sources), 0)
            self.assertAlmostEqual(sum(s[comp] * s["z_mm"] for s in sources), 0)

    def test_bearing_life_and_load_factors(self):
        c = case()
        c["bearings"][1]["kind"] = "roller"
        r = rotor.solve(c, None, None)
        for b, p in zip(r["bearings"], (3, 10 / 3), strict=True):
            self.assertAlmostEqual(b["life_h"], 1e6 * (11000 / b["radial_N"]) ** p / 360000)
            self.assertAlmostEqual(b["bearing_static_ratio"], 2 * b["radial_N"] / 5400)
        for key, metric in (
            ("dynamic_N", "life_ratio"),
            ("static_N", "bearing_static_ratio"),
            ("limiting_rpm", "bearing_speed_ratio"),
        ):
            c = case()
            c["bearings"][0][key] = 100
            self.assertIn(metric, rotor.solve(c, None, None)["failed"])

    def test_key_effective_length_minimum_contact_and_shear(self):
        c = case()
        key = rotor.solve(c, None, None)["keys"][0]
        self.assertAlmostEqual(key["force_N"], 45000 / 11)
        self.assertEqual(key["effective_length_mm"], 36)
        self.assertAlmostEqual(key["shear_MPa"], 45000 / 11 / 36 / 8)
        self.assertAlmostEqual(key["contact_height_mm"], math.sqrt(14**2 - 4**2) - 11)
        c["notches"]["Hub"]["hub_contact_mm"] = 0.1
        r = rotor.solve(c, None, None)
        self.assertIn("key_ratio", r["failed"])
        self.assertEqual(r["keys"][0]["contact_height_mm"], 0.1)

    def test_bending_torsion_and_local_concentrations(self):
        r = rotor.solve(case(), None, None)
        s = r["fatigue_site"]
        self.assertEqual(
            (s["section"], s["notch"], s["side"], s["z_mm"]), ("Middle", "Hub", "left", 200)
        )
        b = 32 * math.hypot(99000, 32645) / math.pi / 28**3
        t = 16 * 45000 / math.pi / 28**3
        self.assertAlmostEqual(
            r["fatigue_ratio"], 1.6 * (1.85 * b / 165 + math.sqrt(3) * 2.1 * t / 540)
        )
        self.assertAlmostEqual(
            r["yield_ratio"], 1.6 * math.hypot(2.15 * b, math.sqrt(3) * 2.1 * t) / 360
        )
        c = case()
        c["notches"]["StepA"].update(Kt=5, Kf=4.8)
        self.assertEqual(rotor.solve(c, None, None)["fatigue_site"]["notch"], "StepA")

    def test_reversing_torque_flips_internal_sign_but_not_magnitudes(self):
        c = case()
        a = rotor.solve(c, None, None)
        for f in c["loads"]:
            f["torque_Nm"] *= -1
        b = rotor.solve(c, None, None)
        self.assertEqual(a["fatigue_site"]["torque_Nmm"], -b["fatigue_site"]["torque_Nmm"])
        for k in (
            "fatigue_ratio",
            "yield_ratio",
            "max_twist_rad",
            "key_ratio",
            "max_deflection_mm",
        ):
            self.assertEqual(a[k], b[k])

    def test_no_cancellation_of_twist_envelope(self):
        c = case()
        c["loads"][1]["torque_Nm"] = -90
        c["loads"].append(dict(id="TailTorque", fx_N=0, fy_N=0, z_mm=400, torque_Nm=45))
        r = rotor.solve(c, None, None)
        self.assertAlmostEqual(r["max_twist_rad"], rotor.solve(case(), None, None)["max_twist_rad"])
        self.assertEqual(r["keys"][0]["transfer_Nmm"], 90000)

    def test_gross_mass_and_reduced_key_stiffness_are_separate(self):
        c = case()
        a = rotor.solve(c, None, None)
        del c["profile"]["keyways"], c["loads"][1]["keyway"], c["notches"]["Hub"]
        b = rotor.solve(c, None, None)
        self.assertGreater(b["shaft_mass_kg"], a["shaft_mass_kg"])
        self.assertGreater(b["first_critical_rpm"], a["first_critical_rpm"])
        self.assertLess(b["max_deflection_mm"], a["max_deflection_mm"])
        self.assertEqual(b["key_ratio"], 0)
        self.assertFalse(b["keys"])

    def test_disk_inertia_and_speed_ratio(self):
        c = case()
        c["disks"][0]["mass_kg"] = 16
        r = rotor.solve(c, None, None)
        self.assertIn("critical_ratio", r["failed"])
        self.assertAlmostEqual(
            r["max_deflection_mm"], rotor.solve(case(), None, None)["max_deflection_mm"]
        )
        self.assertAlmostEqual(r["critical_ratio"], 7800 / r["first_critical_rpm"])

    def test_invalid_seats_ratings_and_force_stations(self):
        for edit in (
            {"width_mm": 80},
            {"bore_mm": 19},
            {"z_mm": 69},
            {"z_mm": 340, "width_mm": 30},
            {"z_mm": 365},
            {"z_mm": 200, "bore_mm": 28},
            {"kind": "plain"},
            {"dynamic_N": 0},
        ):
            c = case()
            c["bearings"][0].update(edit)
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                rotor.validate(c)
        for edit in (
            {"torque_Nm": -44},
            {"z_mm": 401},
            {"z_mm": 179},
            {"keyway": "Missing"},
            {"fx_N": True},
        ):
            c = case()
            c["loads"][1].update(edit)
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                rotor.validate(c)

    def test_invalid_steps_and_keyways(self):
        from copy import deepcopy

        for edit in (
            {"length_mm": 8},
            {"depth_mm": 0.1},
            {"start_mm": 60},
            {"width_mm": 30},
            {"depth_mm": 15},
        ):
            p = case()["profile"]
            p["keyways"][0].update(edit)
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                rotor_profile.describe(p)
        p = case()["profile"]
        p["keyways"].append({**deepcopy(p["keyways"][0]), "id": "Extra"})
        with self.assertRaises(ValueError):
            rotor_profile.describe(p)
        p = case()["profile"]
        p["fillets"][0]["radius_mm"] = 4
        with self.assertRaises(ValueError):
            rotor_profile.describe(p)
        p["fillets"].pop()
        with self.assertRaises(ValueError):
            rotor_profile.describe(p)

    def test_require_matching_notches_and_transfers(self):
        for path, key in (("notches", "StepB"), ("notches", "Hub"), ("loads", "keyway")):
            c = case()
            if path == "loads":
                del c["loads"][1][key]
            else:
                del c["notches"][key]
            with self.assertRaises(ValueError):
                rotor.validate(c)
        c = case()
        c["notches"]["StepA"]["Kf"] = 3
        with self.assertRaises(ValueError):
            rotor.validate(c)
        c = case()
        c["loads"].append(dict(c["loads"][1], id="Second"))
        with self.assertRaises(ValueError):
            rotor.validate(c)

    def test_grid_selection_changes_with_load(self):
        for side, expected in (
            (1200, [False, False, True, True, True]),
            (1260, [False, False, False, True, True]),
        ):
            for i, passed in enumerate(expected):
                c = case(i)
                c["loads"][1]["fx_N"] = side
                r = rotor.solve(c, None, None)
                self.assertEqual(not acceptance.verdict("rotor", c, r), passed)

    def test_unresolved_speed_and_allowance_overlap(self):
        c = case()
        r = rotor.solve(c, None, None)
        c["max_change_ratio"] = 1e-12
        c["critical_factor"] = r["first_critical_rpm"] / c["rpm"]
        r = rotor.solve(c, None, None)
        log = SimpleNamespace(model_checks=[])
        g = numerical.Guard(log, "D0001", "validation", "running", False)
        g.adapter(
            dict(
                id="rotation",
                case={},
                solver="rotor",
                read={"speed": ["first_critical_rpm", "rpm"]},
            ),
            r,
            [],
        )
        self.assertEqual(
            [v["reason"] for v in log.model_checks],
            ["NUMERICALLY_UNRESOLVED", "NUMERICAL_LIMIT_OVERLAP"],
        )
        self.assertGreater(g.errors["speed"], 0)

    def test_unsafe_inputs_and_overrides(self):
        for edit in (
            dict(critical_factor=1),
            dict(factor=0.8),
            dict(max_change_ratio=1),
            dict(min_static_factor=0.2),
            dict(disks=[dict(id="Bad", z_mm=401, mass_kg=1)]),
            dict(endurance_MPa=540),
            dict(density_kg_m3=-1),
            dict(G_MPa=12000),
            dict(rpm=0),
            dict(E_MPa=float("nan")),
        ):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                rotor.validate({**case(), **edit})
        for key in ("profile", "density_kg_m3"):
            with self.assertRaises(ValueError):
                rotor_profile.bind({"occurrence": "S", key: 1}, {"rotors": {"S": {}}})
        c = load(SRC)
        del c["assembly"]
        with self.assertRaises(ValueError):
            design.validate(c)

    def test_invalid_rotor_expression_units_and_diagnostic_metrics(self):
        for target in (
            "z_mm",
            "width_mm",
            "fx_N",
            "torque_Nm",
            "mass_kg",
            "Kts",
            "critical_factor",
            "density_kg_m3",
            "min_static_factor",
            "rpm",
            "dynamic_N",
            "min_life_h",
        ):
            with self.subTest(target=target), self.assertRaises(ValueError):
                resolve({target: dict(calc="1", unit="V")}, {})
        with self.assertRaises(ValueError):
            design.analysis_inputs(
                dict(id="r", solver="rotor", case=case(), read={"s": ["refinement.0.rpm", "rpm"]}),
                {},
                None,
            )

    def test_no_claim_on_unloaded_bearings(self):
        c = case()
        c["loads"][1].update(fx_N=0, fy_N=0)
        c["loads"][2].update(fy_N=0)
        with self.assertRaisesRegex(ValueError, "unloaded bearing"):
            rotor.solve(c, None, None)

    def test_no_notches_or_disks_record(self):
        c = case()
        c["profile"] = dict(
            shape="rotor", sections=[dict(id="Line", diameter_mm=20, length_mm=400)], fillets=[]
        )
        c["notches"] = {}
        del c["disks"], c["loads"][1]["keyway"]
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            r = rotor.solve(c, path, None)
            self.assertAlmostEqual(r["shaft_mass_kg"], math.pi * 100 * 400 * 7850e-9)
            solver_records.verify("rotor", c, r, path)
            self.assertFalse((path / "rotor_keys.csv").exists())
            (path / "rotor_keys.csv").write_text("unexpected")
            with self.assertRaises(ValueError):
                solver_records.verify("rotor", c, r, path)

    def test_reject_altered_speed_decision_and_table(self):
        c = case()
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            r = rotor.solve(c, folder, None)
            for edit in (dict(fatigue_ratio=0), dict(first_critical_rpm=1), dict(keys=[])):
                with self.assertRaises(ValueError):
                    acceptance.verdict("rotor", c, {**r, **edit})
            for table in solver_records.TABLES["rotor"]:
                p = folder / table
                orig = p.read_bytes()
                p.write_bytes(orig + b"0,0\n")
                with self.subTest(table=table), self.assertRaises(ValueError):
                    solver_records.verify("rotor", c, r, folder)
                p.write_bytes(orig)


@unittest.skipUnless(importlib.util.find_spec("cadquery"), "engineering profile")
class RotorEngineering(unittest.TestCase):
    def test_shaft_step_and_replayed_selection(self):
        from cad import inspect_step, metrics

        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "study"
            execute(design.solve, SRC, out)
            r = runcheck.verify(SRC, out, pin=sha(out / "manifest.json"), details=True)
            self.assertEqual(r["selected"], "D0003")
            self.assertTrue(r["receipt_checked"])
            rows = runcheck.rows(out / "candidates.csv")
            self.assertIn("critical_ratio", rows[0]["reasons"])
            self.assertIn("fatigue_ratio", rows[1]["reasons"])
            self.assertEqual(rows[3]["status"], "SCREENED")
            info = r["details"]["rotors"][0]
            self.assertEqual((info["fatigue_site"]["notch"], info["bearing"]), ("Hub", "Right"))
            self.assertEqual(info["governing"], "fatigue_ratio")
            self.assertAlmostEqual(info["max_deflection_mm"], 0.24237426, places=7)
            self.assertAlmostEqual(info["first_critical_rpm"], 10010.15, delta=0.1)
            self.assertIn("Governing shaft sections", (out / "report.html").read_text(encoding="utf-8"))
            for leaf in solver_records.TABLES["rotor"]:
                self.assertTrue(
                    any(p.endswith("/" + leaf) for p in r["details"]["analyses"].values())
                )
            folder = out / "search/D0003/assembly"
            for leaf in ("assembly.step", "parts/Shaft.step"):
                (body,) = inspect_step(folder / leaf)
                self.assertAlmostEqual(
                    body.Volume() / rotor_profile.volume(case()["profile"]), 1, delta=2e-7
                )
                self.assertEqual(metrics(body)["face_types"]["TORUS"], 2)
                self.assertFalse(body.isInside((12, 0, 200)))
                self.assertTrue(body.isInside((10.9, 0, 200)))
                self.assertTrue(body.isInside((12, 0, 175)))
            path = out / "search/D0001/assembly/output.json"
            data = load(path)
            data["rotors"]["Shaft"]["profile"]["sections"][1]["diameter_mm"] = 30
            dump(path, data)
            manifest = load(out / "manifest.json")
            manifest["files_sha256"][path.relative_to(out).as_posix()] = sha(path)
            dump(out / "manifest.json", manifest)
            with self.assertRaisesRegex(ValueError, "rotor profile mismatch"):
                runcheck.verify(SRC, out)

    def test_no_extra_features_on_a_bound_rotor(self):
        c = load(SRC)
        env, _ = list(design.combinations(c, SRC.parent))[2]
        model = resolve(c["assembly"], env)
        model["definitions"][0]["features"].append(
            dict(shape="cylinder", action="cut", diameter_mm=8, length_mm=50)
        )
        with self.assertRaisesRegex(ValueError, "complete part"):
            rotor_profile.records(model, {})
