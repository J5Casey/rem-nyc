"""Headless turntable render: blender -b -P render.py -- <scene.glb|.blend> <out_prefix> [angles...]
Imports a glb (or opens a .blend), frames all meshes, renders front/side/back PNGs with Workbench.
Env POSE="<action substring>:<frame>" poses the armature from that animation first."""
import os
import bpy, sys, math, mathutils
argv = sys.argv[sys.argv.index("--") + 1:]
src, out = argv[0], argv[1]
angles = [float(a) for a in argv[2:]] or [0, 90, 180]
if src.endswith(".blend"):
    bpy.ops.wm.open_mainfile(filepath=src)
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=src)
sc = bpy.context.scene
pose = os.environ.get("POSE")
if pose:
    name, frame = pose.rsplit(":", 1)
    act = next(a for a in bpy.data.actions if name in a.name)
    for arm in [o for o in sc.objects if o.type == "ARMATURE"]:
        arm.animation_data_create(); arm.animation_data.action = act
        if hasattr(arm.animation_data, "action_slot") and act.slots: arm.animation_data.action_slot = act.slots[0]
    sc.frame_set(int(float(frame)))
bones = os.environ.get("BONES")  # "bone:axis:degrees;..." local rotations, to test deformation
if bones:
    arm = next(o for o in sc.objects if o.type == "ARMATURE")
    for spec in bones.split(";"):
        b, ax, deg = spec.split(":")
        pb = arm.pose.bones[b]; pb.rotation_mode = "XYZ"
        r = list(pb.rotation_euler); r["xyz".index(ax)] += math.radians(float(deg)); pb.rotation_euler = r
    bpy.context.view_layer.update()
hide = os.environ.get("HIDE")  # regex of object names to leave out (bodygroup variants)
if hide:
    import re
    for o in sc.objects:
        if o.type == "MESH" and re.search(hide, o.name): o.hide_render = True
meshes = [o for o in sc.objects if o.type == "MESH" and not o.hide_render]
pts = [o.matrix_world @ mathutils.Vector(c) for o in meshes for c in o.bound_box]
lo = mathutils.Vector([min(p[i] for p in pts) for i in range(3)]); hi = mathutils.Vector([max(p[i] for p in pts) for i in range(3)])
center = (lo + hi) / 2; size = max(hi - lo)
cam_data = bpy.data.cameras.new("cam"); cam_data.type = "ORTHO"; cam_data.ortho_scale = size * 1.15
cam = bpy.data.objects.new("cam", cam_data); sc.collection.objects.link(cam); sc.camera = cam
sc.render.engine = "BLENDER_WORKBENCH"
sh = sc.display.shading; sh.light = "STUDIO"; sh.color_type = "TEXTURE"; sh.show_cavity = True
sc.render.resolution_x = sc.render.resolution_y = 768
sc.render.film_transparent = False
sc.world = sc.world or bpy.data.worlds.new("w")
up = 2  # the glTF importer always converts to Blender Z-up
for a in angles:
    r = math.radians(a); d = size * 3
    if up == 2: cam.location = center + mathutils.Vector((math.sin(r) * d, -math.cos(r) * d, 0))
    else: cam.location = center + mathutils.Vector((math.sin(r) * d, 0, math.cos(r) * d))
    direction = center - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()  # camera looks down -Z, its up is local Y
    sc.render.filepath = f"{out}_{int(a):03d}.png"
    bpy.ops.render.render(write_still=True)
print("BOUNDS", tuple(round(v, 2) for v in lo), tuple(round(v, 2) for v in hi), "up", "Z" if up == 2 else "Y")
for o in meshes: print("MESH", o.name, len(o.data.vertices), [m.name for m in o.data.materials], "skinned" if any(md.type == "ARMATURE" for md in o.modifiers) else "")
