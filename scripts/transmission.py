"""External spur stage. Resolve mesh forces, shafts, bearings and optional downstream supports."""

import math
from caseio import check, count, fields, run, scalar
from dfx_common import fraction, output, txt
from loadpath import trace


def station(s, x, z, width, module, speed, torque, fx, fy):
    fields(
        s,
        "teeth lewis_factor tooth_limit_MPa shaft_mm E_MPa G_MPa shaft_limit_MPa supports_mm coupling_mm bearings",
    )
    d, E, G, allow, Y, tooth = (
        scalar(s[k], 0)
        for k in (
            "shaft_mm",
            "E_MPa",
            "G_MPa",
            "shaft_limit_MPa",
            "lewis_factor",
            "tooth_limit_MPa",
        )
    )
    fraction(Y)
    check(
        isinstance(s["supports_mm"], list) and len(s["supports_mm"]) == 2,
        "require two support stations",
    )
    left, right = [scalar(v) for v in s["supports_mm"]]
    check(left <= z - width / 2 and z + width / 2 <= right, "gear face must fit between supports")
    coupling = scalar(s["coupling_mm"])
    check(coupling <= z - width / 2 or coupling >= z + width / 2, "coupling inside gear face")
    a, b = z - left, right - z
    L = a + b
    P = math.hypot(fx, fy)
    bending = P * a * b / L
    sigma = 32 * bending / (math.pi * d**3)
    tau = 16 * torque / (math.pi * d**3)
    vm = math.hypot(sigma, math.sqrt(3) * tau)
    I = math.pi * d**4 / 64
    J = 2 * I
    disp = P * a * a * b * b / (3 * E * I * L)
    twist = torque * abs(coupling - z) / (G * J)
    lewis = abs(fy) / (width * module * Y)
    seats = []
    check(isinstance(s["bearings"], list) and len(s["bearings"]) == 2, "specify both bearings")
    for bearing, position, share in zip(s["bearings"], (left, right), (b / L, a / L), strict=True):
        fields(bearing, "kind bore_mm dynamic_N static_N limiting_rpm node")
        check(bearing["kind"] in ("ball", "roller"), "unknown rolling element")
        txt(bearing["node"])
        check(
            math.isclose(scalar(bearing["bore_mm"], 0), d, abs_tol=1e-8, rel_tol=0),
            "bearing and shaft nominal size mismatch",
        )
        load = P * share
        power = 3 if bearing["kind"] == "ball" else 10 / 3
        life = (scalar(bearing["dynamic_N"], 0) / load) ** power * 1e6 / (60 * speed)
        seats.append(
            dict(
                node=bearing["node"],
                at_mm=[x, 0, position],
                force_N=[fx * share, fy * share, 0],
                radial_N=load,
                life_h=scalar(life, 0),
                static_ratio=load / scalar(bearing["static_N"], 0),
                speed_ratio=speed / scalar(bearing["limiting_rpm"], 0),
            )
        )
    return dict(
        speed_rpm=speed,
        torque_Nm=torque / 1000,
        pitch_mm=s["teeth"] * module,
        bending_Nmm=bending,
        bending_MPa=sigma,
        torsion_MPa=tau,
        equivalent_MPa=vm,
        shaft_ratio=vm / allow,
        mesh_deflection_mm=disp,
        twist_rad=twist,
        tooth_MPa=lewis,
        tooth_ratio=lewis / tooth,
        bearings=seats,
    )


def solve(c, out, base):
    fields(
        c,
        "input_Nm input_rpm efficiency pressure_deg module_mm face_mm mesh_z_mm pinion wheel basis",
        "mounts",
    )
    txt(c["basis"])
    T = scalar(c["input_Nm"]) * 1000
    check(T != 0, "a nonzero driving torque is required")
    speed = scalar(c["input_rpm"], 0)
    mod, width = scalar(c["module_mm"], 0), scalar(c["face_mm"], 0)
    z = scalar(c["mesh_z_mm"])
    eff = fraction(c["efficiency"])
    p, w = c["pinion"], c["wheel"]

    def teeth(s):
        value = scalar(s["teeth"])
        check(value == int(value), "integer tooth count required")
        return count(int(value), 1, 100000)

    n1, n2 = teeth(p), teeth(w)
    ratio = n2 / n1
    distance = (n1 + n2) * mod / 2
    ft = 2 * T / (mod * n1)
    angle = math.radians(scalar(c["pressure_deg"], 0, 90))
    fr = abs(ft) * math.tan(angle)
    # Reference profile with unit addendum, unshifted, standard centers.
    path_length = sum(
        math.sqrt((r + mod) ** 2 - (r * math.cos(angle)) ** 2) for r in (n1 * mod / 2, n2 * mod / 2)
    ) - distance * math.sin(angle)
    contact = path_length / (math.pi * mod * math.cos(angle))
    pinion = station(p, 0, z, width, mod, speed, abs(T), -fr, -ft)
    wheel = station(w, distance, z, width, mod, speed / ratio, abs(T) * ratio, fr, ft)
    driven = {"pinion": pinion, "wheel": wheel}
    loads = []
    seats = []
    failures = []
    if contact <= 1:
        failures.append("transverse contact ratio at or below unity")
    for k, s in driven.items():
        if c[k]["teeth"] * math.sin(angle) ** 2 < 2 - 1e-12:
            failures.append(k + " undercut risk for unshifted rack generation")
        # Space for an unmodified full-depth tooth root. Never rate a shaft
        # passing through the root circle as a valid design.
        s["root_wall_mm"] = (s["pitch_mm"] - 2.5 * mod - c[k]["shaft_mm"]) / 2
        if s["root_wall_mm"] <= 0:
            failures.append(k + " no material at nominal root")
        for metric in ("shaft_ratio", "tooth_ratio"):
            if s[metric] > 1:
                failures.append(k + " " + metric)
        for i, bearing in enumerate(s["bearings"], 1):
            label = f"{k}_{i}"
            for metric in ("speed_ratio", "static_ratio"):
                if bearing[metric] > 1:
                    failures.append(label + " " + metric)
            loads.append(
                dict(
                    id=label,
                    node=bearing["node"],
                    at_mm=bearing["at_mm"],
                    force_N=bearing["force_N"],
                    couple_Nmm=[0, 0, 0],
                )
            )
            seats.append(dict(id=label, **bearing))
    supports = None
    if "mounts" in c:
        m = c["mounts"]
        fields(m, "nodes", "loads")
        supports = trace(dict(nodes=m["nodes"], loads=loads + m.get("loads", [])), out)
        failures.extend(supports["failed"])
    if out is not None:
        output(out, "bearings.csv", seats)
        output(
            out,
            "shafts.csv",
            [
                dict(member=k, **{a: b for a, b in s.items() if a != "bearings"})
                for k, s in driven.items()
            ],
        )
    power = abs(T) * math.tau * speed / 60000
    return dict(
        **driven,
        center_distance_mm=distance,
        ratio=ratio,
        contact_ratio=contact,
        tangential_N=ft,
        separating_N=fr,
        input_W=power,
        output_W=power * eff,
        loss_W=power * (1 - eff),
        output_rpm=speed / ratio,
        output_Nm=abs(T) * ratio * eff / 1000,
        min_life_h=min(b["life_h"] for b in seats),
        max_deflection_mm=max(s["mesh_deflection_mm"] for s in driven.values()),
        max_twist_rad=max(s["twist_rad"] for s in driven.values()),
        peak_shaft_ratio=max(s["shaft_ratio"] for s in driven.values()),
        peak_tooth_ratio=max(s["tooth_ratio"] for s in driven.values()),
        max_static_ratio=max(b["static_ratio"] for b in seats),
        min_root_wall_mm=min(s["root_wall_mm"] for s in driven.values()),
        mounts=supports,
        failed=failures,
        verification_failures=len(failures),
        scope="Nominal external spur gears, module-based Lewis factor and standard 1.25 m dedendum. Uniform simply supported shafts, radial bearing loads, constant speed. Lump all losses downstream of the output shaft. No fatigue, contact, dynamics or alignment approval.",
    )


if __name__ == "__main__":
    run(solve)
