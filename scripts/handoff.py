"""Produce a review record from a verified study. Keep it separate from the immutable solver run."""

import re
from decimal import Decimal
from html import escape
from pathlib import Path
from urllib.parse import quote
from caseio import check, dump, fields, load, scalar
from dfx_common import output, txt
from independent import audit
from engineering_math import resolve
from design import combinations
from review import table


def quote_bom(bom, prices, out):
    fields(prices, "currency items")
    check(
        re.fullmatch("[A-Z]{3}", prices["currency"]),
        "three-letter currency code required",
    )
    lines = []
    total = Decimal(0)
    unknown = []
    check(
        isinstance(prices["items"], dict) and prices["items"].keys() <= {x["part"] for x in bom},
        "unknown quoted item",
    )
    for part in bom:
        k = part["part"]
        row = dict(part=k, quantity=part["qty"], currency=prices["currency"])
        if k in prices["items"]:
            q = prices["items"][k]
            fields(q, "unit_cost source")
            cost = Decimal(str(scalar(q["unit_cost"])))
            check(cost >= 0, "negative unit price")
            total += cost * part["qty"]
            row.update(
                unit_price=str(cost),
                extended=str(cost * part["qty"]),
                source=txt(q["source"]),
            )
        else:
            row.update(source="Missing quote")
            unknown.append(k)
        lines.append(row)
    output(out, "cost.csv", lines)
    return dict(
        currency=prices["currency"],
        parts_total=None if unknown else str(total),
        missing=unknown,
    )


def prepare(root, run, *, source_review=None):
    src = root / "inputs"
    case = load(src / "case.json")
    spec = load(src / "handoff.json") if (src / "handoff.json").is_file() else {}
    fields(spec, "", "checks review stack quotes plate")
    study = root / "study"
    out = root / "review"
    out.mkdir()
    holds = []
    result = dict(holds=holds, checks=[], decision=run["status"])
    links = {
        "Simulation and design report": "study/report.html",
        "All candidates": "study/candidates.csv",
        "Verification plan": "study/verification-plan.csv",
        "Editable study": "inputs/case.json",
        "Solver manifest": "study/manifest.json",
    }
    if source_review:
        dump(out / "source-review.json", source_review)
        links["Brief and input comparison"] = "review/source-review.json"
        links["Original brief"] = "inputs/brief.txt"
        result["source_status"] = source_review["status"]
        if source_review["status"] == "UNLINKED":
            holds.append("The brief has no field comparison. Check every input against its source.")
        else:
            links["Source map"] = "inputs/brief-map.json"
    links["Requirement sources and direction"] = "study/requirement-trace.csv"
    if run["requirement_probes"]["count"]:
        links["Local formula response"] = "study/requirement-probes.csv"
    result["requirement_probes"] = run["requirement_probes"]
    if (study / "solver-checks.csv").is_file():
        links["Solver decisions and capacity checks"] = "study/solver-checks.csv"
    result["integrity"] = run["integrity"]
    grid = run["integrity"].get("robustness")
    if grid:
        for path in grid["evidence"]:
            links[path] = "study/" + path
    if (study / "routes.csv").is_file():
        links["Production route comparison"] = "study/routes.csv"
    if (study / "model-checks.csv").is_file():
        links["Engineering model checks"] = "study/model-checks.csv"
    if run["status"] == "MODEL_REVIEW_REQUIRED":
        integrity = run["integrity"]
        if integrity["failed_candidates"]:
            holds.append(
                "Conflicting evidence on "
                + ", ".join(integrity["failed_candidates"])
                + ". Review model-checks.csv."
            )
        if integrity["ranking"]["rivals"]:
            holds.append(
                "Inspect objective bounds in candidates.csv. A tie or change of order is possible with "
                + ", ".join(integrity["ranking"]["rivals"])
                + "."
            )
        holds.append(
            "Selection withheld. Resolve model checks "
            + ", ".join(run["integrity"]["failed"])
            + "."
        )
    elif not run["checked"]:
        holds.append("No feasible candidate in the declared search.")
    else:
        detail = run["details"]
        links["Requirements by load"] = "study/requirements.csv"
        for name, path in detail.get("analyses", {}).items():
            links[name] = "study/" + path
        if "routing" in detail:
            result["routing"] = detail["routing"]
            holds.append("Confirm process capability, tooling, access, rates, stage yields and qualification.")
        evidence = audit(case, study, run, spec.get("checks", []))
        result["checks"] = evidence
        if evidence:
            output(out, "cross-checks.csv", evidence)
            links["Independent comparisons"] = "review/cross-checks.csv"
            if not all(row["passed"] for row in evidence):
                holds.append("Independent comparison failed.")
        else:
            holds.append("Independent reference still required.")
        if "quotes" in spec or "plate" in spec:
            check("assembly" in case, "cost and plate inputs require CAD")
        if "stack" in spec or "plate" in spec:
            selected = load(study / "result.json")["selected"]["parameters"]
            env = next(e for e, p in combinations(case, src) if p == selected)
        if "stack" in spec:
            import stack

            job = resolve(spec["stack"], env)
            result["stack"] = stack.solve(job, out, src)
            dump(out / "stack.json", dict(inputs=job, results=result["stack"]))
            links["Tolerance stack"] = "review/stack.json"
            if not result["stack"]["inside_limits"]:
                holds.append("Worst-case tolerance stack exceeds the specified limits.")
        if "assembly" in case:
            import sheet

            asm = study / detail["evidence"]["trial"] / "assembly"

            def link(file):
                return file.relative_to(root).as_posix()

            bom = load(asm / "output.json")["articles"]
            links.update(
                {
                    "Assembly STEP": link(asm / "assembly.step"),
                    "3D viewer": link(asm / "viewer.html"),
                    "Bill of materials": link(asm / "articles.csv"),
                    "Resolved geometry": link(asm / "model.json"),
                }
            )
            result["interfaces"] = detail["assembly"]["interfaces"]
            if result["interfaces"]:
                links["Assembly interfaces"] = link(asm / "mates.csv")
                links["Part interfaces"] = link(asm / "part_mates.csv")
            if "fit_limits" in detail["assembly"]:
                links["Inspection and finish limits"] = link(asm / "fit_limits.csv")
                links["Service tolerance corners"] = link(asm / "fit_corners.csv")
                links["Boring access"] = link(asm / "bore_access.csv")
                if any(not r["has_reading"] for r in detail["assembly"]["fit_limits"]):
                    holds.append("Obtain paired dimensional, position and surface finish readings.")
            if "boring" in detail:
                result["boring"] = detail["boring"]
                holds.append("Confirm cutting data, tool and fixture clearance, measured capability and cost basis.")
            result["drawing"] = sheet.solve(
                dict(
                    step="assembly.step",
                    title=case["machine"],
                    drawing=case["component"],
                    revision=case["component_revision"],
                ),
                out,
                asm,
            )
            links["General arrangement"] = "review/arrangement.pdf"
            if "quotes" in spec:
                result["cost"] = quote_bom(bom, spec["quotes"], out)
                links["Parts cost"] = "review/cost.csv"
                if result["cost"]["missing"]:
                    holds.append("Complete missing price sources before reporting a total.")
            if "plate" in spec:
                import plate

                job = spec["plate"]
                fields(job, "occurrence spec")
                key = job["occurrence"]
                article = next((a for a in bom if key in a["occurrences"].split()), None)
                check(article is not None, "unknown plate occurrence")
                drawing = resolve(job["spec"], env)
                check(
                    "step" not in drawing
                    and drawing["revision"] == article["revision"]
                    and drawing["material"] == article["material"],
                    "check drawing, material and revision",
                )
                drawing["step"] = f"parts/{key}.step"
                dest = out / "plate"
                dest.mkdir()
                result["plate"] = plate.solve(drawing, dest, asm)
                dump(dest / "inspection.json", result["plate"])
                links["Dimensioned part drawing"] = "review/plate/detail.pdf"
                links["Manufacturing rules"] = "review/plate/rules.csv"
                if result["plate"]["verification_failures"]:
                    holds.append("Manufacturing rules failed.")
                elif (dest / "profile.dxf").is_file():
                    links["Checked cut profile"] = "review/plate/profile.dxf"
    if "review" in spec:
        import review

        doc = spec["review"]
        check(
            doc["project"] == case["machine"] and doc["revision"] == case["revision"],
            "review identity mismatch",
        )
        register = review.solve(doc, out, src)
        dump(out / "register.json", register)
        links["Failure modes and engineering review"] = "review/review.html"
        result["open_risks"] = [
            row["id"] for row in register["risks"] if row["status"] != "verified"
        ]
        if result["open_risks"]:
            holds.append("Open failure actions require review.")
        if register["safety_or_high_severity_ids"]:
            holds.append("A safety or high-severity risk requires separate review.")
    result["state"] = "HOLD" if holds else "REVIEW_REQUIRED"
    result["artifacts"] = links
    dump(out / "summary.json", result)
    page = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
    <title>Engineering review</title><style>body{max-width:1050px;margin:5vw auto;padding:0 4%;font:16px/1.55 system-ui;color:#172f42}
    section,div{overflow:auto}table{border-collapse:collapse;width:100%}td,th{padding:9px;text-align:left;border-bottom:1px solid #cee1e4}
    th{background:#e8f2f2}a{color:#005d69}li{padding:.25rem}b{color:#a3421c}small{letter-spacing:.1em}</style>
    <small>MECHANICAL DESIGN WORKBENCH &nbsp; / &nbsp; REVIEW RECORD</small>"""
    page += (
        "<h1>"
        + escape(case["machine"])
        + "</h1><p>"
        + escape(
            " · ".join(
                [
                    case["component"],
                    case["component_revision"],
                    "Study " + case["revision"],
                    "Option " + str(run["selected"] or "none"),
                ]
            )
        )
        + "</p>"
    )
    page += "<b>" + escape(result["state"]) + "</b><p>" + escape(case["basis"]) + "</p>"
    page += "".join("<p>" + escape(item) + "</p>" for item in holds)
    if source_review:
        page += (
            "<h2>Source review</h2><p>"
            + escape(source_review["status"])
            + " · Unlinked numeric targets "
            + str(len(source_review["unlinked_targets"]))
            + ". Check omissions and remaining model assumptions separately.</p>"
        )
        page += table(
            "Values from the brief",
            [
                {
                    k: row.get(k, "")
                    for k in (
                        "id",
                        "source",
                        "unit",
                        "target",
                        "expected",
                        "actual",
                        "native_unit",
                        "state",
                        "reason",
                    )
                }
                for row in source_review["rows"]
            ],
        )
    attention = run["requirement_probes"]["attention"]
    if attention:
        page += f"<p>{attention} local formula responses need review. Inspect slopes, domains and saturation in the response table.</p>"
    if grid:
        from runcheck import rows

        page += f"""<h2>Operating variation</h2>
        <p>First after screening · Original duties <b>{escape(grid["nominal_screen_first"] or "none")}</b> · All included conditions <b>{escape(grid["robust_screen_first"] or "none")}</b></p>
        <p>{grid["loads"]} conditions per option · {grid["unreached"]} blocked · {grid["downstream_not_run"]} later checks not attempted</p>
        <p>Failures seen only when factors coincide at the governing duty · {grid["combined_failures"]}</p>
        <p>{escape(grid["scope"])}</p>"""
        comparisons = [
            dict(
                candidate=row["candidate"],
                requirement=row["requirement"],
                unit=row["unit"],
                original_duty=row["original_duty"],
                original_duty_margin=row["original_duty_margin"],
                worst_load=row["worst_load"],
                worst_margin=row["worst_margin"],
                complete=row["complete"],
            )
            for row in rows(study / "robustness.csv")
            if row["candidate"] == run["selected"] or row["combined_only"] == "True"
        ]
        if comparisons:
            page += table("Margins across operating conditions", comparisons[:30])
            page += "<p>Both margins include any requirement allowance. See robustness.csv for all comparisons. In Governing loads, nominal margin is the reserve before the allowance at that same load.</p>"
    search = run["details"]["search"]
    page += "<h2>Choice of design</h2><p>" + escape(search["explanation"]) + "</p>"
    if run["checked"]:
        page += table("Objectives in priority order", search["objectives"])
    page += table("First ranked rejections", search["earlier_rejections"])
    page += table("Governing loads", run["details"]["governing"]) + table(
        "Independent comparisons", result["checks"]
    )
    if result.get("interfaces"):
        page += table("Interface margins on reopened STEP files", result["interfaces"])
        page += "<p>Nominal rows exclude variation. Bounded rows include only the supplied dimensional and position allowances.</p>"
    if "cost" in result:
        page += table("Quoted parts only", [result["cost"]])
    if "stack" in result:
        page += table(
            "Worst-case tolerance",
            [{k: result["stack"][k] for k in ("nominal_mm", "worst_case_mm", "inside_limits")}],
        )
    page += "<h2>Review files</h2><ul>"
    for label, file in links.items():
        check((root / file).is_file(), "missing " + label)
        page += '<li><a href="' + quote(file) + '">' + escape(label) + "</a></li>"
    page += "</ul><p>Model predictions only. Confirm assumptions, interfaces, safety, manufacturing and measured performance before release.</p></html>"
    (root / "index.html").write_text(page, encoding="utf-8")
    return dict(
        state=result["state"],
        **({"source_status": source_review["status"]} if source_review else {}),
        holds=holds,
        artifacts=links,
        requirement_probes=run["requirement_probes"],
        integrity=run["integrity"],
    )
