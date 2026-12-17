"""A tiny earnest kitchen robot proudly lifts a hilariously lopsided
sourdough loaf overhead like a championship trophy.

Pure stdlib, deterministic, no network. Renders at 2x and box-downsamples
for anti-aliasing, then writes a 1024x1024 PNG to /output/entry.png.
"""
import math
import os
import struct
import zlib

SS = 2                 # supersampling factor
W = 1024 * SS          # working canvas edge
OUT = 1024

buf = bytearray(W * W * 3)


def clamp(v, lo=0, hi=W - 1):
    return lo if v < lo else hi if v > hi else v


_luts = {}


def _lut(target, a):
    key = (target, round(a, 3))
    t = _luts.get(key)
    if t is None:
        ia = 1.0 - a
        t = bytes(int(i * ia + target * a) for i in range(256))
        _luts[key] = t
    return t


def span(y, x0, x1, rgb, a=1.0):
    """Blend a horizontal run of pixels."""
    if y < 0 or y >= W:
        return
    x0, x1 = clamp(int(round(x0))), clamp(int(round(x1)))
    if x1 < x0:
        return
    r, g, b = rgb
    base = (y * W + x0) * 3
    n = x1 - x0 + 1
    if a >= 0.999:
        buf[base:base + n * 3] = bytes((r, g, b)) * n
    else:
        seg = bytes(buf[base:base + n * 3])
        buf[base:base + n * 3] = bytes(
            v for trip in zip(seg[0::3].translate(_lut(r, a)),
                              seg[1::3].translate(_lut(g, a)),
                              seg[2::3].translate(_lut(b, a)))
            for v in trip)


def ellipse(cx, cy, rx, ry, rgb, a=1.0):
    y0, y1 = int(cy - ry), int(cy + ry)
    for y in range(max(0, y0), min(W - 1, y1) + 1):
        t = (y - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        span(y, cx - dx, cx + dx, rgb, a)


def polygon(pts, rgb, a=1.0):
    ys = [p[1] for p in pts]
    y0, y1 = max(0, int(min(ys))), min(W - 1, int(max(ys)))
    n = len(pts)
    for y in range(y0, y1 + 1):
        xs = []
        for i in range(n):
            x1, yy1 = pts[i]
            x2, yy2 = pts[(i + 1) % n]
            if (yy1 <= y < yy2) or (yy2 <= y < yy1):
                xs.append(x1 + (y - yy1) * (x2 - x1) / (yy2 - yy1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(y, xs[i], xs[i + 1], rgb, a)


def capsule(x1, y1, x2, y2, r, rgb, a=1.0):
    """Thick line segment with round caps."""
    dx, dy = x2 - x1, y2 - y1
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln * r, dx / ln * r
    polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
             (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], rgb, a)
    ellipse(x1, y1, r, r, rgb, a)
    ellipse(x2, y2, r, r, rgb, a)


def curve(pts, r, rgb, a=1.0):
    """Polyline through pts with round joints (for smiles / slashes)."""
    for i in range(len(pts) - 1):
        capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], r, rgb, a)


def arc_pts(cx, cy, rx, ry, a0, a1, steps=28):
    return [(cx + rx * math.cos(a0 + (a1 - a0) * i / steps),
             cy + ry * math.sin(a0 + (a1 - a0) * i / steps))
            for i in range(steps + 1)]


def smooth(pts, steps=10):
    """Catmull-Rom through closed control points -> smooth outline."""
    out = []
    n = len(pts)
    for i in range(n):
        p0, p1, p2, p3 = pts[(i - 1) % n], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        for s in range(steps):
            t = s / steps
            t2, t3 = t * t, t * t * t
            out.append((
                0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t +
                       (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 +
                       (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3),
                0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t +
                       (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 +
                       (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)))
    return out


def lerp(c1, c2, t):
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


def s(v):
    """Scale a 1024-space coordinate to the working canvas."""
    return v * SS


# ---------------------------------------------------------------- palette
CREAM_TOP = (255, 243, 214)
CREAM_BOT = (255, 214, 165)
ARCH = (255, 250, 232)
COUNTER = (196, 128, 74)
COUNTER_D = (164, 102, 54)
CRUST_HI = (240, 178, 96)
CRUST = (216, 138, 62)
CRUST_D = (172, 96, 38)
CRUST_XD = (138, 70, 28)
SCORE = (252, 230, 184)
FLOUR = (255, 252, 244)
METAL = (250, 248, 243)
METAL_D = (214, 218, 222)
TEAL = (44, 158, 160)
TEAL_D = (30, 120, 126)
CORAL = (240, 104, 88)
CORAL_D = (205, 76, 64)
INK = (52, 44, 48)
CHEEK = (250, 160, 140)
GOLD = (250, 196, 84)


def background():
    for y in range(W):
        t = y / W
        span(y, 0, W - 1, lerp(CREAM_TOP, CREAM_BOT, t))
    # soft radial glow behind the hero
    for i in range(12, 0, -1):
        r = s(140 + i * 44)
        ellipse(s(512), s(470), r, r, (255, 255, 246), 0.09)
    # kitchen arch backdrop
    arch = [(s(150), s(880)), (s(150), s(360))]
    arch += arc_pts(s(512), s(360), s(362), s(330), math.pi, 0)
    arch += [(s(874), s(880))]
    polygon(arch, ARCH, 0.75)
    # wooden counter
    for y in range(int(s(862)), W):
        t = (y - s(862)) / (W - s(862))
        span(y, 0, W - 1, lerp(COUNTER, COUNTER_D, t))
    span(int(s(862)), 0, W - 1, (226, 162, 102))
    for yy in (900, 948):
        for y in range(int(s(yy)), int(s(yy)) + 3):
            span(y, 0, W - 1, COUNTER_D, 0.35)


def sparkle(cx, cy, r, rgb=GOLD):
    pts = []
    for i in range(8):
        ang = i * math.pi / 4
        rad = r if i % 2 == 0 else r * 0.32
        pts.append((s(cx + rad * math.cos(ang)), s(cy + rad * math.sin(ang))))
    polygon(pts, rgb, 0.95)


def heart(cx, cy, r, rgb=CORAL):
    pts = []
    for i in range(40):
        t = i / 40 * 2 * math.pi
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((s(cx + x * r / 16), s(cy - y * r / 16)))
    polygon(pts, rgb, 0.95)


def loaf():
    """Enormous lopsided sourdough: proud dome left, droopy tail right."""
    ctrl = [(205, 330), (225, 215), (330, 128), (470, 105), (585, 140),
            (665, 215), (760, 250), (848, 330), (858, 430), (812, 512),
            (728, 528), (652, 472), (562, 502), (452, 500), (340, 486),
            (252, 440), (208, 392)]
    outline = [(s(x), s(y)) for x, y in smooth(ctrl, 12)]
    # drop shadow onto robot / air
    polygon([(x, y + s(26)) for x, y in outline], (180, 110, 60), 0.18)
    polygon(outline, CRUST)
    # vertical crust gradient, clipped by re-drawing bands inside outline
    ys = [p[1] for p in outline]
    top, bot = min(ys), max(ys)
    n = len(outline)
    for y in range(int(top), int(bot) + 1):
        xs = []
        for i in range(n):
            x1, y1 = outline[i]
            x2, y2 = outline[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        if len(xs) >= 2:
            t = (y - top) / (bot - top)
            col = lerp(CRUST_HI, CRUST, min(1, t * 1.6)) if t < 0.55 \
                else lerp(CRUST, CRUST_D, (t - 0.55) / 0.45)
            span(y, min(xs), max(xs), col)
    # toasted patches + droopy tail shading
    ellipse(s(782), s(442), s(72), s(58), CRUST_XD, 0.35)
    ellipse(s(300), s(430), s(120), s(42), CRUST_D, 0.30)
    ellipse(s(420), s(190), s(190), s(80), (255, 214, 140), 0.45)
    # flour dusting on top
    for cx, cy, rx, ry in [(360, 165, 95, 34), (520, 150, 80, 28),
                           (255, 250, 55, 40), (640, 215, 60, 30)]:
        ellipse(s(cx), s(cy), s(rx), s(ry), FLOUR, 0.26)
    # sourdough scoring: three pale slashes down the dome
    for i, (cx, cy) in enumerate([(330, 240), (445, 215), (555, 240)]):
        pts = [(s(cx - 54 + k * 14), s(cy + 30 - k * 9 + 4 * math.sin(k * 1.4)))
               for k in range(9)]
        curve(pts, s(11), CRUST_D, 0.55)
        curve([(x, y - s(5)) for x, y in pts], s(9), SCORE, 0.97)
    # one sad little slash on the droopy tail
    pts = [(s(738 + k * 13), s(372 + k * 10)) for k in range(7)]
    curve(pts, s(11), CRUST_D, 0.5)
    curve([(x, y - s(5)) for x, y in pts], s(9), SCORE, 0.95)
    # crust speckles
    for cx, cy in [(280, 340), (380, 360), (500, 340), (610, 370),
                   (700, 320), (450, 420), (330, 300), (580, 300)]:
        ellipse(s(cx), s(cy), s(7), s(4), CRUST_XD, 0.22)


def robot():
    cx = 512
    # ground shadow + flour puddle
    ellipse(s(cx), s(872), s(215), s(30), (140, 84, 44), 0.35)
    ellipse(s(cx - 150), s(868), s(95), s(17), FLOUR, 0.85)
    ellipse(s(cx + 165), s(874), s(80), s(15), FLOUR, 0.8)
    ellipse(s(cx + 20), s(884), s(120), s(14), FLOUR, 0.7)

    # legs: one planted, one tiptoe wobble
    capsule(s(cx - 52), s(800), s(cx - 58), s(852), s(17), TEAL_D)
    capsule(s(cx + 52), s(800), s(cx + 88), s(838), s(17), TEAL_D)
    ellipse(s(cx - 62), s(858), s(38), s(15), CORAL_D)          # shoe
    ellipse(s(cx + 96), s(846), s(34), s(14), CORAL_D)          # tiptoe shoe

    # arms raised high, holding the loaf from underneath
    capsule(s(cx - 88), s(712), s(cx - 168), s(585), s(21), TEAL)
    capsule(s(cx - 168), s(585), s(cx - 188), s(478), s(19), TEAL)
    capsule(s(cx + 88), s(712), s(cx + 172), s(592), s(21), TEAL)
    capsule(s(cx + 172), s(592), s(cx + 196), s(512), s(19), TEAL)
    # big coral oven mitts gripping the crust
    for mx, my in [(cx - 192, 462), (cx + 200, 500)]:
        ellipse(s(mx), s(my), s(46), s(52), CORAL)
        ellipse(s(mx), s(my - 34), s(30), s(26), CORAL)
        ellipse(s(mx - 14), s(my - 18), s(16), s(22), (255, 170, 150), 0.7)
        ellipse(s(mx + 8), s(my + 22), s(30), s(14), FLOUR, 0.55)

    # body: rounded teal belly with a cream apron
    body = smooth([(cx - 105, 700), (cx - 112, 790), (cx - 70, 832),
                   (cx + 70, 832), (cx + 112, 790), (cx + 105, 700),
                   (cx + 60, 668), (cx - 60, 668)], 10)
    polygon([(s(x), s(y)) for x, y in body], TEAL)
    apron = smooth([(cx - 72, 706), (cx - 78, 788), (cx - 44, 820),
                    (cx + 44, 820), (cx + 78, 788), (cx + 72, 706),
                    (cx + 40, 688), (cx - 40, 688)], 10)
    polygon([(s(x), s(y)) for x, y in apron], (255, 246, 226))
    heart(cx - 34, 748, 20)
    ellipse(s(cx + 38), s(748), s(21), s(21), GOLD)            # chest gauge
    ellipse(s(cx + 38), s(748), s(15), s(15), (255, 252, 240))
    capsule(s(cx + 38), s(748), s(cx + 47), s(738), s(3), CORAL_D)
    ellipse(s(cx - 58), s(800), s(26), s(13), FLOUR, 0.8)       # flour on apron
    ellipse(s(cx + 64), s(722), s(20), s(11), FLOUR, 0.75)

    # head: big friendly rounded screen-face
    ellipse(s(cx), s(585), s(138), s(118), METAL_D)             # rim shadow
    ellipse(s(cx), s(578), s(138), s(118), METAL)
    ellipse(s(cx - 140), s(585), s(20), s(34), TEAL)            # ear caps
    ellipse(s(cx + 140), s(585), s(20), s(34), TEAL)
    ellipse(s(cx - 140), s(585), s(9), s(18), GOLD)
    ellipse(s(cx + 140), s(585), s(9), s(18), GOLD)
    for rx, ry in [(cx - 118, 512), (cx + 118, 512), (cx - 128, 640), (cx + 128, 640)]:
        ellipse(s(rx), s(ry), s(6), s(6), TEAL_D)              # head rivets
    # face screen
    ellipse(s(cx), s(588), s(112), s(94), (255, 238, 214))
    # eyes looking up at the loaf, full of pride
    for ex in (cx - 48, cx + 48):
        ellipse(s(ex), s(566), s(21), s(27), INK)
        ellipse(s(ex - 6), s(554), s(8), s(11), (255, 255, 255))
        ellipse(s(ex + 7), s(576), s(4), s(5), (255, 255, 255), 0.9)
    # raised happy brows
    curve(arc_pts(s(cx - 48), s(548), s(26), s(16), math.pi * 1.15, math.pi * 1.85), s(6), INK)
    curve(arc_pts(s(cx + 48), s(548), s(26), s(16), math.pi * 1.15, math.pi * 1.85), s(6), INK)
    # open proud grin
    grin = arc_pts(s(cx), s(606), s(42), s(36), 0.12 * math.pi, 0.88 * math.pi)
    polygon(grin + [(s(cx - 40), s(612)), (s(cx + 40), s(612))], (146, 64, 58))
    ellipse(s(cx), s(636), s(22), s(11), (244, 130, 120))       # tongue
    # rosy cheeks + flour smudges
    ellipse(s(cx - 84), s(618), s(24), s(15), CHEEK, 0.85)
    ellipse(s(cx + 84), s(618), s(24), s(15), CHEEK, 0.85)
    ellipse(s(cx - 92), s(560), s(26), s(16), FLOUR, 0.85)
    ellipse(s(cx + 96), s(648), s(22), s(13), FLOUR, 0.85)
    ellipse(s(cx - 30), s(492), s(40), s(15), FLOUR, 0.8)

def flour_puffs():
    for cx, cy, r in [(238, 520, 26), (792, 540, 30), (300, 640, 18),
                      (724, 668, 20), (180, 700, 15), (850, 720, 16)]:
        for dx, dy, rr in [(0, 0, r), (-r, 6, r * 0.65), (r, 6, r * 0.65)]:
            ellipse(s(cx + dx), s(cy + dy), s(rr), s(rr * 0.8), FLOUR, 0.75)


def draw():
    background()
    flour_puffs()
    robot()          # arms/mitts first, loaf rests on top of the mitts
    loaf()
    # mitts re-grip over the crust edge so the hold reads clearly
    for mx, my in [(320, 462), (712, 500)]:
        ellipse(s(mx), s(my), s(40), s(30), CORAL, 0.98)
        ellipse(s(mx - 12), s(my - 10), s(15), s(12), (255, 170, 150), 0.7)
    # chef hat squashed flat under the loaf's weight, peeking out left
    hat = smooth([(408, 508), (392, 462), (428, 436), (468, 452),
                  (508, 434), (544, 464), (534, 508), (472, 522)], 8)
    polygon([(s(x), s(y)) for x, y in hat], (255, 255, 252))
    ellipse(s(448), s(472), s(30), s(20), (240, 238, 232), 0.9)
    polygon([(s(404), s(498)), (s(538), s(498)),
             (s(534), s(524)), (s(408), s(524))], (246, 242, 234))
    ellipse(s(500), s(462), s(22), s(13), FLOUR, 0.9)
    sparkle(150, 210, 30)
    sparkle(888, 180, 36)
    sparkle(922, 470, 22)
    sparkle(104, 470, 20)
    heart(862, 300, 20)
    heart(148, 340, 16)


def downsample():
    mask = int.from_bytes(b"\xfe" * (OUT * 3), "big")

    def avg(a, b):
        return ((a ^ b) & mask) // 2 + (a & b)

    out = bytearray(OUT * OUT * 3)
    stride = W * 3
    for y in range(OUT):
        r0 = bytes(buf[2 * y * stride:(2 * y + 1) * stride])
        r1 = bytes(buf[(2 * y + 1) * stride:(2 * y + 2) * stride])
        # split each 2048-px row into even/odd pixels (3 bytes each)
        e0 = b"".join(r0[i:i + 3] for i in range(0, stride, 6))
        o0 = b"".join(r0[i + 3:i + 6] for i in range(0, stride, 6))
        e1 = b"".join(r1[i:i + 3] for i in range(0, stride, 6))
        o1 = b"".join(r1[i + 3:i + 6] for i in range(0, stride, 6))
        top = avg(int.from_bytes(e0, "big"), int.from_bytes(o0, "big"))
        bot = avg(int.from_bytes(e1, "big"), int.from_bytes(o1, "big"))
        out[y * OUT * 3:(y + 1) * OUT * 3] = avg(top, bot).to_bytes(OUT * 3, "big")
    return out


def write_png(path, px):
    raw = bytearray()
    stride = OUT * 3
    for y in range(OUT):
        raw.append(0)
        raw += px[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", OUT, OUT, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def main():
    draw()
    px = downsample()
    try:
        os.makedirs("/output", exist_ok=True)
        write_png("/output/entry.png", px)
    except OSError:
        write_png(os.path.join(os.getcwd(), "entry.png"), px)


if __name__ == "__main__":
    main()
