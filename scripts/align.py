"""Fit a right-handed rigid transform to paired assembly datum points and audit installed geometry."""

import math
import numpy as np
from scipy.spatial.transform import Rotation
from OCP.BRepAdaptor import BRepAdaptor_Surface
from cad import export, inspect_step
from caseio import check, fields, run, scalar


def solve(c, out, base):
    """Supply two STEP parts, at least three non-collinear corresponding points, and an alignment limit in mm."""
    fields(c, "fixed_step moving_step local_mm installed_mm tolerance_mm")
    a, b = [inspect_step(base / c[k]) for k in ("fixed_step", "moving_step")]
    check(len(a) == len(b) == 1, "one solid per input")
    local, target = [
        np.array([[scalar(x) for x in row] for row in c[k]], dtype=float)
        for k in ("local_mm", "installed_mm")
    ]
    check(
        local.shape == target.shape and local.ndim == 2 and local.shape[1] == 3 and len(local) >= 3,
        "paired XYZ points required",
    )
    x = local - local.mean(0)
    y = target - target.mean(0)
    U, s, Vt = np.linalg.svd(x.T @ y)
    check(s[1] > 1e-10 * s[0], "degenerate datum set")
    R = Vt.T @ np.diag([1.0, 1.0, np.linalg.det(Vt.T @ U.T)]) @ U.T
    shift = target.mean(0) - R @ local.mean(0)
    errors = np.linalg.norm(local @ R.T + shift - target, axis=1)
    check(
        errors.max() <= scalar(c["tolerance_mm"], 0),
        "rigid alignment exceeds supplied residual limit",
    )
    axis = Rotation.from_matrix(R).as_rotvec()
    angle = np.linalg.norm(axis)
    part = b[0]
    if angle > 1e-13:
        part = part.rotate((0, 0, 0), tuple(axis / angle), math.degrees(angle))
    part = part.translate(tuple(shift))
    installed = {"Base": a[0], "Moving": part}
    info = export(installed, out)
    faces = []
    for key, body in installed.items():
        for i, face in enumerate(body.Faces()):
            if face.geomType() != "CYLINDER":
                continue
            cyl = BRepAdaptor_Surface(face.wrapped).Cylinder()
            faces.append(
                dict(
                    part=key,
                    face_index=i,
                    radius_mm=cyl.Radius(),
                    axis=cyl.Axis().Direction().Coord(),
                    point_mm=cyl.Location().Coord(),
                )
            )
    return dict(
        info,
        rotation=R,
        translation_mm=shift,
        datum_residuals_mm=errors,
        cylindrical_faces=faces,
        verification_failures=len(info["interference_mm3"]),
        scope="Rigid landmark registration only. Check datum identity, intentional fits, clearances and surface function separately.",
    )


if __name__ == "__main__":
    run(solve)
