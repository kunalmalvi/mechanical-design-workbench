"""Boundary and record-integrity regressions with analytical reference cases."""

import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import dump, execute, load, sha
import convergence, design, dynamics, engineering_math, process, runcheck, stack, thermal

CASES = ROOT / "assets/cases"


def network():
    return dict(
        nodes=["source", "sink"],
        ambient_C=0,
        initial_C=[100, 0],
        capacitance_J_K=[1, 1],
        ambient_W_K=[1, 1],
        links=[["source", "sink", 1]],
        phases=[dict(duration_s=4, heat_W=[0, 0])],
        points_per_phase=2,
    )


def offset():
    c = load(CASES / "design-thermal.json")
    c.update(
        parameters={"trim": ["mm", 2, 1]},
        constants={"base": [1, "mm"]},
        loads={"cold": {"shift": [0, "mm"]}, "hot": {"shift": [1, "mm"]}},
        screen=dict(
            requirements=[
                dict(id="maximum", expr="base + shift*1e-18", unit="mm", op="<=", limit=2)
            ]
        ),
        objectives=[dict(id="width", expr="base + trim*1e-18", unit="mm", sense="min")],
    )
    return c


def oscillation():
    return dict(
        M_kg=[[1]],
        C_Ns_m=[[0]],
        K_N_m=[[4]],
        x0_m=[1],
        v0_m_s=[0],
        forces_s_N=[[0, 0], [1, 0]],
        samples=16,
    )


class Core(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.src = self.root / "spec.json"
        self.out = self.root / "study"

    def study(self, c):
        dump(self.src, c)
        execute(design.solve, self.src, self.out)
        return runcheck.verify(self.src, self.out, details=True)["details"]

    def test_decimal_demand_strictly_over_limit(self):
        for expr in ("base + 1e-18 * base", "1.000000000000000001 * base"):
            with self.subTest(expr=expr):
                c = offset()
                c["screen"]["requirements"][0].update(expr=expr, limit=1)
                # This fixed expression intentionally omits shift. First verify
                # the stale duty is caught, then isolate the arithmetic test.
                with self.assertRaisesRegex(ValueError, "DISCONNECTED_LOAD"):
                    design.acceptance.require_clear(c)
                c["loads"] = {"fixed": {}}
                self.out = self.root / str(len(expr))
                self.study(c)
                self.assertEqual(load(self.out / "result.json")["status"], "NO_FEASIBLE_OPTION")
                row = runcheck.rows(self.out / "search/D0001/screen/checks.csv")[0]
                self.assertEqual(float(row["margin"]), -1e-18)
                self.assertEqual(row["actual"], "1.000000000000000001")

    def test_decimal_ranking_and_governing_load(self):
        details = self.study(offset())
        result = load(self.out / "result.json")
        self.assertEqual(result["selected"]["id"], "D0002")
        self.assertEqual(result["screen_frontier"], ["D0002"])
        self.assertEqual(details["governing"][0]["loads"], ["hot"])

    def test_signed_stack_at_boundary(self):
        def term(name, v, k):
            return dict(name=name, coefficient=k, nominal_mm=v, lower_mm=v, upper_mm=v)

        for sign in (1, -1):
            terms = [term("base", 1, sign), term("shim", 1e-18, sign)]
            r = stack.solve(dict(terms=terms, limits_mm=[-1, 1]), None, None)
            self.assertFalse(r["inside_limits"])
            self.assertEqual(r["minimum_margin_mm"], -1e-18)
            terms[1]["coefficient"] *= -1
            self.assertTrue(
                stack.solve(dict(terms=terms, limits_mm=[-1, 1]), None, None)["inside_limits"]
            )

    def test_dimensioned_nested_inputs(self):
        env = {"mass": engineering_math.qty(1, "kg")}
        wrong = {"calc": "mass", "unit": "kg"}
        with self.assertRaises(ValueError):
            engineering_math.resolve({"links": [["a", "b", wrong]]}, env)
        for key in ("reference", "abs_tol", "reference_abs_tol", "rel_tol", "max_estimated_error"):
            c = load(CASES / "flow.json")
            c["metrics"][0][key] = wrong
            with self.subTest(key=key), self.assertRaises(ValueError):
                design.analysis_inputs(
                    dict(id="mesh", solver="convergence", case=c, read={}), env, None
                )

    def test_nonnumeric_matrices(self):
        for bad in (True, "1"):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                dynamics.solve(oscillation() | dict(M_kg=[[bad]]), self.root, None)

    def test_near_threshold_draw_pass(self):
        p = dict(
            mean_flow_MPa=500,
            exit_flow_MPa=600,
            half_angle_deg=8,
            mu=0.04,
            redundant_factor=1.1,
            back_MPa=0,
            efficiency=0.9,
        )
        d = dict(
            model="drawing", entry_mm=10, exit_mm=9, final_m_s=1, reduction_limit=0.19, passes=[p]
        )
        self.assertEqual(process.solve(d, self.root, None)["pass_count"], 1)
        d["exit_mm"] = 8.9999999999999
        self.assertEqual(process.solve(d, self.root, None)["pass_count"], 2)

    def test_long_time_constant_periodic(self):
        for capacity in (1e14, 1e18):
            c = dict(
                nodes=["oil"],
                ambient_C=20,
                capacitance_J_K=[capacity],
                ambient_W_K=[1],
                links=[],
                phases=[dict(duration_s=1, heat_W=[100])],
            )
            with self.subTest(capacity=capacity):
                r = thermal.solve(c, self.root, None)
                self.assertAlmostEqual(r["initial_C"][0], 120, places=10)
                self.assertAlmostEqual(r["heat_to_ambient_J"], 100, places=9)
                self.assertAlmostEqual(r["cycle_storage_change_J"], 0, places=9)

    def test_intersample_transfer_and_energy(self):
        c = network()
        exact = 100 / (3 * math.sqrt(3))
        coarse = thermal.solve(c, self.root, None)
        self.assertLess(coarse["sampled_peak_C"][1], exact / 2)
        previous = math.inf
        for m in (2, 16, 4096):
            r = thermal.solve(c | dict(points_per_phase=m), self.root, None)
            upper = r["peak_upper_bound_C"][1]
            self.assertLess(upper, previous)
            self.assertGreaterEqual(upper, exact)
            previous = upper
            self.assertLess(r["max_abs_energy_balance_J"], 1e-10)
            self.assertAlmostEqual(r["heat_to_ambient_J"], 100 * (1 - math.exp(-4)), places=10)
        self.assertLess(previous - exact, 0.04)

    def test_rehashed_rejected_thermal_trace(self):
        self.study(load(CASES / "design-thermal.json"))
        loc = self.out / "search/D0001/screen/hot/thermalCycle"
        manifest = self.out / "manifest.json"
        m = load(manifest)
        for name in ("temperatures.csv", "output.json"):
            p = loc / name
            original = p.read_bytes()
            if name.endswith("csv"):
                lines = p.read_text().splitlines()
                lines[2] = lines[2].split(",")[0] + ",0"
                p.write_text("\n".join(lines) + "\n")
            else:
                dump(p, load(p) | dict(mean_power_W=0))
            key = p.relative_to(self.out).as_posix()
            dump(manifest, m | dict(files_sha256=m["files_sha256"] | {key: sha(p)}))
            with self.subTest(name=name), self.assertRaises(ValueError):
                runcheck.verify(self.src, self.out)
            p.write_bytes(original)
        dump(manifest, m)
        runcheck.verify(self.src, self.out)

    def test_flow_field_and_cell_replay(self):
        c = load(CASES / "flow.json")
        convergence.study(c, self.root, self.root)
        folder = self.root / "grid_02"
        field = folder / "flow.npz"
        with np.load(field, allow_pickle=False) as archive:
            data = dict(archive)
        with patch("flow.spsolve", side_effect=AssertionError("unexpected solve")):
            convergence.study(c, self.root, self.root, replay=True)
            for key in ("p_Pa", "u_left_m_s", "v_bottom_m_s", "div_s_inv", "fluid", "x_m"):
                changed = data[key].copy()
                changed[1, 1] = False if key == "fluid" else changed[1, 1] + 0.25
                np.savez_compressed(field, **(data | {key: changed}))
                with self.subTest(key=key), self.assertRaises(ValueError):
                    convergence.study(c, self.root, self.root, replay=True)
            np.savez_compressed(field, **data)
            cells = folder / "cells.csv"
            cells.write_text(cells.read_text().replace("x_m,", "y_m,"))
            with self.assertRaises(ValueError):
                convergence.study(c, self.root, self.root, replay=True)

    def test_cylinder_true_decimal_travel(self):
        phases = [
            dict(
                name=str(i),
                direction="extend" if i < 2 else "retract",
                travel_mm=v,
                duration_s=1,
                supply_MPa=5,
                return_MPa=0,
                seal_N=5,
                required_N=10,
            )
            for i, v in enumerate([0.1, 0.2, 0.3])
        ]
        c = dict(
            model="cylinder",
            bore_mm=10,
            rod_mm=5,
            stroke_mm=0.3,
            pump_efficiency=0.8,
            phases=phases,
        )
        process.solve(c, self.root, None)
        for i in (1, 2):
            with self.subTest(i=i), self.assertRaises(ValueError):
                process.solve(
                    c
                    | dict(
                        phases=[
                            s | dict(travel_mm=s["travel_mm"] + 1e-10) if i == j else s
                            for j, s in enumerate(phases)
                        ]
                    ),
                    self.root,
                    None,
                )

    def test_profile_for_native_adapters(self):
        import workbench

        for solver, params in (("joint", dict(model="contact")), ("cam", {})):
            with self.subTest(solver=solver):
                c = offset()
                c["screen"]["analyses"] = [dict(id="method", solver=solver, case=params, read={})]
                directory = self.root / "inputs" / solver
                directory.mkdir(parents=True)
                dump(directory / "case.json", c)
                self.assertEqual(workbench.plan(self.root, solver)["profile"], "engineering")

    def test_replay_companion_tables_and_unread_results(self):
        specs = [
            (
                "stack",
                dict(
                    terms=[
                        dict(
                            name="g",
                            coefficient=1,
                            nominal_mm=2,
                            lower_mm=1,
                            upper_mm=3,
                            mean_mm=2,
                            sigma_mm=0.2,
                        )
                    ],
                    limits_mm=[1, 3],
                ),
                None,
            ),
            ("dynamics", oscillation(), "response.csv"),
            ("flow", load(CASES / "flow.json")["model"], "cells.csv"),
            ("joint", load(CASES / "preload.json"), "joint.csv"),
            ("wireline", load(CASES / "wireline.json"), "transitions.csv"),
            (
                "process",
                dict(
                    model="screw",
                    lead_mm=2,
                    travel_speed_mm_s=20,
                    translating_kg=2,
                    acceleration_mm_s2=500,
                    ratio=3,
                    motor_inertia_kg_m2=1e-4,
                    external_N=100,
                    screw_inertia_kg_m2=1e-4,
                    screw_efficiency=0.8,
                    gear_efficiency=0.9,
                ),
                None,
            ),
            (
                "stepped_beam",
                dict(
                    span_mm=300,
                    center_length_mm=200,
                    load_width_mm=100,
                    end_diameter_mm=20,
                    center_diameter_mm=30,
                    E_MPa=200000,
                    density_kg_m3=7800,
                    force_N=500,
                ),
                "refinement.csv",
            ),
            (
                "servo",
                dict(
                    mass_kg=1,
                    drag_Ns_m=5,
                    stiffness_N_m=5,
                    kp_N_m=50,
                    kd_Ns_m=4,
                    ki_N_ms=1,
                    force_limit_N=30,
                    dt_s=0.01,
                    duration_s=1,
                    step_m=0.01,
                    band_m=0.0005,
                ),
                "frequency.csv",
            ),
        ]
        for name, params, filename in specs:
            with self.subTest(name=name):
                loc = self.root / name
                r = design.Generate({}).analysis(name, params, loc, None)

                def verify():
                    v = runcheck.Replay()
                    v.directory(self.root)
                    v.analysis(name, params, loc, None)

                verify()
                dump(loc / "output.json", r | dict(unexpected=0))
                with self.subTest(fault="result"), self.assertRaises(ValueError):
                    verify()
                dump(loc / "output.json", r)
                if filename:
                    (loc / filename).write_text("truncated\n")
                    with self.subTest(fault="trace"), self.assertRaises(ValueError):
                        verify()
