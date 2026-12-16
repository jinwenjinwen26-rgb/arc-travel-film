#!/usr/bin/env python3
"""检查 1080p30 成片的画格与动态，输出逐镜首中尾图及复查清单。"""
import argparse
import csv
import json
from pathlib import Path

import cv2 as cv
import numpy as np


def timeline(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        if not {"shot", "start", "end", "zh", "en", "kind"} <= set(reader.fieldnames or []):
            raise ValueError("TSV 应含 shot、start、end、zh、en、kind 栏")
        rows = list(reader)
    if not rows:
        raise ValueError("镜头表没有资料")
    cursor = 0
    for n, row in enumerate(rows, 2):
        try:
            start, end = int(row["start"]), int(row["end"])
        except (TypeError, ValueError):
            raise ValueError(f"TSV 第 {n} 列的 start 和 end 须为整数")
        if start != cursor or end <= start:
            raise ValueError(f"TSV 第 {n} 列应从第 {cursor} 格开始，end 不含且须大于 start")
        row.update(start=start, end=end)
        cursor = end
    return rows


def step(a, b):
    # 以 4 × 3 分区各投一票，避免前景局部的密集纹理冒充全幅位移。
    points = cv.goodFeaturesToTrack(a, 360, .007, 10, blockSize=5)
    if points is None:
        return np.zeros(2)
    moved, ok, err = cv.calcOpticalFlowPyrLK(a, b, points, None, winSize=(19, 19), maxLevel=2)
    use = (ok[:, 0] > 0) & (err[:, 0] < 23)
    p = points[use, 0]
    offsets = (moved[use, 0] - p) * 3  # 还原到 1920 × 1080 像素
    tile = (p[:, 0] // 160 + 4 * (p[:, 1] // 120)).astype(int)
    ids = np.flatnonzero(np.bincount(tile) >= 3)
    if len(ids) < 5:
        return np.zeros(2)
    votes = np.array([np.median(offsets[tile == k], axis=0) for k in ids])
    center = np.median(votes, axis=0)
    speed = np.linalg.norm(center)
    agree = ids[np.linalg.norm(votes - center, axis=1) <= max(.45, speed * .32)]
    if (speed < .7 or len(agree) < max(5, .65 * len(ids))
            or np.ptp(agree // 4) < 2 or np.ptp(agree % 4) < 2):
        return np.zeros(2)
    return center


def inspect(cap, row):
    start, end = row["start"], row["end"]
    samples = [start, (start + end) // 2, end - 1]
    thumbs, fractions, vectors = {}, [], []
    prev = None
    for t in range(start, end):
        ok, frame = cap.read()
        if not ok:
            raise ValueError(f"第 {t} 格解码失败或过早结束，镜次 {row['shot']}")
        if frame.shape[:2] != (1080, 1920):
            raise ValueError(f"第 {t} 格尺寸错误，应为 1920 × 1080")
        gray = cv.cvtColor(cv.resize(frame, (640, 360), interpolation=cv.INTER_AREA), cv.COLOR_BGR2GRAY)
        if np.count_nonzero(gray > 10) < 12:
            raise ValueError(f"镜次 {row['shot']} 第 {t} 格为黑画面")
        if t in samples:
            thumb = cv.resize(frame, (320, 180), interpolation=cv.INTER_AREA)
            label = f"{row['shot']} / {t}"
            cv.rectangle(thumb, (0, 0), (105, 18), (18, 18, 18), -1)
            cv.putText(thumb, label, (5, 13), cv.FONT_HERSHEY_SIMPLEX, .39, (230, 230, 230), 1, cv.LINE_AA)
            thumbs[t] = thumb
        if prev is not None:
            fractions.append(float(np.mean(cv.absdiff(prev, gray) > 8)))
            vectors.append(step(prev, gray))
        prev = gray
    flags = []
    area = float(np.median(fractions)) if fractions else 0.
    if not fractions:
        flags.append("只有一格，无法判断动态")
    elif area < .0002:
        flags.append("近乎静止")
    # 平稳的单向运镜可以保留，只找短时间内的全幅反向移动。
    active = [(i, v / np.linalg.norm(v)) for i, v in enumerate(vectors) if np.any(v)]
    turns = [start + j + 1 for (i, a), (j, b) in zip(active, active[1:])
             if j - i <= 4 and np.dot(a, b) < -.55]
    if turns:
        flags.append("全幅位移反向，检查是否抖动")
    record = dict(shot=row["shot"], zh=row["zh"], start=start, end=end,
                  changed_pct=round(area * 100, 4), global_steps=len(active),
                  reversal_frames=turns, review=flags)
    return record, np.hstack([thumbs[t] for t in samples])


def run(video, tsv, out):
    rows = timeline(tsv)
    out.mkdir(parents=True, exist_ok=True)
    cap = cv.VideoCapture(str(video))
    if not cap.isOpened():
        raise ValueError(f"影片无法开启 {video}")
    records, sheet, pages = [], [], []
    try:
        fps = cap.get(cv.CAP_PROP_FPS)
        if not np.isfinite(fps) or abs(fps - 30) > .001:
            raise ValueError(f"实测为 {fps:.4f} fps，应为 30 fps")
        for n, row in enumerate(rows, 1):
            record, strip = inspect(cap, row)
            records.append(record)
            sheet.append(strip)
            if len(sheet) == 6 or n == len(rows):
                name = f"shots-{n - len(sheet) + 1:03}-{n:03}.jpg"
                if not cv.imwrite(str(out / name), np.vstack(sheet), [cv.IMWRITE_JPEG_QUALITY, 92]):
                    raise OSError(f"无法输出 {name}")
                pages.append(name)
                sheet.clear()
        if cap.read()[0]:
            raise ValueError(f"影片长度超出镜头表的 {rows[-1]['end']} 格")
    finally:
        cap.release()
    review = [r["shot"] for r in records if r["review"]]
    summary = dict(fps=fps, frames=rows[-1]["end"], pages=pages, review=review, shots=records)
    (out / "motion.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已解码 {summary['frames']} 格、{len(rows)} 镜。待复查镜次 {'、'.join(review) or '无'}。")
    print("动态指标只供筛查，请另看原速影片和首中尾图，确认动作自然。")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("video", type=Path)
    cli.add_argument("shots", type=Path)
    cli.add_argument("outdir", type=Path)
    args = cli.parse_args()
    cv.setNumThreads(3)
    try:
        run(args.video, args.shots, args.outdir)
    except (ValueError, OSError, csv.Error, cv.error) as exc:
        cli.exit(2, f"检查失败　{exc}\n")
