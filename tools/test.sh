#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: Niri Profile Switcher contributors
set -eu
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
python3 -B test_multimonitor.py
python3 -B test_local_recipes.py
python3 -B tools/test-install-arch.py
python3 -B tools/test-install-fedora.py
python3 -B tools/generate_example_wallpapers.py --check
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT HUP INT TERM
run() {
    testcase=$1
    shift
    home=$(mktemp -d "$scratch/$testcase.XXXXXXXX")
    mkdir -p -m700 "$home/run"
    env -i HOME="$home" PATH=/usr/bin LANG=C.UTF-8 \
      XDG_CONFIG_HOME="$home/.config" XDG_DATA_HOME="$home/.local/share" \
      XDG_STATE_HOME="$home/.local/state" XDG_CACHE_HOME="$home/.cache" \
      XDG_RUNTIME_DIR="$home/run" DBUS_SYSTEM_BUS_ADDRESS="unix:path=$home/no-host-bus" \
      XDG_SESSION_TYPE=wayland XDG_CURRENT_DESKTOP=niri LIBGL_ALWAYS_SOFTWARE=1 \
      GIO_USE_VFS=local NO_AT_BRIDGE=1 PYTHONDONTWRITEBYTECODE=1 \
      timeout 60 xvfb-run -a -s '-screen 0 1400x900x24' dbus-run-session -- \
      /usr/bin/python3 -B "$testcase.py" "$@"
}
run test_dependency_gui
run test_dependency_gui --fedora
run test_live_gui

