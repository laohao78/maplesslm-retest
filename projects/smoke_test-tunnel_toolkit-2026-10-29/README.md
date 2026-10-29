# 隧道工具包冒烟测试（2026-10-29）

**这不是隧道场景评估报告。** 输入包不是隧道，本目录只用来证明工具包能跑通。

## 输入

| 项 | 值 |
|---|---|
| ROS bag | `projects/bags/original/00004-car001.006.20261026173558_1793007358894233344.bag` |
| 来源 | `~/下载/00004-car001.006.20261026173558_1793007358894233344.rsclbag` |
| 场景 | 约 1.5 km 城市直行路，3~4 车道，0 红绿灯，1116 交通标志，非隧道 |
| 时长 / 里程 | 120.0 s / 1526 m |

## 用的工具

`refs/段钧珂交接/02_脚本与工具/tunnel_report_analysis_toolkit/run_tunnel_report.sh`

运行方式（仓库根目录）：

```bash
PATH="/home/dfyx/th_workspace/.venv/bin:$PATH" \
bash "refs/段钧珂交接/02_脚本与工具/tunnel_report_analysis_toolkit/run_tunnel_report.sh" \
  "$(pwd)/projects/bags/original/00004-car001.006.20261026173558_1793007358894233344.bag" \
  "$(pwd)/projects/smoke_test-tunnel_toolkit-2026-10-29" \
  "$(pwd)/projects/smoke_test-tunnel_toolkit-2026-10-29/冒烟测试-隧道工具包-2026-10-29.docx"
```

`.venv` 是 `python3 -m venv --without-pip --system-site-packages` 建的，再用系统 pip
`--target` 装了 `scipy 1.10.1` + `python-docx 1.1.2`。不能用 `pip --user`：脚本里写死了
`PYTHONNOUSERSITE=1`。

## 验证到了什么

| 项 | 结论 |
|---|---|
| 依赖 | 齐（scipy / python-docx / matplotlib / rosbag） |
| 工具包要求的 9 个话题 | 全在 |
| 产出 | docx + 2 份 json + 5 份 csv + 9 张图 |
| 指标口径 | 建图-感知 0.05~0.15 m，与段钧珂隧道基线 0.05~0.13 m 同量级 |
| 定位状态 | GOOD 12000/12000 |

## 已知问题

### 1. 横向跳变指标失效（脚本缺陷，不是数据问题）

报告写「超阈值 932 次」，**这是假的**。

`generate_tunnel_merged_report.py:249` 用 `est_yaw_aligned` 做横向投影，而这个 yaw 是对齐到
INS yaw 的；INS 的 yaw 是**方位角**（从北起顺时针），轨迹却是 **ENU**（从东起逆时针）。实测：

```
ENU 运动方向 θ = 82.42°
INS yaw      ψ =  7.63°
θ + ψ          = 90.04°   （散布仅 0.06°）
```

公式把「前进位移」当成了「横向位移」：

| 算法 | mean \|Δlat\| | 超 0.2 m |
|---|---|---|
| 原公式 | 0.123 m | 932 帧 |
| 换成 ENU 航向（`90° − ψ`） | 0.0001 m | 0 帧 |

每帧总位移本身才 0.129 m —— 原公式报出的「横向跳变」几乎等于全部前进距离。

**结论：这一项不能用于任何判定。** 段钧珂的隧道基线里同一项也超阈值 1509 次（49001 抽样中
3.1%，本包 7.8%），说明历史报告中的横向跳变结论都需要按这个口径复核。

### 2. `chamfer_timeseries.csv` 只有表头

它统计的是「感知车道线 vs **在线建图**车道线」，需要 `/maplesslm/scene_navi_map_online`。
本包只有融合图（`mapType=8`），没有在线图话题。属话题缺失，不是计算失败。

`additional_metrics.json` 里以下条目同样因为话题不存在而为空：

- `online_map`（0 帧）
- `online_laneline_pc`（0 帧）
- `object_fov120`（0 帧，本包只有 `/perception/nv_cameras/object`）

### 3. 纵向误差 0.935 m 几乎等于全部 APE

横向 0.041 m、纵向 0.935 m、APE 0.936 m。0.935 m ÷ 12.7 m/s ≈ **74 ms**，像是融合与 INS 之间
的固定时间偏移，而不是定位精度问题。待查，不要写成「横向定位差」。

## 文件说明

| 文件 | 内容 |
|---|---|
| `冒烟测试-隧道工具包-2026-10-29.docx` | 主报告（原脚本输出名是「隧道场景行车融合实车测试报告.docx」，已改名避免误传） |
| `tunnel_scene_metrics.json` | 定位 + 建图-感知一致性原始指标 |
| `additional_metrics.json` | 话题频率、地图/感知计数 |
| `run.log` | 完整运行日志。**注意：日志末尾记录的输出路径还是改名前的旧文件名。** |
| `tunnel_*.png` / `vehicle_comfort_*.png` | 图，文件名由脚本固定生成，未改 |

## 要做真隧道报告，还缺什么

需要隧道场景的原始 `.rsclbag`。本机没有 —— `refs/段钧珂交接/05_分析结果` 里只有隧道场景的
**分析结果**（`隧道_20260611_112529`、`隧道_20260714_merged_023_026`），没有原始包。
