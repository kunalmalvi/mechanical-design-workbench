"""Extract source-linked quantities and candidate methods. Never silently set a design limit."""

import re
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
        "production",
        r"shrinkage|production yield|process yield|scrap|machining|bending allowance|unit cost|tool reach",
        ["route"],
        "Operation sequence, yield basis, capability limits, batch and cost sources",
    ),
    (
        "supports",
        r"shaft\w*|bearing\w*|load path\w*|mount\w*|reactions?|supports?|brackets?|free (?:couple|torque)|bolt group\w*",
        ["transmission", "loadpath"],
        "Force and torque directions, bearing stations, load splits, ratings and mounting coordinates",
    ),
    (
        "service",
        r"maintenan\w*|disassembl\w*|remov\w*|tool access|assembl\w*|service\w*",
        ["service", "plate"],
        "Positioned parts, datum, withdrawal order, tool envelopes, access limits and process rules",
    ),
    (
        "structure",
        r"stress|strain|deflect\w*|force|load|strength|bending|beam|fea|stiffness|buckl\w*",
        ["stepped_beam", "solid"],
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
        r"shims?|gaps?|fit|toleranc\w*|clearance|interference|gd&t|stack\w*",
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
        r"torque|servo|motor\w*|actuator\w*|gear\w*|drive\w*",
        ["servo", "process", "transmission"],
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
        r"bolt\w*|preload|fastener\w*|joint\w*(?!\s+(?:yield|probability|distribution))",
        ["joint", "loadpath"],
        "Interface geometry, preload range, friction and external loads",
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
UNITS = r"INR|EUR|USD|JPY|GBP|(?i:samples?|trials?)|kg/m(?:³|\^3)|mm/s(?:²|\^2)?|m/s(?:²|\^2)?|N[ ·*]?m(?:m)?|W/K|J/K|L/min|m³/s|mm²|mm³|MPa|GPa|kPa|Pa|kN|mN|N|kW|W|kHz|Hz|rpm|rad/s|degC|(?i:degrees?\s+(?:celsius|fahrenheit|[cf]))|°[CF]|K|mm|cm|µm|μm|um|in(?:ch(?:es)?)?|ft|m|kg|g|ms|(?i:minutes?|seconds?|hours?|watts?|millimet(?:er|re)s?|newtons?)|min|s|h|%|°"
NUMBER = r"[+\-−]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+\-]?\d+)?"
MEASURE = re.compile(
    rf"(?<![\w.])(?<!\+/)(?P<value>{NUMBER})\s*(?P<unit>{UNITS})(?![\w/²³^])"
)
RELATIONS = {
    "<=": r"<=|≤|at or below|at or under|less than or equal to|at most|no more than|not (?:to )?exceed(?:ing)?|up to|maximum(?: of)?|max",
    ">=": r">=|≥|at or above|greater than or equal to|at least|no less than|minimum(?: of)?|min",
    "<": r"<|below|under|less than",
    ">": r">|above|over|greater than|more than",
    "±": r"±|\+/-",
    "=": r"=|exactly",
}


def scalars(text):
    """Recognize lists sharing a trailing unit. Keep each original number's span."""
    previous = 0
    for m in MEASURE.finditer(text):
        start = m.start()
        shared = []
        for _ in range(63):
            prefix = text[max(previous, start - 96) : start]
            prior = re.search(
                rf"(?<![\w.])({NUMBER})(?:,\s+(?:(?:and|or)\s+)?|\s+(?:and|or|to|through)\s+|\s*(?:[–—±]|\+/-)\s*)$",
                prefix,
                re.I,
            )
            if not prior or re.search(
                r"\b(?:seed|revision|rev|record|run|option|part|lot|id)\s*[#:=]?\s*$",
                prefix[: prior.start()],
                re.I,
            ):
                break
            start -= len(prefix) - prior.start()
            shared.append((start, start + len(prior[1]), prior[1], m["unit"], True))
        yield from reversed(shared)
        yield (m.start(), m.end(), m["value"], m["unit"], False)
        previous = m.end()


# A trailing unit can apply to an entire bracketed vector or limit list.
# Preserve character spans and flag the inferred unit on every element.
BRACKETED = re.compile(
    rf"\[\s*(?P<items>{NUMBER}(?:\s*,\s*{NUMBER}){{1,63}})\s*\]\s*(?P<unit>{UNITS})(?![\w/²³^])"
)
AXES = re.compile(
    rf"\b[xyzXYZ]\s*=\s*(?:±\s*)?(?P<first>{NUMBER})\s*,\s*[xyzXYZ]\s*=\s*(?:±\s*)?{NUMBER}\s*(?P<unit>{UNITS})(?![\w/²³^])"
)


SEED = re.compile(
    r"\b(?:random\s+)?seed(?:\s*[:=]\s*|\s+)(?P<number>\d+)\b(?![.,]\d)",
    re.I,
)


def quantities(text):
    items = list(scalars(text))
    for m in SEED.finditer(text):
        if not any(start <= m.start("number") < end for start, end, *_ in items):
            items.append((m.start(), m.end(), m["number"], "seed", False))
    for group in BRACKETED.finditer(text):
        for m in re.finditer(NUMBER, group["items"]):
            offset = group.start("items")
            items.append(
                (offset + m.start(), offset + m.end(), m[0], group["unit"], True)
            )
    for m in AXES.finditer(text):
        items.append((*m.span("first"), m["first"], m["unit"], True))
    yield from sorted(items, key=lambda v: v[0])


def brief(text):
    check(
        isinstance(text, str) and text.strip() and len(text) <= 16000,
        "provide 1–16000 characters",
    )
    suggestions = []
    for domain, pattern, tools, need in ROUTES:
        hits = list(
            dict.fromkeys(re.findall(r"\b(?:" + pattern + r")\b", text, flags=re.I))
        )
        if domain == "variation" and re.search(r"±|\+/-", text):
            hits.append("±" if "±" in text else "+/-")
        if hits:
            suggestions.append(
                dict(domain=domain, matched=hits[:8], methods=tools, confirm=need)
            )
    facts, flags = [], []
    for start, end, value, unit, inferred in quantities(text):
        before = text[max(0, start - 90) : start].rstrip()
        if inferred:
            flags.append("Confirm shared unit for " + value + " " + unit)
        relation = next(
            (
                k
                for k, pat in RELATIONS.items()
                if re.search(r"(?<!\w)(?:" + pat + r")\s*:?\s*$", before, re.I)
                or (k in {"<=", ">=", "<", ">", "=", "±"} and before.endswith(k))
            ),
            None,
        )
        clause = re.split(r"[;\n!?]|\.(?=\s)", before)[-1].strip()
        if (
            re.search(r"\d\s*(?:,|[-–—]|to|through|±|\+/-)\s*$", before, re.I)
            or (value.startswith(("-", "−")) and before[-1:].isdigit())
            or re.search(r"(?:\d|\.)[–-]$", before)
        ):
            flags.append(
                "Confirm the entire range, tolerance or grouped number near "
                + text[start:end]
            )
            relation = "±" if before.endswith(("±", "+/-")) else None
        if re.search(
            r"\b(?:avoid|never|except|not (?:below|above|under|over|less|more))\b",
            clause,
            re.I,
        ):
            flags.append("Review negation in " + clause)
            relation = None
        if unit == "seed":
            relation = None
            flags.append(
                "Confirm sampling seed "
                + value
                + " separately from physical quantities."
            )
        facts.append(
            dict(
                source=text[start:end],
                span=[start, end],
                shared_unit=inferred,
                context=clause,
                value_text=value,
                unit=unit,
                operator=relation,
            )
        )
    if not facts:
        flags.append("Supply quantities and units or map unsupported notation by hand.")
    if not any(x["operator"] and x["operator"] != "±" for x in facts):
        flags.append("Confirm acceptance criteria, directions and test conditions.")
    if not suggestions:
        flags.append("Define a custom model and independent reference before solving.")
    return dict(
        status="REVIEW_REQUIRED",
        quantities=facts,
        disciplines=suggestions,
        flags=list(dict.fromkeys(flags)),
        approved=False,
        scope="English review aid. Confirm source spans, units, missing values and model applicability. No limits applied.",
    )
