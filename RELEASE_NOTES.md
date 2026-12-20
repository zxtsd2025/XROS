# XROS beta1.0 — KDE Plasma 6.8 (Linux 7.4-rc7)

XROS beta1.0 测试镜像：基于 xrpkg 构建的 KDE Plasma 6.8 Wayland 桌面，
glibc 2.44 ABI 基线，Linux 7.4.0-rc7 mainline 内核。

## 附件

- `xros-kde.qcow2.part-*`：QEMU/KVM 镜像分卷（合并为 `xros-kde.qcow2`）
- `xros-kde.vdi.part-*`：VirtualBox 镜像分卷（合并为 `xros-kde.vdi`）
- `SHA256SUMS`：合并后的整文件 SHA256
- `parts-SHA256SUMS`：上传分卷的 SHA256
- `xrpkg-0.1.0.xpkg`：xrpkg 0.1.0 包（可选）

## 合并与校验

GitHub Release 单附件上限为 2 GiB，因此镜像按 1900 MiB 切分。下载同一镜像的全部分卷后：

```bash
cat xros-kde.qcow2.part-* > xros-kde.qcow2
cat xros-kde.vdi.part-* > xros-kde.vdi

# 检查分卷
sha256sum -c parts-SHA256SUMS

# 检查合并后的整文件（只需要检查已下载的镜像）
sha256sum -c SHA256SUMS --ignore-missing
```

# 原始 ext4 磁盘镜像 xros-kde.img 不随 Release 上传；如需裸盘请由 qcow2 转换：
# qemu-img convert -O raw xros-kde.qcow2 xros-kde.img

## 启动

QEMU：

```bash
qemu-system-x86_64 \
  -enable-kvm -cpu host -m 4096 -smp 4 \
  -drive file=xros-kde.qcow2,if=virtio,format=qcow2 \
  -vga std \
  -netdev user,id=net0,hostfwd=tcp:127.0.0.1:2222-:22 \
  -device virtio-net-pci,netdev=net0
```

VirtualBox：新建 Arch Linux 64-bit VM，使用 BIOS、SATA、VMSVGA，挂载 `xros-kde.vdi`，内存建议 4 GiB。

默认账号：`xros / xros`，root：`root / xros`，`xros` 在 wheel 组且配置了免密 sudo。

**这是测试镜像**：含默认密码、固定 SSH host key 和预先写入的用户配置，请勿直接暴露到公网。
更完整的构建说明、PAM/xrpkg 限制和回滚方法见仓库 README。
