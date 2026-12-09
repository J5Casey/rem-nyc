"""Shirt texture: 2048x1024. Left half = the front (white + I <3 NY print), right half = plain white.
python3 make_texture.py <out.png> [print centre u] [print centre v] [print height]   (u, v in 0..1 of the left half, v up)"""
import sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter

out = sys.argv[1]
cu = float(sys.argv[2]) if len(sys.argv) > 2 else 0.5
cv = float(sys.argv[3]) if len(sys.argv) > 3 else 0.62
ph = float(sys.argv[4]) if len(sys.argv) > 4 else 0.22
W, H = 2048, 1024
SHIRT = (240, 238, 232)
INK = (20, 20, 22)
RED = (214, 24, 40)
FONT = "/usr/share/fonts/noto/NotoSerif-ExtraBold.ttf"

img = Image.new("RGB", (W, H), SHIRT)
# subtle fabric noise so it isn't flat plastic
import random
random.seed(1)
noise = Image.effect_noise((W, H), 12).convert("L").filter(ImageFilter.GaussianBlur(0.6))
img = Image.composite(img, Image.new("RGB", (W, H), (226, 224, 218)), noise.point(lambda p: 255 if p > 120 else 215))

# the print, drawn on its own square canvas then placed on the front half
S = 1000
pr = Image.new("RGBA", (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(pr)
f = ImageFont.truetype(FONT, 430)
# "I" top-left, heart top-right, "NY" spanning the bottom: the classic 2x2 layout
d.text((S * 0.25, S * 0.27), "I", font=f, fill=INK, anchor="mm")
cx, cy, r = S * 0.72, S * 0.28, S * 0.2  # heart from two circles and a triangle
d.ellipse((cx - r, cy - r * 0.95, cx + r * 0.05, cy + r * 0.1), fill=RED)
d.ellipse((cx - r * 0.05, cy - r * 0.95, cx + r, cy + r * 0.1), fill=RED)
d.polygon([(cx - r * 0.98, cy - r * 0.25), (cx + r * 0.98, cy - r * 0.25), (cx, cy + r * 1.15)], fill=RED)
d.text((S * 0.5, S * 0.73), "NY", font=f, fill=INK, anchor="mm")

half = W // 2
size = int(ph * H)
pr = pr.resize((size, size), Image.LANCZOS)
x = int(cu * half - size / 2); y = int((1 - cv) * H - size / 2)
img.paste(pr, (x, y), pr)
img.save(out)
print("print at", x, y, size)
