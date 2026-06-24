"""Reusable Pillow helpers for premium dark/glassmorphism submission art."""
import math
from PIL import Image, ImageDraw, ImageFilter, ImageFont

GF = "/usr/share/fonts/truetype/google-fonts"
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"

# Palette
NAVY_TOP = (7, 11, 26)
NAVY_BOT = (14, 22, 48)
GLASS = (22, 31, 58)
WHITE = (234, 240, 255)
MUTED = (138, 151, 184)
GREEN = (57, 255, 158)
BLUE = (79, 195, 255)
PURPLE = (180, 124, 255)
ORANGE = (255, 138, 61)
RED = (255, 92, 110)


def font(weight="Bold", size=40):
    try:
        return ImageFont.truetype(f"{GF}/Poppins-{weight}.ttf", size)
    except Exception:
        return ImageFont.truetype(MONO, size)


def mono(size=28):
    return ImageFont.truetype(MONO, size)


def vgradient(w, h, top=NAVY_TOP, bot=NAVY_BOT):
    base = Image.new("RGB", (w, h), top)
    top_arr = base.load()
    for y in range(h):
        t = y / max(h - 1, 1)
        r = int(top[0] + (bot[0] - top[0]) * t)
        g = int(top[1] + (bot[1] - top[1]) * t)
        b = int(top[2] + (bot[2] - top[2]) * t)
        for x in range(w):
            top_arr[x, y] = (r, g, b)
    return base


def add_particles(img, n=140, seed=7):
    import random
    rnd = random.Random(seed)
    w, h = img.size
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for _ in range(n):
        x, y = rnd.randint(0, w), rnd.randint(0, h)
        r = rnd.choice([1, 1, 2, 2, 3])
        col = rnd.choice([GREEN, BLUE, PURPLE, WHITE])
        a = rnd.randint(18, 70)
        d.ellipse([x - r, y - r, x + r, y + r], fill=col + (a,))
    layer = layer.filter(ImageFilter.GaussianBlur(0.6))
    img.alpha_composite(layer)
    return img


def glow_rect(img, box, color, radius=22, glow=26, fill=GLASS, fill_a=235, width=3):
    """Rounded glass card with a soft neon glow border."""
    w, h = img.size
    x0, y0, x1, y1 = box
    # Glow layer
    gl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(gl)
    for i, a in enumerate((40, 70, 110)):
        pad = glow - i * (glow // 3)
        gd.rounded_rectangle([x0 - pad, y0 - pad, x1 + pad, y1 + pad],
                             radius=radius + pad, outline=color + (a,), width=width + 2)
    gl = gl.filter(ImageFilter.GaussianBlur(glow / 2.4))
    img.alpha_composite(gl)
    # Glass fill + crisp border
    cd = ImageDraw.Draw(img)
    cd.rounded_rectangle(box, radius=radius, fill=fill + (fill_a,),
                         outline=color + (255,), width=width)
    return img


def center_text(d, box, lines, color=WHITE, title_font=None, body_font=None,
                title_color=None, gap=8):
    """Draw a stack of centered lines inside box. lines = [(text, font, color)]."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    heights = []
    for text, f, _ in lines:
        bb = d.textbbox((0, 0), text, font=f)
        heights.append(bb[3] - bb[1])
    total = sum(heights) + gap * (len(lines) - 1)
    y = (y0 + y1) / 2 - total / 2
    for (text, f, col), hgt in zip(lines, heights):
        bb = d.textbbox((0, 0), text, font=f)
        w_ = bb[2] - bb[0]
        d.text((cx - w_ / 2, y - bb[1]), text, font=f, fill=col)
        y += hgt + gap


def arrow(d, p0, p1, color=MUTED, width=4, head=14, label=None, lf=None,
          label_color=None, dash=False):
    x0, y0 = p0
    x1, y1 = p1
    if dash:
        # dashed line
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = int(dist // 16)
        for i in range(steps):
            t0 = i / steps
            t1 = (i + 0.55) / steps
            d.line([x0 + (x1 - x0) * t0, y0 + (y1 - y0) * t0,
                    x0 + (x1 - x0) * t1, y0 + (y1 - y0) * t1], fill=color + (255,), width=width)
    else:
        d.line([x0, y0, x1, y1], fill=color + (255,), width=width)
    ang = math.atan2(y1 - y0, x1 - x0)
    for s in (-1, 1):
        d.line([x1, y1,
                x1 - head * math.cos(ang - s * 0.5),
                y1 - head * math.sin(ang - s * 0.5)], fill=color + (255,), width=width)
    if label:
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        bb = d.textbbox((0, 0), label, font=lf)
        lw, lh = bb[2] - bb[0], bb[3] - bb[1]
        pad = 8
        d.rounded_rectangle([mx - lw / 2 - pad, my - lh / 2 - pad - 2,
                             mx + lw / 2 + pad, my + lh / 2 + pad - 2],
                            radius=9, fill=(10, 16, 34, 230),
                            outline=(label_color or color) + (255,), width=2)
        d.text((mx - lw / 2, my - lh / 2 - bb[1] - 2), label, font=lf,
               fill=(label_color or color))
