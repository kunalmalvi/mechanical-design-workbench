"""Synthetic slide-out cartridge, front stop and top cover. Coordinates in mm."""

import argparse
import json
from pathlib import Path


def fixture():
    import cadquery as cq

    bay = cq.Assembly(name="Cartridge bay")

    def add(name, body, position):
        bay.add(body, name=name, loc=cq.Location(position))

    base = cq.Workplane("XY").box(110, 72, 6).edges("|Z").fillet(5)
    base = (
        base.faces(">Z")
        .workplane()
        .rect(94, 56, forConstruction=True)
        .vertices()
        .hole(6)
    )
    add("Bed", base, (0, 0, -3))
    for y, side in [(-29, "Left"), (29, "Right")]:
        add(side + " rail", cq.Workplane("XY").box(106, 6, 32), (0, y, 16))
    part = cq.Workplane("XY").box(44, 36, 14).edges("|Z").fillet(4)
    part = part.faces(">Z").workplane().pushPoints([(-14, 0), (14, 0)]).hole(8)
    add("Cartridge", part, (0, 0, 9))
    add("Front stop", cq.Workplane("XY").box(5, 46, 20), (40, 0, 10))
    cover = cq.Workplane("XY").box(56, 46, 5).edges("|Z").fillet(3)
    cover = (
        cover.faces(">Z")
        .workplane()
        .pushPoints([(-19, 0), (19, 0)])
        .slot2D(32, 6, 90)
        .cutThruAll()
    )
    add("Cover", cover, (0, 0, 25.5))
    return bay


def plan(report, blocked=False):
    names = {p["names"][-1]: p["id"] for p in report["occurrences"]}
    part, stop, cover, base = (
        names[k] for k in ["Cartridge", "Front stop", "Cover", "Bed"]
    )
    driver = dict(
        envelope=dict(shape="cylinder", at_mm=[0, 0, 16], diameter_mm=12, length_mm=4),
        axis="+Z",
        reach_mm=0,
        seats=[part],
    )
    routes = [
        dict(part=part, axis="+X", tools=[driver]),
        dict(part=part, axis="+Z", tools=[driver]),
        dict(part=stop, axis="+Z", seats=[base], tools=[]),
        dict(part=cover, axis="+Y" if blocked else "+Z", tools=[]),
    ]
    return dict(
        step="bay.step",
        step_sha256=report["step_sha256"],
        register_sha256=report["register_sha256"],
        service=dict(
            basis="Illustrative cartridge replacement, bench layout A",
            targets=[part],
            clearance_mm=1,
            routes=routes,
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--plan", action="store_true")
    args = parser.parse_args()
    root = args.folder
    if args.plan:
        report = json.loads(
            (root / "inspection/result.json").read_text(encoding="utf-8")
        )
        for k in ["service", "blocked"]:
            (root / (k + ".json")).write_text(
                json.dumps(plan(report, k == "blocked"), indent=2), encoding="utf-8"
            )
    else:
        root.mkdir(parents=True, exist_ok=False)
        fixture().export(str(root / "bay.step"))
        (root / "job.json").write_text(
            json.dumps({"step": "bay.step"}), encoding="utf-8"
        )
