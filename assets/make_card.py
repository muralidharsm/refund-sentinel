"""Generate assets/card_thumbnail_560x280.png — Kaggle card (exact 560x280)."""
import math
from PIL import Image, ImageDraw, ImageFilter
from _art import (BLUE, GREEN, MUTED, PURPLE, WHITE, add_particles,
                  font, mono, vgradient)

W, H = 560, 280
img = vgradient(W, H).convert("RGBA")
img = add_particles(img, n=46)

# radial glow on right
glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
gd = ImageDraw.Draw(glow)
gd.ellipse([360, 40, 600, 280], fill=(57, 255, 158, 26))
gd.ellipse([400, 0, 620, 220], fill=(180, 124, 255, 22))
glow = glow.filter(ImageFilter.GaussianBlur(46))
img.alpha_composite(glow)

# mini node graph (right)
cx, cy = 452, 150
pal = [GREEN, BLUE, PURPLE]
nodes = []
for i in range(6):
    ang = math.radians(-90 + i * 60)
    nodes.append((cx + 74 * math.cos(ang), cy + 74 * math.sin(ang)))
ln = Image.new("RGBA", (W, H), (0, 0, 0, 0))
ld = ImageDraw.Draw(ln)
for i, (nx, ny) in enumerate(nodes):
    ld.line([cx, cy, nx, ny], fill=pal[i % 3] + (160,), width=2)
img.alpha_composite(ln)
d = ImageDraw.Draw(img)
for i, (nx, ny) in enumerate(nodes):
    c = pal[i % 3]
    d.ellipse([nx - 7, ny - 7, nx + 7, ny + 7], fill=c + (255,), outline=WHITE + (220,), width=1)
d.ellipse([cx - 13, cy - 13, cx + 13, cy + 13], fill=WHITE + (255,))
d.text((cx, cy), "$", font=font("Bold", 18), fill=(10, 16, 34), anchor="mm")

# text (left)
d.line([34, 86, 250, 86], fill=GREEN + (255,), width=3)
d.text((34, 60), "AGENTS FOR BUSINESS", font=mono(13), fill=MUTED)
d.text((32, 100), "REFUND", font=font("Bold", 50), fill=WHITE)
d.text((32, 150), "SENTINEL", font=font("Bold", 50), fill=GREEN)
d.text((34, 214), "Autonomous · Secure · Auditable", font=font("Medium", 17), fill=MUTED)

img.convert("RGB").save("card_thumbnail_560x280.png", "PNG")
print("wrote card_thumbnail_560x280.png", img.size)
