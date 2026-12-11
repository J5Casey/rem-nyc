#!/bin/bash
# Rem in an oversized I<3NY shirt: rebuild everything, headless. Needs work/dec_wip, work/raw and work/export_wip
# (Source2Viewer decompile/export of models/heroes_wip/familiar/familiar_wip.vmdl_c), Blender + Blender Source
# Tools, Wine, Xvfb and the CS2 Workshop Tools. Output: work/out/pak01_dir.vpk
set -euo pipefail
T=$(cd "$(dirname "$0")" && pwd); M=$(dirname "$T"); W=$M/work
S=$M/../../tools/s2v/Source2Viewer-CLI
CS2="$HOME/.local/share/Steam/steamapps/common/Counter-Strike Global Offensive"
SRC="$CS2/content/csgo_addons/remnyc/models/heroes_wip/familiar"; OUT="$CS2/game/csgo_addons/remnyc/models/heroes_wip/familiar"
step() { echo "== $*"; }

step texture;  python3 "$T/make_texture.py" "$W/shirt_color.png" >/dev/null
step shirt;    nice blender -b -P "$T/build_shirt.py" -- "$W" 2>&1 | grep -E "^SHIRT"
step dmx;      rm -rf "$W/dmx_out"; mkdir -p "$W/dmx_out"
               nice blender -b "$W/shirt_wip.blend" -P "$T/export_shirt.py" -- "$W/dmx_out" 2>&1 | grep -E "^LOD"
step proxy;    nice blender -b "$W/shirt_wip.blend" -P "$T/make_proxy.py" -- "$W/dec_wip/familiar_wip_cloth_proxy.dmx" "$W/dmx_out/nyshirt_proxy.dmx" 2>&1 | grep -E "^PROXY"
               [ -n "$CLOTH" ] && nice blender -b -P "$T/add_cloth_attr.py" -- "$W"/dmx_out/nyshirt.dmx "$W"/dmx_out/nyshirt_lod?.dmx 2>&1 | grep -E "^CLOTHATTR|rror"
step source;   mkdir -p "$SRC/materials/rebuild"
               cp "$W"/dec_wip/*.dmx "$SRC/"
               cp "$W/dmx_out/nyshirt.dmx" "$SRC/familiar_wip_nyshirt.dmx"; cp "$W/dmx_out/nyshirt_proxy.dmx" "$SRC/familiar_wip_nyshirt_proxy.dmx"
               for l in 1 2 3; do cp "$W/dmx_out/nyshirt_lod$l.dmx" "$SRC/familiar_wip_nyshirt_lod$l.dmx"
                 cp "$W/dec_wip/familiar_wip_8inf_clothes_no_shirt11.dmx" "$SRC/familiar_wip_8inf_clothes_no_shirt11_lod$l.dmx"; done
               # placeholder materials: the compiled model only stores their names; the game uses its own
               for m in $(grep -ohE 'models/[a-z0-9_/]+\.vmat' "$W/dec_wip/familiar_wip.vmdl" | sort -u) models/heroes_wip/familiar/materials/familiar_nyshirt.vmat; do
                 mkdir -p "$(dirname "$CS2/content/csgo_addons/remnyc/$m")"
                 printf 'Layer0\n{\n\tshader "csgo_complex.vfx"\n}\n' > "$CS2/content/csgo_addons/remnyc/$m"; done
               "$M/.venv/bin/python" "$T/make_vmdl.py" "$W/dec_wip/familiar_wip.vmdl" "$SRC/familiar_wip.vmdl" \
                 --nyshirt models/heroes_wip/familiar/familiar_wip_nyshirt.dmx \
                 ${CLOTH:+--proxy models/heroes_wip/familiar/familiar_wip_nyshirt_proxy.dmx} >/dev/null
step compile;  while pgrep -f '^[A-Za-z]:.*[\\/]deadlock\.exe' >/dev/null; do sleep 30; done  # never compile (GPU) while the game runs
               rm -f "$OUT/familiar_wip.vmdl_c"
               "$T/rc.sh" -i "Z:$(echo "$SRC/familiar_wip.vmdl" | tr / '\\')" > "$W/compile.log" || true
               test -s "$OUT/familiar_wip.vmdl_c" || { echo "compile failed, see $W/compile.log"; exit 1; }
step assemble; rm -rf "$W/mod"; mkdir -p "$W/mod/models/heroes_wip/familiar/familiar_wip"
               cp "$OUT/familiar_wip.vmdl_c" "$W/mod/models/heroes_wip/familiar/"
               cp "$OUT"/familiar_wip/*_vmorf.vtex_c "$W/mod/models/heroes_wip/familiar/familiar_wip/"
               "$S" -i "$W/raw/models/heroes_wip/familiar/materials/familiar_clothes.vmat_c" -b DATA > "$W/coat_data.kv3" 2>/dev/null
               python3 -c "from PIL import Image; open('$W/shirt_color.rgba','wb').write(Image.open('$W/shirt_color.png').convert('RGBA').tobytes())"
               node "$T/make_material.mjs" "$W/raw/models/heroes_wip/familiar/materials/familiar_clothes.vmat_c" "$W/coat_data.kv3" "$W/shirt_color.rgba" 2048 1024 "$W/mod" | grep wrote
step vpk;      rm -rf "$W/out"; mkdir -p "$W/out"
               "$S" -i "$W/mod" --vpk_create "$W/out/pak01_dir.vpk" -q
               ls -la "$W/out"
