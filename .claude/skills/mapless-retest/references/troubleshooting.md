# 已知坑

| 现象 | 原因 | 处理 |
|---|---|---|
| `ERROR: 没有产出 fix 包`，暂存目录里有正确的包 | 输出参数带了 `.rsclbag`，脚本收尾按名字找不到 | 当前脚本已自动剥后缀；旧版本可手动从 `/tmp/maplesslm_stage/<名>.XXXX/` 取回，并补跑 `compare_bag_channels.py` |
| 包尾点序少几秒 | `rsclbag filter` 丢尾约 3 s，分片最后一段无保护 | 用 `--whole` 复核；报报告时注明 |
| fix 包 odom 频率只有 62–94 Hz | `PLAY_RATE>1` | 正式复测改回 1 倍速，重跑 |
| 自车整体偏 90°、`curLaneId` 大量为 0 | 车参选错（A02-006 是单位阵） | 按包名设 `VEHICLE_ID=A02-xxx`；脚本会拦截明显不匹配 |
| 模块刷 `fd_ == nullptr` | `/tmp/logs` 权限被 sudo 改成 root | `sudo chmod 777 /tmp/logs`，不影响结果 |
| python 一 `import numpy` 就报 `libgfortran.so.3: cannot open shared object file` | 新装 maplesslm 的 `senseauto-3rdparty/3rdparty/lib/liblapack.so.3` 在 `LD_LIBRARY_PATH` 里排在系统库前，它依赖本机不存在的 gfortran 3 | source env 后 `export LD_LIBRARY_PATH=/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH`；`rscl_channel` 本身不受影响，所以现象是「echo 能出消息、python 崩」 |
| `rsclbag` 命令卡住 | 用 `grep -q` 提前关管道，reader 写满阻塞 | 用 `grep -c` 读完输出（脚本已按此写） |
| filter 退出码 1 | 工具已知行为，产物可能有效 | 检查产物再判断，不要用 `&&` 串 |
| 分片扫描结果比整包少 | 段边界未完全重叠 / 尾截断 | 加大 `OVERLAP_S` 或整包复核 |
| 版本检查说「未装最新」 | 装完没切 active，或安装包在别的目录 | `mapless_version.sh` 看路径，必要时 `MAPLESS_DL_DIR=...`；安装见 install.md |
| 新模块装完 A02-006 车参失效 | 新模块自带 `vehicle_list.yaml` 覆盖映射 | 重跑 `add_a02006_scheme.sh` |
| 报告数字与旧文档对不上 | 旧数字可能是「折返 ∩ 长段」口径 | 以新脚本全部折返为准，必要时注明口径 |
