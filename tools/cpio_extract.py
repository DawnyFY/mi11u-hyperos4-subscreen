"""Minimal newc cpio extractor: list or extract by name pattern."""
import sys, os

def parse(buf):
    i = 0; n = len(buf); out = []
    while i + 110 <= n:
        if buf[i:i+6] != b'070701':
            break
        def f(off): return int(buf[i+off:i+off+8], 16)
        namesize = f(94); filesize = f(54)
        name_start = i + 110
        name = buf[name_start:name_start+namesize-1].decode('utf-8', 'replace')
        data_start = (name_start + namesize + 3) & ~3
        data = buf[data_start:data_start+filesize]
        out.append((name, data))
        i = (data_start + filesize + 3) & ~3
        if name == 'TRAILER!!!':
            break
    return out

if __name__ == '__main__':
    path = sys.argv[1]
    pat = sys.argv[2] if len(sys.argv) > 2 else None
    outdir = sys.argv[3] if len(sys.argv) > 3 else None
    entries = parse(open(path, 'rb').read())
    print('entries:', len(entries))
    for name, data in entries:
        if pat and pat.lower() not in name.lower():
            continue
        print('  %-60s %8d' % (name, len(data)))
        if outdir and data:
            dst = os.path.join(outdir, os.path.basename(name) or 'file')
            os.makedirs(outdir, exist_ok=True)
            open(dst, 'wb').write(data)
