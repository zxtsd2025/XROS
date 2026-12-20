#!/usr/bin/env python3
"""把 Arch 包内的绝对符号链接改写为等价相对链接，供拒绝绝对链接的 xrpkg 安装。

只改写符号链接目标，其余元数据/文件/xattr 通过 bsdtar 原样搬运；输出包不用于
签名验证，只作为本地兼容包输入。用法: normalize-arch-symlinks.py <cache> <out>.
"""
import glob
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile

def abs_links(path):
    out = []
    with tarfile.open(path, "r:zst") as tf:
        for m in tf.getmembers():
            if m.issym() and m.linkname.startswith("/"):
                out.append((m.name, m.linkname))
    return out

def relative_target(link_rel, target):
    """link_rel/target 都是包内相对路径；target 为绝对包内路径。"""
    return os.path.relpath(target.lstrip("/"), os.path.dirname(link_rel))

def main():
    cache, outdir = sys.argv[1:3]
    os.makedirs(outdir, exist_ok=True)
    changed = 0
    for src in sorted(glob.glob(os.path.join(cache, "*.pkg.tar.zst"))):
        links = abs_links(src)
        if not links:
            continue
        tmp = tempfile.mkdtemp(prefix="xros-pkgfix-", dir="/var/tmp")
        try:
            subprocess.run(["bsdtar", "-xpf", src, "-C", tmp], check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            fixed = 0
            for root, dirs, files in os.walk(tmp):
                for name in dirs + files:
                    full = os.path.join(root, name)
                    if os.path.islink(full):
                        target = os.readlink(full)
                        if target.startswith("/"):
                            link_rel = os.path.relpath(full, tmp)
                            os.unlink(full)
                            os.symlink(relative_target(link_rel, target), full)
                            fixed += 1
            dst = os.path.join(outdir, os.path.basename(src))
            entries = sorted(os.listdir(tmp))
            subprocess.run(["bsdtar", "--format", "pax", "--zstd", "-cf", dst] + entries,
                           cwd=tmp, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if abs_links(dst):
                raise RuntimeError(f"still has absolute links: {dst}")
            print(f"{os.path.basename(src)}: fixed {fixed} symlinks")
            changed += fixed
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print(f"done: fixed={changed}")

if __name__ == "__main__":
    main()
