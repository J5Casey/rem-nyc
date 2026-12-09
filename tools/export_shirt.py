"""Export the skinned shirt from shirt_wip.blend to DMX for the compiler, one file per LOD.
blender -b <work>/shirt_wip.blend -P export_shirt.py -- <out dir>
Writes nyshirt.dmx, nyshirt_lod1.dmx ... (decimated; weights carry over)."""
import bpy, sys, os
import addon_utils; addon_utils.enable("io_scene_valvesource")
out = sys.argv[sys.argv.index("--") + 1]
TARGETS = [None, 6000, 3000, 1500]  # vertices per LOD (LOD0 full detail)
for o in [o for o in bpy.data.objects if o.type == "MESH" and o.name != "nyshirt"]:
    bpy.data.objects.remove(o, do_unlink=True)
sc = bpy.context.scene
sc.vs.export_format = "DMX"; sc.vs.export_path = out + os.sep
sc.vs.material_path = "models/heroes_wip/familiar/materials/"
src = bpy.data.objects["nyshirt"]
for lod, n in enumerate(TARGETS):
    ob = src.copy(); ob.data = src.data.copy(); sc.collection.objects.link(ob)
    ob.name = "nyshirt" if lod == 0 else f"nyshirt_lod{lod}"
    arm_mods = [(m.name, m.object) for m in ob.modifiers if m.type == "ARMATURE"]
    for m in list(ob.modifiers): ob.modifiers.remove(m)
    if n:
        dec = ob.modifiers.new("dec", "DECIMATE"); dec.ratio = min(1.0, n / len(src.data.vertices))
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.modifier_apply(modifier="dec")
    for name, obj in arm_mods: ob.modifiers.new(name, "ARMATURE").object = obj
    print("LOD", lod, ob.name, len(ob.data.vertices))
bpy.data.objects.remove(src, do_unlink=True)
for o in bpy.data.objects:
    if o.name.startswith("nyshirt."): o.name = "nyshirt"
bpy.ops.export_scene.smd(export_scene=True)
print("EXPORTED", sorted(os.listdir(out)))
