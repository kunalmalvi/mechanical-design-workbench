"""Geometric acceptance and deliberate counterexamples for review files and remeshed loads."""

import importlib.util
import math
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caseio import load
import boundaries, convergence, stlcheck


def sample(name):
    return load(ROOT / "assets" / "cases" / (name + ".json"))


class Sandbox(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)

    def folder(self, name):
        p = self.root / name
        p.mkdir(parents=True)
        return p


class RawGeometry(Sandbox):
    def test_face_selector_ignores_numbers_and_triangle_winding(self):
        xyz = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], float)
        faces = np.array([[0, 1, 2], [0, 1, 3], [1, 2, 3], [0, 2, 3]])
        target = dict(centroid_mm=[1 / 3, 1 / 3, 0], outward=[0, 0, -1], area_mm2=0.5)
        for variant in [faces, faces[:, ::-1]]:
            f = boundaries.orient_exterior(xyz, np.array([[0, 1, 2, 3]]), variant)
            for tag in [10, 909]:
                _, table = boundaries.catalog(xyz[f], np.array([tag, 21, 17, 31]))
                self.assertEqual(boundaries.identify(table, target), tag)
                for wrong in [
                    dict(outward=[0, 0, 1]),
                    dict(centroid_mm=[0.5, 0.5, 0]),
                    dict(area_mm2=1),
                ]:
                    with self.assertRaisesRegex(ValueError, "found 0"):
                        boundaries.identify(table, dict(target, **wrong))
                with self.assertRaisesRegex(ValueError, "found 2"):
                    boundaries.identify({**table, "717": table[str(tag)]}, target)

    def test_no_implicit_face_numbers_across_meshes(self):
        c = sample("bar")
        c["model"]["loads"] = [dict(surfaces=[2], force_N=[1000, 0, 0])]
        with self.assertRaisesRegex(ValueError, "remesh"):
            convergence.solve(c, self.root, self.root)

    def tetra(self, indices):
        p = self.root / "cell.stl"
        v = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)]
        with p.open("wb") as fp:
            fp.write(struct.pack("<80sI", b"test", len(indices)))
            for a, b, c in indices:
                fp.write(struct.pack("<12fH", 0, 0, 0, *v[a], *v[b], *v[c], 0))
        return p

    def test_binary_stl_volume_centroid_and_envelope(self):
        p = self.tetra([(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)])
        case = dict(file=p.name, unit="mm", build_mm=[1, 1, 1])
        r = stlcheck.solve(case, self.root, self.root)
        self.assertAlmostEqual(r["signed_volume_mm3"], 1 / 6)
        np.testing.assert_allclose(r["centroid_mm"], [0.25] * 3)
        self.assertEqual(r["status"], "CHECKED")
        case["build_mm"] = [0.8, 1, 1]
        self.assertEqual(
            stlcheck.solve(case, self.root, self.root)["violations"], ["build_envelope"]
        )

    def test_binary_stl_rejects_bad_winding_duplicates_and_truncation(self):
        tri = [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)]
        for data in [
            tri + tri[:1],
            [t[::-1] for t in tri],
            tri[:-1] + [(3, 2, 1)],
            tri[:-1] + [(0, 0, 2)],
        ]:
            with self.assertRaises(ValueError):
                stlcheck.inspect(self.tetra(data))
        p = self.tetra(tri)
        p.write_bytes(p.read_bytes()[:-1])
        with self.assertRaises(ValueError):
            stlcheck.inspect(p)


@unittest.skipUnless(
    all(importlib.util.find_spec(m) for m in ("cadquery", "ezdxf", "pymupdf", "reportlab")),
    "requires CAD and PDF profile",
)
class Manufacturing(Sandbox):
    def test_cnc_chart_tracks_reopened_step(self):
        import plate, pymupdf

        case = sample("locator")
        r = plate.solve(case, self.root, self.root)
        self.assertEqual(r["hole_count"], 7)
        self.assertAlmostEqual(
            r["volume_mm3"],
            160 * 96 * 12
            - math.pi / 4 * (4 * (9**2 * 12 + (15**2 - 9**2) * 5) + 2 * 8**2 * 8 + 24**2 * 12),
        )
        self.assertFalse((self.root / "profile.dxf").exists())
        with pymupdf.open(self.root / "detail.pdf") as pdf:
            text = pdf[0].get_text()
            for s in ["H1", "P2", "C1", "15 x 5", "THRU", "PL-104", r["source_sha256"][:20]]:
                self.assertIn(s, text)
        case["step"] = "plate.step"
        case["holes"].reverse()
        r = plate.solve(case, self.folder("review"), self.root)
        self.assertEqual(r["status"], "CHECKED")
        case["holes"][1]["depth_mm"] = 7
        with self.assertRaisesRegex(ValueError, "hole dimensions"):
            plate.solve(case, self.folder("different"), self.root)

    def test_moved_cutout_same_area_fails_step_comparison(self):
        import plate, cutcheck, ezdxf

        p = self.folder("runs/panel")
        r = plate.solve(sample("panel"), p, self.root)
        self.assertTrue(r["profile"]["step_match"])
        audit = sample("panel_audit")
        good = cutcheck.solve(audit, self.folder("good"), self.root)
        self.assertEqual(good["pierce_count"], 8)
        centers = {(r["center_x_mm"], r["center_y_mm"]) for r in good["contours"][1:]}
        self.assertIn((15.0, 15.0), centers)
        self.assertIn((80.0, 48.0), centers)
        self.assertEqual(good["status"], "CHECKED")
        doc = ezdxf.readfile(p / "profile.dxf")
        doc.modelspace().query("CIRCLE")[0].translate(2, 0, 0)
        doc.saveas(self.root / "changed.dxf")
        shifted = cutcheck.inspect(self.root / "changed.dxf", "CUT", 3)
        self.assertAlmostEqual(good["net_area_mm2"], shifted["net_area_mm2"])
        self.assertAlmostEqual(good["cut_length_mm"], shifted["cut_length_mm"])
        with self.assertRaisesRegex(ValueError, "shape mismatch.*Difference regions"):
            cutcheck.solve(dict(audit, file="changed.dxf"), self.folder("bad"), self.root)

    def test_process_limits_withhold_flat_export(self):
        import plate

        c = sample("panel")
        c["process"].update(min_edge_mm=12, min_web_mm=20, stock_mm=4, min_bore_mm=9)
        r = plate.solve(c, self.root, self.root)
        self.assertEqual(
            {x["rule"] for x in r["violations"]},
            {"edge_mm", "web_mm", "thickness_mm", "diameter_mm"},
        )
        self.assertFalse((self.root / "profile.dxf").exists())
        self.assertEqual(r["status"], "REVIEW_REQUIRED")
        c["holes"][0]["depth_mm"] = 2
        with self.assertRaisesRegex(ValueError, "secondary"):
            plate.solve(c, self.folder("blind"), self.root)

    def test_unmeasured_dxf_is_never_a_pass(self):
        import cutcheck, ezdxf

        doc = ezdxf.new(units=4)
        doc.modelspace().add_text("ETCH")
        doc.saveas(self.root / "text.dxf")
        r = cutcheck.solve(
            dict(file="text.dxf", layer="0", thickness_mm=3, min_gap_mm=1, basis="Test"),
            self.root,
            self.root,
        )
        self.assertEqual(r["status"], "NOT_CHECKED")
        self.assertGreater(r["verification_failures"], 0)

    def test_open_crossed_duplicate_nested_and_wrong_units(self):
        import cutcheck, ezdxf

        for kind in ["open", "crossed", "duplicate", "nested", "outside", "inches"]:
            with self.subTest(kind=kind):
                doc = ezdxf.new(units=1 if kind == "inches" else 4)
                m = doc.modelspace()
                pts = [(0, 0), (40, 0), (40, 30), (0, 30)]
                if kind == "crossed":
                    pts = [(0, 0), (30, 0), (0, 30), (40, 30)]
                m.add_lwpolyline(pts, close=kind != "open")
                m.add_circle((10, 10), 3)
                if kind in ("duplicate", "nested"):
                    m.add_circle((10, 10), 3 if kind == "duplicate" else 1)
                if kind == "outside":
                    m.add_circle((55, 10), 3)
                doc.saveas(self.root / "part.dxf")
                with self.assertRaises(ValueError):
                    cutcheck.inspect(self.root / "part.dxf", "0", 2)

    def test_arc_chain_and_bulge_are_equivalent(self):
        import cutcheck, ezdxf

        for kind in ("arc", "bulge"):
            doc = ezdxf.new(units=4)
            m = doc.modelspace()
            if kind == "arc":
                m.add_arc((0, 0), 15, 90, 270)
                m.add_arc((20, 0), 15, 270, 90)
                m.add_line((20, -15), (0, -15))
                m.add_line((0, 15), (20, 15))
            else:
                m.add_lwpolyline(
                    [(0, -15, 0), (20, -15, 1), (20, 15, 0), (0, 15, 1)], format="xyb", close=True
                )
            doc.saveas(self.root / "slot.dxf")
            r = cutcheck.inspect(self.root / "slot.dxf", "0", 1)
            self.assertAlmostEqual(r["net_area_mm2"], 600 + math.pi * 225)

    def test_stl_and_step_limits(self):
        import cadquery as cq, cad

        p = self.root
        solid = cq.Solid.makeBox(20, 10, 5)
        r = cad.export({"Base": solid}, p, stl=True)
        self.assertAlmostEqual(r["stl_checks"]["Base"]["signed_volume_mm3"], 1000)
        c = dict(
            file="parts/Base.stl",
            unit="mm",
            step="parts/Base.step",
            bounds_tol_mm=0.01,
            volume_rel_tol=0.01,
        )
        self.assertEqual(stlcheck.solve(c, p, p)["status"], "CHECKED")
        cq.Solid.makeBox(20, 10, 6).exportStep(str(p / "wrong.step"))
        self.assertEqual(
            set(stlcheck.solve(dict(c, step="wrong.step"), p, p)["violations"]),
            {"bounds", "volume"},
        )


if __name__ == "__main__":
    unittest.main()
