# AyuGram 增强插件

[English](README.md) · [真机测试](docs/testing.md) · [开发与调试](docs/development.md) · [更新日志](CHANGELOG.md)

独立的 Android `.plugin` 文件，无需 Bot、另装 APK、自建服务器、API Key 或额外 Python 依赖。插件不添加遥测。

| 插件 | 用途 |
| --- | --- |
| [批量缓存 · Batch Download](plugins/batch_download.plugin) | 多选图片、视频或文件加入缓存。可限制 Wi-Fi 和计费网络。 |
| [媒体整理 · Media Organizer](plugins/media_organizer.plugin) | 拖动、拆分和合并相册，确认后发送。可关闭缩略图或放大网格。 |
| [缓存优先播放 · Cache First](plugins/ayu_cache_first_playback.plugin) | 全屏优先播放完整缓存，可选列表只预览本地视频。[说明](docs/cache-first-playback.md) |
| [流量监控 · Traffic Monitor](plugins/ayu_traffic_monitor.plugin) | 查看上传、下载和未归属波动，点视频记录展开来源和调用栈。[说明](docs/traffic-monitor.md) |
| [全屏播放省流 · Stream Saver](plugins/ayu_stream_saver.plugin) | 按需补充全屏在线视频的缓存，手动下载、批量缓存优先。 |

**全屏播放省流 0.3.2** 默认优先完整缓存，未缓存时按移动数据（480p）或 Wi-Fi（720p）固定起播画质。支持手动切档，选自动会重新应用规则。关闭固定起播画质可恢复客户端选档。详见[播放路径与限制](docs/stream-saver.md)。

退出停止和限制提前缓冲可分别开关，默认均开启。可选 5、10、20、30 秒，默认 10 秒，重新打开视频后完整生效。仅管理匹配全屏视频的独占 MP4 流（包括由原生预加载转为播放的任务）。首批请求、播放启动阈值、下载加速和在途分片可能让实际缓冲超过目标。共用和手动下载沿用原生调度。重新打开设置可查看播放器、匹配视频流、暂缓及请求停止次数。

**省流设置**　先关闭客户端的自动下载。希望保留本地预览时，在缓存优先播放里开启「仅自动播放已缓存的视频」，再开启「省电模式 → 自动播放视频」并重新进入聊天。流量监控默认空闲时隐藏，任一方向达到 128 KiB/s 时显示。批量缓存和媒体整理只在多选整理或批量缓存时需要。

**需要支持 Python 插件的 AyuGram Full，Lite 不支持。** 官方 2026-11-04 Full 版基于 exteraGram 13.1.1。这里是测试预览，不代表手机上已经验证。不是 AyuGram、exteraGram 或 Telegram 官方项目。

## 手机手动安装

1. 在本仓库 **Releases** 下载各自的 `.plugin` 资源，不要下载源码 ZIP。Release 未包含所需插件时，请用订阅目录，或从上表打开脚本的 **Raw / Download raw file**。
2. 在 AyuGram Full 的 **设置 → 插件** 中选择从文件安装（若有），或把下载的文件交给 AyuGram 打开。核对来源和安装前安全检查；Git 仓库安装可能需要开启「未知来源」。
3. 分别启用插件。在普通聊天记录长按一条媒体，再选其他消息，使用顶部多选工具栏的插件按钮。建议先按[真机步骤](docs/testing.md)用小文件验证。
4. 手动更新时安装同 ID 的新版本。在插件页可单独禁用或卸载；已下载缓存以及之前确认发出的消息不会被自动撤销。

未开启「仅限 Wi-Fi」时，一次点击可能使用移动流量缓存全部所选媒体。

## 用插件商店安装与更新

如果你的 Full 版有 **插件 → Catalog（插件目录）→ Repositories（仓库）**，添加本仓库的 HTTPS GitHub 地址。默认分支根目录有 [`extera-plugins.json`](extera-plugins.json)。需要显式指定分支时可使用仓库地址后接 `/tree/main`；部分客户端可借此使用 jsDelivr 镜像，但镜像更新可能滞后。菜单不存在时改走手动安装。AyuGram 真机添加自定义 Git 仓库仍待验证。

媒体整理发送新的媒体消息，不复制标题文字或转发来源；动图只能单独发送。批量缓存不写相册或公共下载目录；如果该聊天启用了「保存到相册」且原生请求可能写入公共目录，插件会跳过相关媒体。缓存仍受 Telegram 清理和容量规则管理。媒体整理不调用 AyuForward，也不会通过下载再上传来规避限制。受保护、阅后即焚、秘密聊天等媒体不应由插件绕过限制。

[官方 AyuGram 发布](https://t.me/s/ayugramreleases) · [exteraGram SDK](https://plugins.exteragram.app/docs) · [Catalog 规范](https://plugins.exteragram.app/docs/plugin-repositories)
