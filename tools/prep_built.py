"""Import a glTF export of the compiled model, give the shirt its texture (the export can't load the
new material), save a .blend for render.py.   blender -b -P prep_built.py -- <in.glb> <shirt.png> <out.blend>"""
import bpy, sys
a = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=a[0])
m = bpy.data.materials.new("familiar_nyshirt"); m.use_nodes = True
t = m.node_tree.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(a[1])
m.node_tree.links.new(t.outputs["Color"], m.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
for o in bpy.data.objects:
    if o.type == "MESH" and "nyshirt" in o.name:
        o.data.materials.clear(); o.data.materials.append(m)
print("ACTIONS", [x.name for x in bpy.data.actions])
bpy.ops.wm.save_as_mainfile(filepath=a[2])
