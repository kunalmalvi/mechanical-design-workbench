"""Single cylindrical bend from tangent lengths. Build formed and developed solids in millimetres."""

import math
import cadquery as cq
import ezdxf
from cad import verify
from caseio import fields, check, scalar, run
from cutcheck import inspect
from dfx_common import txt


def solve(c, out, base):
    keys = "width_mm thickness_mm inside_radius_mm turn_deg k_factor"
    fields(c, keys + " straight_mm basis")
    w, t, r, angle, k = [scalar(c[q], 0) for q in keys.split()]
    txt(c["basis"])
    a, b = [scalar(v, 0) for v in c["straight_mm"]]
    check(0 < angle < 180 and k < 1, "use turn from flat and measured neutral-axis factor")
    u = math.radians(angle)

    def pt(rad, theta, leg=0):
        return (
            rad * math.sin(theta) + leg * math.cos(theta),
            -rad * math.cos(theta) + leg * math.sin(theta),
        )

    outer = r + t
    section = (
        cq.Workplane("XY")
        .moveTo(-a, -outer)
        .lineTo(0, -outer)
        .threePointArc(pt(outer, u / 2), pt(outer, u))
        .lineTo(*pt(outer, u, b))
        .lineTo(*pt(r, u, b))
        .lineTo(*pt(r, u))
        .threePointArc(pt(r, u / 2), pt(r, 0))
        .lineTo(-a, -r)
        .close()
    )
    formed = section.extrude(w).val()
    allowance = u * (r + k * t)
    length = a + b + allowance
    flat = cq.Solid.makeBox(length, w, t)
    check(
        formed.isValid()
        and math.isclose(
            formed.Volume(), w * (t * (a + b) + 0.5 * u * (outer**2 - r**2)), rel_tol=1e-8
        ),
        "bend region check",
    )
    for name, body in [("formed", formed), ("flat", flat)]:
        file = out / (name + ".step")
        body.exportStep(str(file))
        verify(file, {name: body})
    doc = ezdxf.new("R2010", units=4)
    doc.layers.add("CUT")
    doc.modelspace().add_lwpolyline(
        [(0, 0), (length, 0), (length, w), (0, w)], close=True, dxfattribs={"layer": "CUT"}
    )
    doc.saveas(out / "flat.dxf")
    report = inspect(out / "flat.dxf", "CUT", t, out / "flat.step")
    return dict(
        flat_length_mm=length,
        bend_allowance_mm=allowance,
        bend_center_mm=a + allowance / 2,
        tangent_limits_mm=[a, a + allowance],
        flat_area_mm2=report["net_area_mm2"],
        verification_failures=0,
        scope="Single constant-radius bend. Tangent leg lengths exclude the arc. Nominal formed thickness, calibrated K-factor for blank length. Check springback, tooling, grain, relief and minimum flange independently.",
    )


if __name__ == "__main__":
    run(solve)
