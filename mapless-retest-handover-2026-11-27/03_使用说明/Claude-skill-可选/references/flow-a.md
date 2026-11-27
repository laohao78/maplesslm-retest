# 流 A：出 fix 包

## 命令

```bash
bash 02_工具与脚本/retest/make_fix_bag.sh "<原包.rsclbag>" [输出名] [回放秒数]
```

- 输出名**不带** `.rsclbag`（带了脚本会剥掉）；省略时默认
  `<原包去掉 .rsclbag>-fix-<版本短号>`。
- 回放秒数省略 / 0 = 放完整包；正式复测不要缩短。
- 车辆号可用 `VEHICLE_ID=A02-421` 指定；不给时脚本按包名提示与拦截。

## 脚本做了什么

1. 先起模块（热 8 s），再回放，t=0 就有输出；
2. `rsclbag record --use_header_time true`，按原包通道白名单录；
3. `rsclbag play` 回放原包，屏蔽旧 `/maplesslm/scene_navi_map*`、`/localization/odomstate_info`；
4. 从原包按同一时间窗取回两个相机 encode 通道（无 header，不能重录）；
5. `rsclbag filter` 合并成最终包，移回目标目录，写 `.provenance.txt`。

## 时间构成（单包，1 倍速）

| 阶段 | 耗时 |
|---|---|
| 模块启动 | ~20 s |
| 回放 + 录制 | **120 s（硬下限）** |
| 相机通道合并 | ~39 s |
| 逐通道对比 | ~17 s |
| 整理 / 拷贝 | ~30 s |
| 合计 | **~190 s** |

`PLAY_RATE>1` 会让输出掉帧（1.5×/2× 实测 odom 62–94 Hz、mapless 少 12–40%），只可用于冒烟。

## 判读对比结果

- `DroppedCount` 应为 0；`Duration` 应约等于原包；通道数与通道集合应与原包一致。
- 允许的差异：两个相机 encode 通道各少约 100 条（无 header，时间窗边界）、
  其余非输出通道在包边界各少 1 条左右。
- 不允许：`scene_navi_map` 条数明显偏少、odom 频率掉到 90 Hz 以下、通道缺失。
- 失败时先看日志：`<包目录>/maplesslm_run_logs/fix_play.log`、`fix_record.log`、
  `fix_filter_merge.log`、`fix_mainboard.log`。

## 常见拦截

| 现象 | 原因 / 处理 |
|---|---|
| `ERROR: 这个包是 S31A 平台` | 本机无 S31A 车参；用 `VEHICLE_ID=epai8-001` 并确认只是近似 |
| `包号暗示这台车是 A02-xxx` | 车参选错会让自车整体偏 90°；按提示设 `VEHICLE_ID` |
| 输出名出现 `.rsclbag.rsclbag` / `ERROR: 没有产出 fix 包` | 旧脚本的坑；当前脚本已剥后缀，重跑即可 |
| 磁盘写满 / 模块掉频 | 确认 `/tmp` 与目标盘空间；暂存默认走 `/tmp` |

## 批量

- 逐包串行约 3 min；流水线（出第 N+1 包时扫第 N 包）约 3.5 min/包。
- 批量前先跟用户确认清单；每包日志单独命名，别互相覆盖。
- 批量时可 `SKIP_COMPARE=1` 省 25 s，最后单独跑对比；`SKIP_CAMERA_MERGE=1` 会少两个相机通道，
  除非用户明确接受，否则不要开。
