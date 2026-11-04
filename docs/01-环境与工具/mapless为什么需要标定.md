# mapless 为什么还需要标定参数

「mapless」的意思是**不用高精地图先验**，不是**不用标定**。标定描述的是“传感器装在车上的
几何关系”，跟有没有地图是两回事。新版 mapless 从 DAG 到具体文件都在读标定。

## 1. 它怎么拿到标定

DAG 里（`/opt/senseauto_active/senseauto-maplesslm/dag/rscl_maplesslm_nop_sdmap.dag`）：

```
sensor_config_file: "$(config_source_folder)/vehicle/$(arg vehicle_id)"
sensor_scheme.scheme_name: "getscheme(vehicle_list.yaml, vehicle_id)"
```

也就是说 `VEHICLE_ID` 决定了：

- 用哪套传感器方案（`GAC_A02` 等）
- 读 `/opt/senseauto_active/senseauto-vehicle-config/vehicle/<ID>/` 下哪一套标定

那个目录里每个传感器都有两份：

```
center_camera_fov30/center_camera_fov30-intrinsic.json
center_camera_fov30/center_camera_fov30-to-car_center-extrinsic.json
gnss/gnss-to-car_center-extrinsic.json
imu/imu-to-car_center-extrinsic.json
```

## 2. 为什么必须有

包里的输入都是**各自传感器坐标系下的量测**，mapless 要输出的是**车体系（car_center）下的
车道线**，中间这一步全靠标定：

| 标定 | 用途 | 缺了 / 错了会怎样 |
|---|---|---|
| 相机内参 K、畸变 | 去畸变；把像素反投影到地面 | 反投影不成立，近处车道线畸变 |
| 相机外参（到 car_center） | 图像的“前方”和车体的“前方”对齐 | 相机装偏 1°，20 m 处横向就差约 0.35 m |
| GNSS 外参 | 天线位置/航向 → 后轴中心位置/车体航向 | **这次就是这里**，航向差 90° |
| IMU 外参、安装角 | 积分出姿态，装歪会把 pitch/roll/yaw 全带偏 | 俯仰恒定偏差，车道线整体上下漂 |
| time_lag | 相机/定位时间对齐 | 动态场景下车道线滞后 |
| 传感器方案 | 这辆车有哪些相机、哪个是 fov30/fov120、分辨率、频率 | 找错相机或拿错图像 |

具体数字：A02-006 的 `center_camera_fov30` 是 3840×2160、焦距 K≈7324 px，外参给出它到
车体中心的 R/t；`gnss-to-car_center` 只有 z=0.033 m 的平移、旋转是单位阵。而
epai8-001 / T68 / default 的 GNSS 外参带约 90° 的 Z 旋转 —— 天线坐标轴和车体轴系差 90°。

## 3. 标定错一次会怎样（2026-11-02 那次）

包是 S31A 平台，回放时套了默认的 A02-006 标定：

- 自车航向整体偏 90°（新版 yaw ≈ +90.5°，旧版 ≈ -179.3°，恒定差 ~90°）
- 所有车道线绕自车转 90°，`curLaneId` 恒为 0
- 车道线稀疏、自车位置偏
- `mapType` 从 8 (LDMAP) 掉到 5 (OLMAP)
- 表现就是“naviTopo 跑飞”

换成 `epai8-001`（GNSS→车体同样带 90° 旋转）后，yaw 与旧版差回到 0.1° 量级，
curLaneId 恢复。残留 pitch 差约 1.2°，因为 `epai8-001` 只是近似，本机没有真正的
S31A 车参。

## 4. 为什么包里带了输入还不够

bag 里只有“传感器测到了什么”，没有“这个传感器装在哪、朝哪、焦距多少”。同一段视频装在
A02 和 S31A 上，算出来的车道线位置不一样，这个差异只能靠车辆配置补。所以标定是跟车辆
绑定的离线参数，回放时必须用 `VEHICLE_ID` 告诉模块用哪一套 —— 它不是包里能带的信息。

## 5. 一句话

mapless 免的是地图先验，不免“自车在哪、朝哪、相机怎么装”。这次故障的本质就是最后一项
选错了。
