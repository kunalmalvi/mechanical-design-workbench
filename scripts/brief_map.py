"""Compare source facts with explicit, dimensioned study fields. No evaluation of input text."""

from decimal import Decimal, localcontext
from copy import deepcopy
from caseio import check, fields, load, scalar
from dfx_common import txt
from intake import brief

# No key supplied in prose or by the map is used as a traversal instruction.
# Enumerate known numeric leaves and their native units from the actual case.
FIELDS = {
    "dynamics": {
        "M_kg": "kg",
        "K_N_m": "N/m",
        "C_Ns_m": "N*s/m",
        "x0_m": "m",
        "v0_m_s": "m/s",
        "max_step_s": "s",
        "cubic_N_m3": "N/m^3",
        "samples": "count",
    },
    "thermal": {
        "ambient_C": "degC",
        "ambient_W_K": "W/K",
        "capacitance_J_K": "J/K",
        "initial_C": "degC",
    },
    "flow": {
        "length_m": "m",
        "height_m": "m",
        "rho_kg_m3": "kg/m^3",
        "mu_Pa_s": "Pa*s",
        "drop_Pa": "Pa",
    },
    "solid": {"h_mm": "mm", "E_MPa": "MPa", "nu": "1"},
}


def targets(case):
    out = {}

    def add(key, path, value, unit, operator=None):
        if isinstance(value, list):
            for i, v in enumerate(value):
                add(f"{key}.{i}", [*path, i], v, unit, operator)
        elif type(value) in (int, float):
            check(key not in out, "duplicate study target")
            out[key] = dict(path=path, actual=scalar(value), unit=unit, operator=operator)

    for name, (value, u) in case.get("constants", {}).items():
        add("constants." + name, ["constants", name, 0], value, u)
    for load_id, load_case in case["loads"].items():
        for name, (value, u) in load_case.items():
            add(f"loads.{load_id}.{name}", ["loads", load_id, name, 0], value, u)
    for name, (u, *axis) in case.get("parameters", {}).items():
        for i, value in enumerate(axis):
            add(f"parameters.{name}.{i}", ["parameters", name, i + 1], value, u)
    for phase in ("screen", "validation"):
        part = case.get(phase, {})
        for i, r in enumerate(part.get("requirements", [])):
            add(
                f"{phase}.requirements.{r['id']}",
                [phase, "requirements", i, "limit"],
                r["limit"],
                r["unit"],
                r["op"],
            )
        for i, a in enumerate(part.get("analyses", [])):
            d = a["case"]
            solver = a["solver"]
            stem = f"{phase}.analyses.{a['id']}."
            path = [phase, "analyses", i, "case"]
            if solver == "convergence":
                solver = d["solver"]
                d = d["model"]
                path.append("model")
                stem += "model."
            for key, u in FIELDS.get(solver, {}).items():
                if key in d:
                    add(stem + key, [*path, key], d[key], u)
            if solver == "dynamics":
                for j, row in enumerate(d["forces_s_N"]):
                    for k, item in enumerate(row):
                        add(
                            stem + f"forces_s_N.{j}.{k}",
                            [*path, "forces_s_N", j, k],
                            item,
                            "s" if k == 0 else "N",
                        )
                for key, u in (("force_N", "N"), ("low_Hz", "Hz"), ("high_Hz", "Hz")):
                    if key in d.get("frequency_response", {}):
                        add(
                            stem + "frequency_response." + key,
                            [*path, "frequency_response", key],
                            d["frequency_response"][key],
                            u,
                        )
            if solver == "thermal":
                for j, row in enumerate(d["phases"]):
                    for key, u in (("duration_s", "s"), ("heat_W", "W")):
                        if key in row:
                            add(stem + f"phases.{j}.{key}", [*path, "phases", j, key], row[key], u)
    return out


def family(u):
    """Preserve engineering meaning even when dimensions alone coincide."""
    import re

    if u == "count":
        return "count"
    if re.search(r"\b(?:rpm|revolution|radian|rad|deg|degree)s?\b", u):
        return "angular"
    if re.fullmatch(r"(?:[kmM]?J|joules?)", u):
        return "energy"
    if re.fullmatch(r"(?:[km]?N\*?m{1,2}|k?Nm{1,2})", u.replace(" ", "")):
        return "torque"
    return ""


def native(fact, target):
    from engineering_math import U, unit, FORMULA_CONTEXT

    source = fact["canonical_unit"]
    dest = target["unit"]
    check(family(source) == family(dest), "different quantity kinds")
    value = Decimal(fact["normalized_value"])
    check(
        value.is_finite()
        and len(value.as_tuple().digits) <= 34
        and -320 <= value.adjusted() <= 308,
        "unsupported precision",
    )
    with localcontext(FORMULA_CONTEXT):
        answer = U.Quantity(value, unit(source)).to(unit(dest)).magnitude
    if dest == "count":
        check(0 < answer <= 500000 and answer == answer.to_integral_value(), "invalid sample count")
        return int(answer)
    result = scalar(float(answer))
    check(
        Decimal(str(result)) == answer, "native value needs a separately reviewed rounding decision"
    )
    return result


def review(case, folder):
    raw = folder / "brief.txt"
    mapping = folder / "brief-map.json"
    if not raw.exists():
        check(not mapping.exists(), "brief-map.json requires brief.txt")
        return None, None
    # Preserve CRLFs and the byte digest. Offsets refer to decoded Unicode characters.
    info = brief(raw.read_bytes().decode("utf-8"))
    dest = targets(case)
    result = dict(
        status="UNLINKED",
        brief_sha256=info["brief_sha256"],
        rows=[],
        holds=[],
        unlinked_targets=sorted(dest),
        approved=False,
    )
    if not mapping.exists():
        return info, result
    spec = load(mapping)
    fields(spec, "brief_sha256 bindings basis", "omissions")
    result["basis"] = txt(spec["basis"])
    bindings = spec["bindings"]
    omissions = spec.get("omissions", {})
    check(
        isinstance(bindings, dict) and isinstance(omissions, dict), "use mappings keyed by fact ID"
    )

    def hold(code, key, reason):
        result["holds"].append(dict(code="BRIEF_" + code, id=key, phase="brief", message=reason))

    def done():
        result["status"] = "REVIEW_REQUIRED" if result["holds"] else "MATCHED"
        return info, result

    if spec["brief_sha256"] != info["brief_sha256"]:
        hold("CHANGED", "source", "The brief changed. Review source spans and rebuild the map.")
        return done()
    facts = {r["id"]: r for r in info["quantities"] + info["unparsed"]}
    for key in sorted((bindings.keys() | omissions.keys()) - facts.keys()):
        hold("UNKNOWN_FACT", key, "Unknown source number.")
    if not bindings:
        hold("EMPTY", "source", "Map at least one quantity.")
    seen = set()
    for key, fact in facts.items():
        record = {
            k: fact[k]
            for k in (
                "id",
                "source",
                "span",
                "unit",
                "unit_span",
                "operator",
                "role",
                "shared_unit",
            )
            if k in fact
        }
        if key in omissions and key not in bindings:
            result["rows"].append(dict(record, state="OMITTED", reason=txt(omissions[key])))
            continue
        if key not in bindings or key in omissions:
            hold("UNACCOUNTED", key, "Bind this number or document one reason for its omission.")
            continue
        names = bindings[key] if isinstance(bindings[key], list) else [bindings[key]]
        check(
            0 < len(names) <= 100 and all(isinstance(name, str) for name in names),
            "invalid binding list",
        )
        for name in names:
            if name not in dest or name in seen:
                hold("TARGET", key, "Unknown, computed or duplicate target " + name)
                continue
            seen.add(name)
            t = dest[name]
            op = fact.get("operator")
            if fact.get("role") in (None, "ambiguous", "tolerance", "setting"):
                hold("AMBIGUOUS", key, "Review the notation or account for this number separately.")
                continue
            if (op not in (None, "=") or t["operator"]) and op != t["operator"]:
                hold(
                    "OPERATOR",
                    key,
                    "Comparison differs for " + name + ". Preserve strict and inclusive limits.",
                )
                continue
            try:
                expected = native(fact, t)
            except (ValueError, TypeError, ArithmeticError) as exc:
                hold(
                    "UNITS",
                    key,
                    "Check conversion to " + t["unit"] + " for " + name + ". " + str(exc),
                )
                continue
            same = Decimal(str(expected)) == Decimal(str(t["actual"]))
            if not same:
                hold(
                    "VALUE_MISMATCH",
                    key,
                    f"{name} expects {expected} {t['unit']} from the brief, found {t['actual']}.",
                )
            result["rows"].append(
                dict(
                    record,
                    target=name,
                    path=t["path"],
                    native_unit=t["unit"],
                    expected=expected,
                    actual=t["actual"],
                    state="MATCHED" if same else "DIFFERENT",
                )
            )
    result["unlinked_targets"] = sorted(dest.keys() - seen)
    axes = {k.rsplit(".", 1)[0] for k in seen if k.startswith("parameters.")}
    for key in result["unlinked_targets"]:
        if key.rsplit(".", 1)[0] in axes:
            hold("PARTIAL_AXIS", key, "Map every option on a source-linked parameter axis.")
    return done()


def proposal(case, review):
    """Return a separate candidate case. Never write the workspace or authorize a solve."""
    import design, acceptance

    check(review and review["status"] != "UNLINKED", "a reviewed brief map is required")
    check(
        all(h["code"] == "BRIEF_VALUE_MISMATCH" for h in review["holds"]),
        "resolve the source mapping before drafting",
    )
    result = deepcopy(case)
    for row in review["rows"]:
        if row["state"] != "DIFFERENT":
            continue
        obj = result
        for k in row["path"][:-1]:
            obj = obj[k]
        obj[row["path"][-1]] = row["expected"]
    design.validate(
        {k: v for k, v in result.items() if k not in ("basis_files", "evidence_identity")}
    )
    for axis in result.get("parameters", {}).values():
        design.axis(axis)
    coverage = acceptance.coverage(result)
    check(not coverage["holds"], "resolve case coverage before drafting")
    return result
