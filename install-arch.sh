#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: Niri Profile Switcher contributors
set -eu
umask 077

say() { printf '%s\n' "$*"; }
die() { printf '%s\n' "$*" >&2; exit 1; }
# System executables are explicit, not selected from PATH or an imported profile.
ID_CMD=/usr/bin/id
PACMAN=/usr/bin/pacman
SUDO=/usr/bin/sudo
PKEXEC=/usr/bin/pkexec
OS_RELEASE=/etc/os-release
AWK=/usr/bin/awk

help() {
    cat <<'EOF'
用法：./install-arch.sh [--dry-run] [--no-deps | --with-samples] [--allow-public-upgrade]
  --dry-run               只列出 Arch 官方依赖与应用安装范围，不写入。
  --no-deps               只安装用户级程序。若运行依赖缺失，仍需自行安装。
  --with-samples          额外检查及安装 North / Signal 的可选依赖；不会导入或应用样例。
  --allow-public-upgrade  显式允许覆盖旧版私有程序文件；不删除用户配置及旧配方。
  --help, --version       显示帮助或版本号。

Run as your signed-in desktop user, not with sudo. Only the package step requests
system privileges. Neither repository refresh nor a system upgrade is performed.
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
[ "$("$ID_CMD" -u)" -ne 0 ] || die "请以登录桌面的普通用户运行，不要 sudo 执行本脚本。只有官方包安装步骤需要提权。"
if [ ! -r "$OS_RELEASE" ] || ! "$AWK" -F= '
    $1 == "ID" { n++; id=$2 }
    END { exit !(n==1 && (id=="arch" || id=="\"arch\"" || id=="\047arch\047")) }
' "$OS_RELEASE"; then
    die "此安装脚本只支持 Arch Linux（ID=arch）。其他系统请用 ./install-user.sh，并按发行版方式准备 Niri、Python、PyGObject 和 GTK 3。"
fi

check_install() {
    if [ "$upgrade" -eq 1 ]; then
        "$root/install-user.sh" --allow-public-upgrade "$@"
    else
        "$root/install-user.sh" "$@"
    fi
}
# Validate destinations and old private-app protection before touching any packages.
check_install --check
say "应用版本：$(cat "$root/VERSION")（仅登记到当前用户的应用菜单）"
if [ "$deps" -eq 0 ]; then
    say "按 --no-deps 跳过系统依赖；若依赖缺失，软件将无法启动。"
else
    [ -x "$PACMAN" ] || die "找不到 Arch 的 /usr/bin/pacman。未安装应用。"
    # Keep core runtime dependencies distinct from tools used only by examples.
    runtime='core/python extra/niri extra/python-gobject extra/gtk3'
    extras='extra/waybar extra/mako extra/swaybg extra/fuzzel extra/foot extra/fish extra/fastfetch'
    say "核心依赖：$runtime"
    if [ "$samples" -eq 1 ]; then
        say "可选样例依赖：$extras"
        packages="$runtime $extras"
    else
        say "未请求样例依赖；要加装，使用 --with-samples。"
        packages="$runtime"
    fi
    set --
    for pkg in $packages; do
        name=${pkg#*/}
        if ! "$PACMAN" -Qq -- "$name" >/dev/null 2>&1; then
            set -- "$@" "$pkg"
        fi
    done
    if [ "$#" -eq 0 ]; then
        say "所有请求的依赖均已安装。"
    else
        printf '缺少的官方包：'
        printf ' %s' "$@"
        printf '\n'
        for pkg do
            if ! "$PACMAN" -Si -- "$pkg" >/dev/null 2>&1; then
                die "现有官方仓库索引找不到 $pkg。程序未安装；脚本不会刷新索引或升级系统。请先按 Arch 的标准流程维护系统，再重试。"
            fi
        done
        if [ "$dry" -eq 0 ]; then
            auth=
            if [ -x "$SUDO" ]; then
                auth=$SUDO
            elif [ -x "$PKEXEC" ]; then
                auth=$PKEXEC
            else
                die "没有可用的 sudo 或 pkexec。请由管理员安装列出的官方包后，再以普通用户运行。"
            fi
            [ -t 0 ] && [ -t 1 ] || die "需要一个交互式终端供系统授权和 Pacman 原生确认。未安装应用。"
            say "系统将询问权限，并由 Pacman 显示实际事务供你确认。取消不会安装应用。"
            if ! "$auth" "$PACMAN" -S --needed -- "$@"; then
                die "系统依赖安装取消或失败。未安装或覆盖应用。"
            fi
            for pkg do
                name=${pkg#*/}
                "$PACMAN" -Qq -- "$name" >/dev/null 2>&1 ||
                    die "安装后仍查不到 $name。未安装或覆盖应用。"
            done
        fi
    fi
fi
if [ "$dry" -eq 1 ]; then
    say "预演结束：没有请求权限、写入用户目录或切换桌面。"
    exit 0
fi
check_install

