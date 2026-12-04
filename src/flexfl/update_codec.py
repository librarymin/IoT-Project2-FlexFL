import zlib

# Raw messages use pickle's binary protocol prefix (0x80).
MAGIC = b"FZ1"

def encode(raw, level):
    if not level:
        return raw
    candidate = MAGIC + zlib.compress(raw, level)
    return candidate if len(candidate) < len(raw) else raw

def decode(data):
    return zlib.decompress(data[len(MAGIC):]) if data.startswith(MAGIC) else data
