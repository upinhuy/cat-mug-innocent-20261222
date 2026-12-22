#!/usr/bin/env python3
"""The Cat Clearly Did Not Knock Over That Mug.

Draws one square picture (1024x1024 PNG) of a house cat sitting calmly
beside a freshly knocked-over coffee mug, acting completely innocent.

Pure Python standard library only: no network, no third-party packages,
no external assets. The picture is painted shape by shape onto a pixel
buffer and written out as a PNG with zlib.
"""

import math
import os
import struct
import zlib

W = 1024
H = 1024
OUT = "/output/entry.png"


# ---------------------------------------------------------------- colours
CREAM_TOP = (250, 238, 205)
CREAM_BOT = (243, 219, 168)
WALL_GLOW = (255, 226, 150)
WOOD_TOP = (186, 128, 70)
WOOD_BOT = (138, 90, 46)
WOOD_LINE = (110, 68, 32)
SHADOW = (60, 35, 15)

ORANGE = (232, 150, 60)
ORANGE_DARK = (201, 111, 30)
ORANGE_LIGHT = (246, 193, 119)
ORANGE_PALE = (250, 214, 150)
PINK_INNER = (240, 150, 140)
PINK_NOSE = (224, 110, 110)
WHITE = (255, 255, 255)
INK = (43, 28, 16)
COFFEE = (74, 44, 20)
COFFEE_LIGHT = (107, 68, 35)
MUG = (250, 246, 235)
MUG_TEAL = (46, 139, 140)
MUG_LINE = (120, 100, 80)


def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else hi if v > hi else v


def lerp(a, b, t):
    return a + (b - a) * t


def lerp_color(c1, c2, t):
    return (lerp(c1[0], c2[0], t), lerp(c1[1], c2[1], t), lerp(c1[2], c2[2], t))


class Canvas:
    def __init__(self, w=W, h=H):
        self.w = w
        self.h = h
        self.px = bytearray(w * h * 3)

    def blend(self, x, y, color, alpha):
        if alpha <= 0.0 or x < 0 or y < 0 or x >= self.w or y >= self.h:
            return
        i = (y * self.w + x) * 3
        if alpha >= 1.0:
            self.px[i] = int(color[0])
            self.px[i + 1] = int(color[1])
            self.px[i + 2] = int(color[2])
            return
        a = alpha
        self.px[i] = int(self.px[i] * (1 - a) + color[0] * a)
        self.px[i + 1] = int(self.px[i + 1] * (1 - a) + color[1] * a)
        self.px[i + 2] = int(self.px[i + 2] * (1 - a) + color[2] * a)

    def vgrad(self, y0, y1, c_top, c_bot):
        for y in range(max(0, y0), min(self.h, y1)):
            t = (y - y0) / max(1, y1 - y0)
            c = lerp_color(c_top, c_bot, t)
            base = y * self.w * 3
            for x in range(self.w):
                i = base + x * 3
                self.px[i] = int(c[0])
                self.px[i + 1] = int(c[1])
                self.px[i + 2] = int(c[2])

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0, aa=1.4):
        """Filled ellipse with analytic anti-aliased edge."""
        x0 = max(0, int(cx - rx - 2))
        x1 = min(self.w - 1, int(cx + rx + 2))
        y0 = max(0, int(cy - ry - 2))
        y1 = min(self.h - 1, int(cy + ry + 2))
        for y in range(y0, y1 + 1):
            dy = (y + 0.5 - cy) / ry
            for x in range(x0, x1 + 1):
                dx = (x + 0.5 - cx) / rx
                d = math.sqrt(dx * dx + dy * dy)
                cov = clamp(0.5 + (1.0 - d) * min(rx, ry) / aa)
                if cov > 0:
                    self.blend(x, y, color, alpha * cov)

    def circle(self, cx, cy, r, color, alpha=1.0, aa=1.4):
        self.ellipse(cx, cy, r, r, color, alpha, aa)

    def ring(self, cx, cy, r, width, color, alpha=1.0, aa=1.4):
        x0 = max(0, int(cx - r - width - 2))
        x1 = min(self.w - 1, int(cx + r + width + 2))
        y0 = max(0, int(cy - r - width - 2))
        y1 = min(self.h - 1, int(cy + r + width + 2))
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                d = math.hypot(x + 0.5 - cx, y + 0.5 - cy)
                dist = abs(d - r)
                cov = clamp(0.5 + (width / 2 - dist) / aa)
                if cov > 0:
                    self.blend(x, y, color, alpha * cov)

    def _point_in_poly(self, x, y, pts):
        inside = False
        n = len(pts)
        j = n - 1
        for i in range(n):
            xi, yi = pts[i]
            xj, yj = pts[j]
            if (yi > y) != (yj > y):
                xint = (xj - xi) * (y - yi) / (yj - yi) + xi
                if x < xint:
                    inside = not inside
            j = i
        return inside

    def polygon(self, pts, color, alpha=1.0):
        """Filled polygon, 2x2 supersampled for smooth edges."""
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        x0 = max(0, int(min(xs)) - 1)
        x1 = min(self.w - 1, int(max(xs)) + 1)
        y0 = max(0, int(min(ys)) - 1)
        y1 = min(self.h - 1, int(max(ys)) + 1)
        offs = ((0.25, 0.25), (0.75, 0.25), (0.25, 0.75), (0.75, 0.75))
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                hits = 0
                for ox, oy in offs:
                    if self._point_in_poly(x + ox, y + oy, pts):
                        hits += 1
                if hits:
                    self.blend(x, y, color, alpha * hits / 4.0)

    def thick_line(self, x0, y0, x1, y1, width, color, alpha=1.0, aa=1.4):
        """Line segment with round caps, anti-aliased."""
        dx, dy = x1 - x0, y1 - y0
        seg = math.hypot(dx, dy) or 1.0
        ux, uy = dx / seg, dy / seg
        r = width / 2.0
        bx0 = max(0, int(min(x0, x1) - r - 2))
        bx1 = min(self.w - 1, int(max(x0, x1) + r + 2))
        by0 = max(0, int(min(y0, y1) - r - 2))
        by1 = min(self.h - 1, int(max(y0, y1) + r + 2))
        for y in range(by0, by1 + 1):
            for x in range(bx0, bx1 + 1):
                px, py = x + 0.5 - x0, y + 0.5 - y0
                t = clamp(px * ux + py * uy, 0.0, seg)
                qx, qy = x0 + ux * t, y0 + uy * t
                d = math.hypot(x + 0.5 - qx, y + 0.5 - qy)
                cov = clamp(0.5 + (r - d) / aa)
                if cov > 0:
                    self.blend(x, y, color, alpha * cov)

    def round_rect(self, x0, y0, x1, y1, rad, color, alpha=1.0, aa=1.4):
        bx0 = max(0, int(x0) - 2)
        bx1 = min(self.w - 1, int(x1) + 2)
        by0 = max(0, int(y0) - 2)
        by1 = min(self.h - 1, int(y1) + 2)
        cx0, cx1 = x0 + rad, x1 - rad
        cy0, cy1 = y0 + rad, y1 - rad
        for y in range(by0, by1 + 1):
            for x in range(bx0, bx1 + 1):
                px, py = x + 0.5, y + 0.5
                qx = clamp(px, cx0, cx1)
                qy = clamp(py, cy0, cy1)
                d = math.hypot(px - qx, py - qy)
                inside = (x0 <= px <= x1 and y0 <= py <= y1)
                cov = clamp(0.5 + (rad - d) / aa) if not inside else 1.0
                if inside and d <= rad:
                    cov = 1.0
                elif not inside:
                    cov = 0.0
                if cov > 0:
                    self.blend(x, y, color, alpha * cov)

    def png_bytes(self):
        raw = bytearray()
        stride = self.w * 3
        for y in range(self.h):
            raw.append(0)
            raw += self.px[y * stride:(y + 1) * stride]
        comp = zlib.compress(bytes(raw), 6)

        def chunk(tag, data):
            c = struct.pack(">I", len(data)) + tag + data
            c += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
            return c

        ihdr = struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", comp) + chunk(b"IEND", b""))


def draw_background(cv):
    # Warm kitchen wall with a soft sunlit glow, upper right corner.
    cv.vgrad(0, 660, CREAM_TOP, CREAM_BOT)
    cv.ellipse(990, 30, 330, 230, WALL_GLOW, alpha=0.35)
    # Baseboard.
    cv.thick_line(0, 648, W, 648, 10, (226, 196, 138), alpha=1.0)
    cv.thick_line(0, 654, W, 654, 3, (203, 170, 112), alpha=1.0)
    # Wooden table.
    cv.vgrad(660, H, WOOD_TOP, WOOD_BOT)
    for y in (760, 880, 985):
        cv.thick_line(0, y, W, y, 3, WOOD_LINE, alpha=0.35)
    # A few soft grain strokes.
    for (x0, y0, x1, y1) in ((80, 700, 420, 712), (620, 720, 980, 706),
                             (120, 920, 380, 930), (700, 950, 960, 940)):
        cv.thick_line(x0, y0, x1, y1, 3, WOOD_LINE, alpha=0.18)


def draw_shadow(cv):
    cv.ellipse(430, 905, 270, 52, SHADOW, alpha=0.28)
    cv.ellipse(730, 915, 250, 48, SHADOW, alpha=0.22)


def draw_tail(cv):
    # Tail curled around the paws in front, tip flicked up at the end.
    pts = [(250, 895), (290, 930), (380, 945), (500, 945),
           (580, 930), (615, 895), (620, 858)]
    for i in range(len(pts) - 1):
        cv.thick_line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                      42, ORANGE, alpha=1.0)
    for (x, y, r) in ((250, 895, 21), (620, 858, 20)):
        cv.circle(x, y, r, ORANGE)
    # Dark tip.
    cv.circle(620, 856, 18, ORANGE_DARK)
    # Tail stripes.
    for (x, y) in ((330, 938), (470, 944)):
        cv.circle(x, y, 21, ORANGE_DARK, alpha=0.5)


def draw_body(cv):
    # Sitting haunches and chest.
    cv.ellipse(430, 720, 195, 215, ORANGE)
    cv.ellipse(430, 740, 140, 175, ORANGE_LIGHT, alpha=0.85)
    # Haunch bumps.
    cv.ellipse(290, 830, 95, 85, ORANGE)
    cv.ellipse(570, 830, 95, 85, ORANGE)
    # Front legs, neat and together.
    cv.round_rect(368, 720, 418, 890, 24, ORANGE)
    cv.round_rect(442, 720, 492, 890, 24, ORANGE)
    cv.round_rect(368, 720, 418, 890, 24, ORANGE_LIGHT, alpha=0.25)
    # Paws.
    cv.ellipse(393, 885, 34, 22, ORANGE_PALE)
    cv.ellipse(467, 885, 34, 22, ORANGE_PALE)
    # Body stripes.
    for (x0, y0, x1, y1) in ((255, 700, 300, 730), (250, 760, 295, 785),
                             (605, 700, 560, 730), (610, 760, 565, 785)):
        cv.thick_line(x0, y0, x1, y1, 12, ORANGE_DARK, alpha=0.6)


def draw_head(cv):
    # Ears.
    cv.polygon([(300, 330), (330, 215), (415, 295)], ORANGE)
    cv.polygon([(560, 330), (530, 215), (445, 295)], ORANGE)
    cv.polygon([(322, 308), (338, 245), (388, 290)], PINK_INNER)
    cv.polygon([(538, 308), (522, 245), (472, 290)], PINK_INNER)
    # Head.
    cv.circle(430, 430, 168, ORANGE)
    # Cheeks and muzzle.
    cv.ellipse(375, 500, 62, 48, ORANGE_PALE, alpha=0.9)
    cv.ellipse(485, 500, 62, 48, ORANGE_PALE, alpha=0.9)
    cv.ellipse(430, 515, 70, 45, ORANGE_PALE, alpha=0.9)
    # Forehead stripes: the classic tabby "M".
    for (x0, y0, x1, y1) in ((390, 285, 375, 335), (430, 275, 430, 330),
                             (470, 285, 485, 335)):
        cv.thick_line(x0, y0, x1, y1, 13, ORANGE_DARK, alpha=0.7)
    # Raised eyebrows: the innocent look.
    cv.thick_line(330, 355, 395, 340, 10, ORANGE_DARK, alpha=0.75)
    cv.thick_line(530, 355, 465, 340, 10, ORANGE_DARK, alpha=0.75)
    # Big wide eyes, staring straight at the viewer.
    for cx in (363, 497):
        cv.circle(cx, 418, 44, WHITE)
        cv.circle(cx, 420, 19, INK)
        cv.circle(cx - 2, 414, 9, (20, 12, 8))
        cv.circle(cx - 8, 404, 8, WHITE)
        cv.circle(cx + 8, 432, 4, WHITE, alpha=0.9)
    # Nose and tiny "o" mouth: caught in the act, saying nothing.
    cv.polygon([(414, 478), (446, 478), (430, 498)], PINK_NOSE)
    cv.ellipse(430, 522, 13, 16, INK)
    cv.ellipse(430, 520, 7, 9, (120, 60, 60))
    # Whiskers.
    for (x0, y0, x1, y1) in ((330, 495, 225, 465), (332, 512, 232, 505),
                             (335, 528, 245, 545), (530, 495, 635, 465),
                             (528, 512, 628, 505), (525, 528, 615, 545)):
        cv.thick_line(x0, y0, x1, y1, 3, (255, 250, 235), alpha=0.75)


def draw_mug_and_spill(cv):
    # The spill: a glossy puddle spreading from the fallen mug.
    cv.ellipse(770, 905, 215, 58, COFFEE)
    cv.ellipse(770, 898, 190, 46, COFFEE_LIGHT, alpha=0.55)
    cv.ellipse(700, 895, 110, 26, (140, 95, 55), alpha=0.7)
    cv.ellipse(820, 912, 90, 20, (140, 95, 55), alpha=0.5)
    # Drips leading from the mug mouth to the puddle.
    for (x, y, r) in ((655, 845, 12), (680, 872, 9), (640, 880, 7),
                      (700, 860, 6)):
        cv.circle(x, y, r, COFFEE)
    # One guilty paw print in the puddle.
    cv.ellipse(700, 905, 20, 14, (40, 22, 10), alpha=0.8)
    for (x, y) in ((682, 888), (694, 882), (707, 882), (718, 888)):
        cv.circle(x, y, 6, (40, 22, 10), alpha=0.8)
    # The mug, on its side: rim on the left, base and handle on the right.
    cv.ellipse(718, 800, 92, 66, MUG)
    # Teal stripe around the mug's middle.
    cv.ellipse(755, 800, 26, 63, MUG_TEAL)
    # Soft shading on the mug's lower edge.
    cv.ellipse(718, 838, 80, 22, (210, 195, 170), alpha=0.5)
    # Rim: dark coffee visible inside the tipped mouth.
    cv.ellipse(640, 800, 20, 62, (210, 195, 170))
    cv.ellipse(640, 800, 14, 52, COFFEE)
    cv.ellipse(636, 792, 8, 20, COFFEE_LIGHT, alpha=0.8)
    # Handle, sticking up on the right.
    cv.ring(806, 800, 42, 20, MUG)
    cv.ring(806, 800, 42, 20, MUG_LINE, alpha=0.25)
    # Soft highlight along the mug's top edge.
    cv.ellipse(700, 748, 70, 14, WHITE, alpha=0.35)


def main():
    cv = Canvas()
    draw_background(cv)
    draw_shadow(cv)
    draw_body(cv)
    draw_tail(cv)
    draw_head(cv)
    draw_mug_and_spill(cv)
    os.makedirs("/output", exist_ok=True)
    data = cv.png_bytes()
    with open(OUT, "wb") as f:
        f.write(data)
    print(f"wrote {OUT}: {len(data)} bytes, {W}x{H}")


if __name__ == "__main__":
    main()
