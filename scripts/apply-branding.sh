#!/bin/bash
# 把工作区 logos/ 中的 XROS 标志安装为系统、Plasma、登录器与 GRUB 品牌资源。
set -euo pipefail
ROOT=${ROOT:-/mnt/xros}
WS=${WS:-/home/zxtsd/XROS_BUILD}
install -Dm644 "$WS/artifacts/branding/xros-wallpaper.png" "$ROOT/usr/share/wallpapers/XROS/contents/images/1920x1080.png"
install -Dm644 "$WS/artifacts/branding/wallpaper/metadata.json" "$ROOT/usr/share/wallpapers/XROS/metadata.json"
install -Dm644 "$WS/logos/xros-logo.png" "$ROOT/usr/share/pixmaps/xros-logo.png"
install -Dm644 "$WS/logos/xros-mark.png" "$ROOT/usr/share/icons/hicolor/256x256/apps/xros.png"
install -Dm644 "$WS/logos/xros-logo-dark.png" "$ROOT/usr/share/pixmaps/xros-logo-dark.png"
install -Dm644 "$WS/logos/xros-mark.svg" "$ROOT/usr/share/icons/hicolor/scalable/apps/xros.svg"
# 让 Breeze 默认的 Plasma look-and-feel 使用 XROS 壁纸。
breeze="$ROOT/usr/share/plasma/look-and-feel/org.kde.breeze.desktop/contents/defaults"
if [[ -f "$breeze" ]]; then
  sed -i 's/^Image=.*/Image=XROS/' "$breeze"
fi
# Plasma Login Manager：XROS 品牌背景 + 自动登录（live/首次启动直接进入 KDE）。
mkdir -p "$ROOT/etc/plasmalogin.conf.d"
cat > "$ROOT/etc/plasmalogin.conf.d/10-xros.conf" <<'CONF'
[Autologin]
User=xros
Session=plasma.desktop

[Greeter][Wallpaper][org.kde.image][General]
Image=file:///usr/share/wallpapers/XROS/contents/images/1920x1080.png
CONF
# 字体与图标缓存重建。（在 chroot 内执行）
if [[ "${SKIP_CACHE:-0}" != 1 ]]; then
  chroot "$ROOT" /usr/bin/fc-cache -f >/dev/null 2>&1 || true
  chroot "$ROOT" /usr/bin/gtk-update-icon-cache -f -t /usr/share/icons/hicolor >/dev/null 2>&1 || true
fi
