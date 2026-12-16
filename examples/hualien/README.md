# 花莲 V9 精修线示例

这一示例对应「一道圆弧·地方宣传片」的花莲 V9 风格：39 镜、604 格、30fps、约 20.13 秒，中英双语沿弧字卡，含麻糬慢转与撒粉。它用于**复刻与精修**这条特定风格，与仓库默认的 20 秒 4K 快速线（`scripts/render.py`）是两条独立流水线，不要混用分镜。

## 仓库里有什么、没什么

- 有：`assets/hualien-v9.tsv`（39 镜逐镜表模板），以及 `scripts/arc.py`、`scripts/assemble.py`、`scripts/motion_check.py`、`scripts/food/` 全套精修工具。
- 没有（按需自备）：V9 无声参考样片 `hualien-v9-muted.mp4`、花生麻糬底图 `peanut-mochi-v9.png`、字卡字体文件。这些二进制素材不随仓库分发；样片只用于构图对照，不影响工具运行。`peanut-mochi-v9.png` 可用自己的底图按 [美食慢转与撒粉](../../references/food.md) 指定 `--crown` 参数替代。

## 跑一遍精修线

```bash
S="${CODEX_HOME:-$HOME/.agents/skills}/arc-travel-film"
D="work/hualien-v9"
mkdir -p "$D/clips"
# 复制模板到新项目，勿改已安装原表
cp "$S/assets/hualien-v9.tsv" "$D/shots.tsv"
# 填好后生成双语字卡、组片、逐格验收，详见 references/workflow.md
```

## 授权

花莲地名、店家、配乐与参考片只属于原案例，不作为可复用素材。重做新地点时按 [来源与查核](../../references/sources.md) 重新核对地名与文化脉络，画面与音乐使用自己生成或有权使用的版本。
