"""Build Rem's oversized shirt in headless Blender.

blender -b -P build_shirt.py -- <work dir>

Works in Valve's model space (the decompiled DMX: inches, X forward, Y left, Z up) on Rem's hero
model familiar_wip (work/dec_wip), whose body mesh carries the real skin weights.
Writes shirt_wip.blend: Rem (body, head, coat-less clothes) + the skinned shirt on Rem's armature.
"""
import bpy, bmesh, math, sys, os, re
from mathutils import Matrix, Vector
from mathutils.kdtree import KDTree

W = sys.argv[sys.argv.index("--") + 1]
P = dict(  # all in model units (inches)
    neck_z=37.0, neck_r=5.2, shoulder_z=33.5, hem_z=0.4,
    train_from=12.0, train=0.9,  # the back of the hem trails behind her on the floor
    ease=4.2, flare=0.32, flare_from=21.0,
    sleeve_len=0.55, sleeve_ease=2.2, sleeve_flare=1.4, sleeve_blend=(-1.0, 3.0),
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


def import_dmx(path):
    before = set(bpy.data.objects)
    try:
        bpy.ops.import_scene.smd(filepath=path)
    except RuntimeError as e:  # the head's flex drivers fail after the mesh is already built
        print("DMX import warning", path, str(e).splitlines()[-1])
    return [o for o in bpy.data.objects if o not in before]


def body_points():
    """Rem's body + pajama coat vertices in model space (no tail, hat or props): sets the shirt's size."""
    pts = []
    for f in ("familiar_wip_familiar.dmx", "familiar_wip_static_ui_shirt10.dmx"):
        objs = import_dmx(f"{W}/dec_wip/{f}")
        for o in objs:
            if o.type == "MESH" and o.name != "smd_bone_vis":
                pts += [o.matrix_world @ v.co for v in o.data.vertices]
        for o in objs: bpy.data.objects.remove(o, do_unlink=True)
    return [p for p in pts if p.x > -12.5 and p.z < 38]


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


SLEEVES = []  # (start, direction, length) per sleeve, set by build_geometry
SLEEVE_R = []  # outer radius per sleeve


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
    # train: below train_from the back of the shirt sweeps backward, more the lower it gets
    z0, cx0, a0, _ = torso_rings(pts)[0]
    for v in parts[0].data.vertices:
        d = P["train_from"] - v.co.z
        back = min(1.0, max(0.0, (cx0 - v.co.x) / a0))
        if d > 0 and back > 0:
            v.co.x -= P["train"] * d * d / P["train_from"] * back ** 1.5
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
        SLEEVE_R.append(R1)
    SLEEVES[:] = sleeves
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
    # hem and cuffs: straight cuts; neck: drop the cap faces
    def cut(co, no):
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=co, plane_no=no, clear_outer=True)
    cut(Vector((0, 0, P["hem_z"] + 0.6)), Vector((0, 0, -1)))
    for s0, v, L in sleeves:
        cut(s0 + v * (L - 0.5), v)
    bm.normal_update()
    kill = [f for f in bm.faces
            if f.normal.z > 0.4 and f.calc_center_median().z > P["neck_z"] - 1.6
            and Vector((f.calc_center_median().x - (cx_top - 1.0), f.calc_center_median().y)).length < P["neck_r"] + 0.8]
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
            v = (co.z - z0) / span
            me.loops[li].vertex_index
            uv.data[li].uv = (u * 0.5, v) if front else (0.5 + u * 0.5, v)
    return (y0, y1, z0, z1, span)


ALLOWED = re.compile(r"^(pelvis|spine_\d|neck_0|clavicle.*|scapula.*|arm_(upper|lower)_[LR].*|elbow_helper_[LR]|leg_upper_[LR].*)$")


def allowed_bone(arm, name):
    """A shirt may follow the torso, arms and thighs; anything else (hands, feet, tail) goes to its nearest allowed parent."""
    b = arm.data.bones.get(name)
    while b and not ALLOWED.match(b.name): b = b.parent
    return b.name if b else "pelvis"


def rig_sleeves(sh, arm):
    """Sleeves follow the upper arm fully, like a real tee: weight ramps from 0 just inside the shoulder joint to
    1 a couple of inches past it, only within the sleeve's radius. Everything else keeps the torso weights, so a
    raised arm bends the sleeve at the shoulder instead of dragging the whole side of the shirt."""
    b0, b1 = P["sleeve_blend"]
    for side in "LR":
        bone = arm.data.bones[f"arm_upper_{side}"]
        joint = arm.matrix_world @ bone.head_local
        k = next(i for i, sl in enumerate(SLEEVES) if (sl[1].y > 0) == (bone.head_local.y > 0))
        s0, v, L = SLEEVES[k]
        reach = SLEEVE_R[k] + 1.5  # sleeve radius plus the remesh/smooth wobble
        target = sh.vertex_groups.get(f"arm_upper_{side}") or sh.vertex_groups.new(name=f"arm_upper_{side}")
        arm_groups = {g.index for g in sh.vertex_groups if g.name.startswith(f"arm_upper_{side}")}
        n = 0
        for vert in sh.data.vertices:
            co = sh.matrix_world @ vert.co
            t = (co - joint).dot(v)
            radial = ((co - joint) - v * t).length
            ws = {g.group: g.weight for g in vert.groups}
            if t < b0 or radial > reach:
                f = 0.0
            else:
                x = min(1.0, (t - b0) / (b1 - b0)); f = x * x * (3 - 2 * x); n += 1
            rest = {g: w for g, w in ws.items() if g not in arm_groups}
            tot = sum(rest.values())
            if tot <= 0:  # only arm weights: fall back to the collarbone for the torso share
                cla = sh.vertex_groups.get(f"clavicle_{side}") or sh.vertex_groups.new(name=f"clavicle_{side}")
                rest, tot = {cla.index: 1.0}, 1.0
            for g in arm_groups: sh.vertex_groups[g].remove([vert.index])
            for g, w in rest.items(): sh.vertex_groups[g].add([vert.index], (1 - f) * w / tot, "REPLACE")
            if f > 0: target.add([vert.index], f, "REPLACE")
        print("SLEEVE", side, "verts", n, "reach", round(reach, 1))


def transfer_weights(sh, src, arm):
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
            for n, w in sw[k]:
                n = allowed_bone(arm, n); acc[n] = acc.get(n, 0) + w * wd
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
    # The long hem follows the hips (above), so it trails on the floor standing and flies back with her when she
    # runs. Rejected: root_motion (the hem stays on the floor when Rem jumps or floats, a column of shirt) and an
    # even blend of both thighs (Rem runs with her legs tucked, so the hem folds up).
    bpy.ops.object.select_all(action="DESELECT"); sh.select_set(True); bpy.context.view_layer.objects.active = sh
    bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
    bpy.ops.object.vertex_group_smooth(group_select_mode="ALL", factor=0.5, repeat=8)  # fabric stretches, not tears
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
    bpy.ops.object.vertex_group_normalize_all(lock_active=False)
    used = {gg.group for v in sh.data.vertices for gg in v.groups if gg.weight > 0}
    for g in [g for g in sh.vertex_groups if g.index not in used]: sh.vertex_groups.remove(g)  # drop empty groups


def material(sh, tex):
    m = bpy.data.materials.new("familiar_nyshirt"); m.use_nodes = True
    t = m.node_tree.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(tex)
    m.node_tree.links.new(t.outputs["Color"], m.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    sh.data.materials.clear(); sh.data.materials.append(m)


def texture_rem(objs):
    """Give Rem's imported materials their real colour maps (from the glTF export), for renders only."""
    import glob
    for o in objs:
        if o.type != "MESH": continue
        for m in o.data.materials:
            if not m: continue
            base = m.name.split(".")[0]
            hits = sorted(glob.glob(f"{W}/export_wip/{base}_color_png_*.png"))
            if not hits: continue
            m.use_nodes = True
            t = m.node_tree.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(hits[-1])
            t.image.alpha_mode = "NONE"  # alpha holds a mask, not transparency
            bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
            m.node_tree.links.new(t.outputs["Color"], bsdf.inputs["Base Color"])


def main():
    reset()
    pts = body_points()
    sh = build_geometry(pts)
    solid = sh.modifiers.new("solid", "SOLIDIFY"); solid.thickness = P["thickness"]; solid.offset = -1
    bpy.ops.object.modifier_apply(modifier="solid")
    front_cx = torso_rings(pts)[-8][1]
    bounds = add_uvs(sh, front_cx)
    material(sh, f"{W}/shirt_color.png")
    # Rem as the game builds the I<3NY version: body, head, the coat-less clothes (nightcap, watch)
    rem = []
    for f in ("familiar_wip_familiar.dmx", "familiar_wip_head5.dmx", "familiar_wip_8inf_clothes_no_shirt11.dmx"):
        rem += import_dmx(f"{W}/dec_wip/{f}")
    arm = next(o for o in rem if o.type == "ARMATURE")
    for o in [o for o in rem if o.type == "ARMATURE" and o is not arm] + [o for o in bpy.data.objects if o.name.startswith("smd_bone_vis")]:
        bpy.data.objects.remove(o, do_unlink=True)
    rem = [o for o in bpy.data.objects if o.type == "MESH" and o is not sh]
    for o in rem:
        if o.parent is not arm:
            mw = o.matrix_world.copy(); o.parent = arm; o.matrix_world = mw
        for md in o.modifiers:
            if md.type == "ARMATURE": md.object = arm
    texture_rem(rem)
    # weights from Valve's own coat (the non-simulated version): its sleeves and shoulders were weighted by
    # their artists for these animations, and the shirt is a bigger version of the same shape
    coat = [o for o in import_dmx(f"{W}/dec_wip/familiar_wip_8inf_clothes_nosim9.dmx") if o.type == "MESH" and o.name != "smd_bone_vis"][0]
    mats = [m.name.split(".")[0] for m in coat.data.materials]
    bm = bmesh.new(); bm.from_mesh(coat.data)  # keep the coat cloth only, not the watch or the nightcap
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if mats[f.material_index] != "familiar_clothes" or f.calc_center_median().z > 38], context="FACES")
    bm.to_mesh(coat.data); bm.free()
    transfer_weights(sh, coat, arm)
    for o in [o for o in bpy.data.objects if o.name.startswith(("familiar_wip_8inf_clothes_nosim", "smd_bone_vis"))]:
        bpy.data.objects.remove(o, do_unlink=True)
    sh.parent = arm; sh.matrix_parent_inverse = arm.matrix_world.inverted()
    am = sh.modifiers.new("arm", "ARMATURE"); am.object = arm
    print("SHIRT verts", len(sh.data.vertices), "faces", len(sh.data.polygons), "groups", len(sh.vertex_groups), "bounds", [round(b, 1) for b in bounds])
    bpy.ops.wm.save_as_mainfile(filepath=f"{W}/shirt_wip.blend")


main()
