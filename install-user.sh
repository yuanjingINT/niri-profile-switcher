#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: Niri Profile Switcher contributors
set -eu
umask 077
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
data=${XDG_DATA_HOME:-$HOME/.local/share}
dest=$data/niri-profile-switcher-app
case "$dest" in
  /*) ;;
  *) printf '%s\n' "XDG_DATA_HOME 必须是绝对路径" >&2; exit 1;;
esac
case "$dest" in
  *'"'*|*'\'*|*'$'*|*'%'*|*'
'*) printf '%s\n' "安装路径含不支持的字符；可从解压目录直接启动" >&2; exit 1;;
esac
install -d -m 700 "$dest" "$data/applications"
install -m 644 "$root/live_switch.py" "$root/sample-live-recipes.json" "$dest/"
install -m 755 "$root/niri-profile-switcher" "$dest/niri-profile-switcher"
cat > "$data/applications/dev.niriswitch.Profiles.desktop" <<EOF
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
printf '%s\n' "已登记为当前用户的应用；未切换桌面。"

