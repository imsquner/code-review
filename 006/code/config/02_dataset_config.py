"""字段保留原生含义。IEEE 字段仅对应 processed 视图。"""


def validate(datasets):
    if set(datasets) != {"FC1", "FC2", "FC3"}:
        raise ValueError("数据集数量或身份不符")
    for name, count in (("FC1", 3), ("FC2", 1), ("FC3", 20)):
        spec = datasets[name]
        if (spec["raw_files"], spec["processed_files"]) != (count, int(name != "FC3")):
            raise ValueError(f"{name} 源文件数量不符")
        channels = (["current", "total_anode_stack_flow", "pressure_cathode_outlet", "temp_anode_endplate"]
                    if name == "FC3" else
                    ["current", "hydrogen_outlet_flow", "air_outlet_pressure", "coolant_inlet_temp"])
        if spec["channels"] != channels or spec["voltage_kind"] != ("cell" if name == "FC3" else "stack"):
            raise ValueError(f"{name} 工况映射不完整")
        if spec["time_unit"] != ("s" if name == "FC3" else "h"):
            raise ValueError(f"{name} 时间单位不符")
