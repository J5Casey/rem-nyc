"""Cloth proxy for the shirt: a coarse ring grid sampled from the finished shirt (shirt_wip.blend), written into a
clone of Valve's coat proxy DMX (same joint list and attribute layout). Pinned (skinned) at the chest, free below,
ground collision at the hem so it drags.   blender -b <work>/shirt_wip.blend -P make_proxy.py -- <template.dmx> <out.dmx>"""
import bpy, sys, math
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
sys.path.insert(0, bpy.utils.user_resource("SCRIPTS", path="addons"))
from io_scene_valvesource import datamodel as dmx

tpl, out = sys.argv[sys.argv.index("--") + 1:]
P = dict(z_bot=1.2, z_top=24.0, rings=11, around=20, pin_from=20.0, free_below=13.0, ground_below=6.0)
sh = bpy.data.objects["nyshirt"]
me = sh.data
bvh = BVHTree.FromPolygons([sh.matrix_world @ v.co for v in me.vertices], [p.vertices for p in me.polygons])

# ring centres from the shirt's own cross-sections (torso only: |y| < 14 keeps the sleeves out)
def centre(z):
    xs = [(sh.matrix_world @ v.co).x for v in me.vertices if abs((sh.matrix_world @ v.co).z - z) < 1.0 and abs(v.co.y) < 14]
    return (min(xs) + max(xs)) / 2 if xs else 0.0

pos, rows = [], []
for r in range(P["rings"]):
    z = P["z_bot"] + (P["z_top"] - P["z_bot"]) * r / (P["rings"] - 1)
    cx = centre(z); row = []
    for k in range(P["around"]):
        a = 2 * math.pi * k / P["around"]
        d = Vector((math.cos(a), math.sin(a), 0))
        hit = bvh.ray_cast(Vector((cx, 0, z)) + d * 80, -d)  # from outside in: the outer surface
        p = hit[0] if hit[0] else Vector((cx, 0, z)) + d * 10
        row.append(len(pos)); pos.append(p)
    rows.append(row)

# weights: nearest shirt vertex
kd = KDTree(len(me.vertices)); [kd.insert(sh.matrix_world @ v.co, i) for i, v in enumerate(me.vertices)]; kd.balance()
names = [g.name for g in sh.vertex_groups]

dm = dmx.load(tpl)
skel = dm.root["skeleton"]
jl = [j.name for j in skel["jointList"]]
mesh = next(e for e in dm.elements if e.type == "DmeMesh")
vd = mesh["currentState"]

def lerp01(x, a, b): t = min(1.0, max(0.0, (x - a) / (b - a))); return t * t * (3 - 2 * t)
enable, goal, damp, rad, ground, drag, grav, stray, bi, bw, nrm, uv = [], [], [], [], [], [], [], [], [], [], [], []
for i, p in enumerate(pos):
    free = 1 - lerp01(p.z, P["free_below"], P["pin_from"])
    enable.append(1.0 if free > 0.01 else 0.0)
    goal.append(0.18 + 0.6 * (1 - free))          # Valve's coat uses 0.18 on free cloth
    damp.append(0.006); rad.append(1.2); drag.append(0.0); grav.append(360.0); stray.append(7.0)
    ground.append(1.0 if p.z < P["ground_below"] else 0.0)
    _, vi, _ = kd.find(p)
    ws = sorted(((names[g.group], g.weight) for g in me.vertices[vi].groups if g.weight > 0), key=lambda x: -x[1])[:4]
    tot = sum(w for _, w in ws) or 1
    ws = [(jl.index(n), w / tot) for n, w in ws] + [(0, 0.0)] * (4 - len(ws))
    bi += [j for j, _ in ws]; bw += [w for _, w in ws]
    c = Vector((centre(p.z), 0, p.z)); nrm.append((p - c).normalized())
    uv.append((i % P["around"] / P["around"], (i // P["around"]) / (P["rings"] - 1)))

faces, corners = [], []
for r in range(P["rings"] - 1):
    for k in range(P["around"]):
        q = [rows[r][k], rows[r + 1][k], rows[r + 1][(k + 1) % P["around"]], rows[r][(k + 1) % P["around"]]]
        for v in q: faces.append(len(corners)); corners.append(v)
        faces.append(-1)

V3 = lambda l: dmx.make_array([dmx.Vector3(tuple(x)) for x in l], dmx.Vector3)
F = lambda l: dmx.make_array([float(x) for x in l], float)
I = lambda l: dmx.make_array([int(x) for x in l], int)
vd["position$0"] = V3(pos); vd["position$0Indices"] = I(corners)
vd["normal$0"] = V3(nrm); vd["normal$0Indices"] = I(corners)
vd["texcoord$0"] = dmx.make_array([dmx.Vector2(t) for t in uv], dmx.Vector2); vd["texcoord$0Indices"] = I(corners)
for key, vals in (("cloth_enable", enable), ("cloth_goal_strength_v2", goal), ("cloth_goal_damping", damp),
                  ("cloth_collision_radius", rad), ("cloth_ground_collision", ground), ("cloth_drag", drag),
                  ("cloth_gravity", grav), ("cloth_stray_radius", stray)):
    vd[key + "$0"] = F(vals); vd[key + "$0Indices"] = I(corners)
vd["blendindices$0"] = I(bi); vd["blendweights$0"] = F(bw)
mesh["faceSets"][0]["faces"] = I(faces)
if mesh.get("baseStates"): mesh["baseStates"] = dmx.make_array([vd], dmx.Element)
dm.write(out, "binary", 9)  # same as the template
print("PROXY verts", len(pos), "quads", len(faces) // 5, "free", sum(enable), "ground", sum(ground))
