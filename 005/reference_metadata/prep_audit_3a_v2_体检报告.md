# test33 阶段 3A 真实 `raw` 数据体检与边界核准报告

> 生成时间 (UTC)：`2026-12-20T12:37:58.113673+00:00`
> `002` 冻结指纹：`1d2f29be0be311c7ede58f69f077058425ae877c86aaf887dc3ae25790871ec9`
> `prep` 代码指纹：`9a8398473284f96f50e22c22ac4d365d095c1489af3680f5ea0bbc41dd16bd61`
> **可否直接签字进入 3B (`ready_for_3b_signoff`)**：`False`
> **读数口径诚实声明**：整文件 SHA-256 为单句柄不透明二进制身份核验（绝不解码或解析锁定区内容）；扫描器逐字节止于 `time_col_idx` 结束符（当 `time_col_idx=0` 时 `scanner_locked_sensor_bytes_read=0`），所有文件 `locked_zone_sensor_columns_parsed=0`；FC3 第 17–20 段仅读取 3 行表头。

## 0. 检出的待裁决 / 阻断项

- ⚠️ FC1_raw_part1 开发前缀含重复时间戳: 6 处
- ⚠️ FC1_raw_part2 开发前缀含重复时间戳: 7 处
- ⚠️ FC2_raw_part1 开发前缀含非有限值: {'': 65535}
- ⚠️ FC2_raw_part1 开发前缀含重复时间戳: 13 处
- ⚠️ FC2_raw_part2 开发前缀含重复时间戳: 3 处
- ⚠️ FC1 分片接缝异常: {'left': 'FC1_raw_part1', 'right': 'FC1_raw_part2', 'left_last_h': 497.1529761, 'right_first_h': 497.1529761, 'seam_gap_h': 0.0}
- ⚠️ FC2 分片接缝异常: {'left': 'FC2_raw_part1', 'right': 'FC2_raw_part2', 'left_last_h': 505.1408675, 'right_first_h': 505.1408675, 'seam_gap_h': 0.0}

## 1. 文件盘点与哈希核验

- 候选源文件总数：`27`，全部存在：`True`，历史锁条目全覆盖：`True`，SHA-256 全部一致：`True`。
- FC3 目录 `D:\桌面\voltage_prediction\data\external\dynamic_durability\dataset`：当前目录实有 20 份 CSV；历史来源锁 source_identity.json 登记 20 份；额外文件=[]。旧文档中“21 份”的产生原因（笔误、目录版本或计数范围变化）无法仅凭本次盘点定案，需留痕备注。

## 2. `raw` vs `processed` 开发前缀同源差异体检（FC1 / FC2）

| 数据集 | 总字节比 (proc/raw) | 开发字节比 | raw 行 | proc 行 | 行差 | 时间一致 | 分类 | 未映射列(raw / proc) |
|---|---:|---:|---:|---:|---:|---|---|---|
| FC1 | 2.1389419084811525 | 2.1382031840713536 | 116539 | 116539 | 0 | True | `FILTERED_OR_SMOOTHED_DERIVATIVE` | ['U1 (V)', 'U2 (V)', 'U3 (V)', 'U4 (V)', 'U5 (V)', 'J (A/cm²)', 'TinH2 (°C)', 'ToutH2 (°C)', 'TinAIR (°C)', 'ToutAIR (°C)', 'ToutWAT (°C)', 'PinAIR (mbara)', 'PoutH2 (mbara)', 'PinH2 (mbara)', 'DinH2 (l/mn)', 'DinAIR (l/mn)', 'DoutAIR (l/mn)', 'DWAT (l/mn)', 'HrAIRFC (%)'] / ['J (A/cm²)', 'iTnH2 (°C)', 'hydrogen_outlet_temp', 'air_inlet_temp', 'air_outlet_temp', 'coolant_outlet_temp', 'air_inlet_pressure', 'hydrogen_outlet_pressure', 'hydrogen_inlet_pressure', 'hydrogen_inlet_flow', 'air_inlet_flow', 'air_outlet_flow', 'coolant_flow', 'air_inlet_humidity', 'hydrogen_inlet_temp'] |
| FC2 | 2.027593752575855 | 2.0260929580495532 | 103098 | 103098 | 0 | True | `FILTERED_OR_SMOOTHED_DERIVATIVE` | ['U1 (V)', 'U2 (V)', 'U3 (V)', 'U4 (V)', 'U5 (V)', 'J (A/cm²)', 'TinH2 (°C)', 'ToutH2 (°C)', 'TinAIR (°C)', 'ToutAIR (°C)', 'ToutWAT (°C)', 'PinAIR (mbara)', 'PoutH2 (mbara)', 'PinH2 (mbara)', 'DinH2 (l/mn)', 'DinAIR (l/mn)', 'DoutAIR (l/mn)', 'DWAT (l/mn)', 'HrAIRFC (%)', ''] / ['J (A/cm²)', 'hydrogen_inlet_temp', 'hydrogen_outlet_temp', 'air_inlet_temp', 'air_outlet_temp', 'coolant_outlet_temp', 'air_inlet_pressure', 'hydrogen_outlet_pressure', 'hydrogen_inlet_pressure', 'hydrogen_inlet_flow', 'air_inlet_flow', 'air_outlet_flow', 'coolant_flow', 'air_inlet_humidity'] |

## 3. 建议冻结的安全边界提案（待老板签字后方可进入 3B）

| source_id | 数据集 | 角色 | 段号 | dev 行数 | train 末行 | val 起始行 | stop_byte | 排除字节 | 首个被排除时刻(h) | 扫描锁定传感器字节 | 锁定传感器解析列 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| FC1_raw_part1 | FC1 | raw | 1 | 65535 | 65535 | None | 11706851 | 0 | None | 0 | 0 |
| FC1_raw_part2 | FC1 | raw | 1 | 51004 | 37890 | 37890 | 9113819 | 2595557 | 925.0033233 | 0 | 0 |
| FC1_raw_part3 | FC1 | raw | 1 | 0 | 0 | None | 283 | 2278394 | 1046.9 | 0 | 0 |
| FC1_processed | FC1 | processed | 1 | 116539 | 103425 | 103425 | 44519428 | 10440479 | 925.0033233 | 0 | 0 |
| FC2_raw_part1 | FC2 | raw | 1 | 65535 | 65535 | None | 11778180 | 0 | None | 0 | 0 |
| FC2_raw_part2 | FC2 | raw | 1 | 37563 | 26119 | 26119 | 6708417 | 4333496 | 818.00838 | 0 | 0 |
| FC2_processed | FC2 | processed | 1 | 103098 | 91654 | 91654 | 37455564 | 8814314 | 818.00838 | 0 | 0 |
| FC3_seg01_50_h | FC3 | raw | 1 | 179360 | None | None | 28943714 | 0 | None | 0 | 0 |
| FC3_seg02_100_h | FC3 | raw | 2 | 179360 | None | None | 28968227 | 0 | None | 0 | 0 |
| FC3_seg03_150_h | FC3 | raw | 3 | 179360 | None | None | 28945496 | 0 | None | 0 | 0 |
| FC3_seg04_200_h | FC3 | raw | 4 | 179360 | None | None | 28831065 | 0 | None | 0 | 0 |
| FC3_seg05_250_h | FC3 | raw | 5 | 179360 | None | None | 28824079 | 0 | None | 0 | 0 |
| FC3_seg06_300_h | FC3 | raw | 6 | 179360 | None | None | 29002576 | 0 | None | 0 | 0 |
| FC3_seg07_350_h | FC3 | raw | 7 | 179360 | None | None | 29021042 | 0 | None | 0 | 0 |
| FC3_seg08_400_h | FC3 | raw | 8 | 179360 | None | None | 28857223 | 0 | None | 0 | 0 |
| FC3_seg09_450_h | FC3 | raw | 9 | 179360 | None | None | 29050350 | 0 | None | 0 | 0 |
| FC3_seg10_500_h | FC3 | raw | 10 | 179360 | None | None | 29046756 | 0 | None | 0 | 0 |
| FC3_seg11_550_h | FC3 | raw | 11 | 179360 | None | None | 28838036 | 0 | None | 0 | 0 |
| FC3_seg12_600_h | FC3 | raw | 12 | 179360 | None | None | 29035775 | 0 | None | 0 | 0 |
| FC3_seg13_650_h | FC3 | raw | 13 | 179360 | None | None | 29026374 | 0 | None | 0 | 0 |
| FC3_seg14_700_h | FC3 | raw | 14 | 179360 | None | None | 29041636 | 0 | None | 0 | 0 |
| FC3_seg15_750_h | FC3 | raw | 15 | 179360 | None | None | 29055317 | 0 | None | 0 | 0 |
| FC3_seg16_800_h | FC3 | raw | 16 | 179360 | None | None | 29033143 | 0 | None | 0 | 0 |
| FC3_seg17_850_h | FC3 | raw | 17 | 0 | None | None | 708 | 29060509 | None | 0 | 0 |
| FC3_seg18_900_h | FC3 | raw | 18 | 0 | None | None | 708 | 29060398 | None | 0 | 0 |
| FC3_seg19_950_h | FC3 | raw | 19 | 0 | None | None | 708 | 29057937 | None | 0 | 0 |
| FC3_seg20_1000_h | FC3 | raw | 20 | 0 | None | None | 708 | 35970918 | None | 0 | 0 |

## 4. 开发前缀采样质量与断档体检（三组 `raw`）

| source_id | dev 行 | 相邻重复 dt=0 | 全局重复 | 倒序 dt<0 | min/med/max 步长(s) | 非有限列 |
|---|---:|---:|---:|---:|---|---|
| FC1_raw_part1 | 65535 | 6 | 6 | 0 | 0.5340023999999999 / 30.202920000033373 / 32.31298800000246 | {} |
| FC1_raw_part2 | 51004 | 7 | 7 | 0 | 30.084120000128678 / 30.20292000023801 / 30.32604000009087 | {} |
| FC1_raw_part3 | 0 | - | - | - | - | empty_dev_prefix |
| FC2_raw_part1 | 65535 | 13 | 13 | 0 | 0.17697599998598434 / 30.202919999931055 / 36.001980000003186 | {'': 65535} |
| FC2_raw_part2 | 37563 | 3 | 3 | 0 | 0.5572799996571121 / 30.20292000023801 / 30.465719999983776 | {} |
| FC3_seg01_50_h | 179360 | 0 | 0 | 0 | 0.9989999999989507 / 1.0000000000001563 / 1.001000000001362 | {} |
| FC3_seg02_100_h | 179360 | 0 | 0 | 0 | 0.9989999999999499 / 1.0000000000001563 / 1.000999999999963 | {} |
| FC3_seg03_150_h | 179360 | 0 | 0 | 0 | 0.9989999999845622 / 1.0000000000001563 / 1.0010000000093555 | {} |
| FC3_seg04_200_h | 179360 | 0 | 0 | 0 | 0.999999999990564 / 1.0000000000001563 / 1.0000000000161435 | {} |
| FC3_seg05_250_h | 179360 | 0 | 0 | 0 | 0.999999999990564 / 1.0000000000001563 / 1.0000000000161435 | {} |
| FC3_seg06_300_h | 179360 | 0 | 0 | 0 | 0.9989999999997501 / 1.0000000000001563 / 1.0010000000001629 | {} |
| FC3_seg07_350_h | 179360 | 0 | 0 | 0 | 0.999999999990564 / 1.0000000000001563 / 1.0000000000161435 | {} |
| FC3_seg08_400_h | 179360 | 0 | 0 | 0 | 0.999999999990564 / 1.0000000000001563 / 1.0000000000161435 | {} |
| FC3_seg09_450_h | 179360 | 0 | 0 | 0 | 0.9700000000023579 / 1.0000000000001563 / 1.0299999999979548 | {} |
| FC3_seg10_500_h | 179360 | 0 | 0 | 0 | 0.999999999990564 / 1.0000000000001563 / 1.0000000000161435 | {} |
| FC3_seg11_550_h | 179360 | 0 | 0 | 0 | 0.9910000000132868 / 1.0000000000001563 / 1.0089999999934207 | {} |
| FC3_seg12_600_h | 179360 | 0 | 0 | 0 | 0.998999999997352 / 1.0000000000001563 / 1.0010000000029606 | {} |
| FC3_seg13_650_h | 179360 | 0 | 0 | 0 | 0.999999999990564 / 1.0000000000001563 / 1.0000000000161435 | {} |
| FC3_seg14_700_h | 179360 | 0 | 0 | 0 | 0.9780000000120026 / 1.0000000000001563 / 1.021999999994705 | {} |
| FC3_seg15_750_h | 179360 | 0 | 0 | 0 | 0.999999999990564 / 1.0000000000001563 / 1.0000000000161435 | {} |
| FC3_seg16_800_h | 179360 | 0 | 0 | 0 | 0.999999999990564 / 1.0000000000001563 / 1.0000000000161435 | {} |

## 5. 原生单位与传感器代理边界

| 规范名 | FC1/FC2 原生 | FC3 原生 | 说明 |
|---|---|---|---|
| `voltage_v` | 电堆总电压 Utot (V, stack) | 单电池电压 voltage (V, cell) | 物理层级不同（电堆 vs 单电池），严禁直接混算绝对电压/mV |
| `current_a` | current / I (A) | current (A) | 同为电流 (A)，但工况谱不同（稳态 / 准动态 / FC-DLC 强动态） |
| `h2_flow` | hydrogen_outlet_flow / DoutH2 (l/mn，表头标注出口流量) | total_anode_stack_flow (NLPM，阳极总流量；单凭列名不认定具体测点位置) | 代理近似，口径及标准状态定义未统一换算，严禁静默合并 |
| `air_pressure` | air_outlet_pressure / PoutAIR (mbara，绝压) | pressure_cathode_outlet (kPag，表压) | 1 kPa = 10 mbar 且表压与绝压参考零点不同，无依据不加大气压换算 |
| `temperature` | coolant_inlet_temp / TinWAT (°C，冷却液入口) | temp_anode_endplate (°C，阳极端板代表温度) | 代理近似，FC3 无冷却液温度列，严禁冒称同一测点 |

## 6. 下一步

- 请老板审阅上述 `raw` vs `processed` 差异、采样断档、待裁决项与边界表；**签字生成 `approval_3b.json` 后，才允许执行阶段 3B 构建安全开发副本**。
