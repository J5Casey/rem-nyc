#!/bin/bash
# Render the built mod (work/mod) as the game would animate it: decode the compiled model with Source2Viewer,
# play real clips, render headless. verify.sh "<clip>:<frame> ..." [angles]  -> work/shots/v_*.png
set -euo pipefail
T=$(cd "$(dirname "$0")" && pwd); W=$(dirname "$T")/work; S=$T/../../../tools/s2v/Source2Viewer-CLI
POSES=${1:-"weapon_run_n:6 ability_stand_cast:12"}; ANGLES=${2:-"0 330"}
clips=$(for p in $POSES; do echo "${p%%:*}"; done | sort -u | paste -sd,)
rm -rf "$W/export_mod"; (cd "$W/mod" && nice "$S" -i models/heroes_wip/familiar/familiar_wip.vmdl_c \
  --game "$HOME/.local/share/Steam/steamapps/common/Deadlock/game/citadel" --gltf_export_format glb \
  --gltf_export_materials --gltf_animation_list "$clips" -o "$W/export_mod/familiar_wip.glb" -q 2>&1 | grep -vE "nyshirt|ui_hero_reveal" || true)
nice blender -b -P "$T/prep_built.py" -- "$W/export_mod/familiar_wip.glb" "$W/shirt_color.png" "$W/built.blend" >/dev/null 2>&1
H='Icosphere|8inf_body|eyes_closed|little_smile|nyshirt_lod|no_shirt_lod|_lod[123]|balloon|pillow'
for p in $POSES; do HIDE="$H" POSE="$p" nice blender -b -P "$T/render.py" -- "$W/built.blend" "$W/shots/v_${p/:/_}" $ANGLES >/dev/null 2>&1; done
ls "$W/shots" | grep "^v_"
