"""Vector A3 detail sheets tied to measured STEP features in a common datum frame."""

import math
import pymupdf
from reportlab.lib.colors import HexColor
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas
from caseio import check
from sheet import projection

INK = "#152f46"
SEA = "#006b68"
MUTED = "#4c667b"
RULE = "#b9ccd2"
ALERT = "#a14125"


def num(v):
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    check(s != "0" or v == 0, "dimension below sheet resolution")
    return s


def render(path, body, size, holes, c, failures, digest):
    doc = Canvas(str(path), pagesize=(420 * mm, 297 * mm), invariant=1)
    doc.setTitle(c["drawing"] + "  " + c["title"])
    doc.setAuthor("Mechanical Design Workbench")

    def box(x, y, w, h, color):
        doc.setFillColor(HexColor(color))
        doc.rect(x, y, w, h, fill=1, stroke=0)

    def line(x, y, u, v, color=RULE, w=0.23):
        doc.setStrokeColor(HexColor(color))
        doc.setLineWidth(w)
        doc.line(x, y, u, v)

    def label(x, y, t, width, h=3.1, col=INK, bold=False, align="left"):
        font = "Helvetica-Bold" if bold else "Helvetica"
        check(stringWidth(t, font, h) <= width, f"sheet text too wide: {t}")
        doc.setFont(font, h)
        doc.setFillColor(HexColor(col))
        {"left": doc.drawString, "center": doc.drawCentredString, "right": doc.drawRightString}[
            align
        ](x, y, t)

    def dimension(x, y, d, t, rotation=0):
        doc.saveState()
        doc.translate(x, y)
        doc.rotate(rotation)
        check(d > stringWidth(t, "Helvetica-Bold", 3.2) + 7, "dimension too small for this sheet")
        for a, s in ((0, 1), (d, -1)):
            line(a, -1, a, -11, MUTED)
            for dy in (-0.7, 0.7):
                line(a, -9, a + 2.5 * s, -9 + dy, SEA, 0.3)
        line(0, -9, d, -9, SEA)
        label(d / 2, -7.4, t, d, 3.2, SEA, True, "center")
        doc.restoreState()

    L, W, T = size
    limit = min(181 / L, 104 / W, 30 / T)
    scale = max(s * 10**k for k in range(-8, 8) for s in (1, 2, 2.5, 5) if s * 10**k <= limit)
    scale_text = f"{scale:g}:1" if scale >= 1 else f"1:{1 / scale:g}"
    X, Y = 125 - L * scale / 2, 190 - W * scale / 2
    front = projection(body, (0, -1, 0), (1, 0, 0))
    pages = math.ceil(len(holes) / 12)
    for page in range(pages):
        subset = holes[12 * page : 12 * page + 12]
        doc.scale(mm, mm)
        box(10, 262, 400, 25, INK)
        box(10, 262, 3, 25, SEA)
        label(19, 278, "MECHANICAL DESIGN    /    PLATE DETAIL", 187, 3.1, "#a4dcd6", True)
        label(19, 267.5, c["title"], 220, 6.4, "#ffffff", True)
        label(250, 278, "DRAWING", 80, 2.7, "#a4dcd6", True)
        label(250, 268, c["drawing"], 92, 5, "#ffffff", True)
        for x, title, t in [(350, "REV", c["revision"]), (379, "SHEET", f"{page + 1} / {pages}")]:
            label(x, 278, title, 26, 2.7, "#a4dcd6", True)
            label(x, 268, t, 26, 4.5, "#ffffff", True)
        line(239, 50, 239, 255)
        label(16, 250, "01    TOP    /    XY DATUM", 145, 3.3, SEA, True)
        label(233, 250, "SCALE  " + scale_text, 65, 3, MUTED, True, "right")
        doc.setLineWidth(0.42)
        doc.setStrokeColor(HexColor(INK))
        doc.rect(X, Y, L * scale, W * scale)
        dimension(X, Y, L * scale, num(L))
        dimension(X + L * scale, Y, W * scale, num(W), 90)
        label(X - 3, Y - 3, "0", 6, 3.1, SEA, True, "right")
        marks = []
        for h in holes:
            x = X + h["x_mm"] * scale
            y = Y + h["y_mm"] * scale
            r = scale * (h["counterbore_mm"] or h["diameter_mm"]) / 2
            check(r >= 0.45, "feature too small for an unambiguous view")
            for diameter in (h["diameter_mm"], h["counterbore_mm"]):
                if diameter:
                    doc.setStrokeColor(HexColor(INK))
                    doc.setLineWidth(0.35)
                    doc.circle(x, y, scale * diameter / 2)
            doc.setDash([3, 0.7, 0.6, 0.7])
            line(x - r - 1.2, y, x + r + 1.2, y, MUTED, 0.15)
            line(x, y - r - 1.2, x, y + r + 1.2, MUTED, 0.15)
            doc.setDash([])
            marks.append((x, y, r))
        labels = []
        for h, (x, y, r) in zip(holes, marks):
            if h not in subset:
                continue
            name = h["id"]
            a = stringWidth(name, "Helvetica-Bold", 3.1) / 2 + 0.9
            for sx, sy in [(1, 1), (-1, 1), (1, -1), (-1, -1), (0, 1), (0, -1), (1, 0), (-1, 0)]:
                u = x + sx * (a + 1.8 + r * 0.85)
                v = y + sy * (r + 3.4)
                if not (
                    X + a + 0.6 < u < X + L * scale - a - 0.6 and Y + 3 < v < Y + W * scale - 3
                ):
                    continue
                if any(
                    math.hypot(max(0, abs(u - x1) - a), max(0, abs(v - y1) - 2.2)) < r1 + 1.4
                    for x1, y1, r1 in marks
                ):
                    continue
                if any(abs(u - i) < a + b and abs(v - j) < 5 for i, j, b in labels):
                    continue
                labels.append((u, v, a))
                label(u, v - 1.1, name, 2 * a, 3.1, SEA, True, "center")
                break
            else:
                raise ValueError("hole labels do not fit, use a detail view")
        line(16, 118, 233, 118)
        label(16, 110, "02    FRONT    /    LOOKING ALONG +Y", 160, 3.3, SEA, True)
        label(233, 110, "THICKNESS  " + num(T) + " mm", 70, 3, INK, True, "right")
        for hidden, points in front:
            doc.setDash([2, 1] if hidden else [])
            for p, q in zip(points[:-1], points[1:]):
                line(
                    X + p[0] * scale,
                    79 + (p[1] - T / 2) * scale,
                    X + q[0] * scale,
                    79 + (q[1] - T / 2) * scale,
                    MUTED if hidden else INK,
                    0.18 if hidden else 0.4,
                )
        doc.setDash([])
        label(
            16,
            53,
            "Third-angle projection    /    Dashed edges are hidden    /    Dimensions in mm",
            211,
            3,
            MUTED,
        )
        label(247, 250, "03    HOLE COORDINATES", 110, 3.3, SEA, True)
        label(404, 250, f"{len(holes)} TOTAL", 35, 3, MUTED, True, "right")
        box(247, 233, 157, 10, SEA)
        cols = [
            (250, 16, "ID"),
            (287, 21, "X"),
            (311, 21, "Y"),
            (334, 20, "DIA"),
            (360, 24, "DEPTH"),
            (401, 39, "C'BORE D x Z"),
        ]

        def cells(y, values, header=False):
            for j, ((x, w, _), v) in enumerate(zip(cols, values)):
                label(
                    x,
                    y,
                    v,
                    w,
                    2.8 if header else 3.1,
                    "#ffffff" if header else (SEA if j == 0 else INK),
                    header or j == 0,
                    "left" if j == 0 else "right",
                )

        cells(236.6, [z[-1] for z in cols], True)
        for i, h in enumerate(subset):
            y = 223 - i * 10
            if i % 2 == 0:
                box(247, y, 157, 10, "#edf5f5")
            cb = (
                num(h["counterbore_mm"]) + " x " + num(h["counterbore_depth_mm"])
                if h["counterbore_mm"]
                else "-"
            )
            cells(
                y + 3.4,
                [
                    h["id"],
                    num(h["x_mm"]),
                    num(h["y_mm"]),
                    num(h["diameter_mm"]),
                    "THRU" if h["through"] else num(h["depth_mm"]),
                    cb,
                ],
            )
        line(247, 109, 404, 109)
        label(247, 101, "REFERENCE FRAME", 100, 3.1, SEA, True)
        for j, t in enumerate(
            [
                "X right, Y up from the lower-left corner of the top view.",
                "All depths start at the top face and run along -Z.",
                "Blind holes have flat bottoms. Drill points are excluded.",
                "Table values are rounded to 0.0001 mm. See holes.csv for data.",
            ]
        ):
            label(247, 92 - 7 * j, t, 157, 3.1)
        label(247, 56, "STEP SHA-256    " + digest[:20], 157, 2.9, MUTED)
        box(10, 10, 400, 31, "#edf3f5")
        for x, title, value, w in [
            (16, "MATERIAL", c["material"], 105),
            (128, "PROCESS", c["process"]["kind"].upper(), 48),
            (182, "RULE SCREEN", f"{failures} OPEN" if failures else "WITHIN INPUT LIMITS", 66),
            (255, "DOCUMENT STATE", "DESIGN REVIEW ONLY", 140),
        ]:
            label(x, 32, title, w, 2.7, MUTED, True)
            label(x, 22, value, w, 3.8, ALERT if x == 255 or (x == 182 and failures) else INK, True)
        label(
            255,
            14,
            "Do not scale or use for fabrication. Tolerances and finish require review.",
            150,
            2.8,
            ALERT,
        )
        doc.showPage()
    doc.save()
    with pymupdf.open(path) as pdf:
        check(len(pdf) == pages, "incomplete PDF")
        for i, p in enumerate(pdf):
            text = p.get_text()
            check(
                c["drawing"] in text
                and digest[:20] in text
                and all(h["id"] in text for h in holes[i * 12 : i * 12 + 12]),
                "chart verification failed",
            )
    return pages
