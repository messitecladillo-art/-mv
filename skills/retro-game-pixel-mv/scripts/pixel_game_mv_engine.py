#!/usr/bin/env python3
"""
Dual-Grid Procedural Retro-Game Pixel MV Engine
Renders crisp zero-drift pixel narrative MVs from a declarative storyboard JSON:
  - World Grid: 320x180 (integer NEAREST scaled 6x->1080p or 4x->720p) with Bayer 2x2 dithered skies
  - UI Grid:    640x360 (integer NEAREST scaled 3x->1080p or 2x->720p) with 1-bit crisp CJK pixel typography
  - 10 reusable retro-game scene archetypes + 16x22 dark-outlined chibi sprites + JRPG typewriter lyric box
  - 6 retro transitions (hard_cut, white_flash, pixel_dissolve, mosaic_blur, crossfade, vertical_pan)
"""
import argparse
import json
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

WW, WH = 320, 180
UW, UH = 640, 360

PALETTES = {
    "arcade_night": {
        "sky_top": (14, 13, 38), "sky_bot": (44, 28, 82),
        "far_bld": (26, 20, 56), "mid_bld": (38, 28, 72),
        "win_lit": (255, 212, 102), "road": (32, 30, 50),
        "accent": (255, 92, 147), "neon2": (76, 224, 210),
    },
    "mono_flashback": {
        "sky_top": (18, 22, 34), "sky_bot": (40, 46, 62),
        "far_bld": (30, 35, 48), "mid_bld": (46, 52, 68),
        "win_lit": (132, 148, 172), "road": (34, 38, 48),
        "accent": (150, 165, 190), "neon2": (118, 134, 158),
    },
    "mario_day": {
        "sky_top": (92, 168, 246), "sky_bot": (156, 214, 255),
        "hill1": (58, 178, 74), "hill2": (38, 138, 56),
        "brick": (200, 106, 44), "brick_dk": (122, 56, 18),
        "qblock": (248, 188, 40), "accent": (255, 92, 147),
    },
    "wonderland_dusk": {
        "sky_top": (18, 14, 48), "sky_bot": (54, 24, 92),
        "far_bld": (28, 18, 62), "mid_bld": (42, 24, 78),
        "win_lit": (255, 204, 92), "road": (34, 24, 56),
        "accent": (232, 72, 120), "neon2": (67, 217, 232),
    },
}

BAYER2 = np.array([[0, 2], [3, 1]], dtype=np.float32) / 4.0


def hex_rgb(s, default=(255, 255, 255)):
    if not s:
        return default
    if isinstance(s, (tuple, list)):
        return tuple(int(v) for v in s[:3])
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def desat_rgb(c, amt=0.72):
    g = int(0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2])
    return tuple(int(c[i] * (1.0 - amt) + g * amt) for i in range(3))


class FontBank:
    """Loads crisp 1-bit pixel CJK fonts (preferring Zpix/FusionPixel, falling back to Windows SimSun bitmap glyphs)."""
    def __init__(self, custom_font=None):
        candidates = []
        if custom_font and os.path.isfile(custom_font):
            candidates.append(custom_font)
        skill_res = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "resources")
        for fn in ["fusion-pixel-12px-monospaced-zh_hans.ttf", "zpix.ttf", "unifont.ttf"]:
            p = os.path.join(skill_res, fn)
            if os.path.isfile(p):
                candidates.append(p)
        for p in [r"C:\Windows\Fonts\simsun.ttc", r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\msyh.ttc"]:
            if os.path.isfile(p):
                candidates.append(p)
        self.cjk_path = candidates[0] if candidates else None
        self.mono_path = r"C:\Windows\Fonts\consolab.ttf" if os.path.isfile(r"C:\Windows\Fonts\consolab.ttf") else self.cjk_path
        self._cache = {}

    def get(self, size: int, mono: bool = False):
        key = (size, mono)
        if key not in self._cache:
            path = self.mono_path if mono else self.cjk_path
            try:
                self._cache[key] = ImageFont.truetype(path, size) if path else ImageFont.load_default()
            except Exception:
                self._cache[key] = ImageFont.load_default()
        return self._cache[key]


def draw_pixel_text(img: Image.Image, xy, text: str, font, fill=(255, 255, 255), outline=None, anchor="lt"):
    """Draws zero-AA 1-bit pixel text onto an RGBA/RGB PIL image with optional crisp 1px pixel outline."""
    if not text:
        return (0, 0)
    tmp = Image.new("1", (1, 1))
    td = ImageDraw.Draw(tmp)
    td.fontmode = "1"
    bbox = td.textbbox((0, 0), text, font=font)
    tw, th = max(1, bbox[2] - bbox[0] + 4), max(1, bbox[3] - bbox[1] + 4)
    mask = Image.new("1", (tw, th), 0)
    md = ImageDraw.Draw(mask)
    md.fontmode = "1"
    md.text((-bbox[0] + 1, -bbox[1] + 1), text, font=font, fill=1)
    m_l = mask.convert("L")

    x, y = int(xy[0]), int(xy[1])
    if anchor == "mt":
        x -= tw // 2
    elif anchor == "mm":
        x -= tw // 2
        y -= th // 2
    elif anchor == "rt":
        x -= tw

    if outline is not None:
        oc = outline if len(outline) == 4 else (*outline, 255)
        for ox, oy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            img.paste(oc, (x + ox, y + oy), m_l)
    fc = fill if len(fill) == 4 else (*fill, 255)
    img.paste(fc, (x, y), m_l)
    return (tw, th)


def make_bayer_sky(w: int, h: int, c_top, c_bot, bands: int = 5) -> np.ndarray:
    """Generates a retro 16-bit Bayer 2x2 ordered-dithered sky array (H, W, 3) uint8."""
    y = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    bayer = np.tile(BAYER2, (h // 2 + 1, w // 2 + 1))[:h, :w]
    pos = y * (bands - 1)
    idx0 = np.floor(pos).astype(np.int32)
    frac = pos - idx0
    idx = np.clip(idx0 + (frac > bayer).astype(np.int32), 0, bands - 1)
    t = idx.astype(np.float32) / max(1, bands - 1)
    top = np.array(c_top, dtype=np.float32)
    bot = np.array(c_bot, dtype=np.float32)
    rgb = top[None, None, :] * (1.0 - t[:, :, None]) + bot[None, None, :] * t[:, :, None]
    return np.clip(rgb, 0, 255).astype(np.uint8)


def draw_pixel_heart(draw: ImageDraw.ImageDraw, cx: int, cy: int, scale: int = 1, fill=(255, 92, 147), outline=(34, 26, 32), broken: bool = False):
    pattern = [
        "01100110",
        "11111111",
        "11111111",
        "11111111",
        "01111110",
        "00111100",
        "00011000",
    ]
    ox = cx - 4 * scale
    oy = cy - 3 * scale
    for r, row in enumerate(pattern):
        for c, ch in enumerate(row):
            if ch != "1":
                continue
            dx = -scale if (broken and c < 4) else (scale if (broken and c >= 4) else 0)
            if broken and ((r == 2 and c == 4) or (r == 4 and c == 3)):
                continue
            x0, y0 = ox + c * scale + dx, oy + r * scale
            if outline:
                draw.rectangle([x0 - 1, y0 - 1, x0 + scale, y0 + scale], fill=outline)
    for r, row in enumerate(pattern):
        for c, ch in enumerate(row):
            if ch != "1":
                continue
            dx = -scale if (broken and c < 4) else (scale if (broken and c >= 4) else 0)
            if broken and ((r == 2 and c == 4) or (r == 4 and c == 3)):
                continue
            x0, y0 = ox + c * scale + dx, oy + r * scale
            col = (255, 160, 192) if (r == 1 and c in (1, 2)) else fill
            draw.rectangle([x0, y0, x0 + scale - 1, y0 + scale - 1], fill=col)


def draw_chibi(img: Image.Image, x: int, foot_y: int, char_cfg: dict, scale: int = 1, facing: int = 1,
               pose: str = "idle", phase: float = 0.0, mono: bool = False, umbrella: bool = False):
    """Draws a crisp dark-outlined 16x22 chibi sprite with walk/run/jump/happy/sad/back poses."""
    sw, sh = 16, 22
    spr = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    px = spr.load()

    def col(k, default):
        c = hex_rgb(char_cfg.get(k), default)
        return desat_rgb(c, 0.78) if mono else c

    out = (34, 26, 32, 255)
    hair = (*col("hair", (38, 24, 22)), 255)
    skin = (*col("skin", (245, 199, 163)), 255)
    blush = (232, 130, 138, 255) if not mono else (140, 145, 160, 255)
    shirt = (*col("shirt", (61, 90, 128)), 255)
    pants = (*col("pants", (37, 41, 54)), 255)
    shoes = (*col("shoes", (242, 236, 228)), 255)
    acc = (*col("accessory", (255, 107, 139)), 255) if char_cfg.get("accessory") else None
    long_hair = bool(char_cfg.get("long_hair", False))

    def rect(x0, y0, x1, y1, c):
        for yy in range(max(0, y0), min(sh, y1 + 1)):
            for xx in range(max(0, x0), min(sw, x1 + 1)):
                px[xx, yy] = c

    bob = 1 if (pose in ("idle", "walk", "run") and int(phase * 4) % 2 == 1) else 0
    step = int(phase * 8) % 4 if pose in ("walk", "run") else 0
    leg_l = -1 if step == 1 else (1 if step == 3 else 0)
    leg_r = 1 if step == 1 else (-1 if step == 3 else 0)
    if pose == "jump":
        leg_l, leg_r = -1, 1

    # Long hair back layer
    if long_hair:
        rect(3, 5 + bob, 12, 15 + bob, hair)

    # Head base
    rect(4, 3 + bob, 11, 10 + bob, skin)
    # Hair cap + bangs
    rect(4, 2 + bob, 11, 5 + bob, hair)
    rect(3, 4 + bob, 4, 8 + bob, hair)
    rect(11, 4 + bob, 12, 8 + bob, hair)
    if acc:
        rect(10, 4 + bob, 11, 5 + bob, acc)

    # Face (unless back view)
    if pose == "back":
        rect(4, 3 + bob, 11, 10 + bob, hair)
    else:
        if pose == "happy":
            px[6, 7 + bob] = out; px[9, 7 + bob] = out
            px[5, 8 + bob] = blush; px[10, 8 + bob] = blush
        elif pose == "sad":
            px[6, 8 + bob] = out; px[9, 8 + bob] = out
            px[7, 9 + bob] = (110, 175, 240, 255)
        else:
            px[6, 7 + bob] = out; px[9, 7 + bob] = out
            px[5, 8 + bob] = blush; px[10, 8 + bob] = blush

    # Torso / dress
    if long_hair and pants == shirt:
        rect(5, 11 + bob, 10, 17 + bob, shirt)
        rect(4, 15 + bob, 11, 18 + bob, shirt)
    else:
        rect(5, 11 + bob, 10, 15 + bob, shirt)
        rect(5, 16 + bob, 10, 18 + bob, pants)

    # Arms
    if pose == "happy":
        rect(3, 9 + bob, 4, 12 + bob, skin)
        rect(11, 9 + bob, 12, 12 + bob, skin)
    elif pose == "back":
        rect(3, 10 + bob, 4, 13 + bob, skin)
        rect(11, 10 + bob, 12, 13 + bob, skin)
    else:
        rect(4, 12 + bob, 4, 15 + bob, skin)
        rect(11, 12 + bob, 11, 15 + bob, skin)

    # Legs / shoes
    rect(5 + leg_l, 19, 6 + leg_l, 20, shoes)
    rect(9 + leg_r, 19, 10 + leg_r, 20, shoes)

    # Automatic crisp 1px dark outline around non-transparent silhouette
    arr = np.array(spr)
    alpha = arr[:, :, 3] > 0
    outline_mask = np.zeros_like(alpha)
    for dy, dx in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
        shifted = np.zeros_like(alpha)
        sy0, sy1 = max(0, dy), min(sh, sh + dy)
        sx0, sx1 = max(0, dx), min(sw, sw + dx)
        shifted[sy0:sy1, sx0:sx1] = alpha[sy0 - dy:sy1 - dy, sx0 - dx:sx1 - dx]
        outline_mask |= shifted
    border = outline_mask & (~alpha)
    arr[border] = out
    spr = Image.fromarray(arr, "RGBA")

    if facing < 0:
        spr = spr.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if scale != 1:
        spr = spr.resize((sw * scale, sh * scale), Image.Resampling.NEAREST)

    paste_x = int(x - (sw * scale) // 2)
    paste_y = int(foot_y - sh * scale)
    img.paste(spr, (paste_x, paste_y), spr)

    # Optional signature yellow umbrella above sprite
    if umbrella:
        d = ImageDraw.Draw(img)
        ux = int(x)
        uy = int(paste_y - 3 * scale)
        r = 12 * scale
        u_col = (245, 206, 56) if not mono else (130, 138, 154)
        d.line([(ux, paste_y + 10 * scale), (ux, uy)], fill=(50, 42, 46), width=max(1, scale))
        d.pieslice([ux - r, uy - r // 2, ux + r, uy + r], 180, 360, fill=u_col, outline=(34, 26, 32))


def draw_pixel_note(img: Image.Image, cx: int, cy: int, fill=(232, 74, 127)):
    """Crisp 9x11 pixel eighth-note icon (zero font dependency)."""
    d = ImageDraw.Draw(img)
    c = (*fill[:3], 255) if img.mode == "RGBA" else fill[:3]
    d.rectangle([cx + 1, cy - 5, cx + 2, cy + 3], fill=c)
    d.rectangle([cx + 2, cy - 5, cx + 5, cy - 3], fill=c)
    d.rectangle([cx + 4, cy - 3, cx + 5, cy - 1], fill=c)
    d.rectangle([cx - 3, cy + 1, cx + 1, cy + 4], fill=c)


def draw_pixel_play(img: Image.Image, x: int, y: int, h: int = 10, fill=(255, 255, 255)):
    """Crisp pixel right-pointing play triangle."""
    d = ImageDraw.Draw(img)
    c = (*fill[:3], 255) if img.mode == "RGBA" else fill[:3]
    half = h // 2
    for row in range(h):
        w = max(1, half + 1 - abs(row - half))
        d.line([(x, y + row), (x + w, y + row)], fill=c)


def draw_bubble(ui: Image.Image, cx: int, cy: int, text: str, fonts: FontBank):
    if not text:
        return
    d = ImageDraw.Draw(ui)
    f = fonts.get(12)
    is_icon = text in ("♥", "💔", "♪")
    bw = 28 if is_icon else max(26, len(text) * 12 + 14)
    bh = 20
    x0, y0 = int(cx - bw // 2), int(cy - bh)
    d.rectangle([x0, y0, x0 + bw, y0 + bh], fill=(248, 244, 240, 248), outline=(34, 26, 32, 255), width=2)
    d.polygon([(cx - 4, y0 + bh), (cx + 4, y0 + bh), (cx, y0 + bh + 5)], fill=(248, 244, 240, 248))
    if text == "♥":
        draw_pixel_heart(d, cx, y0 + bh // 2, scale=1, fill=(232, 72, 120), outline=None)
    elif text == "💔":
        draw_pixel_heart(d, cx, y0 + bh // 2, scale=1, fill=(210, 66, 110), outline=None, broken=True)
    elif text == "♪":
        draw_pixel_note(ui, cx, y0 + bh // 2, fill=(38, 28, 36))
    else:
        draw_pixel_text(ui, (cx, y0 + bh // 2), text, f, fill=(38, 28, 36), anchor="mm")


def draw_jrpg_lyric_box(ui: Image.Image, text: str, reveal_ratio: float, t: float, fonts: FontBank, theme: str = "parchment"):
    if not text:
        return
    n_chars = max(1, int(math.ceil(len(text) * min(1.0, max(0.05, reveal_ratio)))))
    vis = text[:n_chars]
    f = fonts.get(16)
    tmp = Image.new("1", (1, 1))
    td = ImageDraw.Draw(tmp); td.fontmode = "1"
    bb = td.textbbox((0, 0), text, font=f)
    full_w = bb[2] - bb[0]
    bw = max(220, min(500, full_w + 58))
    bh = 28
    x0 = (UW - bw) // 2
    y0 = int(UH * 0.875)
    d = ImageDraw.Draw(ui)
    if theme == "classic_blue":
        outer, mid, hi, bg, txt_col, icon_col = (12, 18, 44, 255), (220, 232, 255, 255), (120, 165, 245, 255), (20, 34, 84, 238), (248, 250, 255), (255, 210, 90)
    else:
        outer, mid, hi, bg, txt_col, icon_col = (74, 42, 14, 255), (162, 93, 26, 255), (255, 244, 214, 255), (226, 208, 168, 248), (44, 26, 16), (232, 74, 127)
    d.rectangle([x0 - 2, y0 - 2, x0 + bw + 2, y0 + bh + 2], fill=outer)
    d.rectangle([x0, y0, x0 + bw, y0 + bh], fill=mid)
    d.rectangle([x0 + 2, y0 + 2, x0 + bw - 2, y0 + bh - 2], fill=hi)
    d.rectangle([x0 + 3, y0 + 3, x0 + bw - 3, y0 + bh - 3], fill=bg)
    draw_pixel_note(ui, x0 + 13, y0 + bh // 2, fill=icon_col)
    draw_pixel_text(ui, (x0 + 26, y0 + 6), vis, f, fill=txt_col, anchor="lt")
    if int(t * 2.5) % 2 == 0:
        draw_pixel_heart(d, x0 + bw - 13, y0 + bh // 2 + 2, scale=1, fill=icon_col, outline=None)


def draw_achievement_toast(ui: Image.Image, ach: dict, local_t: float, fonts: FontBank):
    show_t = float(ach.get("show_t", 0.5))
    if local_t < show_t:
        return
    dt = local_t - show_t
    slide = min(1.0, dt / 0.35)
    bw, bh = 250, 38
    x0 = (UW - bw) // 2
    y0 = int(-bh + slide * (bh + 10))
    d = ImageDraw.Draw(ui)
    d.rectangle([x0, y0, x0 + bw, y0 + bh], fill=(28, 26, 52, 240), outline=(90, 86, 130, 255))
    d.rectangle([x0, y0, x0 + bw, y0 + 3], fill=(244, 200, 74, 255))
    # Gold pixel trophy icon
    d.rectangle([x0 + 10, y0 + 10, x0 + 26, y0 + 22], fill=(244, 200, 74, 255))
    d.rectangle([x0 + 15, y0 + 22, x0 + 21, y0 + 29], fill=(214, 160, 44, 255))
    d.rectangle([x0 + 12, y0 + 29, x0 + 24, y0 + 32], fill=(244, 200, 74, 255))
    draw_pixel_text(ui, (x0 + 36, y0 + 6), ach.get("title", "成就解锁"), fonts.get(12), fill=(244, 200, 74))
    draw_pixel_text(ui, (x0 + bw - 10, y0 + 6), ach.get("points", "+100"), fonts.get(12, mono=True), fill=(116, 224, 255), anchor="rt")
    draw_pixel_text(ui, (x0 + 36, y0 + 21), ach.get("desc", ""), fonts.get(12), fill=(242, 244, 255))


# ---------------- 10 REUSABLE RETRO-GAME SCENE ARCHETYPES ----------------

def render_arcade_boot(world: Image.Image, ui: Image.Image, local_t: float, dur: float, params: dict, chars: dict, fonts: FontBank):
    d = ImageDraw.Draw(world)
    d.rectangle([0, 0, WW, WH], fill=(10, 10, 24))
    coin_t = float(params.get("coin_drop_t", 1.1))
    accent = hex_rgb(params.get("accent"), (255, 92, 147))
    # Twinkling background stars
    rng = np.random.RandomState(42)
    for _ in range(32):
        sx, sy = int(rng.randint(8, WW - 8)), int(rng.randint(8, WH - 8))
        if (sx + int(local_t * 3)) % 3 != 0:
            d.point((sx, sy), fill=(110, 105, 160))
    draw_pixel_heart(d, WW // 2, 54, scale=2, fill=accent)
    draw_pixel_text(ui, (UW // 2, 175), params.get("title", "双人模式"), fonts.get(40), fill=accent, outline=(255, 220, 236), anchor="mm")
    if local_t < coin_t:
        if int(local_t * 3) % 2 == 0:
            draw_pixel_text(ui, (UW // 2, 228), "INSERT COIN", fonts.get(16, mono=True), fill=(245, 208, 86), anchor="mm")
        # Falling pixel coin
        if local_t > coin_t - 0.55:
            p = (local_t - (coin_t - 0.55)) / 0.55
            cy = int(115 + p * 44)
            d.ellipse([WW // 2 - 4, cy - 4, WW // 2 + 4, cy + 4], fill=(255, 212, 68), outline=(140, 88, 16))
        d.rectangle([WW // 2 - 4, 158, WW // 2 + 4, 168], fill=(90, 96, 120), outline=(40, 42, 60))
    else:
        draw_pixel_text(ui, (UW - 18, 12), "CREDIT 01", fonts.get(14, mono=True), fill=(240, 240, 255), anchor="rt")
        if int(local_t * 4) % 2 == 0:
            draw_pixel_text(ui, (UW // 2, 228), params.get("subtitle", "PRESS START"), fonts.get(16, mono=True), fill=(112, 235, 220), anchor="mm")
        # White flash right on coin drop
        flash_dt = local_t - coin_t
        if 0.0 <= flash_dt < 0.35:
            alpha = int((1.0 - flash_dt / 0.35) * 210)
            ov = Image.new("RGBA", (UW, UH), (255, 255, 255, alpha))
            ui.alpha_composite(ov)


def draw_night_street_bg(world: Image.Image, ui: Image.Image, scroll_x: float, pal_name: str, signs, rain: bool, local_t: float, fonts: FontBank, y_offset: int = 0):
    pal = PALETTES.get(pal_name, PALETTES["arcade_night"])
    sky = make_bayer_sky(WW, WH, pal["sky_top"], pal["sky_bot"], bands=5)
    world.paste(Image.fromarray(sky), (0, y_offset))
    d = ImageDraw.Draw(world)
    # Far skyline (0.3x parallax)
    for i in range(18):
        bx = int((i * 28 - scroll_x * 0.3) % (WW + 56)) - 28
        bh = 48 + (i * 23) % 52
        d.rectangle([bx, WH - 34 - bh + y_offset, bx + 22, WH - 34 + y_offset], fill=pal["far_bld"])
        for wy in range(WH - 30 - bh, WH - 40, 7):
            for wx in range(bx + 3, bx + 19, 6):
                if (wx * 7 + wy * 3 + i) % 5 == 0:
                    d.rectangle([wx, wy + y_offset, wx + 2, wy + 3 + y_offset], fill=pal["win_lit"])
    # Mid shops (1.0x parallax)
    shop_w = 96
    for i in range(5):
        sx = int((i * shop_w - scroll_x) % (shop_w * 5)) - shop_w
        sy = WH - 84 + y_offset
        d.rectangle([sx + 4, sy, sx + shop_w - 6, WH - 30 + y_offset], fill=pal["mid_bld"], outline=(20, 16, 36))
        # Shopfront window
        d.rectangle([sx + 12, sy + 20, sx + shop_w - 14, WH - 34 + y_offset], fill=(22, 24, 44))
        for k in range(4):
            c = pal["accent"] if k % 2 == 0 else pal["neon2"]
            d.rectangle([sx + 16 + k * 16, sy + 26, sx + 26 + k * 16, sy + 38], fill=c)
        if signs:
            label = signs[i % len(signs)]
            ux = int((sx + shop_w // 2) * 2)
            uy = int((sy + 8) * 2)
            if 10 < ux < UW - 10 and 0 < uy < UH - 40:
                draw_pixel_text(ui, (ux, uy), label, fonts.get(12), fill=pal["win_lit"], outline=(20, 14, 34), anchor="mm")
    # Sidewalk & road
    d.rectangle([0, WH - 32 + y_offset, WW, WH + y_offset], fill=pal["road"])
    d.line([(0, WH - 32 + y_offset), (WW, WH - 32 + y_offset)], fill=(70, 68, 98))
    # Rain streaks
    if rain:
        for i in range(48):
            rx = (i * 37 + int(local_t * 95)) % WW
            ry = (i * 53 + int(local_t * 210)) % WH
            d.line([(rx, ry), (rx - 2, ry + 5)], fill=(140, 175, 225))


def render_comic_panels(world: Image.Image, ui: Image.Image, local_t: float, dur: float, params: dict, chars: dict, fonts: FontBank):
    p2_t = float(params.get("panel2_t", 0.9))
    p3_t = float(params.get("panel3_t", 1.8))
    # Base panel 1 (top half): night street
    draw_night_street_bg(world, ui, scroll_x=local_t * 14, pal_name="arcade_night", signs=params.get("shop_signs", ["花店", "唱片行"]), rain=True, local_t=local_t, fonts=fonts, y_offset=-44)
    d = ImageDraw.Draw(world)
    # Bottom half mask
    d.rectangle([0, 74, WW, WH], fill=(242, 234, 218))
    # Clear any Panel-1 UI text bleeding into bottom panels
    ImageDraw.Draw(ui).rectangle([0, 144, UW, UH], fill=(0, 0, 0, 0))
    # Panel 2 (bottom-left): close-up portrait + speedlines
    if local_t >= p2_t:
        d.rectangle([4, 78, 156, WH - 4], fill=(20, 20, 44))
        for ang in range(0, 360, 18):
            rad = math.radians(ang + local_t * 25)
            d.line([(80 + int(math.cos(rad) * 28), 126 + int(math.sin(rad) * 20)),
                    (80 + int(math.cos(rad) * 78), 126 + int(math.sin(rad) * 52))], fill=(54, 62, 102))
        draw_chibi(world, 80, 168, chars["p1"], scale=3, pose="sad" if local_t < p3_t else "idle", phase=local_t)
    # Crisp cream comic gutters on UI layer FIRST so onomatopoeia can break across the gutter
    ud = ImageDraw.Draw(ui)
    ud.rectangle([0, 144, UW, 154], fill=(244, 238, 226, 255))
    ud.rectangle([315, 148, 325, UH], fill=(244, 238, 226, 255))
    # Panel 3 (bottom-right): cracking heart OR "2P 加入?" prompt
    if local_t >= p3_t:
        d.rectangle([164, 78, WW - 4, WH - 4], fill=(38, 22, 48))
        mode = params.get("icon_mode", "broken_heart")
        if mode == "prompt_2p":
            d.rectangle([176, 112, WW - 16, 132], fill=(232, 72, 120))
            draw_pixel_text(ui, (480, 244), params.get("prompt_text", "2P 加入?"), fonts.get(22), fill=(255, 255, 255), outline=(28, 18, 42), anchor="mm")
        else:
            broken = (local_t - p3_t) > 0.35
            draw_pixel_heart(d, 240, 124, scale=4, fill=(235, 78, 126), broken=broken)
            if broken and params.get("onomatopoeia"):
                draw_pixel_text(ui, (476, 148), params["onomatopoeia"], fonts.get(32), fill=(255, 255, 255), outline=(24, 14, 34), anchor="mm")


def render_parallax_street(world: Image.Image, ui: Image.Image, local_t: float, dur: float, params: dict, chars: dict, fonts: FontBank):
    pal_name = params.get("palette", "arcade_night")
    mono = pal_name == "mono_flashback"
    draw_night_street_bg(world, ui, scroll_x=local_t * 26, pal_name=pal_name, signs=params.get("signs", ["花店", "便利店 24H"]), rain=bool(params.get("rain", False)), local_t=local_t, fonts=fonts)
    actors = params.get("actors", ["p1", "p2"])
    umb = bool(params.get("umbrella", False))
    if "p1" in actors and "p2" in actors:
        draw_chibi(world, 150, 154, chars["p1"], scale=2, pose="walk", phase=local_t, mono=mono, umbrella=umb)
        draw_chibi(world, 174, 154, chars["p2"], scale=2, pose="walk", phase=local_t + 0.25, mono=mono, umbrella=False)
    elif "p1" in actors:
        draw_chibi(world, 160, 154, chars["p1"], scale=2, pose="walk", phase=local_t, mono=mono, umbrella=umb)
    if params.get("bubble_p1"):
        draw_bubble(ui, 310, 210, params["bubble_p1"], fonts)
    if params.get("bubble_p2"):
        draw_bubble(ui, 360, 210, params["bubble_p2"], fonts)


def render_boss_fight(world: Image.Image, ui: Image.Image, local_t: float, dur: float, params: dict, chars: dict, fonts: FontBank):
    pal = PALETTES["arcade_night"]
    sky = make_bayer_sky(WW, WH, pal["sky_top"], pal["sky_bot"], bands=5)
    world.paste(Image.fromarray(sky), (0, 0))
    d = ImageDraw.Draw(world)
    # Moon + city silhouette
    d.ellipse([246, 22, 270, 46], fill=(252, 240, 168))
    d.ellipse([252, 20, 274, 42], fill=pal["sky_top"])
    for i in range(14):
        bx = i * 24
        bh = 34 + (i * 19) % 44
        d.rectangle([bx, WH - 34 - bh, bx + 20, WH - 34], fill=(24, 18, 52))
    d.rectangle([0, WH - 34, WW, WH], fill=(38, 30, 62))
    d.line([(0, WH - 34), (WW, WH - 34)], fill=(210, 88, 162))

    guard_t = float(params.get("guard_t", dur * 0.5))
    ko_t = float(params.get("ko_t", dur * 0.85))
    shake = int(math.sin(local_t * 60) * 3) if abs(local_t - 0.8) < 0.25 or abs(local_t - ko_t) < 0.25 else 0

    # Heroes on left
    draw_chibi(world, 82 + shake, 146, chars["p1"], scale=2, pose="idle", phase=local_t)
    draw_chibi(world, 108 + shake, 146, chars["p2"], scale=2, pose="idle", phase=local_t + 0.2, umbrella=(local_t >= guard_t))

    # Storm-cloud Boss monster on right (2-pass outline so zero internal circle seams)
    bx, by = 232 + shake, 118 + int(math.sin(local_t * 5) * 3)
    boss_col = (128, 134, 148) if local_t < guard_t else (92, 116, 152)
    if local_t < ko_t + 0.35:
        puffs = [(-22, 8, 18), (0, -8, 22), (22, 8, 18), (0, 12, 22)]
        for ox, oy, r in puffs:
            d.ellipse([bx + ox - r - 2, by + oy - r - 2, bx + ox + r + 2, by + oy + r + 2], fill=(36, 32, 48))
        for ox, oy, r in puffs:
            d.ellipse([bx + ox - r, by + oy - r, bx + ox + r, by + oy + r], fill=boss_col)
        d.rectangle([bx - 12, by - 4, bx - 4, by + 4], fill=(248, 248, 255))
        d.rectangle([bx + 4, by - 4, bx + 12, by + 4], fill=(248, 248, 255))
        d.rectangle([bx - 9, by - 1, bx - 6, by + 2], fill=(24, 24, 34))
        d.rectangle([bx + 7, by - 1, bx + 10, by + 2], fill=(24, 24, 34))
        d.line([(bx - 8, by + 12), (bx + 8, by + 12)], fill=(34, 34, 48), width=2)

    # Arcade Fighting Top HUD
    ud = ImageDraw.Draw(ui)
    draw_pixel_text(ui, (20, 10), params.get("p1_label", "1P 阿乐"), fonts.get(14), fill=(255, 220, 88))
    ud.rectangle([20, 28, 220, 38], fill=(40, 34, 60, 255), outline=(240, 240, 255, 255))
    ud.rectangle([22, 30, 218, 36], fill=(82, 224, 112, 255))
    draw_pixel_text(ui, (UW - 20, 10), params.get("p2_label", "2P 麦恩莉"), fonts.get(14), fill=(255, 116, 168), anchor="rt")
    ud.rectangle([UW - 220, 28, UW - 20, 38], fill=(40, 34, 60, 255), outline=(240, 240, 255, 255))
    ud.rectangle([UW - 218, 30, UW - 22, 36], fill=(82, 224, 112, 255))
    timer_v = max(0, 99 - int(local_t * 2))
    draw_pixel_text(ui, (UW // 2, 18), f"{timer_v:02d}", fonts.get(22, mono=True), fill=(255, 255, 255), outline=(20, 16, 36), anchor="mm")
    draw_pixel_text(ui, (UW // 2, 38), params.get("boss_name", "孤独怪"), fonts.get(12), fill=(240, 232, 255), anchor="mm")
    boss_hp = max(0.0, 1.0 - (local_t / max(0.1, ko_t)))
    ud.rectangle([UW // 2 - 70, 48, UW // 2 + 70, 56], fill=(40, 24, 42, 255), outline=(20, 16, 28, 255))
    if boss_hp > 0:
        ud.rectangle([UW // 2 - 68, 50, UW // 2 - 68 + int(136 * boss_hp), 54], fill=(235, 68, 86, 255))

    # Action combat stamps
    if local_t >= ko_t:
        draw_pixel_text(ui, (UW // 2, 140), "K.O.", fonts.get(44, mono=True), fill=(255, 255, 255), outline=(235, 68, 120), anchor="mm")
        draw_pixel_text(ui, (UW // 2, 182), "★ STAGE CLEAR ★", fonts.get(16), fill=(255, 226, 92), outline=(24, 16, 40), anchor="mm")
    elif local_t >= guard_t:
        draw_pixel_text(ui, (220, 126), "GUARD!", fonts.get(24, mono=True), fill=(96, 210, 255), outline=(20, 24, 52), anchor="mm")
    elif local_t < 1.6:
        draw_pixel_text(ui, (UW // 2, 130), "FIGHT!", fonts.get(38, mono=True), fill=(255, 86, 92), outline=(255, 255, 255), anchor="mm")
    else:
        draw_pixel_text(ui, (470, 126), "1 HIT COMBO!", fonts.get(20, mono=True), fill=(255, 224, 72), outline=(24, 16, 36), anchor="mm")


def render_platformer(world: Image.Image, ui: Image.Image, local_t: float, dur: float, params: dict, chars: dict, fonts: FontBank):
    pal = PALETTES["mario_day"]
    sky = make_bayer_sky(WW, WH, pal["sky_top"], pal["sky_bot"], bands=4)
    world.paste(Image.fromarray(sky), (0, 0))
    d = ImageDraw.Draw(world)
    scroll = local_t * 36.0
    # Smiling Mario clouds
    for i in range(4):
        cx = int((i * 105 - scroll * 0.35) % (WW + 90)) - 45
        cy = 34 + (i % 2) * 16
        d.ellipse([cx - 18, cy - 8, cx + 18, cy + 8], fill=(248, 252, 255))
        d.ellipse([cx - 10, cy - 14, cx + 10, cy + 4], fill=(248, 252, 255))
        d.point((cx - 3, cy - 2), fill=(40, 44, 62))
        d.point((cx + 3, cy - 2), fill=(40, 44, 62))
    # Rolling green hills
    for i in range(5):
        hx = int((i * 96 - scroll * 0.6) % (WW + 120)) - 60
        d.pieslice([hx - 48, WH - 76, hx + 48, WH + 16], 180, 360, fill=pal["hill1"], outline=pal["hill2"])
    # Optional rainbow bridge
    if params.get("rainbow_bridge"):
        rb_cols = [(245, 76, 92), (255, 162, 56), (255, 226, 76), (86, 208, 108), (82, 168, 255), (172, 108, 245)]
        for k, c in enumerate(rb_cols):
            d.arc([-30, 88 + k * 4, 210, 236 + k * 4], 180, 360, fill=c, width=4)
    # Brick & ? blocks
    by = 78
    for i in range(5):
        bx = int((110 + i * 20 - (scroll * 0.8) % 90))
        is_q = (i == 3)
        d.rectangle([bx, by, bx + 18, by + 18], fill=pal["qblock"] if is_q else pal["brick"], outline=pal["brick_dk"])
        if is_q:
            draw_pixel_text(ui, ((bx + 9) * 2, (by + 9) * 2), "?", fonts.get(16, mono=True), fill=(255, 255, 255), outline=(110, 62, 14), anchor="mm")
    # Ground grass + brick floor
    d.rectangle([0, WH - 26, WW, WH - 20], fill=pal["hill1"])
    d.rectangle([0, WH - 20, WW, WH], fill=pal["brick"])
    for gx in range(0, WW, 16):
        d.line([(gx - int(scroll) % 16, WH - 20), (gx - int(scroll) % 16, WH)], fill=pal["brick_dk"])
    # Running/jumping heroes
    jump_y = int(abs(math.sin(local_t * 3.8)) * 22)
    draw_chibi(world, 128, WH - 26 - jump_y // 2, chars["p2"], scale=2, pose="run", phase=local_t)
    draw_chibi(world, 176, WH - 26 - jump_y, chars["p1"], scale=2, pose="jump" if jump_y > 10 else "run", phase=local_t + 0.15)

    # Top NES Mario HUD (procedural pixel heart to avoid font missing-glyph gaps)
    inf_t = float(params.get("infinite_time_t", dur * 0.6))
    score = int(200 + local_t * 180)
    ud_m = ImageDraw.Draw(ui)
    draw_pixel_text(ui, (18, 12), "1P", fonts.get(16, mono=True), fill=(255, 255, 255), outline=(20, 20, 24))
    draw_pixel_heart(ud_m, 50, 20, scale=2, fill=(255, 96, 148), outline=(20, 20, 24))
    draw_pixel_text(ui, (64, 12), "2P", fonts.get(16, mono=True), fill=(255, 255, 255), outline=(20, 20, 24))
    draw_pixel_text(ui, (UW // 2, 12), f"SCORE {score:06d}", fonts.get(16, mono=True), fill=(255, 255, 255), outline=(20, 20, 24), anchor="mt")
    t_str = "∞" if local_t >= inf_t else f"{max(1, 299 - int(local_t * 3)):03d}"
    t_col = (255, 110, 168) if local_t >= inf_t else (255, 255, 255)
    draw_pixel_text(ui, (UW - 78, 12), params.get("stage_label", "1-1"), fonts.get(16, mono=True), fill=(255, 255, 255), outline=(20, 20, 24))
    draw_pixel_text(ui, (UW - 22, 12), t_str, fonts.get(16, mono=True), fill=t_col, outline=(20, 20, 24), anchor="rt")

    # Optional LEVEL UP banner
    lvl_t = float(params.get("level_up_t", 9999.0))
    if local_t >= lvl_t:
        draw_pixel_text(ui, (UW // 2, 92), "LEVEL UP!", fonts.get(32, mono=True), fill=(255, 255, 255), outline=(56, 132, 232), anchor="mm")
        draw_pixel_text(ui, (UW // 2, 124), params.get("level_up_text", "★ 双人模式 解锁 ★"), fonts.get(16), fill=(255, 224, 86), outline=(28, 44, 92), anchor="mm")

    # Optional tear-blur dynamic pixel mosaic window
    mw = params.get("mosaic_window")
    if mw and mw[0] <= local_t <= mw[1]:
        mid = (mw[0] + mw[1]) * 0.5
        strength = 1.0 - abs(local_t - mid) / max(0.01, (mw[1] - mw[0]) * 0.5)
        factor = max(1, int(1 + strength * 4))
        small = world.resize((WW // factor, WH // factor), Image.Resampling.NEAREST)
        world.paste(small.resize((WW, WH), Image.Resampling.NEAREST), (0, 0))


def render_photo_grid(world: Image.Image, ui: Image.Image, local_t: float, dur: float, params: dict, chars: dict, fonts: FontBank):
    d = ImageDraw.Draw(world)
    d.rectangle([0, 0, WW, WH], fill=(54, 34, 78))
    interval = float(params.get("reveal_interval", 0.85))
    bgs = [(252, 214, 228), (206, 228, 252), (254, 242, 186), (204, 244, 210)]
    poses = [("happy", "happy"), ("idle", "happy"), ("happy", "idle"), ("happy", "happy")]
    rects = [(34, 10, 154, 84), (166, 10, 286, 84), (34, 92, 154, 166), (166, 92, 286, 166)]
    for i, (x0, y0, x1, y1) in enumerate(rects):
        d.rectangle([x0 - 3, y0 - 3, x1 + 3, y1 + 3], fill=(250, 248, 252))
        if local_t >= i * interval:
            d.rectangle([x0, y0, x1, y1], fill=bgs[i])
            cx = (x0 + x1) // 2
            draw_chibi(world, cx - 16, y1 - 2, chars["p1"], scale=2, pose=poses[i][0], phase=local_t)
            draw_chibi(world, cx + 16, y1 - 2, chars["p2"], scale=2, pose=poses[i][1], phase=local_t + 0.2)
            # Shutter white flash per frame
            dt = local_t - i * interval
            if dt < 0.18:
                alpha = int((1.0 - dt / 0.18) * 190)
                ud = ImageDraw.Draw(ui)
                ud.rectangle([x0 * 2, y0 * 2, x1 * 2, y1 * 2], fill=(255, 255, 255, alpha))
        else:
            d.rectangle([x0, y0, x1, y1], fill=(26, 20, 40))
    badge = params.get("badge_text", "— 2P  ♥  双人模式 —")
    if "♥" in badge:
        left, right = badge.split("♥", 1)
        draw_pixel_text(ui, (UW // 2 - 12, 176), left.strip(), fonts.get(16), fill=(255, 92, 147), outline=(255, 255, 255), anchor="rt")
        draw_pixel_heart(ImageDraw.Draw(ui), UW // 2, 183, scale=2, fill=(255, 92, 147), outline=(255, 255, 255))
        draw_pixel_text(ui, (UW // 2 + 12, 176), right.strip(), fonts.get(16), fill=(255, 92, 147), outline=(255, 255, 255), anchor="lt")
    else:
        draw_pixel_text(ui, (UW // 2, 176), badge, fonts.get(16), fill=(255, 92, 147), outline=(255, 255, 255), anchor="mm")


def render_surreal_vortex(world: Image.Image, ui: Image.Image, local_t: float, dur: float, params: dict, chars: dict, fonts: FontBank):
    mode = params.get("mode", "vortex")
    if mode == "windless_sea":
        pal = PALETTES["arcade_night"]
        sky = make_bayer_sky(WW, WH // 2, pal["sky_top"], pal["sky_bot"], bands=4)
        world.paste(Image.fromarray(sky), (0, 0))
        d = ImageDraw.Draw(world)
        d.rectangle([0, WH // 2, WW, WH], fill=(20, 26, 62))
        d.ellipse([230, 14, 254, 38], fill=(250, 244, 198))
        for ry in range(WH // 2 + 4, WH, 5):
            w_r = 12 - (ry - WH // 2) // 10
            d.line([(242 - w_r, ry), (242 + w_r, ry)], fill=(210, 205, 165))
        bob = int(math.sin(local_t * 2.2) * 2)
        d.polygon([(136, 118 + bob), (184, 118 + bob), (176, 126 + bob), (144, 126 + bob)], fill=(132, 86, 48))
        d.line([(160, 118 + bob), (160, 88 + bob)], fill=(210, 190, 160), width=2)
        draw_chibi(world, 152, 118 + bob, chars["p1"], scale=1, pose="sad", phase=local_t)
        draw_pixel_text(ui, (UW - 22, 14), params.get("hud_right", "风力 0"), fonts.get(14), fill=(215, 224, 255), anchor="rt")
    else:
        # Mathematical rotating pixel spiral abyss
        yy, xx = np.mgrid[0:WH, 0:WW].astype(np.float32)
        dx, dy = xx - WW * 0.5, yy - WH * 0.48
        r = np.sqrt(dx * dx + dy * dy) + 1e-3
        theta = np.arctan2(dy, dx)
        swirl = np.sin(theta * 4.0 + r * 0.14 - local_t * 5.0)
        band = ((swirl > 0.0).astype(np.float32) * 0.5 + 0.5) * np.clip(r / 120.0, 0.15, 1.0)
        rgb = np.zeros((WH, WW, 3), dtype=np.uint8)
        rgb[:, :, 0] = np.clip(14 + band * 34, 0, 255).astype(np.uint8)
        rgb[:, :, 1] = np.clip(18 + band * 52, 0, 255).astype(np.uint8)
        rgb[:, :, 2] = np.clip(40 + band * 96, 0, 255).astype(np.uint8)
        world.paste(Image.fromarray(rgb), (0, 0))
        rescue_t = float(params.get("rescue_t", dur * 0.5))
        if local_t < rescue_t:
            ang = local_t * 2.5
            rad = max(14, 58 - local_t * 20)
            draw_chibi(world, int(WW * 0.5 + math.cos(ang) * rad), int(WH * 0.5 + math.sin(ang) * rad * 0.6), chars["p1"], scale=2, pose="sad", phase=local_t)
        else:
            p = min(1.0, (local_t - rescue_t) / max(0.3, dur - rescue_t))
            draw_chibi(world, int(WW * 0.5 - 12), int(WH * 0.64 - p * 18), chars["p1"], scale=2, pose="happy", phase=local_t)
            draw_chibi(world, int(WW * 0.5 + 16), int(WH * 0.60 - p * 18), chars["p2"], scale=2, pose="happy", phase=local_t)
    if params.get("achievement"):
        draw_achievement_toast(ui, params["achievement"], local_t, fonts)


def render_slot_machine(world: Image.Image, ui: Image.Image, local_t: float, dur: float, params: dict, chars: dict, fonts: FontBank):
    pal = PALETTES["wonderland_dusk"]
    sky = make_bayer_sky(WW, WH, pal["sky_top"], pal["sky_bot"], bands=4)
    world.paste(Image.fromarray(sky), (0, 0))
    d = ImageDraw.Draw(world)
    # Giant pink arcade slot machine
    mx0, my0, mx1, my1 = 56, 16, 264, 146
    d.rectangle([mx0, my0, mx1, my1], fill=(232, 72, 120), outline=(46, 18, 42))
    for lx in range(mx0 + 6, mx1 - 4, 10):
        c = (255, 224, 92) if ((lx // 10 + int(local_t * 6)) % 2 == 0) else (255, 140, 172)
        d.rectangle([lx, my0 + 4, lx + 4, my0 + 8], fill=c)
    # Lever on right
    lever_y = 66 if local_t < 0.35 else 42
    d.line([(mx1 + 6, 98), (mx1 + 6, lever_y)], fill=(190, 198, 214), width=2)
    d.ellipse([mx1 + 2, lever_y - 5, mx1 + 10, lever_y + 3], fill=(240, 68, 76))
    # 4 reels
    reels = params.get("reels", ["对", "♥", "福", "你"])
    pool = ["对", "错", "福", "祸", "♥", "你", "我", "★"]
    draw_pixel_text(ui, (UW // 2, 54), params.get("machine_title", "命运老虎机"), fonts.get(16), fill=(255, 255, 255), outline=(42, 14, 38), anchor="mm")
    for i in range(4):
        rx0 = mx0 + 12 + i * 48
        d.rectangle([rx0, my0 + 26, rx0 + 40, my0 + 88], fill=(250, 246, 238), outline=(34, 24, 38))
        lock_t = 0.7 + i * 0.55
        if local_t >= lock_t:
            sym = reels[i % len(reels)]
            col = (56, 192, 82) if i % 2 == 0 else (232, 72, 120)
        else:
            sym = pool[(int(local_t * 16) + i * 3) % len(pool)]
            col = (140, 130, 150)
        if sym in ("♥", "<3"):
            draw_pixel_heart(d, rx0 + 20, my0 + 57, scale=3, fill=(242, 88, 138), outline=(38, 22, 38))
        else:
            draw_pixel_text(ui, ((rx0 + 20) * 2, (my0 + 57) * 2), sym, fonts.get(32), fill=col, outline=(28, 22, 34), anchor="mm")
    d.rectangle([mx0 + 18, my0 + 100, mx1 - 18, my1 - 12], fill=(28, 20, 38))
    draw_chibi(world, 34, 154, chars["p1"], scale=1, pose="idle", phase=local_t)
    draw_chibi(world, 286, 154, chars["p2"], scale=1, facing=-1, pose="idle", phase=local_t)


def render_amusement_ferris(world: Image.Image, ui: Image.Image, local_t: float, dur: float, params: dict, chars: dict, fonts: FontBank):
    pal = PALETTES["wonderland_dusk"]
    sky = make_bayer_sky(WW, WH, pal["sky_top"], pal["sky_bot"], bands=5)
    world.paste(Image.fromarray(sky), (0, 0))
    d = ImageDraw.Draw(world)
    # Pause window freezes Ferris wheel angular rotation
    pw = params.get("pause_window")
    is_paused = bool(pw and pw[0] <= local_t <= pw[1])
    eff_t = pw[0] if is_paused else (local_t - (pw[1] - pw[0]) if (pw and local_t > pw[1]) else local_t)

    # Ferris wheel math (rotating spokes + gravity-upright cabins!)
    cx, cy, R = 176, 86, 56
    d.line([(cx, cy), (cx - 28, WH - 22)], fill=(96, 86, 136), width=2)
    d.line([(cx, cy), (cx + 28, WH - 22)], fill=(96, 86, 136), width=2)
    d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=(168, 146, 212), width=2)
    cab_cols = [(255, 92, 147), (255, 208, 86), (76, 224, 210), (138, 232, 108)]
    for i in range(12):
        ang = eff_t * 0.45 + i * (2 * math.pi / 12)
        gx, gy = int(cx + math.cos(ang) * R), int(cy + math.sin(ang) * R)
        d.line([(cx, cy), (gx, gy)], fill=(108, 92, 152))
        c = cab_cols[i % len(cab_cols)]
        # Upright hanging cabin
        d.rectangle([gx - 5, gy, gx + 5, gy + 8], fill=(30, 22, 52), outline=c)
    # Popcorn stall
    d.rectangle([28, WH - 50, 56, WH - 22], fill=(210, 58, 72), outline=(42, 18, 32))
    d.rectangle([28, WH - 50, 56, WH - 40], fill=(248, 240, 224))
    draw_pixel_text(ui, (84, (WH - 58) * 2), params.get("stall_sign", "爆米花"), fonts.get(12), fill=(255, 220, 96), outline=(28, 16, 40), anchor="mm")
    d.rectangle([0, WH - 22, WW, WH], fill=pal["road"])

    # Fireworks
    if params.get("fireworks") and not is_paused:
        for k, (fx, fy, fcol) in enumerate([(82, 42, (255, 118, 176)), (264, 48, (96, 234, 246)), (120, 30, (255, 224, 96))]):
            phase = (eff_t * 0.9 + k * 0.37) % 1.0
            rad = int(phase * 26)
            for a in range(0, 360, 30):
                px = int(fx + math.cos(math.radians(a)) * rad)
                py = int(fy + math.sin(math.radians(a)) * rad + phase * phase * 8)
                d.point((px, py), fill=fcol)

    if params.get("sky_neon"):
        draw_pixel_text(ui, (UW // 2, 26), params["sky_neon"], fonts.get(18, mono=True), fill=(255, 108, 168), outline=(44, 18, 56), anchor="mm")

    # Meta-Game Pause Menu Overlay
    if is_paused:
        ov = Image.new("RGBA", (UW, UH), (14, 12, 34, 120))
        ui.alpha_composite(ov)
        ud = ImageDraw.Draw(ui)
        bx0, by0, bx1, by1 = UW // 2 - 140, UH // 2 - 36, UW // 2 + 140, UH // 2 + 36
        ud.rectangle([bx0, by0, bx1, by1], fill=(28, 24, 52, 242), outline=(140, 130, 188, 255), width=2)
        ud.rectangle([bx0 + 18, by0 + 18, bx0 + 26, by0 + 48], fill=(248, 248, 255, 255))
        ud.rectangle([bx0 + 32, by0 + 18, bx0 + 40, by0 + 48], fill=(248, 248, 255, 255))
        draw_pixel_text(ui, (bx0 + 54, by0 + 16), params.get("pause_title", "PAUSE · 时间暂停"), fonts.get(16), fill=(255, 214, 88))
        draw_pixel_play(ui, bx0 + 56, by0 + 44, h=10, fill=(255, 255, 255))
        draw_pixel_text(ui, (bx0 + 70, by0 + 42), params.get("pause_resume", "继续 双人模式"), fonts.get(14), fill=(246, 246, 255))


def render_continue_outro(world: Image.Image, ui: Image.Image, local_t: float, dur: float, params: dict, chars: dict, fonts: FontBank, meta: dict):
    d = ImageDraw.Draw(world)
    cont_dur = float(params.get("continue_dur", dur * 0.5))
    if local_t < cont_dur:
        d.rectangle([0, 0, WW, WH], fill=(32, 22, 58))
        # Arcade CRT bezel
        d.rectangle([82, 22, 238, 164], fill=(110, 62, 152), outline=(30, 18, 48))
        d.rectangle([92, 36, 228, 126], fill=(20, 14, 42))
        for sy in range(44, 120, 10):
            d.rectangle([94, sy, 226, sy + 5], fill=(198, 56, 118))
        draw_pixel_text(ui, (UW // 2, 104), "CONTINUE?", fonts.get(28, mono=True), fill=(255, 255, 255), outline=(22, 14, 42), anchor="mm")
        yes_col = (255, 228, 86) if int(local_t * 4) % 2 == 0 else (255, 255, 255)
        draw_pixel_play(ui, UW // 2 - 58, 145, h=18, fill=yes_col)
        draw_pixel_text(ui, (UW // 2, 154), "YES", fonts.get(30, mono=True), fill=yes_col, outline=(28, 14, 42), anchor="mm")
        draw_pixel_heart(ImageDraw.Draw(ui), UW // 2 + 52, 154, scale=3, fill=(255, 214, 72), outline=(28, 14, 42))
        draw_pixel_text(ui, (UW // 2, 224), params.get("players_line", "1P  ♥  2P").replace("♥", "·"), fonts.get(14), fill=(242, 232, 255), outline=(22, 14, 42), anchor="mm")
    else:
        d.rectangle([0, 0, WW, WH], fill=(10, 10, 26))
        draw_pixel_text(ui, (UW // 2, 128), meta.get("title", "双人模式"), fonts.get(46), fill=(255, 110, 168), outline=(92, 220, 235), anchor="mm")
        draw_pixel_text(ui, (UW // 2, 174), meta.get("subtitle", "MY ONLY"), fonts.get(16, mono=True), fill=(235, 96, 150), anchor="mm")
        draw_pixel_text(ui, (UW // 2, 226), f"{meta.get('artist', '')}《{meta.get('song_title', '')}》", fonts.get(14), fill=(224, 220, 240), anchor="mm")
        draw_pixel_text(ui, (UW // 2, 248), meta.get("story_tag", ""), fonts.get(14), fill=(245, 208, 102), anchor="mm")
        draw_pixel_text(ui, (UW // 2, 270), meta.get("credit_line", "像素动画 MV"), fonts.get(12), fill=(150, 170, 210), anchor="mm")
        if local_t > dur - 1.0:
            draw_pixel_text(ui, (UW - 36, 26), params.get("end_mark", "— 完 —"), fonts.get(14), fill=(210, 210, 230), anchor="rt")


SCENE_REGISTRY = {
    "arcade_boot": render_arcade_boot,
    "comic_panels": render_comic_panels,
    "parallax_street": render_parallax_street,
    "boss_fight": render_boss_fight,
    "platformer": render_platformer,
    "photo_grid": render_photo_grid,
    "surreal_vortex": render_surreal_vortex,
    "slot_machine": render_slot_machine,
    "amusement_ferris": render_amusement_ferris,
    "continue_outro": render_continue_outro,
}


def render_scene_layers(scene: dict, local_t: float, chars: dict, fonts: FontBank, meta: dict):
    world = Image.new("RGB", (WW, WH), (10, 10, 24))
    ui = Image.new("RGBA", (UW, UH), (0, 0, 0, 0))
    fn = SCENE_REGISTRY[scene["type"]]
    dur = max(0.05, float(scene["end"]) - float(scene["start"]))
    params = scene.get("params", {})
    if scene["type"] == "continue_outro":
        fn(world, ui, local_t, dur, params, chars, fonts, meta)
    else:
        fn(world, ui, local_t, dur, params, chars, fonts)
    return world, ui


def composite_dual_grid(world: Image.Image, ui: Image.Image, out_w: int = UW, out_h: int = UH) -> np.ndarray:
    """Composites on native 640x360 UI grid first (9x less RAM, bit-identical after integer NEAREST scale)."""
    w_up = world.resize((UW, UH), Image.Resampling.NEAREST).convert("RGBA")
    w_up.alpha_composite(ui)
    rgb = w_up.convert("RGB")
    if (out_w, out_h) != (UW, UH):
        rgb = rgb.resize((out_w, out_h), Image.Resampling.NEAREST)
    return np.array(rgb, dtype=np.uint8)


def apply_transition(prev_rgb: np.ndarray, curr_rgb: np.ndarray, kind: str, progress: float) -> np.ndarray:
    p = max(0.0, min(1.0, progress))
    if kind == "white_flash":
        if p < 0.38:
            a = p / 0.38
            return np.clip(prev_rgb * (1.0 - a) + 255.0 * a, 0, 255).astype(np.uint8)
        a = (p - 0.38) / 0.62
        return np.clip(255.0 * (1.0 - a) + curr_rgb * a, 0, 255).astype(np.uint8)
    if kind == "crossfade":
        return np.clip(prev_rgb * (1.0 - p) + curr_rgb * p, 0, 255).astype(np.uint8)
    if kind == "vertical_pan":
        h = curr_rgb.shape[0]
        shift = int(h * p)
        out = np.empty_like(curr_rgb)
        if shift < h:
            out[:h - shift] = prev_rgb[shift:]
        if shift > 0:
            out[h - shift:] = curr_rgb[:shift]
        return out
    if kind == "pixel_dissolve":
        h, w = curr_rgb.shape[:2]
        gh, gw = 9, 16
        rng = np.random.RandomState(2026)
        thresh = rng.rand(gh, gw)
        mask_small = (thresh < p).astype(np.uint8)
        mask = np.repeat(np.repeat(mask_small, h // gh + 1, axis=0), w // gw + 1, axis=1)[:h, :w, None]
        return np.where(mask > 0, curr_rgb, prev_rgb)
    return curr_rgb


def validate_plan(plan: dict):
    errors = []
    if "scenes" not in plan or not plan["scenes"]:
        errors.append("Missing non-empty 'scenes' array.")
        return errors
    prev_end = None
    for i, sc in enumerate(plan["scenes"]):
        st = sc.get("type")
        if st not in SCENE_REGISTRY:
            errors.append(f"Scene[{i}] unknown type '{st}'. Valid: {sorted(SCENE_REGISTRY.keys())}")
        s, e = float(sc.get("start", -1)), float(sc.get("end", -1))
        if e <= s:
            errors.append(f"Scene[{i}] invalid timing start={s} end={e}")
        if prev_end is not None and abs(s - prev_end) > 0.05:
            errors.append(f"Scene[{i}] gap/overlap: prev_end={prev_end} vs start={s}")
        prev_end = e
    return errors


def render_frame_at(plan: dict, t: float, fonts: FontBank, out_w: int, out_h: int) -> np.ndarray:
    meta = plan.get("meta", {})
    chars = plan.get("characters", {})
    scenes = plan["scenes"]
    sc_idx = 0
    for i, sc in enumerate(scenes):
        if sc["start"] <= t < sc["end"] or (i == len(scenes) - 1 and t >= sc["start"]):
            sc_idx = i
            break
    sc = scenes[sc_idx]
    local_t = max(0.0, t - sc["start"])
    world, ui = render_scene_layers(sc, local_t, chars, fonts, meta)

    # Apply global JRPG lyric box on top of UI layer
    theme = meta.get("lyric_box_theme", "parchment")
    for lyr in plan.get("lyrics", []):
        if lyr["start"] <= t <= lyr["end"]:
            ratio = (t - lyr["start"]) / max(0.2, (lyr["end"] - lyr["start"]) * 0.65)
            draw_jrpg_lyric_box(ui, lyr["text"], ratio, t, fonts, theme=theme)
            break

    curr_rgb = composite_dual_grid(world, ui, UW, UH)
    trans = sc.get("transition_in", "hard_cut")
    trans_durs = {"white_flash": 0.38, "pixel_dissolve": 0.40, "crossfade": 0.35, "vertical_pan": 0.60}
    tdur = trans_durs.get(trans, 0.0)
    if sc_idx > 0 and tdur > 0 and local_t < tdur:
        prev_sc = scenes[sc_idx - 1]
        pw, pu = render_scene_layers(prev_sc, max(0.0, prev_sc["end"] - prev_sc["start"] - 0.03), chars, fonts, meta)
        prev_rgb = composite_dual_grid(pw, pu, UW, UH)
        curr_rgb = apply_transition(prev_rgb, curr_rgb, trans, local_t / tdur)
    if (out_w, out_h) != (UW, UH):
        curr_rgb = np.array(Image.fromarray(curr_rgb).resize((out_w, out_h), Image.Resampling.NEAREST), dtype=np.uint8)
    return curr_rgb


def main():
    ap = argparse.ArgumentParser(description="Dual-Grid Procedural Retro-Game Pixel MV Engine")
    ap.add_argument("--plan", required=True, help="Path to storyboard_plan.json")
    ap.add_argument("--audio", default=None, help="Path to master audio WAV/MP3")
    ap.add_argument("--output", default=None, help="Output MP4 path")
    ap.add_argument("--font", default=None, help="Optional custom CJK pixel font (.ttf/.ttc)")
    ap.add_argument("--check-only", action="store_true", help="Validate plan JSON and exit")
    ap.add_argument("--preview-grid", default=None, help="Render a fast contact sheet of all scenes for QA")
    args = ap.parse_args()

    with open(args.plan, "r", encoding="utf-8") as f:
        plan = json.load(f)

    errs = validate_plan(plan)
    if errs:
        print("VALIDATION FAILED:", file=sys.stderr)
        for e in errs:
            print("  -", e, file=sys.stderr)
        sys.exit(1)

    meta = plan.get("meta", {})
    out_w = int(meta.get("width", 1920))
    out_h = int(meta.get("height", 1080))
    fps = int(meta.get("fps", 30))
    total_dur = float(plan["scenes"][-1]["end"])
    print(f"Plan OK: {len(plan['scenes'])} scenes, {len(plan.get('lyrics', []))} lyrics, {total_dur:.2f}s @ {out_w}x{out_h} {fps}fps")
    if args.check_only:
        return

    fonts = FontBank(custom_font=args.font)

    if args.preview_grid:
        scenes = plan["scenes"]
        cols = 4
        tw, th = 480, 270
        rows = math.ceil(len(scenes) / cols)
        sheet = Image.new("RGB", (cols * tw, rows * th), (12, 12, 18))
        for i, sc in enumerate(scenes):
            mid_t = sc["start"] + (sc["end"] - sc["start"]) * 0.58
            rgb = render_frame_at(plan, mid_t, fonts, 1280, 720)
            im = Image.fromarray(rgb).resize((tw, th), Image.Resampling.NEAREST)
            r, c = divmod(i, cols)
            sheet.paste(im, (c * tw, r * th))
        sheet.save(args.preview_grid)
        print(f"Preview grid saved: {args.preview_grid}")
        return

    if not args.output:
        ap.error("--output is required unless --check-only or --preview-grid is set.")

    total_frames = int(round(total_dur * fps))
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{UW}x{UH}", "-r", str(fps), "-i", "pipe:0",
        "-vf", f"scale={out_w}:{out_h}:flags=neighbor",
    ]
    if args.audio:
        cmd += ["-i", args.audio, "-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", "192k", "-shortest"]
    cmd += [
        "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-movflags", "+faststart", args.output
    ]

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for fi in range(total_frames):
        t = fi / fps
        rgb = render_frame_at(plan, t, fonts, UW, UH)
        proc.stdin.write(rgb.tobytes())
        if fi % (fps * 5) == 0:
            print(f"  rendered {fi}/{total_frames} frames ({100.0 * fi / total_frames:.1f}%)", flush=True)
    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"FFmpeg exited with code {rc}")
    print(f"Done: {args.output} ({total_frames} frames)")


if __name__ == "__main__":
    main()
