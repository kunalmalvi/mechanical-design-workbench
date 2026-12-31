"""CalculiX B32 static and eigenvalue comparisons. Replay uses the recorded solver files."""

import math
import os
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path

from caseio import check, count, dump, fields, load, scalar, sha
from dfx_common import rows


def validate(fe):
    fields(fe, "elements nu max_error_ratio max_change_ratio")
    levels = rows(fe["elements"])
    check(
        2 <= len(levels) <= 5
        and all(count(n, 5, 500) for n in levels)
        and all(b > a for a, b in zip(levels, levels[1:])),
        "use two to five increasing B32 element counts",
    )
    scalar(fe["nu"], -1, 0.499)
    for k in ("max_error_ratio", "max_change_ratio"):
        scalar(fe[k], 0, 1)


def deck(c, n, force):
    """Independent fixed-free rectangular member, local section directions Y and Z."""
    tip = 2 * n + 1
    lines = ["*NODE"] + [f"{i + 1},{c['length_mm'] * i / (2 * n):.12g},0.,0." for i in range(tip)]
    lines += ["*ELEMENT,TYPE=B32,ELSET=BEAMS"] + [
        f"{i + 1},{2 * i + 1},{2 * i + 2},{2 * i + 3}" for i in range(n)
    ]
    lines += [
        "*MATERIAL,NAME=MAT",
        "*ELASTIC",
        f"{c['E_MPa']:.12g},{c['fea']['nu']:.12g}",
        "*BEAM SECTION,ELSET=BEAMS,MATERIAL=MAT,SECTION=RECT",
        f"{c['width_mm']:.12g},{c['depth_mm']:.12g}",
        "0.,1.,0.",
        "*NSET,NSET=TIP",
        str(tip),
        "*BOUNDARY",
        "1,1,6",
    ]
    if force is None:
        lines += ["*STEP", "*BUCKLE", "2,0.001", "*CLOAD", f"{tip},1,-1.", "*NODE FILE", "U"]
    else:
        lines += ["*STEP,NLGEOM", "*STATIC", "0.5,1.,1.e-5,0.5", "*CLOAD"]
        lines += [f"{tip},{axis},{value:.12g}" for axis, value in enumerate(force, 1) if value]
        lines += ["*NODE PRINT,NSET=TIP", "U"]
    return "\n".join(lines + ["*END STEP", ""])


def parse(data, n, mode):
    lines = [s.split() for s in data.splitlines() if s.strip()]
    # Some releases prefix a single-step analysis with STEP 1 and mark
    # each static increment. Check the numbering before unpacking the records.
    has_step = bool(lines and lines[0] == ["S", "T", "E", "P", "1"])
    if has_step:
        lines = lines[1:]
    if mode == "eigen":
        check(
            len(lines) == 5
            and "".join(lines[0]) == "BUCKLINGFACTOROUTPUT"
            and lines[1] == ["MODE", "NO", "BUCKLING"]
            and lines[2] == ["FACTOR"]
            and all(len(row) == 2 and row[0] == str(i) for i, row in enumerate(lines[3:], 1)),
            f"incomplete or unordered CalculiX buckling record {str(lines[:7])[:350]}",
        )
        return min(scalar(float(row[1]), 0) for row in lines[3:])
    if lines and lines[0][:1] == ["INCREMENT"]:
        check(
            has_step
            and len(lines) % 3 == 0
            and all(row == ["INCREMENT", str(i)] for i, row in enumerate(lines[::3], 1)),
            "missing or unordered CalculiX increments",
        )
        lines = [v for i, v in enumerate(lines) if i % 3]
    check(
        len(lines) >= 4 and len(lines) % 2 == 0,
        f"incomplete CalculiX displacement output {str(lines[:6])[:350]}",
    )
    previous = 0
    for head, values in zip(lines[::2], lines[1::2], strict=True):
        check(
            head[:-1] == ["displacements", "(vx,vy,vz)", "for", "set", "TIP", "and", "time"]
            and len(values) == 4
            and values[0] == str(2 * n + 1),
            "wrong tip or displacement record",
        )
        previous = scalar(float(head[-1]), previous)
        displacement = [scalar(float(x)) for x in values[1:]]
    check(previous == 1, "CalculiX did not reach the full tip load")
    return displacement


def job(folder, stem, source, n, mode, ccx):
    inp, log, dat = [folder / (stem + suffix) for suffix in (".inp", ".log", ".dat")]
    if ccx:
        with TemporaryDirectory(dir=folder) as tmp:
            path = Path(tmp)
            (path / "model.inp").write_text(source)
            with log.open("wb") as fp:
                result = subprocess.run(
                    [ccx, "model"],
                    cwd=path,
                    stdout=fp,
                    stderr=subprocess.STDOUT,
                    env=dict(os.environ, OMP_NUM_THREADS="1"),
                    timeout=180,
                )
            check(result.returncode == 0, "CalculiX process failed, inspect " + log.name)
            for target in (inp, dat):
                shutil.copyfile(path / ("model" + target.suffix), target)
    check(inp.read_text() == source, "CalculiX deck differs from member inputs")
    text = log.read_text(errors="replace")
    check(
        "Job finished" in text and "*ERROR" not in text and "*WARNING" not in text,
        "CalculiX error or warning, inspect " + log.name,
    )
    return parse(dat.read_text(), n, mode)


def files(levels):
    return ["member_solver.json"] + [
        f"{kind}_{i:02d}.{ext}"
        for i in range(1, len(levels) + 1)
        for kind in ("tip", "eigen")
        for ext in ("inp", "log", "dat")
    ]


def compare(c, travel, critical, evidence):
    spec = c["fea"]
    folder = evidence.folder
    ccx = None
    stamp = folder / "member_solver.json"
    if not evidence.replay:
        ccx = shutil.which("ccx")
        check(ccx, "CalculiX ccx required for member FEA")
        dump(stamp, dict(solver_sha256=sha(ccx)))
    solver = load(stamp)
    fields(solver, "solver_sha256")
    check(re.fullmatch("[a-f0-9]{64}", solver["solver_sha256"]), "invalid solver digest")
    force = c["history_N"][travel["index"]]
    lateral = travel["lateral_mm"]
    check(lateral > 0, "member FEA requires a transverse load for the tip comparison")
    rows = []
    previous = None
    for i, n in enumerate(spec["elements"], 1):
        eigen = job(folder, f"eigen_{i:02d}", deck(c, n, None), n, "eigen", ccx)
        ux, uy, uz = job(folder, f"tip_{i:02d}", deck(c, n, force), n, "tip", ccx)
        delta = math.hypot(uy - travel["tip_y_mm"], uz - travel["tip_z_mm"])
        row = dict(
            elements=n,
            state_index=travel["index"],
            tip_x_mm=ux,
            tip_y_mm=uy,
            tip_z_mm=uz,
            analytical_y_mm=travel["tip_y_mm"],
            analytical_z_mm=travel["tip_z_mm"],
            tip_error_ratio=delta / lateral,
            critical_N=eigen,
            euler_N=critical,
            buckling_error_ratio=abs(eigen / critical - 1),
            tip_change_ratio=None,
            buckling_change_ratio=None,
        )
        if previous:
            row.update(
                tip_change_ratio=math.hypot(uy - previous["tip_y_mm"], uz - previous["tip_z_mm"])
                / lateral,
                buckling_change_ratio=abs(eigen - previous["critical_N"]) / critical,
            )
        rows.append(row)
        previous = row
    evidence.records("member_fea.csv", rows)
    err = max(row["tip_error_ratio"], row["buckling_error_ratio"])
    change = max(row["tip_change_ratio"], row["buckling_change_ratio"])
    passed = err <= spec["max_error_ratio"] and change <= spec["max_change_ratio"]
    # Discrepancies are sensitivity estimates at the checked load, not uncertainty certificates.
    travel_error = lateral * max(row["tip_error_ratio"], row["tip_change_ratio"])
    elastic_error = critical * max(row["buckling_error_ratio"], row["buckling_change_ratio"])
    allowances = dict(max_lateral_mm=travel_error, critical_N=elastic_error)
    if elastic_error < critical:
        ratio = c["factor"] * max(0, -min(f[0] for f in c["history_N"])) / critical
        allowances["buckling_ratio"] = ratio * elastic_error / (critical - elastic_error)
    return dict(
        solver,
        fea_status="AGREED" if passed else "UNRESOLVED",
        fea_error_ratio=err / spec["max_error_ratio"],
        fea_change_ratio=change / spec["max_change_ratio"],
        fea_levels=rows,
        numerical_allowances=allowances,
    )
