#!/usr/bin/env python3
"""Convert an Android sparse image to a raw image.

usage: python sparse_unpack.py in.img out.img
"""
import struct
import sys

SPARSE_MAGIC = 0xED26FF3A
CHUNK_RAW = 0xCAC1
CHUNK_FILL = 0xCAC2
CHUNK_DONT_CARE = 0xCAC3
CHUNK_CRC32 = 0xCAC4


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 1
    src, dst = argv[1], argv[2]
    with open(src, "rb") as f:
        hdr = f.read(28)
        magic, major, minor, fhdr, chdr, blk, total_blks, total_chunks, csum = \
            struct.unpack("<IHHHHIIII", hdr)
        if magic != SPARSE_MAGIC:
            raise SystemExit("not sparse: 0x%08X" % magic)
        print("sparse: blk=%d total_blks=%d total_chunks=%d" % (blk, total_blks, total_chunks))
        with open(dst, "wb") as o:
            o.truncate(total_blks * blk)
            written = 0
            for i in range(total_chunks):
                ch = f.read(chdr)
                ctype, _res, csz, tsz = struct.unpack("<HHII", ch)
                body = tsz - chdr
                if ctype == CHUNK_RAW:
                    o.write(f.read(body))
                elif ctype == CHUNK_FILL:
                    val = f.read(4)
                    o.write(val * (csz * blk // 4))
                elif ctype == CHUNK_DONT_CARE:
                    o.seek(csz * blk, 1)
                elif ctype == CHUNK_CRC32:
                    f.read(body)
                else:
                    raise SystemExit("unknown chunk type 0x%04X" % ctype)
                written += csz * blk
                if (i + 1) % 200 == 0:
                    print("  chunk %d/%d  %.1f MB" % (i + 1, total_chunks, written / 1048576))
    print("done -> %s (%d bytes)" % (dst, total_blks * blk))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
