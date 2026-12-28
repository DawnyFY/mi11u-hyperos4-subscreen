#!/usr/bin/env python3
"""Print the signing certificate fingerprint(s) of an APK (v2/v3 APK Signature Scheme).

Used to check whether a prebuilt system app is signed with the same platform key as
the rest of the ROM (needed for sharedUserId=android.uid.system to survive).

usage: python apk_cert.py app.apk [app2.apk ...]
"""
import hashlib
import struct
import sys
import zipfile

APK_SIG_BLOCK_MAGIC = b"APK Sig Block 42"
V2_ID = 0x7109871A
V3_ID = 0xF05368C0


def find_signature_block(data):
    # locate End of Central Directory
    i = data.rfind(b"PK\x05\x06")
    if i < 0:
        return None
    cd_size, cd_off = struct.unpack_from("<II", data, i + 12)
    # the APK signing block sits right before the central directory
    end = cd_off
    if end < 32:
        return None
    if data[end - 16:end] != APK_SIG_BLOCK_MAGIC:
        return None
    block_size, = struct.unpack_from("<Q", data, end - 24)
    start = end - block_size - 8
    if data[start:start + 8] != struct.pack("<Q", block_size):
        return None
    return start + 8, end - 24


def read_lp(data, off):
    """Read a uint32 length-prefixed slice, return (value, next_off)."""
    n, = struct.unpack_from("<I", data, off)
    return data[off + 4:off + 4 + n], off + 4 + n


def parse_v2(value):
    """APK Signature Scheme v2 block -> certificate DER blobs."""
    signers, _ = read_lp(value, 0)
    certs = []
    off = 0
    while off < len(signers):
        signer, off = read_lp(signers, off)
        # signer: signed data, signatures, public key
        signed, o2 = read_lp(signer, 0)
        _sigs, _ = read_lp(signer, o2)
        # signed data: digests, certificates, additional attrs
        _digests, o3 = read_lp(signed, 0)
        cert_seq, _ = read_lp(signed, o3)
        o = 0
        while o < len(cert_seq):
            cert, o = read_lp(cert_seq, o)
            certs.append(cert)
    return certs


def cert_fps(path):
    data = open(path, "rb").read()
    r = find_signature_block(data)
    out = []
    if r:
        start, end = r
        off = start
        while off < end:
            length, = struct.unpack_from("<Q", data, off)
            if length < 4:
                break
            pair_id, = struct.unpack_from("<I", data, off + 8)
            value = data[off + 12:off + 8 + length]
            if pair_id in (V2_ID, V3_ID):
                for cert in parse_v2(value):
                    fp = hashlib.sha256(cert).hexdigest()
                    out.append((("v2" if pair_id == V2_ID else "v3"), fp))
            off += 8 + length
    if not out:
        # v1: META-INF/*.RSA|DSA|EC -> PKCS#7, best-effort
        try:
            z = zipfile.ZipFile(path)
            for n in z.namelist():
                if n.startswith("META-INF/") and n.upper().endswith((".RSA", ".DSA", ".EC")):
                    d = z.read(n)
                    i = d.find(b"\x30\x82")
                    if i > 0:
                        ln = int.from_bytes(d[i + 2:i + 4], "big") + 4
                        out.append(("v1", hashlib.sha256(d[i:i + ln]).hexdigest()))
        except Exception:
            pass
    return out


def main(argv):
    for p in argv[1:]:
        fps = cert_fps(p)
        print(p)
        if not fps:
            print("   <no certs found>")
        for scheme, fp in fps:
            print("   %s  %s" % (scheme, fp))
    if len(argv) > 2:
        sets = [set(fp for _, fp in cert_fps(p)) for p in argv[1:]]
        common = set.intersection(*sets) if sets else set()
        print("\ncommon certs across all files:", len(common))
        for c in common:
            print("   ", c)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
