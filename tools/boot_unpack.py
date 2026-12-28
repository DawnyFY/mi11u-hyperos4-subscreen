#!/usr/bin/env python3
"""Unpack Android boot / vendor_boot images (header v0..v4).

usage: python boot_unpack.py <boot.img|vendor_boot.img> outdir
"""
import os
import struct
import sys

MAGIC = b"ANDROID!"
VMAGIC = b"VNDRBOOT"
PAGE = 4096


def align(v, a):
    return (v + a - 1) // a * a


def dump(name, blob, outdir):
    d = os.path.join(outdir, name)
    with open(d, "wb") as f:
        f.write(blob)
    print("  %-14s %12d bytes  magic=%s  -> %s" % (name, len(blob), blob[:4].hex(), d))
    return d


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 1
    path, outdir = argv[1], argv[2]
    os.makedirs(outdir, exist_ok=True)
    data = open(path, "rb").read()
    if data[:8] == MAGIC:
        hdr_ver, = struct.unpack_from("<I", data, 40)
        kernel_size, ramdisk_size = struct.unpack_from("<II", data, 8)
        header_size, = struct.unpack_from("<I", data, 20)
        print("boot image: header v%d header_size=%d kernel=%d ramdisk=%d"
              % (hdr_ver, header_size, kernel_size, ramdisk_size))
        cmd = data[44:44 + 1536].split(b"\x00")[0]
        print("  cmdline:", cmd.decode("utf-8", "replace")[:160])
        if hdr_ver <= 2:
            page, = struct.unpack_from("<I", data, 36)
        else:
            page = PAGE
        off = align(header_size, page)
        dump("kernel", data[off:off + kernel_size], outdir)
        off = align(off + kernel_size, page)
        dump("ramdisk", data[off:off + ramdisk_size], outdir)
        if hdr_ver <= 2:
            second, = struct.unpack_from("<I", data, 24)
            off = align(off + ramdisk_size, page)
            if second:
                dump("second", data[off:off + second], outdir)
    elif data[:8] == VMAGIC:
        hdr_ver, page, ramdisk_addr, vramdisk_size = struct.unpack_from("<IIII", data, 8)
        cmd = data[28:28 + 2048].split(b"\x00")[0]
        name = data[2080:2096].split(b"\x00")[0]
        hdr_size, dtb_size = struct.unpack_from("<II", data, 2096)
        print("vendor_boot: header v%d page=%d name=%s vendor_ramdisk=%d dtb=%d"
              % (hdr_ver, page, name.decode("utf-8", "replace"), vramdisk_size, dtb_size))
        print("  cmdline:", cmd.decode("utf-8", "replace")[:200])
        off = align(hdr_size, page)
        dump("vendor_ramdisk", data[off:off + vramdisk_size], outdir)
        off = align(off + vramdisk_size, page)
        if dtb_size:
            dump("dtb", data[off:off + dtb_size], outdir)
    else:
        print("unknown magic:", data[:8].hex())
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
