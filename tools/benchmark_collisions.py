"""Time sparse CAD collision checks against the previous exhaustive box search."""

import argparse
from importlib.metadata import version
from itertools import combinations
import json
import math
from pathlib import Path
import platform
from statistics import median
import sys
from time import perf_counter

import cadquery as cq

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from cad import clashes


def exhaustive(parts):
    """Reference at v6.2.0. Preserve its pair order, bounds cutoff and volume cutoff."""
    boxes = {key: shape.BoundingBox() for key, shape in parts.items()}
    hits = []
    for a, b in combinations(parts, 2):
        p, q = boxes[a], boxes[b]
        if any(
            min(getattr(p, k + "max"), getattr(q, k + "max"))
            - max(getattr(p, k + "min"), getattr(q, k + "min"))
            <= 1e-7
            for k in "xyz"
        ):
            continue
        volume = sum(s.Volume() for s in parts[a].intersect(parts[b]).Solids())
        if volume > 1e-6:
            hits.append(dict(pair=[a, b], volume_mm3=volume))
    return hits


def benchmark(n, repeats):
    # First confirm a real intersection, touching faces and overlapping boxes
    # with disjoint solids. This check is outside the sparse timing loop.
    pin = cq.Solid.makeCylinder(2, 8)
    block = cq.Solid.makeBox(2, 2, 2)
    controls = dict(
        a=block,
        b=block.translate((2, 0, 0)),
        c=block.translate((1, 0, 0)),
        d=pin.translate((10, 0, 0)),
        e=pin.translate((13, 3, 0)),
    )
    for search in (exhaustive, clashes):
        hits = search(controls)
        if [hit["pair"] for hit in hits] != [["a", "c"], ["b", "c"]] or any(
            not math.isclose(hit["volume_mm3"], 4, rel_tol=1e-10) for hit in hits
        ):
            raise ValueError("Incorrect collision pairs or volumes in control set")

    parts = {str(i): pin.translate((5 * (i % 25), 5 * (i // 25), 0)) for i in range(n)}
    methods = (exhaustive, clashes)
    samples = {f.__name__: [] for f in methods}
    for i in range(repeats + 1):
        for search in methods if i % 2 == 0 else methods[::-1]:
            start = perf_counter()
            hits = search(parts)
            elapsed = perf_counter() - start
            if hits:
                raise ValueError("Unexpected collision in separated grid")
            if i:
                samples[search.__name__].append(elapsed)
    medians = {k: median(values) for k, values in samples.items()}
    return dict(
        python=platform.python_version(),
        platform=platform.platform(),
        cadquery=version("cadquery"),
        ocp=version("cadquery-ocp"),
        cylinders=n,
        pairs=n * (n - 1) // 2,
        repeats=repeats,
        controls_passed=True,
        scope="Separated 4 mm diameter cylinders, 8 mm high, 5 mm pitch, up to 25 per row",
        seconds=samples,
        median_seconds=medians,
        speedup=medians["exhaustive"] / medians["clashes"],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parts", type=int, default=500)
    parser.add_argument("--repeats", type=int, default=8)
    args = parser.parse_args()
    if not (2 <= args.parts <= 2000 and 1 <= args.repeats <= 30):
        parser.error("Use 2 to 2000 parts and 1 to 30 repetitions")
    print(json.dumps(benchmark(args.parts, args.repeats), indent=2))
