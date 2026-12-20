#!/bin/bash
# 在 KDE 兼容闭包安装完成后配置 XROS 用户、locale、服务、PAM 与品牌。
set -euo pipefail
ROOT=${ROOT:-/mnt/xros}
WS=${WS:-/home/zxtsd/XROS_BUILD}
export ROOT WS

install -Dm644 "$WS/rootfs-assets/os-release" "$ROOT/etc/os-release"
install -Dm644 "$WS/rootfs-assets/os-release" "$ROOT/usr/lib/os-release"
install -Dm644 "$WS/rootfs-assets/issue" "$ROOT/etc/issue"
install -Dm644 "$WS/rootfs-assets/motd" "$ROOT/etc/motd"
install -Dm644 "$WS/rootfs-assets/hostname" "$ROOT/etc/hostname"
install -Dm644 "$WS/rootfs-assets/locale.conf" "$ROOT/etc/locale.conf"
install -Dm644 "$WS/rootfs-assets/vconsole.conf" "$ROOT/etc/vconsole.conf"
install -Dm644 "$WS/rootfs-assets/fstab" "$ROOT/etc/fstab"
install -Dm644 "$WS/rootfs-assets/sudoers-xros" "$ROOT/etc/sudoers.d/10-xros"
chmod 0440 "$ROOT/etc/sudoers.d/10-xros"
ln -sf ../usr/share/zoneinfo/Asia/Shanghai "$ROOT/etc/localtime"

# Arch 包 .INSTALL 钩子会调用 vercmp；用 coreutils sort -V 提供兼容命令。
if [[ ! -e "$ROOT/usr/bin/vercmp" ]]; then
  cat > "$ROOT/usr/bin/vercmp" <<'VERCMP'
#!/bin/sh
if [ "$#" -ne 2 ]; then
  echo "usage: vercmp version1 version2" >&2
  exit 2
fi
a=$1; b=$2
if [ "$a" = "$b" ]; then
  echo 0; exit 0
fi
first=$(printf '%s\n%s\n' "$a" "$b" | sort -V | head -n 1)
if [ "$first" = "$a" ]; then echo -1; else echo 1; fi
VERCMP
  chmod 0755 "$ROOT/usr/bin/vercmp"
fi

# 供 chroot 阶段使用的设备与伪文件系统。
mountpoint -q "$ROOT/proc" || mount -t proc proc "$ROOT/proc"
mountpoint -q "$ROOT/sys" || mount -t sysfs sysfs "$ROOT/sys"
mountpoint -q "$ROOT/dev" || mount --bind /dev "$ROOT/dev"
cleanup() {
  mountpoint -q "$ROOT/dev" && umount "$ROOT/dev" || true
  mountpoint -q "$ROOT/sys" && umount "$ROOT/sys" || true
  mountpoint -q "$ROOT/proc" && umount "$ROOT/proc" || true
}
trap cleanup EXIT

# 生成 KDE 使用的中英文 locale。
for loc in en_US zh_CN; do
  if [[ ! -d "$ROOT/usr/lib/locale/$loc.utf8" && ! -d "$ROOT/usr/lib/locale/$loc.UTF-8" ]]; then
    chroot "$ROOT" /usr/bin/localedef -i "$loc" -f UTF-8 "$loc.UTF-8"
  fi
done

# systemd-sysusers 创建包内声明的系统用户；再创建桌面用户。
chroot "$ROOT" /usr/bin/systemd-sysusers || true
if ! chroot "$ROOT" /usr/bin/id xros >/dev/null 2>&1; then
  chroot "$ROOT" /usr/bin/useradd -m -s /usr/bin/bash \
    -G wheel,audio,video,render,optical,storage,input,power,users,lp \
    -c 'XROS Desktop User' xros
fi
printf 'root:xros\nxros:xros\n' | chroot "$ROOT" /usr/bin/chpasswd
chmod 0600 "$ROOT/etc/shadow" "$ROOT/etc/gshadow"

# SSH 主机密钥与首次启动所需的 systemd 状态。
chroot "$ROOT" /usr/bin/ssh-keygen -A >/dev/null 2>&1 || true
chroot "$ROOT" /usr/bin/systemd-machine-id-setup >/dev/null 2>&1 || true
chroot "$ROOT" /usr/bin/systemd-tmpfiles --root=/ --create >/dev/null 2>&1 || true

# 启用服务（离线 root 操作）。
systemctl --root="$ROOT" enable plasmalogin.service
systemctl --root="$ROOT" enable NetworkManager.service
systemctl --root="$ROOT" enable sshd.service
systemctl --root="$ROOT" enable bluetooth.service
systemctl --root="$ROOT" enable vboxservice.service
systemctl --root="$ROOT" enable qemu-guest-agent.service
systemctl --root="$ROOT" enable spice-vdagentd.service
systemctl --root="$ROOT" enable systemd-timesyncd.service

# 安装系统 logo、KDE 壁纸与登录器品牌。
SKIP_CACHE=1 "$WS/scripts/apply-branding.sh"
chroot "$ROOT" /usr/bin/fc-cache -f >/dev/null 2>&1 || true
chroot "$ROOT" /usr/bin/gtk-update-icon-cache -f -t /usr/share/icons/hicolor >/dev/null 2>&1 || true
chroot "$ROOT" /usr/bin/update-desktop-database -q /usr/share/applications >/dev/null 2>&1 || true
