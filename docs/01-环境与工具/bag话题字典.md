# bag 话题字典

针对 `00004-car001.006.20261026173558_1793007358894233344.rsclbag`（79 通道 / 120 s / 2026-10-26 17:35:58）。

数据来源：`rsclbag info --detail` 实测导出，频率 = 条数 ÷ 120 s。

---

## 怎么用这份字典

1. **先看第 0 节** —— 90% 的场合你只需要那 6 个话题。
2. 在可视化工具里看到一个不认识的话题，按名字首段去第 1–8 节查分组。
3. 想知道能不能画出图形，看[附录 A](#附录-a能显示-vs-不能显示)。
4. 想查任何包的任意话题，看[附录 B](#附录-b自己查的三个命令)。

图例：**★ 核心** = 你的工作直接依赖；**○ 输入/参考** = 链路上下游；**— 无关** = 其他模块的旁路数据。

---

## 0. 只需要关心这 6 个

| 话题 | 类型 | 频率 | 是什么 | 看什么 |
|---|---|---|---|---|
| `/localization/odomstate_info` | OdomStateInfo | 100 Hz | **定位最终输出** | `statusInfo`、`positionFlu`、速度、协方差 |
| `/maplesslm/scene_navi_map` | SceneNaviMap | 13.5 Hz | **融合后地图**（LD + 在线图） | 车道线几何（自车系） |
| `/maplesslm/scene_navi_map_online` | SceneNaviMap | 13.5 Hz | 纯在线建图（未融合 LD） | 同上，用来对比融合效果 |
| `/ehr/ldmap` | RoadStruct | 1 Hz | LD 车道级先验图 | 地图融合的来源之一 |
| `/ehr/sdmap` | SDMap | 1 Hz | SD 导航地图 | 粗粒度路网 |
| `/perception/fusionlane` | FusionLane | 20 Hz | 感知车道线 | 地图的原料 |

配套输入（定位链路的原始数据）：

| 话题 | 类型 | 频率 | 是什么 |
|---|---|---|---|
| `/sensor/ins` | Ins | 100 Hz | 组合导航解算结果 |
| `/sensor/ins_location` | NavStateInfo | 100 Hz | 组合导航位置/速度/姿态 |
| `/sensor/ins_imu` | Imu | 100 Hz | INS 输出的 IMU |
| `/sensor/imu` | Imu | 100 Hz | 车体 IMU 原始数据 |
| `/sensor/gnss` | Gnss | 5 Hz | GNSS 原始观测 |

> 注意 `/sensor/ins_imu` 和 `/sensor/imu` 类型都是 `Imu`，但**来源不同**：前者来自组合导航盒，后者来自车体 IMU。对比两者能判断 INS 是否正常工作。

---

## 1. 传感器（11 个）

| 话题 | 类型 | 频率 | 是什么 | |
|---|---|---|---|---|
| `/sensor/ins` | Ins | 100 | 组合导航解算输出 | ○ |
| `/sensor/ins_location` | NavStateInfo | 100 | 组合导航位置/速度/姿态 | ○ |
| `/sensor/ins_imu` | Imu | 100 | INS 内部的 IMU | ○ |
| `/sensor/imu` | Imu | 100 | 车体 IMU 原始数据 | ○ |
| `/sensor/gnss` | Gnss | 5 | GNSS 原始观测 | ○ |
| `/sensor/radar` | RadarTrackArray | 50 | 毫米波雷达目标 | — |
| `/sensor/radar_trans` | RadarTrackArray | 50 | 雷达目标（转发行） | — |
| `/sensor/radar_marker` | MarkerArray | 50 | 雷达目标的可视化标记 | — |
| `/sensor/lidar_diagnostic` | DiagnosticArray | 10 | 激光雷达健康状态 | — |
| `/sensor/camera/center_camera_fov120/encode` | CameraEncodedStruct | 20 | 前视 120° 相机图像 | — |
| `/sensor/camera/center_camera_fov30/encode` | CameraEncodedStruct | 20 | 前视 30° 相机图像 | — |

## 2. 定位（1 个）

| 话题 | 类型 | 频率 | 是什么 | |
|---|---|---|---|---|
| `/localization/odomstate_info` | OdomStateInfo | 100 | 融合定位结果：位姿 + 速度 + 协方差 + 状态 | ★ |

## 3. MaplessLM（2 个）

| 话题 | 类型 | 频率 | 是什么 | |
|---|---|---|---|---|
| `/maplesslm/scene_navi_map` | SceneNaviMap | 13.5 | 融合后的场景导航图，`mapType: 8`，points 是**自车坐标系** | ★ |
| `/maplesslm/scene_navi_map_online` | SceneNaviMap | 13.5 | 只用在线感知建图，`mapType: 5` | ★ |

> 两个话题类型相同，靠 `mapType` 字段区分。比 `scene_navi_map` 和 `_online` 的差异，就是融合算法做到的事。

### 3.1 摊平出来的点云话题（本包有）

`scene_navi_map` 里的几何被另外摊平成 PointCloud2，方便 RViz 直接加：

| 话题 | 频率 | 来源 |
|---|---|---|
| `/maplesslm/scene_navi_map/laneline` | 14.5 | `roadStructure.lines` |
| `/maplesslm/scene_navi_map/centerline` | 14.5 | `roadStructure.lanes` 中心线 |
| `/maplesslm/scene_navi_map/stopline` | 14.5 | `roadStructure.stopLines` |
| `/maplesslm/scene_navi_map/crosswalk` | 14.5 | `roadStructure.crossWalks` |

同样的还有 LD 先验 `1 Hz` 的 `/ehr/ldmap/{laneline,stopline,crosswalk}`、感知 `9 Hz` 的
`/perception/nv_cameras/road_geometry/{laneline,stopline,crosswalk}`。

## 3b. 红绿灯 / 停止线：当前这个包全空

`00004-car001.006` 是 1.5 km 城市直行段，**全程没有路口**，所以这几类要素一个都没有 —— 不是可视化漏了。

`roadStructure`（`/maplesslm/scene_navi_map`，1622 帧）非空帧统计：

| 字段 | 非空帧 | 总个数 |
|---|---|---|
| `lines` 车道线 | 1622 | 50051 |
| `trafficSigns` 交通标志 | 646 | 1116 |
| `roadMarkers` 路面标记 | 1483 | 3798 |
| `lanes` / `sections` | 1622 | 33364 / 11078 |
| `stopLines` 停止线 | **0** | **0** |
| `trafficLights` 红绿灯 | **0** | **0** |
| `crossWalks` 斑马线 | **0** | **0** |
| `junctions` 路口 | **0** | **0** |
| `areas` / `poles` / `speedBumps` | **0** | **0** |

点云话题也一致：`/maplesslm/scene_navi_map/stopline`（1622 帧）、`/ehr/ldmap/stopline`（120 帧）、
`.../crosswalk` 全部是**空点云**；只有 `/perception/nv_cameras/road_geometry/stopline` 在 1037 帧里
有 6 帧非空（最多 16 点），是感知的零星检出。

**全包 79 个话题里没有任何红绿灯话题。**

要看红绿灯，得换成带路口场景的包；停止线在同一批包里。注意 `traffic_light_visualizer` 本身
**只读 `roadStructure.trafficLights`，不画停止线**（`traffic_light_visualizer.cpp:580` 是全工具唯一的
语义要素读取处）—— 就算有停止线它也显示不出来，得另加订阅。

## 4. 地图与导航（8 个）

| 话题 | 类型 | 频率 | 是什么 | |
|---|---|---|---|---|
| `/ehr/ldmap` | RoadStruct | 1 | LD 车道级地图（先验） | ○ |
| `/ehr/sdmap` | SDMap | 1 | SD 导航地图 | ○ |
| `/map/local_map_info` | LocalMapInfo | 10 | 局部地图信息 | — |
| `/map/road_scene` | RoadScene | 0.18 | 道路场景描述（偶尔触发） | — |
| `/map/guidance` | Guidance | 13.5 | 引导信息（车道级导航） | — |
| `/map/guidance_marker` | MarkerArray | 13.5 | 引导信息的可视化 | — |
| `/amap/nav_realtime/info` | AmapNaviInfo | 1 | 高德实时导航信息 | — |
| `/amap/nav_route/info` | GlobalRouteList | 0.1 | 高德全局路线（起终点变化才发） | — |

## 5. 感知（17 个）

| 话题 | 类型 | 频率 | 是什么 | |
|---|---|---|---|---|
| `/perception/fusionlane` | FusionLane | 20 | **融合车道线**（地图的原料） | ★ |
| `/perception/fusion/object` | ObjectFrame | 28.7 | 多传感器融合目标 | — |
| `/perception/fusion/objects` | ObjectFrame | 18.9 | 融合目标（另一路输出） | — |
| `/perception/nv_cameras/road_geometry` | RoadGeometryFrame | 8.6 | 路面几何（地图输入之一） | ○ |
| `/perception/nv_cameras/occ_info` | OccupancyInfo | 8.6 | 占用栅格 | — |
| `/perception/nv_cameras/occ_info_model` | OccupancyInfo | 8.6 | 模型版占用栅格 | — |
| `/perception/nv_cameras/object` | ObjectFrame | 8.6 | 摄像头目标 | — |
| `/perception/nv_cameras/failsafe` | FailsafeFrame | 1 | 摄像头失效兜底 | — |
| `/perception/center_camera_fov120/object` | ObjectFrame | 20 | 120° 相机目标 | — |
| `/perception/center_camera_fov120/road_semantics` | RoadSemanticsFrame | 10 | 120° 相机路面语义 | ○ |
| `/perception/center_camera_fov120/env_odd` | EnvODDFrame | 1 | 120° 相机环境 ODD | — |
| `/perception/center_camera_fov30/object` | ObjectFrame | 20 | 30° 相机目标 | — |
| `/perception/center_camera_fov30/road_semantics` | RoadSemanticsFrame | 10 | 30° 相机路面语义 | ○ |
| `/perception/center_camera_fov30/env_odd` | EnvODDFrame | 5 | 30° 相机环境 ODD | — |
| `/perception/lidar/deepnet_objects` | ObjectFrame | 10 | 激光深度学习目标 | — |
| `/perception/lidar/rulebase_objects` | ObjectFrame | 10 | 激光规则法目标 | — |
| `/perception/lidar_gop/object` | ObjectFrame | 8.6 | GOP 激光目标 | — |

## 6. 预测（2 个）

| 话题 | 类型 | 频率 | 是什么 | |
|---|---|---|---|---|
| `/prediction/objects` | Prediction | 27.8 | 目标轨迹预测 | — |
| `/prediction/objects_vd` | Prediction | 7.8 | 变道预测 | — |

## 7. 规划与控制（23 个）

| 话题 | 类型 | 频率 | 是什么 | |
|---|---|---|---|---|
| `/planning/trajectory` | Trajectory | 8.6 | 规划轨迹 | — |
| `/planning/trajectory_marker` | MarkerArray | 8.6 | 规划轨迹可视化 | — |
| `/planning/planning_module_status` | ModuleStatusArray | 8.6 | 规划模块状态 | — |
| `/planning/planning_diagnostic` | DiagnosticArray | 0.4 | 规划诊断 | — |
| `/planning/speed_planner_debug` | SpeedPlannerDebugMsgs | 8.6 | 速度规划调试 | — |
| `/planning/abnormal_reminder` | PlanningRemindInfo | 8.6 | 异常提醒 | — |
| `/planning/body_control` | BodyControl | 8.6 | 车身控制（灯光/喇叭等） | — |
| `/planning/body_control_mrm` | BodyControl | 9.9 | MRM 车身控制 | — |
| `/planning/l3_planning_alarm` | L3PlanningAlarm | 8.6 | L3 规划告警 | — |
| `/l3_pilot_control/control_command` | L3DrivingControlCmd | 50 | L3 控制指令 | — |
| `/l3_pilot_control/control_debug` | L3DrivingControlCmdDebug | 50 | L3 控制调试 | — |
| `/pilot_mrm_control/control_command` | L3DrivingControlCmd | 50 | MRM 控制指令 | — |
| `/mrm_control_debug_info` | MrmControlDebugInfo | 50 | MRM 控制调试 | — |
| `/mrm/trajectory` | MrmTrajectory | 9.9 | MRM 降级轨迹 | — |
| `/mrm/reference_trajectory` | MrmTrajectory | 9.9 | MRM 参考轨迹 | — |
| `/mrm_stop_point` | Point | 9.9 | MRM 停车点 | — |
| `/msm/dpstatemachine` | DpStateMachine | 50 | 驾驶模式状态机 | — |
| `/l3/scenario_recognition` | ScenarioRecognitionOutput | 10 | 场景识别 | — |
| `/l3_odc_detection` | DiagnosticArray | 10 | ODC 检测 | — |
| `/reference_point` | Pose | 50 | 参考点 | — |
| `/lat_preview_point` | Pose | 50 | 横向预瞄点 | — |
| `/lon_preview_point` | Pose | 50 | 纵向预瞄点 | — |
| `/UniAD/PlanningDebug` | UniADPlanningDebug | 7.8 | UniAD 规划调试 | — |

## 8. 车控 · 诊断 · 状态 · V2X（15 个）

| 话题 | 类型 | 频率 | 是什么 | |
|---|---|---|---|---|
| `/canbus/vehicle_report` | VehicleReport | 99.9 | CAN 总线整车报文 | — |
| `/driver/chassis_info_s31a` | ChassisInfoS31A | 99.9 | 底盘信息（转向/油门/制动） | ○ |
| `/mcu/vehicle_processing` | Vehicleprocessing | 195.7 | MCU 车辆数据处理 | — |
| `/mcu/nop_status` | NOPStatus | 98.4 | NOP 功能状态 | — |
| `/mcu/state_machine` | MCUStateMachineInfo | 98.4 | MCU 状态机 | — |
| `/transmsg_l3/had_adas` | Transmsg | 100 | HAD/ADAS 信号转发 | — |
| `/transmsg_l3/fradar` | Transmsg | 92.9 | 前雷达信号转发 | — |
| `/transmsg_l3/mmwave` | Transmsg | 50 | 毫米波信号转发 | — |
| `/state/state_info` | SysFuncState | 10 | 系统功能状态 | — |
| `/state/odd_check_info` | OddInfoArray | 10 | ODD 检查结果 | — |
| `/diagnostic/driver_info` | DiagnosticArray | 19.7 | 驱动诊断 | — |
| `/diagnostic/summary_info` | DiagnosticArray | 9.9 | 汇总诊断 | — |
| `/diagnostic/transmsg_l3` | DiagnosticArray | 9.8 | 转发诊断 | — |
| `/alarm/alarm_ctrl` | AlarmCtrl | 10 | 告警控制 | — |
| `/network/v2x_commands_std` | V2xInfoStd | 10 | V2X 消息 | — |

---

## 附录 A：能显示 vs 不能显示

可视化工具只能画**图形类**消息。79 个话题里能出图形的：

| 话题 | 类型 | 画出来是什么 |
|---|---|---|
| `/maplesslm/scene_navi_map`、`_online` | SceneNaviMap | 车道线点云（需专用插件） |
| `/perception/fusionlane` | FusionLane | 车道线 |
| `/ehr/ldmap` | RoadStruct | 车道级地图线 |
| `/map/guidance_marker` | MarkerArray | 引导箭头/线 |
| `/planning/trajectory_marker` | MarkerArray | 规划轨迹 |
| `/sensor/radar_marker` | MarkerArray | 雷达目标点 |
| `/planning/trajectory` | Trajectory | 轨迹线 |
| `/sensor/camera/*/encode`（2 个） | CameraEncodedStruct | 相机图像 |

**其余 60 多个勾上也不会出现任何图形** —— 它们是数据帧（目标列表、诊断、状态机、CAN 报文），不是图形。这是"打开一堆话题却什么都看不到"的根本原因。

## 附录 B：自己查的三个命令

```bash
source /opt/senseauto_active/senseauto-config/launcher_resource/env/env.bash

# 1. 看消息类型（决定它是什么数据、能不能显示）
rsclbag info --detail <bag> | grep -A1 '/话题名'

# 2. 看真实内容
rscl_channel echo -b <bag> /localization/odomstate_info -n 1
rscl_channel echo -b <bag> /maplesslm/scene_navi_map -n 1

# 3. 频率 = 条数 ÷ 时长（秒）
rsclbag info <bag> | grep '/话题名'
```

一次性导出全部「话题 → 类型」表：

```bash
rsclbag info --detail <bag> 2>/dev/null | grep -v '/tmp/logs' | awk '
/^ - \// { ch=$2; cnt=$3; next }
/MessageType:/ { if (ch!="") { t=$0; sub(/.*CAPNP@/,"",t); sub(/_[0-9]+_[0-9]+.*/,"",t);
  printf "%-58s %7s  %s\n", ch, cnt, t; ch="" } }'
```

## 附录 C：命名规律

```
/<模块或来源>/<子域>/<内容>
```

| 首段 | 归属 |
|---|---|
| `/sensor/` | 原始传感器（相机、雷达、IMU、INS、GNSS） |
| `/perception/` | 感知（目标、车道线、语义、可行驶区域） |
| `/prediction/` | 轨迹预测 |
| `/localization/` | 融合定位 |
| `/ehr/` | 高精地图（LD / SD） |
| `/maplesslm/` | 地图融合（本模块） |
| `/map/`、`/amap/` | 地图服务与导航 |
| `/planning/`、`/l3_pilot_control/`、`/mrm`、`/msm/` | 规划与控制 |
| `/mcu/`、`/canbus/`、`/driver/`、`/transmsg_l3/` | 车控信号 |
| `/diagnostic/`、`/state/`、`/alarm/` | 诊断与状态 |
| `/network/` | V2X |

## 附录 D：五个常见误认

| 容易搞错 | 实际情况 |
|---|---|
| `/sensor/imu` 和 `/sensor/ins_imu` 当成同一个 | 来源不同：车体 IMU vs 组合导航内部 IMU，对比二者能判断 INS 是否正常 |
| `/perception/fusionlane` 当成地图 | 它是感知输出（地图的原料），`scene_navi_map` 才是融合后的地图 |
| `scene_navi_map` 里的 points 当成世界坐标 | 是**自车坐标系**（x 前、y 左），不要再减 odom 位姿 |
| `scene_navi_map` 和 `_online` 当成两个不同东西 | 同类型，靠 `mapType` 区分（8 = 融合，5 = 纯在线） |
| `/ehr/ldmap` 当成实时感知结果 | 是车端加载的 LD 先验地图，1 Hz 静止不变 |

---

## 相关文档

| 文档 | 内容 |
|---|---|
| [上手命令.md](上手命令.md) | 本机已验证可执行的命令 |
| [README.md](../../README.md) | 工作区总入口 |
| [A02-006与传感器方案说明.md](A02-006与传感器方案说明.md) | 车辆号、三个 config、方案归属 |
| [scene_navi_map几何对比_2026-10-29.md](对比-scene_navi_map-2026-10-29.md) | 地图几何的定量对比 |
