"""Mark the shirt's vertices for cloth: cloth_enable 0 at the chest (skinned), easing to 1 below the waist (follows
the simulated proxy). Without this attribute the compiler attaches nothing to the cloth.
blender -b -P add_cloth_attr.py -- <dmx> [<dmx> ...]   (edits in place; bands match make_proxy.py)"""
import bpy, sys
sys.path.insert(0, bpy.utils.user_resource("SCRIPTS", path="addons"))
from io_scene_valvesource import datamodel as dmx
PIN_FROM, FREE_BELOW = 20.0, 13.0
for path in sys.argv[sys.argv.index("--") + 1:]:
    dm = dmx.load(path); n = 0
    for vd in (e for e in dm.elements if e.type == "DmeVertexData" and "position$0" in e):
        vals = []
        for p in vd["position$0"]:
            t = min(1.0, max(0.0, (PIN_FROM - p[2]) / (PIN_FROM - FREE_BELOW))); vals.append(t * t * (3 - 2 * t))
        vd["cloth_enable$0"] = dmx.make_array(vals, float)
        if "position$0Indices" in vd: vd["cloth_enable$0Indices"] = dmx.make_array(list(vd["position$0Indices"]), int)
        if "cloth_enable$0" not in vd["vertexFormat"]: vd["vertexFormat"].append("cloth_enable$0")
        n += sum(v > 0 for v in vals)
    dm.write(path, "binary", 9); print("CLOTHATTR", path.rsplit("/", 1)[-1], "cloth verts", n)
