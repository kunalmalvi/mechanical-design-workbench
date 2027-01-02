"""Extract source-linked quantities and candidate methods. Never silently set a design limit."""

import re
import hashlib
from decimal import Decimal, InvalidOperation
from caseio import check

# These are review recommendations. Only an approved design case selects executable adapters.
ROUTES = [
    (
        "variation",
        r"variation|varies|uncertaint\w*|monte carlo|sensitivity|robust|toleranc\w*|joint yield|uniform distributions?|sampling",
        ["variation", "stack"],
        "Dimension ranges, common sources, process distributions and acceptance limits",
    ),
    (
        "component",
        r"springs?|buckl\w*|columns?|wear|shaft fatigue|fillet welds?",
        ["component"],
        "Loading basis, corrected fatigue strength, geometry, derating and material evidence",
    ),
    (
        "boring",
        r"boring bars?|single.point boring|finish boring|rough boring|pre.?bores?|bore machining",
        ["boring"],
        "Controlled through bores, stock limits, bar stiffness, cutting data, machine limits and shop rates",
    ),
    (
        "routing",
        r"manufacturing routes?|milling|turning|drilling|tapping|grinding|sheet[ -]metal|welding|fillet welds?|press brakes?",
        ["routing"],
        "Common drawing limits, ordered operations, qualified tools, batch size, yields and rates",
    ),
    (
        "production",
        r"shrinkage|production yield|process yield|scrap|machining|bending allowance|unit cost|tool reach",
        ["route"],
        "Operation sequence, yield basis, capability limits, batch and cost sources",
    ),
    (
        "supports",
        r"keyways?|keyseats?|rotors?|critical speeds?|shaft\w*|bearing\w*|load path\w*|mount\w*|reactions?|supports?|brackets?|free (?:couple|torque)|bolt group\w*|through[- ]bolts?|bolt patterns?|bolted plates?",
        ["transmission", "rotor", "loadpath"],
        "Force and torque directions, bearing stations, load splits, ratings and mounting coordinates",
    ),
    (
        "service",
        r"maintenan\w*|disassembl\w*|remov\w*|tool access|socket (?:access|clearance)|assembl\w*|service\w*",
        ["service", "plate"],
        "Positioned parts, datum, withdrawal order, tool envelopes, access limits and process rules",
    ),
    (
        "structure",
        r"stress|strain|deflect\w*|force|load|strength|bending|beam|fea|stiffness|rainflow|fatigue|buckl\w*",
        ["stepped_beam", "member", "solid"],
        "Load path, constraints, section, material and load envelope",
    ),
    (
        "dynamics",
        r"vibrat\w*|resonan\w*|modal|damping|isolat\w*|natural frequenc\w*",
        ["dynamics", "modal"],
        "Mass, stiffness, damping, excitation range and supports",
    ),
    (
        "thermal",
        r"heat\w*|cool\w*|temperature\w*|hot|thermal|overheat\w*",
        ["thermal"],
        "Heat input by phase, ambient range, capacitance and thermal conductances",
    ),
    (
        "fluid",
        r"flow|cfd|channel|pressure|fluid\w*|pump\w*|duct\w*",
        ["flow", "convergence"],
        "Fluid properties, flow regime, geometry, boundary data and mesh check",
    ),
    (
        "fit",
        r"shims?|gaps?|fit|through bores?|boring bars?|surface finish|position zones?|datum frames?|mmc|rfs|toleranc\w*|clearance|interference|gd&t|stack\w*",
        ["stack"],
        "Datums, signed dimensions, tolerance bounds and allowable gap",
    ),
    (
        "mechanisms",
        r"cam|motion|collision|travel|robot\w*|kinematic\w*|stroke|linkages?|hinge\w*|crank\w*|sliders?|four.bar|singularit\w*",
        ["kinematics", "articulation", "cam", "sweep", "robot"],
        "Joints, travel, velocity, keep-out regions and cycle",
    ),
    (
        "drives",
        r"torque|servo|motor\w*|actuator\w*|backlash|press fits?|interference fits?|couplings?|keyways?|splines?|retaining rings?|involute\w*|pinions?|gear\w*|drive\w*",
        ["servo", "process", "transmission", "spur", "drivetrain"],
        "Duty cycle, transmission, inertia and speed-torque curve",
    ),
    (
        "controls",
        r"plc|sensor\w*|ladder|interlock\w*|control\w*|structured text",
        ["plc", "commission", "twin"],
        "I/O contract, scan time, transitions and failure response",
    ),
    (
        "joints",
        r"bolt\w*|preload|fastener\w*|thread (?:engagement|stripping)|clamp (?:force|loss)|joint\w*(?!\s+(?:yield|probability|distribution))",
        ["joint", "loadpath"],
        "Interface geometry, full thread lengths, installed preload, loss, friction, paired loads and fatigue basis",
    ),
    (
        "forming",
        r"wire drawing|drawbench|rolling|forming|extrusion",
        ["process", "wireline"],
        "Material curve, reduction schedule, friction and throughput",
    ),
    (
        "geometry",
        r"step|cad|dxf|machin(?:ing|ed)|drawing\w*|assembly|assemblies",
        ["assembly", "plate"],
        "Interfaces, feature dimensions, stock and manufacturing process",
    ),
    (
        "review",
        r"dfmea|dfma|cost\w*|reliability|safety|serviceability|usability|security|bom|manufactur\w*",
        ["review", "dfma", "dfx"],
        "Evidence, cost sources, operating life, failure modes and action owners",
    ),
]
# Prefer whole compound units. A partial match such as N in N/furlong is unsafe.
UNITS = (
    r"(?:k?N[ \t·*]*s[ \t]*/[ \t]*m{1,2}|k?N[ \t]*/[ \t]*m{1,2}(?:[²³]|\^?[23])?|"
    r"kg[ \t]*/[ \t]*m(?:³|\^?3)|m{1,2}(?:[²³]|\^?[23])?\s*/\s*s(?:²|\^?2)?|"
    r"k?N[ \t·*]*m{1,2}|Pa[ \t·*]+s|[kM]?W\s*/\s*K|k?J\s*/\s*K|L\s*/\s*min|rad\s*/\s*s|km\s*/\s*h|"
    r"(?i:degrees?\s+(?:celsius|fahrenheit|[cf])|minutes?|seconds?|hours?|milliseconds?|watts?|millimet(?:er|re)s?|met(?:er|re)s?|kilograms?|newtons?|samples?|trials?|inches|inch)|"
    r"INR|EUR|USD|JPY|GBP|m{1,2}(?:[²³]|\^?[23])|MPa|GPa|kPa|Pa|bar|psi|kN|mN|N|MW|kW|W|kJ|J|kHz|Hz|rpm|rad|deg[CF]|°[CF]|K|mm|cm|µm|μm|um|in|ft|m|kg|g|ms|min|s|h|%|°)"
)
# In a vector commas delimit components. Outside vectors use English group separators.
PLAIN = r"[+\-−]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+\-−]?\d+)?"
NUMBER = r"[+\-−]?(?:[1-9]\d{0,2}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)(?:[eE][+\-−]?\d+)?"
SUFFIX = rf"(?P<unit>{UNITS})(?![\w/²³^]|[ \t]*[/*·^])"
MEASURE = re.compile(
    rf"(?<![\w.])(?<!\+/)(?P<value>{NUMBER})[ \t]*(?:(?P<chart>(?i:chart|output|plot|time|recorded))[ \t]+(?=(?i:samples?\b)))?{SUFFIX}"
)
BRACKETED = re.compile(rf"\[\s*(?P<items>{PLAIN}(?:\s*,\s*{PLAIN}){{1,63}})\s*\][ \t]*{SUFFIX}")
SEED = re.compile(r"\b(?:random\s+)?seed(?:\s*[:=]\s*|\s+)(?P<number>\d+)\b(?![.,]\d)", re.I)
JOIN = re.compile(
    rf"(?<![\w.])(?P<value>{NUMBER})(?P<join>,[ \t]+(?:(?:and|or)\s+)?|[ \t]+(?:and|or|to|through|versus|vs\.?)\s+|[ \t]*(?:[-–—±]|\+/-)[ \t]*)$",
    re.I,
)
AXIS = re.compile(rf"\b[xyz]\s*=\s*(?:±\s*)?(?P<value>{NUMBER})\s*,\s*[xyz]\s*=\s*(?:±\s*)?$", re.I)
ID_PREFIX = re.compile(
    r"\b(?:seed|revision|rev|record|run|option|part|lot|id|model|version|step|item|figure|test|drawing|example|batch|serial|job|spec)\s*[#:=]?\s*$",
    re.I,
)
RELATIONS = {
    "<=": r"<=|≤|at or below|at or under|less than or equal to|at most|no more than|not (?:to )?exceed(?:ing)?|up to|maximum(?: of)?|max",
    ">=": r">=|≥|at or above|greater than or equal to|at least|no less than|minimum(?: of)?|min",
    "<": r"<|below|under|less than",
    ">": r">|above|over|greater than|more than",
    "±": r"±|\+/-",
    "=": r"=|exactly",
}
WORDS = {
    "millisecond": "ms",
    "milliseconds": "ms",
    "second": "s",
    "seconds": "s",
    "minute": "min",
    "minutes": "min",
    "hour": "h",
    "hours": "h",
    "watts": "W",
    "watt": "W",
    "newton": "N",
    "newtons": "N",
    "kilogram": "kg",
    "kilograms": "kg",
    "inch": "inch",
    "inches": "inch",
    "in": "inch",
    "sample": "count",
    "samples": "count",
    "trial": "count",
    "trials": "count",
    "seed": "seed",
}


def canonical(unit):
    lower = unit.lower()
    if lower in WORDS:
        return WORDS[lower]
    if lower.startswith("degree"):
        return "deg" + lower.split()[-1][0].upper()
    if lower.startswith("millimet"):
        return "mm"
    if lower.startswith(("meter", "metre")):
        return "m"
    u = (
        re.sub(r"[ \t·*]", "", unit)
        .replace("²", "^2")
        .replace("³", "^3")
        .replace("µ", "u")
        .replace("μ", "u")
    )
    u = re.sub(r"([ms])([23])", r"\1^\2", u)
    if u == "°":
        return "deg"
    if re.fullmatch("k?Nm{1,2}", u):
        return u.replace("N", "N*")
    return u.replace("Ns/", "N*s/").replace("Pas", "Pa*s").replace("°", "deg")


def broken(text, start):
    """Refuse numeric tails of unsupported fractions, decimals, IDs and digit groups."""
    return bool(
        re.search(
            r"\d[,./]$|\d[ \t]*/[ \t]*$|\d[ \t]+$|\d[,\.]\s*[-+]$", text[max(0, start - 32) : start]
        )
    )


def token(match, unit_span, *, shared=False, span=None, offset=0, name="value"):
    start, end = match.span(name)
    value = [start + offset, end + offset]
    return dict(span=span or value, value_span=value, unit_span=list(unit_span), shared_unit=shared)


def quantities(text):
    groups = []
    for m in MEASURE.finditer(text):
        start = m.start()
        if m["unit"] == "in" and re.match(
            r"\s+(?:a|an|the|each|series|parallel|total|place|this)\b", text[m.end() :], re.I
        ):
            continue
        if broken(text, start):
            continue
        row = token(m, m.span("unit"), span=list(m.span()))
        group = [row]
        kind = "list"
        # In 4-7 mm the dash is a separator. Preserve signed values such as -7 mm.
        if m["value"].startswith("-") and start and text[start - 1].isdigit():
            row["span"][0] += 1
            row["value_span"][0] += 1
            start += 1
        for _ in range(63):
            offset = max(0, start - 128)
            prefix = text[offset:start]
            prior = AXIS.search(prefix) or JOIN.search(prefix)
            if not prior or ID_PREFIX.search(prefix[: prior.start()]):
                break
            if prior.re == AXIS:
                kind = "axes"
            else:
                sep = prior["join"].strip().lower()
                if sep in ("-", "–", "—", "through", "to"):
                    kind = "range"
                if sep in ("±", "+/-"):
                    kind = "tolerance"
            index = offset + prior.start("value")
            if broken(text, index):
                break
            group.append(token(prior, m.span("unit"), shared=True, offset=offset))
            start = offset + prior.start()
            if kind in ("axes", "tolerance"):
                break
        if (
            len(group) == 2
            and kind == "list"
            and re.search(r"\bbetween\s*$", text[max(0, start - 32) : start], re.I)
        ):
            kind = "range"
        if not (len(group) == 1 and row["span"][0] != m.start()):
            groups.append((kind, list(reversed(group))))
    for m in BRACKETED.finditer(text):
        groups.append(
            (
                "vector",
                [
                    token(v, m.span("unit"), shared=True, offset=m.start("items"), name=0)
                    for v in re.finditer(PLAIN, m["items"])
                ],
            )
        )
    for m in SEED.finditer(text):
        index = m.start() + m[0].lower().index("seed")
        groups.append(("seed", [token(m, (index, index + 4), span=list(m.span()), name="number")]))
    return sorted(groups, key=lambda group: group[1][0]["span"][0])


def relation(before, unit, after):
    clause = re.split(r"[;\n!?]|\.(?=\s)", before)[-1].strip()
    local = re.split(r",\s+|\band\b", clause, flags=re.I)[-1].strip()
    op = next(
        (
            k
            for k, p in RELATIONS.items()
            if re.search(r"(?<!\w)(?:" + p + r")\s*:?\s*$", before, re.I)
            or before.endswith(k)
            or (k == "±" and before.endswith("+/-"))
        ),
        None,
    )
    if unit == "seed":
        return None, "setting"
    if re.search(
        r"\b(?:avoid|never|except|unless|without|not(?! (?:to )?exceed)|approximately|approx|roughly|about|around|nearly|within)\b|[~≈]",
        local,
        re.I,
    ):
        return None, "ambiguous"
    if (
        re.search(r"\bunder\s*$", local, re.I)
        and unit in {"N", "mN", "kN", "N*m", "N*mm", "Pa", "kPa", "bar", "MPa", "psi"}
        and not re.search(
            r"\b(?:force|load|pressure|torque|thrust|weight)\s*(?:must be|is|stays?)?\s*under$",
            local,
            re.I,
        )
    ):
        return None, "condition"
    if unit in {"s", "ms", "min", "h"} and re.search(
        r"\b(?:over|for|during|across)\s*$", local, re.I
    ):
        if not re.search(
            r"\b(?:timeout|runtime|time|duration|delay|takes?|lasts?|exceeds?|latency|for|more than)(?: must be| is| should be)?\s+over$",
            local,
            re.I,
        ):
            return None, "duration"
    suffix = re.match(r"[ \t]+(max(?:imum)?|min(?:imum)?)(?=[.,;!?]|\s*$)", after, re.I)
    if suffix:
        constraint = "<=" if suffix[1].lower().startswith("max") else ">="
        if op and op != constraint:
            return None, "ambiguous"
        op = constraint
    if op is None:
        m = re.search(
            r"\b(maximum|minimum|max|min|allowed)\s+(?:absolute\s+)?(?:travel|displacement|motion|duration|force|load|temperature|stress|pressure|speed|torque|deflection|clearance|gap|mass)\s*(?:of|is|:)?$",
            local,
            re.I,
        )
        if m:
            if m[1].lower() == "allowed":
                return None, "ambiguous"
            op = ">=" if m[1].lower().startswith("min") else "<="
    if op in ("<=", "<"):
        return op, "upper_limit"
    if op in (">=", ">"):
        return op, "lower_limit"
    if op == "±":
        return op, "tolerance"
    if unit == "count":
        return op, "sample_count"
    if re.search(r"\b(?:at|under|during|with|ambient|room|operating at)\s*$", local, re.I):
        return None, "condition"
    return op, "setpoint" if op else "quantity"


def brief(text):
    check(
        isinstance(text, str) and text.strip() and len(text) <= 16000, "provide 1–16000 characters"
    )
    suggestions = []
    for domain, pattern, tools, need in ROUTES:
        hits = list(dict.fromkeys(re.findall(r"\b(?:" + pattern + r")\b", text, flags=re.I)))
        if domain == "variation" and re.search(r"±|\+/-", text):
            hits.append("±" if "±" in text else "+/-")
        if hits:
            suggestions.append(dict(domain=domain, matched=hits[:8], methods=tools, confirm=need))
    facts, flags, groups = [], [], []
    covered = bytearray(len(text))
    for kind, items in quantities(text):
        ids = []
        for item in items:
            start, end = item["span"]
            if any(covered[slice(*item["value_span"])]):
                continue
            a, b = item["value_span"]
            u, v = item["unit_span"]
            raw = text[a:b]
            unit = text[u:v]
            native = canonical(unit)
            before = text[max(0, start - 140) : start].rstrip()
            clause = re.split(r"[;\n!?]|\.(?=\s)", before)[-1].strip()
            op, role = relation(before, native, text[end : end + 32])
            key = f"Q{len(facts) + 1:03d}"
            if ids and role == "quantity" and kind == "list" and facts[-1]["role"] == "condition":
                role = "condition"
            if item["shared_unit"]:
                flags.append("Confirm shared unit for " + raw + " " + unit)
            if role == "ambiguous":
                flags.append("Review direction or negation at " + key)
            if role == "setting":
                flags.append(
                    "Confirm sampling seed " + raw + " separately from physical quantities."
                )
            try:
                value = str(Decimal(raw.replace(",", "").replace("−", "-")))
            except InvalidOperation:
                flags.append("Unrepresentable exponent. Restate the numeric value.")
                continue
            ids.append(key)
            facts.append(
                dict(
                    id=key,
                    source=text[start:end],
                    context=clause,
                    value_text=raw,
                    normalized_value=value,
                    unit=unit,
                    canonical_unit=native,
                    operator=op,
                    role=role,
                    **item,
                )
            )
            for i, j in [item["span"], item["unit_span"]]:
                covered[i:j] = b"1" * (j - i)
        if len(ids) > 1:
            groups.append(dict(kind=kind, members=ids))
            if kind in ("range", "tolerance", "vector", "axes"):
                flags.append("Confirm " + kind + " semantics for " + ", ".join(ids))
    # Explicit units can appear on both endpoints as well.
    grouped = {key for g in groups for key in g["members"]}
    for a, b in zip(facts, facts[1:]):
        if a["id"] in grouped or b["id"] in grouped:
            continue
        sep = text[a["span"][1] : b["span"][0]].strip().lower()
        if sep in ("to", "through", "-", "–", "—", "±", "+/-") or (
            sep == "and" and a["context"].lower().endswith("between")
        ):
            kind = "tolerance" if sep in ("±", "+/-") else "range"
            pair = [a["id"], b["id"]]
            groups.append(dict(kind=kind, members=pair))
            grouped.update(pair)
            flags.append("Confirm " + kind + " semantics for " + ", ".join(pair))
    groups.sort(key=lambda g: int(g["members"][0][1:]))
    # Link adjacent loads and limits within one sentence. Treat this as review context only.
    clauses = {}
    breaks = iter(m.end() for m in re.finditer(r"[;\n!?]|\.(?=\s)", text))
    boundary = next(breaks, len(text) + 1)
    for q in facts:
        k = q["span"][0]
        while k >= boundary:
            boundary = next(breaks, len(text) + 1)
        entry = clauses.setdefault(boundary, dict(conditions=[], limits=[]))
        if q["role"] in ("duration", "condition"):
            entry["conditions"].append(q["id"])
        if q["role"] in ("upper_limit", "lower_limit"):
            entry["limits"].append(q["id"])
    conditions = [v for v in clauses.values() if v["conditions"]]
    unknown = []
    for m in re.finditer(r"(?<!\w)" + PLAIN, text):
        if not any(covered[m.start() : m.end()]):
            unknown.append(dict(id=f"U{len(unknown) + 1:03d}", span=list(m.span()), source=m[0]))
    if unknown:
        flags.append("Review unparsed numbers, identifiers and unsupported notation.")
    if not facts:
        flags.append("Supply quantities and units or map unsupported notation by hand.")
    if not any(x["operator"] in ("<", ">", "<=", ">=") for x in facts):
        flags.append("Confirm acceptance criteria, directions and test conditions.")
    if not suggestions:
        flags.append("Define a custom model and independent reference before solving.")
    return dict(
        status="REVIEW_REQUIRED",
        brief_sha256=hashlib.sha256(text.encode()).hexdigest(),
        quantities=facts,
        groups=groups,
        conditions=conditions,
        unparsed=unknown,
        disciplines=suggestions,
        flags=list(dict.fromkeys(flags)),
        approved=False,
        scope="English review aid. Verify source spans, units, grouping, conditions and model applicability before mapping.",
    )
