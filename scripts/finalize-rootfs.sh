#!/bin/bash
# 完成 Arch 安装钩子原本应做的缓存、用户组、capability 与全局用户服务配置。
set -euo pipefail
ROOT=${ROOT:-/mnt/xros}
mountpoint -q "$ROOT/proc" || mount -t proc proc "$ROOT/proc"
mountpoint -q "$ROOT/sys" || mount -t sysfs sysfs "$ROOT/sys"
mountpoint -q "$ROOT/dev" || mount --bind /dev "$ROOT/dev"
cleanup() {
  mountpoint -q "$ROOT/dev" && umount "$ROOT/dev" || true
  mountpoint -q "$ROOT/sys" && umount "$ROOT/sys" || true
  mountpoint -q "$ROOT/proc" && umount "$ROOT/proc" || true
}
trap cleanup EXIT

# 系统缓存与数据库。
chroot "$ROOT" /usr/bin/ldconfig
chroot "$ROOT" /usr/bin/update-ca-trust || true
chroot "$ROOT" /usr/bin/systemd-hwdb update || true
chroot "$ROOT" /usr/bin/systemd-tmpfiles --create || true
chroot "$ROOT" /usr/bin/dconf update || true
chroot "$ROOT" /usr/bin/glib-compile-schemas /usr/share/glib-2.0/schemas || true
chroot "$ROOT" /usr/bin/update-mime-database /usr/share/mime || true
chroot "$ROOT" /usr/bin/update-desktop-database -q /usr/share/applications || true
chroot "$ROOT" /usr/bin/gtk-update-icon-cache -f -t /usr/share/icons/hicolor || true
chroot "$ROOT" /usr/bin/fc-cache -f
chroot "$ROOT" /usr/bin/systemd-sysusers || true

# 跳过 Arch .INSTALL 后补回必要的 capability。
chroot "$ROOT" /usr/bin/setcap cap_net_bind_service,cap_net_admin+ep /usr/lib/gstreamer-1.0/gst-ptp-helper || true

# 全局用户服务（原本由 pipewire/wireplumber/xdg-user-dirs/p11-kit 的钩子启用）。
chroot "$ROOT" /usr/bin/systemctl --global enable pipewire.socket pipewire-pulse.socket wireplumber.service xdg-user-dirs.service p11-kit-server.socket || true

# 方便 QEMU/Spice 来宾集成。
systemctl --root="$ROOT" enable serial-getty@ttyS0.service
for unit in spice-vdagentd.socket spice-vdagentd.service qemu-guest-agent.service; do
  if [[ -f "$ROOT/usr/lib/systemd/system/$unit" ]]; then
    systemctl --root="$ROOT" enable "$unit" 2>/dev/null || true
  fi
done

# xrpkg 运行期需要编译期项目路径；把发行版数据放到 /usr/share/xrpkg 并建立符号链接。
rm -rf "$ROOT/usr/share/xrpkg"
mkdir -p "$ROOT/usr/share/xrpkg" "$ROOT/home/zxtsd"
cp -a /home/zxtsd/xrpkg/config "$ROOT/usr/share/xrpkg/"
cp -a /home/zxtsd/xrpkg/recipes "$ROOT/usr/share/xrpkg/"
cp -a /home/zxtsd/xrpkg/packages.toml "$ROOT/usr/share/xrpkg/"
cp -a /home/zxtsd/xrpkg/README.md "$ROOT/usr/share/xrpkg/" 2>/dev/null || true
cp -a /home/zxtsd/xrpkg/repo "$ROOT/usr/share/xrpkg/"
ln -sfn /usr/share/xrpkg "$ROOT/home/zxtsd/xrpkg"

# 在运行中的 XROS 上使用 xrpkg：用 bind mount 提供非 / 的根路径，并跳过无法在
# 挂载点 rootfs 上工作的 hook 沙箱；安装后补跑缓存工具。
cat > "$ROOT/usr/bin/xros-pkg" <<'EOF'
#!/bin/bash
# XROS 便捷包装：把当前根 bind 到 /mnt/xros 后调用 xrpkg；用法同 xrpkg。
set -e
mkdir -p /mnt/xros
mounted=0
if ! mountpoint -q /mnt/xros; then
  mount --bind / /mnt/xros
  mounted=1
  trap 'mountpoint -q /mnt/xros && umount /mnt/xros' EXIT
fi
set +e
/usr/bin/xrpkg "$@" --root /mnt/xros --db /mnt/xros/var/lib/xrpkg/local.db --no-hooks
rc=$?
set -e
if [ "$rc" -eq 0 ]; then
  /sbin/ldconfig 2>/dev/null || true
  [ -x /usr/bin/fc-cache ] && /usr/bin/fc-cache -f >/dev/null 2>&1 || true
fi
exit "$rc"
EOF
chmod 0755 "$ROOT/usr/bin/xros-pkg"
chown -R xros:xros "$ROOT/home/xros"
