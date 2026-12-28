#!/usr/bin/env python3
"""liblp super image packer (write side), matching AOSP liblp metadata v10.2.

Layout produced (identical conventions to the reference super shipped in the
HyperOS4 star port, verified against its headers):

  [0, 4096)                    reserved
  [4096, 4148)                 primary geometry   (52 bytes used, rest pad)
  [8192, 8244)                 backup geometry
  [12288, 12288+3*65536)       3 metadata slots (identical copies)
  [align(..), super_size)      partition data, 1 MiB aligned start (sector 2048)

Checksums (verified byte-exact against the reference image):
  tables_checksum  = sha256(tables region)
  header_checksum  = sha256(header with header_checksum zeroed)
  geometry checksum= sha256(geometry[0:8] + 32*0x00 + geometry[40:52])

usage:
  python lp_pack.py out_super.img size_bytes name=path[:group] ...
"""
import hashlib
import os
import struct
import sys

GEOMETRY_MAGIC = 0x616C4467
METADATA_MAGIC = 0x414C5030
GEOMETRY_OFFSET = 4096
METADATA_OFFSET = 12288
METADATA_MAX_SIZE = 65536
METADATA_SLOTS = 3
SECTOR = 512
LOGICAL_BLOCK = 4096

DEFAULT_GROUP = "default"
GROUP_A = "qti_dynamic_partitions_a"
GROUP_B = "qti_dynamic_partitions_b"


def align_up(v, a):
    return (v + a - 1) // a * a


def sha(b):
    return hashlib.sha256(b).digest()


def build_geometry(super_size):
    # LpMetadataGeometry
    body = struct.pack("<II", GEOMETRY_MAGIC, 52) + b"\x00" * 32 + \
        struct.pack("<III", METADATA_MAX_SIZE, METADATA_SLOTS, LOGICAL_BLOCK)
    csum = sha(body)
    geo = body[:8] + csum + body[40:]
    assert len(geo) == 52
    return geo


def build_tables(parts, first_sector_of, groups):
    """parts: [(name, num_sectors, group_index)] in output order."""
    # partitions table
    ptab = b""
    etab = b""
    for name, sectors, gidx in parts:
        first_ext = len(etab) // 24
        n_ext = 0
        if sectors:
            ptab += struct.pack("<36sIIII", name.encode(), 0, first_ext, 1, gidx)
            etab += struct.pack("<QIQI", sectors, 0, first_sector_of[name], 0)
            n_ext = 1
        else:
            ptab += struct.pack("<36sIIII", name.encode(), 0, first_ext, 0, gidx)
    # groups table
    gtab = b""
    for gname, max_size in groups:
        gtab += struct.pack("<36sIQ", gname.encode(), 0, max_size)
    return ptab, etab, gtab


def build_metadata(super_size, parts, first_sector_of, groups):
    ptab, etab, gtab = build_tables(parts, first_sector_of, groups)
    btab = struct.pack("<QIIQ36sI", 2048, 1048576, 0, super_size, b"super", 0)
    assert len(btab) == 64, len(btab)

    tables = b""
    desc = b""
    for tbl, entry_size in ((ptab, 52), (etab, 24), (gtab, 48), (btab, 64)):
        desc += struct.pack("<III", len(tables), len(tbl) // entry_size, entry_size)
        tables += tbl
    tables_size = len(tables)

    header = struct.pack("<IHHI", METADATA_MAGIC, 10, 2, 256)
    header += b"\x00" * 32                     # header_checksum placeholder
    header += struct.pack("<I", tables_size)
    header += sha(tables)                      # tables_checksum
    header += desc
    header += struct.pack("<I", 0)             # flags
    header += b"\x00" * 124                    # reserved
    assert len(header) == 256, len(header)
    hc = sha(header)
    header = header[:12] + hc + header[44:]
    return header + tables


def pack(out_path, super_size, specs, verbose=True):
    """specs: list of (name, img_path_or_None, group_name)."""
    groups = [(DEFAULT_GROUP, 0), (GROUP_A, 0), (GROUP_B, 0)]
    gindex = {g[0]: i for i, g in enumerate(groups)}

    # 1. lay out data
    data_start = align_up(METADATA_OFFSET + METADATA_SLOTS * METADATA_MAX_SIZE, 1048576)
    cursor = data_start
    layout = []       # (name, path, group, offset_bytes, size_bytes)
    for name, path, group in specs:
        size = os.path.getsize(path) if path else 0
        if size:
            cursor = align_up(cursor, LOGICAL_BLOCK)
            if cursor + size > super_size:
                raise SystemExit("does not fit: %s (%d bytes) at %d, super=%d"
                                 % (name, size, cursor, super_size))
            layout.append((name, path, group, cursor, size))
            cursor = align_up(cursor + size, 1024 * 1024)
        else:
            layout.append((name, None, group, 0, 0))

    # 2. group maximum sizes: 2 GiB headroom per dynamic group, capped at super
    used_a = sum(l[4] for l in layout if l[2] == GROUP_A)
    used_b = sum(l[4] for l in layout if l[2] == GROUP_B)
    max_a = min(super_size, align_up(used_a, 1024 * 1024) if used_a else 0)
    max_b = min(super_size, align_up(used_b, 1024 * 1024) if used_b else 0)
    groups = [(DEFAULT_GROUP, 0), (GROUP_A, max_a), (GROUP_B, max_b)]

    parts = []
    first_sector_of = {}
    for name, path, group, off, size in layout:
        sectors = size // SECTOR
        parts.append((name, sectors, gindex[group]))
        first_sector_of[name] = off // SECTOR

    md = build_metadata(super_size, parts, first_sector_of, groups)
    if len(md) > METADATA_MAX_SIZE:
        raise SystemExit("metadata too large: %d" % len(md))

    # 3. write image
    with open(out_path, "wb") as f:
        f.truncate(super_size)
        geo = build_geometry(super_size)
        f.seek(GEOMETRY_OFFSET)
        f.write(geo)
        f.seek(8192)
        f.write(geo)
        for slot in range(METADATA_SLOTS):
            f.seek(METADATA_OFFSET + slot * METADATA_MAX_SIZE)
            f.write(md)
        for name, path, group, off, size in layout:
            if not path or not size:
                continue
            if verbose:
                print("  %-18s -> off %10d (%7.1f MB) group=%s" % (name, off, size / 1048576.0, group))
            f.seek(off)
            with open(path, "rb") as src:
                left = size
                while left:
                    chunk = src.read(min(left, 32 << 20))
                    if not chunk:
                        raise SystemExit("short read: " + name)
                    f.write(chunk)
                    left -= len(chunk)
    if verbose:
        print("wrote %s (%d bytes, %.2f GB)" % (out_path, super_size, super_size / 1073741824.0))
    return layout


def main(argv):
    if len(argv) < 4:
        print(__doc__)
        return 1
    out = argv[1]
    super_size = int(argv[2])
    specs = []
    for a in argv[3:]:
        name, rest = a.split("=", 1)
        path, _, group = rest.partition(":")
        specs.append((name, path or None, group or GROUP_A))
    pack(out, super_size, specs)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
