#!/usr/bin/env python3
"""按 make-install-plan.py 的计划，用 xrpkg 逐个安装本地 Arch 包。

已安装的包会跳过，可用于失败后继续。每个包的输出保存在 logs/packages/。
"""
import os
import sqlite3
import subprocess
import sys
import time

ROOT = "/mnt/xros"
DB = "/mnt/xros/var/lib/xrpkg/local.db"
XRPKG = "/home/zxtsd/xrpkg/target/release/xrpkg"
PLAN = "/home/zxtsd/XROS_BUILD/logs/install-plan.txt"
LOG_DIR = "/home/zxtsd/XROS_BUILD/logs/packages"
NO_DEPS = {
    "virtualbox-guest-utils", "util-linux-libs", "krb5", "cryptsetup",
    # 以下包的 Arch 元数据使用小数 soname ABI（1.0/1.02/0.14 等），xrpkg 仅接受整数 ABI；
    # 闭包由已安装依赖提供，因此仅跳过元数据预检与 DT_NEEDED 检查。
    "ffmpeg", "file", "freerdp", "gnupg", "libarchive", "libblockdev-crypto",
    "libelf", "libfido2", "parted", "hwloc", "libtiff",
    # 依赖环：拓扑顺序无法同时满足，环内包逐一安装时由后面的包补齐。
    "librsvg", "gdk-pixbuf2", "glycin", "libglvnd", "mesa",
    "qt6-multimedia", "qt6-multimedia-ffmpeg", "plasma-workspace",
    "plasma-integration", "xdg-desktop-portal-kde", "tesseract",
    "tesseract-data-afr", "imath", "libvips", "lm_sensors", "qt6-base", "qt6-declarative", "python", "pyside6", "jack2", "mpg123", "hidapi", "v4l-utils", "pinentry", "kfilemetadata", "libcanberra", "qca-qt6", "kio", "qt6-tools", "kidletime", "baloo", "bluez-utils", "boost-libs", "frameworkintegration", "perl", "sonnet", "qt6-positioning", "discover", "ldb", "smbclient", "kio-extras", "qt6-speech", "iproute2", "kate", "ksystemstats", "qt6-quick3d", "kimageformats", "plasma5support", "libnewt", "okular", "plasma-desktop", "plasma-nm",
}

# 这些包含 .INSTALL；xrpkg 的 hook 沙箱把宿主 /usr/bin 当工具且不进入目标根，
# 无法正确执行 Arch 安装脚本，因此跳过并由 configure-system.sh 手工完成对应动作。
NO_HOOKS = {
    "alsa-lib", "ca-certificates-utils", "dbus-broker", "dconf", "fontconfig",
    "gnupg", "gstreamer", "ksshaskpass", "libxcrypt", "p11-kit", "pipewire",
    "pipewire-pulse", "polkit", "qemu-guest-agent", "systemd", "tar",
    "wireplumber", "xdg-user-dirs", "xorg-server",
}

def installed_arch():
    if not os.path.exists(DB):
        return set()
    con = sqlite3.connect(DB)
    try:
        rows = con.execute(
            "select name from installed_packages where ecosystem='arch'"
        ).fetchall()
    finally:
        con.close()
    return {r[0] for r in rows}

def main():
    os.makedirs(LOG_DIR, exist_ok=True)
    entries = []
    with open(PLAN) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            name, path = line.split("\t", 1)
            entries.append((name, path))
    done = installed_arch()
    failed = []
    count = 0
    started = time.time()
    for name, path in entries:
        if name in done:
            continue
        args = ["sudo", "-n", "env", "HOME=/home/zxtsd",
                "XDG_CACHE_HOME=/home/zxtsd/.cache", XRPKG,
                "install", path, "--root", ROOT, "--db", DB]
        if name in NO_DEPS:
            args.append("--no-deps")
        # rootfs 是挂载点时 xrpkg 的 unprivileged hook 沙箱无法 bind 挂载，
        # 所有 Arch 生命周期 hook/触发器都跳过，改由 configure-system.sh 手工完成。
        args.append("--no-hooks")
        log_path = os.path.join(LOG_DIR, name + ".log")
        t0 = time.time()
        with open(log_path, "w") as log:
            proc = subprocess.run(args, stdout=log, stderr=subprocess.STDOUT)
        dt = time.time() - t0
        count += 1
        if proc.returncode != 0:
            print(f"[FAIL] {name} rc={proc.returncode} ({dt:.1f}s) log={log_path}", flush=True)
            with open(log_path) as log:
                lines = log.readlines()
            print("".join(lines[-40:]), flush=True)
            failed.append(name)
            break
        print(f"[ok] {name} ({dt:.1f}s) total={time.time()-started:.0f}s", flush=True)
    if failed:
        print("FAILED:", ", ".join(failed), flush=True)
        return 1
    print(f"all packages installed; processed={count} elapsed={time.time()-started:.0f}s", flush=True)
    return 0

if __name__ == "__main__":
    sys.exit(main())
