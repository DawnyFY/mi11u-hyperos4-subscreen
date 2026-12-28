#!/usr/bin/env python3
"""Verify LF line endings and pack modules/mi11u_subscreen_app into a ZIP_STORED KSU module zip."""
import pathlib
import sys
import zipfile


def main() -> int:
    repo_root = pathlib.Path(__file__).resolve().parent.parent
    mod_dir = repo_root / "modules" / "mi11u_subscreen_app"
    out_zip = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else repo_root / "out" / "mi11u_subscreen_app.zip"
    out_zip.parent.mkdir(parents=True, exist_ok=True)

    for sh in sorted(mod_dir.rglob("*.sh")):
        cr = sh.read_bytes().count(b"\r")
        if cr:
            print(f"ERROR: CRLF found ({cr} CR bytes) in {sh.relative_to(repo_root)}", file=sys.stderr)
            return 1
        print(f"LF OK: {sh.relative_to(repo_root)}")

    count = 0
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_STORED) as zf:
        for p in sorted(mod_dir.rglob("*")):
            if not p.is_file() or p.name == ".gitkeep":
                continue
            arcname = p.relative_to(mod_dir).as_posix()
            zf.write(p, arcname)
            count += 1
            print(f"  + {arcname} ({p.stat().st_size} B)")

    print(f"Packed {count} files -> {out_zip} ({out_zip.stat().st_size} B)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
