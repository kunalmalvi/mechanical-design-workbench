"""Bounds, component equations, cost propagation and independent verification of retained evidence."""

import csv
import importlib.util
import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import component, convergence, design, design_audit, route, runcheck, variation
from caseio import dump, execute, load, sha

CASES = ROOT / "assets/cases"


def stack(expr="x", **limits):
    return dict(
        basis="Two-sided drawing limits",
        inputs=dict(x=dict(unit="mm", nominal=0, low=-1, high=1)),
        responses=[dict(id="gap", expr=expr, unit="mm", **limits)],
    )


def sample(case):
    case["sampling"] = dict(
        distribution="independent_uniform", seed=87, samples=100, confidence=0.95
    )
    return variation.solve(case, None, None)


def check_part(kind, **spec):
    return component.solve(
        dict(kind=kind, factor=2, basis="Unit test", **spec), None, None
    )


def process(kind, **spec):
    return dict(
        kind=kind,
        id=kind,
        basis="Trial process",
        after=[],
        setup_cost=10,
        cycle_s=60,
        rate_per_h=120,
        consumables=1,
        yield_ratio=1,
        **spec,
    )


def price(*ops):
    return route.solve(
        dict(
            basis="Trial lot",
            currency="INR",
            good_units=80,
            stock_cost=4,
            operations=list(ops),
        ),
        None,
        None,
    )


class Robustness(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.out = self.folder / "run"

    def study(self, name):
        self.src = CASES / f"design-{name}.json"
        execute(design.solve, self.src, self.out)
        return runcheck.verify(self.src, self.out, details=True)

    def edited(self, path, before, after):
        p = self.out / path
        raw = p.read_bytes()
        self.assertIn(before, raw)
        p.write_bytes(raw.replace(before, after, 1))
        manifest = self.out / "manifest.json"
        m = load(manifest)
        m["files_sha256"][path] = sha(p)
        dump(manifest, m)
        with self.assertRaises(ValueError):
            runcheck.verify(self.src, self.out, details=True)

    def test_mixed_scale_inclusive(self):
        c = stack("x-y", min=0.8, max=1.2)
        c["inputs"] = dict(
            x=dict(unit="mm", nominal=2.9, low=2.8, high=3),
            y=dict(unit="um", nominal=1900, low=1800, high=2000),
        )
        r = variation.solve(c, None, None)["responses"]["gap"]
        self.assertEqual(
            (r["lower"], r["upper"], r["margin"], r["passed"]), (0.8, 1.2, 0, True)
        )
        c["responses"][0]["min"] = math.nextafter(0.8, 1)
        self.assertEqual(variation.solve(c, None, None)["verification_failures"], 1)

    def test_nonmonotone_interval(self):
        c = stack("(-x)**2", min=0)
        c["responses"][0]["unit"] = "mm2"
        c["responses"].append(dict(id="distance", expr="abs(-x)", unit="mm", max=1))
        r = sample(c)
        for v in r["responses"].values():
            self.assertEqual(
                (v["lower"], v["upper"], v["largest_span_input"]), (0, 1, "x")
            )

    def test_dependent_bounds_override_sampling(self):
        r = sample(stack("x-x", max=0))
        self.assertEqual(r["pass_ratio"], 1)
        self.assertAlmostEqual(r["lower_pass_ratio"], 0.05**0.01, places=12)
        self.assertEqual(r["responses"]["gap"]["upper"], 2)
        self.assertEqual(r["verification_failures"], 1)

    def test_sampling_joint_and_repeatable(self):
        c = stack(max=0)
        c["responses"].append(dict(id="reverse", expr="x", unit="mm", min=0))
        r = sample(c)
        self.assertEqual(r, sample(c))
        self.assertEqual(sum(s["outside"] for s in r["responses"].values()), 100)
        self.assertEqual((r["pass_ratio"], r["lower_pass_ratio"]), (0, 0))

    def test_invalid_variation(self):
        for expr in [
            "x/x",
            "x+1",
            "x**0",
            "x**-1",
            "round(x)",
            "x.real",
            "x**2",
            "x//2",
        ]:
            with self.subTest(expr=expr), self.assertRaises(ValueError):
                sample(stack(expr, max=1))
        c = stack(max=1)
        sample(c)
        c["sampling"]["distribution"] = "normal"
        with self.assertRaises(ValueError):
            variation.solve(c, None, None)
        with self.assertRaises(ValueError):
            sample(stack("x", min=4, max=2))

    def test_wrong_input_units(self):
        c = stack(max=1)
        c["inputs"]["x"]["nominal"] = dict(calc="1", unit="m")
        with self.assertRaisesRegex(ValueError, "variation input"):
            design.analysis_inputs(
                dict(id="limits", solver="variation", case=c, read={}), {}, None
            )
        op = process("inspect")
        op["rate_per_h"] = dict(calc="1", unit="USD/h")
        with self.assertRaisesRegex(ValueError, "route cost"):
            design.analysis_inputs(
                dict(
                    id="process",
                    solver="route",
                    case=dict(currency="INR", operations=[op]),
                    read={},
                ),
                {},
                None,
            )

    def test_rotating_shaft(self):
        r = check_part(
            "rotating_shaft",
            diameter_mm=10,
            bending_Nmm=math.pi * 100000 / 32,
            torque_Nmm=-math.pi * 30000 / 16,
            Kt=1.5,
            Kf=1.2,
            Kts=1,
            endurance_MPa=250,
            yield_MPa=400,
            ultimate_MPa=500,
        )
        self.assertAlmostEqual(
            r["fatigue_ratio"], 2 * (120 / 250 + 30 * math.sqrt(3) / 500)
        )
        self.assertAlmostEqual(r["yield_ratio"], math.sqrt(150**2 + 2700) / 200)
        self.assertEqual(r["failed"], ["fatigue_ratio"])

    def test_spring_and_solid_height(self):
        c = dict(
            wire_mm=2,
            mean_diameter_mm=10,
            active_turns=8,
            G_MPa=80000,
            free_mm=30,
            solid_mm=20,
            reserve_mm=2,
            force_N=180,
            allowable_MPa=2000,
        )
        r = check_part("compression_spring", **c)
        self.assertEqual(
            (r["rate_N_mm"], r["deflection_mm"], r["remaining_mm"]), (20, 9, -1)
        )
        self.assertAlmostEqual(r["shear_MPa"], (19 / 16 + 0.615 / 5) * 1800 / math.pi)
        self.assertIn("travel_ratio", r["failed"])
        c["solid_mm"] = 15
        with self.assertRaises(ValueError):
            check_part("compression_spring", **c)

    def test_inelastic_column_held(self):
        r = check_part(
            "elastic_column",
            E_MPa=200000,
            area_mm2=100,
            inertia_mm4=1000,
            length_mm=100,
            effective_factor=1,
            compression_N=100,
            proportional_MPa=200,
        )
        self.assertAlmostEqual(r["critical_N"], math.pi**2 * 20000)
        self.assertEqual(r["failed"], ["elastic_range_ratio"])

    def test_wear_and_weld(self):
        wear = check_part(
            "sliding_wear",
            coefficient=1e-5,
            normal_N=1000,
            sliding_m=2000,
            hardness_MPa=2000,
            area_mm2=100,
            allowance_mm=0.2,
        )
        self.assertAlmostEqual(wear["volume_mm3"], 10)
        self.assertAlmostEqual(wear["wear_ratio"], 1)
        weld = check_part(
            "fillet_weld",
            leg_mm=4,
            effective_length_mm=50,
            shear_N=10000,
            allowable_MPa=120,
        )
        self.assertAlmostEqual(weld["shear_MPa"], 50 * math.sqrt(2))
        self.assertEqual(weld["failed"], ["stress_ratio"])

    def test_route_scrap_and_precedence(self):
        first = process(
            "machine",
            stock_mm=11,
            finished_mm=10,
            minimum_cleanup_mm=1,
            projection_mm=20,
            usable_reach_mm=20,
        )
        last = process("inspect")
        first["yield_ratio"], last["yield_ratio"] = 0.5, 0.8
        last["after"] = ["machine"]
        r = price(first, last)
        self.assertEqual(r["total_cost"], 20 + 3 * (200 + 100) + 4 * 200)
        self.assertEqual(r["expected_starts"], 200)
        self.assertFalse(r["failed"])
        with self.assertRaises(ValueError):
            price(last, first)
        first["yield_ratio"] = 0
        with self.assertRaises(ValueError):
            price(first)

    def test_bend_shrink_and_access(self):
        bend = process(
            "bend",
            tangent_mm=50,
            thickness_mm=2,
            inner_mm=2,
            angle_deg=90,
            k_factor=0.5,
            min_radius_mm=2,
            max_blank_mm=55,
        )
        weld = process(
            "weld",
            before_mm=51,
            shrink_min_mm=0.9,
            shrink_max_mm=1.1,
            desired_min_mm=49.9,
            desired_max_mm=50.1,
        )
        tool = process("assemble", tool_mm=10, opening_mm=11, clearance_mm=0.5)
        r = price(bend, weld, tool)
        self.assertAlmostEqual(r["operations"][0]["blank_mm"], 50 + 1.5 * math.pi)
        self.assertFalse(r["failed"])
        bend["min_radius_mm"], weld["desired_min_mm"], tool["opening_mm"] = 3, 50, 10.9
        self.assertEqual(price(bend, weld, tool)["verification_failures"], 3)

    def test_spring_fallback_and_edited_capacity(self):
        receipt = self.study("spring")
        self.assertEqual(receipt["selected"], "D0002")
        self.assertEqual(receipt["details"]["search"]["rejected_at"]["validation"], 1)
        chosen = "search/D0002/screen/full/spring/"
        self.assertAlmostEqual(
            load(self.out / chosen / "output.json")["deflection_mm"],
            45 * 64 * 12**3 / (79000 * 16),
        )
        self.edited(chosen + "capacity.csv", b"True", b"False")

    def test_verification_plan_replayed(self):
        self.assertEqual(self.study("bearing")["selected"], "D0003")
        self.edited("verification-plan.csv", b"UNREVIEWED", b"APPROVED")

    def test_no_feasible_variation(self):
        c = load(CASES / "design-spring.json")
        c["parameters"]["wire"] = ["mm", 1.8]
        src = self.folder / "case.json"
        dump(src, c)
        execute(design.solve, src, self.out)
        self.assertIsNone(runcheck.verify(src, self.out, details=True)["selected"])
        self.assertIn(
            "UNREVIEWED",
            (self.out / "verification-plan.csv").read_text(encoding="utf-8-sig"),
        )

    def test_three_recorded_studies(self):
        import workbench

        for key, selected in (
            ("spring", "D0002"),
            ("brace", "D0004"),
            ("bearing", "D0003"),
        ):
            with self.subTest(key=key):
                plan = workbench.seed(self.folder, key, key)
                receipt = workbench.solve(self.folder, key, plan["input_sha256"])
                self.assertEqual(receipt["selected"], selected)
                checks = load(
                    (self.folder / receipt["entry"]).parent / "review/summary.json"
                )["checks"]
                self.assertEqual(len(checks), 2)
                self.assertTrue(all(row["passed"] for row in checks))
                workbench.inspect(
                    self.folder, key, receipt["run_id"], receipt["record_sha256"]
                )

    def test_trend_eligibility(self):
        for data, why in [
            ([1, 1, 1], "FLAT"),
            ([1, 2, 2], "PLATEAU"),
            ([2, 1, 1.5], "OSCILLATORY"),
            ([2, 3, 4], "NONCONTRACTING"),
        ]:
            trend = convergence.trend(data, 2)
            self.assertEqual(trend["trend"], why)
            self.assertIsNone(trend["estimated_error"])
        self.assertIsNone(convergence.trend([5, 2, 1.25])["observed_order"])
        self.assertAlmostEqual(convergence.trend([5, 2, 1.25], 2)["extrapolated"], 1)

    def test_channel_order_and_replay(self):
        r = self.study("channel")
        self.assertEqual(r["selected"], "D0003")
        mesh = "search/D0003/validation/cold/mesh/"
        trend = load(self.out / mesh / "output.json")["trends"]["bulk_velocity_m_s"]
        self.assertAlmostEqual(trend["observed_order"], 2, places=6)
        self.assertAlmostEqual(
            trend["extrapolated"], 1.2 * 0.01**2 / (12 * 0.022 * 0.04), places=10
        )
        with patch("flow.solve", side_effect=AssertionError("reran CFD")):
            runcheck.verify(self.src, self.out, pin=r["manifest_sha256"])
            self.edited(mesh + "grid_03/parameters.json", b'"ny": 48', b'"ny": 47')

    def test_error_limit_blocks_selection(self):
        c = load(CASES / "design-channel.json")
        c["parameters"]["height"] = ["mm", 10]
        c["validation"]["analyses"][0]["case"]["metrics"][0]["max_estimated_error"] = (
            1e-10
        )
        src = self.folder / "case.json"
        dump(src, c)
        execute(design.solve, src, self.out)
        self.assertIsNone(runcheck.verify(src, self.out)["selected"])
        self.assertIn(
            "extrapolation",
            (self.out / "candidates.csv").read_text(encoding="utf-8-sig"),
        )

    @unittest.skipUnless(importlib.util.find_spec("cadquery"), "CAD profile")
    def test_solid_boundary_drift(self):
        import cadquery as cq

        cq.Solid.makeBox(60, 10, 10).exportStep(str(self.folder / "bar.step"))
        spec = load(CASES / "bar.json")
        spec["boundary_limits"] = dict(area_ratio=0.001, centroid_mm=0.001)
        self.out.mkdir()
        r = convergence.solve(spec, self.out, self.folder)
        self.assertFalse(r["failed"])
        self.assertEqual(len(r["boundary_drift"]), 12)
        self.assertEqual(convergence.study(spec, self.out, self.folder, replay=True), r)
        p = self.out / "grid_03/boundaries.json"
        evidence = load(p)
        evidence[0]["centroid_mm"][0] += 1
        dump(p, evidence)
        with self.assertRaisesRegex(ValueError, "boundary_drift.csv"):
            convergence.study(spec, self.out, self.folder, replay=True)

    def test_calibration_holdout(self):
        self.study("thermal")
        c = load(self.src)
        keys = "machine revision component component_revision configuration".split()
        audit = {k: c[k] for k in keys}
        audit.update(
            origin="exercise",
            basis="Calibration exercise",
            current="run",
            measurements_csv="observations.csv",
            calibration=dict(
                basis="Assume fixed offset", fit_loads={"hotspot": ["shop"]}
            ),
            limits=[],
        )
        with (self.out / "requirements.csv").open(encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        with (self.folder / "observations.csv").open(
            "w", encoding="utf-8", newline=""
        ) as f:
            w = csv.writer(f)
            w.writerow(
                keys + "load id unit observed uncertainty instrument record".split()
            )
            for r in rows:
                load_id = r["load"]
                audit["limits"].append(
                    dict(load=load_id, id="hotspot", unit="degC", max_error=0.21)
                )
                w.writerow(
                    [c[k] for k in keys]
                    + [
                        load_id,
                        "hotspot",
                        "degC",
                        float(r["actual"]) + (2 if load_id == "shop" else 2.1),
                        0.05,
                        "exercise",
                        load_id,
                    ]
                )
        dest = self.folder / "compare"
        dest.mkdir()
        r = design_audit.solve(audit, dest, self.folder)
        stat = r["calibration"][0]
        self.assertAlmostEqual(stat["raw_rmse"], 2.1)
        self.assertAlmostEqual(stat["corrected_rmse"], 0.1)
        self.assertEqual(
            (r["raw_failed_count"], r["holdout_failed_count"], r["status"]),
            (2, 0, "REVIEW_REQUIRED"),
        )
        with (dest / "holdout.csv").open(encoding="utf-8-sig") as f:
            self.assertAlmostEqual(float(next(csv.DictReader(f))["bound"]), 0.2)

    def test_calibration_separation_and_uncertainty(self):
        spec = dict(basis="Offset", fit_loads={"peak": ["cold"]})
        a = dict(
            id="peak",
            predicted=5,
            observed=6,
            allowed=0.2,
            load="cold",
            record="A",
            unit="mm",
            uncertainty=0.1,
        )
        b = dict(a, load="hot", record="B")
        self.assertTrue(design_audit.calibration(spec, [a, b])[1][0]["passed"])
        b["uncertainty"] = 0.1001
        self.assertFalse(design_audit.calibration(spec, [a, b])[1][0]["passed"])
        for data in [[a], [b], [a, dict(b, record="A")]]:
            with self.assertRaises(ValueError):
                design_audit.calibration(spec, data)

    def test_brief_shares_units_without_relabeling_seed(self):
        from intake import brief

        text = (
            "Fit 2.50 ±0.04 mm or 2.54+/-0.04 mm for 5, 6 and 9 INR. "
            "Estimate joint yield from 4096 samples, seed 41 and 95% confidence."
        )
        result = brief(text)
        values = result["quantities"]
        self.assertEqual(
            [(v["value_text"], v["unit"]) for v in values],
            [
                ("2.50", "mm"),
                ("0.04", "mm"),
                ("2.54", "mm"),
                ("0.04", "mm"),
                ("5", "INR"),
                ("6", "INR"),
                ("9", "INR"),
                ("4096", "samples"),
                ("41", "seed"),
                ("95", "%"),
            ],
        )
        for i in (1, 3):
            self.assertEqual(values[i]["operator"], "±")
        for row in values:
            self.assertEqual(row["source"], text[slice(*row["span"])])
        self.assertFalse(result["approved"])
        domains = {s["domain"] for s in result["disciplines"]}
        self.assertIn("variation", domains)
        self.assertNotIn("joints", domains)
        self.assertNotIn("production", domains)
        self.assertEqual(
            [v["unit"] for v in brief("seed=41, 95% confidence")["quantities"]],
            ["seed", "%"],
        )
        self.assertEqual(
            [v["value_text"] for v in brief("Part 34 and 10 mm")["quantities"]], ["10"]
        )
