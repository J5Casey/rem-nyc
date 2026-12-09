"""Build Rem's oversized shirt in headless Blender.

blender -b -P build_shirt.py -- <work dir>

Works in Valve's model space (the DMX the compiler reads: inches, X forward, Y left, Z up), using
Rem's original mesh for shape and the glTF export (same vertices, full skin weights) for weights.
Writes:
  shirt.blend         shirt in model space, parented to the DMX armature (for the DMX export)
  shirt_posed.blend   Rem + shirt in glTF space with animations (for pose renders)
"""
import bpy, bmesh, math, sys, os
from mathutils import Matrix, Vector
from mathutils.kdtree import KDTree

W = sys.argv[sys.argv.index("--") + 1]
P = dict(  # all in model units (inches)
    neck_z=37.0, neck_r=5.2, shoulder_z=33.5, hem_z=6.0,
    ease=3.2, flare=0.32, flare_from=21.0,
    sleeve_len=0.55, sleeve_ease=3.2, sleeve_flare=1.6,
    voxel=0.55, smooth_iters=12, thickness=0.3, hem_follow_from=16.0,
)
TO_MODEL = Matrix.Rotation(math.radians(90), 4, "Z") @ Matrix.Scale(39.37, 4)  # glTF -> model space


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    import addon_utils
    addon_utils.enable("io_scene_valvesource")


def import_gltf(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    return [o for o in bpy.data.objects if o not in before]


def body_points():
    """Rem's body + coat vertices in model space (no head, tail or props)."""
    objs = import_gltf(f"{W}/export/models/heroes_wip/familiar/familiar.glb")
    g = next(o for o in objs if o.name == "familiar.familiar")
    mats = [m.name for m in g.data.materials]
    keep = set()
    for p in g.data.polygons:
        if mats[p.material_index].split(".")[0] in ("familiar_body", "familiar_clothes"):
            keep.update(p.vertices)
    pts = [TO_MODEL @ (g.matrix_world @ g.data.vertices[i].co) for i in keep]
    for o in objs: bpy.data.objects.remove(o, do_unlink=True)
    return [p for p in pts if p.x > -12.5 and p.z < 38]  # drop tail, hat


def torso_rings(pts):
    """Ellipse (cx, a, b) per height, from the torso core, eased out and flared toward the hem."""
    rings = []
    z = P["hem_z"]
    last = None
    while z <= P["shoulder_z"] + 0.01:
        sl = [p for p in pts if abs(p.z - z) < 1.5 and abs(p.y) < 12.5]
        if len(sl) > 30:
            xs, ys = [p.x for p in sl], [abs(p.y) for p in sl]
            last = ((min(xs) + max(xs)) / 2, (max(xs) - min(xs)) / 2, max(ys))
        rings.append([z, *last] if last else None)
        z += 1.0
    # below the torso there are only legs: use the lowest torso ring
    first = next(r for r in rings if r and r[0] >= 12)
    rings = [r if (r and r[0] >= 12) else [r[0] if r else 0, *first[1:]] for r in rings]
    for i, r in enumerate(rings): r[0] = P["hem_z"] + i
    out = []
    for i, (z, cx, a, b) in enumerate(rings):  # smooth along height
        nb = rings[max(0, i - 2): i + 3]
        cx = sum(r[1] for r in nb) / len(nb); a = sum(r[2] for r in nb) / len(nb); b = sum(r[3] for r in nb) / len(nb)
        fl = max(0.0, P["flare_from"] - z) * P["flare"]
        out.append((z, cx, a + P["ease"] + fl * 0.6, b + P["ease"] + fl))
    return out


def arm_axis(pts, side):
    """Shoulder point and direction of the upper arm on one side (+1 left, -1 right)."""
    arm = [p for p in pts if side * p.y > 12.5 and 17 < p.z < 34]
    c = sum(arm, Vector()) / len(arm)
    # principal direction via power iteration on the covariance
    cov = Matrix(((0, 0, 0), (0, 0, 0), (0, 0, 0)))
    for p in arm:
        d = p - c
        for i in range(3):
            for j in range(3): cov[i][j] += d[i] * d[j]
    v = Vector((0, side, -0.5)).normalized()
    for _ in range(50): v = (cov @ v).normalized()
    if v.y * side < 0: v = -v
    radius = sorted(((p - c) - (p - c).dot(v) * v).length for p in arm)[int(len(arm) * 0.9)]
    t0 = min((p - c).dot(v) for p in arm); t1 = max((p - c).dot(v) for p in arm)
    return c + v * t0, v, radius, t1 - t0


def tube(rings_xyz, name):
    """Closed tube through rings (lists of Vectors, same count)."""
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    vs = [[bm.verts.new(p) for p in ring] for ring in rings_xyz]
    n = len(rings_xyz[0])
    for r in range(len(vs) - 1):
        for k in range(n):
            bm.faces.new((vs[r][k], vs[r][(k + 1) % n], vs[r + 1][(k + 1) % n], vs[r + 1][k]))
    bm.faces.new(vs[0][::-1]); bm.faces.new(vs[-1])
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    return ob


def build_geometry(pts):
    N = 48
    rings = []
    for z, cx, a, b in torso_rings(pts):
        rings.append([Vector((cx + a * math.cos(t), b * math.sin(t), z)) for t in (2 * math.pi * k / N for k in range(N))])
    # shoulders: close toward the neck hole
    z, cx, a, b = torso_rings(pts)[-1]
    for s in (0.35, 0.7, 1.0):
        zz = z + (P["neck_z"] - z) * math.sin(s * math.pi / 2)
        aa = a + (P["neck_r"] - a) * s ** 1.6; bb = b + (P["neck_r"] - b) * s ** 1.6
        rings.append([Vector((cx - 1.0 * s + aa * math.cos(t), bb * math.sin(t), zz)) for t in (2 * math.pi * k / N for k in range(N))])
    parts = [tube(rings, "torso")]
    sleeves = []
    for side in (1, -1):
        start, v, r, length = arm_axis(pts, side)
        L = length * P["sleeve_len"]
        u = v.orthogonal().normalized(); w = v.cross(u)
        start = start - v * 3.0  # reach into the torso so the union is solid
        R0, R1 = r + P["sleeve_ease"], r + P["sleeve_ease"] + P["sleeve_flare"]
        srings = []
        for i in range(9):
            t = i / 8; c = start + v * ((L + 3.0) * t); R = R0 + (R1 - R0) * t
            srings.append([c + (u * math.cos(a) + w * math.sin(a)) * R for a in (2 * math.pi * k / 24 for k in range(24))])
        parts.append(tube(srings, f"sleeve{side}"))
        sleeves.append((start, v, L + 3.0))
    # union by voxel remesh, then smooth
    bpy.ops.object.select_all(action="DESELECT")
    for o in parts: o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    sh = bpy.context.active_object; sh.name = "nyshirt"
    rm = sh.modifiers.new("remesh", "REMESH"); rm.mode = "VOXEL"; rm.voxel_size = P["voxel"]
    bpy.ops.object.modifier_apply(modifier="remesh")
    sm = sh.modifiers.new("smooth", "SMOOTH"); sm.iterations = P["smooth_iters"]; sm.factor = 0.6
    bpy.ops.object.modifier_apply(modifier="smooth")
    # open the hem, the neck and the cuffs
    bm = bmesh.new(); bm.from_mesh(sh.data); bm.normal_update()
    cx_top = torso_rings(pts)[-1][1]
    kill = []
    for f in bm.faces:
        c = f.calc_center_median(); n = f.normal
        if c.z < P["hem_z"] + 0.8 and n.z < -0.5: kill.append(f); continue
        if c.z > P["neck_z"] - 1.6 and n.z > 0.4 and Vector((c.x - (cx_top - 1.0), c.y)).length < P["neck_r"] + 0.8: kill.append(f); continue
        for s0, v, L in sleeves:
            if (c - s0).dot(v) > L - 0.7 and n.dot(v) > 0.5: kill.append(f); break
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    bm.to_mesh(sh.data); bm.free()
    for p in sh.data.polygons: p.use_smooth = True
    return sh


def add_uvs(sh, cx_front):
    """Front faces get the left half of the texture (the print); everything else the plain right half."""
    me = sh.data
    uv = me.uv_layers.new(name="map")
    ys = [v.co.y for v in me.vertices]; zs = [v.co.z for v in me.vertices]
    y0, y1, z0, z1 = min(ys), max(ys), min(zs), max(zs)
    span = max(y1 - y0, z1 - z0)
    for p in me.polygons:
        front = p.normal.x > 0.25 and p.center.x > cx_front
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            u = (co.y - (y0 + y1) / 2) / span + 0.5  # model +Y is Rem's left = image right when seen from the front
            u = 1 - u
            v = (co.z - z0) / span
            me.loops[li].vertex_index
            uv.data[li].uv = (u * 0.5, v) if front else (0.5 + u * 0.5, v)
    return (y0, y1, z0, z1, span)


def transfer_weights(sh, src):
    """Copy skin weights from Rem's body (nearest surface), hem follows the pelvis rather than the legs."""
    # nearest-vertex blend: each shirt vertex takes the inverse-distance mix of its 6 nearest body vertices
    names = [g.name for g in src.vertex_groups]
    sw = []
    for v in src.data.vertices: sw.append([(names[g.group], g.weight) for g in v.groups if g.weight > 0])
    pos = [src.matrix_world @ v.co for v in src.data.vertices]
    kd = KDTree(len(pos)); [kd.insert(c, k) for k, c in enumerate(pos)]; kd.balance()
    groups = {}
    for v in sh.data.vertices:
        acc = {}
        hits = kd.find_n(sh.matrix_world @ v.co, 6)
        for _, k, d in hits:
            wd = 1.0 / max(d, 0.05) ** 2
            for n, w in sw[k]: acc[n] = acc.get(n, 0) + w * wd
        tot = sum(acc.values()) or 1
        for n, w in acc.items():
            if n not in groups: groups[n] = sh.vertex_groups.new(name=n)
            groups[n].add([v.index], w / tot, "REPLACE")
    if "pelvis" not in groups: sh.vertex_groups.new(name="pelvis")
    print("WEIGHTS groups", len(groups))
    pelvis = sh.vertex_groups.get("pelvis")
    for v in sh.data.vertices:
        t = min(1.0, max(0.0, (P["hem_follow_from"] - v.co.z) / 8.0))
        ws = {g.group: g.weight for g in v.groups}
        leg = sum(w for gi, w in ws.items() if sh.vertex_groups[gi].name.startswith("leg_"))
        if t > 0 and leg > 0:
            for gi, w in ws.items():
                if sh.vertex_groups[gi].name.startswith("leg_"): sh.vertex_groups[gi].add([v.index], w * (1 - t), "REPLACE")
            pelvis.add([v.index], ws.get(pelvis.index, 0) + leg * t, "REPLACE")
    bpy.ops.object.select_all(action="DESELECT"); sh.select_set(True); bpy.context.view_layer.objects.active = sh
    bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
    bpy.ops.object.vertex_group_normalize_all(lock_active=False)
    used = {gg.group for v in sh.data.vertices for gg in v.groups if gg.weight > 0}
    for g in [g for g in sh.vertex_groups if g.index not in used]: sh.vertex_groups.remove(g)  # drop empty groups


def material(sh, tex):
    m = bpy.data.materials.new("familiar_nyshirt"); m.use_nodes = True
    t = m.node_tree.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(tex)
    m.node_tree.links.new(t.outputs["Color"], m.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    sh.data.materials.clear(); sh.data.materials.append(m)


def main():
    reset()
    pts = body_points()
    sh = build_geometry(pts)
    solid = sh.modifiers.new("solid", "SOLIDIFY"); solid.thickness = P["thickness"]; solid.offset = -1
    bpy.ops.object.modifier_apply(modifier="solid")
    front_cx = torso_rings(pts)[-8][1]
    bounds = add_uvs(sh, front_cx)
    material(sh, f"{W}/shirt_color.png")
    # weights from the glTF body, moved into model space
    objs = import_gltf(f"{W}/export/models/heroes_wip/familiar/familiar.glb")  # has materials
    g = next(o for o in objs if o.name == "familiar.familiar")
    body = g.copy(); body.data = g.data.copy(); bpy.context.scene.collection.objects.link(body)
    body.parent = None; body.modifiers.clear(); body.matrix_world = TO_MODEL @ g.matrix_world
    mats = [m.name for m in body.data.materials]
    bm = bmesh.new(); bm.from_mesh(body.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if mats[f.material_index].split(".")[0] != "familiar_body"], context="FACES")
    bm.to_mesh(body.data); bm.free()
    bpy.context.view_layer.update()
    transfer_weights(sh, body)
    bpy.data.objects.remove(body, do_unlink=True)
    for o in objs: bpy.data.objects.remove(o, do_unlink=True)
    objs = import_gltf(f"{W}/export_anim/models/heroes_wip/familiar/familiar.glb")  # has animations
    garm = next(o for o in objs if o.type == "ARMATURE")
    print("SHIRT verts", len(sh.data.vertices), "faces", len(sh.data.polygons), "groups", len(sh.vertex_groups), "bounds", [round(b, 1) for b in bounds])
    # posed preview copy in glTF space, on the animated armature
    sh.matrix_world = TO_MODEL.inverted() @ sh.matrix_world
    bpy.context.view_layer.objects.active = sh; sh.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    sh.parent = garm; sh.matrix_parent_inverse = garm.matrix_world.inverted()
    am = sh.modifiers.new("arm", "ARMATURE"); am.object = garm
    bpy.ops.wm.save_as_mainfile(filepath=f"{W}/shirt_posed.blend")


main()
