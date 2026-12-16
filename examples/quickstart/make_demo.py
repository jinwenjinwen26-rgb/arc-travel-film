"""生成四秒合成示例：无需照片、API 密钥、字体或模型。"""
import argparse
import json
import math
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

W, H, FPS = 1280, 720, 24
THEMES = {
    "water": ((38, 79, 102), (130, 185, 194), (115, 182, 201)),
    "ridge": ((211, 158, 111), (93, 71, 74), (245, 184, 119)),
    "tile": ((151, 184, 187), (65, 100, 95), (233, 207, 151)),
    "tea": ((44, 50, 58), (177, 104, 54), (240, 185, 103)),
}


def draw_scene(kind, j=0):
    sky, fill, rim = THEMES[kind]
    im = Image.new("RGB", (W, H), sky)
    d = ImageDraw.Draw(im, "RGBA")
    for y in range(H):
        d.line((0, y, W, y), fill=(255, 221, 168, round(25*y/H)))
    if kind == "water": d.ellipse((210, 440, 1070, 780), fill=(*fill, 80))
    arc = [(x, 380 + 118*((x-W/2)/(W/2))**2) for x in range(W+1)]
    d.polygon(arc+[(W,H), (0,H)], fill=fill)
    d.line(arc, fill=rim, width=5)
    if kind == "ridge":
        d.polygon([(0, 567), (245, 478), (565, 423), (932, 485), (1280, 568), (1280,720), (0,720)], fill=(38,44,73,107))
    if kind == "tile":
        for x,y in arc[25::49]:
            d.line((x,y+9,x+(x-W/2)*.12,H), fill=(198,216,190,114), width=3)
    if kind == "water":
        u=j/24
        for k in range(3):
            dx=260+u*340-k*41
            yy=467+int(u*56)+k*22
            d.arc((W/2-dx,yy-60,W/2+dx,yy+60), 216,324, fill=(222,249,250,180-k*32), width=4)
    if kind == "tea":
        # 加速下落的水滴，随后是向外扩散并淡去同心波纹。
        x0,y0=640,545
        tf=j/24
        if tf<.46:
            u=tf/.46;y=y0-220*(1-u*u)
            d.ellipse((x0-10,y-13,x0+10,y+11),fill=(252,224,178,255))
        else:
            for k in range(3):
                dt=tf-.46-.10*k
                if dt<=0:continue
                radius=5+dt*196
                alpha=max(0, int(230*(1-dt/.9)))
                d.ellipse((x0-radius,y0-.24*radius,x0+radius,y0+.24*radius),outline=(255,232,173,alpha),width=3)
    return im


def render_clip(path, kind, n):
    cmd = ["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",
           f"{W}x{H}","-r",str(FPS),"-i","-","-an","-c:v","libx264","-preset","fast",
           "-crf","19","-pix_fmt","yuv420p",str(path)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        for j in range(n):
            proc.stdin.write(draw_scene(kind,j).tobytes())
        proc.stdin.close()
        if proc.wait():raise RuntimeError(f"Cannot write {path.name}")


def main():
    p=argparse.ArgumentParser()
    p.add_argument("directory",type=Path)
    args=p.parse_args()
    out=args.directory;out.mkdir(parents=True,exist_ok=True)
    for kind in ("ridge","tile"):
        draw_scene(kind).save(out/(kind+".png"))
    render_clip(out/"water.mp4","water",26)
    render_clip(out/"tea.mp4","tea",32)
    cfg={"profile":"motion-travel","size":[W,H],"fps":24,"seconds":4,"title":"弧形试剪","title_delay":.63,
        "subtitle":"合成图形示例 · 非实拍","shots":[
            {"video":"water.mp4","video_origin":"original_animation","action":"水线扩散","frames":24,"label":"海岸弧线"},
            {"image":"ridge.png","frames":21,"label":"层叠山脊","motion":0},
            {"image":"tile.png","frames":21,"label":"屋脊瓦沿","motion":0},
            {"video":"tea.mp4","video_origin":"original_animation","action":"下落与扩散","frames":30}]}
    (out/"shots.json").write_text(json.dumps(cfg,ensure_ascii=False,indent=2),encoding="utf-8")


if __name__=="__main__":
    main()
