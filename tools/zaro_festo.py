#!/usr/bin/env python3
"""A záróanimáció festett képei rétegenként (800×450 képpont, a játékban kétszeresre nagyítva).

Kitalált illusztráció: ugyanaz a tengerpart 2026-tól 2100-ig, kétféle jövőben.
Minden kép kódból készül (nincs átvett grafika). A mértékegység a „logikai” 400×225-ös
vászon, ezt S-szeres felbontásban festjük meg. Futtatás:
    python3 tools/zaro_festo.py <rétegek mappája> <próbaképek mappája> [jelenet ...]
Rétegek jelenetenként: eg, felho, tav, tenger, taj, ar, elol, lomb (ami üres, kimarad).
"""
import sys
import os
import math
import functools
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

S = 2
LW, LH = 400, 225
W, H = LW * S, LH * S
YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)
XX = (XX + 0.5) / S
YY = (YY + 0.5) / S
PX = np.arange(W)[None, :] + np.zeros((H, 1), dtype=np.int64)
PY = np.arange(H)[:, None] + np.zeros((1, W), dtype=np.int64)


def rgb(h):
    h = h.lstrip('#')
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], dtype=np.float32) / 255.0


@functools.lru_cache(maxsize=256)
def fbm(scale, octaves=4, seed=0, sy=1.0, sx=1.0, shape=(H, W), tile=False):
    """Lágy zaj 0..1 között. scale: a legnagyobb foltok mérete logikai egységben."""
    rng = np.random.default_rng(seed)
    out = np.zeros(shape, dtype=np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        ny = max(2, int(shape[0] / (scale * S * sy) * 2 ** o) + 2)
        nx = max(2, int(shape[1] / (scale * S * sx) * 2 ** o) + 2)
        g = rng.random((ny, nx)).astype(np.float32)
        if tile:        # vízszintesen körbeérő zaj (az úszó felhőkhöz)
            gp = g[:, :nx - 1]
            g2 = np.concatenate([gp[:, -2:], gp, gp[:, :3]], axis=1)
            out_w = int(round((nx + 3) * shape[1] / (nx - 1))) + 1
            zz = ndimage.zoom(g2, (shape[0] / (ny - 1), (out_w + 0.01) / (nx + 4)), order=3)
            off = int(round(2 * shape[1] / (nx - 1)))
            z = zz[:shape[0], off:off + shape[1]]
        else:
            z = ndimage.zoom(g, (shape[0] / (ny - 1), shape[1] / (nx - 1)), order=3)[:shape[0], :shape[1]]
        if z.shape != tuple(shape):
            z = np.pad(z, ((0, shape[0] - z.shape[0]), (0, shape[1] - z.shape[1])), mode='edge')
        out += z * amp
        tot += amp
        amp *= 0.5
    out /= tot
    out = np.clip((out - out.min()) / (out.max() - out.min() + 1e-6), 0, 1)
    out.setflags(write=False)
    return out


def ramp(stops, t):
    t = np.clip(t, 0, 1)
    out = np.zeros(t.shape + (3,), dtype=np.float32)
    for (p0, c0), (p1, c1) in zip(stops[:-1], stops[1:]):
        m = (t >= p0) & (t <= p1)
        k = ((t - p0) / max(1e-6, p1 - p0))[..., None]
        k = k * k * (3 - 2 * k)
        seg = rgb(c0) * (1 - k) + rgb(c1) * k
        out[m] = seg[m]
    return out


def over(dst, col, alpha):
    a = np.clip(alpha, 0, 1)[..., None]
    return dst * (1 - a) + col * a


def mask_of(draw_fn, soft=0.0):
    """Élsimított maszk: a rajzoló logikai egységben dolgozik, s a szorzó."""
    k = S * 3
    im = Image.new('L', (LW * k, LH * k), 0)
    draw_fn(ImageDraw.Draw(im), k)
    im = im.resize((W, H), Image.LANCZOS)
    if soft > 0:
        im = im.filter(ImageFilter.GaussianBlur(soft * S))
    return np.asarray(im, dtype=np.float32) / 255.0


def box(x0, y0, x1, y1):
    return ((XX >= x0) & (XX < x1) & (YY >= y0) & (YY < y1)).astype(np.float32)


def ground_y(x):
    """A part vonala: balra domb, középen a ház telke, jobbra homokos part lejt a tengerbe."""
    x = np.asarray(x, dtype=np.float32)
    plat = 143 + 3 * np.sin(x / 37.0) + (x - 80) * 0.035
    k = np.clip(x / 95.0, 0, 1)
    hill = 92 + (plat - 92) * (k * k * (3 - 2 * k)) - 5 * np.exp(-((x - 30) / 30.0) ** 2)
    slope = plat + np.clip((x - 262) / 62.0, 0, 2) ** 1.25 * 32
    return np.where(x < 95, hill, np.where(x < 262, plat, slope))


GXP = ndimage.gaussian_filter1d(ground_y(XX[0]), 3 * S)     # képpontonként
GY = GXP[None, :]


def gx(x):
    return float(GXP[int(np.clip(x * S, 0, W - 1))])


# --- ég, felhők -------------------------------------------------------------------
def sky(p):
    img = ramp(p['sky'], YY / p['horizon'])
    sx, sy = p['sun']
    d = np.hypot(XX - sx, (YY - sy) * 1.15)
    img = img + rgb(p['sun_glow']) * (np.exp(-d / p.get('glow', 55.0)) * p.get('glow_amt', 0.55))[..., None]
    # halvány fénysugarak a napból
    if p.get('rays', 0) > 0:
        ang = np.arctan2(YY - sy, XX - sx)
        rays = (0.5 + 0.5 * np.sin(ang * 19 + 1.3)) * (0.5 + 0.5 * np.sin(ang * 7 - 0.4))
        img = img + rgb(p['sun_glow']) * (rays * np.exp(-d / 120.0) * p['rays'])[..., None]
    if p['sun_r'] > 0:
        disc = np.clip((p['sun_r'] + 0.3 - d) * S, 0, 1)
        img = over(img, rgb(p['sun_col']), disc)
    return np.clip(img, 0, 1)


def clouds(img, p):
    sx, sy = p['sun']
    d = np.hypot(XX - sx, (YY - sy) * 1.15)
    hole = 1 - np.exp(-(d / (p['sun_r'] * 1.9 + 1)) ** 2) * 0.85 if p['sun_r'] > 0 else 1.0
    dxw = np.minimum(np.abs(XX - sx), LW - np.abs(XX - sx))
    near = np.exp(-np.hypot(dxw, (YY - sy) * 1.15) / 140.0)
    out = img
    for li, (scale, cy, ch, cut, a) in enumerate(p['cloud_layers']):
        dens = fbm(scale, 6, p.get('seed', 3) + li * 17, 0.42, 1.6, tile=True)
        fine = fbm(scale / 6.0, 3, p.get('seed', 3) + li * 17 + 5, 0.6, 1.2, tile=True)
        band = np.exp(-((YY - cy) / ch) ** 2)
        c = np.clip((dens * 0.72 + fine * 0.10 + band * 0.55 - cut) * 3.4, 0, 1) * (YY < p['horizon'] - 4) * hole
        hgt = ndimage.gaussian_filter(dens + fine * 0.25, 1.2 * S, mode='wrap')
        grad = ndimage.sobel(hgt, axis=0) / S
        gradx = ndimage.sobel(hgt, axis=1) / S
        lit = np.clip(0.5 + grad * (16.0 if p['under_lit'] else -16.0) , 0, 1)
        ccol = ramp([(0, p['cloud_dark']), (0.5, p['cloud_mid']), (1, p['cloud_light'])], np.clip(lit * 0.72 + near * 0.5 * p.get('near_amt', 1.0), 0, 1))
        ccol = ccol * (1 - p.get('top_dark', 0.0) * np.clip(1 - YY / p['horizon'], 0, 1))[..., None]
        out = over(out, ccol, c * a)
    wisps = fbm(120, 4, p.get('seed', 3) + 9, 0.16, 2.5, tile=True)
    wm = np.clip((wisps - 0.62) * 2.2, 0, 1) * (YY < p['horizon'] - 12) * p.get('wisp', 0.2) * hole
    return over(out, rgb(p['cloud_light']), wm)


# --- távoli hegyfok, szélkerekek ---------------------------------------------------
RIDGE = None


def ridge_line(p):
    hz = p['horizon']
    n = fbm(60, 4, 11)[0]
    return hz - 2 - 10 * n * np.clip((XX[0] - 292) / 50.0, 0, 1) - 4 * np.clip((XX[0] - 320) / 60, 0, 1)


TURB = [(337, 31), (318, 25), (357, 24)]


def hub_of(p, i):
    tx, hgt = TURB[i]
    r = ridge_line(p)
    return tx, float(r[int(tx * S)]) + 1 - hgt


def far(img, p, n_turb=0, blades=True, sail=False):
    hz = p['horizon']
    r = ridge_line(p)[None, :]
    m = ((YY >= r) & (YY <= hz + 0.5) & (XX > 292)).astype(np.float32)
    m = ndimage.gaussian_filter(m, 0.4 * S)
    tex = fbm(7, 3, 12)
    woods = np.clip((fbm(3, 2, 13) - 0.45) * 3, 0, 1)
    col = rgb(p['far_col']) * (0.86 + tex[..., None] * 0.22) * (1 - woods[..., None] * 0.16)
    lit = np.clip(1 - (YY - r) / 3.0, 0, 1)
    col = col + rgb(p['rim']) * (lit * p['rim_amt'] * 0.35)[..., None]
    out = over(img, np.clip(col, 0, 1), m * 0.95)
    # pára a hegyfok lábánál
    out = over(out, rgb(p['sky'][-1][1]), np.exp(-((YY - hz) / 2.5) ** 2) * (XX > 285) * 0.35)
    for i in range(n_turb):
        tx, hgt = TURB[i]
        by = float(ridge_line(p)[int(tx * S)]) + 1

        def dr(d, s, tx=tx, hgt=hgt, by=by, i=i):
            d.polygon([((tx - 0.8) * s, by * s), ((tx + 0.8) * s, by * s), ((tx + 0.35) * s, (by - hgt) * s), ((tx - 0.35) * s, (by - hgt) * s)], fill=255)
            d.ellipse([((tx - 1.0) * s, (by - hgt - 1.0) * s), ((tx + 1.0) * s, (by - hgt + 1.0) * s)], fill=255)
            if blades:
                for b in range(3):
                    a = 0.5 + i * 0.7 + b * 2.0944
                    L = hgt * 0.46
                    d.line([(tx * s, (by - hgt) * s), ((tx + math.cos(a) * L) * s, (by - hgt - math.sin(a) * L) * s)], fill=255, width=int(0.7 * s))

        out = over(out, rgb(p['turbine']), mask_of(dr) * 0.95)
    if sail:
        def ds(d, s):
            d.polygon([(248 * s, (hz + 5) * s), (248 * s, (hz - 1) * s), (252 * s, (hz + 5) * s)], fill=255)
            d.rectangle([246 * s, (hz + 5.2) * s, 253 * s, (hz + 6.2) * s], fill=255)
        out = over(out, rgb(p['turbine']), mask_of(ds) * 0.9)
    return out


# --- tenger ----------------------------------------------------------------------
def sea(img, p, skyref, x_from=0.0):
    hz, sea_y = p['horizon'], p['sea_y']
    rough = p.get('rough', 0.0)
    depth = np.clip((YY - hz) / (LH - hz), 0, 1)
    base = ramp(p['sea'], depth)
    iy = np.clip(((2 * hz - YY) * S).astype(int), 0, H - 1)
    refl = skyref[iy, PX]
    base = base * (0.45 + 0.55 * depth[..., None]) + refl * (0.6 * (1 - depth[..., None]) ** 1.5)
    persp = 0.04 + depth * 0.5
    rip = fbm(26, 5, 21, 0.10, 1.0)
    rip2 = fbm(60, 4, 22, 0.06, 1.4)
    rip3 = fbm(9, 3, 24, 0.14, 1.0)
    wave = (rip - 0.5) * 0.16 + (rip2 - 0.5) * 0.10 + (rip3 - 0.5) * 0.10
    base = base * (1 + wave[..., None] * (0.6 + depth[..., None]) * (1 + rough * 1.6))
    # hullámtarajok soronként, távolodva sűrűbben
    crest = np.sin(np.clip(YY - hz, 0, None) ** 0.62 * (9.0 - rough * 2.5) + (rip2 - 0.5) * 9.0 + XX * 0.02)
    cm = np.clip((crest - 0.86) * 8, 0, 1) * np.clip(depth * 3, 0, 1)
    base = base + (rgb(p['foam']) * 0.16 * (1 + rough * 2.2))[None, None, :] * (cm * (rip > 0.45))[..., None]
    if rough > 0:
        caps = (fbm(4, 2, 25, 0.25, 1.6) > 0.80 - rough * 0.10) & (rip3 > 0.5)
        base = over(base, rgb(p['foam']), caps * np.clip(depth * 2.5, 0.1, 0.8))
    sx = p['sun'][0]
    path = np.exp(-((XX - sx) / (6 + depth * 34)) ** 2) * (1 - depth * 0.55)
    glit = (fbm(2.6, 2, 23, 0.35, 1.3) > 0.62 - path * 0.32).astype(np.float32)
    base = base + rgb(p['sun_glow'])[None, None, :] * (path * 0.30 + path * glit * 0.55)[..., None] * p.get('path_amt', 1.0)
    # közeli víz a partnál: áttetsző, a homok átsejlik
    shallow = np.clip(1 - (GY - sea_y) / 9.0, 0, 1) * (YY >= sea_y) * (GY > sea_y) * np.clip(1 - (YY - sea_y) / 16.0, 0, 1)
    base = over(base, rgb(p['shallow']), shallow * 0.35)
    m = (YY >= hz).astype(np.float32) * (XX >= x_from)
    return over(img, np.clip(base, 0, 1), m)


def shore_x(sea_y):
    return float(np.argmax(GXP > sea_y)) / S


def shore_bx(sea_y):
    """A partvonal a képen: a víz széle a néző felé jobbra-lefelé fut."""
    return shore_x(sea_y) + (YY - sea_y) * 0.9 + 3.0 * np.sin(YY / 9.0) + (fbm(14, 3, 54) - 0.5) * 8


WALL_X0 = 272.0


def wall_base():
    """A partfal talpvonala (y az x függvényében)."""
    return 166.0 + (XX - 290.0) / 0.9


def flood(img, p, skyref, wall=False, extra=0.0, above=None):
    """A szárazföldre kiöntött, illetve a part előtti víz: ahol a talaj a vízszint alatt van."""
    sea_y = p['sea_y'] - extra
    if wall:
        wet = (YY >= sea_y) & (YY < wall_base() + 0.5) & (XX > WALL_X0)
        line = sea_y + np.zeros_like(YY)
    else:
        bx = shore_bx(sea_y)
        wet = (YY >= sea_y) & (XX > bx)
        line = None
    base = sea(np.zeros_like(img), p, skyref)
    lump = fbm(3, 2, 53)
    if wall:
        edge = np.exp(-((YY - wall_base()) / 1.3) ** 2) * (lump > 0.38)
    else:
        edge = np.exp(-((XX - bx - 1.2) / 1.6) ** 2) * (lump > 0.42) + np.exp(-((XX - bx - 6) / 1.2) ** 2) * (lump > 0.62) * 0.6
        edge = edge * (YY > sea_y + 1)
    base = over(base, rgb(p['foam']), np.clip(edge, 0, 1) * 0.8)
    if above is not None and not wall:
        # ami a vízben áll (ház, fatörzs, szikla): hullámos tükörkép és világos vízvonal a tövénél
        dy = np.clip(YY - sea_y, 0, None)
        wob = np.round(np.sin(YY * 1.9) * (0.4 + dy * 0.10) * S).astype(int)
        sy_ = np.clip(np.round((2 * sea_y - YY) * S).astype(int), 0, H - 1)
        sx_ = np.clip(PX + wob, 0, W - 1)
        ra = above[sy_, sx_, 3] * (YY > sea_y) * np.exp(-dy / 16.0) * 0.55
        rc = above[sy_, sx_, :3] * 0.62
        base = over(base, rc, ra)
        row = int(round(sea_y * S))
        stand = above[max(0, row - 2 * S):row, :, 3].max(axis=0) > 0.5
        wl = stand[None, :] * np.exp(-((YY - sea_y - 0.6) / 0.7) ** 2) * (fbm(3, 2, 57) > 0.3)
        base = over(base, rgb(p['foam']), np.clip(wl, 0, 1) * 0.55)
    return over(img, base, wet.astype(np.float32))


# --- föld -------------------------------------------------------------------------
def terrain(img, p, dry=0.0, flowers=1.0, path=True, garden=False, fence=False):
    m = (YY >= GY).astype(np.float32)
    below = np.clip((YY - GY) / 70.0, 0, 1)
    tex = fbm(18, 5, 31)
    tex2 = fbm(2.2, 2, 32)
    tuft = fbm(5, 3, 33, 1.6, 0.7)
    slope = np.gradient(GXP)[None, :] * S
    light = np.clip(0.55 - slope * p['light_dx'] * 0.9 + (tex - 0.5) * 0.5 + (tuft - 0.5) * 0.22, 0, 1)
    col = ramp(p['grass'], np.clip(light * (1 - below * 0.75) + (tex2 - 0.5) * 0.14, 0, 1))
    out = over(img, col, m)
    # földút a háztól a padig és a partra
    if path:
        py_ = GY + 5 + 2.5 * np.sin(XX / 21.0)
        pm = np.exp(-((YY - py_) / (1.6 + (XX - 120) * 0.004)) ** 2) * (XX > 128) * (XX < 300) * m
        out = over(out, ramp(p['sand'], tex2 * 0.7 + tex * 0.3) * 0.92, pm * 0.8)
    rng = np.random.default_rng(41)
    sea_y = p['sea_y']
    bx = shore_bx(sea_y)
    # fűszálak
    n = 5200
    xs = rng.integers(0, W, n)
    for x in xs:
        g = GXP[x]
        if g > sea_y - 6:
            continue
        y0 = (g + rng.random() ** 2.2 * 46) * S
        h = int(rng.integers(2, 7))
        lean = rng.integers(-1, 2)
        c = ramp(p['grass'], np.array([np.clip(0.5 + rng.random() * 0.5, 0, 1)]))[0]
        for j in range(h):
            yy = int(y0) - j
            xx = int(np.clip(x + (lean if j > h // 2 else 0), 0, W - 1))
            if 0 <= yy < H:
                out[yy, xx] = out[yy, xx] * 0.3 + c * 0.7
    # előtér: a kép alja felé hosszabb, ritkább fűszálak és csomók
    for _ in range(9000):
        x = int(rng.integers(0, W))
        g = GXP[x]
        y0 = int((g + 30 + rng.random() * (LH - g - 30)) * S)
        if y0 >= H or XX[0, x] > bx[min(y0, H - 1), 0] - 4:
            continue
        near = (y0 / S - g) / 80.0
        h = int(3 + rng.random() * (4 + near * 9))
        lean = (rng.random() - 0.5) * 0.9
        c = ramp(p['grass'], np.array([np.clip(0.30 + rng.random() * 0.55 - near * 0.12, 0, 1)]))[0]
        for j in range(h):
            yy = y0 - j
            xx = int(np.clip(x + lean * j, 0, W - 1))
            if yy >= 0:
                out[yy, xx] = out[yy, xx] * 0.35 + c * 0.65
    if p['flowers'] and flowers > 0:
        for _ in range(int(120 * flowers)):
            x = int(rng.integers(4, W - 4))
            y = int((GXP[x] + 34 + rng.random() * (LH - GXP[x] - 36)) * S)
            if y >= H - 3 or XX[0, x] > bx[y, 0] - 6:
                continue
            c = rgb(p['flowers'][int(rng.integers(0, len(p['flowers'])))])
            out[y - 1:y + 2, x - 1:x + 2] = c * 0.9
            out[y, x] = rgb('#fff2b0')
            out[y + 2:min(H, y + 6), x] = rgb(p['grass'][1][1])
    # virágok: szár és pár szirom
    if p['flowers'] and flowers > 0:
        for _ in range(int(210 * flowers)):
            x = int(rng.integers(30 * S, 280 * S))
            y = int((GXP[x] + 2.5 + rng.random() ** 1.5 * 30) * S)
            if y >= H - 1 or GXP[x] > sea_y - 6:
                continue
            c = rgb(p['flowers'][int(rng.integers(0, len(p['flowers'])))])
            out[y, x] = c
            out[y, min(W - 1, x + 1)] = c * 0.92
            out[y - 1, x] = np.clip(c * 1.12, 0, 1)
            out[min(H - 1, y + 1), x] = out[min(H - 1, y + 1), x] * 0.5 + rgb(p['grass'][1][1]) * 0.5
    # száraz föld: repedések és kopár foltok
    if dry > 0:
        cr = fbm(7, 3, 36)
        cr2 = fbm(7, 3, 37)
        lines = (np.abs(cr - 0.5) < 0.012) | (np.abs(cr2 - 0.5) < 0.010)
        out = over(out, rgb(p['shadow']), lines * m * (YY > GY + 3) * 0.55 * dry)
        bare = np.clip((fbm(9, 4, 38) - 0.55) * 4, 0, 1) * m
        out = over(out, ramp(p['sand'], tex) * 0.8, bare * 0.28 * dry)
    # veteményes a ház mellett
    if False and garden:
        for r in range(4):
            yy = GY + 4.2 + r * 2.4
            bed = np.exp(-((YY - yy) / 0.7) ** 2) * (XX > 239) * (XX < 262)
            out = over(out, rgb(p['soil']), bed * 0.9)
            plant = bed * (((PX + r * 3) % 7) < 3) * (YY < yy + 0.1)
            out = over(out, rgb(p['grass'][3][1]), plant)
    # peremfény a domb élén
    edge = np.clip(1 - np.abs(YY - GY - 0.4) / 1.3, 0, 1) * m
    out = out + rgb(p['rim'])[None, None, :] * edge[..., None] * p['rim_amt']
    # homokos part, kavicsok
    sand = m * np.clip((GY - (sea_y - 11)) / 6.0, 0, 1) * np.clip(1 - (YY - GY) / 16.0, 0, 1) * (XX > 262)
    out = over(out, ramp(p['sand'], tex * 0.6 + tex2 * 0.4), sand * 0.92)
    bx = shore_bx(sea_y)
    beach = m * np.clip(1 - (bx - XX) / 13.0, 0, 1) * (YY > sea_y - 3) * (XX > 150)
    out = over(out, ramp(p['sand'], tex * 0.5 + tex2 * 0.5), np.clip(beach * 1.5, 0, 1) * 0.95)
    out = over(out, rgb(p['shadow']), m * np.clip(1 - (bx - XX) / 3.0, 0, 1) * (YY > sea_y) * 0.25)
    for _ in range(46):
        y = int(rng.integers(int(sea_y * S), H - 3))
        x = int(bx[y, 0] * S - rng.random() * 11 * S)
        if 0 < x < W - 3:
            out[y:y + 2, x:x + 3] = rgb(p['stone']) * (0.8 + rng.random() * 0.4)
            out[y, x:x + 2] = np.clip(rgb(p['stone']) * 1.35, 0, 1)
    # léckerítés
    if fence:
        for fx in np.arange(240, 264, 3.0):
            b = gx(fx) + 1
            out = over(out, rgb(p['fence']), box(fx, b - 6, fx + 0.9, b))
        b0 = gx(240)
        out = over(out, rgb(p['fence']), ((XX >= 240) & (XX < 263) & (np.abs(YY - (GY - 3.2)) < 0.45)).astype(np.float32))
    return np.clip(out, 0, 1)


def bush(img, p, x, r, seed, dead=False):
    by = gx(x) + 1
    rng = np.random.default_rng(seed)
    hm = np.zeros((H, W), dtype=np.float32)
    for _ in range(7):
        bx, byy, rr = x + (rng.random() - 0.5) * r * 1.8, by - rng.random() * r * 0.9, r * (0.45 + rng.random() * 0.4)
        hm = np.maximum(hm, np.sqrt(np.clip(1 - ((XX - bx) ** 2 + (YY - byy) ** 2) / rr ** 2, 0, 1)) * rr)
    hm = hm * (YY < by + 0.5)
    leaf = fbm(1.5, 2, 62 + seed)
    hm = hm + (leaf - 0.5) * 1.6 * (hm > 0)
    fm = np.clip(hm * 3.0, 0, 1)
    shade = np.clip(0.5 - ndimage.sobel(hm, axis=1) / (8.0 * S) * p['light_dx'] * 2.2 - ndimage.sobel(hm, axis=0) / (8.0 * S) * 2.0 + (leaf - 0.5) * 0.5, 0, 1)
    col = ramp(p['dead'] if dead else p['leaves'], shade * 0.85)
    return over(img, col, fm)


# --- fa ---------------------------------------------------------------------------
def tree(img, p, part, size=1.0, x0=112.0, dead=False, seed=7, broken=False):
    """part: 'torzs' (törzs, ágak, árnyék) vagy 'lomb'."""
    base_y = gx(x0) + 2
    rng = np.random.default_rng(seed)
    segs, tips = [], []

    def grow(x, y, ang, ln, th, depth):
        x2 = x + math.cos(ang) * ln
        y2 = y - math.sin(ang) * ln
        segs.append((x, y, x2, y2, th))
        if depth == 0 or ln < 2.5:
            tips.append((x2, y2))
            return
        n = 2 if depth > 1 else 3
        for i in range(n):
            spread = (i - (n - 1) / 2) * (0.62 + rng.random() * 0.25)
            grow(x2, y2, ang + spread + (rng.random() - 0.5) * 0.3, ln * (0.68 + rng.random() * 0.1), max(0.5, th * 0.62), depth - 1)
        if depth >= 2:
            tips.append((x2, y2))

    grow(x0, base_y, math.pi / 2 + 0.05, 40 * size, 8.5 * size, 5 if size > 0.5 else 4)
    if broken:
        segs = [sg for sg in segs if sg[3] > base_y - 40 * size * 1.5 or sg[0] < x0]
    if part == 'torzs':
        def draw_trunk(d, s):
            for (x, y, x2, y2, th) in segs:
                d.line([(x * s, y * s), (x2 * s, y2 * s)], fill=255, width=max(1, int(th * s)))
            d.polygon([((x0 - 7 * size) * s, (base_y + 1) * s), ((x0 + 7 * size) * s, (base_y + 1) * s), ((x0 + 3 * size) * s, (base_y - 9 * size) * s), ((x0 - 3 * size) * s, (base_y - 9 * size) * s)], fill=255)

        tm = mask_of(draw_trunk)
        bark = fbm(5, 4, 61, 2.5, 0.25)
        side = np.clip((XX - x0) / (9 * size) * p['light_dx'] * -1 + 0.5, 0, 1)
        tcol = ramp(p['bark'], np.clip(side * 0.7 + bark * 0.45 - 0.05, 0, 1))
        sh = np.exp(-(((XX - x0 - 14 * p['light_dx'] * size) / (52 * size)) ** 2 + ((YY - GY - 4) / 5.0) ** 2)) * (YY >= GY)
        img = over(img, rgb(p['shadow']), sh * (0.5 if not dead else 0.2))
        return over(img, tcol, tm)
    if dead:
        return img
    hmap = np.zeros((H, W), dtype=np.float32)
    for (tx, ty) in tips:
        if ty > base_y - 52 * size:
            continue
        for _ in range(9):
            r = (3.2 + rng.random() ** 1.5 * 7.5) * max(size, 0.55)
            bx = tx + (rng.random() - 0.5) * 30 * size
            by = ty + (rng.random() - 0.55) * 22 * size
            hmap = np.maximum(hmap, np.sqrt(np.clip(1 - ((XX - bx) ** 2 + (YY - by) ** 2) / (r * r), 0, 1)) * r)
    leaf = fbm(3.2, 3, 62)
    leaf2 = fbm(1.2, 2, 64)
    lump = fbm(7, 3, 66)
    hmap = hmap + ((leaf - 0.5) * 3.4 + (leaf2 - 0.5) * 2.2 + (lump - 0.5) * 5.0) * (hmap > 0)
    fm = np.clip((hmap - 1.2) * 2.0, 0, 1)
    hmap = np.maximum(hmap, 0)
    ny = ndimage.sobel(hmap, axis=0) / (8.0 * S) * S
    nx = ndimage.sobel(hmap, axis=1) / (8.0 * S) * S
    lx, ly = p['light_dx'], p['light_dy']
    leaf3 = fbm(0.7, 1, 67)
    shade = np.clip(0.5 - nx * lx * 0.7 - ny * ly * 0.7 + (leaf - 0.5) * 0.5 + (leaf2 - 0.5) * 0.45 + (leaf3 - 0.5) * 0.5, 0, 1)
    inner = np.clip(1 - np.hypot(XX - x0, YY - (base_y - 74 * size)) / (60 * size), 0, 1)
    shade = np.clip(shade * (0.72 + 0.28 * (1 - inner)) + 0.05, 0, 1)
    fcol = ramp(p['leaves'], shade)
    spark = (fbm(1.1, 1, 63) > 0.76) & (shade > 0.5)
    fcol = np.where(spark[..., None], np.clip(fcol * 1.2 + rgb(p['rim']) * 0.10, 0, 1), fcol)
    dark = (fbm(1.3, 1, 65) > 0.80) & (shade < 0.45)
    fcol = np.where(dark[..., None], fcol * 0.8, fcol)
    edge = np.clip(fm - ndimage.shift(fm, (0, -lx * 1.6 * S), order=1), 0, 1)
    fcol = fcol + rgb(p['rim'])[None, None, :] * edge[..., None] * p['rim_amt'] * 0.6
    return over(img, np.clip(fcol, 0, 1), fm)


def sapling(img, p, x, h=9.0, leaves=True):
    b = gx(x) + 1
    out = over(img, rgb(p['bark'][1][1]), box(x - 0.4, b - h, x + 0.4, b))
    out = over(out, rgb(p['bark'][0][1]), box(x - 2.2, b - h * 0.75, x - 1.6, b))      # karó
    if leaves:
        for (dx, dy, r) in [(0, -h, 2.2), (-1.8, -h + 1.6, 1.6), (1.9, -h + 1.9, 1.7), (0.3, -h - 1.6, 1.4)]:
            d = np.hypot(XX - x - dx, YY - b - dy)
            out = over(out, ramp(p['leaves'], np.clip(0.75 - (XX - x - dx) * -0.12 * p['light_dx'] - (YY - b - dy) * 0.14, 0, 1)), np.clip((r - d) * S, 0, 1))
    return out


# --- ház, pad, gát, kunyhók ---------------------------------------------------------
HX, HW, HH = 190.0, 46.0, 26.0


def house(img, p, lit=True, panels=True, state='ep', boxes=True):
    """state: 'ep', 'foltozott' (ponyva a tetőn), 'elhagyott', 'rom'."""
    x, w, h = HX, HW, HH
    by = gx(x + 20) + 1
    out = img.copy()
    k = np.clip((XX - x) / w, 0, 1) if p['light_dx'] > 0 else 1 - np.clip((XX - x) / w, 0, 1)
    plaster = fbm(9, 4, 71)
    wall = ramp(p['wall'], np.clip(0.12 + k * 0.85 + (plaster - 0.5) * 0.3, 0, 1))
    m = box(x, by - h, x + w, by)
    out = over(out, wall, m)
    # vakolathibák, lábazat kövekkel
    stain = np.clip((fbm(5, 3, 72, 2.0, 0.6) - 0.62) * 4, 0, 1)
    out = over(out, rgb(p['stone']), m * stain * (0.25 if state == 'ep' else 0.6))
    foot = m * (YY >= by - 3.5)
    st = ((PY % 3 == 0) | ((PX + (PY // 3 % 2) * 4) % 8 == 0)).astype(np.float32)
    out = over(out, rgb(p['stone']) * (1 - st[..., None] * 0.28), foot)
    # tető: cserépsorok
    top = by - h - 16
    rowf = (YY - top)
    half = 3 + rowf * 1.78
    cx = x + w / 2
    rm = ((rowf >= 0) & (rowf < 16.6) & (np.abs(XX - cx) <= half)).astype(np.float32)
    kk = np.clip((XX - (cx - half)) / np.maximum(1.0, 2 * half), 0, 1)
    if p['light_dx'] < 0:
        kk = 1 - kk
    rowi = (PY - int(top * S))
    tile = (((PX + (rowi // 3 % 2) * 3) % 6) < 5).astype(np.float32) * (rowi % 3 != 0)
    rcol = ramp(p['roof'], np.clip(0.22 + kk * 0.62 + tile * 0.16 + (fbm(4, 2, 73) - 0.5) * 0.2, 0, 1))
    out = over(out, rcol, rm)
    out = over(out, rgb(p['roof'][2][1]), rm * (np.abs(np.abs(XX - cx) - half) < 0.7) * 0.6)     # szegély
    out = over(out, rgb(p['shadow']), m * np.clip(1 - (YY - (by - h)) / 3.0, 0, 1) * 0.45)          # eresz árnyéka
    if panels:
        side = (XX > cx + 2) if p['light_dx'] > 0 else (XX < cx - 2)
        pm = rm * side * (rowf > 3) * (rowf < 13) * (np.abs(XX - cx) < half - 3)
        grid = ((PX % 9 == 0) | (rowi % 7 == 0)).astype(np.float32)
        pcol = ramp([(0, '#1c2f66'), (0.6, '#33559f'), (1, '#8fb2ea')], np.clip(0.2 + kk * 0.5 + (1 - rowf / 16) * 0.3, 0, 1))
        out = over(out, pcol, pm)
        out = over(out, rgb('#b9cff2'), pm * grid * 0.55)
    # kémény
    out = over(out, ramp(p['wall'], np.clip(0.3 + (XX - x - 8) / 5 * 0.5, 0, 1)) * 0.85, box(x + 8, top + 1, x + 13, top + 11))
    out = over(out, rgb(p['stone']), box(x + 7.4, top + 0.2, x + 13.6, top + 1.6))
    # ajtó
    dm = box(x + 30, by - 16, x + 38, by)
    out = over(out, ramp(p['door'], (YY - (by - 16)) / 16.0) * (1 - ((PX % 5 == 0) * 0.15)[..., None]), dm)
    out = over(out, rgb(p['frame']), box(x + 29.4, by - 16.6, x + 38.6, by - 16))
    out = over(out, rgb('#e8c66a'), box(x + 36, by - 8.5, x + 36.9, by - 7.6))
    out = over(out, rgb(p['stone']), box(x + 28.5, by - 1.2, x + 39.5, by + 0.6))
    for wx in (x + 6, x + 18):
        wm = box(wx, by - 20, wx + 9, by - 9)
        inner = box(wx + 0.7, by - 19.3, wx + 8.3, by - 9.7)
        cross = inner * ((np.abs(XX - wx - 4.5) < 0.4) | (np.abs(YY - (by - 14.5)) < 0.4))
        dark = state in ('elhagyott', 'rom')
        glass = ramp([(0, p['window_lit']), (1, '#ff9d4a')], (YY - (by - 20)) / 11.0) if (lit and not dark) else ramp([(0, p['window']), (1, '#0c1220')], (YY - (by - 20)) / 11.0 + (0.5 if dark else 0.0))
        out = over(out, rgb(p['frame']), wm)
        out = over(out, glass, inner)
        if not lit and not dark:      # az ég tükröződése az üvegen
            out = over(out, rgb(p['sky'][2][1]), inner * np.clip(1 - (XX - wx + YY - (by - 20)) / 7.0, 0, 1) * 0.5)
        out = over(out, rgb(p['frame']), cross)
        out = over(out, rgb(p['stone']), box(wx - 1, by - 9, wx + 10, by - 8))
        # zsalugáterek
        for sx0 in (wx - 2.6, wx + 9.1):
            sh = box(sx0, by - 20, sx0 + 2.5, by - 9)
            out = over(out, rgb(p['shutter']) * (1 - ((PY % 2 == 0) * 0.2)[..., None]), sh)
        if boxes and state == 'ep':       # virágláda
            out = over(out, rgb(p['door'][0][1]), box(wx, by - 8, wx + 9, by - 6.6))
            fl = box(wx, by - 9.6, wx + 9, by - 8) * (((PX * 7 + PY * 3) % 5) < 2)
            out = over(out, rgb(p['flowers'][1] if p['flowers'] else p['grass'][3][1]), fl)
        if lit and not dark:
            g = np.exp(-(((XX - wx - 4.5) / 13.0) ** 2 + ((YY - (by - 14)) / 11.0) ** 2))
            out = out + rgb(p['window_lit'])[None, None, :] * g[..., None] * 0.20
            spill = np.exp(-(((XX - wx - 4.5) / 9.0) ** 2 + ((YY - by - 3) / 3.5) ** 2)) * (YY >= GY)
            out = out + rgb(p['window_lit'])[None, None, :] * spill[..., None] * 0.22
    if state == 'foltozott':
        def tp(d, s):
            d.polygon([((cx + 1) * s, (top + 3) * s), ((cx + 13) * s, (top + 8) * s), ((cx + 15) * s, (top + 15) * s), ((cx + 2) * s, (top + 12) * s)], fill=255)
        out = over(out, ramp([(0, '#3f5f7d'), (1, '#8fb0c8')], fbm(4, 2, 75)), mask_of(tp))
    if state in ('elhagyott', 'rom'):
        miss = (fbm(3, 2, 76) > 0.70) * rm
        out = over(out, rgb(p['shadow']), miss * 0.8)
        out = out * (1 - (m + rm)[..., None] * 0.22)
    if state == 'rom':
        jag = top - 2 + (XX - x) / w * 34 + (fbm(5, 3, 77)[0][None, :] - 0.5) * 12
        gone = (YY < jag) & ((m + rm) > 0)
        out = np.where(gone[..., None], img, out)
        beams = ((np.abs((XX - x - 30) + (YY - by + 30) * 0.5) < 0.6) | (np.abs(XX - x - 39.5) < 0.6)) & (YY > by - 34) & (YY < by - 8) & gone
        out = over(out, rgb(p['bark'][0][1]), beams.astype(np.float32))
    return np.clip(out, 0, 1)


def bench(img, p, x=150.0):
    b = gx(x) + 2
    wood, dark = rgb(p['bark'][1][1]) * 1.25, rgb(p['bark'][0][1])
    out = img
    for (x0, y0, x1, y1, c) in [(-11, -6.2, 12, -5.2, wood), (-11, -5.2, 12, -4.6, dark), (-11, -11.5, 12, -10.3, wood), (-11, -9.3, 12, -8.2, wood),
                                (-9.5, -4.6, -8.5, 0.5, dark), (8.5, -4.6, 9.5, 0.5, dark), (-9.5, -12, -8.7, -5.2, dark), (8.7, -12, 9.5, -5.2, dark)]:
        out = over(out, np.clip(c, 0, 1), box(x + x0, b + y0, x + x1, b + y1))
    return out


def dike(img, p, splash=0.0):
    """Kőből rakott partfal a part mentén, a néző felé futva, korláttal."""
    yb = wall_base()
    hgt = 8.0 + (yb - 166.0) * 0.2
    top = yb - hgt
    m = ((XX >= WALL_X0) & (YY >= top) & (YY <= yb + 0.5)).astype(np.float32)
    v = YY - yb
    face = np.clip(-v / np.maximum(hgt, 1), 0, 1)
    stone = ramp(p['dike'], np.clip(0.25 + face * 0.45 + (fbm(6, 4, 81) - 0.5) * 0.5, 0, 1))
    vi = np.floor(v * S).astype(int)
    joints = ((vi % 6 == 0) | (((PX + (vi // 6 % 2) * 7) % 14) == 0)).astype(np.float32)
    stone = stone * (1 - joints[..., None] * 0.26)
    out = over(img, stone, m)
    cap = ((XX >= WALL_X0 - 1) & (YY >= top - 2.0) & (YY < top + 0.4)).astype(np.float32)
    out = over(out, ramp(p['dike'], np.clip(0.8 + (fbm(3, 2, 82) - 0.5) * 0.3, 0, 1)), cap)
    out = over(out, rgb(p['shadow']), m * np.clip(1 - (YY - top) / 1.6, 0, 1) * 0.35)
    moss = m * np.clip((YY - (yb - 3.5)) / 3.5, 0, 1)
    out = over(out, rgb(p['shadow']) * 0.5 + rgb(p['grass'][1][1]) * 0.5, moss * 0.6)
    post = ((PX % (7 * S)) < S) & (XX >= WALL_X0) & (YY >= top - 8.5) & (YY < top - 2.0)
    out = over(out, rgb(p['fence']), post.astype(np.float32))
    for off, th, k in ((8.6, 0.45, 1.0), (5.6, 0.35, 0.8)):
        rail = (np.abs(YY - (top - off)) < th) & (XX >= WALL_X0)
        out = over(out, rgb(p['fence']) * k, rail.astype(np.float32))
    if splash > 0:
        sp = np.clip((fbm(4, 3, 83) - 0.50) * 5, 0, 1) * np.exp(-((YY - top + 5) / (7.0 * splash)) ** 2) * (XX > WALL_X0 + 14) * (fbm(30, 2, 84) > 0.5)
        out = over(out, rgb(p['foam']), sp)
    return out


def huts(img, p):
    out = img
    for (x, w, h) in [(12, 13, 9), (30, 11, 8), (49, 14, 10)]:
        b = min(gx(x), gx(x + w)) + 1
        out = over(out, ramp(p['wall'], np.clip(0.2 + (XX - x) / w * 0.7, 0, 1)), box(x, b - h, x + w, b + 3) * (YY < GY + 1.5))
        rowf = YY - (b - h - 5)
        out = over(out, ramp(p['roof'], np.clip(0.3 + (XX - x) / w * 0.6, 0, 1)), ((rowf >= 0) & (rowf < 5.4) & (np.abs(XX - x - w / 2) <= 1.5 + rowf * (w / 9.0))).astype(np.float32))
        out = over(out, rgb(p['window_lit']), box(x + w * 0.55, b - h + 3, x + w * 0.55 + 2.4, b - h + 5.6))
        g = np.exp(-(((XX - x - w * 0.6) / 6.0) ** 2 + ((YY - (b - h + 4)) / 6.0) ** 2))
        out = out + rgb(p['window_lit'])[None, None, :] * g[..., None] * 0.15
    return np.clip(out, 0, 1)


# --- színvilágok -------------------------------------------------------------------
ALAP = dict(
    horizon=128, sea_y=166, sun=(250, 121), sun_r=13, sun_col='#fff1c9', sun_glow='#ffb45e', glow=62.0, glow_amt=0.62, rays=0.05,
    sky=[(0, '#2a2f66'), (0.28, '#5a4d8c'), (0.52, '#b0688f'), (0.74, '#ec9a72'), (0.90, '#fbc97f'), (1, '#ffe2a6')],
    cloud_layers=[(70, 64, 42, 0.70, 0.9), (34, 96, 16, 0.86, 0.8)], under_lit=True, cloud_dark='#4b3f78', cloud_mid='#c06a80', cloud_light='#ffcf8e', seed=5,
    far_col='#6b5a86', turbine='#fbe6cf', foam='#fff4e0', shallow='#d9a982',
    sea=[(0, '#f0a878'), (0.25, '#9c6f9a'), (0.6, '#4d5a94'), (1, '#27336a')],
    grass=[(0, '#16302f'), (0.35, '#27503a'), (0.65, '#4d7c3e'), (0.85, '#8aa84a'), (1, '#d7c765')],
    flowers=['#ffd36b', '#ff9f8a', '#fff1d0', '#e58fb2'], rim='#ffc27a', rim_amt=0.55, sand=[(0, '#7a6470'), (1, '#d9a982')], soil='#3a2a2a',
    light_dx=1.0, light_dy=0.25, shadow='#141b33', fence='#c9a98a',
    bark=[(0, '#2a1d24'), (0.6, '#5b3b31'), (1, '#c78455')], dead=[(0, '#2a1d24'), (0.6, '#5b4636'), (1, '#9a7c58')],
    leaves=[(0, '#12302f'), (0.3, '#1f4f3a'), (0.55, '#34743f'), (0.78, '#72a544'), (0.92, '#c9c658'), (1, '#ffd98a')],
    wall=[(0, '#8a6a78'), (0.6, '#e2b995'), (1, '#ffe2b8')], stone='#6d5a66', roof=[(0, '#5e2b33'), (0.6, '#b04e3c'), (1, '#f08d55')],
    door=[(0, '#7a4a30'), (1, '#4a2c22')], window='#31486e', window_lit='#ffd978', frame='#5a3b30', shutter='#3f6a66',
    dike=[(0, '#4a4763'), (0.6, '#8f8696'), (1, '#f0c9a4')],
)


def pal(**kw):
    d = dict(ALAP)
    d.update(kw)
    return d


NAPPAL = pal(
    sun=(318, 34), sun_r=8, sun_col='#fffbe6', sun_glow='#fff2b8', glow=44.0, glow_amt=0.34, rays=0.03,
    sky=[(0, '#356fbb'), (0.45, '#62a0d8'), (0.8, '#a2cdea'), (1, '#dcedf0')],
    cloud_layers=[(64, 52, 30, 0.80, 0.95), (30, 100, 12, 0.90, 0.7)], under_lit=False, cloud_dark='#8fa6c8', cloud_mid='#dbe7f2', cloud_light='#ffffff', seed=8, near_amt=0.4, wisp=0.25,
    far_col='#7494b4', turbine='#f6fafc', foam='#ffffff', shallow='#bfe3d8',
    sea=[(0, '#a5d0e2'), (0.25, '#4f9cc4'), (0.6, '#2a74a8'), (1, '#1b4f86')], path_amt=0.45,
    grass=[(0, '#1d4a34'), (0.35, '#2f7040'), (0.65, '#55a04a'), (0.85, '#8cc456'), (1, '#d2e07a')],
    rim='#fff6c0', rim_amt=0.22, sand=[(0, '#b39a7a'), (1, '#ecd9a8')], soil='#4a3626',
    light_dy=0.7, shadow='#1a2b44', fence='#e9dcc4',
    leaves=[(0, '#143a2c'), (0.3, '#22603a'), (0.55, '#3c8a44'), (0.78, '#74b84e'), (0.92, '#b6d866'), (1, '#eef29a')],
    wall=[(0, '#a79a94'), (0.6, '#e9dfcb'), (1, '#fff8e6')], roof=[(0, '#6b2f2c'), (0.6, '#b9523a'), (1, '#e88a5a')],
    dike=[(0, '#5a6274'), (0.6, '#a3a9b3'), (1, '#e6e6e0')], stone='#7b7682',
)
REGGEL = pal(**{**NAPPAL, **dict(
    turbine='#7f95ae',      # a nap mellett ellenfényben: sötétebb, hogy látsszon
    sun=(332, 66), sun_r=10, sun_col='#fff6d6', sun_glow='#ffe6a0', glow=60.0, glow_amt=0.45, rays=0.05,
    sky=[(0, '#3f86cc'), (0.4, '#78b4e2'), (0.75, '#bcdcea'), (1, '#f7eec6')], seed=14,
    cloud_layers=[(58, 44, 26, 0.84, 0.95), (28, 104, 10, 0.92, 0.6)],
    grass=[(0, '#1b4a30'), (0.35, '#2c763c'), (0.65, '#50aa48'), (0.85, '#8ed058'), (1, '#dcec84')], light_dy=0.45, rim_amt=0.32, path_amt=0.7)})
VIHAR = pal(
    sun=(250, -60), sun_r=0, glow_amt=0.0, rays=0.0,
    sky=[(0, '#141927'), (0.4, '#232b3f'), (0.75, '#39445a'), (1, '#566277')],
    cloud_layers=[(170, 20, 80, 0.36, 1.0), (75, 78, 34, 0.60, 0.92), (30, 108, 12, 0.74, 0.7)], top_dark=0.55, under_lit=True, cloud_dark='#0d101a', cloud_mid='#2a3247', cloud_light='#5f6b82', seed=21, near_amt=0.0, wisp=0.15,
    far_col='#28313f', turbine='#aab4c2', foam='#cfd9e2', shallow='#4a5f6a',
    sea=[(0, '#536276'), (0.25, '#30445a'), (0.6, '#1f3448'), (1, '#122232')], path_amt=0.0, rough=1.0,
    grass=[(0, '#0e211e'), (0.35, '#19372a'), (0.65, '#2a5435'), (0.85, '#44703f'), (1, '#6f8c55')],
    flowers=['#b9a25a', '#b47a70', '#c9c2ae'], rim='#8ea0b8', rim_amt=0.10, sand=[(0, '#3d3a44'), (1, '#7a7468')], soil='#221a1a',
    light_dx=1.0, light_dy=0.8, shadow='#070a13', fence='#7d7870',
    bark=[(0, '#15101a'), (0.6, '#33262a'), (1, '#6a5348')],
    leaves=[(0, '#0b1f1f'), (0.3, '#143328'), (0.55, '#1f4c30'), (0.78, '#35683a'), (0.92, '#5a8448'), (1, '#8ea468')],
    wall=[(0, '#3f404e'), (0.6, '#7d7b80'), (1, '#a9a59e')], stone='#33313b', roof=[(0, '#2c181e'), (0.6, '#5e2e2c'), (1, '#8a4a3c')],
    door=[(0, '#3e2a22'), (1, '#241814')], window='#16202f', frame='#2c2020', shutter='#24403e',
    dike=[(0, '#262a38'), (0.6, '#555a68'), (1, '#8a8e96')],
)
ASZALY = pal(
    sun=(300, 50), sun_r=17, sun_col='#fff3c9', sun_glow='#ffb347', glow=95.0, glow_amt=0.80, rays=0.07,
    sky=[(0, '#b05c2a'), (0.4, '#cf8038'), (0.75, '#e6a858'), (1, '#f4cf88')],
    cloud_layers=[(80, 96, 14, 0.93, 0.5)], under_lit=False, cloud_dark='#b0703c', cloud_mid='#e0a860', cloud_light='#ffe0a0', seed=31, wisp=0.2,
    far_col='#b67c4e', foam='#f4e2b8', shallow='#b99a66',
    sea=[(0, '#e4b876'), (0.25, '#a98a64'), (0.6, '#6c6c60'), (1, '#46504c')], path_amt=0.9,
    grass=[(0, '#35261a'), (0.35, '#664a2a'), (0.65, '#9c763c'), (0.85, '#c8a254'), (1, '#eed28a')],
    flowers=[], rim='#ffd58a', rim_amt=0.4, sand=[(0, '#8a6a44'), (1, '#e8c888')], soil='#4a3420',
    light_dy=0.7, shadow='#2a1a14', fence='#b59a70',
    bark=[(0, '#2a1d1a'), (0.6, '#5b4032'), (1, '#c79a66')],
    wall=[(0, '#8a6c58'), (0.6, '#d8b88c'), (1, '#f6dcae')], stone='#6d5648', roof=[(0, '#5a2c24'), (0.6, '#a85234'), (1, '#e08a52')], window='#4a4038', shutter='#6a6a50',
)
ESO = pal(**{**VIHAR, **dict(
    sky=[(0, '#283044'), (0.4, '#424f66'), (0.75, '#728296'), (1, '#cfc8a6')], seed=41, glow_amt=0.0,
    cloud_layers=[(170, 16, 70, 0.40, 1.0), (70, 74, 30, 0.64, 0.9)], cloud_dark='#1c2233', cloud_mid='#46526a', cloud_light='#9aa6b4',
    far_col='#46525f', turbine='#d6dde4',
    sea=[(0, '#b9b79c'), (0.25, '#5d7180'), (0.6, '#33495c'), (1, '#1c3044')], rough=0.8, sea_y=157,
    grass=[(0, '#12281f'), (0.35, '#1f4530'), (0.65, '#35693c'), (0.85, '#588a46'), (1, '#93aa62')],
    leaves=[(0, '#0e2622'), (0.3, '#18402e'), (0.55, '#285e36'), (0.78, '#467e40'), (0.92, '#74a050'), (1, '#b0c070')],
    wall=[(0, '#5a5a66'), (0.6, '#a09c98'), (1, '#d0cabc')], roof=[(0, '#3c2026'), (0.6, '#7a3c34'), (1, '#b06448')], rim_amt=0.16, rim='#d8d8c0',
    dike=[(0, '#30364a'), (0.6, '#6a7080'), (1, '#b4b6b4')], window_lit='#ffd978')})
ARADAS = pal(**{**VIHAR, **dict(
    sky=[(0, '#1a2030'), (0.4, '#303946'), (0.75, '#525e68'), (1, '#7a8484')], seed=51, sea_y=141, rough=0.7,
    sea=[(0, '#77827e'), (0.25, '#4a5c60'), (0.6, '#33474c'), (1, '#1e3238')], foam='#b9c4c0',
    grass=[(0, '#14201a'), (0.35, '#28382a'), (0.65, '#44543a'), (0.85, '#666e48'), (1, '#8e8e62')], flowers=[])})
HAMU = pal(
    sun=(250, 112), sun_r=10, sun_col='#e8866a', sun_glow='#b5563a', glow=70.0, glow_amt=0.34, rays=0.0, sea_y=144.5,
    sky=[(0, '#393841'), (0.4, '#635d5c'), (0.75, '#97836f'), (1, '#c8a880')],
    cloud_layers=[(80, 58, 40, 0.62, 0.8), (36, 100, 14, 0.80, 0.7)], under_lit=True, cloud_dark='#33313a', cloud_mid='#6e6460', cloud_light='#b89678', seed=61, near_amt=0.5, wisp=0.2,
    far_col='#6a6058', foam='#cdbfa8', shallow='#8a7a62',
    sea=[(0, '#b89878'), (0.25, '#7a6e66'), (0.6, '#4e4e52'), (1, '#2e3036')], path_amt=0.5,
    grass=[(0, '#262220'), (0.35, '#483e30'), (0.65, '#766648'), (0.85, '#9c885c'), (1, '#c8b480')],
    flowers=[], rim='#d89a6a', rim_amt=0.3, sand=[(0, '#5a4c44'), (1, '#b09674')], soil='#2c2420',
    shadow='#15131a', fence='#7a6a58',
    bark=[(0, '#1e181a'), (0.6, '#4a3a32'), (1, '#9a7858')],
    wall=[(0, '#4e4648'), (0.6, '#8a7c70'), (1, '#b8a48c')], stone='#4a4244', roof=[(0, '#3a2224'), (0.6, '#6e4034'), (1, '#a06848')], window='#1a1a20', shutter='#4a4a40',
)

# --- jelenetek: rétegek listája, mindegyik egy „rárajzoló” függvény -----------------
def scene(name):
    """-> (p, {réteg: függvény(img)->img}) ; az 'eg' mindig teli kép."""
    c = SC[name]
    p = c['p']
    base = sky(p)
    skyref = clouds(base.copy(), p)
    L = {}
    L['felho'] = lambda im: clouds(im, p)
    L['tav'] = lambda im: far(im, p, c.get('turb', 0), blades=False, sail=c.get('sail', False))
    L['tenger'] = lambda im: sea(im, p, skyref)

    def taj(im):
        im = terrain(im, p, dry=c.get('dry', 0.0), flowers=c.get('flow', 1.0), garden=c.get('garden', False), fence=c.get('fence', False))
        for (bx, br, bs) in [(68, 6, 1), (176, 4.5, 2), (244, 4, 3)]:
            im = bush(im, p, bx, br, bs, dead=c.get('dry', 0) > 0.5)
        if c.get('huts'):
            im = huts(im, p)
            im = sapling(im, p, 74, 8)
        im = house(im, p, lit=c.get('lit', False), panels=c.get('panels', False), state=c.get('house', 'ep'))
        if c.get('bench'):
            im = bench(im, p)
        if c.get('tree', 0) > 0:
            im = tree(im, p, 'torzs', size=c['tree'], dead=c.get('dead', False), broken=c.get('broken', False))
        else:
            im = sapling(im, p, 112, 9, leaves=c.get('sap', True))
        return im
    L['taj'] = taj
    dk = c.get('dike')
    tajref = layer_of(taj) if not dk else None
    L['ar'] = lambda im: flood(im, p, skyref, wall=bool(dk), above=tajref)
    if dk:
        L['elol'] = lambda im: dike(im, p, splash=c.get('splash', 0.0))
    if c.get('tree', 0) > 0 and not c.get('dead', False):
        L['lomb'] = lambda im: tree(im, p, 'lomb', size=c['tree'])
    return p, base, L


SC = {
    'a2026': dict(p=NAPPAL, tree=0, sail=True, fence=True, flow=1.0),
    'j2041': dict(p=VIHAR, tree=0.40, turb=1, lit=True, fence=True, flow=0.5),
    'j2058': dict(p=REGGEL, tree=0.68, turb=3, panels=True, dike=True, garden=True, fence=True, flow=1.4, sail=True),
    'j2074': dict(p=ESO, tree=0.86, turb=3, panels=True, dike=True, lit=True, garden=True, fence=True, splash=1.0, flow=0.8),
    'j2100': dict(p=ALAP, tree=0.97, turb=3, panels=True, dike=True, lit=True, garden=True, fence=True, bench=True, flow=1.5),
    'r2041': dict(p=VIHAR, tree=0.40, lit=True, fence=True, flow=0.5),
    'r2058': dict(p=ASZALY, tree=0.52, dead=True, dry=1.0, house='foltozott', flow=0),
    'r2074': dict(p=ARADAS, tree=0.52, dead=True, dry=0.4, house='elhagyott', flow=0),
    'r2100': dict(p=HAMU, tree=0.52, dead=True, broken=True, dry=0.8, house='rom', huts=True, flow=0),
}


def layer_of(fn):
    b = fn(np.zeros((H, W, 3), np.float32))
    w = fn(np.ones((H, W, 3), np.float32))
    a = np.clip(1 - (w - b).mean(axis=2), 0, 1)
    col = np.where(a[..., None] > 1e-3, b / np.maximum(a[..., None], 1e-3), 0)
    return np.dstack([np.clip(col, 0, 1), a]).astype(np.float32)


BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], dtype=np.float32) / 16.0 + 1 / 32.0


def to_png(rgba, colors=110, soft_alpha=False):
    d = np.tile(BAYER, (H // 4 + 1, W // 4 + 1))[:rgba.shape[0], :rgba.shape[1]]
    a = rgba[..., 3]
    a = (a > d).astype(np.float32) if soft_alpha else (a > 0.5).astype(np.float32)
    c = np.clip(rgba[..., :3] + (d[..., None] - 0.5) * (1.4 / 32.0), 0, 1)
    im = Image.fromarray((np.dstack([c, a]) * 255).astype(np.uint8), 'RGBA')
    q = im.convert('RGB').quantize(colors=colors, method=Image.MEDIANCUT, dither=Image.NONE).convert('RGB')
    out = np.dstack([np.asarray(q), (a * 255).astype(np.uint8)])
    out[a == 0] = 0
    return Image.fromarray(out, 'RGBA')


def paint(name, out_dir, test_dir):
    p, base, L = scene(name)
    comp = Image.fromarray((np.clip(base, 0, 1) * 255).astype(np.uint8), 'RGB').convert('RGBA')
    comp = to_png(np.dstack([base, np.ones((H, W), np.float32)]), 120)
    comp.save(os.path.join(out_dir, '%s_eg.png' % name))
    for key in ('felho', 'tav', 'tenger', 'taj', 'ar', 'elol', 'lomb'):
        if key not in L:
            continue
        la = layer_of(L[key])
        if la[..., 3].max() < 0.5:
            continue
        im = to_png(la, 120, soft_alpha=(key in ('felho', 'ar')))
        im.save(os.path.join(out_dir, '%s_%s.png' % (name, key)))
        comp = Image.alpha_composite(comp, im)
    comp.convert('RGB').resize((W * 2, H * 2), Image.NEAREST).save(os.path.join(test_dir, 'zaro_%s.png' % name))
    comp.convert('RGB').save(os.path.join(test_dir, 'zaro_%s_kicsi.png' % name))
    print('kész', name, flush=True)


def high_sky(p):
    """Az ég folytatása a kép fölött (az emelkedéshez): a jelenet egének felső színétől a világűrig."""
    yy = YY - LH            # a jelenet teteje fölötti sorok: -225..0
    t = (yy + LH) / LH
    img = ramp([(0, '#05070f'), (0.35, '#0a1026'), (0.7, _mix(p['sky'][0][1], '#0a1026', 0.45)), (1, p['sky'][0][1])], t)
    sx, sy = p['sun']
    d = np.hypot(XX - sx, (yy - sy) * 1.15)
    img = img + rgb(p['sun_glow']) * (np.exp(-d / p.get('glow', 55.0)) * p.get('glow_amt', 0.55))[..., None]
    w = fbm(120, 5, p.get('seed', 3) + 77, 0.07, 2.5)
    img = over(img, rgb(p['cloud_mid']), np.clip((w - 0.58) * 3, 0, 1) * np.clip(t - 0.35, 0, 1) * 0.5)
    return np.clip(img, 0, 1)


def _mix(c0, c1, k):
    v = rgb(c0) * (1 - k) + rgb(c1) * k
    return '#%02x%02x%02x' % tuple(int(x * 255) for x in v)


def cloud_top(p):
    """Felhőtenger felülről: összefüggő, puha gomolyfelszín távlatban a láthatárig (nem különálló gömbök)."""
    from scipy.ndimage import map_coordinates
    N = 1024
    seed = p.get('seed', 3)
    big = fbm(150, 3, 400 + seed, shape=(N, N), tile=True)
    mid = fbm(46, 4, 410 + seed, shape=(N, N), tile=True)
    fine = fbm(14, 3, 420 + seed, shape=(N, N), tile=True)
    hz = 96.0
    d = np.clip((YY - hz) / (LH - hz), 0.004, 1.0)
    z = 1.0 / (d + 0.045)
    u = (XX - 200.0) * z * 0.62 + 300.0
    v = z * 210.0

    def smp(a, blur):
        if blur > 0:
            a = ndimage.gaussian_filter(a, blur, mode='wrap')
        vv = (N - 1) - np.abs(v % (2 * N - 2) - (N - 1))      # függőlegesen tükrözve (a zaj csak vízszintesen ér körbe)
        return map_coordinates(a, [vv, u % N], order=1, mode='wrap')
    near = np.clip((d - 0.10) / 0.35, 0, 1)
    hb = smp(big, 0)
    hm_ = smp(mid, 0) * near + smp(mid, 6) * (1 - near)
    hf = smp(fine, 0) * near + 0.5 * (1 - near)
    bl = lambda n: 1.0 - np.abs(2.0 * n - 1.0) ** 1.3       # gomolyos zaj: kerek tetők, keskeny völgyek
    h = bl(hb) * 0.42 + bl(hm_) * 0.38 + bl(hf) * 0.20 * near + hb * 0.25
    h = (h - h.min()) / (h.max() - h.min() + 1e-6)
    bil = h * h * (3 - 2 * h)                      # domború gomolyok, lágy völgyek
    hs = ndimage.gaussian_filter(bil, 1.2 * S)
    gy = ndimage.sobel(hs, axis=0) / 8.0
    gx_ = ndimage.sobel(hs, axis=1) / 8.0
    side = np.tanh((p['sun'][0] - XX) / 90.0)
    sh = 0.16 + bil * 0.70 - gy * (7.0 + 12.0 * d) * S - gx_ * side * (5.0 + 8.0 * d) * S
    sh = ndimage.gaussian_filter(np.clip(sh, 0, 1), 0.5 * S)
    col = ramp([(0, p['cloud_dark']), (0.42, p['cloud_mid']), (1, p['cloud_light'])], sh)
    haze = np.exp(-d * 5.5) * 0.85
    col = col * (1 - haze[..., None]) + rgb(p['sky'][-2][1]) * haze[..., None]
    edge = (YY - hz - 3.0 + (smp(mid, 3) - 0.5) * 9.0) / 5.0
    alpha = np.clip(edge, 0, 1) * (0.55 + 0.45 * np.clip(d * 6, 0, 1))
    return np.dstack([col.astype(np.float32), alpha.astype(np.float32)])


def aerial(p, bad):
    """A part felülről, ahogy emelkedünk: mezők, erdőfoltok, utak, a ház és a fa, a tenger."""
    cx = 232 + (fbm(90, 4, 301)[:, :1] - 0.5) * 110 + 14 * np.sin(YY / 23.0)
    elev = (cx - XX) / 55.0 + (fbm(38, 5, 302) - 0.5) * 1.3
    level = 0.55 if bad else 0.0
    land = np.clip((elev - level) * 9, 0, 1)
    depth = np.clip((level - elev) / 3.0, 0, 1)
    seac = ramp([(0, p['shallow']), (0.12, p['sea'][1][1]), (0.5, p['sea'][2][1]), (1, p['sea'][3][1])], depth)
    wv = np.sin(depth * 60 + (fbm(30, 3, 303) - 0.5) * 8)
    seac = seac * (1 + (np.clip(wv - 0.8, 0, 1) * 1.2 + (fbm(5, 3, 304, 0.4, 1.2) - 0.5) * 0.25)[..., None])
    foam = np.exp(-(depth * 60) ** 2) * (fbm(3, 2, 305) > 0.4)
    seac = over(seac, rgb(p['foam']), foam * 0.8)
    relief = ndimage.gaussian_filter(elev, 1.5 * S)
    lit = np.clip(0.55 + ndimage.sobel(relief, axis=1) / (8.0 * S) * 14 + (fbm(12, 4, 306) - 0.5) * 0.35, 0, 1)
    base = ramp(p['grass'], lit * 0.8 + 0.1)
    # mezők: elforgatott rács, táblánként más szín, barázdákkal
    u = (XX * 0.94 + YY * 0.34) / 24.0 + (fbm(60, 2, 307) - 0.5) * 0.8
    v = (-XX * 0.34 + YY * 0.94) / 17.0 + (fbm(60, 2, 308) - 0.5) * 0.8
    cid = np.floor(u) * 37.0 + np.floor(v) * 91.0
    hv = np.abs(np.sin(cid * 12.9898) * 43758.5453) % 1.0
    furrow = 0.5 + 0.5 * np.sin((u + v * np.where(hv > 0.5, 1.0, -1.0)) * 26.0)
    if bad:
        fcol = ramp([(0, '#4a3c2c'), (0.5, p['grass'][2][1]), (1, p['grass'][4][1])], hv)
    else:
        fcol = ramp([(0, p['grass'][1][1]), (0.35, p['grass'][3][1]), (0.6, '#c9b45a'), (0.8, p['grass'][2][1]), (1, '#8a6a44')], hv)
    fcol = fcol * (0.86 + 0.14 * furrow[..., None]) * (0.75 + 0.5 * lit[..., None])
    border = np.minimum(np.abs(u - np.round(u)), np.abs(v - np.round(v))) < 0.035
    fields = np.clip((fbm(50, 3, 309) - 0.38) * 6, 0, 1)
    landc = over(base, fcol, fields * 0.9)
    landc = over(landc, rgb(p['shadow']) * 0.5 + rgb(p['grass'][0][1]) * 0.5, border * fields * 0.7)
    # erdők: sötét, gömbölyded lombok
    fm = np.clip((fbm(26, 4, 310) - 0.58) * 9, 0, 1) * (1 - fields * 0.8)
    crown = fbm(2.2, 2, 311)
    fc = ramp(p['dead'] if bad else p['leaves'], np.clip(0.15 + crown * 0.75 + (lit - 0.5) * 0.4, 0, 1) * (0.7 if bad else 0.85))
    landc = over(landc, fc, fm)
    landc = over(landc, rgb(p['shadow']), np.clip(ndimage.shift(fm, (1.5 * S, -2 * S), order=1) - fm, 0, 1) * 0.45)
    # homokos part, utak
    beach = np.clip(1 - (elev - level) * 5, 0, 1) * land
    landc = over(landc, ramp(p['sand'], fbm(4, 2, 312)), beach * 0.9)
    for (a0, amp, per, ph) in ((118, 16, 60, 0.3), (60, 10, 45, 1.7)):
        ry = a0 + amp * np.sin(XX / per + ph) + (XX - 150) * 0.12
        landc = over(landc, ramp(p['sand'], np.array(0.8)) * 0.95, np.clip(1 - np.abs(YY - ry) / 0.9, 0, 1) * 0.85)
    rx = 150 + 10 * np.sin(YY / 40.0)
    landc = over(landc, ramp(p['sand'], np.array(0.8)) * 0.95, np.clip(1 - np.abs(XX - rx) / 0.8, 0, 1) * 0.8)
    img = over(seac, landc, land)
    # házak (a miénk a part közelében), a nagy fa, a partfal
    rng = np.random.default_rng(320)
    houses = [(196, 112, 5.0, True)] + [(float(rng.uniform(30, 185)), float(rng.uniform(20, 205)), float(rng.uniform(2.6, 3.8)), False) for _ in range(9 if bad else 26)]
    for (hx, hy, r, ours) in houses:
        if elev[int(np.clip(hy * S, 0, H - 1)), int(np.clip(hx * S, 0, W - 1))] < level + (0.0 if ours else 0.5):
            if not ours:
                continue
        img = over(img, rgb(p['shadow']), box(hx - r + 1.2, hy - r * 0.7 + 1.2, hx + r + 1.2, hy + r * 0.7 + 1.2) * 0.5)
        half = box(hx - r, hy - r * 0.7, hx + r, hy)
        img = over(img, rgb(p['roof'][1][1]) * (0.55 if (bad and ours) else 1.0), box(hx - r, hy - r * 0.7, hx + r, hy + r * 0.7))
        img = over(img, rgb(p['roof'][2][1]) * (0.55 if (bad and ours) else 1.0), half * 0.8)
        if ours and not bad:
            img = over(img, rgb('#33559f'), box(hx, hy - r * 0.6, hx + r * 0.8, hy - 0.4))
    tx, ty = 166.0, 110.0
    d = np.hypot(XX - tx, YY - ty)
    img = over(img, rgb(p['shadow']), np.clip((9.5 - np.hypot(XX - tx - 3, YY - ty - 3)) * S, 0, 1) * 0.45)
    if bad:
        img = over(img, rgb(p['bark'][1][1]), np.clip((1.6 - d) * S, 0, 1))
    else:
        img = over(img, ramp(p['leaves'], np.clip(0.75 - d / 16.0 + (crown - 0.5) * 0.6 + (XX - tx) * 0.03, 0, 1)), np.clip((8.5 + (crown - 0.5) * 4 - d) * S, 0, 1))
        wall = np.clip(1 - np.abs(elev - 0.10) * 14, 0, 1) * (np.abs(YY - 112) < 46)
        img = over(img, ramp(p['dike'], np.array(0.85)), wall)
        for (wx, wy) in ((300, 40), (318, 52), (336, 36)):      # szélkerekek a szigeten
            isl = np.clip((13 - np.hypot((XX - 318) * 0.6, YY - 44)) / 3.0, 0, 1)
            img = over(img, base * 0.9, isl * 0.5)
            img = over(img, rgb(p['shadow']), box(wx, wy, wx + 11, wy + 0.8) * 0.45)
            img = over(img, rgb(p['turbine']), np.clip((1.2 - np.hypot(XX - wx, YY - wy)) * S, 0, 1))
    # felhőárnyékok
    img = img * (1 - np.clip((fbm(70, 3, 330) - 0.55) * 3, 0, 1) * 0.28)[..., None]
    a = np.clip(YY / 28.0, 0, 1)        # felül lágyan tűnik elő
    return np.dstack([np.clip(img, 0, 1), a])


def paint_extra(out_dir, test_dir):
    for key, p in (('j', ALAP), ('r', HAMU)):
        ae = to_png(aerial(p, key == 'r'), 120, soft_alpha=True)
        ae.save(os.path.join(out_dir, 'emel_%s_felul.png' % key))
        ae.convert('RGB').save(os.path.join(test_dir, 'emel_%s_felul.png' % key))
        ct = to_png(cloud_top(p), 110, soft_alpha=True)
        ct.save(os.path.join(out_dir, 'emel_%s_teto.png' % key))
        bg = Image.new('RGBA', (W, H), (10, 16, 38, 255))
        Image.alpha_composite(bg, ct).convert('RGB').save(os.path.join(test_dir, 'emel_%s_teto.png' % key))
    print('kész emel', flush=True)


if __name__ == '__main__':
    out_dir, test_dir = sys.argv[1], sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(test_dir, exist_ok=True)
    for nm in (sys.argv[3:] or list(SC.keys()) + ['emel']):
        if nm == 'emel':
            paint_extra(out_dir, test_dir)
        else:
            paint(nm, out_dir, test_dir)
