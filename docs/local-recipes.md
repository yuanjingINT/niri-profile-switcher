# 本地即时配方

公开源码**只内置两个原创示例的指纹**。这个文件不随仓库或压缩包发布：

```text
${XDG_DATA_HOME:-~/.local/share}/niri-profile-switcher/local-live-recipes.json
```

本地配方必须是当前用户拥有的普通文件，建议权限 `0600`；链接、共享写权限、格式异常和不在固定组件适配范围内的配置会被忽略。适配不从导入档案中读取，不接受自定义启动程序或包管理命令。导入用户的配置本身不会自动注册实时能力。

可从之前的**私有、已经审查实测**的配方迁移：在你自己的机器通知、核对原有安全来源后，将机器私有版本的 `live-recipes.json` 复制到上面的私有文件并设为 `0600`。不要把私有指纹、配置、壁纸或密钥提交到公共仓库。仅用新下载文件、自行改配置名、复制别人的配方，不构成核验。

结构（以下均为说明性占位符，不是可生效的配方）：

```json
{
  "profiles": {"<完整配置树 SHA-256>": "portable | orbit | nyxuri"},
  "entry_points": {"portable | orbit | nyxuri": ["<经核验的起始 Niri 主配置 SHA-256>"]},
  "orbit_bin": {"rise-dock": "<本机受信可执行文件摘要>", "orbit-wall": "<本机受信可执行文件摘要>"},
  "orbit_wallpaper": "<对应壁纸摘要>"
}
```

`portable` 只支持已适配的 Waybar 顶栏命名 `top` / 独立 Dock 命名 `dock`、Mako 和 swaybg，会核对精确受管进程和启动形态。`orbit` / `nyxuri` 是可选本地适配类型，后者需要原生 Noctalia V5。Orbit 专用程序、原始墙纸及配置均不在公开项目中。整个配置树摘要可使用本仓库的 `live_switch.fingerprint(path)` 生成，但摘要只识别文件，并不证明文件安全。首次上机前请审查配置与真实启动入口，使用独立 Niri 试验会话验证每屏图层、运行时失败回滚、以及不会关闭陌生进程，再登记。未验证时保留重登方案。
