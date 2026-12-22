# 实验 3 · FPGA 逻辑资源综合

把实验 2 验证过的检测器 RTL 映射到 Xilinx 7 系列 FPGA 逻辑单元，比较架构、通道数和位宽对资源用量的影响。本轮在 Windows 的 WSL 中使用 Debian 原生 Yosys 0.52 和配套 Berkeley ABC 1.01。统计范围为故障检测处理器核心。

## 运行方式

在仓库根目录运行，沿用[实验 2 的输入准备步骤](02-rtl-verification.md#运行方式)，并让 `yosys` 和配套 ABC 可用。下面的核对命令读取实验 1 生成的 `build/experiment-01`。

```bash
yosys -V
python source/run_complete_detector.py synth
python scripts/verify_hardware.py reference build/experiment-01 \
  build/verification-synth.json --fresh hardware_complete --stage synth
```

`synth` 对各配置设置通道数、位宽、架构和定点阈值，再用 `synth_xilinx -family xc7` 生成网表。脚本从网表按单元类型统计 LUT、触发器、进位链、DSP 和块存储器。汇总表为 `hardware_complete/synthesis_metrics.csv`，按类型拆分的计数在同目录的 `synthesis_metrics.json`。

## 本次结果

在 16 位下比较两种架构的 4、8、16、32 通道配置，再补做 16 通道弹性版的 8 位和 12 位配置，共 10 组。

| 架构 | 通道数 | 位宽 | LUT | 触发器（FF） | CARRY4 |
|---|---:|---:|---:|---:|---:|
| 弹性 | 4 | 16 | 222 | 204 | 27 |
| 串行 | 4 | 16 | 228 | 255 | 27 |
| 弹性 | 8 | 16 | 237 | 335 | 27 |
| 串行 | 8 | 16 | 243 | 386 | 27 |
| 弹性 | 16 | 16 | 401 | 592 | 27 |
| 串行 | 16 | 16 | 404 | 643 | 27 |
| 弹性 | 32 | 16 | 586 | 1,101 | 27 |
| 串行 | 32 | 16 | 608 | 1,152 | 27 |
| 弹性 | 16 | 8 | 272 | 408 | 16 |
| 弹性 | 16 | 12 | 341 | 500 | 20 |

10 组的 DSP 和块存储器用量均为 0。资源汇总与归档逐项一致，从本轮网表重新统计的详细单元计数也和归档一致。可对照[参考汇总](../reference/hardware_complete/synthesis_metrics.csv)、[逐类单元数](../reference/hardware_complete/synthesis_metrics.json)和[工具版本](../reference/hardware_complete/yosys_native_version.txt)。

同为 16 通道、16 位时，弹性版占用 401 个 LUT 和 592 个触发器。串行状态机保存采样值和包络上下界，弹性版在对应的流水寄存器中保存已算出的残差和标签。固定 16 位把弹性版扩到 32 通道，触发器增加至 1,101 个，进位链仍是 27 条。增加的是通道和站点状态，计算通路在通道之间共享。
