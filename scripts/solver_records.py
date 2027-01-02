"""Write solver evidence or compare it in place during read-only replay."""

import importlib
import json
from itertools import islice
from caseio import check
from dfx_common import output

TABLES = {
    "thermal": ["temperatures.csv"],
    "dynamics": ["response.csv", "integration.csv", "peaks.csv", "frequency.csv"],
    "servo": ["frequency.csv", "response.csv"],
    "stepped_beam": ["refinement.csv"],
    "spur": ["gear_geometry.csv", "gear_mesh.csv", "gear_contact.csv", "gear_ratings.csv"],
    "boring": ["boring_passes.csv", "boring_limits.csv", "boring_costs.csv"],
    "drivetrain": [
        "drive_masses.csv", "drive_shafts.csv", "drive_sections.csv", "drive_load_path.csv",
        "drive_mesh.csv", "drive_bearings.csv", "drive_reactions.csv", "drive_connections.csv",
        "drive_limits.csv",
    ],
    "rotor": [
        "rotor_spans.csv",
        "rotor_sections.csv",
        "rotor_keys.csv",
        "rotor_bearings.csv",
        "rotor_speed.csv",
    ],
    "member": [
        "member_checks.csv",
        "member_states.csv",
        "corner_damage.csv",
        "member_cycles.csv",
        "member_fea.csv",
    ],
    "routing": ["routing_operations.csv", "routing_process.csv", "routing_limits.csv"],
    "stack": [],
    "process": ["cycle.csv", "passes.csv", "segments.csv"],
    "wireline": ["transitions.csv", "schedule.csv"],
    "joint": ["joint.csv"],
    "flow": ["flow.npz", "iterations.json", "cells.csv"],
}


class Evidence:
    """Every calculation emits the same tables in generation and replay modes."""

    def __init__(self, folder, *, replay=False):
        self.folder = folder
        self.replay = replay
        self.seen = set()

    def records(self, name, rows):
        self.seen.add(name)
        if self.replay:
            from selected_checks import table

            table(self.folder / name, rows)
        else:
            output(self.folder, name, rows)

    def numeric(self, name, header, data):
        import numpy as np

        self.seen.add(name)
        path = self.folder / name
        check(np.isfinite(data).all(), f"nonfinite result in {name}")
        if not self.replay:
            np.savetxt(path, data, delimiter=",", comments="", header=header)
            return
        # Limit memory even for multi-million entry traces. The writer stores
        # enough significant digits for a lossless float64 round trip.
        with path.open(encoding="utf-8", newline=None) as fp:
            check(fp.readline().rstrip("\n") == header, f"wrong header in {path}")
            for i in range(0, len(data), 2048):
                block = data[i : i + 2048]
                lines = list(islice(fp, len(block)))
                check(len(lines) == len(block), f"truncated trace in {path}")
                observed = np.loadtxt(lines, delimiter=",", comments=None, ndmin=2)
                check(
                    np.array_equal(observed, block),
                    f"trace differs in {path} at rows {i + 2}–{i + len(block) + 1}",
                )
            check(not fp.readline(), f"extra trace rows in {path}")


def verify(solver, params, result, folder):
    """Recalculate with the pinned numerical runtime. Never invoke external CAD or FEA."""
    from runcheck import exact

    check(solver in TABLES, "unsupported solver record")
    module = importlib.import_module(solver)
    evidence = Evidence(folder, replay=True)
    if solver == "flow":
        module.verify(params, folder, result)
        return
    if solver == "thermal":
        expected, header, data = module.compute(params)
        evidence.numeric("temperatures.csv", header, data)
    elif solver == "stack":
        expected = module.solve(params, None, None)
    elif solver == "joint":
        check(params["model"] == "preload", "expected preload analysis")
        expected = module.preload(params, evidence)
    else:
        expected = module.compute(params, evidence)
    expected = json.loads(json.dumps(expected, allow_nan=False, default=lambda v: v.tolist()))
    check(exact(expected, result), solver + " replay mismatch before checks.csv")
    if solver == "member":
        from member_fea import files

        required = files(params["fea"]["elements"]) if "member_fea.csv" in evidence.seen else []
        native = {
            p.name
            for p in folder.iterdir()
            if p.name.startswith(("member_solver.", "tip_", "eigen_"))
        }
        check(native == set(required), "unexpected or missing member solver records")
    for extra in set(TABLES[solver]) - evidence.seen:
        check(not (folder / extra).exists(), f"unexpected solver evidence {extra}")
