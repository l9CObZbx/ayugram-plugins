# 缓存优先播放 · Cache First

插件 ID 为 `ayu_cache_first_playback`。0.1.5 是 AyuGram 20261104 Full 的安卓测试预览。若已装旧的 `ayu_cached_fullscreen_quality`，先在插件页停用旧插件，以免两者同时选档。

## 播放与请求

- 打开普通多档视频时，沿用缓存优先选档。核对账号、文档、原生本地文件 URI 和完整文件长度，再按分辨率选择最高的完整缓存档。
- 起播时把同一次调用的原画质列表、缓存档和播放器配对。验证起播可用本地文件后，再尝试读取查看器状态来显示提示。下方源码链接为公开的 exteraGram 13.2.2 参考实现，AyuGram Full 的接口仍需真机验证。
- 首次起播和手动选择完整缓存档都使用本地文件。播放器给这次选档构建 HLS 清单时，插件只跳过同一个全屏播放器的这一次调用。联网时手动选择未缓存档走原生播放，切回自动时重新查找完整缓存。离线且正在本地播放时，手动点未缓存档会继续播放当前缓存，避免留下切档请求或记住这次选择。
- 播放器成功采用已核验的本地文件后，等全屏查看器就绪，在上方用 Telegram 原生提示显示“本地播放”。样式跟随 Telegram 主题，英文界面显示“Playing from cache”。“查看播放结果”可区分本地直读、原生提示显示和提示异常。
- 当前消息正在本地播放时，按账号、会话、消息以及文档 ID 和数据中心匹配请求。跳过原生聊天列表请求的其他档位清单，把同一消息的其他档位自动视频预览改用本地文件。相邻视频预载、手动下载和批量缓存沿用原生路径。
- 在插件设置的“查看播放结果”里，可以看最近一条合格多档视频的本地播放状态，以及观察到的各档原生文件进度。退出和重开同一视频会保留进度，打开另一条视频会换成新记录。进度是已加载的文件大小，可能包含原本已有的部分缓存。打开前已入队的下载仍由原生处理。缺少对应方法的构建会在设置页显示不可用。

[播放器选档与直读](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/Components/VideoPlayer.java#L776-L850) · [聊天列表清单](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/Cells/ChatMessageCell.java#L6662-L6669) · [聊天列表自动预览](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/Cells/ChatMessageCell.java#L10257-L10278)

## 真机复核

1. 用一条只有中档完整缓存的视频分别离线、在线起播，确认能播放、拖动进度条，只提示一次“本地播放”。用一条无完整缓存的视频确认原生起播。
2. 断网时手动点未缓存的高档，确认提示“该画质未缓存”，中档继续播放。联网手动选未缓存高档，确认能主动加载，再切回缓存中档或自动档，确认回到本地直读。
3. 联网重开同一条只有中档完整缓存的视频，退出后打开“查看播放结果”，检查最近视频的画质和各档文件进度。验证实际新增网络字节时，对照设备侧网络记录。
4. 播完退出或滑到另一条视频，确认原生预载、手动下载和批量缓存可用。

本地模拟回归可运行 `python -m unittest discover -s tests -v`。Android Full 挂钩和实际流量仍待真机验证。
