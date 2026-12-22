# 实验 2 · RTL 功能、吞吐与背压验证

用[实验 1 的定点波形](01-software-baseline.md)逐拍驱动 Verilog 检测器，核对每条输出的站点编号、整数得分和故障标志。本轮在 Windows 的 WSL 中使用 Icarus Verilog 12.0，测试平台时钟为 100 MHz。62 个工况各有 4 个节点，每节点 256 个采样点，共 63,488 个输入样本。16 位包络 L1 的整数累加阈值为 94,568。

## 运行方式

在仓库根目录运行。按[环境说明](../README.md#本地重跑)配置 Python 依赖，并让 `iverilog` 和 `vvp` 可从 `PATH` 找到。下面使用实验 1 示例命令生成的 `build/experiment-01`。

```bash
mkdir -p data/processed
cp build/experiment-01/waveforms.npz data/processed/waveforms.npz
cp build/experiment-01/software_summary.json results_data.json
python source/run_complete_detector.py sim
python scripts/verify_hardware.py reference build/experiment-01 \
  build/verification-rtl.json --fresh hardware_complete --stage rtl
```

`sim` 调用 Icarus Verilog 编译 RTL 和测试平台，再逐拍重放输入。`hardware_complete/rtl_metrics.csv` 记录各组周期和交付数量。逐条输出包括站点编号、得分、采样接收周期、结果交付周期和故障标志。核对脚本独立从定点波形重算站点得分，并与本轮输出和仓库参考记录比对。

## 本次结果

串行和弹性版本使用相同的输入与判定规则。首先对 4、8、16、32 通道的两种架构做无背压对照，再在 16 通道下测试周期性背压、交错顺序和弹性保持开关，共 12 组。周期性背压使接收端每 97 拍暂停 23 拍。乱序测试打乱同一采样轮内的通道顺序，各通道内部的采样顺序保持不变。

| 16 通道配置 | 完整交付耗时（周期） | 交付记录 | 丢失记录 |
|---|---:|---:|---:|
| 串行，无背压 | 253,953 | 62 | 0 |
| 弹性，无背压 | 63,491 | 62 | 0 |
| 弹性，周期性背压，开启保持 | 63,581 | 62 | 0 |
| 弹性，周期性背压，开启保持并打乱通道顺序 | 63,523 | 62 | 0 |
| 弹性，周期性背压，关闭保持 | — | 47 | 15 |

无背压时，两版接收相邻新样本的间隔分别是 4 拍和 1 拍。同批样本的完整处理周期减少约 75%。在相同的周期性背压下，开启保持时输入等待了 90 拍，仍交付全部 62 条记录。结果只在 `valid` 与 `ready` 同时为 1 的时钟沿被接收，因此正在等待接收的记录需要保持到交接完成。

保留输出保护的 11 组都完整交付，站点编号、整数得分和故障标志全部通过独立参考模型核对，其中每组有 39 条告警输出。关闭保护的一组保留实际交付的 47 条用于消融比较。本轮 14 份 RTL 表在比较容差内均与归档一致，覆盖汇总表、12 组逐条输出和一份背压握手时序。参见[参考指标](../reference/hardware_complete/rtl_metrics.csv)和[握手时序](../reference/hardware_complete/elastic_c16_stall1_e1_p0_trace.csv)。
