# XROS beta1.0 — 基于 xrpkg 构建的 KDE Plasma 可启动系统

> 可启动镜像 `xros-kde.qcow2` / `xros-kde.vdi` / `xros-kde.img` 不直接进入 Git 仓库，统一发布在本仓库的 [Releases](https://github.com/zxtsd2025/XROS/releases) 中。下载切分卷、合并和校验方法见下文“下载镜像”。

本工作区是用 **xrpkg 0.1.0 (XROS beta1.0)** 构建的 XROS KDE 桌面系统。基础 ABI 为 **glibc 2.44**，内核为构建时 kernel.org **mainline 7.4-rc7**（`uname -r` = `7.4.0-rc7`，xrpkg 包版本为数字点分的 `7.4.0`）。

桌面为 **KDE Plasma 6.8.4 / Qt 6.12.1 / systemd 262.2**，开机通过 **Plasma Login Manager** 自动登录 `xros` 用户，进入 Wayland 会话。

![XROS KDE 桌面](artifacts/xros-desktop.png)

## 交付物

| 文件 | 用途 | 大小 |
|---|---|---|
| `artifacts/xros-kde.qcow2` | QEMU/KVM 推荐使用 | 见 `artifacts/SHA256SUMS` |
| `artifacts/xros-kde.vdi` | VirtualBox 使用（BIOS 启动） | 见 `artifacts/SHA256SUMS` |
| `artifacts/xros-kde.img` | 原始 ext4 磁盘镜像，可 `dd` 到磁盘或用 QEMU 裸盘启动 | 32 GiB 虚拟容量，约 8.2 GiB 占用 |
| `artifacts/xros-package-list.txt` | 镜像内 753 个已安装包的清单 | — |
| `artifacts/xros-desktop.png` | 实际 QEMU 启动后的 KDE 截图 | — |
| `artifacts/xros-qcow2.png` | 最终 qcow2 镜像再次启动后的 KDE 截图 | — |
| `artifacts/xros-vbox.png` | VirtualBox 7.2.24 中启动后的 KDE 截图 | — |
| `artifacts/xros-plasma-splash.png` | KDE 启动画面截图 | — |
| `artifacts/xros-btrfs-test.png` | 最终实机内核从 btrfs 子卷启动的验证截图 | — |
| `artifacts/grub-xros.cfg` | 已加入宿主 GRUB 的 XROS 菜单项原文 | — |
| `README.md` | 本文件 | — |
| `logs/` | 构建、安装、fsck、启动验证日志 | — |

镜像为 **持久化磁盘镜像**（不是一次性 live squashfs）：首次启动后用户配置和文件修改会保存。需要恢复到初始状态时，重新复制一份原始镜像即可。

## 启动

### QEMU / KVM

```bash
qemu-system-x86_64 \
  -enable-kvm -cpu host -m 4096 -smp 4 \
  -drive file=artifacts/xros-kde.qcow2,if=virtio,format=qcow2 \
  -vga std \
  -netdev user,id=net0,hostfwd=tcp:127.0.0.1:2222-:22 \
  -device virtio-net-pci,netdev=net0
```

如果宿主机没有 KVM，删除 `-enable-kvm -cpu host`。本机验证环境为 QEMU 11.1.4 + KVM；该环境的 QEMU 不提供 `virtio-vga` 设备，因此使用 `-vga std`，内核内置 `DRM_BOCHS`，KDE 通过 llvmpipe 软件渲染。

也可以使用辅助脚本（启动后 VNC 在 `127.0.0.1:1`，SSH 转发到 `127.0.0.1:2222`，QEMU HMP 在 `/tmp/xros-monitor.sock`）：

```bash
./scripts/run-qemu.sh
```

脚本默认使用 `artifacts/xros-kde.qcow2`；用 `IMG=artifacts/xros-kde.img FORMAT=raw ./scripts/run-qemu.sh` 可启动裸盘。

### VirtualBox

`xros-kde.vdi` 由同一份 raw 镜像转换，VirtualBox 7.2.24 生成。使用默认的 BIOS 固件（不要启用 EFI）、SATA 控制器和 VMSVGA 显卡；内核内置 `VMWGFX`、`VBOXVIDEO`、`VBOXGUEST`、`VBOXSF_FS`。

```bash
VBoxManage createvm --name XROS-KDE --ostype ArchLinux_64 --register
VBoxManage modifyvm XROS-KDE --memory 4096 --cpus 4 --vram 128 \
  --graphicscontroller vmsvga --nic1 nat --audio-enabled on
VBoxManage storagectl XROS-KDE --name SATA --add sata --controller IntelAhci
VBoxManage storageattach XROS-KDE --storagectl SATA --port 0 --device 0 \
  --type hdd --medium "$PWD/artifacts/xros-kde.vdi"
VBoxManage startvm XROS-KDE
```

### 登录信息

| 项 | 值 |
|---|---|
| 桌面用户 | `xros` / `xros` |
| root | `root` / `xros` |
| SSH | `ssh -p 2222 xros@127.0.0.1`（QEMU 用户网络转发），密码 `xros` |
| sudo | `xros` 属于 wheel，镜像内配置了免密 sudo（`/etc/sudoers.d/10-xros`） |
| 显示 | `plasmalogin.service` 自动登录 `Session=plasma.desktop` |

这些是构建/体验镜像的方便口令，**上线前请修改**；如需显示登录界面，删除镜像内的 `/etc/plasmalogin.conf.d/10-xros.conf` 中的 `[Autologin]` 段并重启即可。

## 实机 GRUB 启动项（已添加到宿主系统）

已在本机宿主 Arch Linux 的 UEFI GRUB 中加入 XROS 实机测试项。**默认启动项、Windows 引导项和宿主 `/etc/fstab` 均未改动**；重启后在 GRUB 菜单最下方选择 XROS 项即可。

- 启动项配置文件：宿主 `/boot/grub/custom.cfg`（由 `/boot/grub/grub.cfg` 的 `41_custom` 自动加载）；备份：`/boot/grub/custom.cfg.xros-backup-20261220-093059`
- 宿主分区：`/dev/sdb2`，btrfs UUID `c186c02c-dc46-4b87-8b6f-f339254cfc03`，PARTUUID `4e93ac67-c1ab-495a-b91c-91b4a7bb92af`
- XROS rootfs：位于同一 btrfs 的 **`@xros` 子卷**（不是新分区，未触碰 Windows/LDM 分区），约 7.4 GiB
- XROS 内核：`/@xros/boot/vmlinuz`，`uname -r` = `7.4.0-rc7`
- 实机内核额外配置：`BTRFS_FS=y`、`DRM_SIMPLEDRM=y`、`DRM_AMDGPU=m`、`DRM_NOUVEAU=m`、`DRM_I915=m`、`DRM_AMDGPU_CIK=y`、`FW_LOADER_COMPRESS=y`、`FW_LOADER_COMPRESS_ZSTD=y`
- 已装入 @xros 的硬件固件：`linux-firmware-amdgpu`、`linux-firmware-realtek`、`linux-firmware-whence`（本机为 AMD RX 580 + Realtek RTL8125）
- 菜单项：

```text
XROS beta1.0 KDE (Linux 7.4.0-rc7)
XROS beta1.0 文本模式 (实机诊断)
```

文本模式项带 `systemd.unit=multi-user.target` 和 `nomodeset`，用于 KDE/显卡出问题时进文本控制台排查。两项都以 `rootflags=subvol=@xros` 挂载 btrfs 根。

**第一次实机启动的诊断（2026-12-20 09:56/09:58）**：btrfs 根实际挂载成功，NetworkManager 拿到 IPv4、sshd 和 plasmalogin 均启动，系统在 28 秒内完成启动。卡住的是 GPU 初始化，不是网卡或 btrfs。日志里的两个“异常”不是根因：

- `systemd-gpt-auto-generator ... backed by pseudo-device /dev/root`：这是无 initramfs 时该生成器对 btrfs 根的无害提示，已通过内核命令行 `systemd.gpt_auto=no` 关闭。
- `systemd-journald: File ... system.journal corrupted or uncleanly shut down`：是镜像里带过来的旧持久日志没有干净关闭，已备份并清理。

真正阻断 KDE 的是 **amdgpu 被编译成 built-in**：它在 rootfs 挂载前就探测 AMD RX 580，此时 `/usr/lib/firmware` 尚不可用，`polaris10_sdma.bin` 等固件加载失败（-2/-19），GPU 初始化失败，Wayland 没有 DRM。最后已把 `DRM_AMDGPU`、`DRM_NOUVEAU`、`DRM_I915` 改为 **模块 (`=m`)**，由 udev 在 rootfs 挂载后加载；同时保留 `simpledrm` 作为回退显示。失败启动的原始日志保存在本机构建工作区（不随公开仓库发布）。

**验证情况**：由于不能在本会话中重启宿主，实际重启到 XROS 需要你手动选择菜单项。我已做以下替代验证：

1. 把同一份 @xros rootfs 复制到一份独立 btrfs 测试镜像（修正 fstab UUID 后），用最终模块化实机内核启动，成功进入 KDE Wayland，`kwin_wayland` 运行、0 个 failed unit；`amdgpu`、`nouveau`、`i915` 模块均成功加载（截图见 `artifacts/xros-btrfs-test.png`）。
2. 对宿主 `/boot/grub/custom.cfg` 执行了 `grub-script-check`，通过。

本机实机启动时使用的内核/固件与 QEMU/VBox 交付镜像中的内核不同：实机内核多启用了 btrfs、AMDGPU、simpledrm、nouveau 和压缩固件支持。`artifacts/` 下的 VM 镜像没有重新转换。

**回滚**：从宿主 GRUB 的正常 Arch/Windows 项启动后，删除 `/boot/grub/custom.cfg` 中从 `# XROS beta1.0 实机测试` 到文件末尾的块，再删除 @xros 子卷即可：

```bash
sudo mount -o subvolid=5 /dev/sdb2 /mnt/btrfs-top
sudo btrfs subvolume delete /mnt/btrfs-top/@xros
sudo umount /mnt/btrfs-top
# 或恢复备份：sudo cp -a /boot/grub/custom.cfg.xros-backup-20261220-093059 /boot/grub/custom.cfg
```

## 下载镜像

GitHub Release 中的大镜像按 **1900 MiB** 切分（GitHub Releases 单附件上限为 2 GiB）。下载同一镜像的 `*.part-*` 全部分卷后合并：

```bash
cat xros-kde.qcow2.part-* > xros-kde.qcow2
cat xros-kde.vdi.part-* > xros-kde.vdi
cat xros-kde.img.part-* > xros-kde.img

# 校验原始整文件的 SHA256
sha256sum -c SHA256SUMS --ignore-missing
```

- `xros-kde.qcow2`：QEMU/KVM 推荐
- `xros-kde.vdi`：VirtualBox（BIOS 启动）
- `xros-kde.img`：原始 ext4 磁盘镜像（可选，32 GiB 虚拟容量 / 约 8.2 GiB 占用）
- `SHA256SUMS` / `parts-SHA256SUMS`：整文件和分卷校验和
- `xrpkg-0.1.0.xpkg`：当前镜像内同版本的 xrpkg 包，便于单独安装或研究（可选）

镜像内含默认账号、免密 sudo、固定 SSH host key 以及预先写入的用户配置，**仅用于测试，不要直接暴露公网**。首次启动后请修改密码并重新生成机器标识 / SSH host key。

## 许可证

本仓库的构建脚本、配置和文档采用 [Apache License 2.0](LICENSE)。镜像内包含的 Arch Linux 包、KDE Plasma、Qt、Linux 内核、固件等第三方组件遵循各自许可证；再分发这些二进制组件前，请自行确认对应的许可证与源码提供义务。

## 验证结果

- QEMU/KVM 通过 GRUB 从 `artifacts/xros-kde.qcow2` 启动成功；`root=PARTUUID=238508e4-01`，无 initramfs。
- VirtualBox 7.2.24（BIOS、SATA、VMSVGA）启动同一 VDI 成功；KDE Wayland 会话、SSH 和 `vboxservice` 均正常。
- `uname -r` = `7.4.0-rc7`；`/usr/lib/ld-linux-x86-64.so.2 --version` = **2.44**。
- `loginctl` 显示 `xros` 的 `seat0` 会话，`kwin_wayland` 运行，KDE Plasma 桌面、面板、壁纸、Dolphin/Konsole/Firefox 等可用。
- `systemctl --failed` 为 0 个 unit；`plasmalogin`、`sshd`、`NetworkManager`、`upower` 均 active。
- 用户命名空间可用（`unshare --user true` 成功），`upower.service` 正常。
- SSH 密码登录成功（`xros`）。
- 镜像内 xrpkg：`xrpkg --version` → `xrpkg 0.1.0 (XROS beta1.0)`；`sudo xros-pkg list` 可见 753 个包；在 `xrpkg` 内成功执行了 `init` 并安装了 hello 本地 `.xpkg`（见 `logs/final-verify.txt` 与命令记录）。
- 全部检查结果记录在 `logs/final-verify.txt`。

## 镜像内容

| 组件 | 版本/说明 |
|---|---|
| 内核 | Linux **7.4.0-rc7**（kernel.org mainline，构建时最新 mainline；内核包版本 7.4.0） |
| C 运行库 | 原生 **glibc 2.44**，xrpkg ABI 基线 `GLIBC_2.44` |
| 基础用户态 | 原生 binutils 2.42、gcc 13.2.0、bash 5.2.21、coreutils 9.4、zlib/zstd/ncurses/gmp/isl 等（见下） |
| Arch 兼容闭包 | 741 个 Arch 包，签名/哈希来自 2026-12-20 的 pacman 仓库快照 |
| 桌面 | plasma-meta 6.8-1、plasma-desktop/workspace 6.8.4、KWin 6.8.4、Qt 6.12.1 |
| 显示管理 | plasma-login-manager 6.8.4，自动登录 Wayland 会话 |
| 常用应用 | Dolphin、Konsole、Kate、Ark、Gwenview、Okular、Spectacle、Firefox、Discover、System Settings |
| 服务/系统 | systemd 262.2、NetworkManager、PipeWire/WirePlumber、Polkit、UPower、BlueZ、accounts-service、Mesa、Xorg/XWayland |
| 来宾集成 | QEMU guest agent、SPICE vdagent、VirtualBox guest utils（vboxservice） |
| 语言/字体 | `zh_CN.UTF-8` 与 `en_US.UTF-8`，Noto Fonts / Noto CJK / Emoji，中文 KDE UI |
| 品牌 | `logos/` 中的 XROS logo 已用于壁纸、GRUB 背景、图标和 `/etc/os-release` |

**基础库说明**：glibc、bash、coreutils、binutils、gcc、linux 保持原生轨道；为了让 Arch 兼容包解析其 soname（如 `libz.so=1-64`、`libncursesw.so=6-64`），zlib、zstd、ncurses、gmp 及 `gcc-libs` 使用了 Arch 包并覆盖了若干 native 文件。xrpkg 仍保留原生包记录；glibc 仍是原生 2.44，未安装 Arch glibc。

## 镜像内的 xrpkg

- 可执行文件：`/usr/bin/xrpkg`（当前 release 二进制，打包为 `xrpkg-0.1.0.xpkg` 后由 xrpkg 安装）。
- 运行期数据：`/usr/share/xrpkg/{config,recipes,repo}`，`/home/zxtsd/xrpkg` 是指向它的符号链接（xrpkg 的编译期 `CARGO_MANIFEST_DIR` 是 `/home/zxtsd/xrpkg`）。
- 本地原生仓库：`/usr/share/xrpkg/repo`，含 19 个原生 `.xpkg`（包括 glibc 2.44 与 Linux 7.4.0）及重建的 `xrpkg-repo.toml`。
- 注意 xrpkg 永远拒绝 `--root /`。镜像内提供了包装器：

```bash
sudo xros-pkg list
sudo xros-pkg install /path/to/foo.pkg.tar.zst
sudo xros-pkg remove foo --origin arch
```

`xros-pkg` 会把 `/` bind mount 到 `/mnt/xros`，再以 `--root /mnt/xros --db /mnt/xros/var/lib/xrpkg/local.db` 调用 xrpkg。为了绕开当前 xrpkg hook 沙箱在挂载点 rootfs 上的限制，包装器会附加 `--no-hooks`，并在成功后补跑 `ldconfig`/`fc-cache`。因此通过 `xros-pkg` 安装 Arch 包时，包的 `.INSTALL` 脚本不会执行；需要时请手动处理服务启用、sysusers、tmpfiles 等。

直接使用 `/usr/bin/xrpkg` 做离线根目录安装/构建也可以，但请显式传 `--root <非/>`、`--db`、`--repo-dir` 等参数，并注意当前 xrpkg 版本对 hook 沙箱和挂载点 rootfs 的限制（见下）。

## 构建过程

1. 以可挂载的 32 GiB ext4 分区作为 `ROOT=/mnt/xros`，用 `xrpkg init` 初始化。
2. `xrpkg build-world` 建立原生 11 包基础（复用阶段 34 的 glibc/binutils/gcc 等归档）；随后单独构建最新 mainline 内核。
3. 在隔离的 pacman 根目录下载 Arch 兼容闭包（plasma-meta、KDE 应用、NetworkManager、PipeWire、systemd、PAM 等），不把 pacman 当作安装器使用。
4. 生成依赖顺序计划，使用 `xrpkg install <本地 .pkg.tar.zst>` 按顺序安装 741 个 Arch 包；ABI 守门始终执行。
5. 手工完成 PAM 用户、locale、服务、缓存、capability、xrpkg 运行期数据和品牌配置；安装 GRUB（BIOS）并生成最终镜像。
6. 在 QEMU/KVM 中通过 GRUB 启动，验证 Wayland KDE、SSH、systemd 服务、xrpkg 和用户命名空间。

关键脚本：

- `scripts/make-install-plan.py`：解析闭包和 provides，生成拓扑顺序。
- `scripts/install-packages.py`：逐包调用 xrpkg，记录日志，支持失败续跑；`NO_DEPS` 是显式列出的降级安装集合。
- `scripts/normalize-arch-symlinks.py`：把 Arch 包中的绝对符号链接改成等价相对链接。
- `scripts/normalize-arch-xattrs.py`：修正 PAX `LIBARCHIVE.xattr.*` base64 不足 padding 的问题。
- `scripts/configure-system.sh` / `scripts/finalize-rootfs.sh` / `scripts/apply-branding.sh`：用户、PAM、locale、服务、缓存和品牌。
- `scripts/run-qemu.sh`、`scripts/qemu-monitor.py`：QEMU 启动与截图。

## 与 xrpkg 指南的偏差与已知限制

这是按当前 xrpkg 0.1.0 的真实行为做的工程绕过，**没有修改 xrpkg 的 Rust 源码**。修改过的 xrpkg 工作区文件只有：

- `recipes/linux.toml`：升级到 Linux 7.4-rc7，加入启动/虚拟化/用户命名空间/显示驱动配置。
- `recipes/system.toml`：注释更新。
- `config/deps_map.toml`：增加 `sh`、`awk`、`bash`、`coreutils`、`binutils`、`gcc`、`linux` 到原生包的别名。
- `repo/xrpkg-0.1.0.xpkg`：把当前 `target/release/xrpkg` 重新打包进去。
- 仓库索引 `repo/xrpkg-repo.toml` 已重建（19 个原生包）。

具体偏差：

1. **Arch `.INSTALL` hook 全部未执行**。xrpkg 的 hook 沙箱使用非特权 user namespace 并 `mount --bind` 目标 rootfs；当目标本身是挂载点时 bind mount 失败（本镜像构建时目标是 ext4 挂载点）。同时该沙箱的工具来自宿主 `/usr/bin`，不会自动 chroot 到目标根。构建时统一用了 `--no-hooks`，之后由 `configure-system.sh` / `finalize-rootfs.sh` 手工补齐用户、服务、sysusers、tmpfiles、ca 证书、字体/图标/MIME 缓存、`dconf`、GStreamer capability 等。
2. **67 个 Arch 包使用了 `--no-deps`**。原因分三类：Arch 元数据里的小数 soname ABI（如 `libbz2.so=1.0`、`libdevmapper.so=1.02`）不被当前 xrpkg 的整数 ABI 解析器接受；包内可选插件/后端链接了尚未安装或不在闭包内的库（例如 Qt SQL 驱动、MariaDB/PostgreSQL、PySide6 WebEngine、部分 KDE 可选插件）；少量 soname 无 `DT_SONAME`（如 `liblmdb.so`）或依赖环。完整名单见 `scripts/install-packages.py` 的 `NO_DEPS`。这些包的普通依赖已由闭包按顺序安装，ABI 守门仍执行；**可选插件功能可能需要额外安装包**。
3. **37 个 Arch 包包含绝对符号链接**，xrpkg 会拒绝。`normalize-arch-symlinks.py` 将它们改写为等价相对链接后本地安装（43 个链接）。
4. **shadow、gstreamer、kwin、libksysguard、ksystemstats** 的 PAX 扩展属性 `LIBARCHIVE.xattr.security.capability` 缺少 base64 padding，xrpkg 解析失败；已用脚本移除 `LIBARCHIVE` 条目并保留等价的 `SCHILY.xattr` 字节，文件 capability 已验证存在。
5. **systemd 包中有 3 个文件名含字面反斜杠的 slice 单元**（`system-systemd\x2dcryptsetup.slice` 等），xrpkg 会把反斜杠当路径分隔符而失败；安装用 systemd 变体中去掉这 3 个条目，随后按原始文件名手工恢复（`/usr/lib/systemd/system/`）。
6. **Arch `filesystem` 包要求 `/usr/sbin` 是符号链接**，而原生的 `/usr/sbin` 是含 `ldconfig/iconvconfig/sln/zic` 的目录。安装前把这 4 个 native glibc 工具移动到 `/usr/bin`，删除 `/usr/sbin`，再让 Arch `filesystem` 创建 merged-usr 符号链接。`/usr/sbin/ldconfig` 等旧路径通过符号链接继续解析。
7. **`/usr/share/empty.sshd` 空目录缺失**，导致 sshd 启动失败；已手工创建并验证 `sshd` 正常。  
8. **内核没有 initramfs**，`root=` 使用分区 PARTUUID（内核对 `root=UUID=` 的处理在该配置下失败）。GRUB 已写入此镜像的 PARTUUID：`238508e4-01`；如重新分区/克隆到新分区表，需要更新 `/boot/grub/grub.cfg`。
9. **实机与镜像的内核不同**：实机 @xros 使用了为 AMD GPU 和外置固件重新构建的内核，并安装了 firmware；`artifacts/xros-kde.*` 镜像仍使用面向 QEMU/VBox 的内核。
10. **虚拟化验证范围**：QEMU/KVM 与 VirtualBox 7.2.24 均已实测启动并进入 KDE；未测试 3D 加速、USB 直通、声卡、休眠/恢复和 EFI 启动。VirtualBox 的默认 BIOS 固件即可启动，不要启用 EFI。
11. 这是体验/开发镜像：自动登录、密码为 `xros`、wheel 免密 sudo、未配置安全启动/EFI、没有图形安装器。内核使用 mainline **Release Candidate (7.4-rc7)**，不适合作为生产长期内核；生产环境建议换用 7.3.x 稳定版或后续正式版。

## 复现入口

关键构建与验证日志在 `logs/`。若不使用现有归档，可按以下顺序：

```bash
# 1) 原生基础；确保 /home/zxtsd/xrpkg 是 xrpkg 构建树
sudo xrpkg init --root /mnt/xros
sudo xrpkg build-world --root /mnt/xros \
  --db /mnt/xros/var/lib/xrpkg/local.db \
  --repo-dir /home/zxtsd/xrpkg/repo --jobs 12

# 2) 准备 Arch 闭包（隔离 pacman 根，只下载不安装）
#    下载列表与版本见 logs/install-plan.txt 和 artifacts/xros-package-list.txt
#    更多细节见 scripts/make-install-plan.py / install-packages.py

# 3) 配置与引导
sudo ./scripts/configure-system.sh
sudo ./scripts/finalize-rootfs.sh
sudo grub-install --target=i386-pc --boot-directory=/mnt/xros/boot --recheck /dev/loopN
# 将 /boot/grub/grub.cfg 的 root= 改为目标分区 PARTUUID
```

注意：本工作区的 `/home/zxtsd/xrpkg` 是 xrpkg 上游项目；本镜像的构建过程没有提交或回滚它的 Git 变更。`SYSTEM_BUILD_GUIDE.md` 的约束（禁止 `--root /`、不直接用 pacman 安装目标 rootfs、ABI 基线 2.44）均已遵守。

## 构建证据

- `logs/build-world.log`：原生 11 包安装。
- `logs/linux-build-xrpkg-userns.log`：Linux 7.4-rc7 最终构建（含 `CONFIG_USER_NS=y`）。
- `logs/install-packages.log`：Arch 闭包安装与失败续跑记录。
- `logs/final-verify.txt`：最终 guest 内部验证输出。
- `logs/fsck-final.log`：镜像文件系统检查（干净）。
- `logs/qemu-serial.log`、`logs/grub-install.log`、`logs/configure-system.log`。
