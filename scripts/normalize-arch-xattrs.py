#!/usr/bin/env python3
"""移除 Arch 包 PAX 头中未补齐的 LIBARCHIVE.xattr.*，保留等价的 SCHILY.xattr.*。

xrpkg 的 base64 解码要求 padding，而 libarchive 写出的 capability 值有时省略 '='。
SCHILY 值携带同样的原始字节，xrpkg 会读取它。用法: normalize-arch-xattrs.py <outdir> <pkg>...
"""
import os
import subprocess
import sys
import tarfile

def bad_pax(member):
    for key, value in member.pax_headers.items():
        if key.startswith("LIBARCHIVE.xattr."):
            return True
    return False

def main():
    outdir = sys.argv[1]
    os.makedirs(outdir, exist_ok=True)
    for src in sys.argv[2:]:
        dst = os.path.join(outdir, os.path.basename(src))
        proc = subprocess.Popen(["zstd", "-q", "-T0", "-o", dst], stdin=subprocess.PIPE)
        changed = 0
        try:
            with tarfile.open(src, "r:zst") as tin, \
                 tarfile.open(fileobj=proc.stdin, mode="w|", format=tarfile.PAX_FORMAT) as tout:
                for m in tin:
                    if m.pax_headers:
                        kept = {k: v for k, v in m.pax_headers.items()
                                if not k.startswith("LIBARCHIVE.xattr.")}
                        if len(kept) != len(m.pax_headers):
                            changed += 1
                        m.pax_headers = kept
                    f = tin.extractfile(m) if m.isfile() else None
                    tout.addfile(m, f)
        finally:
            if proc.stdin:
                proc.stdin.close()
        rc = proc.wait()
        if rc != 0:
            raise SystemExit(f"zstd failed for {src}: {rc}")
        print(f"{os.path.basename(src)}: stripped LIBARCHIVE xattrs on {changed} entries")

if __name__ == "__main__":
    main()
