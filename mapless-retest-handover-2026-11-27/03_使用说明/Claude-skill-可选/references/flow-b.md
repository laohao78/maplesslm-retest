# 流 B：中心线点序复测

## 命令

```bash
bash 02_工具与脚本/retest/check_centerline.sh "<包>"                 # 默认 4 段分片
bash 02_工具与脚本/retest/check_centerline.sh "<包>" "<out.csv>"     # 指定输出
bash 02_工具与脚本/retest/check_centerline.sh "<包>" --whole         # 整包（核对用）
bash 02_工具与脚本/retest/check_centerline.sh "<包>" --shards 6      # 改段数（1–8）
```

默认 CSV：`<包目录>/maplesslm_run_logs/centerline_<包名>.csv`，旁边写 `.provenance.txt`。
A/B 时**给两个包分别指定不同 CSV**，不要互相覆盖。

## 耗时

| 模式 | 120 s 包 | 说明 |
|---|---|---|
| 4 段分片 | 92–135 s | 默认 |
| 整包 | 154–238 s | 约 1.3–2 倍包长；echo 每帧 sleep ~70 ms 是瓶颈 |

## 分片的两个已知问题（脚本已处理/需注意）

1. `rsclbag filter` 的 output 位不带 `.rsclbag`；退出码可能是 1 但产物有效，不能 `&&` 串。
2. filter 会丢包尾约 3 s；段间有 4 s 重叠并去重，**最后一段的尾部仍可能缺**。
   命中落在包尾 3 s 内时脚本告警——此时用 `--whole` 复核后再下结论。

## 判据

- 折返：相邻两段中心线方向夹角 >120°（`turn_*`）。
- `rev_m`：倒着走的那一段长度（后撤距离）。
- `retrace_m`：折返后继续画的线里，落在折返前 0.5 m 内几何上的长度（重走距离）。
- 两个数一起看：`rev_m` 大 + `retrace_m` 大 = 后半段副本接在中段；
  `rev_m` 小 + `retrace_m`=0 = 点抖了一下，几何没重复。
- **长段（`gap_*`，采样稀疏）和侧别（`left/right`，线绑定）不是点序问题**，单独列、不进结论。
- 旧 CSV 没有 `rev_m`/`retrace_m` 列时，只能报行数/帧数/车道数，不能判断幅度与几何重复。

## 读汇总

`check_centerline.sh` 结束会调 `summarize_centerline.py`：

- `[结论]`：折返行数/帧数/车道数、最大后撤/重走、重走 >0.5 m 的行数、「点抖」行数；
- `[非点序，不进结论]`：长段、侧别、整条反向的数量；
- 异常时段按间隔 >1 s 切段；车道清单给出每条车道的首末时间和最大段长。

## 复测实践

- 先扫原包取基线，再扫 fix 包；两边用同一脚本、同一判据、同一天跑，避免解析器版本差异。
- 结论只写能由 CSV 支撑的：行数变化、是否有 `retrace_m>0.5 m`、包尾是否复核过。
- 命名与版本：fix 包名带版本短号，报告文件名也带；CSV 的 provenance 记录扫描版本与生产版本。
