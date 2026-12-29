"""Refresh the public motion comparison from a verified local swing study."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import check, load, sha
import runcheck


def export(folder, pin):
    source = ROOT / "assets/cases/design-swing.json"
    receipt = runcheck.verify(source, folder, pin=pin, details=True)
    check(receipt["selected"] == "D0003", "review the selected configuration")
    manifest = load(folder / "manifest.json")
    files = {}
    for label, candidate, radius in [("before", "D0001", 60), ("after", "D0003", 68)]:
        option = folder / "search" / candidate
        check(load(option / "selection.json")["radius"] == radius, "unexpected post placement")
        stage = option / "validation/sweep/path"
        result = load(stage / "output.json")
        if label == "before":
            check(result["minimum_sampled_gap_mm"] == 0 and result["failed"], "missing contact")
        else:
            check(result["clearance_bound_mm"] > 1.5 and not result["failed"], "gap not proven")
        page = stage / "playback.html"
        check(
            sha(page) == manifest["files_sha256"][page.relative_to(folder).as_posix()],
            "changed page",
        )
        files[label] = page.read_bytes()
    check(sha(folder / "manifest.json") == pin, "receipt changed")
    for label, data in files.items():
        (ROOT / "docs/media" / f"swing-{label}.html").write_bytes(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    export(args.folder.resolve(), args.sha256)
