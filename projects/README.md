# projects：能跑的东西和原始数据

这个目录放**代码、数据、产出物**。讲道理、下结论、定需求的文字在 [`../docs/`](../docs/)，
不要在这里新建报告目录——按主题放 `docs/`，图放 `docs/figures/`。

## 功能 → 流程 → 文件/产物

一个功能 = 一条业务结论，两条流程：**A 在 RViz 里看当时发生了什么，B 用同一口径离线跑整包出报告**。
详细说明和参数见包 README 的「功能地图」，这里只给"东西在哪"。

| 功能 | A：RViz 可视化流程 | B：rsclbag 报告流程 | 产物 |
|---|---|---|---|
| **功能①** 绑定结论（红绿灯-停止线-车道） | 包内 C++ 节点 + `run_visualizer.sh` / `run_visualizer_player.sh` | 包内 `scripts/binding_report.py` | [`binding_reports/`](binding_reports/)（md + 逐帧 CSV + PNG） |
| **功能②** 中线偏差（mapless-感知-LDMap） | 包内 `scripts/feature2_centerline_offsets.py` | 包内 `scripts/centerline_report.py`（画图 `centerline_report_chart.py`） | [`centerline_reports/`](centerline_reports/)（按包分文件夹，`原跑-*` / `复测-*`） |
| **功能②-C** 帧间连续性 | 无（量级毫米，RViz 看不出） | 包内 `scripts/centerline_continuity.py`（画图 `centerline_continuity_chart.py`） | [`continuity_reports/`](continuity_reports/)（同上） |

两条流程共用的几何口径只有一份：包内 `scripts/centerline_geom.py`（纯 numpy）——
离线脚本必须 import 它，不要再复制。

| 目录 / 文件 | 大小 | 入 git | 是什么 |
|---|---|---|---|
| [`visualizer_ws/`](visualizer_ws/) | 源码级 | 是（`build/`、`devel/`、`dae/` 除外） | ROS Noetic catkin 工作区：消息包 + 红绿灯/中心线 RViz 可视化包。见 [包 README](visualizer_ws/src/mapless_scene_visualizer/README.md) |
| [`bags/`](bags/) | ~15 G | **否** | 转好的 ROS 包 + 原始 rsclbag。换机器要重新放，见下表 |
| [`localization_data/`](localization_data/) | 52 M | **否** | 车号 901 的定位源遥测 CSV（1 Hz，2026-11-06），是定位源可视化报告的唯一数据源 |
| [`binding_reports/`](binding_reports/) | 小 | 是 | ①-B 绑定状态报告（00356 / 00421 / 00219 / 00055）：只复述 mapless 输出了什么，不判对错 |
| [`centerline_reports/`](centerline_reports/) | 小 | 是 | ②-B 中线偏差报告（00205、00375），按包分文件夹 |
| [`continuity_reports/`](continuity_reports/) | 小 | 是 | ②-C 帧间连续性报告（00375），按包分文件夹 |
| [`smoke_test-tunnel_toolkit-2026-10-29/`](smoke_test-tunnel_toolkit-2026-10-29/) | 3.7 M | 是 | 隧道报告工具包的**冒烟测试**产出（输入不是隧道，只为证明工具链能跑通）。不是隧道结论 |
| [`noa3_centerline_gap-2026-10-30/`](noa3_centerline_gap-2026-10-30/) | 304 K | 是 | 00346（NOA3）包上的中心线偏置两张图，**没有配套文字结论** |
| [`我的改动.md`](我的改动.md) | 小 | 是 | 对交接副本做过的每一处改动：改了什么、为什么、怎么验证 |

## `bags/` 里都是什么

| 子目录 | 大小 | 用在哪 |
|---|---|---|
| `00205-car001.087/` | 1.0 G | 中心线三路对比、功能②（用 `clip4/ros/00205_ins…`，带 `/sensor/ins_location` 才能把 LD 经纬度转到自车系） |
| `00356-car001.020/` | 2.8 G | 00356 绑定状态报告、未解决问题统计（2026-11-06） |
| `00220_v20_54/` | 2.3 G | 需求说明书、术语与推荐车道 |
| `original/` | 2.7 G | 00004 城市直行包：冒烟测试、道路 id 说明 |
| `maplesslm_out_check.000.bag` | 704 M | `visualize.launch` / `visualizer.yaml` 的默认 `bag_path` |
| `00346_noa3/` | 2.7 G | 只有 `noa3_centerline_gap-2026-10-30/` 那两张图的原始数据，文档里没有引用 |
| `ros_converted_00193/` | 2.3 G | 文档里没有引用 |

数据包都是本地转换产物（`.gitignore` 里的 `projects/bags/`），**换机器/重装后是空的**，
所有命令里的包路径都要按本机重填。

## 找东西

- 想跑起来看效果 → 看 [`mapless_scene_visualizer/README.md`](visualizer_ws/src/mapless_scene_visualizer/README.md)；
- 想知道某个结论怎么来的 → `docs/`，按主题分目录，不按天；
- 想知道比交接原件改了什么 → [`我的改动.md`](我的改动.md)；
- 别人的原始交接材料（只读、不入库）→ `../refs/`。
