#!/bin/bash
# Headless CS2 resourcecompiler under plain Wine, drawing to a virtual X display (:77), never the real screen.
# rc.sh <args...>   e.g. rc.sh -i content/csgo_addons/remnyc/models/x.vmdl   (paths relative to the CS2 folder)
C="$HOME/.local/share/Steam/steamapps/common/Counter-Strike Global Offensive"
pgrep -x Xvfb >/dev/null || (Xvfb :77 -screen 0 1280x800x24 -nolisten tcp >/dev/null 2>&1 &); sleep 0.5
cd "$C/game/bin/win64"
env -u WAYLAND_DISPLAY DISPLAY=:77 WINEPREFIX=$HOME/Games/prefixes/cs2wine WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=;d3d11,dxgi,d3d10core=n" DXVK_LOG_LEVEL=none \
  nice wine ./resourcecompiler.exe -nop4 -game csgo "$@" 2>&1 | grep -vE "MESA|pci id for|dri2|DRI3"
