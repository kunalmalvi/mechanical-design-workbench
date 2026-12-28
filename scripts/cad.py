"""Build or audit assemblies of CadQuery shapes in mm. Store one valid solid per occurrence."""

import csv
import re
from collections import Counter
from pathlib import Path
import cadquery as cq
from caseio import run, check, fields, sha
import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.spatial import cKDTree


def inspect_step(src):
    check(src.suffix.lower() in (".stp", ".step"), "STEP expected")
    solids = cq.importers.importStep(str(src)).solids().vals()
    check(
        solids and all(s.isValid() and s.Volume() > 0 for s in solids),
        "invalid or empty solid(s)",
    )
    return solids


def metrics(s):
    from OCP.BRepBndLib import BRepBndLib
    from OCP.Bnd import Bnd_Box

    b = Bnd_Box()
    BRepBndLib.AddOptimal_s(s.wrapped, b, False, False)
    limits = b.Get()
    return dict(
        volume_mm3=s.Volume(),
        center_mm=list(s.Center().toTuple()),
        bounds_mm=[limits[:3], limits[3:]],
        face_types=dict(sorted(Counter(f.geomType() for f in s.Faces()).items())),
    )


def candidate_pairs(parts):
    """Sweep along the least crowded box axis, retaining the existing contact cutoff."""
    boxes = []
    for shape in parts.values():
        b = shape.BoundingBox()
        boxes.append(tuple((getattr(b, k + "min"), getattr(b, k + "max")) for k in "xyz"))

    def density(axis):
        events = [(box[axis][0], 1) for box in boxes] + [(box[axis][1], -1) for box in boxes]
        count = total = 0
        for _, delta in sorted(events):
            if delta > 0:
                total += count
            count += delta
        return total

    axis = min(range(3), key=density)
    active = []
    for j in sorted(range(len(boxes)), key=lambda i: boxes[i][axis][0]):
        current = boxes[j]
        active = [i for i in active if boxes[i][axis][1] - current[axis][0] > 1e-7]
        for i in active:
            if all(min(r[1], q[1]) - max(r[0], q[0]) > 1e-7 for r, q in zip(boxes[i], current)):
                yield min(i, j), max(i, j)
        active.append(j)


def clashes(parts):
    names = list(parts)
    hits = []
    for i, j in candidate_pairs(parts):
        a, b = names[i], names[j]
        overlap = parts[a].intersect(parts[b])
        check(
            not overlap.isNull() and overlap.isValid(),
            f"invalid Boolean intersection for {a}/{b}",
        )
        volumes = [s.Volume() for s in overlap.Solids()]
        check(
            all(np.isfinite(v) and v > 0 for v in volumes),
            f"invalid overlap volume for {a}/{b}",
        )
        v = sum(volumes)
        if v > 1e-6:
            hits.append((i, j, dict(pair=[a, b], volume_mm3=v)))
    return [hit for _, _, hit in sorted(hits)]


def verify(src, parts, *, measured=None):
    """Locate possible poses, then require Boolean equivalence and a one-to-one match."""
    shapes = inspect_step(src)
    check(len(shapes) == len(parts) > 0, "STEP solid count changed")
    imported = [metrics(s) for s in shapes]

    def pose(m):
        return [*m["center_mm"], *m["bounds_mm"][0], *m["bounds_mm"][1]]

    # The maximum coordinate difference is the same predicate as the original
    # absolute centre and bounds comparison. No rounding into spatial bins.
    index = cKDTree([pose(m) for m in imported])
    candidates = []
    for ref in parts.values():
        target = metrics(ref)
        options = {}
        for j in index.query_ball_point(pose(target), r=1e-5, p=np.inf):
            v, w = target["volume_mm3"], imported[j]["volume_mm3"]
            tol = max(1e-6, 1e-8 * max(v, w))
            if abs(v - w) > tol:
                continue
            common = ref.intersect(shapes[j])
            if common.isNull() or not common.isValid():
                continue
            overlap = sum(s.Volume() for s in common.Solids())
            error = abs(v - overlap) + abs(w - overlap)
            if overlap > 0 and error <= tol:
                options[j] = error
        check(options, "STEP position, bounds or shape mismatch")
        candidates.append(options)

    # Unique matches do not require a dense n x n cost matrix. Preserve the
    # assignment check for coincident or otherwise indistinguishable bodies.
    if all(len(options) == 1 for options in candidates):
        indices = [next(iter(options)) for options in candidates]
        check(len(set(indices)) == len(shapes), "STEP position, bounds or shape mismatch")
    else:
        costs = np.full((len(shapes), len(shapes)), np.inf)
        for i, options in enumerate(candidates):
            for j, error in options.items():
                costs[i, j] = error
        try:
            _, indices = linear_sum_assignment(costs)
        except ValueError as exc:
            raise ValueError("STEP position, bounds or shape mismatch") from exc
    if measured is not None:
        measured.update({k: imported[j] for k, j in zip(parts, indices, strict=True)})
    return [shapes[j] for j in indices]


def export(parts, out, colors=None, material=None, stl=False, *, verified=None):
    """parts = {unique_name: positioned cq.Shape}. Colors are normalized RGB triples."""
    out = Path(out)
    folder = out / "parts"
    folder.mkdir()
    asm = cq.Assembly(name="Assembly")
    mesh_checks = {}
    individual = {}
    with (out / "bom.csv").open("w", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(["occurrence", "qty", "material", "volume_mm3", "step"])
        for k, s in parts.items():
            check(
                re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", k)
                and s.isValid()
                and len(s.Solids()) == 1
                and s.Volume() > 0,
                "invalid solid or part name " + k,
            )
            asm.add(s, name=k, color=cq.Color(*(colors or {}).get(k, (0.54, 0.64, 0.71))))
            f = folder / (k + ".step")
            check(s.exportStep(str(f)) is not None and f.exists(), "STEP export failed")
            shape = verify(f, {k: s})[0]
            if verified is not None:
                individual[k] = shape
            if stl:
                check(
                    s.exportStl(
                        str(f.with_suffix(".stl")),
                        tolerance=0.02,
                        angularTolerance=0.12,
                        relative=False,
                    ),
                    "STL export failed",
                )
                from stlcheck import inspect as inspect_stl

                mesh_checks[k] = inspect_stl(f.with_suffix(".stl"))
            w.writerow(
                [
                    k,
                    1,
                    (material or {}).get(k, "UNSPECIFIED"),
                    round(s.Volume(), 5),
                    str(f.relative_to(out)),
                ]
            )
    path = out / "assembly.step"
    asm.export(str(path))
    measured = {}
    shapes = verify(path, parts, measured=measured)
    if verified is not None:
        verified.update(assembly=dict(zip(parts, shapes, strict=True)), parts=individual)
    cq.exporters.export(
        asm.toCompound(),
        str(out / "projection.svg"),
        opt={
            "showHidden": False,
            "projectionDir": (0.45, -1, 1.65),
            "width": 1000,
            "height": 550,
            "showAxes": False,
        },
    )
    return dict(
        solids=len(shapes),
        stl_checks=mesh_checks,
        round_trip_volume_mm3=sum(s.Volume() for s in shapes),
        interference_mm3=clashes(dict(zip(parts, shapes, strict=True))),
        parts=measured,
    )


def solve(c, out, base):
    """Audit a supplied STEP, returning indexed solids in import order and any positive-volume overlaps."""
    fields(c, "step")
    src = base / c["step"]
    parts = {f"solid_{i + 1}": s for i, s in enumerate(inspect_step(src))}
    return dict(
        source_sha256=sha(src),
        parts={k: metrics(s) for k, s in parts.items()},
        overlaps=clashes(parts),
        scope="solid geometry only, input names and PMI not recovered",
    )


if __name__ == "__main__":
    run(solve)
