# ADC 数据来源

本实验使用 TIES Lab 发布的 [AMS-Anomaly_dataset](https://github.com/TIES-Lab/AMS-Anomaly_dataset)，固定在提交 [c417543f5d29f932105b9f35fb8b1ce04891e693](https://github.com/TIES-Lab/AMS-Anomaly_dataset/tree/c417543f5d29f932105b9f35fb8b1ce04891e693)。上游仓库的 README 将数据集标为 MIT License。上游的数据许可和本项目的源码许可各自适用。

从仓库根目录运行 `python source/download_adc.py` 会按 [source_manifest.json](raw/source_manifest.json) 下载所选 CSV 并逐个校验 SHA-256。随后运行 `python source/prepare_data.py` 完成插值、四节点提取、温度划分、校准与量化。

如使用随论文提供的紧凑数据包，将其中 `data/processed/B02_original_selected_nodes.csv` 和 `data/processed/data_split.csv` 放到本仓库的 `data/processed/` 即可离线执行相同的准备步骤。紧凑表保留了论文使用的节点及仿真时间点。
