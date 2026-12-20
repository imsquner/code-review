


def validate(datasets):
    if set(datasets) != {"DSA", "DSB", "DSC"}:
        raise ValueError("MSG_035_MSG_036_MSG_109_MSG_035_MSG_091_MSG_022_MSG_149_MSG_150_MSG_012_MSG_157_")
    for name, count in (("DSA", PARAM_007), ("DSB", 1), ("DSC", PARAM_037)):
        spec = datasets[name]
        if (spec["raw_files"], spec["processed_files"]) != (count, int(name != "DSC")):
            raise ValueError(f"{name} MSG_038_MSG_158_MSG_159_MSG_035_MSG_091_MSG_012_MSG_157_")
        channels = (["auxiliary", "other_1", "other_2", "other_3"]
                    if name == "DSC" else
                    ["auxiliary", "sensor_1", "sensor_2", "sensor_3"])
        if spec["channels"] != channels or spec["primary_value_kind"] != ("type_b" if name == "DSC" else "type_a"):
            raise ValueError(f"{name} MSG_087_MSG_088_MSG_160_MSG_161_MSG_012_MSG_060_MSG_061_")
        if spec["time_unit"] != ("s" if name == "DSC" else "h"):
            raise ValueError(f"{name} MSG_025_MSG_008_MSG_153_MSG_162_MSG_012_MSG_157_")
