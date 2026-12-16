# 从逐镜表到成片

以下指令都从项目执行，`S` 指向本 Skill 所在文件夹。若文件夹与预设位置不同，直接改用实际路径。每一版另建工作目录。用户只要改一镜时，可只产出该镜并沿用既有剪辑流程。

## 建立逐镜表

```bash
S="${HOME}/.agents/skills/arc-travel-film"
D="work/arc-v1"
mkdir -p "$D/clips"
python3 "$S/scripts/arc.py" plan "$D/shots.tsv" --city 台东 --english 'TAITUNG · TAIWAN'
```

`plan` 只用 Python 标准函数库。建立 V9 的时间骨架，片头及片尾填入新地名，其他文字、地点及动作留给这次选材。若是延续花莲 V9，改为复制 `assets/hualien-v9.tsv` 到新项目。不要编辑已安装的原表。若已知道每镜帧数，在 plan 命令最后加 `--frames 30 42 42 36 30` 即可建立 5 镜、6 秒的表格。也能直接增删 TSV 列，重新编号并调整切点。

| 字段 | 用法 |
|---|---|
| shot、start、end | 镜次由 1 连号，帧从 0 起算，end 不含且等于下一镜 start。第一镜 0–41 用 41 帧。 |
| zh、en | 实际显示的中英文。中文分隔用「・」，英文常用大写与「 · 」。 |
| kind | 首尾大字用 hero，其他可用 scene、food、closing，皆为一般字级。 |
| shade | 字区额外压暗比例，0 到 1。原版多在 0.07–0.34。若已在剪辑软件调色，留意不要重复加深。 |
| change、zh2、en2 | 同一镜换字才一起填，change 是全片绝对格号。V9 第 38 镜从 482 格开始，512 格改为「下一站」，535 格切尾镜。 |
| motion | 记下形成圆弧的物件、自然动作与来源线索。此栏供制作使用，不会自动生成景物或影片。 |

## 环境与字卡

先找现有 Python 3、Pillow、NumPy 及 OpenCV。组片需要支援 libx264 的 FFmpeg。可选食物工具另用 SciPy 和 C++17。缺少依赖时仅在当次项目环境补齐，可使用 `python3 -m pip install --target "$D/lib" Pillow numpy opencv-python-headless` 并设置 `export PYTHONPATH="$D/lib${PYTHONPATH:+:$PYTHONPATH}"`。若 FFmpeg 不在 PATH，可设 `FFMPEG` 为其可执行档路径，或在指令加 `--ffmpeg 路径`。

填妥文字后执行下列指令。透明 PNG 能直接导入剪辑软件，依 `cues.tsv` 上字。重用相同字卡时，文件名序号可能与镜号不同。字卡时间表以外的 `guide-only.png` 只作对位，不能放进成片。

```bash
python3 "$S/scripts/arc.py" titles "$D/shots.tsv" "$D/cards"
```

字体采 macOS 宋体 Songti.ttc 索引 2 和 Avenir Next Condensed.ttc 索引 5。中文中心 y=291，首尾 138 px、其余 77 px。英文中心 y=405、45 px、弧半径 1980 px，与景物弧线分开控制。缺字或跨平台时，在 `titles` 和 `verify` 同时指定 `--zh-font 字体档 --zh-index 0 --en-font 字体档 --en-index 0`，依实际字体集调整索引。目视确认繁体字、标点与字宽，替代字体可能改变外观。

## 组片

每镜先备好干净的无字影片，依序存为 `clips/01.mp4`、`clips/02.mp4` 等。每镜须为 1920×1080、固定 30 fps，帧数刚好是 end 减 start。先选好动作区段并对位，勿用补静格或加速硬凑。工具负责套用轻微暗角、字区明暗、固定字卡和硬切。它不会下载景点素材、修复构图或合成新的实拍动作。

```bash
python3 "$S/scripts/assemble.py" "$D/shots.tsv" "$D/clips" "$D/cards" "$D/film.mp4" --audio "$D/music.wav"
```

输出为 H.264、BT.709、yuv420p。各镜原音不混入，省略 `--audio` 会产生无声试片。预设配乐转 AAC，过长截尾、过短补静音，先剪好音乐与收尾并验听。已有对好长度的 AAC 时可加 `--copy-aac`。更换主题或配乐时重新确认节奏。其他画幅、帧率或需要现场声时沿用美术原则，在相应剪辑工具中重设构图和音轨。

## 验收

```bash
python3 "$S/scripts/arc.py" verify "$D/shots.tsv" "$D/film.mp4" "$D/check"
python3 "$S/scripts/motion_check.py" "$D/film.mp4" "$D/shots.tsv" "$D/check"
```

- `titles.json` 逐格以同一套字体比对中英文。偏移超过 1 px 或相关系数低于 0.70 时退出非零并标出镜次。先排除字体或字卡版本不一致。逐页看 `alignment-*.jpg` 青色弧线，这是人工对位参考，未自动判定景物边界。
- `motion.json` 与 `shots-*.jpg` 显示首、中、尾。帧数、规格或黑画面错误会中止。待复查列表会提示近乎静止和全画面反向移动。数值无法辨识所有穿帮，请用原速看过片和声音。只看样片时使用影片播放器，内附的缩小版不适用 1080p 验收程序。
- 花莲 V9 基准为 39 镜、604 帧、40 个字卡区间、39 张独立字卡及 1,208 次定位比对。美食第 16–27 镜共 138 帧，麻糬在第 364–376 格。这些数字只用于比对原版。
