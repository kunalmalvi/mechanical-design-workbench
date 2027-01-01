"""Pair numerical screens with the corresponding measurement-backed validation."""

from caseio import check, fields

COUPLED = {"drivetrain", "boring"}


def expand(a, study):
    """Expose the assembly and original inputs to dependency and challenge tracking."""
    kind = a["solver"]
    if kind not in COUPLED:
        return a
    spec = a["case"]
    if "from_screen" in spec:
        fields(spec, "from_screen")
        matches = [
            x
            for x in study["screen"].get("analyses", [])
            if x["id"] == spec["from_screen"] and x["solver"] == kind
        ]
        check(len(matches) == 1, f"require one {kind} screen")
        spec = matches[0]["case"]
    check(
        "model" not in spec and "measured" not in spec,
        "assembly and measurement overrides prohibited",
    )
    return dict(a, case=dict(spec, model=study["assembly"]))


def links(c):
    for kind in sorted(COUPLED):
        screens, installed = [], []
        for phase in ("screen", "validation"):
            for a in c.get(phase, {}).get("analyses", []):
                if a["solver"] != kind:
                    continue
                check("assembly" in c, kind + " needs an assembly")
                if phase == "screen":
                    check("from_screen" not in a["case"], "screen defines the duty")
                    screens.append(a["id"])
                else:
                    fields(a["case"], "from_screen")
                    installed.append(a["case"]["from_screen"])
        check(
            len(set(screens)) == len(screens) and sorted(screens) == sorted(installed),
            f"pair each {kind} screen with one installed validation",
        )
