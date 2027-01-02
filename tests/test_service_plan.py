"""Independent graph enumeration, distance bounds and placed STEP access."""

from copy import deepcopy
from importlib.util import find_spec
from itertools import permutations
from pathlib import Path
from random import Random
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "assets/cases")]
from caseio import load, dump, sha, execute
import service_bay
import service_plan as sp
import step_assembly


def route(k, *needs, issues=(), unresolved=()):
    return dict(part=k, requires=list(needs), issues=issues, unresolved=unresolved)


class Search(unittest.TestCase):
    def test_fewest_removals_not_input_order(self):
        routes = [
            route("A", "B", "C"),
            route("C"),
            route("B"),
            route("A", "D"),
            route("D"),
        ]
        state, chosen, _ = sp.search(routes, {"A"}, 100)
        self.assertEqual(state, "SEQUENCE_FOUND")
        self.assertEqual([x["part"] for x in chosen], ["D", "A"])

    def test_shared_blocker_and_multiple_targets(self):
        routes = [route("A", "D"), route("B", "D"), route("D")]
        _, chosen, _ = sp.search(routes, {"A", "B"}, 100)
        self.assertEqual([x["part"] for x in chosen], ["D", "A", "B"])

    def test_deadlock_and_fixed_blocker(self):
        for needs in ("A", "Z"):
            state, path, _ = sp.search([route("A", "B"), route("B", needs)], {"A"}, 100)
            self.assertEqual((state, path), ("NO_SEQUENCE", []))

    def test_issue_route_cannot_pass(self):
        self.assertEqual(
            sp.search([route("A", issues=["reach"])], {"A"}, 10)[0], "NO_SEQUENCE"
        )

    def test_state_budget_is_not_infeasibility(self):
        self.assertEqual(
            sp.search([route("A", "B"), route("B")], {"A"}, 1), ("SEARCH_LIMIT", [], 1)
        )

    def test_unresolved_is_never_used_with_obstacle_installed(self):
        routes = [route("A", "B", unresolved=["B"])]
        self.assertEqual(sp.search(routes, {"A"}, 10)[0], "UNRESOLVED")
        _, seq, _ = sp.search(routes + [route("B")], {"A"}, 10)
        self.assertEqual([r["part"] for r in seq], ["B", "A"])

    def test_alternatives_agree_with_independent_permutations(self):
        gen = Random(628)
        keys = "ABCDE"
        for _ in range(150):
            routes = [
                route(a, *(b for b in keys + "Z" if b != a and gen.random() < 0.28))
                for a in keys
                for _ in range(gen.randint(1, 2))
            ]
            targets = set(gen.sample(keys, gen.randint(1, 3)))
            best = None
            for perm in permutations(keys):
                gone = set()
                for k in perm:
                    if not any(
                        r["part"] == k and set(r["requires"]) <= gone for r in routes
                    ):
                        break
                    gone.add(k)
                    if targets <= gone:
                        best = min(len(gone), best or len(gone))
                        break
            status, seq, _ = sp.search(routes, targets, 100)
            self.assertEqual(len(seq) or None, best)
            self.assertEqual(status, "SEQUENCE_FOUND" if best else "NO_SEQUENCE")
            gone = set()
            for r in seq:
                self.assertTrue(set(r["requires"]) <= gone)
                gone.add(r["part"])

    def test_axes_take_trailing_face_outside_every_side(self):
        for key in sp.AXES:
            box = [[-5, 2, 1], [4, 6, 3]]
            world = [[-12, -7, -8], [40, 10, 10]]
            _, end = sp.path_for(dict(axis=key), box, world, 2)
            self.assertEqual(max(sp.box_gaps(box, world, end, end)), 3)

    def test_bad_path(self):
        for offsets in [
            [],
            [[0, 0, 0]],
            [[0, 0, 0], [False, 0, 0]],
            [[1, 0, 0], [2, 0, 0]],
            [[0, 0, 0], [0, 0, 0]],
            [[0, 0, 0], [0, 1]],
            [[0, 0, 0], [0, float("inf"), 0]],
        ]:
            with self.assertRaises(ValueError):
                sp.path_for(dict(path_mm=offsets), None, None, 0)

    def test_step_and_register_both_required(self):
        for key in ["register_sha256", "step_sha256"]:
            job = dict(step="a.step", step_sha256="a", register_sha256="b", service={})
            del job[key]
            with self.assertRaisesRegex(ValueError, "missing"):
                step_assembly.solve(job, None, None)


@unittest.skipUnless(find_spec("cadquery"), "engineering profile")
class Geometry(unittest.TestCase):
    def setUp(self):
        import cadquery as cq

        self.box = lambda x, y=0, z=0, w=2: cq.Solid.makeBox(w, 2, 2, (x, y, z))
        self.bodies = {"P": self.box(0), "F": self.box(8)}
        self.move = dict(part="P", axis="+X", tools=[])
        self.job = dict(
            targets=["P"],
            routes=[self.move],
            basis="Synthetic layout A",
            clearance_mm=1,
        )
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def run_plan(self, collisions=()):
        return sp.evaluate(self.job, self.bodies, collisions, self.root)[0]

    def test_thin_obstacle_away_from_midpoint(self):
        self.bodies.update(F=self.box(7, w=0.02), E=self.box(100, 9))
        result = self.run_plan()
        self.assertEqual(result["status"], "NO_SEQUENCE")
        first = result["segments"][0]
        self.assertGreater(first["evaluations"], 3)
        self.assertLessEqual(first["sample_mm"], 1 + sp.GUARD)
        self.assertLessEqual(first["at_mm"], 8.021)

    def test_adaptive_budget(self):
        self.bodies.update(F=self.box(7, w=0.02), E=self.box(100, 9))
        self.job["max_evaluations"] = 3
        result = self.run_plan()
        self.assertEqual(result["status"], "UNRESOLVED")
        self.assertTrue(result["segments"][0]["unresolved_mm"])
        self.assertFalse(result["installation"])

    def test_dogleg_and_reverse(self):
        del self.move["axis"]
        self.move["path_mm"] = [[0, 0, 0], [0, 6, 0], [16, 6, 0]]
        result = self.run_plan()
        self.assertEqual(result["status"], "SEQUENCE_FOUND")
        self.assertEqual(
            result["installation"][0]["path_mm"], self.move["path_mm"][::-1]
        )
        self.assertEqual(result["governing_segment"]["bound_mm"], 4)

    def test_endpoint_must_clear_full_world(self):
        self.move.pop("axis")
        self.move["path_mm"] = [[0, 0, 0], [-2, 0, 0]]
        result = self.run_plan()
        self.assertFalse(result["sequence"])
        self.assertIn("endpoint", result["routes"][0]["issues"][0])

    def test_gap_guard_strict(self):
        for g, ok in [(1, False), (1.000009, False), (1.00002, True)]:
            self.bodies["F"] = self.box(8, y=2 + g)
            self.assertEqual(bool(self.run_plan()["sequence"]), ok)

    def test_named_seat_only_in_opening_direction(self):
        self.bodies["F"] = self.box(-2)
        self.assertFalse(self.run_plan()["removals"])
        self.move["seats"] = ["F"]
        r = self.run_plan()
        self.assertEqual(r["seat_releases"], 1)
        self.assertIsNone(r["governing_segment"])
        for axis in ["+Y", "-X"]:
            self.move["axis"] = axis
            self.assertFalse(self.run_plan()["removals"])

    def test_seat_waiver_is_first_segment_only(self):
        self.bodies["F"] = self.box(-2)
        self.move.pop("axis")
        self.move.update(path_mm=[[0, 0, 0], [3, 0, 0], [-8, 0, 0]], seats=["F"])
        r = self.run_plan()
        self.assertEqual(r["segments"][1]["status"], "VIOLATION")
        self.assertFalse(r["installation"])

    def test_tool_must_reach_serviced_body(self):
        self.move["axis"] = "+Z"
        self.move["tools"] = [
            dict(
                axis="+Z",
                reach_mm=1,
                envelope=dict(shape="box", at_mm=[0, 0, 4], size_mm=[2, 2, 2]),
            )
        ]
        r = self.run_plan()
        self.assertIn("reach", r["routes"][0]["issues"][0])
        self.move["tools"][0]["reach_mm"] = 2
        self.assertTrue(self.run_plan()["sequence"])

    def test_nested_tool_does_not_escape(self):
        self.move.update(
            axis="+Z",
            tools=[
                dict(
                    axis="+Z",
                    reach_mm=1,
                    seats=["P"],
                    envelope=dict(
                        shape="box", at_mm=[0.4, 0.4, 0.4], size_mm=[1, 1, 1]
                    ),
                )
            ],
        )
        r = self.run_plan()
        self.assertEqual(r["segments"][0]["method"], "initial_overlap")
        self.assertFalse(r["sequence"])

    def test_tool_alone_requires_prior_removal(self):
        self.bodies.update(B=self.box(0, 0, 7))
        self.move.update(
            axis="-X",
            tools=[
                dict(
                    axis="+Z",
                    seats=["P"],
                    reach_mm=0,
                    envelope=dict(
                        shape="cylinder", at_mm=[1, 1, 2], length_mm=2, diameter_mm=1
                    ),
                )
            ],
        )
        self.assertFalse(self.run_plan()["sequence"])
        self.job["routes"].append(dict(part="B", axis="+Z", tools=[]))
        r = self.run_plan()
        self.assertEqual(r["removals"], ["B", "P"])
        self.assertEqual(
            [x["action"] for x in r["installation"]],
            ["install", "approach", "withdraw", "install"],
        )
        for forward, rev in zip(
            r["sequence"], reversed(r["installation"]), strict=True
        ):
            self.assertEqual(forward["path_mm"][::-1], rev["path_mm"])
            self.assertEqual(forward["absent"], rev["absent"])

    def test_explicit_precedence_changes_order(self):
        self.bodies["Q"] = self.box(0, 8)
        self.move.update(axis="+Z", after=["Q"])
        self.job["routes"].append(dict(part="Q", axis="+Z", tools=[]))
        self.assertEqual(self.run_plan()["removals"], ["Q", "P"])

    def test_no_plan_on_installed_interference(self):
        self.move["axis"] = "-X"
        r = self.run_plan(["L0001"])
        self.assertEqual(r["status"], "INTERFERENCE")
        self.assertFalse(r["sequence"])

    def test_no_implicit_fixed_tool_or_target_assumptions(self):
        base = deepcopy(self.job)
        for edits in [
            dict(clearance_mm=-1),
            dict(targets=["P", "P"]),
            dict(targets=["F"]),
            dict(max_states=True),
            dict(basis="TBD"),
            dict(routes=[dict(part="P", axis="+Z")]),
            dict(routes=[self.move, dict(self.move, part="F")]),
        ]:
            self.job = dict(base, **edits)
            with self.assertRaises(ValueError):
                self.run_plan()

    def test_unknown_controls_and_self_dependencies_rejected(self):
        for changes in [
            dict(axis="X"),
            dict(after=["P"]),
            dict(seats=["P"]),
            dict(seats=["Q"]),
            dict(path_mm=[[0, 0, 0], [1, 0, 0]]),
            dict(tools=[{}]),
            dict(skip=["F"]),
        ]:
            self.job["routes"] = [dict(self.move, **changes)]
            with self.assertRaises(ValueError):
                self.run_plan()

    def test_bay_replay_and_evidence_tampering(self):
        service_bay.fixture().export(str(self.root / "bay.step"))
        job = self.root / "input.json"
        dump(job, dict(step="bay.step"))
        review = load(execute(step_assembly.solve, job, self.root / "static"))
        cfg = service_bay.plan(review)
        cfg["service"]["basis"] = "Bench </script><p>test"
        dump(job, cfg)
        out = self.root / "access"
        r = load(execute(step_assembly.solve, job, out))
        plan = r["service"]
        self.assertEqual(plan["additional_removals"], ["P006"])
        self.assertEqual(plan["governing_segment"]["bound_mm"], 2)
        self.assertEqual(plan["seat_releases"], 1)
        self.assertEqual(plan["sequence"][-1]["travel_mm"], 32)
        self.assertTrue(
            all(t["status"] == "CLEAR" for t in plan["segments"] if t["in_sequence"])
        )
        self.assertNotIn(
            "</script><p>test", (out / "report.html").read_text(encoding="utf-8")
        )
        receipt = sha(out / "manifest.json")
        self.assertEqual(step_assembly.verify(job, out, receipt), r)
        (out / "installation.csv").write_text("changed")
        with self.assertRaisesRegex(ValueError, "changed report"):
            step_assembly.verify(job, out, receipt)

    def test_bay_rejected_and_stale_geometry(self):
        service_bay.fixture().export(str(self.root / "bay.step"))
        job = self.root / "input.json"
        dump(job, dict(step="bay.step"))
        review = load(execute(step_assembly.solve, job, self.root / "static"))
        cfg = service_bay.plan(review, blocked=True)
        dump(job, cfg)
        out = self.root / "blocked"
        r = load(execute(step_assembly.solve, job, out))
        self.assertEqual(r["status"], "NO_SEQUENCE")
        self.assertEqual(r["service"]["routes"][-1]["fixed_blockers"], ["P003"])
        self.assertFalse((out / "installation.csv").exists())
        dump(job, dict(cfg, search_mm=0.1))
        with self.assertRaisesRegex(ValueError, "register changed"):
            execute(step_assembly.solve, job, self.root / "stale")
