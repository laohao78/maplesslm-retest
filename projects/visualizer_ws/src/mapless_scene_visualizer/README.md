# mapless_scene_visualizer：mapless 场景的 RViz 可视化 + 离线报告

包名原叫 `scene_traffic_light_visualizer`（2026-11-09 改名）。现在它不只画红绿灯：
三路输入 + 功能① 绑定结论 + 功能② 中线偏差 + 两条离线流程的工具都在这里，
「红绿灯」只是功能① 的一半。节点名和话题名**没有**跟着改
（`/traffic_light_visualizer/*` 是功能① 的对外接口，需求说明书里写死了）。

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
再用同一个口径离线跑整包、出报告（B）。两条流程共用同一份几何口径，见文末「公共库」。

| 功能 | 流程 | 入口 | 算/出什么 | 产物 |
|---|---|---|---|---|
| **功能①** 绑定结论（红绿灯-停止线-车道） | **①-A RViz 可视化**（在线、逐帧） | `run_visualizer.sh` / `run_visualizer_player.sh` → C++ 节点 `traffic_light_visualizer_node` | 灯/停止线/车道边界/车道 ID 的 Marker + `binding_status`（`code\|中文1\|中文2\|ASCII`，回放器顶栏播报）+ 左上角面板 | RViz 画面；`/traffic_light_visualizer/*` |
| | **①-B rsclbag 报告**（离线、整包） | `scripts/binding_report.py` | 逐帧判同一套规则：概况 / 状态时间线 / 翻转点 | `projects/binding_reports/<车号>-绑定状态报告-日期.md` + 逐帧 CSV + 状态图 PNG |
| **功能②** 中线偏差（mapless-感知-LDMap） | **②-A RViz 可视化**（在线、逐帧） | `feature2_centerline_offsets.py`（launch 开关 `with_centerline_offsets`） | 计算段 + x=0 横断面 + 三根刻线 + 一行读数 → `/centerline_offsets/markers` | RViz 画面 |
| | **②-B rsclbag 报告**（离线、整包） | `scripts/measure_centerline_offsets.py`（量测已经能跑，**报告形态待写**） | 逐 `--step` 秒一行：车道 id / 三个 y / 两个 diff / 配对裕度 | 暂无正式产物 |

①-A 与 ①-B 是同一件事的两种粒度，不是新旧替代：A 看"这一帧为什么没绑上"，B 看"整个包怎么变、翻了几次"。
两条流程的判定规则要一起改（C++ 在 `src/traffic_light_visualizer.cpp`，离线在 `scripts/binding_report.py`，
需求口径见 `docs/04-总结与要求/foxglove可视化插件-需求说明书` 的 BR-01～BR-05）。

配套工具（都在 `scripts/`，和功能放一起）：

| 工具 | 作用 |
|---|---|
| `run_visualizer.sh` | 一条命令：roscore + 回放 + 节点 + RViz（功能①②都在） |
| `run_visualizer_player.sh` | 一条命令：节点 + RViz + 带进度条的回放器 |
| `bag_player_gui.py` | 回放器：暂停/步进/调速/循环，顶部播报功能①给出的绑定结论 |
| `prepare_viz_bag.py` | rsclbag → 可视化包（补出 `/ehr/ldmap/centerline`），功能② 离线跑之前先转包 |
| `binding_report_chart.py` | ①-B 的画图件，`binding_report.py --png` 会自动调它 |

### 公共库（两条流程共用，只留一份实现）

| 文件 | 管什么 | 依赖 |
|---|---|---|
| `scripts/centerline_geom.py` | 经纬度换算、自车系变换、自车车道挑选、感知几何配对、同 x 处 y 插值 | **纯 numpy，不 import ROS**，所以离线脚本 `python3 -I` 也能用 |
| `scripts/viz_common.py` | MarkerArray / PointCloud2 读写、`TopicCache`、三路配色；几何函数从上面原样转出 | 需要 ROS 消息包，只有功能节点用 |

加功能③的路子：新写一个 `scripts/feature3_*.py`（A 流程）+ 一个离线报告脚本（B 流程），
几何一律 import `centerline_geom`，画图用 `viz_common`，RViz 里加「功能③」分组，
launch 里加一个 `with_feature3` 开关。**不要在离线脚本里再复制一份几何。**

功能②只回答一个问题：**自车车道的 mapless 中心线到底贴着感知还是贴着 LD**，以及这个数
是从哪一段算出来的。所以画面上只给三样东西，不重画三路全图（原始几何看「输入①②③」）：

- `window`：自车车道**被计算用到的那一段**，细绿线，x 截到 ±20 m；
- `section` + `tick`：x=0 处一条白色细横断面，三个来源各一根短刻线
  （mapless 绿 / LD 青 / 感知 橙），刻线间距就是读数里的 `diff`；
- 一行 ASCII 读数（3D 文字只支持 ASCII）：

```
lateral y at x = 0 (ego frame)
ego lane 496904195    +0.01 m
LD same id   -0.95 m    diff +0.97 m
perception 865  -0.19 m    diff +0.20 m  margin 3.18
```

- 横向偏差口径是 **x=0 处 y 线性插值后相减**，不是最近点距离（理由见
  `docs/04-总结与要求/foxglove可视化插件-中心线需求草案` §6.2 的 1.6–2.0 m 反例）；
- LD 按 `lane.id` 与 mapless 配对，点云不带 `lane_id` 时退回几何配对并标 `geo`；
- 感知的 `trackId` 不是 lane id，只能按几何配对，所以同时报配对裕度 `margin`
  （< 0.3 m 时配对结论不可信）；
- 某一帧缺哪一路，那一路的刻线会被删掉、读数写 `-`，不留上一帧的残影。

## 用 rsclbag（如 00205）跑

原始 rsclbag 里有 `roadstruct/RoadStruct` 等本工作区没有的消息包，而且 LD 中心线是
GCJ-02 经纬度，RViz 画不出来。先离线转一个「可视化包」，之后就和普通 bag 一样放：

```bash
cd projects/visualizer_ws/src/mapless_scene_visualizer/scripts
source /opt/ros/noetic/setup.bash && source ../../../devel/setup.bash
# 把 /ehr/ldmap 按每个 mapless 帧、用该时刻 INS 位姿转成 base_link 自车系点云
python3 prepare_viz_bag.py <源 bag> <输出 bag>
roslaunch mapless_scene_visualizer visualize.launch bag_path:=<输出 bag>
```

`prepare_viz_bag.py` 输出三路话题，都是工作区已有的消息类型：
`/maplesslm/scene_navi_map`、`/perception/nv_cameras/road_geometry`（原样拷贝）和
`/ehr/ldmap/centerline`（`sensor_msgs/PointCloud2`，x/y/z + 本地约定的 `lane_id` 字段，
`header.stamp` 保留 LD 自己的时间，便于以后做延迟统计）。它按每个 mapless 帧重算，
所以车在动的时候 LD 青线不会粘在自车上。

## 编译与运行

```bash
cd /media/djk/Djk/yx_work/traffic_light_visualizer_ws
source /opt/ros/noetic/setup.bash
catkin_make
source devel/setup.bash
roslaunch mapless_scene_visualizer visualize.launch
```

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
`~publish_hz`、`~show_ego_lane_lines`、`~show_text`、`~text_x`、`~text_y`、`~text_size`。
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

代码统一遵循包内 `.clang-format`（Google 风格、2 空格缩进、100 列限制）。

灯面和箭头不会放在黑色灯壳中心，而是沿红绿灯局部 X 法向移动到灯壳前表面之外。
前移间隙由 `~front_gap` 控制（默认 0.10 m）；若某批数据的正面法向相反，可设置
`~face_offset_sign:=-1.0`。
