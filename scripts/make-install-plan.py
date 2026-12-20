#!/usr/bin/env python3
"""从隔离 pacman 根解析本地下载体闭包，输出满足依赖顺序的 xrpkg 安装计划。

用法: make-install-plan.py <pacman-sync-dir> <pkg-cache-dir> <output-plan>
计划每行: <仓库包名>\t<pkg.tar.zst 路径>
"""
import gzip
import os
import re
import sys
import tarfile
from collections import defaultdict, OrderedDict

NATIVE = {
    "glibc", "binutils", "gcc", "bash", "coreutils", "linux",
}
ROOTS = [
    "plasma-meta", "dolphin", "konsole", "kate", "ark", "gwenview", "okular",
    "firefox", "networkmanager", "pipewire", "pipewire-pulse", "pipewire-alsa",
    "wireplumber", "polkit", "accountsservice", "udisks2", "upower", "bluez",
    "bluez-utils", "mesa", "libglvnd", "xorg-server", "xorg-xwayland",
    "virtualbox-guest-utils", "filesystem", "pambase", "pam", "shadow",
    "libxcrypt", "systemd", "systemd-sysvcompat", "noto-fonts-cjk",
    "noto-fonts-emoji", "sudo", "nano", "vim", "pciutils", "usbutils",
    "iproute2", "iputils", "qemu-guest-agent", "spice-vdagent", "xorg-xinit",
    "plasma-workspace-wallpapers", "gawk", "openssh", "qt6-wayland", "pyside6", "shiboken6", "grep", "diffutils", "less",
]
# 原生包在 xrpkg 中按包名自提供；兼容 Arch 的常见虚拟名。
NATIVE_VIRTUAL = {
    "sh": "bash",
    "libc": "glibc",
    "cc": "gcc",
    "awk": None,  # 没有 native awk
}

def parse_desc(text):
    rec = {}
    key = None
    for line in text.splitlines():
        if line.startswith("%") and line.endswith("%") and len(line) > 2:
            key = line[1:-1]
            rec[key] = []
        elif line.strip() == "":
            key = None
        elif key is not None:
            rec[key].append(line.strip())
    return rec

def split_dep(dep):
    # 去掉架构限定，拆出 name 与版本约束
    dep = dep.split(":", 1)[0]
    m = re.match(r"^([^<>=]+)(.*)$", dep)
    if not m:
        return dep, ""
    return m.group(1).strip(), m.group(2).strip()

def main():
    sync_dir, cache_dir, out_path = sys.argv[1:4]
    records = {}
    providers = defaultdict(list)
    for fname in sorted(os.listdir(sync_dir)):
        if not fname.endswith(".db"):
            continue
        with tarfile.open(os.path.join(sync_dir, fname), "r:gz") as tf:
            for member in tf.getmembers():
                if not member.isfile() or not member.name.endswith("/desc"):
                    continue
                rec = parse_desc(tf.extractfile(member).read().decode("utf-8", "replace"))
                if "NAME" not in rec or "FILENAME" not in rec:
                    continue
                name = rec["NAME"][0]
                if name in records:
                    continue
                rec["repo"] = fname[:-3]
                rec["name"] = name
                rec["filename"] = rec["FILENAME"][0]
                rec["version"] = rec.get("VERSION", [""])[0]
                rec["depends"] = rec.get("DEPENDS", [])
                rec["provides"] = rec.get("PROVIDES", [])
                records[name] = rec
                for p in rec["provides"]:
                    pname, _ = split_dep(p)
                    providers[pname].append(name)

    cache_files = {}
    for f in os.listdir(cache_dir):
        if f.endswith(".pkg.tar.zst"):
            cache_files[f] = os.path.join(cache_dir, f)
    # 有绝对符号链接的包已由 scripts/normalize-arch-symlinks.py 生成等价相对链接副本。
    fixed_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(out_path))), "pkgcache-fixed")
    for f in os.listdir(fixed_dir) if os.path.isdir(fixed_dir) else []:
        if f.endswith(".pkg.tar.zst"):
            cache_files[f] = os.path.join(fixed_dir, f)

    # 只从显式根目标沿依赖走；被排除的原生包不把其 Arch 构建依赖带进来。
    selected = OrderedDict()
    queue = list(ROOTS)
    missing_roots = []
    while queue:
        name = queue.pop(0)
        if name in NATIVE or name in selected:
            continue
        rec = records.get(name)
        if rec is None:
            missing_roots.append(name)
            continue
        path = cache_files.get(rec["filename"])
        if not path or not os.path.isfile(path) or os.path.getsize(path) == 0:
            missing_roots.append(name)
            continue
        selected[name] = rec
        for dep in rec["depends"]:
            dname, _ = split_dep(dep)
            if dname in NATIVE:
                continue
            if dname in selected:
                continue
            if dname in records:
                queue.append(dname)
                continue
            candidates = [p for p in providers.get(dname, [])
                          if p in records and records[p]["filename"] in cache_files]
            if candidates:
                queue.append(candidates[0])

    if missing_roots:
        print("WARNING roots unavailable:", *missing_roots, sep="\n  ", file=sys.stderr)

    def choose_provider(dep_name):
        if dep_name in selected:
            return dep_name
        candidates = [p for p in providers.get(dep_name, []) if p in selected]
        if candidates:
            return candidates[0]
        return None

    chosen_extra = defaultdict(set)
    unresolved = []
    edges = defaultdict(set)  # package -> deps (install deps first)
    for name, rec in selected.items():
        for dep in rec["depends"]:
            dname, _ = split_dep(dep)
            if dname in selected:
                edges[name].add(dname)
                continue
            if dname in NATIVE:
                continue
            provider = choose_provider(dname)
            if provider:
                edges[name].add(provider)
                chosen_extra[dname].add(provider)
            else:
                unresolved.append((name, dep, "no provider in downloaded set"))

    # DFS 拓扑排序；环内的边在输出时忽略并报告。
    order = []
    state = {}
    cycles = []
    def visit(n, stack):
        if state.get(n) == 2:
            return
        if state.get(n) == 1:
            try:
                i = stack.index(n)
                cycles.append(stack[i:] + [n])
            except ValueError:
                cycles.append([n])
            return
        state[n] = 1
        stack.append(n)
        for d in sorted(edges.get(n, ())):
            visit(d, stack)
        stack.pop()
        state[n] = 2
        order.append(n)
    for n in sorted(selected):
        visit(n, [])
    # 尽早落地 /etc 基础文件；iana-etc 是 filesystem 的元数据依赖。
    for first in ("iana-etc", "filesystem"):
        if first in order:
            order.remove(first)
            order.insert(0, first)
    # 上面两次插入会反转，恢复 iana-etc -> filesystem。
    if "filesystem" in order and "iana-etc" in order:
        order.remove("filesystem")
        order.insert(order.index("iana-etc") + 1, "filesystem")

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        f.write("# generated by scripts/make-install-plan.py\n")
        f.write("# package\tfile\n")
        for n in order:
            rec = selected[n]
            f.write(f"{n}\t{cache_files[rec['filename']]}\n")
    print(f"selected={len(selected)} order={len(order)} unresolved={len(unresolved)} cycles={len(cycles)}")
    for n, dep, why in unresolved[:80]:
        print(f"UNRESOLVED {n}: {dep} ({why})")
    for c in cycles[:20]:
        print("CYCLE", " -> ".join(c))
    print(f"plan: {out_path}")

if __name__ == "__main__":
    main()
