"""Generate assets/cover_page_banner.png — premium 16:9 project cover."""
import math
from PIL import Image, ImageDraw, ImageFilter
from _art import (BLUE, GREEN, MUTED, PURPLE, WHITE, add_particles,
                  font, glow_rect, mono, vgradient)

W, H = 1920, 1080
img = vgradient(W, H).convert("RGBA")
img = add_particles(img, n=160)
d = ImageDraw.Draw(img)

# ── Right-side abstract decision-graph visualization ────────────────────────
# soft radial glow behind the network
glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
gd = ImageDraw.Draw(glow)
gd.ellipse([1180, 300, 1880, 980], fill=(57, 255, 158, 22))
gd.ellipse([1320, 180, 1900, 760], fill=(180, 124, 255, 20))
glow = glow.filter(ImageFilter.GaussianBlur(120))
img.alpha_composite(glow)

cx, cy = 1500, 560          # graph centre
hub = (cx, cy)
nodes = []
for i in range(6):
    ang = math.radians(-90 + i * 60)
    r = 230
    nodes.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
# satellites
sat = []
for i, (nx, ny) in enumerate(nodes):
    ang = math.atan2(ny - cy, nx - cx)
    sat.append((nx + 120 * math.cos(ang), ny + 120 * math.sin(ang)))

ln = Image.new("RGBA", (W, H), (0, 0, 0, 0))
ld = ImageDraw.Draw(ln)
pal = [GREEN, BLUE, PURPLE]
for i, (nx, ny) in enumerate(nodes):
    c = pal[i % 3]
    ld.line([hub[0], hub[1], nx, ny], fill=c + (150,), width=3)
    ld.line([nx, ny, sat[i][0], sat[i][1]], fill=c + (90,), width=2)
ln = ln.filter(ImageFilter.GaussianBlur(0.5))
img.alpha_composite(ln)

d = ImageDraw.Draw(img)


def dot(p, color, r, halo=True):
    x, y = p
    if halo:
        hl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        hd = ImageDraw.Draw(hl)
        hd.ellipse([x - r * 2.6, y - r * 2.6, x + r * 2.6, y + r * 2.6], fill=color + (70,))
        hl = hl.filter(ImageFilter.GaussianBlur(14))
        img.alpha_composite(hl)
    dd = ImageDraw.Draw(img)
    dd.ellipse([x - r, y - r, x + r, y + r], fill=color + (255,),
               outline=WHITE + (230,), width=2)


for i, p in enumerate(sat):
    dot(p, pal[i % 3], 9, halo=False)
for i, p in enumerate(nodes):
    dot(p, pal[i % 3], 17)
dot(hub, WHITE, 30)
d2 = ImageDraw.Draw(img)
d2.text((cx, cy), "₹$", font=font("Bold", 26), fill=(10, 16, 34), anchor="mm")

# ── Left: title block ───────────────────────────────────────────────────────
d.text((96, 300), "REFUND", font=font("Bold", 132), fill=WHITE)
# neon-accented second word
d.text((96, 432), "SENTINEL", font=font("Bold", 132), fill=GREEN)
d.text((104, 600), "Autonomous refund triage, approval & fraud defense",
       font=font("Medium", 34), fill=WHITE)
d.text((104, 648), "for high-volume customer support operations.",
       font=font("Medium", 34), fill=MUTED)

# tagline pills
pills = [("Autonomous", GREEN), ("Secure", BLUE), ("Auditable", PURPLE)]
px = 104
for txt, col in pills:
    bb = d.textbbox((0, 0), txt, font=font("Medium", 26))
    w = bb[2] - bb[0]
    d.rounded_rectangle([px, 724, px + w + 56, 776], radius=26,
                        fill=(18, 28, 54, 255), outline=col + (255,), width=2)
    d.ellipse([px + 20, 744, px + 32, 756], fill=col + (255,))
    d.text((px + 44, 736), txt, font=font("Medium", 26), fill=WHITE)
    px += w + 56 + 22

# accent rule under title
d.line([104, 268, 660, 268], fill=GREEN + (255,), width=4)
d.text((104, 232), "AI AGENTS CAPSTONE  ·  AGENTS FOR BUSINESS", font=mono(22), fill=MUTED)

# ── Bottom-left feature row ─────────────────────────────────────────────────
feats = [
    ("Multi-Agent", "ADK 2.0 Workflow graph", GREEN),
    ("MCP Tools", "5 domain tools over stdio", BLUE),
    ("Human-in-Loop", "RequestInput approvals", PURPLE),
]
fx = 104
for title, sub, col in feats:
    box = (fx, 860, fx + 360, 980)
    glow_rect(img, box, col, radius=18, glow=18, fill=(16, 24, 48), fill_a=230)
    dd = ImageDraw.Draw(img)
    dd.ellipse([fx + 24, 894, fx + 44, 914], fill=col + (255,))
    dd.text((fx + 60, 884), title, font=font("Bold", 27), fill=WHITE)
    dd.text((fx + 60, 924), sub, font=font("Regular", 20), fill=MUTED)
    fx += 384

img.convert("RGB").save("cover_page_banner.png", "PNG")
print("wrote cover_page_banner.png", img.size)
