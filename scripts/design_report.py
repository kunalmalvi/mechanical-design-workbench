"""Publish a portable review record using the actual decisions and measured results."""

from html import escape
import csv
from caseio import load, sha
from dfx_common import output


def fmt(v):
    if type(v) is float:
        return format(v, ".8g")
    return escape(str(v))


def table(data):
    if not data:
        return "<p>No records</p>"
    keys = list(dict.fromkeys(k for row in data for k in row))
    head = "".join(f"<th>{fmt(k.replace('_', ' '))}</th>" for k in keys)
    body = "".join(
        "<tr>" + "".join(f"<td>{fmt(row.get(k, ''))}</td>" for k in keys) + "</tr>" for row in data
    )
    return f"<div><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


def read(file):
    with file.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def publish(c, out, result, history, base):
    a = result["selected"]
    labels = {
        "objective_" + o["id"]: f"objective {o['id']} ({o['unit']}, {o['sense']})"
        for o in c["objectives"]
    }
    title = fmt(c["machine"])
    style = """body{font:16px/1.5 system-ui;color:#162e40;margin:auto;max-width:1160px;padding:3vw}
    h1{font-size:clamp(26px,4vw,52px);line-height:1.1;margin:14px 0}
    h2{font-size:22px;margin:32px 0 10px}small,strong,a{color:#096859}small{font-weight:bold;letter-spacing:.09em}
    div{overflow:auto}table{font-size:14px;border-collapse:collapse;width:100%}td,th{padding:10px 12px;text-align:left;white-space:nowrap}
    th{color:white;background:#1a3a50}tr:nth-child(even){background:#edf4f6}p{max-width:80ch}
    article{border-top:5px solid #127a70;padding:22px;background:#f3f8f8;margin:24px 0}
    @media print{div{overflow:visible}td,th{font-size:9px;padding:4px;white-space:normal;overflow-wrap:anywhere}tr{break-inside:avoid}}"""
    html = [
        f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
    <title>{title} | Engineering review</title><style>{style}</style><body>
    <small>DESIGN REVIEW &nbsp; / &nbsp; REV {fmt(c["revision"])}</small><h1>{title}</h1>
    <p>{fmt(c["component"])} · {fmt(c["component_revision"])} &nbsp; / &nbsp; {fmt(c["configuration"])}</p>
    <article><strong>{fmt(result["status"].replace("_", " "))}</strong>
    <p>{len(history)} configurations · {result["screen_pass_count"]} passed the initial checks · {len(c["loads"])} load cases</p>
    <p>{fmt(c["basis"])}</p><p>{fmt(result["scope"])}</p></article>"""
    ]
    if a:
        folder = out / a["folder"]
        html.append(f"<h2>Selected configuration {a['id']}</h2>")
        summary = []
        for k, v in a["parameters"].items():
            summary.append(
                dict(
                    parameter=k,
                    initial=history[0]["parameter_" + k],
                    selected=v,
                    unit=c["parameters"][k][0] if k in c["parameters"] else "catalogue ID",
                )
            )
        if summary:
            output(out, "decision.csv", summary)
            html.append(table(summary))
        if "viewer" in a:
            html.append(f"""<p><a href="{a["viewer"]}">Inspect assembly</a> &nbsp; · &nbsp; <a href="{a["assembly"]}">Open STEP</a>
            &nbsp; · &nbsp; <a href="{a["folder"]}/assembly/articles.csv">Parts list</a></p>""")
        checks = []
        for phase in ("screen", "validation"):
            path = folder / phase / "checks.csv"
            if path.exists():
                checks.extend(read(path))
        output(out, "requirements.csv", checks)
        html += ["<h2>Acceptance by load case</h2>", table(checks)]
        from selected_checks import artifacts
        links = artifacts(c,folder)
        if links:
            html.append("<h2>Component and service evidence</h2><ul>")
            html.extend(f'<li><a href="{fmt(path)}">{fmt(label)}</a></li>' for label,path in links.items())
            html.append("</ul>")
        if "catalog_file" in c:
            src = base / c["catalog_file"]
            cat = load(src)
            records = []
            for choice in c["choices"]:
                x = next(i for i in cat["items"] if i["id"] == a["parameters"][choice["id"]])
                records.append(
                    {k: v for k, v in x.items() if k != "data"}
                    | {"issue": cat["issue"], "sha256": sha(src)}
                )
            output(out, "sources.csv", records)
            html += [
                "<h2>Selected source records</h2>",
                table([{k: v for k, v in x.items() if k not in ("sha256", "source")} for x in records]),
                '<p>See <a href="sources.csv">sources.csv</a> for references and file hashes. Check substitutions with suppliers.</p>',
            ]
        if "viewer" in a:
            html += ["<h2>Assembly articles</h2>", table(read(folder / "assembly/articles.csv"))]
            if a["unweighed"]:
                html.append("<p>Mass incomplete for " + fmt(", ".join(a["unweighed"])) + ".</p>")
            if (folder / "assembly/mates.csv").exists():
                html.append(
                    "<h2>Interface checks</h2><p>Margins are signed distances to the limiting requirement. Nominal rows exclude manufacturing variation. Bounded rows include only the supplied budgets.</p>"
                )
                for key, label in (("mates", "Assembly STEP"), ("part_mates", "Occurrence STEP files")):
                    path = folder / ("assembly/" + key + ".csv")
                    html.append(
                        f'<h3>{label}</h3><a href="{a["folder"]}/assembly/{key}.csv">Full measurements</a>'
                    )
                    html.append(
                        table(
                            [
                                {
                                    k: r[k]
                                    for k in ("id", "a", "b", "basis", "limiting", "margin_mm", "passed")
                                }
                                for r in read(path)
                            ]
                        )
                    )
    html += [
        "<h2>Search history</h2>",
        '<p>Ranking uses worst-case objectives in listed order. <a href="candidates.csv">All candidates and measured values</a></p>',
        table(
            [
                {
                    labels.get(k, k): v
                    for k, v in row.items()
                    if k in ("id", "status", "reasons", "screen_frontier") or k.startswith("objective_")
                }
                for row in history[:100]
            ]
        ),
        "<h2>Limits and review</h2><p>Review the model assumptions, material and supplier records, unmodeled interfaces and any remaining hazards. Preserve the input set and compare with independent physical evidence before release.</p></body></html>",
    ]
    (out / "report.html").write_text("\n".join(html), encoding="utf-8")
