"""Publish a portable review record using the actual decisions and measured results."""

from html import escape
import csv
from caseio import load, sha
from dfx_common import output


def fmt(v):
    if v is None:
        return ""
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


def parameter_changes(c, a, history):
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
    return summary


def source_records(c, a, base):
    src = base / c["catalog_file"]
    cat = load(src)
    records = []
    for choice in c["choices"]:
        x = next(i for i in cat["items"] if i["id"] == a["parameters"][choice["id"]])
        records.append(
            {k: v for k, v in x.items() if k != "data"}
            | {"issue": cat["issue"], "sha256": sha(src)}
        )
    return records


def search_summary(case, history):
    """Explain ranked fallback without calling a screened alternative feasible."""
    ranked = sorted(
        (row for row in history if row["screen_rank"]), key=lambda r: int(r["screen_rank"])
    )
    chosen = next((r for r in ranked if r["status"] == "SELECTED"), None)
    dropped = {
        stage: sum(r["rejected_at"] == stage for r in history)
        for stage in ("screen", "assembly", "validation")
    }
    attempts = [r for r in ranked if r["status"] == "REJECTED"]
    rank = int(chosen["screen_rank"]) if chosen else None
    if chosen:
        explanation = f"{chosen['id']} ranked {rank} of {len(ranked)} after screening and was the first to pass every required check."
    elif held := next((v for v in ranked if v["status"] == "HELD"), None):
        explanation = f"{held['id']} passed the nominal checks. Selection is withheld pending model review. Inspect the failed model checks before considering other options."
    elif any(r.get("model_findings") for r in history):
        explanation = "Model conflicts prevent a conclusion about feasibility. Inspect the disputed rejections."
    elif ranked:
        explanation = f"All {len(ranked)} ranked options failed a later check. Review the recorded failures before changing the design."
    else:
        explanation = "Every option failed initial screening. Review the load cases and failed limits before proposing a new search."
    return dict(
        ranked=len(ranked),
        selected_rank=rank,
        rejected_at=dropped,
        explanation=explanation,
        objectives=[
            dict(
                id=o["id"],
                sense=o["sense"],
                unit=o["unit"],
                worst=float(chosen["objective_" + o["id"]]) if chosen else None,
            )
            for o in case["objectives"]
        ],
        earlier_rejections=[
            dict(
                id=r["id"], rank=int(r["screen_rank"]), stage=r["rejected_at"], reasons=r["reasons"]
            )
            for r in attempts[:3]
        ],
    )


def search_section(c, history):
    info = search_summary(c, history)
    counts = info["rejected_at"]
    intro = f"""<h2>How the search ended</h2>
    <p>{fmt(info["explanation"])}</p>
    <p>Rejected during screening <strong>{counts["screen"]}</strong> · Assembly <strong>{counts["assembly"]}</strong> · Validation <strong>{counts["validation"]}</strong></p>
    <p>Compare worst values in priority order. The first difference decides the rank. Exact ties go to the earlier configuration ID.
    Declared objective bounds can withhold selection even when the nominal order is clear.</p>"""
    if info["selected_rank"]:
        intro += "<h3>Selected objectives in priority order</h3>" + table(info["objectives"])
    if info["earlier_rejections"]:
        intro += "<h3>First ranked rejections</h3>" + table(info["earlier_rejections"])
    return intro + '<p><a href="candidates.csv">Inspect every option and rejection</a></p>'


def review_plan(c):
    return [
        dict(
            phase=phase,
            load=load,
            criterion=r["id"],
            expression=r["expr"],
            unit=r["unit"],
            comparator=r["op"],
            limit=r["limit"],
            uncertainty=r.get("uncertainty", {}).get("bound", 0),
            uncertainty_basis=r.get("uncertainty", {}).get("basis", ""),
            status="UNREVIEWED",
        )
        for phase in ("screen", "validation")
        for load in c["loads"]
        for r in c.get(phase, {}).get("requirements", [])
    ]


def evidence_section(c, folder):
    body = []
    for phase in ("screen", "validation"):
        for a in c.get(phase, {}).get("analyses", []):
            method = a["solver"]
            if method not in (
                "component",
                "variation",
                "convergence",
                "route",
                "kinematics",
                "articulation",
                "loadpath",
                "member",
                "rotor",
                "spur",
                "drivetrain",
                "boring",
                "routing",
            ):
                continue
            for key in c["loads"]:
                path = folder / phase / key / a["id"]
                r = load(path / "output.json")
                body.append(f"<h3>{fmt(key)} · {fmt(a['id'])} · {fmt(method)}</h3>")
                if method in ("kinematics", "articulation"):
                    body.append(
                        table(
                            [
                                {
                                    k: r[k]
                                    for k in (
                                        "dof",
                                        "stroke_mm",
                                        "max_speed_mm_s",
                                        "peak_effort_Nm",
                                        "peak_effort_N",
                                        "minimum_condition_ratio",
                                        "clearance_bound_mm",
                                        "max_joint_error_bound_mm",
                                    )
                                    if k in r
                                }
                            ]
                        )
                    )
                    if method == "articulation":
                        body.append(
                            f'<p><a href="search/{folder.name}/{phase}/{key}/{a["id"]}/playback.html">Play the solved assembly motion</a></p>'
                        )
                        if r["exclusions"]:
                            body.append("<p>Excluded interfaces</p>" + table(r["exclusions"]))
                if method == "routing":
                    root = f'search/{folder.name}/{phase}/{key}/{a["id"]}'
                    body.append(
                        f'<h4>Expected production for {r["good_units"]} good units</h4>'
                        f'<p>{r["unit_cost"]:.6g} {fmt(r["currency"])} each · '
                        f'{r["seconds_per_good_s"]:.6g} seconds per good unit · '
                        f'{r["overall_yield_ratio"]:.2%} yield</p>'
                    )
                    body.append(table(r["operations"]))
                    body.append(
                        f'<p><a href="{root}/routing_process.csv">Process calculations</a> · '
                        f'<a href="{root}/routing_limits.csv">Limits and margins</a> · '
                        f'<a href="{root}/routing_operations.csv">Time, yield and cost per stage</a></p>'
                    )
                if method == "boring":
                    root = f'search/{folder.name}/{phase}/{key}/{a["id"]}'
                    body.append(f'<h4>{fmt(r["workpiece"])} · {fmt(r["material"])}</h4>')
                    body.append("<p>Each row estimates the same job from a different source. Use the longest cycle for the quote.</p>")
                    body.append(table(r["quotes"]))
                    keep = ("source", "fit", "cut", "stage", "target_mm", "feed_mm_rev",
                            "max_cut_mm", "tangential_N", "input_kW", "deflection_mm",
                            "diameter_error_mm", "available_mm", "size_margin_mm", "finish_um", "cut_s")
                    body.append("<h4>Passes and remaining tolerance</h4>")
                    body.append(table([{k: row[k] for k in keep} for row in r["passes"][:40]]))
                    body.append(
                        f'<p>Up to 40 rows above. <a href="{root}/boring_passes.csv">All cuts</a> · '
                        f'<a href="{root}/boring_limits.csv">Every limit and margin</a> · '
                        f'<a href="{root}/boring_costs.csv">Batch estimates</a></p>'
                    )
                if method == "drivetrain":
                    root = f'search/{folder.name}/{phase}/{key}/{a["id"]}'
                    body.append(f'<p>{fmt(r["scope"])}</p>')
                    body.append("<h4>Governing drive check</h4>" + table([r["governing"]]))
                    for field, title in (
                        ("mesh", "Loaded centres and tooth contact"),
                        ("shafts", "Shaft limits and first bending speeds"),
                        ("bearings", "Bearing life over the duty cycle"),
                        ("connections", "Torque transfer and retention"),
                        ("masses", "Component masses and variable cost"),
                    ):
                        body.append(f"<h4>{title}</h4>" + table(r[field]))
                    body.append(
                        f'<p><a href="{root}/drive_load_path.csv">Signed mesh forces</a> · '
                        f'<a href="{root}/drive_reactions.csv">Bearing reactions</a> · '
                        f'<a href="{root}/drive_sections.csv">Section stresses</a> · '
                        f'<a href="{root}/drive_limits.csv">All limits</a></p>'
                    )
                if method == "spur":
                    root = f'search/{folder.name}/{phase}/{key}/{a["id"]}'
                    body.append(f'<p>{fmt(r["scope"])}</p>')
                    body.append("<h4>Teeth and supporting rims</h4>" + table(r["geometry"]))
                    body.append("<h4>Backlash and active contact</h4>" + table(r["mesh"]))
                    body.append("<h4>Full-load contact pressure</h4>" + table(r["contact"]))
                    body.append("<h4>Tooth ratings</h4>" + table(r["ratings"]))
                    body.append(
                        f'<p><a href="{root}/gear_mesh.csv">Mesh limits</a> · '
                        f'<a href="{root}/gear_contact.csv">Contact pressure</a></p>'
                    )
                if method == "rotor":
                    from rotor import LIMITS

                    root = f"search/{folder.name}/{phase}/{key}/{a['id']}"
                    body.append(f"<p>{fmt(r['scope'])}</p>")
                    body.append(table([{"check": k, "ratio": r[k]} for k in LIMITS]))
                    body.append(
                        "<h4>Governing shaft sections</h4>"
                        + table(
                            [
                                {"limit": label, **r[label + "_site"]}
                                for label in ("fatigue", "yield")
                            ]
                        )
                    )
                    body.append("<h4>Bearing reactions and basic life</h4>" + table(r["bearings"]))
                    if r["keys"]:
                        body.append("<h4>Key transfer</h4>" + table(r["keys"]))
                    body.append("<h4>First bending critical speed</h4>" + table(r["refinement"]))
                    body.append(
                        f'<p><a href="{root}/rotor_sections.csv">All section checks</a> · '
                        f'<a href="{root}/rotor_spans.csv">Moments and twist</a></p>'
                    )
                if method == "member":
                    root = f"search/{folder.name}/{phase}/{key}/{a['id']}"
                    body.append(f"<p>{fmt(r['scope'])}</p>" + table(r["checks"]))
                    body.append(f'<p><a href="{root}/member_states.csv">Signed load states</a></p>')
                    if "corners" in r:
                        body.append("<h4>Fatigue damage by root corner</h4>" + table(r["corners"]))
                        body.append(
                            f'<p><a href="{root}/member_cycles.csv">Rainflow cycles</a></p>'
                        )
                    if "fea_levels" in r:
                        body.append(
                            "<h4>CalculiX tip and buckling comparison</h4>" + table(r["fea_levels"])
                        )
                if method == "loadpath":
                    body.append(table(r["interfaces"]))
                    if r["sites"]:
                        body.append(table(r["sites"]))
                    if "joint_checks" in r:
                        body.append(
                            "<h4>Return loads</h4>"
                            + table(r["return_interfaces"])
                            + table(r["return_bolt_sites"])
                        )
                        body.append(
                            "<h4>Installed preload bounds</h4><p>The entire installed range must lie strictly inside both limits. A negative width means the model has no feasible preload. Recheck any proposed change against the full assembly.</p>"
                            + table(r["preload_windows"])
                        )
                        body.append(
                            "<h4>Joint checks by bolt</h4><p>Blank fatigue values indicate a failed prerequisite. The nominal elastic response then falls outside this model.</p>"
                            + table(r["joint_checks"])
                        )
                if method == "variation":
                    body.append(table(list(r["responses"].values())))
                    if "samples" in r:
                        body.append(
                            f"<p>Joint pass estimate {r['pass_ratio']:.2%} across {r['samples']} independent uniform draws. One-sided lower confidence limit {r['lower_pass_ratio']:.3%} at {r['confidence']:.1%} confidence.</p>"
                        )
                if method == "component":
                    body.append(table(r["checks"]))
                if method == "convergence":
                    body.append(table([dict(metric=k, **v) for k, v in r["trends"].items()]))
                if method == "route":
                    body.append(
                        f"<p>Estimated cost per good unit {fmt(r['unit_cost'])} {fmt(r['currency'])}. Combined yield {r['overall_yield_ratio']:.2%}.</p>"
                    )
                    body.append(table(r["operations"]))
                body.append("<p>" + fmt(r["scope"]) + "</p>")
    return "".join(body)


def routing_section(c, out, history, tables):
    """Preserve the process comparison even for a search with no feasible route."""
    specs = [(phase, a["id"]) for phase in ("screen", "validation")
             for a in c.get(phase, {}).get("analyses", []) if a["solver"] == "routing"]
    if not specs:
        return ""
    entries = []
    for trial in history:
        for phase, analysis in specs:
            for label in c["loads"]:
                path = f'search/{trial["id"]}/{phase}/{label}/{analysis}'
                source = out / path / "output.json"
                if not source.is_file():
                    continue
                r = load(source)
                entries.append(dict(
                    trial=trial["id"], status=trial["status"], load=label, phase=phase,
                    analysis=analysis, route=" → ".join(op["choice"] for op in r["operations"]),
                    unit_cost=r["unit_cost"], currency=r["currency"],
                    seconds_per_good=r["seconds_per_good_s"], yield_ratio=r["overall_yield_ratio"],
                    process_failures=", ".join(r["failed"]), decision=trial["reasons"],
                    limits=path+"/routing_limits.csv"))
    body = ["<h2>Which production route meets the drawing?</h2>"]
    if not entries:
        return body[0]+"<p>No route reached the calculation stage.</p>"
    tables["routes.csv"] = entries
    body.append('<p>Cost and time include setup and losses at each stage. A rejected estimate shows '
                'the cost of the attempted route. Open a trial to inspect its process limits. '
                'Overall decisions also include the study requirements. '
                '<a href="routes.csv">Every evaluated route and decision</a></p>')
    body.append("<div><table><thead><tr><th>Trial</th><th>Outcome</th><th>Load / analysis</th>"
                "<th>Process choices</th><th>Cost/good</th><th>Seconds/good</th><th>Yield</th>"
                "<th>Failed process checks</th></tr></thead><tbody>")
    for row in entries[:40]:
        values = (row["status"], row["load"]+" / "+row["analysis"], row["route"],
                  f'{row["unit_cost"]:.6g} {row["currency"]}', row["seconds_per_good"],
                  f'{row["yield_ratio"]:.2%}', row["process_failures"] or "None")
        link = f'<a href="{fmt(row["limits"])}">{fmt(row["trial"])}</a>'
        body.append("<tr><td>"+link+"</td>"+"".join(f"<td>{fmt(v)}</td>" for v in values)+"</tr>")
    body.append("</tbody></table></div><p>Up to 40 evaluations in input order. "
                "Process capability, tooling, fixture access and actual rates require confirmation.</p>")
    return "".join(body)


def boring_section(c, out, history):
    """Show rejected screens even when no candidate qualified for a STEP export."""
    analyses = [a["id"] for a in c["screen"].get("analyses", []) if a["solver"] == "boring"]
    if not analyses:
        return ""
    body = ["<h2>What does each machining option cost?</h2>",
            "<p>The screen estimates one workpiece per start. Compare feed, peak bar motion and "
            "remaining diameter allowance. A negative allowance fails. Fit, tool access and other "
            "checks can still rule out a low estimate. Follow a trial for its cutting limits.</p>",
            "<div><table><thead><tr><th>Trial</th><th>Outcome</th><th>Load / analysis</th><th>Stock</th>"
            "<th>Projection (mm)</th><th>Finish (mm/rev)</th><th>Motion (µm)</th><th>Reserve (µm)</th>"
            "<th>Seconds/start</th><th>Cost/good unit</th><th>Failed cutting limits</th></tr></thead><tbody>"]
    shown = 0
    for trial in history:
        for label in c["loads"]:
            for analysis in analyses:
                root = f'search/{trial["id"]}/screen/{label}/{analysis}'
                folder = out / root
                if not (folder / "output.json").is_file():
                    continue
                r = load(folder / "output.json")
                spec = load(folder / "input.json")
                first = spec["bores"][0]["fit"]
                mate = next(m for m in spec["model"]["mates"] if m["id"] == first)
                projection = mate["manufacturing"]["boring"]["usable_mm"]
                failed = sorted({row["metric"] for row in r["limits"] if not row["passed"]})
                values = (trial["status"], label + " / " + analysis, r["material"], projection,
                          spec["passes"][-1]["feed_mm_rev"], 1000*r["max_deflection_mm"],
                          1000*r["min_size_margin_mm"], r["cycle_s"],
                          f'{r["unit_cost"]:.6g} {r["currency"]}', ", ".join(failed) or "None")
                link = f'<a href="{fmt(root)}/boring_limits.csv">{fmt(trial["id"])}</a>'
                body.append("<tr><td>" + link + "</td>" + "".join(f"<td>{fmt(v)}</td>" for v in values) + "</tr>")
                shown += 1
                if shown == 40:
                    break
            if shown == 40:
                break
        if shown == 40:
            break
    body.append("</tbody></table></div><p>Up to 40 completed screens in input order. See candidates.csv for overall decisions.</p>")
    return "".join(body)


def manufacturing_section(out, history):
    """Keep the first failed geometry visible even when the search has no winner."""
    rows = []
    for item in history:
        key = item["id"]
        path = out / "search" / key / "assembly" / "output.json"
        if not path.is_file():
            continue
        data = load(path)
        fits = [m for src in ("mates", "part_mates") for m in data[src]
                if m["basis"] == "manufacturing"]
        if not fits:
            continue
        critical = min(fits, key=lambda m: m["radial_margin_mm"])
        nearest = min(data["bore_access"], key=lambda m: m["holder_gap_mm"] - m["required_gap_mm"])
        failed = sorted({reason for m in fits for reason in m["failed"].split()})
        rows.append((key, critical, nearest, failed))
        if len(rows) == 40:
            break
    body = ['<h2>Will the parts fit and can the tool reach?</h2>',
            '<p>Each row uses the lowest reserve across the controlled fits and both STEP sources. The radial reserve includes temperature, position and form. Tool clearance is measured against the finished part. See the records for each feature and other failure conditions.</p>']
    if not rows:
        return "".join(body) + "<p>No configuration reached CAD inspection.</p>"
    def reserve(x, scale):
        if abs(x) <= 1e-9:
            return "0"
        color = "#9e3127" if x < 0 else "#096859"
        return f'<b style="color:{color}">{x*scale:+.5g}</b>'
    body.append('<div><table><thead><tr><th>Trial</th><th>Fit</th><th>Worst gap (µm)</th><th>Radial reserve (µm)</th><th>Holder site</th><th>Holder reserve (mm)</th><th>Manufacturing checks</th></tr></thead><tbody>')
    for key, m, t, failed in rows:
        link = f'search/{key}/assembly/'
        body.append(f'<tr><td><a href="{link}viewer.html">{key}</a></td><td>{fmt(m["id"])}</td>'
                    f'<td><a href="{link}fit_corners.csv">{m["min_radial_gap_mm"]*1000:.5g}</a></td>'
                    f'<td>{reserve(m["radial_margin_mm"],1000)}</td>'
                    f'<td><a href="{link}bore_access.csv">{fmt(t["id"])}</a></td>'
                    f'<td>{reserve(t["holder_gap_mm"]-t["required_gap_mm"],1)}</td>'
                    f'<td><a href="{link}fit_limits.csv">{fmt(", ".join(failed).replace("_"," ") or "Within limits")}</a></td></tr>')
    body.append('</tbody></table></div><p>Up to 40 CAD trials in input order. Follow each trial to its viewer, gap to its tolerance corners, holder site to its approach measurements and check result to its inspection limits. A negative reserve fails.</p>')
    return "".join(body)


def render(c, out, result, history, base, gates, probes, model_checks, robust=None):
    """Build the report in memory for publication or a read-only comparison."""
    tables = {}
    a = result["selected"]
    labels = {
        "objective_" + o["id"]: f"objective {o['id']} ({o['unit']}, {o['sense']})"
        for o in c["objectives"]
    }
    from acceptance import coverage

    review = coverage(c)
    if robust:
        c = c | dict(loads=robust.grid.points)
        tables.update({k: v for k, v in robust.tables.items() if v})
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
    html.append(search_section(c, history))
    html.append(boring_section(c, out, history))
    html.append(routing_section(c, out, history, tables))
    if any("manufacturing" in m for m in c.get("assembly", {}).get("mates", [])):
        html.append(manufacturing_section(out, history))
    integrity = result["integrity"]
    if robust:
        summary = integrity["robustness"]
        html.append(f"""<h2>Combined operating conditions</h2>
        <p>First after screening · Original duties <strong>{fmt(summary["nominal_screen_first"] or "none")}</strong> · All included conditions <strong>{fmt(summary["robust_screen_first"] or "none")}</strong>. Assembly and later checks can change this order.</p>
        <p>{summary["loads"]} conditions per option · {summary["excluded_loads"]} excluded · {summary["screened"]} screening attempts · {summary["unreached"]} blocked · {summary["downstream_not_run"]} later checks not attempted</p>
        <p>Failures seen only when factors coincide at the governing duty · {summary["combined_failures"]}</p>
        <p>{summary["scope"]}</p>
        <p>Original duty margin covers the base loads. Worst margin covers every assessed condition. Both include any requirement allowance. A blank margin is unavailable.</p>""")
        html.append(
            "<p>"
            + " · ".join(f'<a href="{path}">{path}</a>' for path in summary["evidence"])
            + "</p>"
        )
        html.append(
            table(sorted(tables["robustness.csv"], key=lambda r: not r["combined_only"])[:30])
        )
        if "sensitivity.csv" in tables:
            html.append(
                "<h3>Largest matched changes by factor</h3><p>Hold other factors and duty fixed. Compare spans only for the same requirement. Inspect the full tables for missing outputs.</p>"
            )
            html.append(table(tables["sensitivity.csv"][:20]))
    html.append("<h2>Model integrity</h2><p>" + fmt(integrity["state"].replace("_", " ")) + "</p>")
    if integrity["numerical_checks"]:
        html.append(
            f"<p>Numerical checks {integrity['numerical_checks']} · Compare each estimated allowance with the magnitude of its margin after physical uncertainty. A possible change in the decision requires review.</p>"
        )
    rank = integrity["ranking"]
    html.append(
        "<h3>Ranking under uncertainty</h3><p>" + fmt(rank["state"].replace("_", " ")) + "</p>"
    )
    if rank["bounds"]:
        html.append(table(rank["bounds"]))
        html.append(
            "<p>Compare the first candidate at its worst bounds with each rival at its best, in priority order. Other objectives remain fixed. See candidates.csv for the intervals and exclusions.</p>"
        )
    if rank["rivals"]:
        html.append(
            "<p>A tie or change of order is possible with "
            + fmt(", ".join(rank["rivals"]))
            + ". Resolve uncertainty before choosing.</p>"
        )
    html.append(
        f"<p>Options with model checks {integrity['candidates_checked']} of {len(history)} · Conflicting {len(integrity['failed_candidates'])} · Comparisons not reached {integrity['unreached']}</p>"
    )
    if review["integrity"]["warnings"]:
        html.append(table(review["integrity"]["warnings"]))
    if integrity["identical_solver_inputs"]:
        html.append(
            "<p>Different upstream duties produced identical solver inputs. Inspect the boundary conditions for "
            + fmt(", ".join(integrity["identical_solver_inputs"]))
            + ".</p>"
        )
    if integrity["unchanged_across_loads"]:
        html.append(
            "<p>Same requirement value under all declared loads. Check whether this is expected for "
            + fmt(", ".join(integrity["unchanged_across_loads"]))
            + ".</p>"
        )
    if model_checks:
        tables["model-checks.csv"] = model_checks
        html.append(
            '<p><a href="model-checks.csv">Inspect numerical allowances, physical comparisons and input changes</a>. Each challenge holds the candidate fixed and changes one independent input. A rejection test passes only when its named requirement fails.</p>'
        )
        html.append(
            table(
                [
                    {
                        k: row.get(k, "")
                        for k in (
                            "candidate",
                            "id",
                            "load",
                            "scenario",
                            "kind",
                            "actual",
                            "baseline",
                            "delta",
                            "margin",
                            "numerical_allowance",
                            "unit",
                            "passed",
                            "reason",
                        )
                    }
                    for row in sorted(model_checks, key=lambda v: v["passed"] is not False)[:40]
                ]
            )
        )
    else:
        html.append(
            "<p>No project-specific model check was evaluated. Review model applicability and independent evidence.</p>"
        )
    html.append(
        "<h2>Decision coverage</h2><p>Remaining margin includes any declared one-sided uncertainty. A nominal check alone gives no uncertainty allowance.</p>"
    )
    if review["nominal_only"]:
        html.append("<p>Nominal checks only · " + fmt(", ".join(review["nominal_only"])) + "</p>")
    if review["analyses"]:
        html.append("<p>" + fmt(review["scope"]) + "</p>")
        html.append(
            table(
                [
                    {k: ", ".join(v) if isinstance(v, list) else v for k, v in item.items()}
                    for item in review["analyses"]
                ]
            )
        )
    from requirement_review import trace_rows

    tables["requirement-trace.csv"] = list(trace_rows(review))
    html.append(
        '<p><a href="requirement-trace.csv">Trace each limit to its formula and inputs</a></p>'
    )
    if probes:
        tables["requirement-probes.csv"] = probes
        html.append(
            '<h3>Local formula response</h3><p><a href="requirement-probes.csv">Inspect each input perturbation</a>. One direct input changes by ±0.1% of its magnitude (±0.000001 in its input unit at zero). Other results stay fixed. These checks do not rerun physical models.</p>'
        )
        attention = [p for p in probes if p["response"] not in ("INCREASING", "DECREASING")]
        if attention:
            html.append(
                "<p>Check flat responses, domain limits and changes of direction. The first 20 of "
                + str(len(attention))
                + " are shown.</p>"
                + table(attention[:20])
            )
    if gates:
        tables["solver-checks.csv"] = gates
        html.append(
            '<p><a href="solver-checks.csv">Solver decisions and rated capacities for every executed analysis</a></p>'
        )
        failed = [v for v in gates if not v["passed"] and not v["repeat"]]
        if any(x["solver"] == "drivetrain" for x in gates):
            from drivetrain import HINTS

            html.append("<h3>Diagnose a rejected drive</h3>" + table([
                {"check": group, "review": hint} for group, hint in HINTS.items()
            ]))
        if failed:
            html.append(
                "<h3>Failed solver checks</h3><p>First 20 entries. See the CSV for all loads and trials.</p>"
            )
            html.append(table(failed[:20]))
        if result["selected"]:
            applied = [
                v
                for v in gates
                if v["candidate"] == result["selected"]["id"]
                and not v["repeat"]
                and v["metric"] != "solver"
            ]
            if applied:
                html.append("<h3>Selected force, process and capacity checks</h3>")
                html.append(table(applied[:50]))
    if "redesign" in c:
        from redesign import proposal

        records = proposal(c, history)
        tables["redesign.csv"] = records
        html.append(
            "<h2>Changes from the original design</h2><p>"
            + fmt(c["redesign"]["basis"])
            + '</p><p><a href="redesign.csv">Every adjustment and outcome</a> · Baseline '
            + fmt(history[0]["id"])
            + " · "
            + fmt(history[0]["status"])
            + " "
            + fmt(history[0]["reasons"])
            + "</p>"
        )
        if a:
            html.append(table([v for v in records if v["status"] == "SELECTED"]))
        elif not result["integrity"]["failed"]:
            html.append("<p>No acceptable adjustment in the approved range.</p>")
    for trial in history:
        if trial["rejected_at"] != "validation":
            continue
        for spec in c["validation"].get("analyses", []):
            if spec["solver"] != "articulation":
                continue
            for load_id in c["loads"]:
                path = (
                    "search/"
                    + trial["id"]
                    + "/validation/"
                    + load_id
                    + "/"
                    + spec["id"]
                    + "/playback.html"
                )
                if (out / path).is_file():
                    html.append(
                        f'<p><a href="{path}">Inspect rejected motion {trial["id"]} · {load_id} · {spec["id"]}</a></p>'
                    )
    plan = review_plan(c)
    tables["verification-plan.csv"] = plan
    html.extend(
        [
            "<h2>Calculation basis</h2>",
            table(
                [
                    dict(
                        criterion=r["id"],
                        expression=r["expr"],
                        unit=r["unit"],
                        limit=r["limit"],
                        rule=r["op"],
                        uncertainty=r.get("uncertainty", {}).get("bound", 0),
                        uncertainty_basis=r.get("uncertainty", {}).get("basis", ""),
                    )
                    for phase in ("screen", "validation")
                    for r in c.get(phase, {}).get("requirements", [])
                ]
            ),
            '<p><a href="verification-plan.csv">Download checks by load</a> · <a href="case.json">Full model inputs</a></p>',
            "<p>Plan each independent check using the applicable instrument, revision, uncertainty, witness and measurement record. Physical checks remain open.</p>",
        ]
    )
    if c.get("definitions"):
        html.append(
            table(
                [dict(variable=k, expression=v[0], unit=v[1]) for k, v in c["definitions"].items()]
            )
        )
    if a:
        folder = out / a["folder"]
        html.append(f"<h2>Selected configuration {a['id']}</h2>")
        summary = parameter_changes(c, a, history)
        if summary:
            tables["decision.csv"] = summary
            html.append(table(summary))
        if "viewer" in a:
            html.append(f"""<p><a href="{a["viewer"]}">Inspect assembly</a> &nbsp; · &nbsp; <a href="{a["assembly"]}">Open STEP</a>
            &nbsp; · &nbsp; <a href="{a["folder"]}/assembly/articles.csv">Parts list</a></p>""")
        checks = []
        for phase in ("screen", "validation"):
            path = folder / phase / "checks.csv"
            if path.exists():
                checks.extend(read(path))
        # The source tables have already escaped text fields. Parse signed values
        # as numbers so the spreadsheet guard does not quote a minus sign.
        import json
        from decimal import Decimal

        tables["requirements.csv"] = [
            {
                k: Decimal(v)
                if k == "actual"
                else json.loads(v)
                if k in ("limit", "margin", "nominal_margin", "uncertainty")
                else v
                for k, v in row.items()
            }
            for row in checks
        ]
        html += ["<h2>Acceptance by load case</h2>", table(checks)]
        from selected_checks import artifacts

        html.append(evidence_section(c, folder))
        links = artifacts(c, folder)
        if links:
            html.append("<h2>Analysis files</h2><ul>")
            html.extend(
                f'<li><a href="{fmt(path)}">{fmt(label)}</a></li>' for label, path in links.items()
            )
            html.append("</ul>")
        if "catalog_file" in c:
            records = source_records(c, a, base)
            tables["sources.csv"] = records
            html += [
                "<h2>Selected source records</h2>",
                table(
                    [{k: v for k, v in x.items() if k not in ("sha256", "source")} for x in records]
                ),
                '<p>See <a href="sources.csv">sources.csv</a> for references and file hashes. Check substitutions with suppliers.</p>',
            ]
        if "viewer" in a:
            html += ["<h2>Assembly articles</h2>", table(read(folder / "assembly/articles.csv"))]
            if (folder / "assembly/fit_limits.csv").exists():
                html.append("<h2>Inspection plan</h2><p>Check size and position at the reference temperature. The guarded windows include measurement uncertainty. The finish allowance is separate from radial form. Missing readings leave physical inspection open.</p>")
                for key, label, columns in (
                    ("fit_limits", "Size, position and finish", ("id","side","source","condition","indicated_min_mm","indicated_max_mm","indicated_position_at_mmc_mm","indicated_ra_max_um","trace")),
                    ("bore_access", "Through boring", ("id","source","depth_mm","bar_gap_mm","holder_gap_mm","required_gap_mm","reach_margin_mm")),
                    ("fit_corners", "Size and temperature combinations", ()),
                ):
                    html.append(f'<h3>{label}</h3><a href="{a["folder"]}/assembly/{key}.csv">Full measurements</a>')
                    if columns:
                        html.append(table([{k:r[k] for k in columns} for r in read(folder / ("assembly/" + key + ".csv"))]))
            if (folder / "assembly/coupling_checks.csv").exists():
                html.append(
                    "<h2>Machined shaft connections</h2><p>Only use a removal direction that clears both STEP exports. Left is −Z and right is +Z. The opposite ring and any key stay fitted during hub service. Constraint rank assumes seated contact. Confirm ring expansion, access and applied loads before service.</p>"
                )
                for k, label in (
                    ("coupling_checks", "Engagement and retention"),
                    ("constraint_stages", "Relative motion after clearance take-up"),
                    ("service_routes", "Axial removal and refitting"),
                    ("coupling_dimensions", "Measured features"),
                ):
                    html.append(
                        f'<h3>{label}</h3><a href="{a["folder"]}/assembly/{k}.csv">All records</a>'
                    )
                    if k != "coupling_dimensions":
                        html.append(table(read(folder / ("assembly/" + k + ".csv"))))
            if (folder / "assembly/mount_checks.csv").exists():
                html += [
                    "<h2>Through bolts and tool access</h2>",
                    "<p>Compare bolt IDs with the site forces. A positive residual is the shortest gap outside the inflated socket. A blank means there were no other obstacles. Smooth shanks and nuts represent envelopes only. Check threads, clamp behavior and the actual tool separately.</p>",
                ]
                for key, label in (
                    ("mount_checks", "Stock, bearing land and projection"),
                    ("access", "Axial socket clearance"),
                ):
                    html.append(
                        f'<h3>{label}</h3><a href="{a["folder"]}/assembly/{key}.csv">Full measurements</a>'
                    )
                    html.append(table(read(folder / ("assembly/" + key + ".csv"))))
            if (folder / "assembly/tooling.csv").exists():
                html += [
                    "<h2>Cutter width and reach</h2>",
                    table(read(folder / "assembly/tooling.csv")),
                ]
            if a["unweighed"]:
                html.append("<p>Mass incomplete for " + fmt(", ".join(a["unweighed"])) + ".</p>")
            if (folder / "assembly/mates.csv").exists():
                html.append(
                    "<h2>Interface checks</h2><p>Margins are signed distances to the limiting requirement. Nominal rows exclude manufacturing variation. Bounded rows include only the supplied budgets. Sampled rows compare tooth outlines at discrete angles over one pitch.</p>"
                )
                for key, label in (
                    ("mates", "Assembly STEP"),
                    ("part_mates", "Occurrence STEP files"),
                ):
                    path = folder / ("assembly/" + key + ".csv")
                    html.append(
                        f'<h3>{label}</h3><a href="{a["folder"]}/assembly/{key}.csv">Full measurements</a>'
                    )
                    html.append(
                        table(
                            [
                                {
                                    k: r[k]
                                    for k in (
                                        "id",
                                        "a",
                                        "b",
                                        "basis",
                                        "limiting",
                                        "margin_mm",
                                        "passed",
                                    )
                                }
                                for r in read(path)
                            ]
                        )
                    )
    html += [
        "<h2>Search history</h2>",
        "<p>Showing the first 100 configurations in input order.</p>" if len(history) > 100 else "",
        '<p>Ranking uses worst-case objectives in listed order. <a href="candidates.csv">All candidates and measured values</a></p>',
        table(
            [
                {
                    labels.get(k, k): v
                    for k, v in row.items()
                    if k
                    in ("id", "status", "screen_rank", "rejected_at", "reasons", "screen_frontier")
                    or k.startswith("objective_")
                }
                for row in history[:100]
            ]
        ),
        "<h2>Limits and review</h2><p>Review the model assumptions, material and supplier records, unmodeled interfaces and any remaining hazards. Preserve the input set and compare with independent physical evidence before release.</p></body></html>",
    ]
    return "\n".join(html), tables


def publish(c, out, result, history, base, gates, probes, model_checks, robust=None):
    page, tables = render(c, out, result, history, base, gates, probes, model_checks, robust)
    for filename, rows in tables.items():
        output(out, filename, rows)
    (out / "report.html").write_text(page, encoding="utf-8")
