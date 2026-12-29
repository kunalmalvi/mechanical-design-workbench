"""Read an offline design catalogue, with optional family, field and unit filters."""

from pathlib import Path
from caseio import check, fields, load, sha, scalar
from dfx_common import rows, unique, txt
from engineering_math import name, qty, number

DEFAULT = Path(__file__).resolve().parents[1] / "assets/cases/component-library.json"


def validate(cat):
    fields(cat, "issue items")
    txt(cat["issue"])
    seen = set()
    parts = set()
    for item in rows(cat["items"]):
        fields(item, "id manufacturer mpn source basis data", "family")
        name(unique(item["id"], seen))
        for k in ("manufacturer", "mpn", "source"):
            txt(item[k])
        check(
            item["basis"] in ("published", "exercise", "project"), "unknown source classification"
        )
        if "family" in item:
            name(item["family"])
        if item["basis"] == "published":
            ident = tuple(item[k].strip().casefold() for k in ("manufacturer", "mpn"))
            check(ident not in parts, "duplicate published manufacturer part")
            parts.add(ident)
        check(isinstance(item["data"], dict) and item["data"], "empty catalogue record")
        for field, q in item["data"].items():
            name(field)
            check(isinstance(q, list) and len(q) == 2, "supply magnitude and unit")
            qty(*q)
    return cat


def find(path=DEFAULT, family=None, limits=(), query=None):
    before = sha(path)
    cat = validate(load(path))
    criteria = []
    for key, op, value, unit in limits:
        check(op in ("min", "max", "eq"), "choose min, max or eq")
        qty(1, unit)
        criteria.append((name(key), op, scalar(float(value)), unit))
    matches = []
    excluded = []
    for item in cat["items"]:
        if family and item.get("family") != family:
            continue
        if query and not any(
            query.casefold() in item[k].casefold() for k in ("id", "manufacturer", "mpn")
        ):
            continue
        reasons = []
        for k, op, v, u in criteria:
            if k not in item["data"]:
                reasons.append(k + " missing")
                continue
            actual = number(qty(*item["data"][k]), u)
            if not {"min": actual >= v, "max": actual <= v, "eq": actual == v}[op]:
                reasons.append(f"{k} {actual} {u} outside {op} {v}")
        if reasons:
            excluded.append(dict(id=item["id"], reasons=reasons))
        else:
            matches.append(item)
    check(sha(path) == before, "catalogue changed during search")
    return dict(
        issue=cat["issue"],
        sha256=before,
        matches=matches,
        excluded=excluded,
        scope="Field filters only. Verify the source revision, operating conditions, interfaces and omitted ratings before substitution.",
    )
