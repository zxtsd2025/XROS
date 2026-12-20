#!/bin/sh
# 为 Arch 包的 .INSTALL 钩子提供最小 vercmp；必须在 KDE 闭包开始安装前运行。
set -eu
ROOT=${ROOT:-/mnt/xros}
mkdir -p "$ROOT/usr/bin"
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
