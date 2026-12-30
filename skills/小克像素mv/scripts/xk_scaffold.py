# -*- coding: utf-8 -*-
"""
xk_scaffold.py — 小克像素MV 工程脚手架 CLI（字体拉取、音频探测、双层网格工程骨架初始化）。
"""
import argparse, json, math, os, shutil, subprocess, sys, urllib.request

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ACTOR_SRC = os.path.join(SKILL_DIR, "scripts", "xk_actor_lib.py")
ZPIX_URL = "https://github.com/SolidZORO/zpix-pixel-font/releases/download/v3.1.10/zpix.ttf"


def ensure_font(out_path):
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    if os.path.exists(out_path) and os.path.getsize(out_path) > 1_000_000:
        return out_path
    # 优先检查本地已有缓存
    candidates = [
        os.path.join(SKILL_DIR, "resources", "zpix.ttf"),
        os.path.expanduser("~/.cache/code-mv-skills/zpix.ttf"),
    ]
    for c in candidates:
        if os.path.exists(c) and os.path.getsize(c) > 1_000_000:
            shutil.copy2(c, out_path)
            return out_path
    req = urllib.request.Request(ZPIX_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=90) as r:
        data = r.read()
    with open(out_path, "wb") as f:
        f.write(data)
    if os.path.getsize(out_path) < 1_000_000:
        raise RuntimeError(f"Downloaded zpix.ttf too small: {os.path.getsize(out_path)} bytes")
    return out_path


def probe_audio(audio_path):
    raw = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration:stream=codec_name,sample_rate,bit_rate,channels",
        "-of", "json", audio_path,
    ], text=True)
    meta = json.loads(raw)
    dur_s = float(meta["format"]["duration"])
    st = meta["streams"][0] if meta.get("streams") else {}
    return {
        "duration_s": round(dur_s, 3),
        "codec": st.get("codec_name", "unknown"),
        "sample_rate": int(st.get("sample_rate", 0) or 0),
        "bit_rate_kbps": round(int(st.get("bit_rate", 0) or 0) / 1000.0, 1),
    }


CORE_TEMPLATE = '''# -*- coding: utf-8 -*-
"""
core_template.py — 小克像素MV 核心时间轴模板（480x270 世界 x4 + 640x360 UI x3 = 1920x1080）。
请根据歌曲歌词填写 SPEED_SEG、AGE_EVENTS 与 TOD 昼夜表。
"""
import json, math, os
import numpy as np
from PIL import ImageFont

BASE = os.path.dirname(os.path.abspath(__file__))
PLAN = os.path.join(BASE, "plan.json")
ORIG_AUDIO = os.path.join(BASE, "audio", "{audio_name}")
FONT_PX = os.path.join(BASE, "fonts", "zpix.ttf")

W, H = 480, 270
UW, UH = 640, 360
OUT_W, OUT_H = 1920, 1080
FPS = 30
TOTAL_FRAMES = {total_frames}
TOTAL_DUR = {total_dur:.4f}
FLOOR = 226
HORIZON = 168
OUTLINE = (30, 24, 30)

def clamp(v, a=0.0, b=1.0): return a if v < a else b if v > b else v
def lerp(a, b, k): return a + (b - a) * k
def lerpc(c1, c2, k): return tuple(int(round(c1[i] + (c2[i] - c1[i]) * k)) for i in range(3))
def sstep(e0, e1, x):
    if e1 == e0: return 1.0 if x >= e1 else 0.0
    k = clamp((x - e0) / (e1 - e0))
    return k * k * (3 - 2 * k)
def win(t, a, b, fade=0.4): return sstep(a - fade, a, t) * (1.0 - sstep(b, b + fade, t))
def shade(c, k): return tuple(int(clamp(v * k, 0, 255)) for v in c)

BAYER4 = (np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], dtype=np.float32) + 0.5) / 16.0
BAYER_W = np.tile(BAYER4, (H // 4 + 1, W // 4 + 1))[:H, :W]

_FONT_CACHE = {{}}
def pfont(size=12):
    if size not in _FONT_CACHE:
        _FONT_CACHE[size] = ImageFont.truetype(FONT_PX, size)
    return _FONT_CACHE[size]

# 1. 按歌词节拍填写角色水平速度段 (t0, t1, vx_px_per_sec)
SPEED_SEG = [
    (12.0, {mid_t:.2f}, 20.0),
    ({mid_t:.2f}, {end_walk_t:.2f}, 16.0),
]
CHAR_X0 = 186.0

def _build_paths():
    n = TOTAL_FRAMES + 1
    ts = np.arange(n) / FPS
    v = np.zeros(n, dtype=np.float64)
    for a, b, s in SPEED_SEG:
        v[(ts >= a) & (ts < b)] = s
    k = int(0.5 * FPS)
    ker = np.hanning(2 * k + 1); ker /= ker.sum()
    vs = np.convolve(np.pad(v, (k, k), mode="edge"), ker, mode="valid")
    x = CHAR_X0 + np.concatenate([[0.0], np.cumsum(vs[:-1] / FPS)])
    return ts, vs, x

_TS, CHAR_V, CHAR_X = _build_paths()

def char_x(t):
    f = clamp(t * FPS, 0, TOTAL_FRAMES)
    i = int(f); fr = f - i
    return CHAR_X[i] * (1 - fr) + CHAR_X[min(i + 1, TOTAL_FRAMES)] * fr

def char_v(t):
    return CHAR_V[int(clamp(round(t * FPS), 0, TOTAL_FRAMES))]

W_LOOP = char_x({end_walk_t:.2f}) - 140.0

def _build_cam():
    n = TOTAL_FRAMES + 1
    target = CHAR_X - 0.42 * W + np.clip(CHAR_V, -30, 30) * 0.9
    cam = np.zeros(n)
    c, cv, om, dt = 0.0, 0.0, 1.15, 1.0 / FPS
    for i in range(n):
        a = om * om * (target[i] - c) - 2 * om * cv
        cv += a * dt; c += cv * dt; cam[i] = c
    w0 = np.array([sstep(10.0, 16.0, t) for t in _TS])
    cam = np.maximum(cam * w0, 0.0)
    w1 = np.array([sstep({end_walk_t:.2f}, {end_lock_t:.2f}, t) for t in _TS])
    return cam * (1 - w1) + W_LOOP * w1

CAM_X = _build_cam()

def cam_x(t):
    f = clamp(t * FPS, 0, TOTAL_FRAMES)
    i = int(f); fr = f - i
    return CAM_X[i] * (1 - fr) + CAM_X[min(i + 1, TOTAL_FRAMES)] * fr

def matte_px(t):
    o = sstep({chorus_t:.2f}, {chorus_t1:.2f}, t)
    c = sstep({end_close_t:.2f}, {end_lock_t:.2f}, t)
    return 60.0 * (1 - o) + 60.0 * c
'''


def cmd_init(args):
    pdir = os.path.abspath(args.project_dir)
    aud_dir = os.path.join(pdir, "audio")
    fnt_dir = os.path.join(pdir, "fonts")
    os.makedirs(aud_dir, exist_ok=True)
    os.makedirs(fnt_dir, exist_ok=True)

    if not os.path.exists(args.audio):
        raise FileNotFoundError(f"Audio not found: {args.audio}")
    aud_dst = os.path.join(aud_dir, os.path.basename(args.audio))
    if os.path.abspath(args.audio) != os.path.abspath(aud_dst):
        shutil.copy2(args.audio, aud_dst)

    info = probe_audio(aud_dst)
    total_frames = int(math.ceil(info["duration_s"] * 30.0 / 6.0) * 6)
    total_dur = total_frames / 30.0

    font_path = ensure_font(os.path.join(fnt_dir, "zpix.ttf"))
    actor_dst = os.path.join(pdir, "actor_lib.py")
    shutil.copy2(ACTOR_SRC, actor_dst)

    plan_path = os.path.join(pdir, "plan.json")
    plan_data = {
        "title": args.title,
        "artist": args.artist,
        "fps": 30,
        "total_dur": round(total_dur, 4),
        "total_frames": total_frames,
        "recommended_workers": args.workers,
        "lyrics": [],
    }
    with open(plan_path, "w", encoding="utf-8") as f:
        json.dump(plan_data, f, ensure_ascii=False, indent=2)

    core_path = os.path.join(pdir, "core_template.py")
    end_lock_t = max(24.0, total_dur - 8.0)
    chorus_t = min(60.0, total_dur * 0.28)
    with open(core_path, "w", encoding="utf-8") as f:
        f.write(CORE_TEMPLATE.format(
            audio_name=os.path.basename(aud_dst),
            total_frames=total_frames,
            total_dur=total_dur,
            mid_t=total_dur * 0.5,
            end_walk_t=max(20.0, total_dur - 16.0),
            end_lock_t=end_lock_t,
            end_close_t=max(0.0, end_lock_t - 3.0),
            chorus_t=chorus_t,
            chorus_t1=chorus_t + 1.3,
        ))

    manifest_path = os.path.join(pdir, "scaffold_manifest.json")
    manifest = {
        "project_dir": pdir,
        "audio": aud_dst,
        "audio_info": info,
        "total_frames": total_frames,
        "total_dur_s": round(total_dur, 4),
        "font": font_path,
        "actor_lib": actor_dst,
        "plan": plan_path,
        "core_template": core_path,
    }
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f"OK scaffold initialized -> {manifest_path}")


def main():
    ap = argparse.ArgumentParser(description="小克像素MV 工程初始化与字体拉取 CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_f = sub.add_parser("ensure-font", help="确保 Zpix 12px 点阵字体就绪")
    p_f.add_argument("--output", required=True, help="目标 zpix.ttf 路径")

    p_i = sub.add_parser("init", help="初始化新歌小克像素MV工程骨架")
    p_i.add_argument("--project-dir", required=True, help="工程根目录")
    p_i.add_argument("--audio", required=True, help="原始歌曲音频路径")
    p_i.add_argument("--title", required=True, help="歌曲名")
    p_i.add_argument("--artist", required=True, help="歌手名")
    p_i.add_argument("--workers", type=int, default=6, help="安全压制进程数（Windows 推荐 6）")

    args = ap.parse_args()
    try:
        if args.cmd == "ensure-font":
            p = ensure_font(args.output)
            print(f"OK zpix font ready -> {p}")
        elif args.cmd == "init":
            cmd_init(args)
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
