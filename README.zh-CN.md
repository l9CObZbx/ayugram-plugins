# AyuGram 增强插件

[English](README.md) · [真机测试](docs/testing.md) · [开发与调试](docs/development.md) · [更新日志](CHANGELOG.md)

独立的 Android `.plugin` 文件，无需 Bot、另装 APK、自建服务器、API Key 或额外 Python 依赖。插件不添加遥测。

| 插件 | 用途 |
| --- | --- |
| [Batch Download · 批量缓存](plugins/batch_download.plugin) | 聊天记录多选媒体，通过离线缓存图标调用原生缓存；点击即入队，轻提示数量和大小，可开启 Wi-Fi 限制。 |
| [Media Organizer · 媒体整理](plugins/media_organizer.plugin) | 先按原消息／相册显示缩略图，再拖动、拆分或合并；通过原生选择器明确选择聊天或群话题，确认后发送，保留原消息。 |
| [全屏缓存画质 · Cached fullscreen quality](plugins/ayu_cached_fullscreen_quality.plugin) | 实验插件：打开全屏视频时优先使用能确认已完整缓存的最清晰画质。不影响手动切档，客户端不支持时回退原生选择。[兼容范围和真机步骤](docs/cached-fullscreen-quality.md)。 |
| [缓存优先播放 · Cache First](plugins/ayu_cache_first_playback.plugin) | 全新独立 v0.1.0，针对 AyuGram 20261104 Full；起播优先完整缓存，不影响手动切档。启用前请禁用旧全屏缓存画质插件。[说明](docs/cache-first-playback.md)。 |

**需要支持 Python 插件的 AyuGram Full，Lite 不支持。** 官方 2026-11-04 Full 版基于 exteraGram 13.1.1。这里是测试预览，不代表手机上已经验证。不是 AyuGram、exteraGram 或 Telegram 官方项目。

## 手机手动安装

1. 在本仓库 **Releases** 下载各自的 `.plugin` 资源，不要下载源码 ZIP。没有 Release 时可从上表打开脚本的 **Raw / Download raw file**。
2. 在 AyuGram Full 的 **设置 → 插件** 中选择从文件安装（若有），或把下载的文件交给 AyuGram 打开。核对来源和安装前安全检查；Git 仓库安装可能需要开启「未知来源」。
3. 分别启用插件。在普通聊天记录长按一条媒体，再选其他消息，使用顶部多选工具栏的插件按钮。建议先按[真机步骤](docs/testing.md)用小文件验证。
4. 手动更新时安装同 ID 的新版本。在插件页可单独禁用或卸载；已下载缓存以及之前确认发出的消息不会被自动撤销。

未开启「仅限 Wi-Fi」时，一次点击可能使用移动流量缓存全部所选媒体。

## 用插件商店安装与更新

如果你的 Full 版有 **插件 → Catalog（插件目录）→ Repositories（仓库）**，添加本仓库的 HTTPS GitHub 地址。默认分支根目录有 [`extera-plugins.json`](extera-plugins.json)。需要显式指定分支时可使用仓库地址后接 `/tree/main`；部分客户端可借此使用 jsDelivr 镜像，但镜像更新可能滞后。菜单不存在时改走手动安装。AyuGram 真机添加自定义 Git 仓库仍待验证。

媒体整理发送新的媒体消息，不复制标题文字或转发来源；动图只能单独发送。批量缓存不写相册或公共下载目录；如果该聊天启用了「保存到相册」且原生请求可能写入公共目录，插件会跳过相关媒体。缓存仍受 Telegram 清理和容量规则管理。媒体整理不调用 AyuForward，也不会通过下载再上传来规避限制。受保护、阅后即焚、秘密聊天等媒体不应由插件绕过限制。

[官方 AyuGram 发布](https://t.me/s/ayugramreleases) · [exteraGram SDK](https://plugins.exteragram.app/docs) · [Catalog 规范](https://plugins.exteragram.app/docs/plugin-repositories)
