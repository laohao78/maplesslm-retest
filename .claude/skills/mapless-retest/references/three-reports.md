# 三个离线缺陷报告：①-B 绑定 / ②-B 中线偏差 / ②-C 连续性

复测流回答「新版修没修」；这三份报告回答「这个包里到底发生了什么」。
输入是**一个包**（原包或 `-fix` 包都行），产物进仓库 `projects/*`，和装的是哪版 mapless 无关。

脚本都在 `<仓库根>/projects/visualizer_ws/src/mapless_scene_visualizer/scripts/`，
用 `python3 -I` 跑，**不需要 source ROS**。完整说明见该包的 `README.md`「功能地图」。

## 通用前置

```bash
source /opt/senseauto_active/senseauto-config/launcher_resource/env/env.bash
export LD_LIBRARY_PATH=/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH   # 见 troubleshooting：不提前缀 numpy 会崩
cd projects/visualizer_ws/src/mapless_scene_visualizer/scripts
```

- 报告脚本开跑前会自动做一次体检（`--no-health` 跳过）：各通道抽取时间戳离包时间多远、
  自车车道 id 在不在 LD 里。体检有告警先解决，别等跑完才发现少了一组数。
- **LD 一律按 `lane.id` 取，不看 `mapHeader` 时间戳**。见过的偏差：+1.5 s、+15.7 h、+2.0 h，
  性质都是「时间戳不可信」。
- 三份报告都只复述 mapless 输出，**不判对错、不归因**；真假要看图像和车的行为。
- `<包名>` = 包完整文件名去掉 `.rsclbag`。

## 对照表

| 报告 | 脚本 | 回答的问题 | 关键口径 |
|---|---|---|---|
| **①-B 绑定** | `binding_report.py` | 每帧「自车车道-灯-停止线」绑没绑上、绑的是谁 | 灯/停止线双向回指 + nodeID 相同且非 0:0 才算完整绑定 |
| **②-B 中线偏差** | `centerline_report.py` | 自车车道中心线贴着感知还是 LD，差多远 | x∈[−10, 10] m 每 2 m 插值相减，报平均/最大 \|Δy\| |
| **②-C 连续性** | `centerline_continuity.py` | 同一条中心线相邻两帧接不接得上 | 用 INS 把上一帧搬进当前帧后相减；残差 ÷ LD 底噪 定色 |

## ①-B 绑定状态

```bash
python3 -I binding_report.py "<包>" \
    --out ../../../../binding_reports/<车号>-绑定状态报告-<日期>.md \
    --csv ../../../../binding_reports/<车号>-逐帧-<日期>.csv \
    --png ../../../../binding_reports/<车号>-绑定状态-<日期>.png
# 可选 --start S --end E 只看一段
```

报告四节：概况 / 状态时间线（只列 ≥0.5 s 的段）/ **RViz 播报过的结论（两行，与面板逐字一致）** / 翻转点。

- 每帧状态：`无车道`（curLaneId 为 0 或地图里没有）、`未建立`（有车道但灯和停止线都没绑）、
  `部分绑定`、`完整绑定`。
- 「部分绑定」有多种，看播报第二行区分：灯或停止线只中一边；或三项都中但 **nodeID 是 0:0**
  （`灯未绑导航节点` / `停止线未绑导航节点`）——后者车道/灯/停止线其实都绑上了，只是导航节点缺。
- 时间线里「地图里有灯 / 地图里有停止线」两列用来分清「根本没有可绑对象」和「有但没绑上」。
- 同一条车道可同时挂多盏灯（直行 + 左转 + 右转），播报取最近一盏，第三行列出同帧全部绑上的灯。
- 用户的问法通常是「lane X 的绑定情况怎么样」：直接筛逐帧 CSV 的 `cur_lane=X`，
  按 `state/light_id/stop_id/lane_node/light_status` 分段报，并说明部分绑定是哪一种。

## ②-B 中线偏差

```bash
python3 -I centerline_report.py "<包>" \
    --out ../../../../centerline_reports/<包名>/原跑-中心线偏差报告-<日期>.md \
    --csv ../../../../centerline_reports/<包名>/原跑-逐帧-<日期>.csv \
    --png ../../../../centerline_reports/<包名>/原跑-中心线偏差-<日期>.png
```

- 三组两两平均差：mapless−LD、mapless−感知、LD−感知，各报平均和最大 |Δy|。
- 结论四档：绿（三组都 ≤ `agree_m`，默认 0.30 m）/ 红（任一对 > `diverge_m`，默认 0.50 m，
  并点名是哪两路）/ 更接近感知 / 更接近 LD。只有两路数据时**不判绿**。
- **红 ≠ mapless 和感知对不上**：按「哪一对最大」拆开看，常常是 mapless−LD 和 LD−感知 在贡献。
- 感知的 `trackId` 不是 lane id，只能几何配对，所以报配对裕度 `margin`（<0.3 m 时配对不可信）；
  硬配最近一条时可能配到隔壁车道，这种帧看绝对数和裕度自己判断。
- 产物按包分文件夹：`projects/centerline_reports/<包名>/原跑-*` 与 `复测-*`。

## ②-C 帧间连续性

```bash
python3 -I centerline_continuity.py "<包>" \
    --out ../../../../continuity_reports/<包名>/原跑-连续性报告-<日期>.md \
    --csv ../../../../continuity_reports/<包名>/原跑-逐帧-<日期>.csv \
    --png ../../../../continuity_reports/<包名>/原跑-连续性-<日期>.png
```

- 口径：两帧各自最近的 INS 算相对刚体变换，上一帧中心线搬进当前帧，±10 m 每 2 m 相减。
  拆 `shift`（整条线平移，多半是位姿/坐标）与 `shape`（去掉平移后的变形）。
- **只比同一条车道**：优先 `lane.id`，自车跨分界时用「上一帧那条线」；同 id 还要过几何校验
  （整段平均 |Δy| > `--match` 默认 1.8 m 就改找最像的车道），否则会把车道宽量成「线跳了」。
- **LD 底噪**：同一条地图线做同样搬运再相减，表示 INS 相对位姿本身的抖动。
- 定色按比值：绿 `残差 ≤ max(1.5×底噪, 5 mm)`；红 `残差 > max(3×底噪, 50 mm)`；其余黄。
  红帧再分平移型（`shape/res < 0.5`）/ 形状型。
- 「跳变段」按 `--jump`（默认 0.15 m）筛，单帧尖峰也算一段（帧数写 1）。
- 读法：残差大先看底噪；底噪也大 → 位姿问题；底噪小、形状型 → 线本身在变。

## 和复测配合

- 三份报告对**原包和 fix 包各跑一遍**就是同一口径的 A/B 对照；文件前缀写 `原跑` / `复测`。
- 复测出结论后要定位问题时，按顺序：①-B 看那一刻绑没绑上 → ②-B 看中心线贴着谁 →
  ②-C 看线自己抖不抖。
- 共同盲点：全部是包内输出互比，**没有独立真值**；INS 是观测输入而不是真值。
