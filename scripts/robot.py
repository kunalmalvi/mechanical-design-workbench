"""Two-link mechanism synthesis, URDF export and independent MuJoCo trajectory verification."""

import math, xml.etree.ElementTree as ET
import numpy as np
from caseio import run, fields, count, check, scalar
from multibody import solve as reference
from dfx_common import output


def solve(c, out, base):
    import mujoco as mj

    fields(c, "mechanism substeps max_tip_error_m target_xz_m elbow")
    model = c["mechanism"]
    proof = reference(model, out, base)
    a, b = model["lengths_m"]
    x, z = map(scalar, c["target_xz_m"])
    cosine = (x * x + z * z - a * a - b * b) / (2 * a * b)
    check(abs(cosine) < 1 - 1e-10, "unreachable or singular target")
    check(c["elbow"] in ("positive", "negative"), "choose an IK branch")
    q2 = math.acos(cosine) * (1 if c["elbow"] == "positive" else -1)
    q1 = math.atan2(x, -z) - math.atan2(b * math.sin(q2), a + b * math.cos(q2))
    n = model["samples"]
    steps = count(c["substeps"], 1, 100)
    check(n * steps <= 1000000, "too many simulation steps")
    dt = model["duration_s"] / (n - 1) / steps
    robot = ET.Element("robot", name="two_link")
    ET.SubElement(robot, "link", name="base")
    xml = ET.Element("mujoco", model="two_link")
    ET.SubElement(xml, "compiler", angle="radian")
    ET.SubElement(
        xml, "option", gravity=f"0 0 {-model['gravity_m_s2']}", timestep=str(dt), integrator="RK4"
    )
    parent = ET.SubElement(xml, "worldbody")
    for i, (L, mass) in enumerate(zip((a, b), model["masses_kg"])):
        name = ("proximal", "distal")[i]
        joint = ("shoulder", "elbow")[i]
        offset = "0 0 0" if i == 0 else f"0 0 {-a}"
        center = f"0 0 {-L / 2}"
        I = mass * L**2 / 12
        body = ET.SubElement(parent, "body", name=name, pos=offset)
        props = (
            dict(stiffness=str(model["joint_Nm_rad"]), damping=str(model["damping_Nms_rad"]))
            if i
            else {}
        )
        ET.SubElement(body, "joint", type="hinge", name=joint, axis="0 -1 0", **props)
        ET.SubElement(
            body, "inertial", mass=str(mass), pos=center, diaginertia=f"{I} {I} {I * 1e-4}"
        )
        ET.SubElement(
            body,
            "geom",
            type="capsule",
            fromto=f"0 0 0 0 0 {-L}",
            size=str(L / 35),
            contype="0",
            conaffinity="0",
        )
        parent = body
        link = ET.SubElement(robot, "link", name=name)
        inertial = ET.SubElement(link, "inertial")
        ET.SubElement(inertial, "origin", xyz=center)
        ET.SubElement(inertial, "mass", value=str(mass))
        ET.SubElement(
            inertial,
            "inertia",
            ixx=str(I),
            iyy=str(I),
            izz=str(I * 1e-4),
            ixy="0",
            iyz="0",
            ixz="0",
        )
        visual = ET.SubElement(link, "visual")
        ET.SubElement(visual, "origin", xyz=center)
        ET.SubElement(
            ET.SubElement(visual, "geometry"), "cylinder", length=str(L), radius=str(L / 35)
        )
        j = ET.SubElement(robot, "joint", name=joint, type="continuous")
        ET.SubElement(j, "parent", link="base" if not i else "proximal")
        ET.SubElement(j, "child", link=name)
        ET.SubElement(j, "origin", xyz=offset)
        ET.SubElement(j, "axis", xyz="0 -1 0")
    ET.SubElement(parent, "site", name="tip", pos=f"0 0 {-b}", size=".001")
    start = np.array(model["initial_rad"])
    v = np.array(model["initial_rad_s"])
    ET.SubElement(
        ET.SubElement(xml, "keyframe"),
        "key",
        name="start",
        qpos=f"{start[0]} {start[1] - start[0]}",
        qvel=f"{v[0]} {v[1] - v[0]}",
    )
    for obj, file in [(robot, "arm.urdf"), (xml, "arm.xml")]:
        ET.indent(obj)
        ET.ElementTree(obj).write(out / file, encoding="utf-8")
    check(mj.MjModel.from_xml_path(str(out / "arm.urdf")).nq == 2, "URDF joint count")
    m = mj.MjModel.from_xml_path(str(out / "arm.xml"))
    d = mj.MjData(m)
    d.qpos[:] = [q1, q2]
    mj.mj_forward(m, d)
    inverse_error = math.dist(d.site_xpos[0], [x, 0, z])
    check(inverse_error < 1e-8, "inverse kinematics verification")
    mj.mj_resetDataKeyframe(m, d, 0)
    track = np.loadtxt(out / "trajectory.csv", skiprows=1, delimiter=",")
    log = []
    for row in track:
        mj.mj_forward(m, d)
        check(abs(d.time - row[0]) < 1e-7, "time grid mismatch")
        tip = d.site_xpos[0]
        err = scalar(math.dist(tip, [row[5], 0, row[6]]))
        log.append(dict(time_s=d.time, tip_x_m=tip[0], tip_z_m=tip[2], error_m=err))
        if len(log) < n:
            mj.mj_step(m, d, nstep=steps)
    check(not any(w.number for w in d.warning), "MuJoCo solver warning")
    output(out, "mujoco.csv", log)
    peak = max(r["error_m"] for r in log)
    return dict(
        shoulder_rad=q1,
        elbow_rad=q2,
        ik_error_m=inverse_error,
        max_tip_error_m=peak,
        verification_failures=proof["verification_failures"]
        + int(peak > scalar(c["max_tip_error_m"], 0)),
        energy_closure_J=proof["energy_closure_J"],
        samples=n,
        backend=mj.__version__,
        scope="Passive ideal slender links with continuous joints. URDF geometry and inertia only. MJCF includes elbow spring and damping. No collisions, torque limits, real controller or joint stops.",
    )


if __name__ == "__main__":
    run(solve)
