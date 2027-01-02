"""Export a synthetic four-solid inspection fixture in mm. No approved shop limits."""

import argparse
import json
from pathlib import Path


def fixture(offset_mm=0.015):
    import cadquery as cq

    body = (
        cq.Workplane("XY")
        .box(110, 64, 14)
        .edges("|Z")
        .fillet(6)
        .faces(">Z")
        .workplane()
        .pushPoints([(-36, 0), (36, 0)])
        .hole(12)
        .faces(">Z")
        .workplane()
        .hole(24)
        .faces(">Z")
        .workplane()
        .pushPoints([(0, 23), (0, -23)])
        .slot2D(58, 8)
        .cutThruAll()
    )
    pin = (
        cq.Workplane("XY").circle(5.97).extrude(20).faces(">Z").workplane().circle(9).extrude(4)
    )
    bush = (
        cq.Workplane("XY")
        .circle(11.95)
        .extrude(14)
        .faces(">Z")
        .workplane()
        .circle(17)
        .extrude(6)
        .faces(">Z")
        .workplane()
        .hole(16)
    )
    locators = cq.Assembly(name="Locators")
    locators.add(pin, name="Left pin", loc=cq.Location((-36, 0, -13)))
    locators.add(pin, name="Right pin", loc=cq.Location((36 + offset_mm, 0, -13)))
    result = cq.Assembly(name="Inspection fixture")
    result.add(body, name="Base plate")
    result.add(locators, name="Locators")
    result.add(bush, name="Guide bush", loc=cq.Location((0, 0, -7)))
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder", type=Path)
    ap.add_argument("--centered", action="store_true", help="use zero offset on the right pin")
    args = ap.parse_args()
    args.folder.mkdir(parents=True, exist_ok=False)
    fixture(0 if args.centered else 0.015).export(str(args.folder / "fixture.step"))
    (args.folder / "job.json").write_text(
        json.dumps({"step": "fixture.step"}), encoding="utf-8"
    )
