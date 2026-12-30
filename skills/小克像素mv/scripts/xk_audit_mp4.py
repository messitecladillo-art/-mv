# -*- coding: utf-8 -*-
"""
xk_audit_mp4.py — 小克像素MV 通用成片 1080p MP4 技术审计 + 实片抽帧/音频切片提取 CLI。
"""
import argparse, json, os, subprocess, sys
import numpy as np
from PIL import Image


def probe(mp4_path):
    raw = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", mp4_path
    ], text=True)
    return json.loads(raw)


def decode_frame(mp4_path, t_sec, out_png=None):
    if out_png is None:
        raw = subprocess.check_output([
            "ffmpeg", "-v", "error", "-ss", f"{t_sec:.3f}", "-i", mp4_path,
            "-map", "0:v:0", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"
        ])
        return np.frombuffer(raw, dtype=np.uint8).reshape((1080, 1920, 3))
    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-ss", f"{t_sec:.3f}", "-i", mp4_path,
        "-map", "0:v:0", "-frames:v", "1", out_png
    ], check=True)
    return np.asarray(Image.open(out_png).convert("RGB"))


def main():
    ap = argparse.ArgumentParser(description="小克像素MV 1080p 成片自动化终检 CLI")
    ap.add_argument("--mp4", required=True, help="待检 MP4 文件路径")
    ap.add_argument("--expected-frames", type=int, required=True, help="预期总帧数（必填）")
    ap.add_argument("--output", required=True, help="审计 JSON 报告输出路径")
    ap.add_argument("--showcase-dir", default=None, help="可选：实片解码关键帧输出目录")
    ap.add_argument("--showcase-ts", default="", help="可选：逗号分隔抽帧时间戳（秒）")
    ap.add_argument("--audio-slices-dir", default=None, help="可选：首/中/尾三段 MP3 抽提输出目录")
    ap.add_argument("--min-mean-mae", type=float, default=1.0, help="0.5s 帧差均值下限（默认 1.0）")
    args = ap.parse_args()

    if not os.path.exists(args.mp4):
        print(f"ERROR: MP4 not found: {args.mp4}", file=sys.stderr)
        sys.exit(1)

    meta = probe(args.mp4)
    streams = meta["streams"]
    v_list = [s for s in streams if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")]
    v_pic = [s for s in streams if s["codec_type"] == "video" and s.get("disposition", {}).get("attached_pic")]
    a_list = [s for s in streams if s["codec_type"] == "audio"]
    if not v_list or not a_list:
        print("ERROR: Missing video or audio stream", file=sys.stderr)
        sys.exit(1)
    v_main, a_main = v_list[0], a_list[0]

    w, h = int(v_main["width"]), int(v_main["height"])
    fps = v_main.get("r_frame_rate")
    pix_fmt = v_main.get("pix_fmt")
    cs = v_main.get("color_space")
    nb_frames = int(v_main.get("nb_frames", 0))
    v_dur = float(v_main.get("duration", meta["format"]["duration"]))
    a_dur = float(a_main.get("duration", meta["format"]["duration"]))
    delta = abs(v_dur - a_dur)
    size_mb = os.path.getsize(args.mp4) / (1024.0 * 1024.0)

    diffs = []
    black_frames = 0
    end_scan = max(6, int(v_dur) - 2)
    for ts in range(4, end_scan, 5):
        f1 = decode_frame(args.mp4, ts).astype(np.float32)
        f2 = decode_frame(args.mp4, min(v_dur - 0.1, ts + 0.5)).astype(np.float32)
        if f1.mean() < 3.0 or f2.mean() < 3.0:
            black_frames += 1
        diffs.append(float(np.mean(np.abs(f2 - f1))))

    mean_mae = float(np.mean(diffs)) if diffs else 0.0
    min_mae = float(np.min(diffs)) if diffs else 0.0

    showcase_paths = []
    if args.showcase_dir and args.showcase_ts.strip():
        os.makedirs(args.showcase_dir, exist_ok=True)
        for idx, raw_t in enumerate(args.showcase_ts.split(","), 1):
            t_val = float(raw_t.strip())
            out_p = os.path.join(args.showcase_dir, f"frame_{idx:02d}_{t_val:06.2f}s.png")
            decode_frame(args.mp4, t_val, out_p)
            showcase_paths.append(out_p)

    audio_slices = []
    if args.audio_slices_dir:
        os.makedirs(args.audio_slices_dir, exist_ok=True)
        mid_st = max(0.0, v_dur * 0.72)
        end_st = max(0.0, v_dur - 8.4)
        for name, st, dur in (("head.mp3", 0.0, 6.0), ("mid.mp3", mid_st, 8.0), ("end.mp3", end_st, 8.4)):
            out_a = os.path.join(args.audio_slices_dir, name)
            subprocess.run([
                "ffmpeg", "-y", "-v", "error", "-ss", f"{st:.2f}", "-t", f"{dur:.2f}",
                "-i", args.mp4, "-map", "0:a:0", "-c:a", "libmp3lame", "-b:a", "192k", out_a
            ], check=True)
            audio_slices.append(out_a)

    ok = (
        w == 1920 and h == 1080 and fps == "30/1" and pix_fmt == "yuv420p"
        and cs == "bt709" and nb_frames == args.expected_frames and len(v_pic) > 0
        and a_main.get("codec_name") == "aac" and int(a_main.get("sample_rate", 0)) == 48000
        and delta < 0.05 and black_frames == 0 and mean_mae > args.min_mean_mae
    )
    report = {
        "file": os.path.abspath(args.mp4),
        "size_mb": round(size_mb, 2),
        "resolution": f"{w}x{h}",
        "fps": fps,
        "pix_fmt": pix_fmt,
        "color_space": cs,
        "nb_frames": nb_frames,
        "expected_frames": args.expected_frames,
        "attached_pic": len(v_pic) > 0,
        "audio_codec": a_main.get("codec_name"),
        "audio_sr": int(a_main.get("sample_rate", 0)),
        "audio_kbps": round(int(a_main.get("bit_rate", 0) or 0) / 1000.0, 1),
        "video_dur_s": round(v_dur, 3),
        "audio_dur_s": round(a_dur, 3),
        "av_delta_s": round(delta, 3),
        "black_frames": black_frames,
        "mean_0.5s_mae": round(mean_mae, 2),
        "min_0.5s_mae": round(min_mae, 3),
        "showcase_frames": showcase_paths,
        "audio_slices": audio_slices,
        "verdict": "PASS" if ok else "FAIL",
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"VERDICT: {report['verdict']} -> {args.output} ({report['size_mb']} MB, av_delta={report['av_delta_s']}s, mae={report['mean_0.5s_mae']})")
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
