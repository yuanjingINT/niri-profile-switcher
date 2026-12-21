#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: Niri Profile Switcher contributors
set -eu
umask 077

say() { printf '%s\n' "$*"; }
die() { printf '%s\n' "$*" >&2; exit 1; }
ID_CMD=/usr/bin/id
RPM=/usr/bin/rpm
DNF=/usr/bin/dnf5
SUDO=/usr/bin/sudo
PKEXEC=/usr/bin/pkexec
OS_RELEASE=/etc/os-release
OSTREE_BOOTED=/run/ostree-booted
AWK=/usr/bin/awk
GREP=/usr/bin/grep

help() {
    cat <<'EOF'
用法：./install-fedora.sh [--dry-run] [--no-deps | --with-samples] [--allow-public-upgrade]
  --dry-run               只报告缺失的 RPM；不查询网络或写入用户目录。
  --no-deps               只安装用户应用；已有运行依赖时也可用于 Atomic。
  --with-samples          额外检查并补齐 North / Signal 试用方案的官方 RPM。
  --allow-public-upgrade  允许覆盖旧版私有程序文件，保留个人配置及旧配方。
  --help, --version       显示帮助或版本号。

仅支持官方 Fedora Linux 44/45 x86_64 与 aarch64 的常规可写版本。
以日常桌面用户运行，不要 sudo 执行脚本。仅 RPM 安装步骤需要系统权限。
EOF
}
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
dry=0
deps=1
samples=0
upgrade=0
for arg in "$@"; do
    case "$arg" in
        --dry-run) dry=1 ;;
        --no-deps) deps=0 ;;
        --with-samples) samples=1 ;;
        --allow-public-upgrade) upgrade=1 ;;
        --help|-h) help; exit 0 ;;
        --version) cat "$root/VERSION"; exit 0 ;;
        *) die "未知参数：$arg（使用 --help）" ;;
    esac
done
[ "$deps" -eq 1 ] || [ "$samples" -eq 0 ] || die "--no-deps 与 --with-samples 不能同时使用。"
[ "$("$ID_CMD" -u)" -ne 0 ] || die "请以登录桌面的普通用户运行，不要 sudo 执行本脚本。只有依赖安装步骤需要提权。"

os_value() {
    "$AWK" -F= -v key="$1" '$1==key { n++; v=$2 } END {
      if (n==1) { gsub(/^["\047]|["\047]$/,"",v); print v }
    }' "$OS_RELEASE"
}
[ -r "$OS_RELEASE" ] && [ "$(os_value ID)" = fedora ] ||
    die "此安装脚本只支持 Fedora Linux。其他系统请用 ./install-user.sh 或各自发行版的安装器。"
version=$(os_value VERSION_ID)
case "$version" in 44|45) ;; *)
    die "此版本 Fedora 安装器核对的发行版仅为 Fedora 44/45；其他版本请手动准备依赖并用 ./install-user.sh。" ;;
esac
variant=$(os_value VARIANT_ID)
atomic=0
case "$variant" in
    silverblue|kinoite|sericea|onyx|sway-atomic|budgie-atomic|cosmic-atomic|atomic|coreos|iot|*bootc*) atomic=1 ;;
esac
if [ -e "$OSTREE_BOOTED" ]; then atomic=1; fi
if [ "$atomic" -eq 1 ] && [ "$deps" -eq 1 ]; then
    die "检测到 Fedora Atomic / rpm-ostree。脚本不会用 DNF 改系统；请按该变体文档分层 RPM 后重启，再用 --no-deps 安装用户应用。"
fi
check_install() {
    if [ "$upgrade" -eq 1 ]; then
        "$root/install-user.sh" --allow-public-upgrade "$@"
    else
        "$root/install-user.sh" "$@"
    fi
}
check_install --check
say "应用版本：$(cat "$root/VERSION")（仅登记到当前用户的应用菜单）"
if [ "$deps" -eq 0 ]; then
    say "按 --no-deps 跳过系统 RPM；若依赖缺失，软件将无法启动。"
else
    [ -x "$RPM" ] && [ -x "$DNF" ] || die "未找到 Fedora 的 /usr/bin/rpm 或 /usr/bin/dnf5。"
    arch=$("$RPM" --eval '%{_arch}')
    case "$arch" in x86_64|aarch64) ;; *) die "尚未核对架构 $arch 的官方候选；没有使用 DNF 写入。";; esac
    runtime='niri python3 python3-gobject gtk3'
    extras='waybar mako swaybg fuzzel foot fish fastfetch'
    say "核心 RPM：$runtime"
    if [ "$samples" -eq 1 ]; then
        say "可选样例 RPM：$extras"
        packages="$runtime $extras"
    else
        say "未请求样例依赖；如需加装，使用 --with-samples。"
        packages="$runtime"
    fi
    set --
    for pkg in $packages; do
        if ! "$RPM" -q --quiet "$pkg"; then
            set -- "$@" "$pkg"
        fi
    done
    if [ "$#" -eq 0 ]; then
        say "所有请求的 RPM 均已安装。"
    else
        printf '缺少的 Fedora 官方 RPM：'
        printf ' %s' "$@"
        printf '\n'
        if [ "$dry" -eq 0 ]; then
            auth=
            if [ -x "$SUDO" ]; then auth=$SUDO
            elif [ -x "$PKEXEC" ]; then auth=$PKEXEC
            else die "未找到 sudo 或 pkexec。请由管理员安装列出的官方 RPM，再以普通用户运行。"; fi
            [ -t 0 ] && [ -t 1 ] || die "请用交互式终端运行，以接受系统授权和 DNF 原生确认。未安装应用。"
            for pkg do
                result=$("$DNF" -q --repo=fedora --repo=updates --setopt=fedora.gpgcheck=1 --setopt=updates.gpgcheck=1 \
                              repoquery --available --arch="$arch,noarch" --queryformat '%{name}.%{arch}\n' -- "$pkg") ||
                     die "无法读取 Fedora 官方仓库，未安装应用。"
                if ! printf '%s\n' "$result" | "$GREP" -Fqx -e "$pkg.$arch" -e "$pkg.noarch"; then
                    die "Fedora 官方 fedora/updates 仓库没有 $pkg 的 $arch/noarch 候选；未安装应用。"
                fi
            done
            say "只启用官方 fedora/updates，强制 RPM 签名，并由 DNF 显示和确认实际事务；不会运行整机升级。"
            if ! "$auth" "$DNF" --repo=fedora --repo=updates --setopt=fedora.gpgcheck=1 --setopt=updates.gpgcheck=1 \
                 --setopt=install_weak_deps=False --setopt=assumeyes=False --setopt=assumeno=False \
                 install -- "$@"; then
                die "系统 RPM 安装取消或失败。未安装或覆盖应用。"
            fi
            for pkg do
                "$RPM" -q --quiet "$pkg" ||
                    die "安装后仍未查到 $pkg。未安装或覆盖应用。"
            done
        fi
    fi
fi
if [ "$dry" -eq 1 ]; then
    say "预演完成：没有读取网络仓库、请求权限、写入或切换桌面。"
    exit 0
fi
check_install

