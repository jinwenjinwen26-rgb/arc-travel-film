# 弧形文旅短片 · Arc Travel Film

> 用 `$arc-travel-film` 做一条 20 秒大理弧形卡点文旅宣传片。

把一座城市的山、水、屋瓦、手艺和食物，用一条天然弧线接起来。这是一个简体中文的技能包，提供**构图和分镜规则、中央短字卡、局部动态镜头规范**，以及本地可运行的渲染脚本。

本仓库是 **两个技能的简体融合版**：

- **快速线**（默认，来自上游 `luohuanlh/arc-travel-film`）：4K 弧形卡点 + 中央单行短字卡 + 少量微视频，`scripts/render.py` 一条龙。
- **精修线**（来自「一道圆弧·地方宣传片」花莲 V9 技能）：1080p、中英双语沿弧字卡、39 镜逐镜表、美食转盘与撒粉、逐帧验收。

## 两条线怎么选

| | 快速线（默认） | 精修线（V9 风格） |
|---|---|---|
| 触发 | 一般城市/家乡/文旅宣传片 | 双语沿弧字卡、复刻花莲 V9、39 镜长片、食物慢转 |
| 分镜 | JSON（`shots.json`） | TSV（`hualien-v9.tsv` 模板） |
| 输出 | 3840×2160 / 24fps | 1920×1080 / 30fps |
| 字卡 | 单行中央短字卡 | 中文在上 + 英文沿浅弧 |
| 脚本 | `scripts/render.py` | `scripts/arc.py` + `assemble.py` + `food/` |
| 文档 | [制作手册](references/production.md) · [字卡与动态镜头](references/captions-motion.md) | [执行方式](references/workflow.md) · [慢转与撒粉](references/food.md) |

两条线共用 [弧形匹配剪辑](references/visual-comparison.md) 的构图原则，但分镜不通用，不要混用。

## 1. 安装

把整个仓库克隆到智能体技能目录。在新会话里输入 `$arc-travel-film`，确认技能能被选到。

**macOS / Linux（Bash 或 zsh）：**

```bash
mkdir -p "$HOME/.agents/skills"
git clone https://github.com/jinwenjinwen26-rgb/arc-travel-film.git "$HOME/.agents/skills/arc-travel-film"
```

**Windows（PowerShell）：**

```powershell
New-Item -ItemType Directory -Force "$HOME/.agents/skills" | Out-Null
git clone https://github.com/jinwenjinwen26-rgb/arc-travel-film.git "$HOME/.agents/skills/arc-travel-film"
```

只在当前项目启用：把目标目录改为该项目下的 `.agents/skills/arc-travel-film`。已有同名目录时先查看现有版本，别重复安装或直接覆盖。若拉取后会话仍找不到它，开启新会话并按所用智能体的技能文档检查发现路径。

## 2. 一句话使用

```text
用 $arc-travel-film 做一条 20 秒大理弧形卡点文旅宣传片。
```

也可以加条件，例如：

```text
用 $arc-travel-film 做一条 20 秒竖屏的泉州文旅片。主色朱红与深蓝，
用屋脊接海浪，每镜请用 2–6 个字点名，最后让一盏灯真正亮起来。
```

默认横屏、20 秒、3840×2160、24fps。出图工具不足原生 4K 时按比例放大并标明；可指定 1080p 做低成本试剪。画面默认重新生成，标题独立后期叠加。**技能不附带图像或视频模型，也不会自动登录生成平台或消耗付费额度。** 端到端出片需要当前智能体具备可用的生图/生视频工具；也能对你提供的本地图片与视频做渲染。只有静图或轻推拉时应如实标为 2.5D 草剪。

## 3. 不用生图工具，跑一个 4 秒试剪（快速线）

依赖：**Python 3.10–3.13、FFmpeg 和 ffprobe**（在 PATH 中），以及简体中文无衬线字体。macOS 可用系统苹方；Linux 建议 `fonts-noto-cjk`，Windows 可用系统微软雅黑，或在 JSON 的 `font` 字段填字体文件路径。字体文件不在仓库里。

在仓库目录执行（macOS / Linux）：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r scripts/requirements.txt
.venv/bin/python examples/quickstart/make_demo.py demo-output/inputs
.venv/bin/python scripts/render.py demo-output/inputs/shots.json demo-output/render --encoder libx264
```

Windows 把 `python3` 换成 `py -3`，把 `.venv/bin/python` 换成 `.venv\Scripts\python.exe`。如尚未安装 FFmpeg，请从系统包管理器或官方站点安装，并用 `ffmpeg -version` 和 `ffprobe -version` 确认可用。

- `demo-output/render/film.mp4`：4 秒、4 镜头合成示例，验证中央短字卡、弧形硬切、两处画面内动作和音轨。
- `review.jpg`：逐镜预览。只要预览可加 `--sheet-only`。
- `arc-audit.json`：实际帧数、尺寸、动镜类型、底图是否放大等。再次渲染请换一个新输出目录。

## 4. 精修线（双语沿弧字卡 / V9 风格）

精修线固定 1920×1080、30fps，依赖 Pillow、NumPy、OpenCV、SciPy、支持 libx264 的 FFmpeg 与 C++17 编译器。花莲 V9 的参考样片与麻糬底图属二进制素材，**不在仓库里，需按需自备**，详见 [V9 示例](examples/hualien/README.md)。基础流程：

```bash
S="$HOME/.agents/skills/arc-travel-film"
D="work/arc-v1"
mkdir -p "$D/clips"
python3 "$S/scripts/arc.py" plan "$D/shots.tsv" --city 台东 --english 'TAITUNG · TAIWAN'
# 填表后生成双语字卡、组片、逐帧验收
python3 "$S/scripts/arc.py" titles "$D/shots.tsv" "$D/cards"
python3 "$S/scripts/assemble.py" "$D/shots.tsv" "$D/clips" "$D/cards" "$D/film.mp4" --audio "$D/music.wav"
python3 "$S/scripts/arc.py" verify "$D/shots.tsv" "$D/film.mp4" "$D/check"
python3 "$S/scripts/motion_check.py" "$D/film.mp4" "$D/shots.tsv" "$D/check"
```

完整字段与字体参数见 [执行方式](references/workflow.md)；器皿食物慢转与撒粉见 [慢转与撒粉](references/food.md)；地名与文化核对见 [来源与查核](references/sources.md)。

## 5. 目录结构

```text
arc-travel-film/
├── SKILL.md                     技能入口：两条线的总流程
├── references/
│   ├── visual-comparison.md     弧形匹配剪辑构图规则
│   ├── production.md            快速线制作手册
│   ├── captions-motion.md       中央字卡与动态镜头
│   ├── workflow.md              精修线：逐镜表到成片
│   ├── food.md                  精修线：美食慢转与撒粉
│   └── sources.md               来源、授权与地点查核
├── scripts/
│   ├── render.py                快速线渲染（JSON → MP4）
│   ├── arc.py                   精修线逐镜表/字卡/验收
│   ├── assemble.py              精修线组片
│   ├── motion_check.py          精修线逐帧验收
│   ├── food/                    转盘与撒粉动画工具
│   └── requirements.txt         依赖固定
├── assets/hualien-v9.tsv        39 镜逐镜表模板
├── examples/
│   ├── quickstart/make_demo.py  无素材 4 秒试剪
│   ├── dali/                    大理《风过苍洱》提示词与地理核对
│   └── hualien/                 花莲 V9 精修线说明
├── agents/openai.yaml
├── docs/CHANGELOG.md
└── LICENSE
```

## 6. 授权与致谢

技能指令、代码与文档使用 [MIT](LICENSE)。本仓库在 [luohuanlh/arc-travel-film](https://github.com/luohuanlh/arc-travel-film)（MIT）基础上合并了「一道圆弧·地方宣传片」技能并统一为简体中文，原作者版权声明保留在 LICENSE 中。示例成片、音轨、参考片与封面是展示样片，不随代码的 MIT 许可授权，也不随仓库分发。制作新作品时请使用自己生成或有权使用的素材，并确认所用服务及素材许可。
