"""只创建新文件，已有产物禁止覆盖。"""
from hashlib import sha256
from pathlib import Path


def save(root, name, payload):
    if Path(name).name != name or name in {"", ".", ".."} or not payload:
        raise ValueError("输出名称或内容无效")
    path = Path(root) / name
    with path.open("xb") as stream:
        stream.write(payload)
    return sha256(payload).hexdigest()
