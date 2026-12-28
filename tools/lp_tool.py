#!/usr/bin/env python3
"""Minimal liblp (Android dynamic partition metadata) reader + repacker.

Written because no lpunpack/lpmake binary exists on this host.
Layout rules implemented here (verified against the reference super image):

  geometry  @ 4096, backup @ 8192, metadata slots @ 12288 + slot*metadata_max_size
  header    : LpMetadataHeader (256 bytes fixed part)
  tables    : start at header_start + header_size
              LpMetadataTableDescriptor.offset is relative to that tables base

Usage:
  python lp_tool.py info   super.img
  python lp_tool.py list   super.img
  python lp_tool.py extract super.img outdir [partition ...]
  python lp_tool.py pack   out_super.img part.img:name[:group] ...
"""
import os
import struct
import sys

GEOMETRY_MAGIC = 0x616C4467
METADATA_MAGIC = 0x414C5030
GEOMETRY_OFFSET = 4096
GEOMETRY_BACKUP_OFFSET = 8192
METADATA_SLOT_OFFSET = 12288
SECTOR = 512

PART_FMT = "<36s I I I I"
PART_SIZE = 52
EXT_FMT = "<Q I Q I"
EXT_SIZE = 24
GROUP_FMT = "<36s I I"
GROUP_SIZE = 44
BDEV_FMT = "<Q I I I 24s"
BDEV_SIZE = 64

HDR_SIZE = 256


def read_geometry(f):
    f.seek(GEOMETRY_OFFSET)
    geo = f.read(52)
    magic, struct_size, checksum, mmax, slots, lb = struct.unpack("<II32sIII", geo)
    if magic != GEOMETRY_MAGIC:
        raise SystemExit("bad geometry magic 0x%08X" % magic)
    return {"struct_size": struct_size, "metadata_max_size": mmax,
            "metadata_slot_count": slots, "logical_block_size": lb, "raw": geo}


def parse_slot(f, slot, mmax):
    base = METADATA_SLOT_OFFSET + slot * mmax
    f.seek(base)
    hdr = f.read(HDR_SIZE)
    if len(hdr) < HDR_SIZE:
        return None
    magic, major, minor, header_size = struct.unpack_from("<IHHI", hdr, 0)
    if magic != METADATA_MAGIC:
        return None
    tables_base = base + header_size
    desc = {}
    for k, name in enumerate(("partitions", "extents", "groups", "block_devices")):
        o, n, es = struct.unpack_from("<III", hdr, 80 + k * 12)
        desc[name] = (tables_base + o, n, es)

    def read_table(name, size):
        off, n, es = desc[name]
        f.seek(off)
        return f.read(n * es), n, es

    praw, pn, pes = read_table("partitions", PART_SIZE)
    parts = []
    for i in range(pn):
        e = i * pes
        raw, attrs, fe, ne, g = struct.unpack_from(PART_FMT, praw, e)
        parts.append({"name": raw.split(b"\x00")[0].decode("utf-8", "replace"),
                      "attributes": attrs, "first_extent_index": fe,
                      "num_extents": ne, "group_index": g})
    eraw, en, ees = read_table("extents", EXT_SIZE)
    extents = []
    for i in range(en):
        e = i * ees
        ns, tt, td, ts = struct.unpack_from(EXT_FMT, eraw, e)
        extents.append({"num_sectors": ns, "target_type": tt,
                        "target_data": td, "target_source": ts})
    graw, gn, ges = read_table("groups", GROUP_SIZE)
    groups = []
    for i in range(gn):
        e = i * ges
        raw, flags, mx = struct.unpack_from(GROUP_FMT, graw, e)
        groups.append({"name": raw.split(b"\x00")[0].decode("utf-8", "replace"),
                       "flags": flags, "maximum_size": mx})
    braw, bn, bes = read_table("block_devices", BDEV_SIZE)
    return {"slot": slot, "base": base, "header_size": header_size,
            "major": major, "minor": minor,
            "parts": parts, "extents": extents, "groups": groups,
            "bdev_count": bn}


def pick_slot(f, mmax, slots):
    best = None
    for s in range(max(1, slots)):
        md = parse_slot(f, s, mmax)
        if md and (best is None or len(md["parts"]) >= len(best["parts"])):
            best = md
    if best is None:
        raise SystemExit("no readable metadata slot")
    return best


def part_size(md, p):
    return sum(md["extents"][p["first_extent_index"] + j]["num_sectors"]
               for j in range(p["num_extents"])) * SECTOR


def open_md(path):
    f = open(path, "rb")
    geo = read_geometry(f)
    md = pick_slot(f, geo["metadata_max_size"], geo["metadata_slot_count"])
    return f, geo, md


def cmd_info(path):
    f, geo, md = open_md(path)
    print("image    : %s  (%d bytes / %.2f GB)" % (path, os.path.getsize(path),
                                                   os.path.getsize(path) / 1073741824.0))
    print("geometry : max=%d slots=%d logical_block=%d"
          % (geo["metadata_max_size"], geo["metadata_slot_count"], geo["logical_block_size"]))
    print("meta slot: %d  v%d.%d  header=%d  parts=%d extents=%d groups=%d bdevs=%d"
          % (md["slot"], md["major"], md["minor"], md["header_size"],
             len(md["parts"]), len(md["extents"]), len(md["groups"]), md["bdev_count"]))
    print("\n%-20s %14s %9s %4s %-10s %s" % ("partition", "bytes", "MB", "ext", "group", "attrs"))
    rows = []
    for p in md["parts"]:
        b = part_size(md, p)
        gname = md["groups"][p["group_index"]]["name"] if p["group_index"] < len(md["groups"]) else "?"
        rows.append((p["name"], b, p["num_extents"], gname, p["attributes"]))
    for r in sorted(rows, key=lambda r: -r[1]):
        print("%-20s %14d %9.1f %4d %-10s %d" % (r[0], r[1], r[1] / 1048576.0, r[2], r[3], r[4]))
    print("\nsum: %.2f GB" % (sum(r[1] for r in rows) / 1073741824.0))
    for g in md["groups"]:
        print("  group %-10s max=%d (%.2f GB)" % (g["name"], g["maximum_size"],
                                                  g["maximum_size"] / 1073741824.0))


def cmd_extract(path, outdir, only=None):
    os.makedirs(outdir, exist_ok=True)
    f, geo, md = open_md(path)
    wanted = [p for p in md["parts"] if not only or p["name"] in only]
    print("extracting %d partition(s)" % len(wanted))
    for p in sorted(wanted, key=lambda x: -part_size(md, x)):
        total = part_size(md, p)
        if total == 0:
            print("  skip %-18s (empty)" % p["name"])
            continue
        out = os.path.join(outdir, p["name"] + ".img")
        if os.path.exists(out) and os.path.getsize(out) == total:
            print("  skip %-18s (exists %d)" % (p["name"], total))
            continue
        written = 0
        with open(out, "wb") as o:
            for j in range(p["num_extents"]):
                e = md["extents"][p["first_extent_index"] + j]
                n = e["num_sectors"] * SECTOR
                if e["target_type"] == 1:
                    o.write(b"\x00" * n)
                    written += n
                    continue
                f.seek(e["target_data"] * SECTOR)
                left = n
                while left > 0:
                    chunk = f.read(min(left, 16 << 20))
                    if not chunk:
                        raise SystemExit("short read on %s" % p["name"])
                    o.write(chunk)
                    left -= len(chunk)
                    written += len(chunk)
        print("  wrote %-18s %12d bytes (%.1f MB)" % (p["name"], written, written / 1048576.0))
    f.close()
    print("-> %s" % outdir)


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 1
    if argv[1] == "info":
        cmd_info(argv[2])
    elif argv[1] == "list":
        f, geo, md = open_md(argv[2])
        for p in md["parts"]:
            print("%-20s %12d" % (p["name"], part_size(md, p)))
    elif argv[1] == "extract":
        cmd_extract(argv[2], argv[3], set(argv[4:]) or None)
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
