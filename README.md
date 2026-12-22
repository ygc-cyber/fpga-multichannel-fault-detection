# 面向集成电路故障检测的 FPGA 多通道信号实时处理架构

This repository reproduces an FPGA architecture for detecting faults in simulated ADC responses. A channel-tagged elastic pipeline computes envelope residuals, aggregates four nodes into one test record, and preserves pending results under output backpressure.

## 复现结果

- [实验 1 · 软件故障检测基线](experiments/01-software-baseline.md)记录检测指标、定点核对和 MUX4 漏检分析。
- [实验 2 · RTL 功能、吞吐与背压验证](experiments/02-rtl-verification.md)记录 12 组仿真、周期对照和记录交付检查。
- [实验 3 · FPGA 逻辑资源综合](experiments/03-fpga-logic-synthesis.md)记录 10 组综合和通道数、位宽的资源对照。

使用 18 个健康工况校准包络和阈值，在 17 个健康工况、45 个故障工况上测试。每个测试工况包括四个节点，每节点 256 个样本。

| 项目 | 实测复现结果 |
|---|---|
| 包络 L1 检测 | 39/45 种故障检出，0/17 健康工况误报，AUROC 0.994771 |
| 16 位定点 | 62 条判定全部与浮点一致，最大记录得分误差 0.004106 mV |
| 无背压 RTL | 串行 253,953 周期，弹性流水线 63,491 周期 |
| 周期性背压 RTL | 开启保护交付 62 条，关闭保护交付 47 条 |
| 16 通道、16 位弹性版综合 | 401 LUT、592 FF、27 CARRY4 |

结果来自软件计算、RTL 仿真及 Xilinx 7 系列逻辑综合。时间结果使用 100 MHz 设计时钟换算。检测检出数和硬件记录交付数分别统计。

| 文件 | 内容 |
|---|---|
| [source/](source/) | Verilog 源码、算法、测试平台、综合与绘图脚本 |
| [data/raw/source_manifest.json](data/raw/source_manifest.json) | 固定提交的 ADC 数据下载地址和 SHA-256 |
| [reference/software/](reference/software/) | 重算得到的阈值、逐工况得分、ROC 与量化结果 |
| [reference/hardware_complete/](reference/hardware_complete/) | 12 组 RTL 结果、10 组资源结果与工具版本 |
| [reference/figures/](reference/figures/) | 7 幅图的 12 个面板及[对应数值](reference/figure_source_data/) |
| [scripts/](scripts/) | 独立软件复算和数值对照脚本 |

## 本地重跑

在仓库根目录运行。已验证的环境使用 Linux/WSL、Python 3.8、Icarus Verilog 12.0、Debian 原生 Yosys 0.52-2 和配套 Berkeley ABC。将 Icarus 的 `iverilog`、`vvp` 与 `yosys` 加入 PATH。综合映射可能随 Yosys/ABC 构建改变。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt

python source/download_adc.py
python source/prepare_data.py
python source/run_complete_detector.py all

python scripts/verify_hardware.py reference data/processed build/verification.json --fresh hardware_complete --stage all
```

如已持有随论文提供的离线数据包，可把其中 `data/processed/` 下的 `B02_original_selected_nodes.csv` 和 `data_split.csv` 放入本仓库的 `data/processed/`，再从 `prepare_data.py` 开始。脚本会用该数据重建波形、包络和测试得分。源波形和生成目录由本地运行提供。

可用同一份源波形独立复算软件结果：

```bash
python scripts/reproduce_software.py . build/software
```

重绘论文图需要 Graphviz 的 `dot` 和 Times New Roman 字体。WSL 下可用 `B02_FONT_DIR=/mnt/c/Windows/Fonts` 指向 Windows 字体目录。

```bash
python source/make_figures.py
```

## 数据与许可

使用 TIES Lab 的 [AMS-Anomaly_dataset](https://github.com/TIES-Lab/AMS-Anomaly_dataset) 中的 ADC 电路仿真数据。来源和精确版本记录在[数据说明](data/README.md)中。项目源码的公开范围及许可由权利人确认。
