#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: Niri Profile Switcher contributors
set -eu
umask 077

die() { printf '%s\n' "$*" >&2; exit 1; }
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
data=${XDG_DATA_HOME:-$HOME/.local/share}
dest=$data/niri-profile-switcher-app
apps=$data/applications
menu=$apps/dev.niriswitch.Profiles.desktop
check=0
allow=0
uninstall=0
for arg in "$@"; do
    case "$arg" in
        --check) check=1 ;;
        --allow-public-upgrade) allow=1 ;;
        --uninstall) uninstall=1 ;;
        --help|-h)
            printf '%s\n' '用法：./install-user.sh [--check] [--allow-public-upgrade] [--uninstall]'
            exit 0 ;;
        --version) cat "$root/VERSION"; exit 0 ;;
        *) die "未知参数：$arg（使用 --help）" ;;
    esac
done
uid=$(/usr/bin/id -u)
[ "$uid" -ne 0 ] || die "请以登录桌面的普通用户运行，不要 sudo 安装用户级应用。"
case "$data" in
    /*) ;;
    *) die "XDG_DATA_HOME 必须是绝对路径。" ;;
esac
case "$dest" in
    *'"'*|*'\'*|*'$'*|*'%'*|*'`'*|*'
'*|*'	'*) die "应用菜单路径含不支持的字符；可以直接从解压目录启动。" ;;
    */../*|*/..|*/./*|*/.) die "请用规范的 XDG_DATA_HOME 路径。" ;;
esac
for dir in "$dest" "$apps"; do
    if [ -L "$dir" ]; then
        die "不会写入或卸载符号链接指向的应用目录：$dir"
    fi
    if [ -e "$dir" ]; then
        [ -d "$dir" ] && [ "$(/usr/bin/stat -c '%u' -- "$dir")" = "$uid" ] ||
            die "应用目录不是当前用户拥有的普通目录：$dir"
    fi
done
if [ "$uninstall" -eq 1 ]; then
    [ "$allow" -eq 0 ] && [ "$check" -eq 0 ] || die "--uninstall 不能和其他安装参数同时使用。"
    if [ -L "$menu" ] || { [ -e "$menu" ] && ! /usr/bin/grep -Fqx "Exec=\"$dest/niri-profile-switcher\"" "$menu"; }; then
        die "现有菜单项不是此安装器登记的路径，未删除。"
    fi
    /usr/bin/rm -f -- "$menu"
    for file in niri-profile-switcher live_switch.py sample-live-recipes.json VERSION README.md; do
        /usr/bin/rm -f -- "$dest/$file"
    done
    /usr/bin/rmdir -- "$dest" 2>/dev/null || true
    printf '%s\n' '用户级应用和菜单入口已移除。配置库、私有配方、桌面备份和系统包均保留。'
    exit 0
fi
if [ -e "$dest/live-recipes.json" ] || [ -L "$dest/live-recipes.json" ]; then
    if [ "$allow" -ne 1 ]; then
        die "检测到旧版私有即时配方。公开版不包含该配方，已停止安装，原程序与个人方案不变。请阅读 README 的私有升级说明，再显式使用 --allow-public-upgrade。"
    fi
    if [ "$check" -eq 0 ]; then
        printf '%s\n' '已允许公开版升级。旧配方与用户方案会保留，但公开版只从独立的私有 local-live-recipes.json 加载已登记的额外适配。'
    fi
fi
if [ -L "$menu" ] || { [ -e "$menu" ] && ! /usr/bin/grep -Fqx "Exec=\"$dest/niri-profile-switcher\"" "$menu"; }; then
    die "同名菜单项不是此安装器生成的路径，未覆盖。"
fi
for f in niri-profile-switcher live_switch.py sample-live-recipes.json VERSION README.md; do
    [ -f "$root/$f" ] && [ ! -L "$root/$f" ] || die "安装包缺少或包含非法文件：$f"
done
[ "$check" -eq 0 ] || exit 0
[ -d "$dest" ] || /usr/bin/mkdir -p -m 700 -- "$dest"
[ -d "$apps" ] || /usr/bin/mkdir -p -m 700 -- "$apps"
tmp=$(/usr/bin/mktemp -d "$dest/.install.XXXXXXXX")
entry=
cleanup() {
    [ -z "$entry" ] || /usr/bin/rm -f -- "$entry"
    /usr/bin/rm -rf -- "$tmp"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
for f in live_switch.py sample-live-recipes.json VERSION README.md; do /usr/bin/install -m 644 -- "$root/$f" "$tmp/$f"; done
/usr/bin/install -m 755 -- "$root/niri-profile-switcher" "$tmp/niri-profile-switcher"
entry=$(/usr/bin/mktemp "$apps/.niriswitch.XXXXXXXX")
cat > "$entry" <<EOF
[Desktop Entry]
Type=Application
Name=Niri Profile Switcher
Name[zh_CN]=Niri 桌面配置切换器
Comment=Manage and switch complete Niri desktop profiles
Comment[zh_CN]=添加和切换整套 Niri 桌面配置
Exec="$dest/niri-profile-switcher"
Icon=preferences-desktop-theme
Terminal=false
Categories=Settings;DesktopSettings;
StartupNotify=true
EOF
for f in live_switch.py sample-live-recipes.json VERSION README.md niri-profile-switcher; do
    /usr/bin/mv -fT -- "$tmp/$f" "$dest/$f"
done
/usr/bin/mv -fT -- "$entry" "$menu"
entry=
printf '%s\n' '已登记为当前用户的应用；没有切换桌面或修改 ~/.config。'

