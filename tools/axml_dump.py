#!/usr/bin/env python3
"""Minimal Android binary XML (AXML) dumper: prints the element tree with attributes.

Enough to read AndroidManifest.xml without aapt/apktool.
usage: python axml_dump.py AndroidManifest.xml [--strings]
"""
import struct
import sys

RES_STRING_POOL = 0x0001
RES_XML_START_ELEMENT = 0x0102
RES_XML_END_ELEMENT = 0x0103
RES_XML_RESOURCE_MAP = 0x0180

ATTR_IDS = {
    0x01010003: "name", 0x01010006: "permission", 0x01010010: "exported",
    0x0101000f: "debuggable", 0x0101000e: "enabled", 0x0101020c: "minSdk",
    0x0101021b: "versionCode", 0x0101021c: "versionName", 0x01010270: "targetSdk",
    0x01010001: "label", 0x01010000: "theme", 0x01010002: "icon",
    0x01010572: "compileSdkVersion", 0x0101055b: "isolatedSplits",
}


def parse_string_pool(data, off):
    hdr_size, = struct.unpack_from("<H", data, off + 2)
    count, style_count, flags, strings_start, styles_start = struct.unpack_from("<IIIII", data, off + 8)
    utf8 = (flags & 0x100) != 0
    idxs = struct.unpack_from("<%dI" % count, data, off + hdr_size)
    base = off + strings_start
    out = []
    for i in range(count):
        p = base + idxs[i]
        if utf8:
            # utf16 length (1-2 bytes) then utf8 length (1-2 bytes)
            n, p2 = _u8len(data, p)
            n2, p3 = _u8len(data, p2)
            out.append(data[p3:p3 + n2].decode("utf-8", "replace"))
        else:
            n, = struct.unpack_from("<H", data, p)
            p += 2
            if n & 0x8000:
                n2, = struct.unpack_from("<H", data, p)
                n = ((n & 0x7FFF) << 16) | n2
                p += 2
            out.append(data[p:p + n * 2].decode("utf-16-le", "replace"))
    return out


def _u8len(data, p):
    n = data[p]
    if n & 0x80:
        n = ((n & 0x7F) << 8) | data[p + 1]
        return n, p + 2
    return n, p + 1


def dump(path):
    data = open(path, "rb").read()
    magic, size = struct.unpack_from("<HI", data, 0)
    if magic != 0x0003:
        raise SystemExit("not AXML: magic 0x%08X" % magic)
    off = 8
    strings = []
    resmap = []
    depth = 0
    while off < size:
        ctype, chsz, csz = struct.unpack_from("<HHI", data, off)
        if csz == 0:
            break
        if ctype == RES_STRING_POOL:
            strings = parse_string_pool(data, off)
        elif ctype == RES_XML_RESOURCE_MAP:
            n = (csz - chsz) // 4
            resmap = list(struct.unpack_from("<%dI" % n, data, off + chsz))
        elif ctype == RES_XML_START_ELEMENT:
            ns_i, name_i, attr_start, attr_size, attr_count = struct.unpack_from("<iiHHH", data, off + 16)
            tag = strings[name_i] if name_i < len(strings) else "?"
            print("  " * depth + "<" + tag)
            for k in range(attr_count):
                a = off + 16 + attr_start + k * attr_size
                ans_i, an_i, raw_i, _tsz, _res0, dtype, dval = struct.unpack_from("<iiiHBBI", data, a)
                aname = strings[an_i] if an_i < len(strings) else "?"
                aid = resmap[an_i] if an_i < len(resmap) else None
                aname = ATTR_IDS.get(aid, aname)
                if raw_i >= 0 and raw_i < len(strings):
                    val = repr(strings[raw_i])
                elif dtype == 0x12:
                    val = "true" if dval else "false"
                elif dtype == 0x10:
                    val = str(dval)
                elif dtype == 0x01:
                    val = "0x%08X" % dval
                else:
                    val = "type0x%02x:%d" % (dtype, dval)
                print("  " * depth + "    %s=%s" % (aname, val))
            depth += 1
        elif ctype == RES_XML_END_ELEMENT:
            depth = max(0, depth - 1)
        off += csz


if __name__ == "__main__":
    dump(sys.argv[1])
