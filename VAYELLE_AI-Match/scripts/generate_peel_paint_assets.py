"""
VAYELLE — Original Peel-Off Material & Paint Art Texture Generator

Generates 8 Peel-Off Material designs and 8 Paint Art designs (each with a
1024x1024 PNG texture and a 256x256 PNG thumbnail) under:
  app/static/peel_off_paint/peel_off/
  app/static/peel_off_paint/paint_art/
"""
import math
import os
import random
from PIL import Image, ImageDraw, ImageFilter

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
PEEL_DIR = os.path.join(ROOT_DIR, 'app', 'static', 'peel_off_paint', 'peel_off')
PAINT_DIR = os.path.join(ROOT_DIR, 'app', 'static', 'peel_off_paint', 'paint_art')

SIZE = 1024
THUMB_SIZE = 256


def _add_fabric_weave(img, strength=14, step=6):
    """Adds subtle woven textile micro-grain for Peel-off physical skin realism."""
    overlay = Image.new('RGBA', img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    w, h = img.size
    for x in range(0, w, step):
        c = (255, 255, 255, strength) if (x // step) % 2 == 0 else (0, 0, 0, strength)
        d.line([(x, 0), (x, h)], fill=c, width=1)
    for y in range(0, h, step):
        c = (255, 255, 255, strength // 2) if (y // step) % 2 == 0 else (0, 0, 0, strength)
        d.line([(0, y), (w, y)], fill=c, width=1)
    return Image.alpha_composite(img.convert('RGBA'), overlay).convert('RGB')


def _draw_petal_flower(draw, cx, cy, r, petals, petal_col, center_col, outline_col=None, width=4, rot=0.0):
    for i in range(petals):
        a = rot + (2 * math.pi * i / petals)
        px = cx + math.cos(a) * r * 0.58
        py = cy + math.sin(a) * r * 0.58
        pr = r * 0.44
        bbox = [px - pr, py - pr, px + pr, py + pr]
        draw.ellipse(bbox, fill=petal_col, outline=outline_col, width=width if outline_col else 0)
    cr = r * 0.34
    draw.ellipse([cx - cr, cy - cr, cx + cr, cy + cr], fill=center_col, outline=outline_col, width=width if outline_col else 0)


def _draw_organic_blob(draw, cx, cy, rx, ry, points, wobble, seed, fill, outline=None, width=0):
    rng = random.Random(seed)
    pts = []
    for i in range(points):
        ang = 2 * math.pi * i / points
        scale = 1.0 + rng.uniform(-wobble, wobble)
        pts.append((cx + math.cos(ang) * rx * scale, cy + math.sin(ang) * ry * scale))
    draw.polygon(pts, fill=fill, outline=outline, width=width)


# ──────────────────────────────────────────────────────────────────────────────
# 8 PEEL-OFF MATERIAL DESIGNS (Textured, layered, fabric/cutout/print skins)
# ──────────────────────────────────────────────────────────────────────────────

def gen_comet_terracotta_cutout():
    """Inspired by Reference Photo 2: vivid burnt-orange graphic with cream tear-away & frayed threads."""
    img = Image.new('RGB', (SIZE, SIZE), (235, 96, 36))
    d = ImageDraw.Draw(img)
    rng = random.Random(101)
    # Organic white line-art contour motifs across terracotta ground
    for i in range(26):
        cx = rng.randint(40, SIZE - 40)
        cy = rng.randint(40, SIZE - 40)
        rx = rng.randint(48, 120)
        ry = rng.randint(42, 105)
        pts = []
        for k in range(14):
            a = 2 * math.pi * k / 14
            rad = 0.72 + 0.38 * math.sin(k * 2.1 + i)
            pts.append((cx + math.cos(a) * rx * rad, cy + math.sin(a) * ry * rad))
        d.polygon(pts, fill=(224, 84, 28), outline=(250, 244, 232), width=5)
    # Cream canvas overlay strips + frayed thread edges
    for strip_y in [0, 880]:
        d.rectangle([0, strip_y, SIZE, strip_y + 144], fill=(244, 238, 224))
    for _ in range(180):
        x = rng.randint(0, SIZE)
        y = rng.choice([140, 880]) + rng.randint(-18, 18)
        dx = rng.randint(-28, 28)
        dy = rng.randint(-14, 14)
        d.line([(x, y), (x + dx, y + dy)], fill=(248, 244, 234), width=rng.randint(1, 3))
    # Scattered fine cream frayed fibers over orange cutout
    for _ in range(140):
        x = rng.randint(0, SIZE)
        y = rng.randint(145, 875)
        d.line([(x, y), (x + rng.randint(-34, 34), y + rng.randint(-12, 12))], fill=(246, 240, 228), width=2)
    return _add_fabric_weave(img, strength=18, step=5)


def gen_indigo_botanical_weave():
    img = Image.new('RGB', (SIZE, SIZE), (24, 42, 78))
    d = ImageDraw.Draw(img)
    rng = random.Random(202)
    # Subtle woven jacquard diagonal ribs
    for x in range(-SIZE, SIZE * 2, 22):
        d.line([(x, 0), (x + SIZE, SIZE)], fill=(30, 52, 94), width=4)
    palette = [(232, 212, 176), (196, 148, 92), (118, 168, 176), (242, 234, 216)]
    for row in range(4):
        for col in range(4):
            cx = 128 + col * 256 + (64 if row % 2 else 0)
            cy = 128 + row * 256
            pcol = palette[(row + col) % len(palette)]
            # Leaves
            for la in [0.5, 2.1, 3.6, 5.2]:
                lx = cx + math.cos(la) * 68
                ly = cy + math.sin(la) * 68
                d.ellipse([lx - 22, ly - 12, lx + 22, ly + 12], fill=(82, 126, 114))
            _draw_petal_flower(d, cx, cy, 64, 6, pcol, (214, 166, 72), outline_col=(18, 30, 56), width=3, rot=row * 0.4)
    return _add_fabric_weave(img, strength=20, step=4)


def gen_bauhaus_geo_patch():
    img = Image.new('RGB', (SIZE, SIZE), (242, 236, 223))
    d = ImageDraw.Draw(img)
    blocks = [
        ((0, 0, 512, 512), (222, 76, 52)),
        ((512, 0, 1024, 512), (28, 56, 98)),
        ((0, 512, 512, 1024), (235, 184, 54)),
        ((512, 512, 1024, 1024), (242, 236, 223)),
    ]
    for box, col in blocks:
        d.rectangle(box, fill=col)
    # Geometric cutouts
    d.pieslice([60, 60, 452, 452], 0, 270, fill=(242, 236, 223))
    d.ellipse([580, 68, 956, 444], fill=(235, 184, 54))
    d.polygon([(80, 940), (256, 580), (432, 940)], fill=(20, 24, 30))
    d.rectangle([580, 580, 956, 750], fill=(34, 134, 126))
    d.rectangle([580, 790, 956, 956], fill=(222, 76, 52))
    # Stitched seam lines
    for i in range(20, SIZE, 28):
        d.line([(512, i), (512, i + 14)], fill=(255, 250, 240), width=4)
        d.line([(i, 512), (i + 14, 512)], fill=(255, 250, 240), width=4)
    return _add_fabric_weave(img, strength=14, step=6)


def gen_ink_contour_topo():
    img = Image.new('RGB', (SIZE, SIZE), (245, 241, 232))
    d = ImageDraw.Draw(img)
    centers = [(260, 280), (760, 250), (500, 560), (220, 820), (800, 800)]
    for cx, cy in centers:
        for r in range(36, 360, 28):
            pts = []
            for k in range(48):
                a = 2 * math.pi * k / 48
                wob = 1.0 + 0.16 * math.sin(3 * a + r * 0.02) + 0.08 * math.cos(5 * a)
                pts.append((cx + math.cos(a) * r * wob, cy + math.sin(a) * r * 0.82 * wob))
            pts.append(pts[0])
            col = (24, 28, 34) if (r // 28) % 3 != 0 else (210, 92, 48)
            d.line(pts, fill=col, width=4 if (r // 28) % 3 == 0 else 3)
    return _add_fabric_weave(img, strength=12, step=5)


def gen_sunset_terrazzo_skin():
    img = Image.new('RGB', (SIZE, SIZE), (248, 242, 234))
    d = ImageDraw.Draw(img)
    rng = random.Random(505)
    cols = [(228, 92, 62), (242, 174, 62), (56, 126, 134), (42, 52, 74), (212, 118, 138), (168, 194, 162)]
    for i in range(160):
        cx = rng.randint(20, SIZE - 20)
        cy = rng.randint(20, SIZE - 20)
        rad = rng.randint(18, 66)
        sides = rng.randint(4, 7)
        rot = rng.uniform(0, 6.28)
        pts = [(cx + math.cos(rot + 2 * math.pi * k / sides) * rad * rng.uniform(0.7, 1.25),
                cy + math.sin(rot + 2 * math.pi * k / sides) * rad * rng.uniform(0.7, 1.25)) for k in range(sides)]
        d.polygon(pts, fill=cols[i % len(cols)])
    return _add_fabric_weave(img, strength=14, step=6)


def gen_emerald_velvet_damask():
    img = Image.new('RGB', (SIZE, SIZE), (16, 68, 56))
    d = ImageDraw.Draw(img)
    for row in range(4):
        for col in range(4):
            cx = 128 + col * 256
            cy = 128 + row * 256
            d.polygon([(cx, cy - 104), (cx + 88, cy), (cx, cy + 104), (cx - 88, cy)], fill=(24, 92, 76), outline=(212, 175, 85), width=4)
            _draw_petal_flower(d, cx, cy, 56, 8, (32, 118, 96), (218, 182, 92), outline_col=(218, 182, 92), width=2)
    return _add_fabric_weave(img, strength=22, step=4)


def gen_kinetic_grid_mesh():
    img = Image.new('RGB', (SIZE, SIZE), (26, 32, 44))
    d = ImageDraw.Draw(img)
    step = 64
    for y in range(0, SIZE, step):
        for x in range(0, SIZE, step):
            idx = (x // step + y // step) % 4
            if idx == 0:
                d.polygon([(x, y), (x + step, y), (x + step, y + step)], fill=(56, 189, 248))
            elif idx == 1:
                d.polygon([(x, y), (x + step, y + step), (x, y + step)], fill=(244, 114, 182))
            elif idx == 2:
                d.ellipse([x + 10, y + 10, x + step - 10, y + step - 10], fill=(250, 204, 21))
            d.rectangle([x, y, x + step, y + step], outline=(15, 23, 42), width=4)
    return _add_fabric_weave(img, strength=16, step=4)


def gen_floral_washed_denim():
    img = Image.new('RGB', (SIZE, SIZE), (62, 94, 138))
    d = ImageDraw.Draw(img)
    rng = random.Random(808)
    for y in range(0, SIZE, 4):
        shade = 56 + ((y * 7) % 18)
        d.line([(0, y), (SIZE, y)], fill=(shade, shade + 30, shade + 76), width=2)
    for i in range(14):
        cx = rng.randint(70, SIZE - 70)
        cy = rng.randint(70, SIZE - 70)
        r = rng.randint(44, 86)
        _draw_petal_flower(d, cx, cy, r, 5, (242, 236, 224), (224, 146, 86), outline_col=(36, 58, 92), width=3, rot=rng.uniform(0, 3))
    # Denim topstitch border line
    for x in range(12, SIZE - 12, 26):
        d.line([(x, 28), (x + 14, 28)], fill=(224, 152, 64), width=5)
        d.line([(x, SIZE - 28), (x + 14, SIZE - 28)], fill=(224, 152, 64), width=5)
    return _add_fabric_weave(img, strength=20, step=4)


# ──────────────────────────────────────────────────────────────────────────────
# 8 PAINT ART DESIGNS (Direct surface artwork, illustrations, cartoons, murals)
# ──────────────────────────────────────────────────────────────────────────────

def gen_pop_cartoon_splash():
    """Inspired by Reference Photo 1: vibrant pink, lime green, violet & sky-blue cartoon blobs."""
    img = Image.new('RGB', (SIZE, SIZE), (242, 138, 184))
    d = ImageDraw.Draw(img)
    # Lime green organic splatter zones
    _draw_organic_blob(d, 210, 220, 210, 175, 18, 0.28, 11, (168, 214, 62), outline=(22, 22, 26), width=8)
    _draw_organic_blob(d, 820, 760, 220, 190, 18, 0.28, 12, (168, 214, 62), outline=(22, 22, 26), width=8)
    # Violet cartoon splash
    _draw_organic_blob(d, 760, 240, 220, 180, 16, 0.32, 13, (124, 88, 212), outline=(22, 22, 26), width=8)
    _draw_organic_blob(d, 280, 780, 195, 160, 16, 0.30, 14, (124, 88, 212), outline=(22, 22, 26), width=8)
    # Sky-blue accent & cartoon flowers
    _draw_organic_blob(d, 510, 510, 190, 150, 16, 0.25, 15, (56, 178, 232), outline=(22, 22, 26), width=8)
    _draw_petal_flower(d, 510, 510, 96, 6, (254, 224, 72), (242, 102, 48), outline_col=(22, 22, 26), width=6)
    _draw_petal_flower(d, 210, 220, 68, 5, (255, 255, 255), (242, 138, 184), outline_col=(22, 22, 26), width=5)
    # Cartoon eyes & freckles
    d.ellipse([720, 680, 810, 790], fill=(255, 255, 255), outline=(22, 22, 26), width=7)
    d.ellipse([755, 722, 792, 764], fill=(22, 22, 26))
    for fx, fy in [(390, 200), (430, 240), (350, 250), (620, 840), (665, 815)]:
        d.ellipse([fx - 9, fy - 9, fx + 9, fy + 9], fill=(142, 48, 88))
    return img


def gen_neon_botanical_bloom():
    img = Image.new('RGB', (SIZE, SIZE), (22, 20, 36))
    d = ImageDraw.Draw(img)
    rng = random.Random(222)
    leaf_cols = [(34, 211, 153), (74, 222, 128), (45, 212, 191)]
    for i in range(18):
        x = rng.randint(80, SIZE - 80)
        y = rng.randint(80, SIZE - 80)
        ang = rng.uniform(0, 3.14)
        d.ellipse([x - 64, y - 24, x + 64, y + 24], fill=leaf_cols[i % len(leaf_cols)], outline=(12, 12, 20), width=4)
    flower_cols = [(255, 79, 163), (251, 146, 60), (250, 204, 21), (192, 132, 252)]
    for i in range(10):
        cx = 130 + (i % 3) * 380 + (120 if (i // 3) % 2 else 0)
        cy = 150 + (i // 3) * 280
        _draw_petal_flower(d, cx, cy, 88, 6, flower_cols[i % len(flower_cols)], (255, 248, 220), outline_col=(18, 16, 28), width=5, rot=i * 0.35)
    return img


def gen_street_graffiti_burst():
    img = Image.new('RGB', (SIZE, SIZE), (244, 244, 246))
    d = ImageDraw.Draw(img)
    rng = random.Random(333)
    spray_cols = [(239, 68, 68), (59, 130, 246), (250, 204, 21), (16, 185, 129), (168, 85, 247)]
    for i in range(28):
        x0 = rng.randint(0, SIZE)
        y0 = rng.randint(0, SIZE)
        x1 = x0 + rng.randint(-260, 260)
        y1 = y0 + rng.randint(-260, 260)
        d.line([(x0, y0), (x1, y1)], fill=spray_cols[i % len(spray_cols)], width=rng.randint(18, 46))
    # Bold black street tags / lightning zigzags
    for _ in range(10):
        pts = [(rng.randint(80, SIZE - 80), rng.randint(80, SIZE - 80)) for _ in range(4)]
        d.line(pts, fill=(18, 20, 26), width=16, joint='curve')
    for i in range(36):
        cx = rng.randint(40, SIZE - 40)
        cy = rng.randint(40, SIZE - 40)
        r = rng.randint(8, 26)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=spray_cols[i % len(spray_cols)], outline=(18, 20, 26), width=3)
    return img


def gen_pastel_doodle_party():
    img = Image.new('RGB', (SIZE, SIZE), (254, 244, 232))
    d = ImageDraw.Draw(img)
    rng = random.Random(444)
    cols = [(255, 148, 178), (138, 206, 242), (164, 232, 178), (255, 214, 112), (196, 168, 248)]
    for i in range(22):
        cx = rng.randint(70, SIZE - 70)
        cy = rng.randint(70, SIZE - 70)
        c = cols[i % len(cols)]
        kind = i % 3
        if kind == 0:
            # 5-point doodle star
            pts = []
            for k in range(10):
                rad = 56 if k % 2 == 0 else 25
                a = -math.pi / 2 + k * math.pi / 5
                pts.append((cx + math.cos(a) * rad, cy + math.sin(a) * rad))
            d.polygon(pts, fill=c, outline=(36, 36, 44), width=5)
        elif kind == 1:
            # Smiling doodle cloud
            for ox, oy, r in [(-28, 8, 28), (0, -10, 34), (28, 8, 28)]:
                d.ellipse([cx + ox - r, cy + oy - r, cx + ox + r, cy + oy + r], fill=c, outline=(36, 36, 44), width=5)
            d.rectangle([cx - 32, cy + 4, cx + 32, cy + 36], fill=c)
        else:
            # Lightning bolt
            pts = [(cx - 10, cy - 48), (cx + 22, cy - 48), (cx + 2, cy - 4), (cx + 26, cy - 4), (cx - 14, cy + 52), (cx - 2, cy + 8), (cx - 26, cy + 8)]
            d.polygon(pts, fill=c, outline=(36, 36, 44), width=5)
    return img


def gen_watercolor_prism_wash():
    img = Image.new('RGB', (SIZE, SIZE), (250, 248, 245))
    overlay = Image.new('RGBA', (SIZE, SIZE), (0, 0, 0, 0))
    rng = random.Random(555)
    washes = [(244, 114, 182, 130), (56, 189, 248, 130), (250, 204, 21, 125), (167, 139, 250, 130), (52, 211, 153, 125)]
    for i in range(18):
        layer = Image.new('RGBA', (SIZE, SIZE), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        cx = rng.randint(100, SIZE - 100)
        cy = rng.randint(100, SIZE - 100)
        _draw_organic_blob(ld, cx, cy, rng.randint(160, 280), rng.randint(130, 250), 16, 0.35, 700 + i, washes[i % len(washes)])
        layer = layer.filter(ImageFilter.GaussianBlur(radius=22))
        overlay = Image.alpha_composite(overlay, layer)
    img = Image.alpha_composite(img.convert('RGBA'), overlay).convert('RGB')
    return img


def gen_tropical_hibiscus_mural():
    img = Image.new('RGB', (SIZE, SIZE), (18, 92, 84))
    d = ImageDraw.Draw(img)
    # Lush palm fronds
    for cx, cy in [(140, 180), (880, 180), (180, 840), (860, 840), (512, 512)]:
        for a_deg in range(0, 360, 45):
            a = math.radians(a_deg)
            x2 = cx + math.cos(a) * 190
            y2 = cy + math.sin(a) * 190
            d.line([(cx, cy), (x2, y2)], fill=(38, 148, 108), width=22)
    # Vivid hibiscus blooms
    blooms = [(240, 260, (244, 63, 94)), (780, 280, (251, 146, 60)), (512, 520, (250, 204, 21)), (260, 770, (236, 72, 153)), (780, 760, (244, 63, 94))]
    for cx, cy, col in blooms:
        _draw_petal_flower(d, cx, cy, 118, 5, col, (254, 240, 138), outline_col=(14, 52, 46), width=5)
    return img


def gen_retro_comic_halftone():
    img = Image.new('RGB', (SIZE, SIZE), (254, 215, 72))
    d = ImageDraw.Draw(img)
    # Ben-Day halftone dots
    for y in range(24, SIZE, 44):
        for x in range(24, SIZE, 44):
            d.ellipse([x - 10, y - 10, x + 10, y + 10], fill=(242, 102, 58))
    # Comic starbursts
    for cx, cy, r_out, r_in, col in [(340, 340, 240, 140, (56, 189, 248)), (710, 690, 250, 148, (239, 68, 68))]:
        pts = []
        for k in range(20):
            r = r_out if k % 2 == 0 else r_in
            a = k * math.pi / 10
            pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
        d.polygon(pts, fill=col, outline=(18, 18, 22), width=10)
    # Speech-bubble pop accent
    d.ellipse([540, 120, 920, 380], fill=(255, 255, 255), outline=(18, 18, 22), width=10)
    d.ellipse([120, 620, 440, 900], fill=(168, 85, 247), outline=(18, 18, 22), width=10)
    return img


def gen_cosmic_swirl_ink():
    img = Image.new('RGB', (SIZE, SIZE), (15, 18, 38))
    d = ImageDraw.Draw(img)
    # Swirling colorful aurora ribbons
    ribbons = [
        ((0, 220), (340, 80), (680, 420), (1024, 180), (99, 102, 241), 88),
        ((0, 520), (310, 740), (700, 300), (1024, 580), (236, 72, 153), 76),
        ((0, 840), (360, 620), (720, 920), (1024, 720), (45, 212, 191), 72),
    ]
    for p0, p1, p2, p3, col, w in ribbons:
        pts = []
        for t_i in range(41):
            t = t_i / 40.0
            mt = 1 - t
            x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
            y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
            pts.append((x, y))
        d.line(pts, fill=col, width=w, joint='curve')
        d.line(pts, fill=(250, 204, 21), width=6, joint='curve')
    rng = random.Random(909)
    for _ in range(75):
        sx = rng.randint(20, SIZE - 20)
        sy = rng.randint(20, SIZE - 20)
        sr = rng.randint(3, 9)
        d.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(255, 250, 230))
    return img


PEEL_OFF_GENERATORS = {
    'comet-terracotta-cutout': gen_comet_terracotta_cutout,
    'indigo-botanical-weave': gen_indigo_botanical_weave,
    'bauhaus-geo-patch': gen_bauhaus_geo_patch,
    'ink-contour-topo': gen_ink_contour_topo,
    'sunset-terrazzo-skin': gen_sunset_terrazzo_skin,
    'emerald-velvet-damask': gen_emerald_velvet_damask,
    'kinetic-grid-mesh': gen_kinetic_grid_mesh,
    'floral-washed-denim': gen_floral_washed_denim,
}

PAINT_ART_GENERATORS = {
    'pop-cartoon-splash': gen_pop_cartoon_splash,
    'neon-botanical-bloom': gen_neon_botanical_bloom,
    'street-graffiti-burst': gen_street_graffiti_burst,
    'pastel-doodle-party': gen_pastel_doodle_party,
    'watercolor-prism-wash': gen_watercolor_prism_wash,
    'tropical-hibiscus-mural': gen_tropical_hibiscus_mural,
    'retro-comic-halftone': gen_retro_comic_halftone,
    'cosmic-swirl-ink': gen_cosmic_swirl_ink,
}


def main():
    os.makedirs(PEEL_DIR, exist_ok=True)
    os.makedirs(PAINT_DIR, exist_ok=True)

    for slug, fn in PEEL_OFF_GENERATORS.items():
        img = fn()
        tex_path = os.path.join(PEEL_DIR, f'{slug}.png')
        thumb_path = os.path.join(PEEL_DIR, f'{slug}_thumb.png')
        img.save(tex_path, 'PNG', optimize=True)
        img.resize((THUMB_SIZE, THUMB_SIZE), Image.Resampling.LANCZOS).save(thumb_path, 'PNG', optimize=True)
        print(f'Generated Peel-Off: {slug} ({os.path.getsize(tex_path)} bytes)')

    for slug, fn in PAINT_ART_GENERATORS.items():
        img = fn()
        tex_path = os.path.join(PAINT_DIR, f'{slug}.png')
        thumb_path = os.path.join(PAINT_DIR, f'{slug}_thumb.png')
        img.save(tex_path, 'PNG', optimize=True)
        img.resize((THUMB_SIZE, THUMB_SIZE), Image.Resampling.LANCZOS).save(thumb_path, 'PNG', optimize=True)
        print(f'Generated Paint Art: {slug} ({os.path.getsize(tex_path)} bytes)')


if __name__ == '__main__':
    main()
