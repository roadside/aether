#!/usr/bin/env python3
"""Stílusminta a valódi fotókhoz: ugyanaz a kép háromféleképpen egymás mellett.

  A  eredeti fotó
  B  enyhe: csak a játék színvilágához hangolva (kicsit hűvösebb árnyék, melegebb fény) és finom szemcse
  C  festett-pixeles: a Föld és a zárókép pixelrácsa (itt 3 képpont = 1 „játékpixel”), kevés szín,
     rendezett pontozás (ugyanaz a Bayer-minta, mint a záróképeken)

Csak Pillow kell hozzá. A fotó fájlja nem változik; a játékban ugyanezt egy árnyaló (shader) végezné
megjelenítéskor. Használat:
  python tools/foto_minta.py KI.png foto1.jpg [foto2.jpg ...]
"""
import sys
from PIL import Image, ImageChops, ImageEnhance, ImageFilter

W, H = 640, 400
BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5]


def fit(im):
    im = im.convert('RGB')
    k = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * k) + 1, round(im.height * k) + 1), Image.LANCZOS)
    x, y = (im.width - W) // 2, (im.height - H) // 2
    return im.crop((x, y, x + W, y + H))


def grade(im, amt=1.0):
    """A játék színvilága: az árnyék a sötétkék háttér felé hűl, a fény enyhén melegszik."""
    r, g, b = im.split()
    lut_r = [min(255, round(v + amt * (-10 + 22 * (v / 255.0)))) for v in range(256)]
    lut_g = [min(255, round(v + amt * (-4 + 10 * (v / 255.0)))) for v in range(256)]
    lut_b = [max(0, min(255, round(v + amt * (16 - 30 * (v / 255.0))))) for v in range(256)]
    im = Image.merge('RGB', (r.point(lut_r), g.point(lut_g), b.point(lut_b)))
    return ImageEnhance.Color(im).enhance(1.0 + 0.12 * amt)


def bayer(size, strength):
    t = Image.new('L', (4, 4))
    t.putdata([round(128 + (v / 16.0 - 0.47) * strength) for v in BAYER])
    out = Image.new('L', size)
    for y in range(0, size[1], 4):
        for x in range(0, size[0], 4):
            out.paste(t, (x, y))
    return Image.merge('RGB', (out, out, out))


def soft(im):
    g = grade(im, 0.7)
    return ImageChops.add(g, bayer(g.size, 10), 1.0, -128)


def pixel(im, px=3, colors=96):
    small = grade(im, 1.0).filter(ImageFilter.MedianFilter(3)).resize((W // px, H // px), Image.BOX)
    small = ImageEnhance.Contrast(small).enhance(1.08)
    small = ImageChops.add(small, bayer(small.size, 11), 1.0, -128)
    q = small.quantize(colors=colors, method=Image.MEDIANCUT, dither=Image.NONE).convert('RGB')
    return q.resize((small.width * px, small.height * px), Image.NEAREST).crop((0, 0, W, H))


def main():
    out, files = sys.argv[1], sys.argv[2:]
    gap = 12
    sheet = Image.new('RGB', (3 * W + 4 * gap, len(files) * (H + gap) + gap), (10, 14, 28))
    for i, f in enumerate(files):
        im = fit(Image.open(f))
        for j, v in enumerate((im, soft(im), pixel(im))):
            sheet.paste(v, (gap + j * (W + gap), gap + i * (H + gap)))
    sheet.save(out)
    print('kész', out)


if __name__ == '__main__':
    main()
