
from hashlib import sha256
from pathlib import Path


def save(root, name, payload):
    if Path(name).name != name or name in {"", ".", ".."} or not payload:
        raise ValueError("MSG_030_MSG_237_MSG_238_MSG_239_MSG_022_MSG_099_MSG_240_MSG_004_MSG_005_")
    path = Path(root) / name
    with path.open("xb") as stream:
        stream.write(payload)
    return sha256(payload).hexdigest()
