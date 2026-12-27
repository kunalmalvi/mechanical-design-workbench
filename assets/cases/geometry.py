"""Build synthetic STEP inputs for the bar and swept-collision verification examples."""

from pathlib import Path
import cadquery as cq

folder = Path(__file__).resolve().parent
for name, dimensions, position in [
    ("bar", (60, 10, 10), (0, 0, 0)),
    ("moving", (2, 2, 2), (0, 0, 0)),
    ("fixture", (2, 2, 2), (17, 0, 0)),
]:
    path = folder / (name + ".step")
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite {path}")
    cq.Solid.makeBox(*dimensions).translate(position).exportStep(str(path))
