# -*- coding: utf-8 -*-
"""
xk_actor_lib.py — 小克像素MV 独立写实比例胶囊体骨骼角色引擎 + QA 精灵表生成器。
零项目外部依赖（仅依赖 numpy、Pillow），可直接复制到新歌工程导入或作为 CLI 运行验收精灵表。
"""
import argparse, math, os
import numpy as np
from PIL import Image

OUTLINE = (30, 24, 30)
SKIN = (232, 184, 150)
SKIN_D = (196, 146, 118)
HAIR = (38, 30, 30)

CANVAS = 80
OX, OY = 40, 46  # 胯部（hip）在 80x80 局部画布中的锚点

_BAYER4 = (np.array(
    [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]],
    dtype=np.float32,
) + 0.5) / 16.0

_YY, _XX = np.mgrid[0:CANVAS, 0:CANVAS].astype(np.float32)
_YY += 0.5
_XX += 0.5


def _shade(c, k):
    return tuple(int(max(0, min(255, v * k))) for v in c)


def _bayer_region(dy0, dy1, dx0, dx1):
    ry = np.arange(dy0, dy1) % 4
    rx = np.arange(dx0, dx1) % 4
    return _BAYER4[ry[:, None], rx[None, :]]


SPECS = {
    "child": dict(head_w=7, head_h=7, neck=0, torso=7, thigh=5, shin=5, foot=2, uarm=4, farm=4,
                  torso_w=6, thigh_w=3, shin_w=2, arm_w=2, top=(236, 122, 72), top2=(250, 214, 150), top_style="stripe",
                  pants=(54, 66, 112), shorts=True, shoes=(240, 236, 226), hair="curly_small", hp=True, glasses=False),
    "kid": dict(head_w=7, head_h=7, neck=1, torso=10, thigh=7, shin=7, foot=2, uarm=6, farm=5,
                torso_w=6, thigh_w=3, shin_w=3, arm_w=2, top=(112, 168, 214), top2=(240, 240, 232), top_style="tee",
                pants=(176, 150, 110), shorts=True, shoes=(236, 232, 224), hair="short", glasses=False),
    "teen": dict(head_w=7, head_h=8, neck=1, torso=13, thigh=9, shin=9, foot=2, uarm=7, farm=7,
                 torso_w=7, thigh_w=3, shin_w=3, arm_w=3, top=(124, 128, 142), top2=(96, 100, 114), top_style="hoodie",
                 pants=(58, 80, 122), shoes=(226, 224, 220), hair="short", glasses=False, back="case"),
    "soul": dict(head_w=7, head_h=8, neck=1, torso=14, thigh=10, shin=10, foot=2, uarm=8, farm=7,
                 torso_w=7, thigh_w=4, shin_w=3, arm_w=3, top=(36, 34, 40), top2=(238, 236, 228), top_style="vest",
                 pants=(40, 38, 46), shoes=(28, 24, 26), hair="short", hat="trilby", glasses=False, back="guitar"),
    "artist": dict(head_w=7, head_h=8, neck=1, torso=14, thigh=10, shin=10, foot=2, uarm=8, farm=7,
                   torso_w=7, thigh_w=4, shin_w=3, arm_w=3, top=(52, 62, 94), top2=(232, 232, 226), top_style="jacket",
                   pants=(70, 70, 78), shoes=(36, 30, 30), hair="short", glasses=True),
    "dreamer": dict(head_w=7, head_h=8, neck=1, torso=14, thigh=10, shin=10, foot=2, uarm=8, farm=7,
                    torso_w=6, thigh_w=3, shin_w=3, arm_w=2, top=(198, 178, 142), top2=(238, 234, 222), top_style="cardigan",
                    pants=(56, 56, 66), shoes=(40, 34, 34), hair="short", glasses=True, slim=True),
    "dad": dict(head_w=7, head_h=8, neck=1, torso=15, thigh=10, shin=10, foot=2, uarm=8, farm=8,
                torso_w=8, thigh_w=4, shin_w=3, arm_w=3, top=(236, 234, 226), top2=(236, 234, 226), top_style="tank",
                pants=(72, 92, 132), shoes=(60, 44, 36), hair="afro", stache=True, glasses=False),
    "mom": dict(head_w=7, head_h=8, neck=1, torso=13, thigh=9, shin=10, foot=2, uarm=7, farm=7,
                torso_w=7, thigh_w=4, shin_w=3, arm_w=2, top=(206, 126, 120), top2=(206, 126, 120), top_style="tee",
                pants=(80, 72, 96), skirt=True, shoes=(60, 40, 40), hair="long", glasses=False),
    "grandpa": dict(head_w=7, head_h=8, neck=1, torso=13, thigh=9, shin=9, foot=2, uarm=7, farm=7,
                    torso_w=7, thigh_w=4, shin_w=3, arm_w=2, top=(232, 230, 220), top2=(232, 230, 220), top_style="tank",
                    pants=(96, 96, 104), shoes=(40, 36, 34), hair="white", glasses=False),
}


def register_spec(name, base="artist", **overrides):
    """基于既有模板派生新角色配置（服装、发型、配饰、身形）。"""
    sp = dict(SPECS[base])
    sp.update(overrides)
    SPECS[name] = sp
    return sp


def _blank():
    return np.zeros((CANVAS, CANVAS, 4), dtype=np.uint8)


def _put(arr, mask, col):
    arr[mask, 0] = col[0]
    arr[mask, 1] = col[1]
    arr[mask, 2] = col[2]
    arr[mask, 3] = 255


def capsule_mask(p0, p1, w):
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    L2 = dx * dx + dy * dy
    if L2 < 1e-6:
        d2 = (_XX - x0) ** 2 + (_YY - y0) ** 2
    else:
        u = np.clip(((_XX - x0) * dx + (_YY - y0) * dy) / L2, 0, 1)
        px = x0 + u * dx
        py = y0 + u * dy
        d2 = (_XX - px) ** 2 + (_YY - py) ** 2
    r = w / 2.0
    return d2 <= r * r + 0.12


def poly_mask(pts):
    n = len(pts)
    m = np.ones((CANVAS, CANVAS), dtype=bool)
    area = 0.0
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        area += x0 * y1 - x1 * y0
    sgn = 1.0 if area > 0 else -1.0
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        cr = (x1 - x0) * (_YY - y0) - (y1 - y0) * (_XX - x0)
        m &= (cr * sgn >= -0.01)
    return m


def rect_mask(x0, y0, x1, y1):
    return (_XX >= x0) & (_XX < x1) & (_YY >= y0) & (_YY < y1)


def ell_mask(cx, cy, rx, ry):
    return ((_XX - cx) / rx) ** 2 + ((_YY - cy) / ry) ** 2 <= 1.0


def pose_stand(**kw):
    p = dict(lean=0.03, thighN=0.04, kneeN=0.05, thighF=-0.04, kneeF=0.05,
             armN=0.06, elbN=0.15, armF=-0.04, elbF=0.12, head_dx=0, head_dy=0, look=0,
             seat=None, hold=None, sticks=False, breath=0.0)
    p.update(kw)
    return p


def pose_walk(phase, amp=1.0, run=False, **kw):
    A = (0.62 if run else 0.42) * amp
    K = (1.25 if run else 0.85) * amp
    s = math.sin(phase)
    c = math.cos(phase)

    def leg(sv, cv):
        return A * sv, 0.12 * amp + K * (max(0.0, cv) ** 1.6) * 0.9

    thN, knN = leg(s, c)
    thF, knF = leg(-s, -c)
    armA = (0.75 if run else 0.48) * amp
    p = pose_stand(
        lean=(0.16 if run else 0.06) * amp + 0.02,
        thighN=thN, kneeN=knN, thighF=thF, kneeF=knF,
        armN=-armA * s + 0.05, elbN=(0.9 if run else 0.25) + 0.2 * max(0.0, -s) * amp,
        armF=armA * s + 0.05, elbF=(0.9 if run else 0.25) + 0.2 * max(0.0, s) * amp,
    )
    p["bob"] = -abs(c) * (1.6 if run else 1.0) * amp
    p.update(kw)
    return p


def pose_sit(**kw):
    p = pose_stand(lean=0.02, thighN=1.52, kneeN=1.52, thighF=1.45, kneeF=1.4,
                   armN=0.5, elbN=0.9, armF=0.4, elbF=0.9, seat=True)
    p.update(kw)
    return p


def _limb(arr, hip, a1, a2, L1, L2, w1, w2, col1, col2, shoe=None, foot_len=3, shoe_h=2):
    kx = hip[0] + math.sin(a1) * L1
    ky = hip[1] + math.cos(a1) * L1
    a = a1 - a2
    ax = kx + math.sin(a) * L2
    ay = ky + math.cos(a) * L2
    _put(arr, capsule_mask(hip, (kx, ky), w1), col1)
    _put(arr, capsule_mask((kx, ky), (ax, ay), w2), col2)
    if shoe is not None:
        fx = int(round(ax - 1.5))
        fy = int(round(ay))
        _put(arr, rect_mask(fx, fy - 1, fx + foot_len + 1, fy - 1 + shoe_h), shoe)
    return (kx, ky), (ax, ay)


def _arm(arr, sh, a1, a2, L1, L2, w, col_up, col_lo, hand=SKIN):
    ex = sh[0] + math.sin(a1) * L1
    ey = sh[1] + math.cos(a1) * L1
    a = a1 + a2
    hx = ex + math.sin(a) * L2
    hy = ey + math.cos(a) * L2
    _put(arr, capsule_mask(sh, (ex, ey), w), col_up)
    _put(arr, capsule_mask((ex, ey), (hx, hy), max(2, w - 1) if w > 2 else w), col_lo)
    _put(arr, capsule_mask((hx, hy), (hx + math.sin(a) * 0.8, hy + math.cos(a) * 0.8), 2), hand)
    return (ex, ey), (hx, hy)


def leg_drop(sp, pose):
    best = 0.0
    for th, kn in ((pose["thighN"], pose["kneeN"]), (pose["thighF"], pose["kneeF"])):
        ky = math.cos(th) * sp["thigh"]
        ay = ky + math.cos(th - kn) * sp["shin"]
        best = max(best, ay)
    return best + sp["foot"] - 1


def render_actor(name, pose):
    sp = SPECS[name]
    arr = _blank()
    hip = (float(OX), float(OY))
    lean = pose["lean"]
    tl = sp["torso"]
    breath = pose.get("breath", 0.0)
    sh = (hip[0] + math.sin(lean) * tl, hip[1] - math.cos(lean) * tl + breath)
    top, top2, pants = sp["top"], sp["top2"], sp["pants"]
    shorts = sp.get("shorts", False)
    skirt = sp.get("skirt", False)
    farc = 0.72

    back = sp.get("back")
    if back == "guitar":
        bx, by = hip[0] - 5 + math.sin(lean) * 6, hip[1] - 6
        _put(arr, capsule_mask((bx, by - 4), (bx - 3, by - 20), 2), (84, 54, 34))
        _put(arr, rect_mask(bx - 4.5, by - 22, bx - 1.5, by - 19), (60, 38, 26))
        _put(arr, ell_mask(bx, by, 4.2, 5.4), (168, 104, 52))
        _put(arr, ell_mask(bx + 0.5, by - 5, 3.3, 3.6), (176, 112, 58))
        _put(arr, ell_mask(bx + 0.4, by - 1.5, 1.1, 1.1), (60, 36, 24))
    elif back == "case":
        bx, by = hip[0] - 5 + math.sin(lean) * 6, hip[1] - 7
        _put(arr, capsule_mask((bx, by + 3), (bx - 2, by - 13), 5), (40, 38, 44))
        _put(arr, capsule_mask((bx - 1.6, by - 12), (bx - 2.6, by - 17), 3), (40, 38, 44))

    shin_col = SKIN if (shorts or skirt) else pants
    _limb(arr, (hip[0] - 0.5, hip[1]), pose["thighF"], pose["kneeF"], sp["thigh"], sp["shin"],
          sp["thigh_w"], sp["shin_w"], _shade(pants, farc), _shade(shin_col, farc),
          shoe=_shade(sp["shoes"], farc), foot_len=3 if sp["torso"] > 9 else 2)
    sleeve_full = sp["top_style"] in ("hoodie", "jacket", "cardigan", "vest")
    arm_up = top2 if sp["top_style"] == "vest" else (SKIN if sp["top_style"] == "tank" else top)
    arm_lo = arm_up if sleeve_full else SKIN
    _arm(arr, (sh[0] - 0.5, sh[1] + 1), pose["armF"], pose["elbF"], sp["uarm"], sp["farm"], sp["arm_w"],
         _shade(arm_up, farc), _shade(arm_lo, farc), hand=_shade(SKIN, farc))

    _limb(arr, (hip[0] + 0.5, hip[1]), pose["thighN"], pose["kneeN"], sp["thigh"], sp["shin"],
          sp["thigh_w"], sp["shin_w"], pants, shin_col, shoe=sp["shoes"],
          foot_len=3 if sp["torso"] > 9 else 2)

    tw = sp["torso_w"]
    nx, ny = math.cos(lean), math.sin(lean)
    hw_s = tw / 2.0
    hw_h = tw / 2.0 - (0.5 if sp.get("slim") else 0.0)
    pts = [
        (sh[0] - nx * hw_s, sh[1] - ny * hw_s),
        (sh[0] + nx * hw_s, sh[1] + ny * hw_s),
        (hip[0] + nx * hw_h, hip[1] + 1.5 + ny * hw_h),
        (hip[0] - nx * hw_h, hip[1] + 1.5 - ny * hw_h),
    ]
    tm = poly_mask(pts)
    _put(arr, tm, top)
    style = sp["top_style"]
    if style == "stripe":
        _put(arr, tm & ((_YY.astype(int) % 2) == 0), top2)
    elif style in ("vest", "jacket", "cardigan"):
        fm = tm & poly_mask([
            (sh[0] + nx * hw_s - nx * 1.6, sh[1] + ny * hw_s),
            (sh[0] + nx * hw_s + 0.2, sh[1] + ny * hw_s),
            (hip[0] + nx * hw_h + 0.2, hip[1] + 1.5),
            (hip[0] + nx * hw_h - nx * 1.6, hip[1] + 1.5),
        ])
        _put(arr, fm, top2)
    elif style == "hoodie":
        _put(arr, ell_mask(sh[0] - 2.5, sh[1] + 0.5, 2.2, 1.8), _shade(top, 0.86))
    back_edge = tm & ~np.roll(tm, 1, axis=1)
    _put(arr, back_edge, _shade(top, 0.78))
    if skirt:
        _put(arr, poly_mask([
            (hip[0] - 4, hip[1] - 1), (hip[0] + 4, hip[1] - 1),
            (hip[0] + 6, hip[1] + 9), (hip[0] - 6, hip[1] + 9),
        ]), pants)
    else:
        _put(arr, rect_mask(hip[0] - hw_h, hip[1] - 0.5, hip[0] + hw_h + 0.5, hip[1] + 1.8), pants)
    if back in ("guitar", "case"):
        _put(arr, capsule_mask((sh[0] + 1.5, sh[1] + 0.5), (hip[0] - 2.5, hip[1] - 1), 1),
             (70, 46, 30) if back == "guitar" else (24, 22, 28))

    hw, hh = sp["head_w"], sp["head_h"]
    ncx = sh[0] + math.sin(lean) * (sp["neck"] + 0.5) + pose.get("head_dx", 0)
    head_bottom = sh[1] - sp["neck"] + pose.get("head_dy", 0)
    if sp["neck"] > 0:
        _put(arr, capsule_mask((sh[0], sh[1]), (ncx, head_bottom), 2), SKIN_D)
    hx0 = ncx - hw / 2.0 + 0.5
    hy0 = head_bottom - hh
    look = pose.get("look", 0)
    face_m = rect_mask(hx0, hy0 + 1, hx0 + hw, hy0 + hh) | rect_mask(hx0 + 1, hy0, hx0 + hw - 1, hy0 + hh + 0.5)
    _put(arr, face_m, SKIN)
    fx = int(math.floor(hx0 + hw)) - 1
    ey = int(math.floor(hy0 + hh * 0.5)) - look
    _put(arr, rect_mask(fx + 1, ey + 1, fx + 2, ey + 2), SKIN)
    hair = sp["hair"]
    hc = (214, 212, 206) if hair == "white" else HAIR
    hair_m = rect_mask(hx0, hy0 - 0.5, hx0 + hw, hy0 + 2.5) | rect_mask(hx0 - 0.5, hy0 + 1, hx0 + 3, hy0 + hh - 2.5)
    if hair == "curly_small":
        hair_m |= ell_mask(ncx - 0.5, hy0 + 1.6, hw / 2 + 0.8, 2.6)
    elif hair == "afro":
        hair_m |= ell_mask(ncx - 1.0, hy0 + 1.0, hw / 2 + 2.2, 4.0)
    elif hair == "long":
        hair_m |= rect_mask(hx0 - 1, hy0 + 1, hx0 + 3, hy0 + hh + 4)
    _put(arr, hair_m & ~rect_mask(fx - 1, ey - 1, fx + 2, hy0 + hh + 1), hc)
    if sp.get("glasses") and not pose.get("no_glasses"):
        _put(arr, rect_mask(fx - 3, ey, fx + 1, ey + 1), (24, 20, 24))
        _put(arr, rect_mask(fx - 3, ey - 1, fx - 2, ey + 1), (24, 20, 24))
        _put(arr, rect_mask(fx, ey - 1, fx + 1, ey + 1), (24, 20, 24))
        _put(arr, rect_mask(fx - 2, ey - 1, fx, ey), (150, 170, 186))
    else:
        _put(arr, rect_mask(fx - 1, ey, fx, ey + 1), (30, 24, 28))
    if sp.get("stache"):
        _put(arr, rect_mask(fx - 1, ey + 2, fx + 1, ey + 3), hc)
    _put(arr, rect_mask(hx0 + 2, ey, hx0 + 3, ey + 2), SKIN_D)
    if sp.get("hat") == "trilby":
        _put(arr, rect_mask(hx0 - 1.5, hy0 + 0.5, hx0 + hw + 1.5, hy0 + 1.5), (26, 24, 30))
        _put(arr, rect_mask(hx0 + 0.5, hy0 - 2.5, hx0 + hw - 0.5, hy0 + 0.5), (30, 28, 34))
        _put(arr, rect_mask(hx0 + 0.5, hy0 - 0.5, hx0 + hw - 0.5, hy0 + 0.5), (128, 52, 44))
    if sp.get("hp") and pose.get("hp", True):
        _put(arr, capsule_mask((hx0 + 0.5, hy0 - 0.2), (hx0 + hw - 1, hy0 - 0.2), 1), (40, 36, 44))
        _put(arr, rect_mask(hx0 + 1, ey - 1, hx0 + 3, ey + 2), (212, 62, 58))

    _, hand = _arm(arr, (sh[0] + 0.5, sh[1] + 1), pose["armN"], pose["elbN"], sp["uarm"], sp["farm"], sp["arm_w"], arm_up, arm_lo)
    hold = pose.get("hold")
    if hold == "mic":
        _put(arr, capsule_mask((hand[0] - 0.6, hand[1] + 1.4), (hand[0] + 0.6, hand[1] - 1.6), 1), (60, 60, 68))
        _put(arr, ell_mask(hand[0] + 0.8, hand[1] - 2.4, 1.3, 1.3), (150, 150, 158))
    elif hold == "glass":
        _put(arr, rect_mask(hand[0] - 0.5, hand[1] - 3, hand[0] + 1.5, hand[1] + 0.5), (200, 226, 236))
    elif hold == "glasses":
        _put(arr, rect_mask(hand[0], hand[1] - 0.5, hand[0] + 3, hand[1] + 0.5), (24, 20, 24))
    if pose.get("sticks"):
        a = pose["armN"] + pose["elbN"]
        _put(arr, capsule_mask(hand, (hand[0] + math.sin(a + 0.9) * 5, hand[1] + math.cos(a + 0.9) * 5), 1), (226, 200, 150))

    alpha = arr[..., 3] > 0
    dil = alpha.copy()
    dil[1:, :] |= alpha[:-1, :]
    dil[:-1, :] |= alpha[1:, :]
    dil[:, 1:] |= alpha[:, :-1]
    dil[:, :-1] |= alpha[:, 1:]
    _put(arr, dil & ~alpha, OUTLINE)
    return arr, OX, OY


def blit_actor(dst, name, pose, x, foot_y, facing=1, ghost=0.0, tint=None, clip=None):
    """将角色贴入 dst(H,W,4)。ghost>0 为暖象牙记忆残影(85%密度)；ghost<0 为 Bayer 消隐。"""
    arr, ox, oy = render_actor(name, pose)
    if facing < 0:
        arr = arr[:, ::-1]
        ox = CANVAS - 1 - ox
    sp = SPECS[name]
    seat = pose.get("seat")
    if seat is True:
        hip_y = foot_y
    elif seat is not None:
        hip_y = seat
    else:
        hip_y = foot_y - leg_drop(sp, pose) + pose.get("bob", 0.0)
    X0 = int(round(x)) - ox
    Y0 = int(round(hip_y)) - oy
    Hd, Wd = dst.shape[:2]
    sx0, sy0 = max(0, -X0), max(0, -Y0)
    dx0, dy0 = max(0, X0), max(0, Y0)
    dx1, dy1 = min(Wd, X0 + CANVAS), min(Hd, Y0 + CANVAS)
    if dx1 <= dx0 or dy1 <= dy0:
        return
    src = arr[sy0:sy0 + (dy1 - dy0), sx0:sx0 + (dx1 - dx0)]
    m = src[..., 3] > 0
    if clip is not None:
        cx0, cy0, cx1, cy1 = clip
        yy, xx = np.mgrid[dy0:dy1, dx0:dx1]
        m &= (xx >= cx0) & (xx < cx1) & (yy >= cy0) & (yy < cy1)
    rgb = src[..., :3].astype(np.float32)
    if tint is not None:
        col, k = tint
        rgb = rgb * (1.0 - k) + np.array(col, dtype=np.float32) * k
    if ghost < 0:
        m &= (_bayer_region(dy0, dy1, dx0, dx1) < -ghost)
    elif ghost > 0:
        rgb = rgb * 0.72 + np.array((250, 232, 196), dtype=np.float32) * 0.28
        m &= (_bayer_region(dy0, dy1, dx0, dx1) < 0.85 * min(1.0, ghost))
    region = dst[dy0:dy1, dx0:dx1]
    region[m, :3] = np.clip(rgb[m], 0, 255).astype(np.uint8)
    region[m, 3] = 255


def render_qa_sheet(names, out_path, scale=4):
    cols, cw, ch = 12, 40, 60
    img = np.zeros((ch * len(names), cw * cols, 4), dtype=np.uint8)
    img[..., :3] = (150, 160, 170)
    img[..., 3] = 255
    for r, nm in enumerate(names):
        floor = r * ch + 52
        img[floor:floor + 1, :, :3] = (90, 80, 70)
        run = nm == "child"
        for i in range(8):
            ph = i / 8.0 * 2.0 * math.pi
            blit_actor(img, nm, pose_walk(ph, amp=1.0, run=run), i * cw + 20, floor)
        blit_actor(img, nm, pose_stand(), 8 * cw + 20, floor)
        blit_actor(img, nm, pose_sit(seat=floor - 12), 9 * cw + 20, floor)
        blit_actor(img, nm, pose_stand(armN=2.6, elbN=0.5), 10 * cw + 20, floor, facing=-1)
        blit_actor(img, nm, pose_sit(seat=floor - 12, armN=0.35, elbN=2.5, hold="mic"), 11 * cw + 20, floor)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    out = Image.fromarray(img, "RGBA").convert("RGB").resize((img.shape[1] * scale, img.shape[0] * scale), Image.NEAREST)
    out.save(out_path)
    return out.size


def main():
    ap = argparse.ArgumentParser(description="小克像素MV 写实骨骼角色 QA 精灵表生成器")
    ap.add_argument("--output", required=True, help="输出 QA 精灵表 PNG 路径")
    ap.add_argument("--actors", default="child,kid,teen,soul,artist,dreamer,dad,mom,grandpa", help="逗号分隔角色名")
    ap.add_argument("--scale", type=int, default=4, help="最近邻放大倍率（默认 4）")
    args = ap.parse_args()
    names = [s.strip() for s in args.actors.split(",") if s.strip()]
    size = render_qa_sheet(names, args.output, scale=args.scale)
    print(f"OK qa_sprites written to {args.output} ({size[0]}x{size[1]}, {len(names)} actors)")


if __name__ == "__main__":
    main()
