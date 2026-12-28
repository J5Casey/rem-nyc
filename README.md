# Rem I ♥ NY shirt

Deadlock model mod: Rem in an oversized "I ♥ NY" shirt.

`tools/build.sh` rebuilds everything headless from a decompile of Rem's model: texture, shirt mesh (Blender), material
and the compiled model (CS2's resourcecompiler under Wine). `tools/verify.sh` renders the compiled model in real
animation clips. See the top of `tools/build.sh` for what it needs.

Notes from making it:
- Never add a body group. Other players' visible parts come from a server mask built from Valve's model, so an added
  group is always off for them. The shirt lives inside Valve's existing body group choices.
- Cloth-sim meshes crash the compiler, so the coat is swapped for the no-shirt clothes plus the shirt.

`kit/` is [deadlock-modding-kit](https://github.com/J5Casey/deadlock-modding-kit) as a submodule
(`git submodule update --init`).

License: GPL-3.0.
