"""Organic background art for the NullShift board deck: flowing lines that meet a glowing arch gate."""
import math, random
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 2667, 1500  # 200 px per inch on a 13.33 x 7.5 in slide
random.seed(11)


def gradient(top, bottom):
    t = np.linspace(0, 1, H)[:, None, None]
    a = np.array(top, float)[None, None, :]
    b = np.array(bottom, float)[None, None, :]
    return Image.fromarray((a + (b - a) * t).repeat(W, axis=1).astype("uint8"), "RGB").convert("RGBA")


def glow(img, cx, cy, r, color, alpha):
    yy, xx = np.mgrid[0:H, 0:W]
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / r
    a = np.clip(1 - d, 0, 1) ** 2 * alpha
    layer = np.zeros((H, W, 4), "uint8")
    layer[..., 0], layer[..., 1], layer[..., 2] = color
    layer[..., 3] = (a * 255).astype("uint8")
    return Image.alpha_composite(img, Image.fromarray(layer, "RGBA"))


def spline(pts, n=240):
    P = [pts[0]] + pts + [pts[-1]]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(n // (len(pts) - 1)):
            t = k / (n // (len(pts) - 1))
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * ((2 * p1[j]) + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2 + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
    out.append(pts[-1])
    return out


def stroke(img, pts, color, alpha, width, fade_end=False, blur=0, ramp=False):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    n = len(pts)
    for i in range(n - 1):
        a = alpha * (min(1.0, max(0.2, (pts[i][0] - 250) / 1500)) if ramp else 1)
        if fade_end:
            a = alpha * (1 - (i / n) ** 2.2)
        d.line([pts[i], pts[i + 1]], fill=color + (int(a),), width=width)
    if blur:
        layer = layer.filter(ImageFilter.GaussianBlur(blur))
    return Image.alpha_composite(img, layer)


def arch(img, cx, base, half, height, color):
    pts = [(cx - half, base)]
    pts += [(cx - half, base - height + half)]
    for k in range(0, 61):
        ang = math.pi - k / 60 * math.pi
        pts.append((cx + half * math.cos(ang), base - height + half - half * math.sin(ang)))
    pts += [(cx + half, base)]
    img = stroke(img, pts, color, 70, 90, blur=40)
    img = stroke(img, pts, color, 120, 40, blur=12)
    return stroke(img, pts, color, 255, 20)


def dark_flow(path, gate=True):
    img = gradient((15, 46, 48), (8, 28, 30))
    gx, base = 2130, 1130
    img = glow(img, gx, 640, 900, (232, 163, 61), 0.30)
    img = glow(img, 300, 1300, 1000, (62, 142, 126), 0.20)
    for i in range(34):
        y0 = 120 + i * 38 + random.uniform(-14, 14)
        mid = (0.5 * 1500 - y0) * 0.55
        pts = [(-40, y0), (520, y0 + random.uniform(-90, 90)), (1180, y0 + mid + random.uniform(-60, 60)),
               (1850, 700 + (y0 - 750) * 0.10 + random.uniform(-14, 14)), (gx, 700 + (y0 - 750) * 0.05)]
        held = abs(y0 - 750) > 330
        if held:
            pts = pts[:4]
        else:
            pts += [(gx + 330, 700 + (y0 - 750) * 0.5 + random.uniform(-30, 30)), (W + 40, 650 + (y0 - 750) * 0.9)]
        col = (232, 163, 61) if held and abs(y0 - 750) < 420 else ((143, 193, 181) if i % 3 else (62, 142, 126))
        img = stroke(img, spline(pts), col, 150 if col[0] > 200 else 95, 3 + (i % 3), fade_end=held, ramp=True)
    if gate:
        img = arch(img, gx, base, 170, 700, (232, 163, 61))
    img.convert("RGB").save(path)


def dark_calm(path):
    img = gradient((17, 52, 54), (9, 30, 32))
    img = glow(img, 2400, 100, 1100, (62, 142, 126), 0.28)
    img = glow(img, 200, 1450, 900, (232, 163, 61), 0.14)
    for i in range(18):
        y0 = 1500 + i * 28
        pts = [(-40, y0), (700, y0 - 520 + random.uniform(-70, 70)), (1500, y0 - 900 + random.uniform(-90, 90)), (W + 40, y0 - 1350)]
        img = stroke(img, spline(pts), (143, 193, 181), 55, 3)
    img.convert("RGB").save(path)


def light(path):
    img = Image.new("RGBA", (W, H), (243, 248, 246, 255))
    img = glow(img, 2650, -60, 1000, (62, 142, 126), 0.22)
    img = glow(img, -40, 1560, 1100, (143, 193, 181), 0.38)
    img = glow(img, 2500, 1540, 700, (232, 163, 61), 0.10)
    for i in range(9):
        y0 = 1180 + i * 34
        pts = [(-40, y0 + 120), (600, y0 - 40 + random.uniform(-30, 30)), (1500, y0 + 90 + random.uniform(-40, 40)), (W + 40, y0 - 120)]
        img = stroke(img, spline(pts), (62, 142, 126), 46, 3)
    img.convert("RGB").save(path)


dark_flow("art/dark-flow.png")
dark_calm("art/dark-calm.png")
light("art/light.png")
print("art ok")
