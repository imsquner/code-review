# `004/sample_dev_copies` 真实开发集审阅切片说明

> 全部 10 份 CSV 均直接切自已通过 Stage 3B 物理隔离校验的 `safe_dev_copies/data/`（仅含 `train` / `validation`，**锁定测试集字节数为 0**）。
> 完整开发副本共 22 份 / 598.62 MB，超出 GitHub 常规单仓审阅体积，故在此提供可直接运行 `--health-check` 与 `--run-a0-real` 的真实切片；完整 22 份元数据见 `../reference_metadata/`。

| 文件 | 数据集 | 划分 | 段号 | 切片行数 / 原副本行数 | 体积 | 切片规则 |
|---|---|---|---:|---:|---:|---|
| `FC1_train_seg01_FC1_raw_part1.csv` | FC1 | train | 1 | 5,000 / 65,535 | 1.04 MB | last 5000 contiguous data rows (rows 60535..65534) |
| `FC1_train_seg01_FC1_raw_part2.csv` | FC1 | train | 1 | 5,000 / 37,890 | 1.03 MB | first 5000 contiguous data rows |
| `FC1_validation_seg01_FC1_raw_part2.csv` | FC1 | validation | 1 | 8,500 / 13,114 | 1.81 MB | first 8500 contiguous data rows |
| `FC2_train_seg01_FC2_raw_part1.csv` | FC2 | train | 1 | 5,000 / 65,535 | 1.04 MB | last 5000 contiguous data rows (rows 60535..65534) |
| `FC2_train_seg01_FC2_raw_part2.csv` | FC2 | train | 1 | 20,000 / 26,119 | 4.14 MB | first 20000 contiguous data rows |
| `FC2_validation_seg01_FC2_raw_part2.csv` | FC2 | validation | 1 | 11,444 / 11,444 | 2.43 MB | full (11444 data rows) |
| `FC3_train_seg03_FC3_seg03_150_h.csv` | FC3 | train | 3 | 11,959 / 179,360 | 2.29 MB | every 15th row + last row (11959/179360 rows) |
| `FC3_train_seg04_FC3_seg04_200_h.csv` | FC3 | train | 4 | 11,960 / 179,360 | 2.28 MB | every 15th row + last row, forced rows [26689] (11960/179360 rows) |
| `FC3_validation_seg15_FC3_seg15_750_h.csv` | FC3 | validation | 15 | 11,959 / 179,360 | 2.37 MB | every 15th row + last row (11959/179360 rows) |
| `FC3_validation_seg16_FC3_seg16_800_h.csv` | FC3 | validation | 16 | 11,959 / 179,360 | 2.37 MB | every 15th row + last row (11959/179360 rows) |

说明：FC1/FC2 保留连续未抽稀真实行（含分片接缝与部分原文件重复时间戳）；FC3 按每 15 行等步长抽样并补保留末行，完整保留每段 `~49.82 h` 跨度与 `49` 个完整小时箱（非完整 1 Hz 原始密度）。
