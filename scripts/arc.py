#!/usr/bin/env python3
"""V9 的逐镜表、透明字卡、成片与字幕检查。所有影格以 0 起算，end 不含。"""
import argparse
import csv
import json
import math
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parents[1] / "assets" / "hualien-v9.tsv"
CJK = "/System/Library/Fonts/Supplemental/Songti.ttc"
LATIN = "/System/Library/Fonts/Avenir Next Condensed.ttc"
W, H, FPS = 1920, 1080, 30


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def save_rows(path, rows, mode="w"):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open(mode, newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, rows[0].keys(), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def plan(args):
    rows = read_rows(BASE)
    if args.frames:
        if len(args.frames) < 2 or min(args.frames) < 1:
            raise ValueError("请提供至少两镜，各镜格数须为正整数")
        template, rows, start = rows[0], [], 0
        for n, length in enumerate(args.frames, 1):
            role = "hero" if n in (1, len(args.frames)) else "scene"
            rows.append(dict(template, shot=n, start=start, end=start+length, kind=role))
            start += length
    for row in rows:
        hero = row["kind"] == "hero"
        row.update(zh=args.city if hero else "", en=args.english if hero else "",
                   motion="", shade="0.125", change="", zh2="", en2="")
    save_rows(args.table, rows, "x")
    print(f"已建立 {len(rows)} 镜空白表，请依新地点填写中段内容。")


def check(rows):
    if not rows:
        raise ValueError("逐镜表是空的")
    end = 0
    for n, r in enumerate(rows, 1):
        if int(r["shot"]) != n or int(r["start"]) != end or int(r["end"]) <= end:
            raise ValueError(f"第 {n} 镜的编号或起讫格不连续")
        end = int(r["end"])
        if not (r["zh"].strip() and r["en"].strip()):
            raise ValueError(f"第 {n} 镜缺少地名或英文")
        if r["kind"] == "hero" and n not in (1, len(rows)):
            raise ValueError(f"第 {n} 镜不在片头或片尾，请用一般字级")
        if not 0 <= float(r.get("shade") or 0) <= 1:
            raise ValueError(f"第 {n} 镜的 shade 需介于 0 与 1")
        if any(r.get(k) for k in ("change", "zh2", "en2")):
            if not (r.get("change") and r.get("zh2") and r.get("en2")
                    and int(r["start"]) < int(r["change"]) < end):
                raise ValueError(f"第 {n} 镜的换字时间或文字不完整")


def cues(rows):
    for r in rows:
        change = int(r.get("change") or r["end"])
        yield int(r["shot"]), int(r["start"]), change, r["zh"], r["en"], r["kind"] == "hero"
        if change < int(r["end"]):
            yield int(r["shot"]), change, int(r["end"]), r["zh2"], r["en2"], False


def title(zh, en, hero, args):
    # 用像素中心定位字形，英文在弧上等距排列并各自依切线旋转。
    s = 3
    alpha = Image.new("L", (W*s, 620*s))
    def line(txt, font, gap, y, radius=0):
        widths = [font.getlength(c)/s if c != "・" else 51 for c in txt]
        x = -(sum(widths) + (len(txt)-1)*gap)/2
        for char, width in zip(txt, widths):
            mid = x+width/2
            x += width+gap
            if not char.strip():
                continue
            char = "·" if char == "・" else char
            l, t, r, b = font.getbbox(char)
            g = Image.new("L", (r-l+12*s, b-t+12*s))
            ImageDraw.Draw(g).text((-l+6*s, -t+6*s), char, font=font, fill=255)
            if not g.getbbox():
                raise ValueError(f"字型缺少字元 {char}")
            g = g.crop(g.getbbox())
            dx, dy = mid, y
            if radius:
                a = mid/radius
                dx, dy = radius*math.sin(a), y+radius*(1-math.cos(a))
                g = g.rotate(-math.degrees(a), expand=True, resample=Image.Resampling.BICUBIC)
            x0, y0 = round(s*(960+dx)-g.width/2), round(s*dy-g.height/2)
            if x0 < 38*s or x0+g.width > (W-38)*s or y0+g.height > 496*s:
                raise ValueError(f"字卡太长，请缩短名称，维持固定字级与弧度。{txt}")
            alpha.paste(g, (x0, y0))
    zh_font = ImageFont.truetype(args.zh_font, s*(138 if hero else 77), index=args.zh_index)
    en_font = ImageFont.truetype(args.en_font, s*45, index=args.en_index)
    line(zh, zh_font, 27 if hero else 9, 291)
    line(en, en_font, 3.55, 405, 1980)
    return np.array(alpha.resize((W, 620), Image.Resampling.LANCZOS))


def layer(a):
    z = a.astype("f")/255
    halo = cv.GaussianBlur(z, (0, 0), 6.8)*.87 + cv.GaussianBlur(z, (0, 0), 1.8)*.625
    halo[3:] = halo[:-3].copy()
    sh = Image.new("RGBA", (W, 620), (0, 0, 0, 0))
    sh.putalpha(Image.fromarray(np.uint8(np.clip(halo*255, 0, 255))))
    ty = Image.new("RGBA", (W, 620), (255, 252, 243, 0))
    ty.putalpha(Image.fromarray(a))
    card = Image.new("RGBA", (W, H), (255, 252, 243, 0))
    card.paste(Image.alpha_composite(sh, ty), (0, 0))
    return card


def arc_points():
    # 经过 (0,735)、(960,515)、(1920,735) 的参考圆，仅用于对位。
    radius = (960**2+220**2)/(2*220)
    return [(x, round(515+radius-math.sqrt(radius**2-(x-960)**2))) for x in range(W)]


def titles(rows, args):
    args.out.mkdir(parents=True, exist_ok=True)
    guide = Image.new("RGBA", (W, H))
    draw = ImageDraw.Draw(guide)
    draw.line(arc_points(), fill=(0, 250, 236, 230), width=3)
    for y in [291, 405]:
        draw.line((0, y, W, y), fill=(255, 191, 57, 145), width=2)
    draw.line((960, 0, 960, H), fill=(255, 255, 255, 125), width=2)
    guide.save(args.out/"guide-only.png")
    files, timeline = {}, []
    for i, a, b, zh, en, hero in cues(rows):
        key = (zh, en, hero)
        if key not in files:
            files[key] = f"title-{len(files)+1:02}.png"
            layer(title(*key, args)).save(args.out/files[key])
        timeline.append(dict(shot=i, start=a, end=b, zh=zh, en=en, file=files[key]))
    save_rows(args.out/"cues.tsv", timeline)
    print(f"{len(rows)} 镜，{len(files)} 张字卡，{len(timeline)} 个显示区间。辅助线只供校对。")


def verify(rows, args):
    from collections import defaultdict
    video = cv.VideoCapture(str(args.video))
    if not video.isOpened() or (video.get(3), video.get(4)) != (W, H) or abs(video.get(5)-FPS) > .001:
        raise ValueError("请使用 1920×1080、30 fps 的已上字成片")
    args.out.mkdir(parents=True, exist_ok=True)
    worst = defaultdict(float)
    low = defaultdict(lambda: 1.0)
    curve = np.array(arc_points(), np.int32)
    frames, proof = 0, []
    for i, a, b, zh, en, hero in cues(rows):
        alpha = title(zh, en, hero, args)
        probes = []
        for top, bottom in [(184, 370), (370, 510)]:
            x, y, w, h = cv.boundingRect(alpha[top:bottom])
            y += top
            probes.append((x, y, w, h, alpha[y:y+h, x:x+w]))
        for n in range(a, b):
            ok, f = video.read()
            if not ok:
                raise ValueError(f"缺少第 {n} 格")
            gray = cv.cvtColor(f[:540], cv.COLOR_BGR2GRAY)
            for x, y, w, h, template in probes:
                m = 8
                patch = gray[y-m:y+h+m, x-m:x+w+m]
                _, score, _, loc = cv.minMaxLoc(cv.matchTemplate(patch, template, cv.TM_CCOEFF_NORMED))
                low[i] = min(low[i], score)
                worst[i] = max(worst[i], max(abs(v-m) for v in loc))
            if n == (a+b)//2:
                cv.polylines(f, [curve], False, (220, 245, 30), 4, cv.LINE_AA)
                view = cv.resize(f, (480, 270), interpolation=cv.INTER_AREA)
                cv.putText(view, str(i), (12, 29), cv.FONT_HERSHEY_SIMPLEX, .72, (20, 20, 20), 4)
                cv.putText(view, str(i), (12, 29), cv.FONT_HERSHEY_SIMPLEX, .72, (255, 255, 255), 1)
                proof.append(view)
            frames += 1
    if video.read()[0]:
        raise ValueError("片尾多出画格")
    video.release()
    for j in range(0, len(proof), 12):
        page = proof[j:j+12]
        while len(page)%3:
            page.append(np.zeros_like(page[0]))
        sheet = np.vstack([np.hstack(page[k:k+3]) for k in range(0, len(page), 3)])
        if not cv.imwrite(str(args.out/f"alignment-{j//12+1:02}.jpg"), sheet, [1, 94]):
            raise OSError("无法写入对位图")
    bad = [i for i in worst if worst[i] > 1 or low[i] < .70]
    res = dict(frames=frames, probes=2*frames, review=bad, max_offset_px=dict(worst),
               min_correlation={i: round(s, 4) for i, s in low.items()})
    (args.out/"titles.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(f"{frames} 格，{frames*2} 次字卡比对，最大偏移 {max(worst.values())} px。请查看对位图。")
    if bad:
        raise ValueError(f"请复查字卡或字型，镜次 {bad}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="cmd", required=True)
    new = commands.add_parser("plan", help="从 V9 时间点建立空白逐镜表")
    new.add_argument("table", type=Path)
    new.add_argument("--city", required=True)
    new.add_argument("--english", required=True)
    new.add_argument("--frames", nargs="+", type=int, help="依序指定各镜格数，省略时沿用 V9")
    for name in ["titles", "verify"]:
        p = commands.add_parser(name, help="产生字卡与辅助线" if name=="titles" else "验证字幕位置并输出圆弧对位图")
        p.add_argument("table", type=Path)
        if name == "verify":
            p.add_argument("video", type=Path)
        p.add_argument("out", type=Path)
        p.add_argument("--zh-font", default=CJK)
        p.add_argument("--zh-index", type=int, default=2)
        p.add_argument("--en-font", default=LATIN)
        p.add_argument("--en-index", type=int, default=5)
    args = parser.parse_args()
    if args.cmd == "plan":
        return plan(args)
    rows = read_rows(args.table)
    check(rows)
    global cv, np, Image, ImageFont, ImageDraw
    import cv2 as cv
    import numpy as np
    from PIL import Image, ImageFont, ImageDraw
    cv.setNumThreads(3)
    return {"titles":titles, "verify":verify}[args.cmd](rows, args)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, ImportError) as exc:
        sys.exit(f"无法完成。{exc}")
