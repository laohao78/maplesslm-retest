# 三份离线报告脚本

| 文件 | 作用 |
|---|---|
| `binding_report.py` | ①-B 绑定结论报告（画图件 `binding_report_chart.py`，`--png` 自动调） |
| `centerline_report.py` | ②-B 中线偏差报告（画图件 `centerline_report_chart.py`） |
| `centerline_continuity.py` | ②-C 帧间连续性报告（画图件 `centerline_continuity_chart.py`） |
| `rscl_source.py` | 读包层：起 `rscl_channel`、切 JSON、各通道时间戳口径、LD 键值库、开跑体检 |
| `centerline_geom.py` | 几何口径：经纬度换算、自车系变换、窗口插值相减 |
| `measure_centerline_offsets.py` | ② 的单点抽样工具（查一小段时用，口径同上） |

依赖：python3.8、numpy、matplotlib；外部命令 `rscl_channel`（需 source 公司 env）。
不需要 ROS、不需要 source `/opt/ros`。

用法、口径、判据见 `../../03_使用说明/02-三份离线报告.md`。

```bash
python3 -I binding_report.py "<包.rsclbag>" --out /tmp/绑定.md --csv /tmp/绑定.csv --png /tmp/绑定.png
```
