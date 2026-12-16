#!/usr/bin/env python3
"""以已定长、无字的 01.mp4、02.mp4… 和独立字卡组成 1080p30 宣传片。"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

import cv2 as cv
import numpy as np

from arc import check, cues, read_rows, W, H, FPS


def assemble(args):
    ff = [args.ffmpeg, "-v", "error", "-xerror", "-nostdin", "-n"]
    rows = read_rows(args.table)
    check(rows)
    cards = read_rows(args.cards/"cues.tsv")
    if args.output.exists():
        raise ValueError(f"目标已存在，请换档名。{args.output}")
    if not args.output.name.lower().endswith(".mp4"):
        raise ValueError("输出档请使用 .mp4")
    expected = [(i, a, b, z, e) for i, a, b, z, e, _ in cues(rows)]
    actual = [(int(c["shot"]), int(c["start"]), int(c["end"]), c["zh"], c["en"]) for c in cards]
    if expected != actual:
        raise ValueError("时间表与字卡不同步，请重新执行 titles")
    for n, r in enumerate(rows, 1):
        path = args.clips/f"{n:02}.mp4"
        cap = cv.VideoCapture(str(path))
        props = [cap.get(k) for k in (3, 4, 5, 7)]
        cap.release()
        length = int(r["end"]) - int(r["start"])
        if (props[:2] != [W, H] or abs(props[2]-FPS) > .001 or props[3] != length):
            raise ValueError(f"需有 {path}，尺寸 {W}×{H}，{FPS} fps，恰好 {length} 格，读到 {props}")
    if args.audio and not args.audio.is_file():
        raise ValueError("找不到配乐档")
    if args.copy_aac and not args.audio:
        raise ValueError("--copy-aac 需要 --audio")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    count = int(rows[-1]["end"])
    audio = ["-an"]
    if args.audio:
        audio = ["-i", str(args.audio), "-map", "0:v:0", "-map", "1:a:0"]
        audio += ["-c:a", "copy"] if args.copy_aac else ["-af", "apad", "-c:a", "aac", "-b:a", "256k"]
    y, x = np.ogrid[:H, :W]
    vignette = (.04*((y-501)**2/590**2+(x-960)**2/960**2)).astype("f")
    focus = np.exp(-((x-960)/580)**2-((y-338)/222)**2).astype("f")
    starts = {int(c["start"]): c["file"] for c in cards}
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        temp = Path(tmp)/"film.mp4"
        cmd = ff + ["-f", "rawvideo", "-s", f"{W}x{H}", "-pix_fmt", "bgr24", "-r", str(FPS),
                    "-i", "pipe:0", *audio, "-map_metadata", "-1", "-t", f"{count/FPS:.8f}",
                    "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264",
                    "-crf", "14", "-preset", "fast", "-pix_fmt", "yuv420p", "-colorspace", "bt709",
                    "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart", str(temp)]
        with sp.Popen(cmd, stdin=sp.PIPE) as writer:
            for n, r in enumerate(rows, 1):
                path = args.clips/f"{n:02}.mp4"
                s = 1-vignette-float(r.get("shade") or 0)*focus
                shade = cv.merge([np.clip(s, 0, 1)]*3)
                decode = ff + ["-i", str(path), "-map", "0:v:0", "-an", "-pix_fmt", "bgr24",
                               "-fps_mode", "passthrough", "-f", "rawvideo", "pipe:1"]
                with sp.Popen(decode, stdout=sp.PIPE) as reader:
                    for frame in range(int(r["start"]), int(r["end"])):
                        data = reader.stdout.read(H*W*3)
                        if len(data) != H*W*3:
                            raise ValueError(f"第 {n} 镜提早结束")
                        if frame in starts:
                            card = cv.imread(str(args.cards/starts[frame]), cv.IMREAD_UNCHANGED)
                            if card is None or card.shape != (H, W, 4):
                                raise ValueError(f"无效字卡 {starts[frame]}")
                            left, top, w, h = cv.boundingRect(card[:, :, 3].copy())
                            roi = np.s_[top:top+h, left:left+w]
                            crop = card[roi]
                            alpha = crop[:, :, 3:].astype("f")/255
                            weight, add = 1-alpha, crop[:, :, :3]*alpha
                        f = cv.multiply(np.frombuffer(data, "uint8").reshape(H, W, 3), shade, dtype=cv.CV_8U)
                        f[roi] = np.rint(f[roi]*weight+add).astype("uint8")
                        writer.stdin.write(f.tobytes())
                    if reader.stdout.read(1):
                        raise ValueError(f"第 {n} 镜多出画格")
                if reader.returncode:
                    raise ValueError(f"第 {n} 镜解码错误")
        if writer.returncode:
            raise ValueError("输出失败，请检查 FFmpeg 讯息")
        sp.run(ff+["-i", str(temp), "-f", "null", "-"], check=True)
        temp.rename(args.output)
    print(f"输出 {len(rows)} 镜，共 {count} 格。{args.output}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("table", "clips", "cards", "output"):
        p.add_argument(name, type=Path)
    p.add_argument("--ffmpeg", default=os.getenv("FFMPEG") or shutil.which("ffmpeg") or "ffmpeg")
    p.add_argument("--audio", type=Path)
    p.add_argument("--copy-aac", action="store_true", help="沿用已配好相同长度的 AAC 音讯")
    cv.setNumThreads(3)
    try:
        assemble(p.parse_args())
    except (OSError, ValueError, KeyError, sp.CalledProcessError, cv.error) as e:
        p.exit(2, f"输出中止。{e}\n")
