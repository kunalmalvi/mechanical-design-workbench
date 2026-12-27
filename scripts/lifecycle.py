"""Audit linked change requests, supplier revisions, standards, process risks and quality evidence."""

from caseio import check, fields, run, sha
from dfx_common import txt, rows, unique, output

RECORDS = {
    "change": "reason supersedes affected disposition retest",
    "supplier": "part manufacturer mpn lot qualification",
    "standard": "issuer designation edition applicability clause",
    "pfmea": "process mode cause consequence prevention detection",
    "control": "feature limits method frequency reaction",
    "apqp": "phase deliverable acceptance",
    "ppap": "customer part submission_level disposition",
    "maintenance": "component service_interval spares recovery",
    "validation": "method criterion result configuration",
}


def solve(c, out, base):
    """Review the stated scope only. Link records by ID and files by evidence ID."""
    fields(c, "machine revision required records attachments")
    machine = txt(c["machine"])
    rev = txt(c["revision"])
    req = rows(c["required"])
    check(set(req) <= RECORDS.keys(), "unsupported record scope")
    hashes = {}
    for k, v in c["attachments"].items():
        f = base / txt(v)
        check(f.is_file() and f.stat().st_size, "empty or missing file")
        hashes[txt(k)] = sha(f)
    seen = set()
    records = {}
    open_items = {}
    register = []

    def issue(k, note):
        open_items.setdefault(k, []).append(note)

    for r in rows(c["records"]):
        fields(r, "id type revision detail owner status links", "evidence reviewer action due")
        k = unique(r["id"], seen)
        kind = r["type"]
        records[k] = r
        check(
            kind in RECORDS and r["status"] in ("open", "rejected", "reviewed"),
            "unsupported record or status",
        )
        txt(r["owner"])
        fields(r["detail"], RECORDS[kind])
        for v in r["detail"].values():
            txt(v)
        check(
            isinstance(r["links"], list)
            and k not in r["links"]
            and all(txt(x) for x in r["links"]),
            "invalid links",
        )
        if txt(r["revision"]) != rev:
            issue(k, "wrong revision")
        refs = r.get("evidence", {})
        check(isinstance(refs, dict) and refs.keys() <= hashes.keys(), "undeclared evidence")
        for v in refs.values():
            txt(v)
        if r["status"] == "reviewed":
            check(
                refs and txt(r.get("reviewer")),
                "reviewed item needs a named reviewer and evidence locator",
            )
        else:
            txt(r.get("action"))
            txt(r.get("due"))
            issue(k, r["status"])
    for kind in sorted(set(req) - {v["type"] for v in records.values()}):
        issue("missing:" + kind, "no record")
    required_links = {
        "pfmea": {"control"},
        "control": {"validation"},
        "change": {"validation"},
        "ppap": {"control", "validation"},
    }
    for k, r in records.items():
        linked = set()
        for dep in r["links"]:
            if dep not in records:
                issue(k, "unresolved link " + dep)
            else:
                linked.add(records[dep]["type"])
        for dep in sorted(required_links.get(r["type"], set()) - linked):
            issue(k, "missing linked " + dep)
    changed = True
    while changed:
        changed = False
        for k, r in records.items():
            if k not in open_items and any(v in open_items for v in r["links"]):
                issue(k, "open upstream evidence")
                changed = True
    for k, r in records.items():
        register.append(
            dict(
                id=k,
                type=r["type"],
                revision=r["revision"],
                status=r["status"],
                owner=r["owner"],
                reviewer=r.get("reviewer", ""),
                issues=" | ".join(open_items.get(k, [])),
                links=" | ".join(r["links"]),
                evidence=str(r.get("evidence", {})),
                action=r.get("action", ""),
                due=r.get("due", ""),
                **r["detail"],
            )
        )
    output(out, "lifecycle.csv", register)
    return dict(
        machine=machine,
        revision=rev,
        unresolved_count=len(open_items),
        findings=open_items,
        evidence_sha256=hashes,
        scope="Reference and revision checks only. Verify disposition, applicable clauses, reviewer authority, process validation and customer approval separately.",
    )


if __name__ == "__main__":
    run(solve)
