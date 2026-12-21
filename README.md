# Niri Profile Switcher

独立的 Linux 图形应用，用来保存、导入、预览和切换整套 Niri 桌面配置。切换单位包括布局与快捷键、Bar、Dock、启动器、壁纸、通知、终端和 Shell，而不只是配色。这是 **GPL-2.0-only** 软件；见 [完整许可证](LICENSE)。

A standalone GTK application for whole Niri desktop profiles. Import a local configuration, preview exactly which component folders will change, apply without logging out when a validated live recipe is available, or apply with a safe fallback. No distribution or installer dependency.

## 启动 / Run

需要 Linux、Niri、Python 3.10+、PyGObject 和 GTK 3。在 Arch 上基础包为 `niri python python-gobject gtk3`。直接运行 `./niri-profile-switcher`，或用 `./install-user.sh` 安装到**当前用户**应用菜单。不需要管理员权限，不会自动应用桌面，不删除配置库。

## 桌面方案 / Profiles

1. 「保存当前配置」或「导入本地目录」。目录按 XDG 配置根组织，例如 `niri/config.kdl`、`waybar/`、`fuzzel/`、`mako/`、`wallpapers/`、`foot/`、`fish/`。也可手动选自定义组件。配置内的 Niri include 必须是同目录树内的普通相对 KDL 文件。
2. 「预览／重登切换」会列出全部新增、替换和移出的组件；选择信任配置后才应用。不要导入或应用来源不明的脚本，也不要打包个人账号、历史、凭据。软件不导入链接、特殊文件或常见敏感文件，但无法替你审计配置文本中的一切私人信息或命令。
3. 「立即切换」只对通过指纹验证的适配方案可用。程序核对活动 Niri / Wayland、逐屏核对面板、Dock、壁纸，且只管理已确认的组件进程。已打开应用和输入法不会被主动关闭；发生失败时会尝试回滚，并明确提示回滚是否获得确认。
4. 如果环境未受支持或用户自己修改过方案，默认保留安全的重登方案，不假装即时切换成功。普通「撤回切换」恢复文件，之后重登让桌面进程重新启动。

## 可复验的独立示例 / Live examples

`examples/North` 与 `examples/Signal` 是本项目原创配置与壁纸，不是 Orbit、Nyxuri 或其他作品的再发布。两套使用 Waybar 的顶部面板及独立底部 Dock、Fuzzel、swaybg、Mako、Foot 和 Fish。

- 在界面导入两套示例并勾选它们的全部组件。
- 若当前不是已支持会话，先按普通方式应用一套并重新登录 Niri，再选择另一套点击「立即切换」。两套完整方案必须仍与这个公开版本的原始文件指纹一致。
- 命令行可用 `list`、`preview ID`、`check-live ID`（只读诊断）、`switch-live ID`（应用）、`undo`。从可信本地目录手工导入可用 `import NAME DIRECTORY COMPONENT...`。
- 仅在 Arch、仅对应用内列明的固定官方仓库包，点击后才提供系统授权及 Pacman 原生确认。不会自动运行 AUR、自定义安装脚本、包 URL 或配置档指令。拒绝、失败或没有合适终端时，保持桌面文件不变。

用户完整套件与本地注册方法见 [本地适配说明](docs/local-recipes.md)。配置库在 `${XDG_DATA_HOME:-~/.local/share}/niri-profile-switcher`，恢复数据在私有的 `${XDG_CONFIG_HOME:-~/.config}/.niri-profile-switcher`；不要把它们提交到公开 Git。自备的第三方配置和内置示例不是同一回事。

## 测试 / Tests

运行 `tools/test.sh`。图形测试使用临时 HOME、Xvfb、私有 D-Bus 和真实嵌套 Niri；不会修改宿主桌面。需要 `xorg-server-xvfb dbus niri waybar mako swaybg fuzzel foot fish fcitx5`。测试覆盖两套公开示例之间的实时切换、保留已开窗口和输入法进程、故障回退；包安装确认用假包管理器；多屏覆盖图层规则，不冒充所有实体驱动或热插拔实测。以 `python3 tools/generate_example_wallpapers.py --check` 核对原创壁纸的可重建来源。
