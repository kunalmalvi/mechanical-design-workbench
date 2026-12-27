"""Local Blender Cycles rendering of validated STEP occurrences via a data-only mesh transfer."""

import json, sys, subprocess, shutil
from pathlib import Path


def scene(path):
    import bpy
    from mathutils import Vector

    folder = Path(path)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.samples = 48
    s.cycles.use_denoising = False
    s.render.resolution_x = 1280
    s.render.resolution_y = 960
    s.render.resolution_percentage = 100
    s.world = bpy.data.worlds.new("Studio")
    s.world.color = (0.6, 0.7, 0.8)

    def material(name, rgb, metallic):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        node = m.node_tree.nodes.get("Principled BSDF")
        node.inputs["Base Color"].default_value = (*rgb, 1)
        node.inputs["Roughness"].default_value = 0.32
        node.inputs["Metallic"].default_value = metallic
        return m

    items = json.loads((folder / "scene.json").read_text(encoding="utf-8"))
    points = [p for b in items for p in b["xyz"]]
    lo = Vector(tuple(map(min, zip(*points))))
    hi = Vector(tuple(map(max, zip(*points))))
    center = (lo + hi) / 2
    scale = 4 / (hi - lo).length
    for item in items:
        mesh = bpy.data.meshes.new(item["id"])
        mesh.from_pydata([(Vector(p) - center) * scale for p in item["xyz"]], [], item["faces"])
        mesh.update()
        ob = bpy.data.objects.new(item["id"], mesh)
        s.collection.objects.link(ob)
        mesh.materials.append(material(ob.name, item["color"], 0.62))
    bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, (lo.z - center.z) * scale - 0.24))
    bpy.context.object.data.materials.append(material("Base", (0.48, 0.52, 0.57), 0.05))
    for location, power, size in [((-3, -3, 6), 500, 5), ((3, 4, 4), 650, 4), ((5, -4, 1), 300, 4)]:
        bpy.ops.object.light_add(type="AREA", location=location)
        light = bpy.context.object
        light.data.energy = power
        light.data.shape = "DISK"
        light.data.size = size
        light.rotation_euler = (-light.location).to_track_quat("-Z", "Y").to_euler()
    bpy.ops.object.camera_add(location=(5, -8, 4.5))
    s.camera = bpy.context.object
    s.camera.data.type = "ORTHO"
    s.camera.data.ortho_scale = 5.7
    s.camera.rotation_euler = (-s.camera.location).to_track_quat("-Z", "Y").to_euler()
    s.render.image_settings.file_format = "PNG"
    s.render.filepath = str(folder / "assembly.png")
    bpy.ops.render.render(write_still=True)


def solve(c, out, base):
    from caseio import check, fields, scalar, sha, dump
    from cad import inspect_step
    from dfx_common import rows, unique
    import re

    fields(c, "parts explode")
    exe = shutil.which("blender")
    check(exe, "Blender required")
    amount = scalar(c["explode"])
    check(0 <= amount <= 1, "explode fraction")
    items = []
    seen = set()
    for part in rows(c["parts"]):
        fields(part, "step id offset_mm color")
        name = unique(part["id"], seen)
        color = part["color"]
        check(
            re.fullmatch("[A-Za-z][A-Za-z0-9_-]*", name) and re.fullmatch("#[0-9A-Fa-f]{6}", color),
            "check id and RGB",
        )
        solids = inspect_step(base / part["step"])
        check(len(solids) == 1 and len(part["offset_mm"]) == 3, "one solid, XYZ offset")
        v, f = (
            solids[0]
            .translate(tuple(scalar(x) * amount for x in part["offset_mm"]))
            .tessellate(0.025, 0.1)
        )
        items.append(
            dict(
                id=name,
                xyz=[p.toTuple() for p in v],
                faces=f,
                color=[(int(color[i : i + 2], 16) / 255) ** 2.2 for i in (1, 3, 5)],
            )
        )
    dump(out / "scene.json", items)
    with (out / "blender.log").open("w") as fp:
        subprocess.run(
            [
                exe,
                "--background",
                "--factory-startup",
                "--disable-autoexec",
                "--threads",
                "4",
                "--python-exit-code",
                "1",
                "--python",
                str(Path(__file__).resolve()),
                "--",
                str(out.resolve()),
            ],
            stdout=fp,
            stderr=subprocess.STDOUT,
            timeout=350,
            check=True,
        )
    from PIL import Image

    with Image.open(out / "assembly.png") as image:
        image.load()
        check(
            image.size == (1280, 960) and any(hi - lo > 20 for lo, hi in image.getextrema()[:3]),
            "invalid or blank image",
        )
    return dict(
        parts=len(items),
        binary_sha256=sha(exe),
        scope="Illustrative lighting and explode offsets only. Inspect native geometry for distances.",
    )


if __name__ == "__main__":
    if "--" in sys.argv and "bpy" in sys.modules:
        scene(sys.argv[-1])
    else:
        from caseio import run

        run(solve)
