# 缓存优先播放 · Cache First

插件 ID 为 `ayu_cache_first_playback`。0.1.2 是 AyuGram 20261104 Full 的安卓测试预览。若已装旧的 `ayu_cached_fullscreen_quality`，先在插件页停用旧插件，以免两者同时选档。

## 播放与请求

- 打开普通多档视频时，沿用缓存优先选档。核对账号、文档、原生本地文件 URI 和完整文件长度，再按分辨率选择最高的完整缓存档。
- 首次起播和手动选择完整缓存档都使用本地文件。播放器给这次选档构建 HLS 清单时，插件只跳过同一个全屏播放器的这一次调用。手动选择未缓存档走原生播放，切回自动时重新查找完整缓存。
- 播放器创建了核验过的本地媒体源，并且选档调用成功返回，进入本地播放时提示一次“本地播放”。英文界面显示“Playing from cache”。
- 当前消息正在本地播放时，按账号、会话、消息以及文档 ID 和数据中心匹配请求。跳过原生聊天列表请求的其他档位清单，把同一消息的其他档位自动视频预览改用本地文件。相邻视频预载、手动下载和批量缓存沿用原生路径。
- 设置页提供本地直读、跳过其他档清单和其他档预览改读本地的计数。缺少对应方法的构建会显示不可用。播放器的本地文件状态无法计量应用总流量，打开前已入队的下载也由原生处理。

[播放器选档与直读](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/Components/VideoPlayer.java#L776-L850) · [聊天列表清单](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/Cells/ChatMessageCell.java#L6662-L6669) · [聊天列表自动预览](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/Cells/ChatMessageCell.java#L10257-L10278)

## 真机复核

1. 用一条只有中档完整缓存的视频分别离线、在线起播，确认能播放、拖动进度条，只提示一次“本地播放”。用一条无完整缓存的视频确认原生起播。
2. 联网手动选未缓存的高档，再切回缓存中档或自动档，确认高档能主动加载，回到缓存后直读。
3. 对照播放器的数据源和设备侧网络记录，分别统计当前消息的其他档位清单和视频字节。相邻媒体、缩略图和已入队的下载单独观察。插件计数只记录本地路径和过滤动作。
4. 播完退出或滑到另一条视频，确认原生预载、手动下载和批量缓存可用。

本地模拟回归可运行 `python -m unittest discover -s tests -v`。Android Full 挂钩和实际流量仍待真机验证。
