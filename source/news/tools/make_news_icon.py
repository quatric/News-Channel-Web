#!/usr/bin/env python3
"""Build the Windows icon of the News Channel port from the channel's own
banner icon assets (icon.bin, extracted from the PAL WiiLink WAD).

The Wii Menu icon is a 170x96 layout: a green gradient plate, a green world
map, a darker stripe sheen and the white "News" wordmark.  The colours and
positions below come from icon.brlyt (pane vertex colours, material TEV
colours and translations):

    plate       170x96 at (0, 0)
    map          68x56 at (9, -11)   colour (0, 170, 0)
    stripe      170x96 at (0, 0)     colour (49, 108, 0) at 50% alpha
    logo        114x18 at (0, 25)    white

On a 4:3 Wii the 170x96 layout is squeezed to the 128x96 icon; do the same
here so the tile keeps the console's proportions.

    python tools/make_news_icon.py
    python tools/make_news_icon.py --tpl-dir pc/resources/icon --out-dir pc/resources
"""

import argparse
import math
import struct
import zlib
from pathlib import Path

# --- TPL decoding (same as tools/wad.py's extractor) -------------------------


def _expand3(v):
    return (v << 5) | (v << 2) | (v >> 1)


def _expand4(v):
    return (v << 4) | v


def _expand5(v):
    return (v << 3) | (v >> 2)


def _expand6(v):
    return (v << 2) | (v >> 4)


def _from_ia8(v):
    return (v & 0xFF, v & 0xFF, v & 0xFF, (v >> 8) & 0xFF)


def _from_rgb565(v):
    return (_expand5((v >> 11) & 0x1F), _expand6((v >> 5) & 0x3F),
            _expand5(v & 0x1F), 255)


def _from_rgb5a3(v):
    if v & 0x8000:
        return (_expand5((v >> 10) & 0x1F), _expand5((v >> 5) & 0x1F),
                _expand5(v & 0x1F), 255)
    return (_expand4((v >> 8) & 0xF), _expand4((v >> 4) & 0xF),
            _expand4(v & 0xF), _expand3((v >> 12) & 0x7))


_TILE = {0: (3, 3, 32), 1: (3, 2, 32), 2: (3, 2, 32), 3: (2, 2, 32),
         4: (2, 2, 32), 5: (2, 2, 32), 6: (2, 2, 64), 14: (3, 3, 32)}


def _be16(data, off):
    return (data[off] << 8) | data[off + 1]


def _texel(fmt, tile, x, y):
    if fmt == 0:  # I4, 8x8
        byte = tile[y * 4 + (x >> 1)]
        i = _expand4((byte & 0xF) if (x & 1) else (byte >> 4))
        return (i, i, i, i)
    if fmt == 1:  # I8, 8x4
        i = tile[y * 8 + x]
        return (i, i, i, i)
    if fmt == 2:  # IA4, 8x4
        byte = tile[y * 8 + x]
        i = _expand4(byte & 0xF)
        a = _expand4(byte >> 4)
        return (i, i, i, a)
    if fmt == 3:  # IA8, 4x4
        return _from_ia8(_be16(tile, (y * 4 + x) * 2))
    if fmt == 4:
        return _from_rgb565(_be16(tile, (y * 4 + x) * 2))
    if fmt == 5:
        return _from_rgb5a3(_be16(tile, (y * 4 + x) * 2))
    if fmt == 6:  # RGBA8, 4x4
        ar = (y * 4 + x) * 2
        return (tile[ar + 1], tile[32 + ar], tile[32 + ar + 1], tile[ar])
    raise ValueError("unsupported TPL texture format %d" % fmt)


def _decode_cmpr(data, width, height):
    out = bytearray(width * height * 4)
    tile = 0
    for ty in range(0, height, 8):
        for tx in range(0, width, 8):
            for sub in range(4):
                block = tile + sub * 8
                bx = tx + (sub & 1) * 4
                by = ty + (sub >> 1) * 4
                if bx >= width or by >= height:
                    continue
                c0 = _be16(data, block)
                c1 = _be16(data, block + 2)
                col = [_from_rgb565(c0), _from_rgb565(c1)]
                a = list(col[0][:3])
                b = list(col[1][:3])
                if c0 > c1:
                    c2 = tuple(((a[i] * 5 + b[i] * 3) >> 3) for i in range(3))
                    c3 = tuple(((a[i] * 3 + b[i] * 5) >> 3) for i in range(3))
                    col += [c2 + (255,), c3 + (255,)]
                else:
                    c2 = tuple(((a[i] + b[i]) >> 1) for i in range(3))
                    col += [c2 + (255,), c2 + (0,)]
                for y in range(4):
                    if by + y >= height:
                        continue
                    row = data[block + 4 + y]
                    for x in range(4):
                        if bx + x >= width:
                            continue
                        sel = (row >> (6 - x * 2)) & 3
                        o = ((by + y) * width + bx + x) * 4
                        out[o:o + 4] = bytes(col[sel])
            tile += 32
    return bytes(out)


def _decode(data, fmt, width, height):
    if fmt == 14:
        return _decode_cmpr(data, width, height)
    tx, ty, tb = _TILE[fmt]
    tw, th = 1 << tx, 1 << ty
    out = bytearray(width * height * 4)
    tile = 0
    for rely in range(0, height, th):
        for relx in range(0, width, tw):
            for y in range(th):
                if rely + y >= height:
                    continue
                for x in range(tw):
                    if relx + x >= width:
                        continue
                    px = _texel(fmt, data[tile:tile + tb], x, y)
                    o = ((rely + y) * width + relx + x) * 4
                    out[o:o + 4] = bytes(px)
            tile += tb
    return bytes(out)


class Tpl:
    def __init__(self, path):
        data = Path(path).read_bytes()
        magic, count, desc = struct.unpack_from(">III", data, 0)
        if magic != 0x0020AF30:
            raise ValueError("%s is not a TPL file" % path)
        tex_header, _clut_header = struct.unpack_from(">II", data, desc)
        self.height, self.width, fmt, data_off = struct.unpack_from(
            ">HHII", data, tex_header)
        self.rgba = _decode(data[data_off:], fmt, self.width, self.height)

    def alpha(self, u, v):
        """Bilinear alpha at u,v in [0, 1]."""
        x = u * (self.width - 1)
        y = v * (self.height - 1)
        x0 = int(x)
        y0 = int(y)
        x1 = min(x0 + 1, self.width - 1)
        y1 = min(y0 + 1, self.height - 1)
        fx = x - x0
        fy = y - y0
        i = self.rgba
        w = self.width
        a00 = i[(y0 * w + x0) * 4 + 3]
        a10 = i[(y0 * w + x1) * 4 + 3]
        a01 = i[(y1 * w + x0) * 4 + 3]
        a11 = i[(y1 * w + x1) * 4 + 3]
        return (a00 * (1 - fx) + a10 * fx) * (1 - fy) + \
               (a01 * (1 - fx) + a11 * fx) * fy


def _write_png(path, width, height, rgba):
    raw = b"".join(b"\x00" + bytes(rgba[y * width * 4:(y + 1) * width * 4])
                   for y in range(height))

    def chunk(kind, body):
        payload = kind + body
        return struct.pack(">I", len(body)) + payload + \
            struct.pack(">I", zlib.crc32(payload) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 9))
    png += chunk(b"IEND", b"")
    Path(path).write_bytes(png)


# --- the icon itself ---------------------------------------------------------

BASE_W, BASE_H = 1024, 768          # 8x the 128x96 icon
LAYOUT_W, LAYOUT_H = 170.0, 96.0    # icon.brlyt
SX = BASE_W / LAYOUT_W
SY = BASE_H / LAYOUT_H
CX, CY = BASE_W / 2, BASE_H / 2

# Pane vertex colours of bg_green (top-left, top-right, bottom-left, bottom-right).
PLATE_TL = (32, 160, 56)
PLATE_TR = (24, 72, 16)
PLATE_BL = (32, 112, 24)
PLATE_BR = (32, 56, 24)

MAP_RGB = (0, 170, 0)
STRIPE_RGB = (49, 108, 0)
STRIPE_ALPHA = 128 / 255.0


def _lerp(a, b, x):
    return a + (b - a) * x


def _blend(dst, off, r, g, b, a):
    """Straight-alpha "over" of src over the destination bytearray."""
    if a <= 0:
        return
    inv = 1.0 - a
    dst[off] = int(r * a + dst[off] * inv + 0.5)
    dst[off + 1] = int(g * a + dst[off + 1] * inv + 0.5)
    dst[off + 2] = int(b * a + dst[off + 2] * inv + 0.5)
    dst[off + 3] = int((a + dst[off + 3] / 255.0 * inv) * 255 + 0.5)


def _rounded_bounds(y, height, radius):
    if y < radius:
        dy = radius - (y + 0.5)
        dx = math.sqrt(max(0.0, radius * radius - dy * dy))
        left = int(radius - dx + 0.999)
    elif y >= height - radius:
        dy = radius - (height - y - 0.5)
        dx = math.sqrt(max(0.0, radius * radius - dy * dy))
        left = int(radius - dx + 0.999)
    else:
        left = 0
    right = BASE_W - 1 - left
    return left, right


def render_base(map_tpl, stripe_tpl, logo_tpl):
    img = bytearray(BASE_W * BASE_H * 4)
    radius = 30.0  # 3.75px at 128x96

    # The green plate: a bilinear gradient inside a rounded rectangle.
    for y in range(BASE_H):
        ty = y / (BASE_H - 1)
        left, right = _rounded_bounds(y, BASE_H, radius)
        if left > right:
            continue
        for x in range(left, right + 1):
            tx = x / (BASE_W - 1)
            r = _lerp(_lerp(PLATE_TL[0], PLATE_TR[0], tx),
                      _lerp(PLATE_BL[0], PLATE_BR[0], tx), ty)
            g = _lerp(_lerp(PLATE_TL[1], PLATE_TR[1], tx),
                      _lerp(PLATE_BL[1], PLATE_BR[1], tx), ty)
            b = _lerp(_lerp(PLATE_TL[2], PLATE_TR[2], tx),
                      _lerp(PLATE_BL[2], PLATE_BR[2], tx), ty)
            o = (y * BASE_W + x) * 4
            img[o] = int(r + 0.5)
            img[o + 1] = int(g + 0.5)
            img[o + 2] = int(b + 0.5)
            img[o + 3] = 255

    # The stripe sheen.  bg_green_stripe has a TexSRT of (1, 12): the 8x8
    # texture is stretched across the pane and repeated 12 times vertically,
    # which gives 2px bands every 8px on the 170x96 layout.
    for y in range(BASE_H):
        v = (y / BASE_H * 12.0) % 1.0
        left, right = _rounded_bounds(y, BASE_H, radius)
        for x in range(left, right + 1):
            u = x / BASE_W
            a = stripe_tpl.alpha(u, v) / 255.0 * STRIPE_ALPHA
            _blend(img, (y * BASE_W + x) * 4, *STRIPE_RGB, a)

    # The world map.
    map_center_x = CX + 9 * SX
    map_center_y = CY - 11 * SY
    map_w = map_tpl.width * SX
    map_h = map_tpl.height * SY
    x0 = int(map_center_x - map_w / 2 + 0.5)
    y0 = int(map_center_y - map_h / 2 + 0.5)
    for dy in range(int(map_h + 0.5)):
        v = dy / max(1.0, map_h - 1)
        y = y0 + dy
        if y < 0 or y >= BASE_H:
            continue
        for dx in range(int(map_w + 0.5)):
            x = x0 + dx
            if x < 0 or x >= BASE_W:
                continue
            u = dx / max(1.0, map_w - 1)
            a = map_tpl.alpha(u, v) / 255.0
            _blend(img, (y * BASE_W + x) * 4, *MAP_RGB, a)

    # The white "News" wordmark.
    logo_center_x = CX
    logo_center_y = CY + (21 + 4) * SY
    logo_w = logo_tpl.width * SX
    logo_h = logo_tpl.height * SY
    x0 = int(logo_center_x - logo_w / 2 + 0.5)
    y0 = int(logo_center_y - logo_h / 2 + 0.5)
    for dy in range(int(logo_h + 0.5)):
        v = dy / max(1.0, logo_h - 1)
        y = y0 + dy
        if y < 0 or y >= BASE_H:
            continue
        for dx in range(int(logo_w + 0.5)):
            x = x0 + dx
            if x < 0 or x >= BASE_W:
                continue
            u = dx / max(1.0, logo_w - 1)
            a = logo_tpl.alpha(u, v) / 255.0
            _blend(img, (y * BASE_W + x) * 4, 255, 255, 255, a)

    return img


def _area_resize(src, sw, sh, dw, dh):
    """Box-filter resize a straight-alpha RGBA bytearray."""
    out = bytearray(dw * dh * 4)
    for y in range(dh):
        sy0 = y * sh / dh
        sy1 = (y + 1) * sh / dh
        iy0 = int(math.floor(sy0))
        iy1 = int(math.ceil(sy1))
        for x in range(dw):
            sx0 = x * sw / dw
            sx1 = (x + 1) * sw / dw
            ix0 = int(math.floor(sx0))
            ix1 = int(math.ceil(sx1))
            r = g = b = a = 0.0
            weight = 0.0
            for yy in range(iy0, min(iy1, sh)):
                wy = min(sy1, yy + 1) - max(sy0, yy)
                if wy <= 0:
                    continue
                for xx in range(ix0, min(ix1, sw)):
                    wx = min(sx1, xx + 1) - max(sx0, xx)
                    if wx <= 0:
                        continue
                    w = wx * wy
                    o = (yy * sw + xx) * 4
                    r += src[o] * w
                    g += src[o + 1] * w
                    b += src[o + 2] * w
                    a += src[o + 3] * w
                    weight += w
            o = (y * dw + x) * 4
            if weight > 0:
                out[o] = int(r / weight + 0.5)
                out[o + 1] = int(g / weight + 0.5)
                out[o + 2] = int(b / weight + 0.5)
                out[o + 3] = int(a / weight + 0.5)
    return out


def square_image(art, aw, ah, size):
    """Centre the 4:3 art in a square, transparent around it."""
    out = bytearray(size * size * 4)
    y0 = (size - ah) // 2
    for y in range(ah):
        src = (y * aw) * 4
        dst = ((y0 + y) * size + (size - aw) // 2) * 4
        out[dst:dst + aw * 4] = art[src:src + aw * 4]
    return out


def write_ico(path, images):
    """images: list of (size, RGBA bytearray), each already square."""
    header = struct.pack("<HHH", 0, 1, len(images))
    entries = []
    payloads = []
    offset = 6 + 16 * len(images)
    for size, rgba in images:
        mask_stride = ((size + 31) // 32) * 4
        mask = bytearray(mask_stride * size)
        pixels = bytearray(size * size * 4)
        for y in range(size):
            for x in range(size):
                o = (y * size + x) * 4
                a = rgba[o + 3]
                if a == 0:
                    mask[(size - 1 - y) * mask_stride + (x >> 3)] |= 1 << (7 - (x & 7))
                d = ((size - 1 - y) * size + x) * 4
                pixels[d] = rgba[o + 2]
                pixels[d + 1] = rgba[o + 1]
                pixels[d + 2] = rgba[o]
                pixels[d + 3] = a
        bmp = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0,
                          len(pixels) + len(mask), 0, 0, 0, 0) + pixels + mask
        entries.append(struct.pack("<BBBBHHII", 0 if size == 256 else size,
                                   0 if size == 256 else size, 0, 0, 1, 32,
                                   len(bmp), offset))
        payloads.append(bmp)
        offset += len(bmp)
    Path(path).write_bytes(header + b"".join(entries) + b"".join(payloads))


def main():
    repo = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tpl-dir", type=Path,
                        default=repo / "pc" / "resources" / "icon")
    parser.add_argument("--out-dir", type=Path,
                        default=repo / "pc" / "resources")
    args = parser.parse_args()

    map_tpl = Tpl(args.tpl_dir / "icon_map_eurasia2.tpl")
    stripe_tpl = Tpl(args.tpl_dir / "stripe.tpl")
    logo_tpl = Tpl(args.tpl_dir / "icon_news_logoENG.tpl")

    base = render_base(map_tpl, stripe_tpl, logo_tpl)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    sizes = [16, 24, 32, 48, 64, 128, 256]
    images = []
    preview = None
    for size in sizes:
        aw, ah = size, size * 3 // 4
        art = _area_resize(base, BASE_W, BASE_H, aw, ah)
        if size == 256:
            preview = art
        images.append((size, square_image(art, aw, ah, size)))

    _write_png(args.out_dir / "newschannel.png", 256, 192, preview)
    write_ico(args.out_dir / "newschannel.ico", images)
    print("wrote %s and %s" % (args.out_dir / "newschannel.ico",
                               args.out_dir / "newschannel.png"))


if __name__ == "__main__":
    main()
