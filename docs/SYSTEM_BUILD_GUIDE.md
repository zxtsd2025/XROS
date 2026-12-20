# xrpkg 系统构建使用说明（给 LLM）

> 读者：负责构建 XROS rootfs 的 LLM/agent。
> 目标：用 xrpkg 在**挂载的目标分区**上完成原生 rootfs、兼容轨道包安装和图形系统（XFCE/KDE）准备。
> 本文以当前阶段 34 的 xrpkg 为准（glibc 2.44、Linux 7.1.8、原生配方可由 `recipes/` 重建、仓库索引 v2）。

---

## 0. 先记住的结论

1. **`--root /` 永远不允许**。xrpkg 会拒绝宿主根目录及 `/./`、`//` 等别名。先把目标分区挂载到挂载点，例如 `/mnt/xros`，再传 `--root /mnt/xros`。
2. **`xrpkg init` 和 `xrpkg build-world` 是两步**。`build-world` 不会自动执行 `init`；不先 `init` 就没有 `/etc/passwd`、`/etc/hosts`、`/bin` 等基础文件和符号链接。
3. **`build-world` 只构建/安装 `recipes/system.toml` 的 11 个原生包**（glibc 2.44、binutils 2.42、gcc 13.2.0、zlib、gmp、isl、zstd、ncurses、bash、coreutils、linux 7.1.8），它不是“完整 XROS 可启动系统”：没有 systemd/引导器/`/etc/fstab`/设备节点，也不能替代 Arch 兼容包安装。
4. **原生仓库构建和兼容仓库是两套流程**：
   - 原生 `.xpkg`：`build-world`、`--build`、`repo-add`、`build-world` 直接安装；
   - Arch/Deb/RPM：`sync`/`install <name>`/`install ./file.deb|rpm|pkg.tar.zst`，走兼容轨道。
5. **Arch 仓库安装不会自动递归安装依赖闭包**。`xrpkg install <arch-pkg>` 只下载并安装指定包；依赖预检和 `DT_NEEDED` 闭包校验要求依赖已经由已安装包/native 提供。必须先按依赖顺序安装闭包，或者只对已经准备好的闭包使用 `--no-deps`。
6. **Arch 仓库目前只同步 `core.db`**。KDE/Qt6/KF6/Plasma/Mesa/NetworkManager/PipeWire 等绝大多数在 `extra`，当前 `xrpkg sync` 拿不到；要么先做 extra 多仓库/闭包支持，要么离线下载 extra 包后用本地 `.pkg.tar.zst` 安装。
7. **PAM 必须单独验证**。`xrpkg init` 不创建 `/etc/shadow`、`/etc/gshadow`、`/etc/shells`、`/etc/pam.d`；只安装 XFCE 的手工闭包很容易漏掉 Arch 的 `filesystem`、`pambase`、`libxcrypt` 等，导致 SDDM/锁屏/polkit 认证失败。
8. **不要猜命令参数**。先运行 `xrpkg --help`；每条命令都显式传 `--root`、`--db`，最好也显式传 `--repo-dir`、`--config`、`--mirrors`、`--cache`。

---

## 1. 给 LLM 的短版系统提示词

```text
你负责在已挂载的目标分区上构建 XROS rootfs。
工作区默认约定：ROOT=/mnt/xros，DB=$ROOT/var/lib/xrpkg/local.db。
xrpkg 二进制：/home/zxtsd/xrpkg/target/release/xrpkg；包仓库：/home/zxtsd/xrpkg/repo。
先读 /home/zxtsd/xrpkg/AGENTS.md、README.md、PROGRESS.md 和本说明；用 xrpkg --help 确认当前命令。
铁律：
- 禁止 --root /、/./、//；只允许挂载后的目标根目录。
- 不格式化、不分区、不直接写 /dev/nvme*、不改宿主 /etc。
- 不执行 git reset/checkout/clean，不执行 cargo clean，不删 target/release。
- 不自动生成、覆盖或删除 GPG 密钥。
- 不默认开 --no-deps、--allow-cross-ecosystem-*、--no-native-baseline；确实要用时说明原因和影响。
- 不把 Arch 包用 pacman 直接装进目标 Rootfs；目标 Rootfs 的安装必须经过 xrpkg。
- 每条命令保存退出码和输出；失败先读日志/错误，不要盲目重试。
工作顺序：init -> 验证挂载与基础文件 -> build-world（原生）-> 兼容轨道闭包 -> PAM/登录验证 -> 图形/服务配置。
不能确定挂载点、目标分区、GPG key 或是否允许改 xrpkg 源码时，停下来询问使用者，不要自行操作。
```

---

## 2. 环境与路径

默认环境：Arch Linux x86_64，Rust 1.100，仓库 `/home/zxtsd/xrpkg`。如果 xrpkg 二进制不存在或需要确认版本：

```sh
cd /home/zxtsd/xrpkg
cargo build --release --locked
target/release/xrpkg --version
target/release/xrpkg --help
```

- 不要在系统构建工作区里执行 `cargo clean`；`target/debug` 可能很大，但删掉 `target/release` 会丢失二进制。
- 默认 rootfs 是 `/var/tmp/xrpkg-rootfs`，默认 DB 是构建目录的 `var/lib/xrpkg/local.db`；**构建真实系统时永远显式传 `--root` 和 `--db`**，避免装错目标。
- 构建 rootfs 的安装通常需要 root 权限（属主、xattr、capability、设备节点）。编译可以在普通用户下跑，真正写入目标 Rootfs 时用 root/sudo，但不要让 xrpkg 碰宿主 `/`。
- 目标分区需要由使用者先挂载；LLM 不要自行分区/格式化未知设备。假设：

```sh
ROOT=/mnt/xros
DB=$ROOT/var/lib/xrpkg/local.db
XRPKG=/home/zxtsd/xrpkg/target/release/xrpkg
REPO=/home/zxtsd/xrpkg/repo
```

- 挂载后先确认：

```sh
findmnt "$ROOT"
```

- 构建日志在 `~/.cache/xrpkg/logs/`（如 `glibc-build.log`、`glibc-package.log`、`linux-build.log`、`build-world.log`）；下载缓存在 `~/.cache/xrpkg/downloads`；构建临时目录在 `/var/tmp`，可用 `XRPKG_BUILD_TMP` 改写。

---

## 3. 最小原生 rootfs（11 个包）

### 3.1 初始化

```sh
sudo "$XRPKG" init --root "$ROOT"
```

会创建：`/etc/passwd`、`/etc/group`、`/etc/hosts`、`/etc/resolv.conf`、`/etc/nsswitch.conf`、`/etc/ld.so.conf`，以及 `/bin`、`/sbin`、`/lib`、`/lib64` 符号链接和基础目录。

注意：`init` **不会**创建 `/etc/shadow`、`/etc/gshadow`、`/etc/shells`、`/etc/pam.d`、`/etc/fstab`、设备节点；后续兼容轨道/PAM 章节要处理。

### 3.2 构建并安装原生系统

```sh
sudo "$XRPKG" build-world \
  --root "$ROOT" \
  --db "$DB" \
  --repo-dir "$REPO" \
  --jobs 8
```

行为与注意：

- 按 `recipes/system.toml` 顺序串行处理 11 个包：`glibc`、`binutils`、`gcc`、`zlib`、`gmp`、`isl`、`zstd`、`ncurses`、`bash`、`coreutils`、`linux`。
- 如果 `repo/<name>-<version>.xpkg` 已存在，会**跳过构建并复用归档**；不存在时才从配方源码构建。阶段 34 的临时 Rootfs 运行结果是 11 个包全部复用归档并安装成功；glibc 2.44 的 loader 输出 2.44，Linux 7.1.8 包含 `boot/bzImage` 和 `usr/lib/modules/7.1.8`。
- `--jobs <n>` 只传给每个构建的 `MAKEFLAGS`，不是并发构建多个包。
- `--no-sandbox` 仅用于调试；正常构建使用默认沙箱。`--no-hooks` 会跳过生命周期 hooks 和缓存触发器，非必要时不要用。
- `build-world` **不执行 `init`，不更新 `repo/xrpkg-repo.toml` 索引**；构建出新版本后需要 `repo-add` 更新仓库索引（见下一节）。
- 若构建失败，先看 `~/.cache/xrpkg/logs/build-world.log` 和对应包日志。内核 7.1.8 构建需要宿主的 `bc`（阶段 34 已在 Arch 宿主安装 `bc 1.08.2`）。
- 只构建单个原生包并安装：

```sh
sudo "$XRPKG" --build recipes/glibc.toml \
  --root "$ROOT" --db "$DB" --jobs 8
```

`--build` 是“构建并安装单个配方”；`build-world` 是整套清单编排。

### 3.3 验证

```sh
sudo "$XRPKG" list --root "$ROOT" --db "$DB"
ls -l "$ROOT/usr/lib/ld-linux-x86-64.so.2"
"$ROOT/usr/lib/ld-linux-x86-64.so.2" --version
find "$ROOT/usr/lib/modules" -maxdepth 1 -type d
```

- 在 rootfs 里 chroot 之前，需要挂载/准备 `/proc`、`/sys`、`/dev`；`init` 不创建设备节点。最小 LFS 任务通常需要：
  ```sh
  sudo mount --bind /dev "$ROOT/dev"
  sudo mount -t proc proc "$ROOT/proc"
  sudo mount -t sysfs sysfs "$ROOT/sys"
  ```
  退出 chroot 后卸载。更严格的隔离可用 `unshare`，但不要在目标 Rootfs 上随意建宿主持久挂载。
- 这个 11 包 rootfs 是**最小 LFS 根**，不是可启动 XROS：没有 systemd/init、引导器、`/etc/fstab`、引导配置、网络配置和用户账号。XROS 实机启动 7.1.8 仍要另外准备。

---

## 4. 原生仓库、签名与安装

### 4.1 添加到本地仓库

```sh
"$XRPKG" repo-add "$REPO" /path/to/foo-1.0.xpkg
```

- `repo-add` 会复制 `.xpkg` 到仓库、计算 SHA256、更新 v2 `xrpkg-repo.toml`。
- 如果仓库有旧 v1 索引，`repo-add` 会保留原生条目、丢弃 v1 Arch 条目并警告；Arch 条目需要重新 `sync`。
- `--key <KEY_ID>` 会同时给包和索引生成 detached `.sig`；不要在没有使用者授权时生成/使用新的 GPG key。

### 4.2 签名与 update

仓库配置示例（路径要按工作区实际位置改）：

```toml
keyring = "/etc/xrpkg/trusted.gpg"

[[repos]]
name = "local"
url = "file:///home/zxtsd/xrpkg/repo"
```

```sh
"$XRPKG" repo-sign <KEY_ID> "$REPO/xrpkg-repo.toml"
"$XRPKG" update --config <repos.toml> --cache <cache-dir>
"$XRPKG" install <package> --root "$ROOT" --db "$DB" \
  --config <repos.toml> --cache <cache-dir>
```

- `update` 校验 `xrpkg-repo.toml.sig`；`install` 校验包 `.xpkg.sig`。签名缺失/错误/不在 keyring 都会被拒绝。
- `file://` 仓库也需要可读的 keyring 和签名；本地直接安装 `.xpkg` 不需要仓库签名：
  ```sh
  sudo "$XRPKG" install /path/to/foo-1.0.xpkg --root "$ROOT" --db "$DB"
  ```
- `xrpkg search <keyword>` 查的是缓存索引；先 `update`/`sync`。
- `xrpkg clean` 只保留当前已安装版本和当前索引最新版本，删除其他缓存包/签名，慎用。

---

## 5. Arch 兼容轨道（core）

### 5.1 同步 core

```sh
cd /home/zxtsd/xrpkg
"$XRPKG" sync --all --jobs 4
# 或："$XRPKG" sync tuna --jobs 4
# 或："$XRPKG" sync <url> --jobs 4
```

- 当前 `sync` 只读取镜像目录下的 `core.db`；`config/mirrors.toml` 也只配了 core。
- `sync` 会下载 `core.db`、解析 `%DEPENDS%`/`%PROVIDES%`、并发下载 `.pkg.tar.zst`、校验 SHA256、运行 GLIBC 2.44 ABI 守门、写 v2 仓库索引。
- 输出中关注 `skipped_dependencies`、`skipped_abi`、`failed`；ABI 高于 2.44 的包会被拒绝。
- 同步后仍走现有签名流程：

```sh
"$XRPKG" repo-sign <KEY_ID> "$REPO/xrpkg-repo.toml"
"$XRPKG" update --config <repos.toml> --cache <cache-dir>
```

- 仓库索引 `format = 1` 已被移除；`update`/`install` 会报“v1 仓库索引已移除，请重新运行 xrpkg sync”。`sync` 用覆盖式重建，删除的 Arch 包和旧 provides 不会残留。

### 5.2 安装一个 Arch 包

```sh
sudo "$XRPKG" install acl --root "$ROOT" --db "$DB" \
  --config <repos.toml> --cache <cache-dir>
```

- 默认原生 `.xpkg` 优先；同名要强制 Arch 用 `--prefer-arch`。
- **重要：它只安装你点名的那个包，不会递归下载/安装 `core` 依赖闭包。** 依赖预检可能用仓库 provides 通过，但 `DT_NEEDED` 闭包只检查本包和已安装包；缺运行库会失败。
- 因此复杂包（systemd、NetworkManager、KDE 等）必须先按依赖顺序把闭包装进 rootfs，或者先构建离线闭包。不要看到 `Dependency preflight passed` 就认为依赖已安装——它只表示能在当前/仓库 provides 中解析到提供者。
- `--no-deps` 只跳过依赖预检和 `DT_NEEDED` 闭包；**ABI 守门仍然执行**。只在闭包已完整预装、或你明确知道只装数据包时使用，并在报告中说明。
- 本地 `.pkg.tar.zst` 安装同样走兼容轨道，但本地路径没有仓库 provides 索引，依赖必须已安装：

```sh
sudo "$XRPKG" install ./foo.pkg.tar.zst --root "$ROOT" --db "$DB"
```

### 5.3 图形系统：XFCE 与 KDE

- **XFCE**：此前实机验证过可行；它依赖 Arch core 的 systemd、NetworkManager、util-linux、Xorg/X11 等兼容包，具体步骤以已有工作区的闭包记录为准。
- **KDE Plasma**：
  - `plasma-meta`/`plasma-desktop`、Qt6、KF6、KDE 大部分依赖、`mesa`、`libglvnd`、`NetworkManager`、`polkit`、`pipewire`/`wireplumber`、字体、`sddm`/`plasma-login-manager` 等都在 **extra**。
  - 当前 `xrpkg sync` **不会同步 extra.db**；`core.db` 里没有这些包。不要执行 `xrpkg install plasma-meta` 假设它会自动找到包。
  - 两条可选路线：
    - A. 先扩展 xrpkg（开发任务）：支持 extra 多仓库、把 extra 的 `depends_raw`/`provides` 进 v2 索引，并实现 Arch 依赖闭包的计划/下载/安装。不要在系统构建工作区里未经授权改 xrpkg 源码。
    - B. 离线准备：在 Arch 宿主或临时容器里用 `pacman -Sw --noconfirm ...` 只下载包和依赖到独立目录（不要用 pacman 直接安装到目标 Rootfs），按依赖顺序用 `xrpkg install ./xxx.pkg.tar.zst` 安装。需要自己处理闭包顺序和缺失的 provides/文件路径依赖；KDE 闭包很大，务必记录版本和来源。
  - 基础服务：`systemd`（已由 XFCE 基础栈提供）、`dbus`、`polkit`、`NetworkManager`、`pipewire`/`wireplumber`（或 pulseaudio）、`udisks2`、`upower`、`bluez`、`accountsservice`、`mesa`、`libglvnd`、X11/Wayland、字体（`noto-fonts`、`noto-fonts-cjk` 等）。
  - 显示管理器：`sddm` 或 `plasma-login-manager`（二选一，按实际包）；`kscreenlocker`、`kwallet-pam`、`polkit-kde-agent`、`xdg-desktop-portal-kde`、`plasma-nm`、`plasma-pa`、`powerdevil` 等按需要补。
  - Plasma 6 默认 Wayland；如 Wayland/DRM 环境不完整，优先用 X11 会话验证（`startplasma-x11` 或登录器选择 X11 session）；VirtualBox 环境还需注意 `virtualbox-guest-utils`/显示驱动。XROS 的 7.1.8 内核已内置 VBOXVIDEO/VMWGFX/DRM 配置。
  - **PAM 是 KDE 的前置阻断项**：SDDM/`plasma-login-manager`、`kscreenlocker`、`kwallet-pam`、`polkit` 都走 PAM；先按第 6 节修好 PAM，再装/启动 KDE 登录器。

### 5.4 Arch 兼容包的 ABI/依赖约束

- ABI 守门基线固定为 `GLIBC_2.44`。Arch 包如果要求 `GLIBC_2.45+`，会被拒绝；换 Arch 快照/降级包，或明确决定升级基线的独立阶段。
- 跨生态默认策略：
  - `native_baseline = true`：native 的 soname/文件路径为所有生态兜底（例如 native glibc 提供 `libc.so.6`）；
  - 非 native 跨生态 soname/文件路径默认关闭；
  - `--allow-cross-ecosystem-soname` / `--allow-cross-ecosystem-files` 显式放开，有 ABI/路径混装风险；
  - `--no-native-baseline` 关闭 native 兜底。
  没有明确理由不要打开/关闭这些开关；打开时 CLI 会打印风险 warning。
- 版本比较按生态分派：Debian dpkg、RPM rpmvercmp、Arch pacman vercmp；`Any` 生态、rich dependency、非法 epoch 等仍 fail-closed。
- Arch 仓库安装的 `DEPENDS` 来自 v2 索引的 `depends_raw`，`PROVIDES` 来自 `provides`；本地 Arch 包从 `.PKGINFO` + 暂存 ELF `DT_SONAME` 获取。缺失的 soname 在 `DT_NEEDED` 闭包阶段报错，格式为 `soname ← /usr/bin/...`。

---

## 6. PAM 必查清单（XFCE/KDE 前必做）

### 6.1 最常见原因

`xrpkg init` 只写基础文件，**不会**生成 PAM 所需文件和 PAM 配置：

- `/etc/shadow`、`/etc/gshadow`、`/etc/shells`、`/etc/securetty`：通常由 Arch 的 **`filesystem`** 包提供；
- `/etc/pam.d/system-auth`、`system-login`、`other`、`system-local-login` 等：由 Arch 的 **`pambase`** 包提供；
- PAM 模块（`/usr/lib/security/pam_*.so`、`libpam.so.0`）：由 **`pam`** 包提供；它依赖 `pambase`、`libxcrypt`、`audit`/`libaudit`、`libnsl`、`libtirpc`、`systemd-libs` 等；
- `pam_systemd.so`：由 **`systemd`** 包提供；
- `passwd`/`useradd`：由 **`shadow`** 包提供；
- **`libcrypt.so.2`**：由 Arch **`libxcrypt`** 提供。原生 glibc 2.44 的 `repo/glibc-2.44.xpkg` 里没有 `libcrypt.so`；手动 `--no-deps` 漏掉 `libxcrypt` 时 `pam_unix.so` 会加载失败。

另外，`filesystem` 包包含 `/etc/passwd`、`/etc/group`、`/etc/hosts`、`/etc/nsswitch.conf`、`/etc/resolv.conf` 等，会覆盖 `xrpkg init` 写出的同名文件。**顺序建议：先 `init`，尽早安装 Arch `filesystem`，再创建用户/设置密码**；不要在安装 `filesystem` 之前建好用户后以为不会丢。

### 6.2 检查命令

```sh
ls -l "$ROOT/etc/shadow" "$ROOT/etc/gshadow" "$ROOT/etc/shells" "$ROOT/etc/pam.d"
cat "$ROOT/etc/pam.d/system-auth"
cat "$ROOT/etc/pam.d/system-login"
chroot "$ROOT" /usr/bin/ldd /usr/lib/security/pam_unix.so
chroot "$ROOT" /usr/bin/passwd -S root
```

重点看：

- `ldd pam_unix.so` 是否有 `not found`，尤其 `libcrypt.so.2`、`libpam.so.0`、`libaudit.so.1`、`libnsl.so.3`；
- `/etc/pam.d/system-auth` 是否存在、其中引用的模块是否都在 `/usr/lib/security/`；
- `/etc/shadow` 是否存在，root/用户是否锁定；
- `/etc/shells` 是否包含 `/bin/bash`（`pam_shells.so`）。

### 6.3 修复与验证

1. 用 xrpkg 安装 Arch 的 `filesystem`、`pambase`、`pam`、`shadow`、`libxcrypt` 及其依赖（`pam` 的依赖要先装好；当前 Arch 安装不自动递归，需要按闭包顺序安装，或准备完整离线闭包）。
2. 在 chroot 中设置密码/用户：

```sh
chroot "$ROOT" passwd root
chroot "$ROOT" useradd -m -G wheel,audio,video,render,optical -s /bin/bash user
chroot "$ROOT" passwd user
```

3. 检查权限：`/etc/shadow`、`/etc/gshadow` 应为 `0600 root:root`；`/etc/passwd`、`/etc/group` 为 `0644`。
4. 检查 `/run/faillock`（`pam_faillock` 使用；正常由 systemd-tmpfiles 启动时创建）；检查 `/var/log/auth.log` 或 `journalctl`/显示管理器日志。
5. 检查 KDE/登录器 PAM 服务文件：`/etc/pam.d/sddm` 或 `/etc/pam.d/plasma-login-manager`、`/etc/pam.d/kscreenlocker`、`/etc/pam.d/kwallet-pam`、`/etc/pam.d/polkit-1`。
6. 如果 XFCE 是 `startx` 以 root 起的，PAM 没有被测试；必须通过 SDDM/lightdm 登录一次验证，再判断 PAM 正常。

---

## 7. 可启动 XROS 的额外步骤（xrpkg 不负责）

`build-world` + 兼容包安装完成后，xrpkg **不会**自动：

- 安装引导器（GRUB/systemd-boot）或写引导项；
- 创建 `/etc/fstab`、`/etc/hostname`、locale/keymap、initramfs；
- 启用 systemd 服务（`sddm`/`plasma-login-manager`、`NetworkManager`、`bluetooth`、`systemd-timesyncd` 等）；
- 创建用户/设置密码（需要 `shadow`/`passwd`）；
- 创建 `/dev` 设备节点或设置内核命令行。

这些由系统构建工作区/使用者按 XROS 的既有引导方案完成，不要在本指导里擅自猜引导器或分区名。

---

## 8. 失败排查速查

| 现象 | 先查什么 | 处理 |
|---|---|---|
| `Refusing to use the host root /` | `--root` 是否为 `/`、`/./`、`//` 或指向 `/` 的符号链接 | 挂载目标分区后用 `--root /mnt/xros` |
| `v1 仓库索引已移除` | `repo/xrpkg-repo.toml` 的 `format` | 重新 `xrpkg sync`（或对原生仓库 `repo-add`），不要手工改 v1 索引 |
| `仓库 Arch 条目缺少 provides/depends_raw` / `v2 ...` | 索引来源/版本 | 用当前 xrpkg `sync` 生成 v2；或 `repo-add` 更新原生条目 |
| `DT_NEEDED 闭包校验失败` | 缺失 soname、已安装 provides、`ldd` | 按依赖顺序安装提供者；native 可兜底时确认 native provides 已回填；KDE 需 extra 闭包 |
| `ABI ... GLIBC_2.44` | 包需要的最高 GLIBC 符号 | 换兼容快照/降级；不要绕过 ABI 守门 |
| `pam_unix.so` 加载失败 / 登录失败 | `ldd pam_unix.so`、`/etc/pam.d`、`/etc/shadow`、`libxcrypt` | 安装 `filesystem`/`pambase`/`pam`/`libxcrypt`/`shadow` 并检查 PAM 配置 |
| KDE 包 `xrpkg search` 找不到 | 当前只同步 `core.db` | 需要 extra 支持或离线闭包；不要假设 `plasma-meta` 在 core |
| `--no-deps` 后程序运行缺库 | 闭包是否完整 | `--no-deps` 只跳过检查，不安装依赖；补齐闭包后去掉该参数 |
| 构建 glibc/linux 失败 | `~/.cache/xrpkg/logs/*.log`、宿主 `bc`/C 工具链/磁盘 | 看日志修复环境；不要用旧 `.xpkg` 冒充新版本 |
| `unshare`/沙箱失败 | 用户命名空间/内核 | 调试可 `--no-sandbox`，但记录原因；默认沙箱优先 |

---

## 9. 命令速查

```sh
XRPKG=/home/zxtsd/xrpkg/target/release/xrpkg
ROOT=/mnt/xros
DB=$ROOT/var/lib/xrpkg/local.db
REPO=/home/zxtsd/xrpkg/repo

# 帮助/版本
"$XRPKG" --help
"$XRPKG" --version

# 初始化 + 原生系统
sudo "$XRPKG" init --root "$ROOT"
sudo "$XRPKG" build-world --root "$ROOT" --db "$DB" --repo-dir "$REPO" --jobs 8

# 单个原生配方（构建并安装）
sudo "$XRPKG" --build recipes/glibc.toml --root "$ROOT" --db "$DB" --jobs 8

# 本地原生包
sudo "$XRPKG" install ./foo-1.0.xpkg --root "$ROOT" --db "$DB"

# Arch core 同步和兼容安装（注意：不递归装依赖）
"$XRPKG" sync --all --jobs 4
sudo "$XRPKG" install acl --root "$ROOT" --db "$DB" --prefer-arch

# 本地兼容包
sudo "$XRPKG" install ./foo.deb --root "$ROOT" --db "$DB"
sudo "$XRPKG" install ./foo.rpm --root "$ROOT" --db "$DB"
sudo "$XRPKG" install ./foo.pkg.tar.zst --root "$ROOT" --db "$DB"

# 仓库
"$XRPKG" repo-add "$REPO" ./foo-1.0.xpkg
"$XRPKG" repo-sign <KEY_ID> "$REPO/xrpkg-repo.toml"
"$XRPKG" update --config <repos.toml> --cache <cache-dir>
"$XRPKG" search foo --config <repos.toml> --cache <cache-dir>

# 查询/卸载
sudo "$XRPKG" list --root "$ROOT" --db "$DB"
sudo "$XRPKG" remove foo --origin native --root "$ROOT" --db "$DB"
```

常用选项：

- `--root <dir>`：目标 Rootfs（必须挂载后的目录）
- `--db <file>`：SQLite 数据库（建议放在 `$ROOT/var/lib/xrpkg/local.db`）
- `--config <file>`：仓库配置（`keyring` + `[[repos]]`）
- `--mirrors <file>`：Arch 镜像配置（当前 core）
- `--repo-dir <dir>`：本地 `.xpkg` 仓库目录
- `--cache <dir>`：下载/索引缓存目录
- `--jobs <n>`：构建 MAKEFLAGS / 下载并发
- `--no-hooks`：跳过生命周期 hooks 和缓存触发器
- `--no-sandbox`：仅调试构建
- `--no-deps`：跳过依赖预检和 `DT_NEEDED` 闭包（ABI 仍检查；仅用于闭包已预装的场景）
- `--allow-downgrade`：允许降级
- `--prefer-arch`：同名时优先 Arch 兼容包
- `--origin native|arch|deb|rpm`：`remove` 同名跨生态时指定生态
- `--allow-cross-ecosystem-soname` / `--allow-cross-ecosystem-files`：放开非 native 跨生态匹配（有风险）
- `--no-native-baseline`：关闭 native soname/文件路径兜底
- `--key <gpg-key>`：`repo-add` 签名
- `--deb/--rpm/--arch <file>`、`--build <recipe>`、`--remove <pkg>`

---

## 10. 给 LLM 的任务边界

- 本文档只描述**如何使用 xrpkg**；不要在没有授权时顺手修改 xrpkg 源码、依赖、ABI 基线、事务/数据库 schema。
- 新系统构建工作区里，如果要扩展 `extra` 仓库或 Arch 依赖闭包安装，应作为单独的开发任务提交给 xrpkg 项目，并遵守 `AGENTS.md`。
- 每次阶段结束报告：`ROOT`/挂载点、执行的命令、退出码、`xrpkg list` 输出、失败日志路径、是否改了 xrpkg 源码、遗留的 PAM/登录/图形/引导问题。
