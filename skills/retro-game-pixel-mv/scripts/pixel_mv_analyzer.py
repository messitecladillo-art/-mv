#!/usr/bin/env python3
"""
Retro-Game Pixel MV Analyzer & Audio Prep Toolkit
Subcommands:
  analyze     Reverse-engineer any reference pixel MV (pixel grid period, cuts/ASL,
              10s luma/sat arc, motion cadence, BPM, LUFS, contact sheets & transitions).
  prep-audio  Normalize song to -14 LUFS, optionally prepend a synthesized 2.5s 8-bit
              coin-drop boot intro, extract BPM & Whisper draft lyrics, and scaffold a plan JSON.
"""
import argparse
import json
import math
import os
import subprocess
import sys
import wave

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def synthesize_coin_boot_wav(out_wav: str, duration: float = 2.5, sr: int = 44100, coin_at: float = 1.05):
    """Synthesize a crisp retro 8-bit square-wave arcade coin-drop chime ('B5 -> E6') with clean silence padding."""
    n = int(duration * sr)
    buf = np.zeros(n, dtype=np.float32)

    def add_square(t0, dur, freq, amp=0.28):
        i0 = int(t0 * sr)
        length = min(int(dur * sr), n - i0)
        if length <= 0:
            return
        t = np.arange(length, dtype=np.float32) / sr
        # 25% duty cycle NES pulse wave
        phase = (t * freq) % 1.0
        sq = np.where(phase < 0.25, 1.0, -1.0).astype(np.float32)
        env = np.exp(-t * (6.5 if dur > 0.15 else 3.0))
        # 3ms anti-click ramp
        ramp = min(int(0.003 * sr), length)
        env[:ramp] *= np.linspace(0.0, 1.0, ramp)
        env[-ramp:] *= np.linspace(1.0, 0.0, ramp)
        buf[i0:i0 + length] += sq * env * amp

    # Classic B5 (987.77 Hz, 85ms) -> E6 (1318.51 Hz, 460ms)
    add_square(coin_at, 0.085, 987.77, amp=0.26)
    add_square(coin_at + 0.085, 0.48, 1318.51, amp=0.28)
    # Subtle soft sub-octave shimmer
    add_square(coin_at + 0.085, 0.22, 659.25, amp=0.07)

    stereo = np.stack([buf, buf], axis=1)
    pcm = np.clip(stereo * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return out_wav


def run_ebur128(media_path: str):
    proc = subprocess.run(
        ["ffmpeg", "-i", media_path, "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="ignore"
    )
    info = {}
    for ln in proc.stderr.splitlines():
        s = ln.strip()
        if s.startswith("I:") and "LUFS" in s:
            info["integrated_lufs"] = s.split("I:")[1].strip()
        elif s.startswith("LRA:") and "LU" in s:
            info["lra"] = s.split("LRA:")[1].strip()
        elif s.startswith("Peak:") and "dBFS" in s:
            info["true_peak"] = s.split("Peak:")[1].strip()
    return info


def estimate_pixel_grid(frame_bgr: np.ndarray):
    h, w = frame_bgr.shape[:2]
    crop = frame_bgr[int(h * 0.16):int(h * 0.78), int(w * 0.15):int(w * 0.85)].astype(np.float32)
    dx = np.abs(np.diff(crop, axis=1)).mean(axis=(0, 2))
    dy = np.abs(np.diff(crop, axis=0)).mean(axis=(1, 2))
    sx, sy = {}, {}
    for p in range(2, 15):
        sx[p] = round(float(max(dx[ph::p].mean() / (dx.mean() + 1e-6) for ph in range(p))), 3)
        sy[p] = round(float(max(dy[ph::p].mean() / (dy.mean() + 1e-6) for ph in range(p))), 3)
    return {
        "top_x_period": sorted(sx.items(), key=lambda kv: kv[1], reverse=True)[:3],
        "top_y_period": sorted(sy.items(), key=lambda kv: kv[1], reverse=True)[:3],
    }


def make_contact_sheet(video_path: str, timestamps, out_path: str, cols: int = 6, tw: int = 320, th: int = 180):
    cap = cv2.VideoCapture(video_path)
    rows = max(1, math.ceil(len(timestamps) / cols))
    canvas = Image.new("RGB", (cols * tw, rows * th), (12, 12, 16))
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype(r"C:\Windows\Fonts\consolab.ttf", 14)
    except Exception:
        font = ImageFont.load_default()
    for idx, t in enumerate(timestamps):
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
        ok, fr = cap.read()
        if not ok:
            continue
        im = Image.fromarray(cv2.cvtColor(cv2.resize(fr, (tw, th), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB))
        r, c = divmod(idx, cols)
        x0, y0 = c * tw, r * th
        canvas.paste(im, (x0, y0))
        draw.rectangle([x0 + 4, y0 + 4, x0 + 86, y0 + 22], fill=(0, 0, 0))
        draw.text((x0 + 8, y0 + 5), f"{int(t // 60):02d}:{t % 60:05.2f}", fill=(255, 240, 90), font=font)
    cap.release()
    canvas.save(out_path, quality=90)


def cmd_analyze(args):
    os.makedirs(args.outdir, exist_ok=True)
    video = args.input
    cap = cv2.VideoCapture(video)
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    prev_small, prev_hist = None, None
    diffs, corrs, lumas, sats = [], [], [], []
    zero_motion = 0
    idx = 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        small = cv2.resize(fr, (320, 180), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        lumas.append(float(gray.mean()))
        sats.append(float(hsv[:, :, 1].mean()))
        hist = cv2.calcHist([hsv], [0, 1], None, [16, 16], [0, 180, 0, 256])
        cv2.normalize(hist, hist)
        if prev_small is not None:
            mad = float(np.abs(small.astype(np.float32) - prev_small.astype(np.float32)).mean())
            corr = float(cv2.compareHist(prev_hist, hist, cv2.HISTCMP_CORREL))
            diffs.append(mad)
            corrs.append(corr)
            if mad < 0.35:
                zero_motion += 1
        else:
            diffs.append(0.0)
            corrs.append(1.0)
        prev_small, prev_hist = small, hist
        idx += 1

    dur = idx / fps
    diffs_arr = np.array(diffs)
    corrs_arr = np.array(corrs)

    cuts = []
    last_cut = -8
    for i in range(1, len(diffs_arr) - 1):
        is_peak = diffs_arr[i] > diffs_arr[i - 1] * 1.3 and diffs_arr[i] >= diffs_arr[i + 1]
        if (diffs_arr[i] > 18.0 or (diffs_arr[i] > 10.0 and corrs_arr[i] < 0.85)) and is_peak and (i - last_cut >= 8):
            cuts.append({"frame": int(i), "t": round(i / fps, 3), "mad": round(float(diffs_arr[i]), 2), "corr": round(float(corrs_arr[i]), 3)})
            last_cut = i

    cut_ts = [0.0] + [c["t"] for c in cuts] + [round(dur, 3)]
    shot_durs = [round(cut_ts[i + 1] - cut_ts[i], 3) for i in range(len(cut_ts) - 1)]

    # Sample 6 frames across the video for pixel grid periodicity
    grid_samples = {}
    for frac in [0.08, 0.20, 0.35, 0.55, 0.75, 0.90]:
        t = round(dur * frac, 2)
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
        ok, fr = cap.read()
        if ok:
            grid_samples[f"{t:.1f}s"] = estimate_pixel_grid(fr)

    # 10s chromatic/luma macro arc
    arc_10s = []
    for s in range(0, int(dur), 10):
        s0, s1 = int(s * fps), min(idx, int((s + 10) * fps))
        if s1 <= s0:
            continue
        arc_10s.append({
            "window": f"{s:03d}-{min(int(dur), s + 10):03d}s",
            "luma": round(float(np.mean(lumas[s0:s1])), 1),
            "sat": round(float(np.mean(sats[s0:s1])), 1),
            "cuts": sum(1 for c in cuts if s <= c["t"] < s + 10),
        })

    # Transition anatomy strip for top 6 strongest cuts
    top_cuts = sorted(cuts, key=lambda c: c["mad"], reverse=True)[:6]
    tw, th = 256, 144
    t_canvas = Image.new("RGB", (tw * 7, max(1, len(top_cuts)) * th), (0, 0, 0))
    tdraw = ImageDraw.Draw(t_canvas)
    for r, c in enumerate(top_cuts):
        for col, df in enumerate([-6, -3, -1, 0, 1, 3, 6]):
            cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, min(idx - 1, c["frame"] + df)))
            ok, fr = cap.read()
            if not ok:
                continue
            im = Image.fromarray(cv2.cvtColor(cv2.resize(fr, (tw, th)), cv2.COLOR_BGR2RGB))
            t_canvas.paste(im, (col * tw, r * th))
            tdraw.rectangle([col * tw + 2, r * th + 2, col * tw + 110, r * th + 18], fill=(0, 0, 0))
            tdraw.text((col * tw + 4, r * th + 3), f"{c['t']:.1f}s {df:+d}f", fill=(255, 240, 80))
    cap.release()
    t_canvas.save(os.path.join(args.outdir, "transitions_grid.jpg"), quality=90)

    # Overview contact sheet (up to 36 evenly spaced frames)
    n_ov = min(36, max(12, int(dur // 4)))
    ov_ts = [round(t, 2) for t in np.linspace(0.5, max(1.0, dur - 0.5), n_ov)]
    make_contact_sheet(video, ov_ts, os.path.join(args.outdir, "overview_grid.jpg"), cols=6)

    # Audio loudness & BPM
    lufs = run_ebur128(video)
    bpm = None
    try:
        import librosa
        tmp_wav = os.path.join(args.outdir, "_tmp_bpm.wav")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", video, "-vn", "-ac", "1", "-ar", "22050", tmp_wav], check=True)
        y, sr = librosa.load(tmp_wav, sr=22050, mono=True)
        tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
        bpm = round(float(tempo[0]) if hasattr(tempo, "__len__") else float(tempo), 2)
        os.remove(tmp_wav)
    except Exception:
        pass

    metrics = {
        "video": {"path": video, "w": w, "h": h, "fps": round(fps, 3), "frames": idx, "duration": round(dur, 3)},
        "audio": {"lufs": lufs, "estimated_bpm": bpm},
        "motion": {
            "mean_mad": round(float(diffs_arr.mean()), 3),
            "median_mad": round(float(np.median(diffs_arr)), 3),
            "zero_motion_pct": round(100.0 * zero_motion / max(1, idx), 2),
            "mean_luma": round(float(np.mean(lumas)), 1),
            "mean_sat": round(float(np.mean(sats)), 1),
        },
        "cuts_count": len(cuts),
        "shot_durs": {
            "mean": round(float(np.mean(shot_durs)), 3),
            "median": round(float(np.median(shot_durs)), 3),
            "p25": round(float(np.percentile(shot_durs, 25)), 3),
            "p75": round(float(np.percentile(shot_durs, 75)), 3),
            "max": round(float(np.max(shot_durs)), 3),
        },
        "pixel_grid_periods": grid_samples,
        "macro_arc_10s": arc_10s,
        "cuts": cuts,
    }
    out_json = os.path.join(args.outdir, "metrics.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)
    print(json.dumps({k: metrics[k] for k in ["video", "audio", "motion", "cuts_count", "shot_durs"]}, ensure_ascii=False, indent=2))
    print(f"Saved: {out_json}")


def cmd_prep_audio(args):
    os.makedirs(args.outdir, exist_ok=True)
    norm_wav = os.path.join(args.outdir, "song_norm_44k.wav")
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", args.audio,
        "-vn", "-af", "loudnorm=I=-14:TP=-1.2:LRA=9",
        "-ar", "44100", "-ac", "2", "-acodec", "pcm_s16le", norm_wav
    ], check=True)

    boot_offset = 0.0
    final_wav = norm_wav
    if args.with_coin_boot:
        boot_offset = float(args.boot_dur)
        boot_wav = os.path.join(args.outdir, "boot_coin_sfx.wav")
        synthesize_coin_boot_wav(boot_wav, duration=boot_offset, sr=44100, coin_at=boot_offset * 0.42)
        final_wav = os.path.join(args.outdir, "master_with_boot.wav")
        subprocess.run([
            "ffmpeg", "-y", "-v", "error",
            "-i", boot_wav, "-i", norm_wav,
            "-filter_complex", "[0:a][1:a]concat=n=2:v=0:a=1[a]",
            "-map", "[a]", "-ar", "44100", "-ac", "2", "-acodec", "pcm_s16le", final_wav
        ], check=True)

    # Probe final duration
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", final_wav],
        capture_output=True, text=True, check=True
    )
    total_dur = round(float(probe.stdout.strip()), 3)

    # Optional Whisper lyrics draft
    lyrics = []
    if not args.no_whisper:
        try:
            import whisper
            model = whisper.load_model("small")
            res = model.transcribe(norm_wav, language=args.language)
            for seg in res.get("segments", []):
                txt = seg["text"].strip()
                if txt:
                    lyrics.append({
                        "start": round(seg["start"] + boot_offset, 2),
                        "end": round(seg["end"] + boot_offset, 2),
                        "text": txt
                    })
        except Exception as e:
            print(f"[warn] Whisper skipped: {e}", file=sys.stderr)

    # Scaffold starter 5-act plan
    d = total_dur
    b = max(2.5, boot_offset)
    body = max(10.0, d - b - 5.0)
    plan = {
        "meta": {
            "title": args.title,
            "subtitle": "2P CO-OP MODE",
            "song_title": args.title,
            "artist": args.artist,
            "story_tag": f"故事：《{args.title}》",
            "credit_line": "像素动画 MV · 原创剧情",
            "width": 1920,
            "height": 1080,
            "fps": 30,
            "lyric_box_theme": "parchment"
        },
        "characters": {
            "p1": {"name": "1P", "hair": "#261816", "skin": "#F5C7A3", "shirt": "#3D5A80", "pants": "#252936", "shoes": "#F2ECE4", "accessory": None, "long_hair": False},
            "p2": {"name": "2P", "hair": "#3B2118", "skin": "#F8D1B2", "shirt": "#FFD13B", "pants": "#FFD13B", "shoes": "#D9383A", "accessory": "#FF6B8B", "long_hair": True}
        },
        "scenes": [
            {"id": "s01_boot", "type": "arcade_boot", "start": 0.0, "end": round(b, 2), "transition_in": "hard_cut", "params": {"title": args.title, "subtitle": "PRESS START", "coin_drop_t": round(b * 0.42, 2)}},
            {"id": "s02_act1_comic", "type": "comic_panels", "start": round(b, 2), "end": round(b + body * 0.14, 2), "transition_in": "vertical_pan", "params": {"layout": "3_panel_break", "shop_signs": ["花店", "唱片行"], "onomatopoeia": "咔嚓"}},
            {"id": "s03_act2_boss", "type": "boss_fight", "start": round(b + body * 0.14, 2), "end": round(b + body * 0.24, 2), "transition_in": "hard_cut", "params": {"boss_name": "孤独怪"}},
            {"id": "s04_act2_platformer", "type": "platformer", "start": round(b + body * 0.24, 2), "end": round(b + body * 0.42, 2), "transition_in": "white_flash", "params": {"stage_label": "1-1", "rainbow_bridge": True}},
            {"id": "s05_act3_mono", "type": "parallax_street", "start": round(b + body * 0.42, 2), "end": round(b + body * 0.56, 2), "transition_in": "crossfade", "params": {"palette": "mono_flashback", "actors": ["p1"], "signs": ["MY ONLY"]}},
            {"id": "s06_act3_photo", "type": "photo_grid", "start": round(b + body * 0.56, 2), "end": round(b + body * 0.68, 2), "transition_in": "hard_cut", "params": {"badge_text": "— 2P ♥ 双人模式 —"}},
            {"id": "s07_act4_vortex", "type": "surreal_vortex", "start": round(b + body * 0.68, 2), "end": round(b + body * 0.78, 2), "transition_in": "pixel_dissolve", "params": {"mode": "vortex", "achievement": {"show_t": 2.0, "title": "成就解锁", "points": "+100", "desc": "双人模式"}}},
            {"id": "s08_act4_slot", "type": "slot_machine", "start": round(b + body * 0.78, 2), "end": round(b + body * 0.86, 2), "transition_in": "hard_cut", "params": {"machine_title": "命运老虎机", "reels": ["对", "♥", "福", "你"]}},
            {"id": "s09_act5_ferris", "type": "amusement_ferris", "start": round(b + body * 0.86, 2), "end": round(d - 5.0, 2), "transition_in": "crossfade", "params": {"stall_sign": "爆米花", "sky_neon": "MY ONLY", "fireworks": True}},
            {"id": "s10_outro", "type": "continue_outro", "start": round(d - 5.0, 2), "end": round(d, 2), "transition_in": "hard_cut", "params": {"continue_dur": 2.2, "players_line": "1P ♥ 2P", "end_mark": "— 完 —"}}
        ],
        "lyrics": lyrics
    }
    plan_path = os.path.join(args.outdir, "storyboard_plan.json")
    with open(plan_path, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)
    print(json.dumps({"master_audio": final_wav, "duration": total_dur, "boot_offset": boot_offset, "lyrics_detected": len(lyrics), "plan_json": plan_path}, ensure_ascii=False, indent=2))


def main():
    p = argparse.ArgumentParser(description="Retro-Game Pixel MV Analyzer & Audio Prep Toolkit")
    sub = p.add_subparsers(dest="cmd", required=True)

    pa = sub.add_parser("analyze", help="Reverse-engineer a reference pixel MV")
    pa.add_argument("--input", required=True)
    pa.add_argument("--outdir", required=True)
    pa.set_defaults(func=cmd_analyze)

    pp = sub.add_parser("prep-audio", help="Normalize audio, add 8-bit coin boot, and scaffold plan JSON")
    pp.add_argument("--audio", required=True)
    pp.add_argument("--outdir", required=True)
    pp.add_argument("--with-coin-boot", action="store_true")
    pp.add_argument("--boot-dur", type=float, default=2.5)
    pp.add_argument("--title", default="双人模式")
    pp.add_argument("--artist", default="原创")
    pp.add_argument("--language", default="zh")
    pp.add_argument("--no-whisper", action="store_true")
    pp.set_defaults(func=cmd_prep_audio)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
