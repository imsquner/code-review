
from hashlib import sha256


def verify(payloads, expected):
    if not expected or set(payloads) != set(expected):
        raise ValueError("MSG_023")
    for name, content in payloads.items():
        if not content or sha256(content).hexdigest() != expected[name]:
            raise ValueError(f"{name} SHA-256 MSG_024")
    return len(expected)
