# mapless_scene_visualizer：mapless 场景的 RViz 可视化 + 离线报告

包名原叫 `scene_traffic_light_visualizer`（2026-11-09 改名）。现在它不只画红绿灯：
三路输入 + 功能① 绑定结论 + 功能② 中线偏差 + 两条离线流程的工具都在这里，
「红绿灯」只是功能① 的一半。节点名和话题名**没有**跟着改
（`/traffic_light_visualizer/*` 是功能① 的对外接口，需求说明书里写死了）。

三个离线报告（①-B 绑定、②-B 中线偏差、②-C 连续性）的命令、口径和判据也整理进了
复测 skill 的 [references/three-reports.md](../../../../.claude/skills/mapless-retest/references/three-reports.md)，
给别的机器/别人照抄用；两处不一致时以本 README 为准。

节点为原生 C++（`traffic_light_visualizer_node`），直接订阅
`/maplesslm/scene_navi_map`，使用工作区内的 `scene_navimap` 消息包。输出为
`/traffic_light_visualizer/markers` (`visualization_msgs/MarkerArray`)。

地图车道线也由该 MarkerArray 绘制，不再显示 bag 中的车道线 PointCloud。中心线为绿色，
普通车道线根据协议显示为白色或黄色，墙、栏栅、路沿等道路边界显示为红色；虚线会按
2.0 米线段和 1.5 米间隔真实切分。

节点还直接订阅 `/perception/nv_cameras/road_geometry`，将感知车道线发布到
`/traffic_light_visualizer/perception_lane_markers`。工作区内的 `road_geometry` 消息包与 bag
中的消息 MD5 一致，使用原始 `worldPointsReproj`、`colorId`、`lanelineTypeId` 和
`edgeTypeId` 字段进行显示，不依赖 bag 中的空 `marker_results` 或派生 PointCloud。

## 这个包在工作区里的位置

所在工作区是 `projects/visualizer_ws`（ROS Noetic catkin），一共三个包：

| 包 | 版本 | 是什么 | 入 git |
|---|---|---|---|
| `scene_navimap/` | 2.0.8 | 从 rscl 消息转来的 ROS 消息定义：`SceneNaviMap`（车道、路段、红绿灯、停止线、交通牌…） | 是 |
| `road_geometry/` | 0.1.0 | 感知侧消息定义：`RoadGeometryFrame`（`centerlineResults`、`laneLines`、`stopLines`…） | 是 |
| `mapless_scene_visualizer/` | 0.1.0 | 本包：C++ 节点（功能①）+ Python 脚本（功能②可视化、①-B/②-B/②-C 报告）+ RViz 配置/插件 + 回放器 | 是（`dae/` 除外） |

消息包是**拷进来的副本**，不是从别处链接过来的：本地要能反序列化 bag，消息的 MD5 必须和
bag 里的对得上。`road_geometry` 与 bag 一致；`scene_navimap` 的 `RoadStruct` 与 bag 里的
MD5 对不上，所以 LD 中心线不能直接订阅 `/ehr/ldmap`，得用 `prepare_viz_bag.py` 先离线转成
派生点云——原因见下面「三路输入与中心线分组」里 LDMap 那一条。

工作区下面这些**不入 git**，换机器要重建或从交接原件另找：

| 路径（相对工作区） | 说明 |
|---|---|
| `build/`、`devel/`、`install/` | `catkin_make` 产物，可随时重建 |
| `src/mapless_scene_visualizer/dae/` | 自车模型（88 MB），交接原件里有 |
| `src/mapless_scene_visualizer/scripts/__pycache__/` | Python 缓存 |

数据包也不进工作区：bag / rsclbag 一律放 `projects/bags/`（`projects/` 同样不入库）。

## 三路输入与中心线分组

车道中心线有三家来源，回归时要能分开看，所以节点按输入分成三组发布，RViz 配置里
也是三个分组，组名就是数据责任人：

| 分组 | 订阅 | 输出话题 | 颜色 |
|---|---|---|---|
| maplessLM | `/maplesslm/scene_navi_map` | `centerline_mapless_markers` | 绿 `(0.05,1,0.12)` |
| 感知 | `/perception/nv_cameras/road_geometry` | `centerline_perception_markers` | 橙 `(1,0.55,0.05)` |
| LDMap | `/ehr/ldmap/centerline`（参数 `ldmap_centerline_topic`） | `centerline_ldmap_markers` | 青 `(0.10,0.85,1.0)` |

- maplessLM 中心线取 `lanes[].centerLocalPoints`（空则 `centerPoints`），强制压到 z=0；
- 感知中心线取 `roadGeometry.centerlineResults[].pointsBv`；
- LDMap 用的是设备侧从 `roadstruct/RoadStruct` 拆出来的中心线点云：`roadstruct` 消息包
  不在本工作区，且 `scene_navimap/RoadStruct` 的 md5 与 bag 里的对不上，不能直接订阅
  `/ehr/ldmap`。点云按顺序连成折线，相邻点水平距离超过 `centerline_jump_threshold`
  （默认 3.0 m）就断开另起一段，再按虚线参数切片。
- 三路都按 `centerline_dash_length` / `centerline_dash_gap` 画虚线，线宽 0.16 m。

## 功能地图（功能 → 流程 → 文件/产物）

功能编号固定。一个功能 = 一条业务结论，它通常有**两条流程**：RViz 里先看清当时发生了什么（A），
再用同一个口径离线跑整包、出报告（B）。两条流程共用同一份几何口径，见下文「公共库」。
②-C 是例外：量级太小，RViz 里看不出，只有报告。

| 功能 | 流程 | 入口 | 算/出什么 | 产物 |
|---|---|---|---|---|
| **功能①** 绑定结论（红绿灯-停止线-车道） | **①-A RViz 可视化**（在线、逐帧） | `run_visualizer.sh` / `run_visualizer_player.sh` → C++ 节点 `traffic_light_visualizer_node` | 灯/停止线/车道边界/车道 ID 的 Marker + `binding_status`（`code\|中文1\|中文2\|ASCII`，回放器顶栏播报）+ 左上角面板 | RViz 画面；`/traffic_light_visualizer/*` |
| | **①-B rsclbag 报告**（离线、整包） | `scripts/binding_report.py` | 逐帧判同一套规则：概况 / 状态时间线 / **每段 RViz 播报的两行（转向·灯色·三个 id·nodeID）+ 同帧绑上的全部灯** / 翻转点 | `projects/binding_reports/<车号>-绑定状态报告-日期.md` + 逐帧 CSV + 状态图 PNG |
| **功能②** 中线偏差（mapless-感知-LDMap） | **②-A RViz 可视化**（在线、逐帧） | `feature2_centerline_offsets.py`（launch 开关 `with_centerline_offsets`） | 计算段（±`window_m`）+ x=0 横断面 + 三根刻线 + 一行读数 → `/centerline_offsets/markers`；一句话结论（三线基本重合 / 更接近感知还是 LD）→ `/centerline_offsets/status`（`code\|中文1\|中文2\|ASCII`，回放器顶栏播报） | RViz 画面；`/centerline_offsets/*` |
| | **②-B rsclbag 报告**（离线、整包） | `scripts/centerline_report.py`（画图 `centerline_report_chart.py`）；**直接吃原始 rsclbag**（与 ①-B 同），也吃可视化包 | 逐帧三组窗口平均 \|Δy\|（mapless-感知 / mapless-LD / 感知-LD）+ 状态时间线 + **三组偏差-时间曲线** + 差得最多的时刻 | `projects/centerline_reports/<包的完整文件名>/<原跑\|复测>-中心线偏差报告-日期.md` + 逐帧 CSV + 曲线 PNG |
| **功能②-C** 帧间连续性（② 的补充） | **②-C rsclbag 报告**（离线、整包；没有 A 流程） | `scripts/centerline_continuity.py`（画图 `centerline_continuity_chart.py`）；直接吃原始 rsclbag | 上一帧中心线按 INS 相对位姿搬进当前帧后，逐帧平均 \|Δy\| + **平移/形状分解** + **同 lane.id 的 LD 底噪** + **绿黄红状态（按残差÷底噪）** + 车道切换 + 跳变段 | `projects/continuity_reports/<包的完整文件名>/<原跑\|复测>-连续性报告-日期.md` + 逐帧 CSV + 曲线 PNG |

**产物按包分文件夹**：`<包的完整文件名去掉 .rsclbag>`（例如
`00205-car001.087.20261106155743_1793951863054200320/`），里面 `原跑-*` 和 `复测-*` 各一套。
同一个车号会有好几个包（同一个 00205 就有 clip / full / 复测几份），只写 `<车号>` 平铺在
一个目录里，文件名撞不上，但分不清是哪一份。

①-A 与 ①-B 是同一件事的两种粒度，不是新旧替代：A 看"这一帧为什么没绑上"，B 看"整个包怎么变、翻了几次"。
两条流程的判定规则要一起改（C++ 在 `src/traffic_light_visualizer.cpp`，离线在 `scripts/binding_report.py`，
需求口径见 `docs/04-总结与要求/foxglove可视化插件-需求说明书` 的 BR-01～BR-05）。

配套工具（都在 `scripts/`，和功能放一起）：

| 工具 | 作用 |
|---|---|
| `run_visualizer.sh` | 一条命令：roscore + 回放 + 节点 + RViz（功能①②都在） |
| `run_visualizer_player.sh` | 一条命令：节点 + RViz + 带进度条的回放器 |
| `bag_player_gui.py` | 回放器：暂停/步进/调速/循环，顶部播报功能① 的绑定结论**和功能② 的中线偏差结论**（两个节点各发一路 `*_status`） |
| `prepare_viz_bag.py` | rsclbag → 可视化包（补出 `/ehr/ldmap/centerline`），功能② 离线跑之前先转包 |
| `binding_report_chart.py` | ①-B 的画图件，`binding_report.py --png` 会自动调它 |
| `centerline_report.py` | ②-B 报告：逐帧量三组偏差、按阈值出状态码，写 Markdown + 逐帧 CSV；**原始 rsclbag 直读**（`rscl_channel echo`，不用转包、不用 source ROS） |
| `centerline_report_chart.py` | ②-B 画图件：三组偏差-时间曲线 + 状态时间线 + 三路数据齐不齐，`--png` 会自动调它 |
| `centerline_continuity.py` | **②-C 连续性报告**：相邻帧按 INS 相对位姿搬运后比同一条中心线（id 优先、位置校验后按几何兜底），报残差 / 形状分量 / **LD 底噪** / 车道切换，并按「残差 ÷ 底噪」给每帧定绿黄红、红帧分平移型/形状型；`--png` 自动调 `centerline_continuity_chart.py` |
| `centerline_continuity_chart.py` | ②-C 画图件：帧间残差-时间曲线 + 状态带 + 车道切换刻度 |
| `measure_centerline_offsets.py` | ② 的单点抽样工具（`--step` 秒一行），查某一小段时用；口径与上面两个相同 |

### 公共库（两条流程共用，只留一份实现）

| 文件 | 管什么 | 依赖 |
|---|---|---|
| `scripts/centerline_geom.py` | 经纬度换算、自车系变换、自车车道挑选、感知几何配对、窗口内同 x 处 y 插值相减（`window_delta`） | **纯 numpy，不 import ROS**，所以离线脚本 `python3 -I` 也能用 |
| `scripts/rscl_source.py` | **rsclbag 读包层**：起 `rscl_channel`、切 JSON、各通道时间戳口径（`stamp`）、车道/感知解析、LD 键值库（`MapStore`）、开跑前体检（`health`） | ①-B `binding_report.py` 与 ②-B `centerline_report.py` 共用；改口径只改这一处 |
| `scripts/viz_common.py` | MarkerArray / PointCloud2 读写、`TopicCache`、三路配色；几何函数从上面原样转出 | 需要 ROS 消息包，只有功能节点用 |

`rscl_source.py` 单跑就是"体检"：`python3 -I scripts/rscl_source.py <包.rsclbag>`，
打印每条通道抽样到的时间戳离包时间多远、自车车道 id 在不在 LD 里、有哪些坑。
①-B / ②-B 默认开跑前会自动做这一次（`--no-health` 跳过），问题当场说出来，
不要跑完五分钟才发现报告里少了一组数。

功能②只回答一个问题：**自车车道的 mapless 中心线到底贴着感知还是贴着 LD**，以及这个数
是从哪一段算出来的。所以画面上只给三样东西，不重画三路全图（原始几何看「输入①②③」）：

- `window`：自车车道**被计算用到的那一段**，细绿线，x 截到 ±`window_m`；
- `section` + `tick`：x=0 处一条白色细横断面（只是给眼睛一个参照），三个来源各一根短刻线
  （mapless 绿 / LD 青 / 感知 橙）；
- 一行 ASCII 读数（3D 文字只支持 ASCII），三线基本重合时整行变绿：

```
lateral offset, x in [-10, 10] m (ego frame)
ego lane 496904195
vs LD          mean 0.31 m   max 0.74 m
vs perception  mean 0.18 m   max 0.42 m   margin 3.18
LD vs perception  mean 0.24 m   max 0.61 m
```

- 横向偏差口径是 **在 x∈[-`window_m`, `window_m`] 上每 2 m 插值相减，报平均 |Δy| 和最大 |Δy|**，
  不是最近点距离，也不是只看 x=0 一个断面（单点受插值噪声和车头抖动影响太大，
  反例见 `docs/04-总结与要求/foxglove可视化插件-中心线需求草案` §6.2 的 1.6–2.0 m）；
  窗口半长 `window_m`（默认 10 m）在 `visualizer.yaml` 里调；
- LD 按 `lane.id` 与 mapless 配对，点云不带 `lane_id` 时退回几何配对并标 `geo`；
- 感知的 `trackId` 不是 lane id，只能按几何配对，所以同时报配对裕度 `margin`
  （< 0.3 m 时配对结论不可信）；
- 某一帧缺哪一路，那一路的刻线会被删掉、读数写 `-`，不留上一帧的残影。

RViz 里那行读数是 ASCII 小字，回放器顶栏还会把**同一帧的结论**说成一句中文
（`/centerline_offsets/status`，格式与功能① 的 `binding_status` 相同）：

```
② 中线 中线更接近感知：平均差 0.18 m（LD 0.31 m，差出 0.13 m）
lane 49690226 · ±10 m 平均差 · mapless-LD 0.31（最大 0.74） · mapless-感知 0.18（最大 0.42） · 配对裕度 3.18
```

`code` 用来上色：`G` 三线基本重合（绿）、`R` 差得较多（红）、`P` 更接近感知（橙）、
`L` 更接近 LD（青）、`=` 等距、`-` 无法对比（灰）。两个阈值都在 `visualizer.yaml` 里调：

- **绿**：三组两两平均差（mapless-感知 / mapless-LD / 感知-LD）都不超过 `agree_m`（默认 0.30 m）；
  只有两路数据时不会判绿；
- **红**：三组里**最大**的那一对超过 `diverge_m`（默认 0.50 m），结论点名是哪两路差多远，
  例如 `三条线彼此差得多：LD-感知 窗口平均差 1.18 m（mapless-LD 1.21、mapless-感知 0.09）`；
  只有一路可比时（另一路缺失/配不上）就在这一路上判。

红/绿都只是"这帧读数要不要人工看"的提示，**不判谁对**；0.30–0.50 m 之间仍按"更接近谁"播报。
只做"两个 diff 的绝对值谁小"的算术比较，**不说哪个对**；缺一路时直接写明缺的是哪一路，
并且分开"没收到数据"和"收到但配不上"两种原因（`这一帧没有收到感知数据` /
`这一帧感知中心线配不上自车车道` / `这一帧 LD 没有同 id 中心线`），而不是让顶栏空着。

### 功能②-C：帧间连续性

② 回答"这条线贴着谁"，②-C 回答"这条线自己两帧之间接不接得上"——车在动，上一帧的中心线
按位姿搬进下一帧坐标系后应该基本重合。量级是毫米级，RViz 里看不出来，所以只有报告，没有 A 流程：

```bash
cd projects/visualizer_ws/src/mapless_scene_visualizer/scripts
# <包名> = 包的完整文件名去掉 .rsclbag；原跑/复测各跑一遍，产物放同一个文件夹
mkdir -p ../../../../continuity_reports/<包名>
python3 centerline_continuity.py <源袋.rsclbag> \
    --out ../../../../continuity_reports/<包名>/原跑-连续性报告-日期.md \
    --csv ../../../../continuity_reports/<包名>/原跑-逐帧-日期.csv \
    --png ../../../../continuity_reports/<包名>/原跑-连续性-日期.png
```

- 口径：两帧各自最近的 INS 算相对刚体变换，把上一帧中心线搬进当前帧，在 x∈[−10, +10] m
  每 2 m 插值相减，报平均 \|Δy\|；再拆成 `shift`（整条线平移，多半是位姿/坐标）和
  `shape`（去掉平移后的形状变化，线本身在变形）；
- **只比同一条车道**：优先按 `lane.id` 认，自车车道 id 变了就用"上一帧那条线"在当前帧比。
  但有的包里 `lane.id` 会重新分配（00375 就是：同一个 id 隔一帧指到另一条车道），所以同 id
  还要过一道校验——按位姿搬到当前帧后，**整段窗口**的平均 |Δy| 超过 `--match`（默认 1.8 m）
  就改找整段差最小的车道；最小的也超出就算配不上（`same_lane=0`），这一对不计入统计，
  否则量到的是相邻车道之间的车道宽（只看 x=0 一点，合流处的交叉车道会被误认成同一条）；
- **LD 底噪是参照**：同一条地图线做完全相同的搬运再相减。地图静止，这个数就是 INS 相对
  位姿本身能抖出的量。mapless 不比它高，就谈不上"mapless 抖"；
- **颜色评判按比值定**：绿 = `残差 ≤ max(1.5×LD底噪, 5 mm)`，红 = `残差 > max(3×LD底噪, 50 mm)`，
  其余为黄（图上的状态带、报告概况里的占比）。绝对残差会被 INS 质量整体抬高，LD 底噪就是这份
  误差的当场测量；算不出底噪的少数帧用全包底噪中位数兜底，报告里写明帧数。倍数可用
  `--rat-warn` / `--rat-bad` 调；
- 红帧再分 **平移型**（`shape/res < 0.5`，整条线一起挪、形状没变）和 **形状型**（线本身在变形），
  图上形状型那一帧在状态带上打深色竖线；
- 曲线纵轴默认 0–0.5 m；残差本来就大的包（00375 的 p99 有 1 m 出头）抬到
  `主指标 p99 × 1.2`、向上取 0.5 m 的整，超出上限的帧画成顶部三角、帧数写在副标题里——
  否则真正的跳变全被截在顶上。00052 / 00205 的 p99 都在 0.11 m 以下，还是 0–0.5 m；
- `--jump`（默认 0.15 m）只决定报告里列哪几段跳变，是在 00052 / 00205 四个包上校准的；
- 报告只复述残差、状态和车道切换，**不判对错、不归因**。

## 加东西的时候

- **加一个可视化功能**：新写 `scripts/feature3_*.py`（A 流程）+ 一个离线报告脚本（B 流程），
  几何一律 import `centerline_geom`，画图用 `viz_common`，RViz 里加「功能③」分组，
  launch 里加一个 `with_feature3` 开关。**不要在离线脚本里再复制一份几何。** 编号照着
  上面「功能地图」的表往下走。
- **加一个消息包**：放到工作区 `src/` 下，`catkin_make` 会自动带上。加完发现根本没编它，
  先看文末第 3 坑。
- **改 C++ 节点**：代码按包内 `.clang-format`（Google 风格、2 空格、100 列）。

## 用 rsclbag（如 00205）跑

原始 rsclbag 里有 `roadstruct/RoadStruct` 等本工作区没有的消息包，而且 LD 中心线是
GCJ-02 经纬度，RViz 画不出来。先离线转一个「可视化包」，之后就和普通 bag 一样放：

**②-B 报告不用转包**，直接吃原始 rsclbag（和 ①-B 的 `binding_report.py` 一样）：

```bash
cd projects/visualizer_ws/src/mapless_scene_visualizer/scripts
# 三组偏差-时间曲线 + 状态时间线 + 逐帧 CSV；不需要 source ROS
# <包名> = 包的完整文件名去掉 .rsclbag；原跑/复测各跑一遍，产物放同一个文件夹
mkdir -p ../../../../centerline_reports/<包名>
python3 centerline_report.py <源袋.rsclbag> \
    --out ../../../../centerline_reports/<包名>/原跑-中心线偏差报告-日期.md \
    --csv ../../../../centerline_reports/<包名>/原跑-逐帧-日期.csv \
    --png ../../../../centerline_reports/<包名>/原跑-中心线偏差-日期.png
```

它用 `rscl_channel echo` 读四个通道（mapless / 感知 / `/ehr/ldmap` / `/sensor/ins_location`），
LD 的 GCJ-02 经纬度按**每个 mapless 帧时刻的 INS**转到自车系。

只有在 RViz 里放才需要转包：

```bash
source /opt/ros/noetic/setup.bash && source ../../../devel/setup.bash
python3 prepare_viz_bag.py <源 bag> <输出 bag>
roslaunch mapless_scene_visualizer visualize.launch bag_path:=<输出 bag>
```

转出来的可视化包（`/ehr/ldmap/centerline` 带 `lane_id`）也能直接喂 `centerline_report.py`，
这条路径需要 source ROS；点云没带 `lane_id` 会被拒（整包只能当一条线，量出来是错的）。

**时间戳坑（2026-11-11 踩过）**：rsclbag 里各通道的时间戳口径不统一，三种包见过三种：

- `/sensor/ins_location` 的 `measurementTimeNs` 比 `header.time` 晚约 1.7 s（00205）；
- `/ehr/ldmap` 的 `mapHeader.timestampNs` 比包时间快约 1.5 s（00205）；
- `/ehr/ldmap` 的 `mapHeader` 直接打**重跑时刻**，比包时间晚 15.7 h（00052）。

前两种拿错时间轴会把 LD 地图沿线推十几米、掉出 ±10 m 窗口（表现是"一部分帧没有 LD"）；
第三种更狠——按时间戳归并会把整条 LD 流排到最后一帧之后，**一帧都配不上**，而且报告
照样出，只是少了 LD 那一组。现在的口径：

- INS 用 `header.time`；mapless / 感知用各自的帧时间；
- **LD 完全不看自己的时间戳**：`rscl_source.MapStore` 按 `lane.id` 键值取用
  （背景线程持续并入，同一 id 后者覆盖）。自车要哪条线由"自车车道 id"决定，
  不由"消息什么时候到"决定；
- 开跑前 `health()` 抽样体检，时间戳对不上、自车车道 id 不在 LD 里都会当场打出来。

`prepare_viz_bag.py` 输出三路话题，都是工作区已有的消息类型：
`/maplesslm/scene_navi_map`、`/perception/nv_cameras/road_geometry`（原样拷贝）和
`/ehr/ldmap/centerline`（`sensor_msgs/PointCloud2`，x/y/z + 本地约定的 `lane_id` 字段，
`header.stamp` 保留 LD 自己的时间，便于以后做延迟统计）。它按每个 mapless 帧重算，
所以车在动的时候 LD 青线不会粘在自车上。

## 编译与运行

```bash
cd /home/dfyx/th_workspace/projects/visualizer_ws
source /opt/ros/noetic/setup.bash
catkin_make
source devel/setup.bash
```

一条命令起全套（roscore + 回放 + 节点 + RViz，功能①②都在）：

```bash
# 不带参数默认放 bags/original/00004…；传 "" 则只接在线话题、不回放
bash src/mapless_scene_visualizer/scripts/run_visualizer.sh [bag 路径]
```

或者自己拼，参数都在 yaml 里：

```bash
roslaunch mapless_scene_visualizer visualize.launch bag_path:=/绝对路径/xxx.bag
```

launch 默认的 `bag_path` 指向 `../bags/maplesslm_out_check.000.bag`，而 `projects/bags/`
**不入库**——换机器后这个文件不存在，必须用 `bag_path:=` 指定本机的包。

只接在线话题、不播放 bag：

```bash
roslaunch mapless_scene_visualizer visualize.launch play_bag:=false
```

可配置参数：`~input_topic`、`~perception_topic`、`~ldmap_centerline_topic`、`~frame_id`、
`~centerline_jump_threshold`、`~flash_hz`、`~dark_alpha`、`~front_gap`、`~face_offset_sign`、
`~show_base_link_axes` 和 `~axes_length`。
默认绘制 `base_link` 红色 X、绿色 Y、蓝色 Z 坐标轴。

节点的全部运行参数统一写在 `config/visualizer.yaml`，`visualize.launch` 会将它加载到节点
私有命名空间。也可以使用另一份配置文件启动：

```bash
roslaunch mapless_scene_visualizer visualize.launch config_file:=/绝对路径/visualizer.yaml
```

同一份 yaml 也会加载到功能节点各自的私有命名空间，`frame_id`、`input_topic`、
`perception_topic`、`ldmap_centerline_topic` 两个节点共用；功能②自己的参数是
`~publish_hz`、`~window_m`、`~agree_m`、`~diverge_m`、`~show_ego_lane_lines`、`~show_text`、
`~text_x`、`~text_y`、`~text_size`。
功能②可以单独关掉：`with_centerline_offsets:=false`。

本体车通过 YAML 默认使用包内可稳定渲染的原始 `dae/models/Audi_R8.dae`，通过
`MESH_RESOURCE` Marker 加载。可用 `ego_vehicle_mesh`、`ego_vehicle_mesh_scale` 和
`ego_vehicle_mesh_z` launch 参数更换模型、调整缩放及离地高度。

状态映射：3 绿、4 黄、5 红、6/7/8 分别为绿/黄/红闪，9 为暗灯。
Marker 使用消息的 `centroid` 和 `quaternion`，尺寸使用 `length/width/height`；默认坐标系为
bag 中其他可视化话题使用的 `base_link`。

灯型映射中，2 为圆灯，4/5/6 分别绘制左转/直行/右转箭头，7 为掉头箭头，
8/9/10 分别绘制左转+直行、左转+掉头、右转+直行组合形状。

## 交通标志覆盖范围

`TrafficSign.type` 的 0～109 全部按协议表解析。即使某个类型没有出现在当前 bag 中，
节点也会显示标志底板、ID 和协议名称，不会丢弃。限速、车道方向、禁停、限高/限重/限宽等
常见类型使用专用的程序化图案；其余类型目前使用通用底板作为兜底。图案由 RViz Marker
离线生成，不依赖网络图片。

灯面和箭头不会放在黑色灯壳中心，而是沿红绿灯局部 X 法向移动到灯壳前表面之外。
前移间隙由 `~front_gap` 控制（默认 0.10 m）；若某批数据的正面法向相反，可设置
`~face_offset_sign:=-1.0`。

## 三个坑（踩过，别再踩）

1. `visualize.launch` 会设全局 `use_sim_time=true`，launch 退出后这个参数**还留在 master 上**。
   之后单独 `rosrun` 功能节点会以为在用仿真时间，时钟不走、`Timer` 不触发，表现是"节点起来了
   但不出图"。单跑前先 `rosparam set /use_sim_time false`。
2. `viz_common.py` 是模块，不能放进 `catkin_install_python(PROGRAMS …)`——生成的 devel wrapper
   只是 `exec` 源文件的壳，被 `import` 时拿不到任何定义。要用 `install(FILES …)`，
   脚本里再按 `__file__` 把同目录插进 `sys.path`。
3. `build/CMakeCache.txt` 里可能留着 `CATKIN_WHITELIST_PACKAGES` 白名单。改名/加包后
   `catkin_make` 一声不响地跳过新包（`build/` 下连目录都不建），就是因为白名单里还是旧包名。
   清掉再编：`catkin_make -DCATKIN_WHITELIST_PACKAGES=""`。

改动记录（改了什么、为什么、怎么验证）见 [`projects/我的改动.md`](../../../../我的改动.md)。
