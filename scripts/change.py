"""Record and localize removed and added solid material between aligned STEP revisions."""

from cad import inspect_step, metrics
from caseio import fields, check, run, scalar, sha
from dfx_common import txt, rows


def solve(c, out, base):
    fields(
        c,
        "component old_revision new_revision old_step new_step request owner impacted_checks volume_tol_mm3",
    )
    for k in ("component", "old_revision", "new_revision", "request", "owner"):
        txt(c[k])
    check(c["old_revision"] != c["new_revision"], "revisions must differ")
    impacted = [txt(k) for k in rows(c["impacted_checks"])]
    a, b = [base / c[k] for k in ("old_step", "new_step")]
    old, new = map(inspect_step, (a, b))
    check(len(old) == len(new) == 1, "compare one component at a time in the same coordinates")
    p, q = old[0], new[0]
    tol = scalar(c["volume_tol_mm3"], 0)
    result = {}
    parts = {}
    for kind, x, y in (("added", q, p), ("removed", p, q)):
        difference = x.cut(y)
        check(difference.isValid(), "Boolean difference failed")
        parts[kind] = [metrics(s) for s in difference.Solids()]
        result[kind + "_mm3"] = sum(row["volume_mm3"] for row in parts[kind])
        if parts[kind]:
            path = out / (kind + ".step")
            difference.exportStep(str(path))
            from cad import verify

            verify(path, {str(i): s for i, s in enumerate(difference.Solids())})
    check(
        abs((q.Volume() - p.Volume()) - (result["added_mm3"] - result["removed_mm3"]))
        <= max(1e-6, 1e-8 * max(p.Volume(), q.Volume())),
        "volume balance failed",
    )
    total = sum(result.values())
    changed = total > tol
    return dict(
        result,
        component=c["component"],
        old_sha256=sha(a),
        new_sha256=sha(b),
        regions=parts,
        changed_volume_mm3=total,
        requires_recheck=impacted,
        verification_failures=int(changed),
        status="CHANGE_REVIEW" if changed else "WITHIN_VOLUME_LIMIT",
        scope="Geometry only. Recheck all named dependencies even if PMI, material or process alone changed.",
    )


if __name__ == "__main__":
    run(solve)
