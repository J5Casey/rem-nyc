"""Write a variant of Rem's decompiled model source.
make_vmdl.py <src.vmdl> <out.vmdl> [--drop Class1,Class2] [--meshes a,b|all]"""
import sys, argparse, keyvalues3 as kv3
ap = argparse.ArgumentParser(); ap.add_argument("src"); ap.add_argument("out")
ap.add_argument("--drop", default=""); ap.add_argument("--meshes", default="all")
ap.add_argument("--nyshirt", help="DMX path (as the compiler sees it) of the shirt: swap the coat for it")
ap.add_argument("--proxy", help="cloth proxy DMX path for the shirt; without it the cloth simulation is dropped")
a = ap.parse_args()
d = kv3.read(a.src)
root = d.value["rootNode"]
drop = set(filter(None, a.drop.split(",")))
root["children"] = [c for c in root["children"] if c["_class"] not in drop]
if a.meshes != "all":
    keep = set(a.meshes.split(","))
    for c in root["children"]:
        if c["_class"] == "RenderMeshList":
            c["children"] = [m for m in c["children"] if m.get("name") in keep]
        if c["_class"] == "BodyGroupList":
            for bg in c["children"]:
                for ch in bg["children"]: ch["meshes"] = [m for m in ch["meshes"] if m in keep]
        if c["_class"] == "LODGroupList":
            for g in c["children"]: g["mesh_references"] = [m for m in g["mesh_references"] if m.get("mesh_name") in keep]
            c["children"] = [g for g in c["children"] if g["mesh_references"]]  # drop emptied LOD groups
if a.nyshirt:
    # swap the cloth-simulated coat for the coat-less clothes + the shirt. A mesh may sit in only one LOD
    # group, so LODs 1-3 get their own copies (same source file).
    COAT = lambda m: m.startswith(("clothes", "8inf_clothes_nosim", "static_ui_shirt"))
    ADD = ["8inf_clothes_no_shirt", "nyshirt"]
    sfx = lambda lod: "" if lod == 0 else f"_lod{lod}"
    if a.proxy:  # keep Valve's cloth settings (bone colliders, the tail chain) with the shirt's own proxy
        for c in root["children"]:
            if c["_class"] == "ClothProxyMeshList":
                c["children"][0]["filename"] = a.proxy; c["children"][0]["name"] = "nyshirt_proxy"
    else:
        root["children"] = [c for c in root["children"] if c["_class"] not in ("ClothProxyMeshList", "Softbody")]
    nlod = next(len(c["children"]) for c in root["children"] if c["_class"] == "LODGroupList")
    for c in root["children"]:
        if c["_class"] == "RenderMeshList":
            base = next(m for m in c["children"] if m["name"] == "8inf_clothes_no_shirt")
            c["children"] = [m for m in c["children"] if not COAT(m["name"]) and m["name"] != "8inf_clothes_no_shirt"]
            for lod in range(nlod):
                # each copy needs its own file (reusing one source file 3+ times crashes the compiler)
                for name, fn in (("8inf_clothes_no_shirt", base["filename"]), ("nyshirt", a.nyshirt)):
                    m = dict(base); m.update(name=name + sfx(lod), filename=fn.replace(".dmx", sfx(lod) + ".dmx")); c["children"].append(m)
        if c["_class"] == "BodyGroupList":
            # the shirt gets its own always-on body group: adding it to every existing choice pushes a
            # choice past ~20 meshes, which crashes the compiler
            for bg in c["children"]:
                for ch in bg["children"]:
                    ch["meshes"] = [m for m in ch["meshes"] if not COAT(m) and m != "8inf_clothes_no_shirt"]
            bg0 = c["children"][0]
            c["children"].append({"_class": "BodyGroup", "name": "nyshirt", "children": [
                {"_class": "BodyGroupChoice", "name": "on", "meshes": [n + sfx(l) for l in range(nlod) for n in ADD]}],
                **{k: v for k, v in bg0.items() if k not in ("_class", "name", "children")}})
        if c["_class"] == "LODGroupList":
            for lod, g in enumerate(c["children"]):
                refs = [r for r in g["mesh_references"] if not COAT(r["mesh_name"]) and r["mesh_name"] != "8inf_clothes_no_shirt"]
                g["mesh_references"] = refs + [{"mesh_name": n + sfx(lod)} for n in ADD]
def esc(v):  # the keyvalues3 writer does not escape quotes inside strings
    if isinstance(v, str): return v.replace('"', '\\"')
    if isinstance(v, list): return [esc(x) for x in v]
    if isinstance(v, dict): return {k: esc(x) for k, x in v.items()}
    return v
d.value = esc(d.value)
kv3.write(d, a.out)
print("wrote", a.out, [c["_class"] for c in root["children"]])
