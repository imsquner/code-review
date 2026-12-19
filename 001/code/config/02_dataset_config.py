


def validate(datasets):
    if set(datasets) != {"DSA", "DSB", "DSC"}:
        raise ValueError("MSG_019")
    for name, count in (("DSA", PARAM_007), ("DSB", 1), ("DSC", PARAM_031)):
        spec = datasets[name]
        if (spec["raw_files"], spec["processed_files"]) != (count, int(name != "DSC")):
            raise ValueError(f"{name} MSG_020")
        if len(set(spec["channels"])) != PARAM_013 or "auxiliary" not in spec["channels"]:
            raise ValueError(f"{name} MSG_021")
        if spec["time_unit"] != ("s" if name == "DSC" else "h"):
            raise ValueError(f"{name} MSG_022")
