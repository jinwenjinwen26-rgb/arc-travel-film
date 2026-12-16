# 美食慢转与麻糬撒粉

已有自然的实拍动态就直接剪辑。当夹取、淋酱或倒饮料显得生硬时，可用 `scripts/food/turntable.py` 生成无字、无声的短镜。它把底图贴到估算的立体表面，用固定镜头拍摄小角度转动，无法还原被挡住的另一面。交付时标示这是合成动画。

## 准备素材

- 取 1920 × 1080 无字底图，让器皿或食物本身形成弧线，弧顶靠近 (960, 515)，主体从画面左缘连到右缘。避免桌面上有手、筷子或倒入中的液体。
- 同尺寸灰阶遮罩以黑色表示背景，沿着真实盘缘描出轮廓，从轮廓往下到画面底部全部填白。边缘可有数个像素的柔化。不要把食材挖空，也不要另套制式半圆。
- 使用 Python 3、NumPy、OpenCV、SciPy、支持 libx264 的 FFmpeg 与 C++17 编译器。脚本会在输出目录内暂时编译 `platter.cpp`。macOS 可用 clang++，Linux 可用 g++。FFmpeg 可经由 `--ffmpeg`、环境变量 `FFMPEG`、PATH 或 imageio-ffmpeg 找到。

## 一般料理

下例在项目内执行，先依 [执行方式](workflow.md) 设置 `S` 和 `D`。输出请选新文件名，为 1920 × 1080、30 fps、H.264 MP4。保持与前后镜同方向，依剪接表设置帧数。

```bash
python3 "$S/scripts/food/turntable.py" "$D/dish.png" "$D/shot.mp4" --mask "$D/rim.png" --frames 16 \
  --preset bowl --crown 980 844 419 301 178 -5
```

- 新碗盘从 `bowl` 开始。可重复使用 `--crown 中心X 中心Y 水平半径 垂直半径 高度 旋转角度` 描述凸起的食物。前五项以底图像素估算，最后一项用度。自定义时会取代预设起伏。可用 `--well 145 0.12` 调整盘深与斜率。
- 球状冰品或糕点可用 `dome`，不加 `--crown` 或 `--well`。V9 第 16 至 27 镜的预设依序为 `rice soup shrimp yuli clam chili egg basket mochi pastry ice juice`，仅在食材排列相符时沿用。
- 碗盘预设每秒 5.55°，球面 5.95°，已统一画面中的移动方向。若露出边界或显得过快，缩短镜头或调低 `--speed`，例如 `--speed 3`。每镜有固定裁切余量。

## 花生麻糬

```bash
python3 "$S/scripts/food/turntable.py" "$D/mochi.png" "$D/mochi-shot.mp4" --preset mochi --dust --frames 13
```

此撒粉落点只适合 V9 构图。中央整颗白麻糬中心约 (965, 830)，宽约 620 像素，顶部约在 y=630。背景为深色桌面与白瓷盘时可自动辨识盘缘，若有亮斑干扰请加 `--mask rim.png`。只有使用 V9 原始 1672 × 941 整盘麻糬底图时才加 `--v9-align`。用 `--frames 45` 可另制 1.5 秒预览。

检查首、中、末帧及正常速度播放。盘缘应稳定，食材连同碗盘同向转动，背景保持静止。花生粉须落在表面，避免穿越字幕、悬空或像雨幕。底图位置不同时请先重构取景，或省略 `--dust`。

## 重现 V9 的第 24 镜

V9 第 24 镜的整盘麻糬底图 `peanut-mochi-v9.png` 属二进制素材，不在仓库里，需按自己的参考照自备（或用自有底图配合 `--crown` 参数）。此处的 `S` 和 `D` 依 [执行方式](workflow.md) 设置。

```bash
python3 "$S/scripts/food/turntable.py" "$S/assets/peanut-mochi-v9.png" "$D/clips/24.mp4" --preset mochi --dust --v9-align --frames 13
```
