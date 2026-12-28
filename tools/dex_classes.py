#!/usr/bin/env python3
"""Dump class signatures (fields/methods with access flags) straight from a DEX.

No disassembly needed: we only walk string/type/proto/field/method ids and
class_data structures. Used to regenerate missing framework classes as shims.

usage: python dex_classes.py <file.dex|jar> <class.prefix> [more prefixes...]
"""
import struct
import sys
import zipfile

ACC = [(0x1, "public"), (0x2, "private"), (0x4, "protected"), (0x8, "static"),
       (0x10, "final"), (0x20, "synchronized"), (0x40, "volatile"), (0x80, "transient"),
       (0x100, "native"), (0x200, "interface"), (0x400, "abstract"), (0x800, "strict"),
       (0x1000, "synthetic"), (0x2000, "annotation"), (0x4000, "enum"),
       (0x10000, "constructor"), (0x20000, "declared_synchronized")]


def flags(v):
    return " ".join(n for b, n in ACC if v & b)


def uleb(d, o):
    r = s = 0
    while True:
        b = d[o]
        o += 1
        r |= (b & 0x7F) << s
        if not b & 0x80:
            return r, o
        s += 7


class Dex:
    def __init__(self, d):
        self.d = d
        (self.string_ids_size, self.string_ids_off, self.type_ids_size, self.type_ids_off,
         self.proto_ids_size, self.proto_ids_off, self.field_ids_size, self.field_ids_off,
         self.method_ids_size, self.method_ids_off, self.class_defs_size,
         self.class_defs_off) = struct.unpack_from("<12I", d, 0x38)

    def string(self, i):
        off, = struct.unpack_from("<I", self.d, self.string_ids_off + i * 4)
        n, o = uleb(self.d, off)
        return self.d[o:o + n].decode("utf-8", "replace")

    def type(self, i):
        idx, = struct.unpack_from("<I", self.d, self.type_ids_off + i * 4)
        return self.string(idx)

    def proto(self, i):
        shorty, ret, params_off = struct.unpack_from("<III", self.d, self.proto_ids_off + i * 12)
        args = []
        if params_off:
            size, = struct.unpack_from("<I", self.d, params_off)
            for k in range(size):
                ti, = struct.unpack_from("<H", self.d, params_off + 4 + k * 2)
                args.append(self.type(ti))
        return "(" + "".join(args) + ")" + self.type(ret)

    def field(self, i):
        c, t, n = struct.unpack_from("<HHI", self.d, self.field_ids_off + i * 8)
        return self.type(c), self.string(n), self.type(t)

    def method(self, i):
        c, p, n = struct.unpack_from("<HHI", self.d, self.method_ids_off + i * 8)
        return self.type(c), self.string(n), self.proto(p)

    def classes(self):
        for i in range(self.class_defs_size):
            (cls_idx, access, super_idx, ifaces_off, src, ann, data_off, sv) = \
                struct.unpack_from("<8I", self.d, self.class_defs_off + i * 32)
            name = self.type(cls_idx)
            supername = self.type(super_idx) if super_idx != 0xFFFFFFFF else None
            ifaces = []
            if ifaces_off:
                size, = struct.unpack_from("<I", self.d, ifaces_off)
                for k in range(size):
                    ti, = struct.unpack_from("<H", self.d, ifaces_off + 4 + k * 2)
                    ifaces.append(self.type(ti))
            fields, methods = [], []
            if data_off:
                o = data_off
                sf, o = uleb(self.d, o)
                inf, o = uleb(self.d, o)
                dm, o = uleb(self.d, o)
                vm, o = uleb(self.d, o)
                idx = 0
                for k in range(sf + inf):
                    if k == sf:
                        idx = 0   # instance field list restarts its diff chain
                    diff, o = uleb(self.d, o)
                    af, o = uleb(self.d, o)
                    idx += diff
                    c, n, t = self.field(idx)
                    fields.append((n, t, af, k >= sf))
                idx = 0
                for k in range(dm + vm):
                    if k == dm:
                        idx = 0   # virtual method list restarts its diff chain
                    diff, o = uleb(self.d, o)
                    af, o = uleb(self.d, o)
                    co, o = uleb(self.d, o)
                    idx += diff
                    c, n, p = self.method(idx)
                    methods.append((n, p, af, k >= dm))
            yield dict(name=name, access=access, super=supername, ifaces=ifaces,
                       fields=fields, methods=methods)


def load_dexes(path):
    if path.endswith(".dex"):
        return [open(path, "rb").read()]
    z = zipfile.ZipFile(path)
    return [z.read(n) for n in sorted(z.namelist()) if n.endswith(".dex")]


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 1
    prefixes = [p.replace(".", "/") for p in argv[2:]]
    for blob in load_dexes(argv[1]):
        dex = Dex(blob)
        for c in dex.classes():
            raw = c["name"].strip("L;")
            if not any(raw.startswith(p) for p in prefixes):
                continue
            print("\nclass %s  [%s]  extends=%s  impl=%s"
                  % (c["name"], flags(c["access"]), c["super"], c["ifaces"]))
            for n, t, af, is_static in c["fields"]:
                print("   field  %-28s %-26s %s" % (n, t, flags(af)))
            for n, p, af, is_direct in c["methods"]:
                print("   method %-28s %-40s %s" % (n, p, flags(af)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
