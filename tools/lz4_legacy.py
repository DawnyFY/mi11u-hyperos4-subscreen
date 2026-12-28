"""LZ4 legacy frame decoder (magic 0x184C2102), pure python."""
MAGIC = b'\x02\x21\x4c\x18'

def _block(src: bytes, start: int, size: int, out: bytearray) -> None:
    i, end = start, start + size
    while i < end:
        token = src[i]; i += 1
        lit = token >> 4
        if lit == 15:
            while i < end and src[i] == 255:
                lit += 255; i += 1
            if i < end:
                lit += src[i]; i += 1
        if lit:
            out += src[i:i+lit]; i += lit
        if i >= end:
            break
        if i + 2 > end:
            break
        off = src[i] | (src[i+1] << 8); i += 2
        mlen = token & 0x0F
        if mlen == 15:
            while i < end and src[i] == 255:
                mlen += 255; i += 1
            if i < end:
                mlen += src[i]; i += 1
        mlen += 4
        if off == 0 or off > len(out):
            raise ValueError('bad offset %d at %d' % (off, i))
        s = len(out) - off
        for k in range(mlen):
            out.append(out[s + k])

def decompress(data: bytes) -> bytes:
    if data[:4] != MAGIC:
        out = bytearray(); _block(data, 0, len(data), out); return bytes(out)
    i = 4
    out = bytearray()
    n = len(data)
    while i + 4 <= n:
        size = int.from_bytes(data[i:i+4], 'little'); i += 4
        if size == 0 or i + size > n:
            break
        _block(data, i, size, out)
        i += size
    return bytes(out)
