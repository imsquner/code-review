"""仅校验内存字节，不能按外部路径主动打开源文件。"""
from hashlib import sha256
import pandas as pd


def identify(name, split, segment, parts):
    tagged = []
    for number, part in enumerate(parts, 1):
        if (part.empty or not part.columns.is_unique or not part.index.is_unique
                or not pd.api.types.is_integer_dtype(part.index) or part.index.hasnans
                or part.index.min() < 0 or not part.index.is_monotonic_increasing
                or {"source_file", "source_row", "raw_time"} & set(part)):
            raise ValueError("非法来源行或字段")
        tagged.append(part.assign(source_file=f"{name}/{split}/{segment}/raw/{number}",
                                  source_row=part.index, raw_time=part["time"]))
    return tagged


def payloads(tagged, processed):
    frames = {part.source_file.iloc[0]: part for part in tagged}
    if processed is not None:
        frames["processed"] = processed
    return {key: frame.to_csv(index=False, lineterminator="\n").encode("utf-8")
            for key, frame in frames.items()}


def synthetic(name, split, segment, parts):
    tagged = identify(name, split, segment, parts)
    processed = None
    if name != "FC3":
        processed = pd.concat(tagged, ignore_index=True).rename(
            columns={"time": "time_h", "stack_voltage": "voltage_v"})
    expected = {key: sha256(content).hexdigest() for key, content in payloads(tagged, processed).items()}
    return dict(expected=expected, processed=processed)


def verify(payloads, expected):
    if not expected or set(payloads) != set(expected):
        raise ValueError("输入清单不匹配")
    for name, content in payloads.items():
        if not content or sha256(content).hexdigest() != expected[name]:
            raise ValueError(f"{name} SHA-256 不匹配")
    return len(expected)
