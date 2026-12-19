
from hashlib import sha256
from pathlib import Path


def save(root, name, payload):
    if Path(name).name != name or name in {"", ".", ".."} or not payload:
        raise ValueError("MSG_058")
    path = Path(root) / name
    with path.open("xb") as stream:
        stream.write(payload)
    return sha256(payload).hexdigest()
