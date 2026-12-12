"""Builds the README / GitHub images for Poise in the same style as ShipMesh's.

    python docs/make_images.py      (needs Pillow and Inter; renders in /tmp/render/*.png)
"""
import os
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = "/usr/share/fonts/opentype/inter/"
BG_TOP, BG_BOTTOM = (20, 22, 26), (37, 42, 49)
CARD, CARD_LINE = (38, 43, 50), (52, 58, 67)
TEXT, TEXT_2, TEXT_3 = (245, 246, 248), (200, 204, 212), (140, 146, 158)
# Palette from Poise's own Symmetry Colours: green on the mirror axis, then yellow, orange, red
GREEN, YELLOW, ORANGE, RED = (43, 212, 122), (242, 210, 60), (245, 138, 46), (238, 75, 75)
ACCENT = GREEN
ACCENT_DIM = (28, 140, 82)
BEIGE, BEIGE_LIGHT, BEIGE_DARK = (205, 184, 150), (226, 210, 182), (168, 146, 112)
SS = 3  # supersampling for clean edges


def font(weight, size):
    return ImageFont.truetype(FONTS + f"Inter-{weight}.otf", size * SS)


def canvas(w, h):
    w, h = w * SS, h * SS
    img = Image.new("RGB", (w, h), BG_TOP)
    px = ImageDraw.Draw(img)
    for y in range(h):  # vertical gradient, as ShipMesh
        t = y / (h - 1)
        px.line([(0, y), (w, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(BG_TOP, BG_BOTTOM)))
    grid = Image.new("L", (w, h), 0)
    g = ImageDraw.Draw(grid)
    step = 48 * SS
    for x in range(0, w, step):
        g.line([(x, 0), (x, h)], fill=10, width=SS)
    for y in range(0, h, step):
        g.line([(0, y), (w, y)], fill=10, width=SS)
    img.paste((255, 255, 255), (0, 0), grid)
    return img


def card(d, box, radius=22):
    x0, y0, x1, y1 = [v * SS for v in box]
    d.rounded_rectangle((x0, y0, x1, y1), radius=radius * SS, fill=CARD, outline=CARD_LINE, width=2 * SS)


def text(d, xy, s, weight, size, fill, anchor="la"):
    d.text((xy[0] * SS, xy[1] * SS), s, font=font(weight, size), fill=fill, anchor=anchor)


def dot(d, xy, r, fill):
    x, y = xy[0] * SS, xy[1] * SS
    d.ellipse((x - r * SS, y - r * SS, x + r * SS, y + r * SS), fill=fill)


def finish(img, path):
    img = img.resize((img.width // SS, img.height // SS), Image.LANCZOS)
    img.save(path)
    return img


def wordmark(d, left_x, top_y, size, show_axis=True):
    """'poise' in white with a green 'o' sitting on a thin mirror axis. Returns the right end."""
    f = font("Bold", size)
    letters = "poise"
    colours = [TEXT, GREEN, TEXT, TEXT, TEXT]
    widths = [f.getlength(letters[:i]) for i in range(len(letters) + 1)]
    x0, y = left_x * SS, top_y * SS
    for i, ch in enumerate(letters):
        d.text((x0 + widths[i], y), ch, font=f, fill=colours[i])
    if show_axis:
        asc, desc = f.getmetrics()
        cx = x0 + (widths[1] + widths[2]) / 2
        w = max(2, int(size * SS * 0.018))
        d.rounded_rectangle((cx - w / 2, y + asc * 0.05, cx + w / 2, y + asc + desc * 0.6), radius=w / 2, fill=GREEN)
    return (x0 + widths[-1]) / SS


def icon(size=256):
    """Rounded tile: the green 'o' of the wordmark, cut by a thin mirror axis."""
    s = size * SS
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=int(s * 0.22), fill=(30, 33, 39), outline=(48, 53, 61),
                        width=max(1, s // 120))
    cx, cy, r, ring = s / 2, s / 2, s * 0.27, s * 0.075
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=GREEN)
    d.pieslice((cx - r, cy - r, cx + r, cy + r), 90, 270, fill=ACCENT_DIM)  # left half in shade
    d.ellipse((cx - r + ring, cy - r + ring, cx + r - ring, cy + r - ring), fill=(30, 33, 39))
    w = s * 0.022
    d.rounded_rectangle((cx - w / 2, cy - r - s * 0.1, cx + w / 2, cy + r + s * 0.1), radius=w / 2, fill=(240, 244, 242))
    return img.resize((size, size), Image.LANCZOS)


def paste_icon(img, xy, size):
    ic = icon(size * SS // SS * 1).resize((size * SS, size * SS), Image.LANCZOS)
    img.paste(ic, (xy[0] * SS, xy[1] * SS), ic)


def featured():
    img = canvas(1920, 1080)
    d = ImageDraw.Draw(img)
    big = icon(320).resize((320 * SS, 320 * SS), Image.LANCZOS)
    img.paste(big, (150 * SS, 150 * SS), big)
    wordmark(d, 150, 478, 150, show_axis=False)  # the icon above already shows the axis
    text(d, (156, 690), "Align any mesh to its mirror axis", "Regular", 44, TEXT_2)
    text(d, (156, 758), "Blender 4.2+  ·  Free & open source (GPL)", "Medium", 30, TEXT_3)
    d.rounded_rectangle((155 * SS, 842 * SS, 160 * SS, 934 * SS), radius=2 * SS, fill=ACCENT)
    text(d, (185, 850), "Scans, photogrammetry, imports and kitbash parts:", "Medium", 31, TEXT_2)
    text(d, (185, 894), "mirror plane on X = 0, on the floor, at real size.", "Medium", 31, TEXT_2)
    cards = [("Find Mirror", ["Automatic symmetry plane, even with", "a missing side, holes or noise"]),
             ("Check", ["Match %, three candidates to pick from", "Symmetry colours: green = both sides match"]),
             ("Fix & Size", ["Floor & centre, turns, pick by hand", "Real size from 2 points · one-click undo"])]
    for i, (title, lines) in enumerate(cards):
        y = 120 + i * 295
        card(d, (1060, y, 1770, y + 250))
        dot(d, (1118, y + 66), 12, ACCENT)
        text(d, (1148, y + 40), title, "SemiBold", 44, TEXT)
        for j, line in enumerate(lines):
            text(d, (1118, y + 112 + j * 44), line, "Regular", 29, TEXT_2)
    return finish(img, os.path.join(HERE, "featured.png"))


def workflow():
    img = canvas(1920, 1080)
    d = ImageDraw.Draw(img)
    ic = icon(104).resize((104 * SS, 104 * SS), Image.LANCZOS)
    img.paste(ic, (120 * SS, 70 * SS), ic)
    wordmark(d, 252, 58, 66, show_axis=False)
    text(d, (254, 156), "Find · Check · Fix · Done", "Regular", 32, TEXT_2)
    text(d, (1800, 104), "Blender 4.2+  ·  N panel  ·  Poise tab", "Regular", 30, TEXT_3, anchor="ra")
    steps = [("Find", ["Select the model,", "press Find Mirror", "", "Floor and stray", "specks left out"]),
             ("Check", ["Match % and a bar", "", "Symmetry colours,", "mirror preview,", "other candidates"]),
             ("Fix", ["Floor & centre,", "face back, +90", "", "Pick the middle line", "or the floor by hand"]),
             ("Done", ["Baked into the mesh,", "clean transform", "", "Real size from", "2 points · undo all"])]
    for i, (title, lines) in enumerate(steps):
        x = 120 + i * 430
        card(d, (x, 300, x + 390, 860))
        dot(d, (x + 70, 390), 38, ACCENT)
        text(d, (x + 70, 390), str(i + 1), "Bold", 40, (255, 255, 255), anchor="mm")
        text(d, (x + 40, 462), title, "Bold", 54, TEXT)
        for j, line in enumerate(lines):
            if line:
                text(d, (x + 40, 562 + j * 44), line, "Regular", 30, TEXT_2)
        if i < 3:
            ax, ay = (x + 392) * SS, 390 * SS
            d.line([(ax + 4 * SS, ay), (ax + 22 * SS, ay)], fill=ACCENT, width=5 * SS)
            d.polygon([(ax + 20 * SS, ay - 12 * SS), (ax + 36 * SS, ay), (ax + 20 * SS, ay + 12 * SS)], fill=ACCENT)
    return finish(img, os.path.join(HERE, "workflow.png"))


def preview(renders="/tmp/render"):
    """Before / after / colours from Cycles renders of a test scan (made with Blender)."""
    img = canvas(1920, 860)
    d = ImageDraw.Draw(img)
    text(d, (120, 70), "One click", "Bold", 56, TEXT)
    text(d, (122, 140), "A tilted, off-centre scan with a side missing, put on X = 0 and the floor.", "Regular", 30, TEXT_2)
    labels = [("Before", "tilted, off-centre, a side missing"),
              ("After", "mirror plane on X = 0, on the floor"),
              ("Symmetry colours", "green = sides match, red = they differ")]
    cw = 540
    chh = int((cw - 24) * 520 / 640)  # the renders' own aspect, no empty band
    for i, name in enumerate(("before", "after", "colours")):
        x = 120 + i * (cw + 30)
        card(d, (x, 230, x + cw, 230 + chh + 130))
        shot = Image.open(os.path.join(renders, f"{name}.png")).convert("RGB")
        shot = shot.resize((cw - 24, int((cw - 24) * shot.height / shot.width)), Image.LANCZOS).crop((0, 0, cw - 24, chh))
        shot = shot.resize((shot.width * SS, shot.height * SS), Image.LANCZOS)
        mask = Image.new("L", shot.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, shot.width - 1, shot.height - 1), radius=14 * SS, fill=255)
        img.paste(shot, ((x + 12) * SS, 242 * SS), mask)
        dot(d, (x + 36, 230 + chh + 62), 16, ACCENT)
        text(d, (x + 36, 230 + chh + 62), str(i + 1), "Bold", 18, (255, 255, 255), anchor="mm")
        text(d, (x + 64, 230 + chh + 44), labels[i][0], "SemiBold", 30, TEXT)
        text(d, (x + 64, 230 + chh + 86), labels[i][1], "Regular", 22, TEXT_3)
    return finish(img, os.path.join(HERE, "preview.png"))


def social():
    """GitHub social preview, 1280 x 640."""
    img = canvas(1280, 640)
    d = ImageDraw.Draw(img)
    ic = icon(240).resize((240 * SS, 240 * SS), Image.LANCZOS)
    img.paste(ic, (110 * SS, 200 * SS), ic)
    wordmark(d, 410, 170, 128, show_axis=False)
    text(d, (416, 352), "Align any mesh to its mirror axis", "Regular", 38, TEXT_2)
    text(d, (416, 410), "Blender add-on  ·  free & open source", "Medium", 28, TEXT_3)
    return finish(img, os.path.join(HERE, "social.png"))


def logo():
    """The wordmark alone on a transparent background, for the top of the README."""
    img = Image.new("RGBA", (620 * SS, 220 * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    wordmark(d, 20, 10, 150)
    img = img.crop(img.getbbox()).resize((img.crop(img.getbbox()).width // SS, img.crop(img.getbbox()).height // SS),
                                          Image.LANCZOS)
    img.save(os.path.join(HERE, "logo.png"))


if __name__ == "__main__":
    logo()
    icon(256).save(os.path.join(HERE, "icon.png"))
    featured()
    workflow()
    preview()
    social()
    print("done")
