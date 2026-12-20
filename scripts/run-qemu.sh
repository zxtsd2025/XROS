#!/bin/bash
# 以 QEMU/KVM 启动 XROS KDE 镜像；SSH 转发到 127.0.0.1:2222，VNC 在 :1，HMP 在 /tmp/xros-monitor.sock。
set -euo pipefail
WS=${WS:-/home/zxtsd/XROS_BUILD}
IMG=${1:-$WS/artifacts/xros-kde.qcow2}
FORMAT=${FORMAT:-qcow2}
MON=${MON:-/tmp/xros-monitor.sock}
SERIAL=${SERIAL:-$WS/logs/qemu-serial.log}
rm -f "$MON"
exec qemu-system-x86_64 \
  -name xros-kde -enable-kvm -cpu host -m 4096 -smp 4 \
  -drive "file=$IMG,if=virtio,format=$FORMAT,cache=writeback" \
  -vga std \
  -netdev user,id=net0,hostfwd=tcp:127.0.0.1:2222-:22 \
  -device virtio-net-pci,netdev=net0 \
  -display vnc=127.0.0.1:1 \
  -monitor "unix:$MON,server,nowait" \
  -serial "file:$SERIAL" \
  -rtc base=utc -boot c -daemonize
