# Foxglove 布局（RSCLbag 默认版，2026-11-24）

`RSCLbag默认版_1124.json` 是一份 **Foxglove Studio 布局文件**（Layout）：
打开一个 RSCLbag 后导入它，就得到一套固定的面板组合，用来快速判断「输入对不对、状态跳没跳」。

## 面板组成

| 面板 | 看什么 |
|---|---|
| **3D** | 道路/车道线、感知车道线、目标、预测、规划轨迹、自车模型、雷达标记 |
| **Raw Messages** | 原始消息（查字段、贴证据） |
| **Image** | 30 / 120 相机（`encode_video`、`encode_compressed_image`） |
| **State Transitions** ★ | 六个状态量的离散跳变，最常用 |
| **Plot** | INS 经纬度曲线 |
| **Plot** | CAN 车速、纵向加速度 |

### State Transitions 里的六个量

```
/maplesslm/scene_navi_map.roadStructure.mapHeader.mapType
/maplesslm/scene_navi_map.vehicleState.curLaneId
/sensor/ins.statusInfo
/sensor/ins_location.statusInfo
/localization/odomstate_info.debugInfo
/amap/nav_realtime/info.naviType
```

用途：**输入前置判断**——一眼确认版本对应的 naviType 是否偶发 0、mapType 是否 8→3、
INS/odom 状态是否异常、curLaneId 是否在跳。复测出结论前先看这一排，
避免把「输入坏了」写成「mapless 坏了」。

## 怎么导入

1. 按平时的方式在 Foxglove 里打开 RSCLbag 数据源；
2. 菜单 **Layout → Import from file…**，选 `RSCLbag默认版_1124.json`；
3. 3D 面板按需改 `fixed frame`（默认看 `base_link`，看全局可切 world 系）。

## 注意

- 布局只改视图，不改数据；话题名与包版本相关，缺话题时对应面板为空；
- 相机面板需要包里有 `/sensor/camera/center_camera_fov30|120/encode_video`；
- 这是 2026-11-24 的默认版；后续如果话题改名，导入后手动改面板里的 path；
- 与命令行报告的关系：**Foxglove 用来看「这一帧为什么」，报告用来回答「整包怎么样」**，两者不替代。
