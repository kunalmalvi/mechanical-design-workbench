"""Independent statics, duty weighting, material and geometric checks for coupled drives."""

from copy import deepcopy
import importlib.util
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import load, dump, sha, execute
from engineering_math import resolve, qty
import acceptance, design, drive_joint, drivetrain, drive_model, runcheck, solver_records

SRC = ROOT / "assets/cases/design-drivetrain.json"


def case(n=18):
    c = load(SRC)
    env, _ = list(design.combinations(c, SRC.parent))[n - 1]
    env.update({k: qty(*v) for k, v in c["loads"]["normal"].items()})
    return resolve(drive_model.expand(c["screen"]["analyses"][0], c)["case"], env)


def press():
    return dict(
        diameter_mm=20,
        hub_outer_mm=40,
        length_mm=25,
        torque_Nm=10,
        radial_N=0,
        hub_E_MPa=200000,
        shaft_E_MPa=200000,
        hub_nu=0.3,
        shaft_nu=0.3,
        connection=dict(
            kind="interference",
            basis="elastic reference",
            factor=1.5,
            retention_N=150,
            min_interference_mm=0.01,
            max_interference_mm=0.02,
            friction_min=0.12,
            hub_limit_MPa=400,
            shaft_limit_MPa=350,
        ),
    )


def positive(kind="key"):
    key = dict(
        kind=kind,
        basis="illustrative straight flanks",
        engaged_mm=10,
        width_mm=4,
        shaft_depth_mm=2,
        hub_depth_mm=2,
        factor=1.5,
        root_factor=1.6,
        shear_limit_MPa=120,
        contact_limit_MPa=200,
        root_shear_limit_MPa=130,
        retention_capacity_N=500,
        retention_N=80,
    )
    if kind == "spline":
        key.update(teeth=8, sharing_ratio=0.5)
    return key


class DrivetrainTests(unittest.TestCase):
    def test_registered(self):
        self.assertIn("drivetrain", design.STUDY)
        c = load(SRC)
        design.validate(c)
        self.assertFalse(acceptance.coverage(c)["holds"])
        r = drivetrain.compute(case())
        self.assertEqual(r["status"], "CHECKED")
        self.assertTrue(drivetrain.METRICS <= r.keys())

    def test_external_action_reaction_and_conservation(self):
        r = drivetrain.compute(case())
        self.assertEqual((len(r["load_path"]), len(r["mesh"])), (24, 12))
        for x, y in zip(r["load_path"][::2], r["load_path"][1::2], strict=True):
            self.assertAlmostEqual(x["fx_N"] + y["fx_N"], 0)
            self.assertAlmostEqual(x["fy_N"] + y["fy_N"], 0)
            self.assertAlmostEqual(x["port_Nm"] * x["rpm"] + y["port_Nm"] * y["rpm"], 0)
            self.assertEqual(x["port_Nm"], -x["mesh_Nm"])
            self.assertAlmostEqual(x["port_Nm"] * 1.5, y["port_Nm"])
            self.assertLess(x["fx_N"], 0)
            self.assertLess(x["fy_N"] * x["rpm"], 0)
            self.assertAlmostEqual(
                math.hypot(x["fx_N"], x["fy_N"]),
                abs(x["port_Nm"]) * 1000 / (20 * math.cos(math.radians(20))),
            )

    def test_independent_gear_and_bearing_moment_balance(self):
        r = drivetrain.compute(case())
        for row in r["load_path"]:
            seats = [
                s
                for s in r["reactions"]
                if all(s[k] == row[k] for k in ("shaft", "block", "station"))
            ]
            self.assertEqual(len(seats), 2)
            for f in ("fx_N", "fy_N"):
                self.assertAlmostEqual(sum(s["housing_" + f] for s in seats), row[f])
                self.assertAlmostEqual(
                    sum(s["z_mm"] * s[f] for s in seats), -row["plane_mm"] * row[f]
                )
                self.assertAlmostEqual(seats[0][f], -0.6 * row[f])

    def test_beam_point_solution_and_slope(self):
        r = drivetrain.compute(case())
        x, y, L = 48, 72, 120
        EI = 205000 * math.pi * 18**4 / 64
        for row in r["load_path"]:
            for key in ("x", "y"):
                force = row["f" + key + "_N"]
                self.assertAlmostEqual(row["d" + key + "_mm"], force * x**2 * y**2 / (3 * L * EI))
                self.assertAlmostEqual(
                    row["slope_" + key + "_rad"], force * x * y * (y - x) / (3 * L * EI)
                )

    def test_following_force_matches_cartesian_displacement(self):
        r = drivetrain.compute(case())
        for m, a, b in zip(r["mesh"], r["load_path"][::2], r["load_path"][1::2], strict=True):
            x = m["free_mm"] + b["dx_mm"] - a["dx_mm"]
            y = b["dy_mm"] - a["dy_mm"]
            self.assertAlmostEqual(math.hypot(x, y), m["loaded_mm"])
            self.assertAlmostEqual(math.atan2(y, x), m["rotation_rad"])
            self.assertAlmostEqual(
                (x * b["fy_N"] - y * b["fx_N"]) / 1000, a["port_Nm"] + b["port_Nm"]
            )
            self.assertLessEqual(m["face_min_mm"], m["loaded_mm"])
            self.assertGreaterEqual(m["face_max_mm"], m["loaded_mm"])

    def test_zero_deflection_and_sign_symmetry(self):
        rigid = [dict(compliance=0, slope=0)] * 2
        x = drivetrain.loaded_center(50, 47, 0, 400, -1, rigid, 12)
        self.assertEqual(x["rotation"], 0)
        self.assertAlmostEqual(x["center"], 50)
        self.assertAlmostEqual(x["force"].imag, -376)
        c = case()
        c["duty"] = [
            dict(id=k, torque_Nm=t, rpm=t * 100, hours=1) for k, t in (("go", 9), ("back", -9))
        ]
        r = drivetrain.compute(c)
        a, b = r["mesh"][1], r["mesh"][4]
        self.assertAlmostEqual(a["rotation_rad"], -b["rotation_rad"])
        self.assertAlmostEqual(a["loaded_mm"], b["loaded_mm"])
        self.assertEqual(a["radial_N"], b["radial_N"])

    def test_arbitrary_centreline(self):
        c = case()
        for o in c["model"]["occurrences"]:
            x, y, z = o["at_mm"]
            o["at_mm"] = [-y + 20, x - 12, z + 100]
            if o["id"] in ("Driver", "Driven"):
                o["rotate_deg"][2] += 90
        x = drivetrain.compute(case())
        y = drivetrain.compute(c)
        self.assertEqual(y["status"], "CHECKED")
        for a, b in zip(x["load_path"], y["load_path"], strict=True):
            self.assertAlmostEqual(a["fx_N"], b["fy_N"])
            self.assertAlmostEqual(a["fy_N"], -b["fx_N"])

    def test_deflection_scaling_diameter_span_and_face(self):
        r = drivetrain.compute(case())
        for n, scale in ((26, (18 / 20) ** 4), (22, (160 / 120) ** 3)):
            q = drivetrain.compute(case(n))
            self.assertAlmostEqual(q["max_deflection_mm"] / r["max_deflection_mm"], scale)
        q = drivetrain.compute(case(20))
        self.assertAlmostEqual(
            (q["max_alignment_mm"] - 0.003) / (r["max_alignment_mm"] - 0.003), 16 / 12
        )
        self.assertIn("Overload.loose.loose_backlash", drivetrain.compute(case(22))["failed"])

    def test_midspan_and_overhang(self):
        c = case()
        for o in c["model"]["occurrences"]:
            if o["id"] in ("Driver", "Driven"):
                o["at_mm"][2] = 74
        self.assertAlmostEqual(drivetrain.compute(c)["max_alignment_mm"], 0.003)
        for o in c["model"]["occurrences"]:
            if o["id"] in ("Driver", "Driven"):
                o["at_mm"][2] = 0
        r = drivetrain.compute(c)
        a, b = r["reactions"][:2]
        self.assertLess(a["fx_N"] * b["fx_N"], 0)
        self.assertGreater(a["radial_N"], r["mesh"][0]["normal_N"])

    def test_partial_width_transfers_at_common_plane(self):
        c = case()
        next(x for x in c["model"]["occurrences"] if x["id"] == "Driven")["at_mm"][2] += 2
        r = drivetrain.compute(c)
        self.assertEqual(r["shafts"][0]["plane_mm"], 69)
        self.assertEqual(r["connections"][0]["eccentricity_mm"], 1)
        self.assertGreater(r["max_contact_MPa"], drivetrain.compute(case())["max_contact_MPa"])

    def test_duty_weighted_life_ball_and_roller(self):
        c = case()
        c["input"]["bearings"][1]["kind"] = "roller"
        r = drivetrain.compute(c)
        for row, p, fraction in zip(r["bearings"][:2], (3, 10 / 3), (0.6, 0.4), strict=True):
            damage = 0
            for block in c["duty"]:
                P = (
                    abs(block["torque_Nm"])
                    * 1.1
                    * 1000
                    / (20 * math.cos(math.radians(20)))
                    * fraction
                )
                damage += block["hours"] * 60 * abs(block["rpm"]) * (P / 5200) ** p / 1e6
            self.assertAlmostEqual(row["life_h"] * damage, 1)
            self.assertAlmostEqual(row["mean_rpm"], 1384)
        for b in c["duty"]:
            b["hours"] *= 20
        self.assertAlmostEqual(drivetrain.compute(c)["min_life_h"], r["min_life_h"])

    def test_separate_bearing_failures(self):
        c = case()
        c["input"]["bearings"][0].update(
            dynamic_N=700, static_N=300, min_radial_N=400, max_slope_rad=0.0001, limiting_rpm=700
        )
        r = drivetrain.compute(c)
        for reason in (
            "life_ratio",
            "static_ratio",
            "min_load_ratio",
            "slope_ratio",
            "speed_ratio",
        ):
            self.assertIn("DriverNear." + reason, r["failed"])

    def test_reversal_changes_alternating_shear(self):
        c = case()
        c["duty"] = [dict(id="one", rpm=700, torque_Nm=10, hours=1)]
        one = drivetrain.compute(c)
        c["duty"].append(dict(id="two", rpm=-700, torque_Nm=-10, hours=0.5))
        both = drivetrain.compute(c)
        self.assertTrue(all(row["cycle_mean_MPa"] == 0 for row in both["sections"]))
        self.assertGreater(both["shafts"][1]["fatigue_ratio"], one["shafts"][1]["fatigue_ratio"])

    def test_fit_pressure_and_torque(self):
        r = drive_joint.rating(press())
        self.assertAlmostEqual(r["min_pressure_MPa"], 37.5)
        self.assertAlmostEqual(r["max_pressure_MPa"], 75)
        self.assertAlmostEqual(r["hub_vm_MPa"], 175)
        self.assertAlmostEqual(r["friction_N"], 0.12 * 37.5 * math.pi * 20 * 25)
        self.assertAlmostEqual(r["traction_ratio"], 1.5 * math.hypot(1000, 150) / r["friction_N"])

    def test_loss_of_contact_is_not_zero_utilization(self):
        x = press()
        r = drive_joint.rating(dict(x, radial_N=40000))
        self.assertEqual(
            (r["passed"], r["governing"], r["connection_ratio"]), (False, "separation", None)
        )
        c = case()
        c["input"]["connection"]["min_interference_mm"] = 0.0001
        v = drivetrain.compute(c)
        self.assertIn("Overload.DriverShaft.separation", v["failed"])
        self.assertNotIn("connection_ratio", v)

    def test_retention_and_cylindrical_stress(self):
        x = press()
        x["connection"]["retention_N"] = 5000
        self.assertEqual(drive_joint.rating(x)["governing"], "traction")
        self.assertFalse(drive_joint.rating(x)["passed"])
        q = drive_joint.rating(dict(press(), bending_Nmm=12000, radial_N=800, eccentricity_mm=4))
        self.assertAlmostEqual(q["pressure_swing_MPa"], 1600 / (math.pi * 20 * 25) * (1 + 24 / 25))
        self.assertAlmostEqual(q["shaft_bending_MPa"], 32 * 12000 / (math.pi * 20**3))

    def test_positive_drive_and_spline_sharing(self):
        p = press()
        k = drive_joint.rating(dict(p, connection=positive()))
        s = drive_joint.rating(dict(p, connection=positive("spline")))
        self.assertAlmostEqual(k["shear_MPa"], 10000 / 8 / 40)
        self.assertAlmostEqual(s["shear_MPa"] * 4, k["shear_MPa"])
        self.assertEqual(s["effective_teeth"], 4)
        for kind in ("key", "spline"):
            c = case()
            c["input"]["connection"] = dict(positive(kind), retention_capacity_N=10)
            r = drivetrain.compute(c)
            self.assertIn("Start.DriverShaft.retention", r["failed"])
            self.assertTrue(any(row["notch"] == "HubRoot" for row in r["sections"]))
            self.assertGreater(
                r["max_deflection_mm"], drivetrain.compute(case())["max_deflection_mm"]
            )

    def test_invalid_transfer_geometry(self):
        for k in (
            dict(positive(), engaged_mm=26),
            dict(positive("spline"), teeth=8.1),
            dict(positive("spline"), sharing_ratio=0.05),
            dict(positive("spline"), width_mm=8),
            dict(press()["connection"], max_interference_mm=0.005),
        ):
            with self.assertRaises(ValueError):
                drive_joint.rating(dict(press(), connection=k))

    def test_invalid_duty(self):
        for change in (
            dict(hours=0),
            dict(rpm=0),
            dict(torque_Nm=-4),
            dict(id="Run"),
            dict(hours=float("nan")),
        ):
            c = case()
            c["duty"][0].update(change)
            with self.assertRaises(ValueError):
                drivetrain.compute(c)

    def test_misaligned_and_overlapping_seats(self):
        for i, v in ((0, 5), (2, 63)):
            c = case()
            c["model"]["occurrences"][2]["at_mm"][i] = v
            with self.assertRaisesRegex(ValueError, "off-axis|axial seat"):
                drivetrain.compute(c)
        c = case()
        c["model"]["definitions"][0]["features"][0]["sections"][0]["diameter_mm"] = 20
        with self.assertRaisesRegex(ValueError, "diameter mismatch"):
            drivetrain.compute(c)

    def test_override_and_unpaired_rejected(self):
        for key in ("model", "measured"):
            c = load(SRC)
            c["screen"]["analyses"][0]["case"][key] = {}
            with self.assertRaisesRegex(ValueError, "overrides"):
                drive_model.expand(c["screen"]["analyses"][0], c)
        for ref in (dict(from_screen="other"), dict(from_screen="sizing", duty=[])):
            c = load(SRC)
            c["validation"]["analyses"][0]["case"] = ref
            with self.assertRaises(ValueError):
                design.validate(c)
        c = case()
        c["input"]["rotor"]["rpm"] = 555
        with self.assertRaisesRegex(ValueError, "derived"):
            drivetrain.compute(c)

    def test_cost_masses_and_unit_rejection(self):
        r = drivetrain.compute(case())
        self.assertAlmostEqual(sum(x["mass_kg"] for x in r["masses"]), r["mass_kg"])
        self.assertAlmostEqual(r["unit_cost"], 1730 + sum(x["variable_cost"] for x in r["masses"]))
        base = case()["costing"]
        for field in ("shaft_per_kg", "fixed_cost"):
            base[field] = dict(calc="rate", unit="USD")
            with self.assertRaisesRegex(ValueError, "drive cost"):
                resolve(dict(costing=base), dict(rate=qty(30, "USD")))
        with self.assertRaisesRegex(ValueError, "input unit"):
            resolve(dict(hours=dict(calc="p", unit="mm")), dict(p=qty(2, "mm")))

    def test_peak_load_reorders_selection(self):
        for n in (18, 20):
            c = case(n)
            c["duty"][2]["torque_Nm"] = 13
            r = drivetrain.compute(c)
            if n == 18:
                self.assertEqual(r["failed"], ["Overload.DrivenShaft.traction"])
                self.assertTrue(r["guidance"])
            else:
                self.assertEqual(r["status"], "CHECKED")

    def test_replay_preserves_all_records(self):
        c = case()
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            r = drivetrain.solve(c, p, None)
            for k in ("mesh", "shafts", "connections", "bearings", "load_path"):
                with self.assertRaisesRegex(ValueError, "inconsistent"):
                    acceptance.verdict("drivetrain", c, {**r, k: []})
            for f in solver_records.TABLES["drivetrain"]:
                path = p / f
                raw = path.read_bytes()
                path.write_bytes(raw + b"0,0\n")
                with self.assertRaises(ValueError):
                    solver_records.verify("drivetrain", c, r, p)
                path.write_bytes(raw)
            solver_records.verify("drivetrain", c, r, p)

    def test_geometry_failure_blocks_ratings(self):
        c = case()
        for item in c["model"]["occurrences"]:
            if item["at_mm"][0] == 50:
                item["at_mm"][0] = 45
        r = drivetrain.compute(c)
        self.assertEqual(r["status"], "REVIEW_REQUIRED")
        self.assertIn("unloaded_centres.no_common_tangent", r["failed"])
        self.assertFalse(r["shafts"])
        self.assertNotIn("min_life_h", r)

    def test_infeasible_search_and_receipt_without_cad(self):
        study = load(SRC)
        study["parameters"]["upperFit"] = ["mm", 0.021]
        with TemporaryDirectory() as tmp:
            src = Path(tmp) / "wide.json"
            out = Path(tmp) / "wide"
            dump(src, study)
            execute(design.solve, src, out)
            v = runcheck.verify(src, out, pin=sha(out / "manifest.json"), details=True)
            self.assertIsNone(v["selected"])
            self.assertEqual(v["details"]["rejected"], 16)
            self.assertIn("DriverShaft.hub", v["details"]["rejection_examples"][0]["reasons"])
            self.assertNotIn("assembly", v["details"])
            self.assertIn(
                "Diagnose a rejected drive", (out / "report.html").read_text(encoding="utf-8")
            )

    def test_roller_and_static_rejection_after_life_recalculation(self):
        c = case()
        c["input"]["bearings"][0].update(dynamic_N=600, kind="roller")
        r = drivetrain.compute(c)
        self.assertIn("DriverNear.life_ratio", r["failed"])
        self.assertNotIn("DriverNear.static_ratio", r["failed"])
        self.assertLess(r["min_life_h"], c["input"]["rotor"]["min_life_h"])

    def test_tilt_failure_and_matching_gear_pitch(self):
        c = case()
        c["max_alignment_mm"] = 0.005
        self.assertIn("Overload.nominal.face", drivetrain.compute(c)["failed"])
        c["model"]["definitions"][1]["features"][0]["module_mm"] = 1.9
        with self.assertRaisesRegex(ValueError, "common module"):
            drivetrain.compute(c)


@unittest.skipUnless(importlib.util.find_spec("cadquery"), "engineering profile")
class DriveEngineering(unittest.TestCase):
    def test_installed_drive_replays_with_verified_fits(self):
        from cad import inspect_step

        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "study"
            execute(design.solve, SRC, out)
            v = runcheck.verify(SRC, out, pin=sha(out / "manifest.json"), details=True)
            self.assertTrue(v["receipt_checked"])
            self.assertEqual((v["selected"], v["candidates"]), ("D0018", 32))
            self.assertEqual(v["details"]["search"]["ranked"], 6)
            a, b = v["details"]["drivetrains"]
            self.assertFalse(a["mounted"])
            self.assertTrue(b["mounted"])
            self.assertEqual(a["bearings"], b["bearings"])
            self.assertAlmostEqual(
                b["mass_kg"], v["details"]["assembly"]["total_mass_kg"], delta=1e-6
            )
            self.assertAlmostEqual(b["max_backlash_mm"], 0.16895643, places=7)
            self.assertEqual(b["governing"]["site"], "Overload.DriverShaft")
            self.assertIn(
                "Loaded centres and tooth contact",
                (out / "report.html").read_text(encoding="utf-8"),
            )
            folder = out / "search/D0018"
            body = folder / "assembly"
            self.assertEqual(len(inspect_step(body / "assembly.step")), 8)
            cad = load(body / "output.json")
            self.assertFalse(cad["interference_mm3"])
            for src in ("mates", "part_mates"):
                self.assertEqual(len(cad[src]), 7)
                self.assertTrue(all(row["passed"] for row in cad[src]))
                bad = deepcopy(cad)
                bad[src].pop()
                with self.assertRaisesRegex(ValueError, "rolling"):
                    drive_model.bind(case(), bad)
                bad = deepcopy(cad)
                bad[src][1]["axis_offset_mm"] = 0.1
                with self.assertRaisesRegex(ValueError, "journal"):
                    drive_model.bind(case(), bad)
            bad = deepcopy(cad)
            bad["articles"][0]["mass_kg"] *= 1.01
            with self.assertRaisesRegex(ValueError, "mass mismatch"):
                drive_model.bind(case(), bad)
            for file in solver_records.TABLES["drivetrain"]:
                self.assertEqual(
                    (folder / "screen/normal/sizing" / file).read_bytes(),
                    (folder / "validation/normal/installed" / file).read_bytes(),
                )
            path = folder / "validation/normal/installed/output.json"
            r = load(path)
            r["connections"][0]["traction_ratio"] = 0.1
            dump(path, r)
            manifest = load(out / "manifest.json")
            manifest["files_sha256"][path.relative_to(out).as_posix()] = sha(path)
            dump(out / "manifest.json", manifest)
            with self.assertRaisesRegex(ValueError, "replay mismatch"):
                runcheck.verify(SRC, out)
