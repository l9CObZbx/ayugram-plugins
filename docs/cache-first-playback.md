# 缓存优先播放 · Cache First

插件 ID 为 `ayu_cache_first_playback`。在 AyuGram 20261104 Full 上，用户已确认 0.1.0 可以自动选中已缓存的中档并离线播放。0.1.1 延用该选择逻辑，命中时显示一次短提示“已缓冲”（英文界面为“Cached”）。提示表示已选到完整文件。0.1.1 的安卓运行效果与实际流量仍待真机验证。

旧的 `ayu_cached_fullscreen_quality` 已从当前分支和订阅目录下架。若手机已安装旧插件，请在插件页卸载或禁用，避免两个插件同时修改起播选择。不需要清理缓存。

## 起播行为

PhotoViewer 新建多档播放器时，将 D6（`getSavedQuality(ArrayList, MessageObject)`）的返回值直接交给 `preparePlayer`。插件只为普通、非受保护的多档视频选档，核对账户、文档、本地 URI 及完整文件长度。按分辨率面积排序，平局比较短边，再保留原生档位。没有完整候选时保留原生结果。[PhotoViewer 起播入口](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/PhotoViewer.java#L11582-L11586) · [原生选档](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/Components/VideoPlayer.java#L457-L504)

一个画质可以包含多种编码，即使其中一个文件完整，原生播放器仍会构建 HLS 清单；是否采用 HLS 还取决于轨道信息。0.1.1 只在同一 UI 线程的首次选择（`start=true`）中，对同一播放器、原画质列表和获选档复核本地源，然后让这一调用的 `makeManifest` 返回空。原生播放器因此用 `getDownloadUri()` 直读该文件。所有画质和编码保留，后续手动切档仍能生成清单。若 Full 构建无法挂钩对应私有方法，设置页会显示“本地直读不可用”，D6 选档与提示仍可使用。[手动与起播分支](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/Components/VideoPlayer.java#L776-L850) · [本地源选择](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/Components/VideoPlayer.java#L1296-L1315) · [SDK 反射挂钩](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/plugins-pysdk/src/base_plugin.py#L834-L869) · [SDK UI 回调](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/plugins-pysdk/src/android_utils.py#L66-L75)

全屏查看器还会在后台队列中预载相邻视频（槽位非 0，优先级 LOW，类型 10）。聊天列表可请求最高档和缩略档的清单，行内预览也可能读取缩略档视频。清单请求本身不足以证明整段高画质视频被重新下载。这些路径独立于当前视频的 D6 命中，并与原生下载或预览共用加载器。插件保留这些请求，也保留手动下载和 Batch Download 的队列。[相邻视频预载](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/PhotoViewer.java#L17633-L17660) · [按文件复用下载](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/messenger/FileLoader.java#L883-L907) · [聊天列表清单](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/Cells/ChatMessageCell.java#L6662-L6669) · [行内预览](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/Cells/ChatMessageCell.java#L10257-L10278)

## 真机复核

1. 在离线状态下打开仅完整缓存中档的视频。确认自动播放，只出现一次“已缓冲”。退出再打开，应再提示一次。
2. 对含多编码的缓存档，检查插件设置 → 查看播放结果中的“本地直读”计数。单编码档本来就直读文件，只增加“命中缓存”。
3. 恢复网络，手动切换高档，再切回自动。检查画质列表、播放与提示次数。对仅部分缓存或无缓存的视频，检查原生起播且无缓存提示。
4. 用同一聊天中的其他文件测试手动下载、Batch Download 与列表预览。在线流量需在设备上分别观察；命中次数无法换算为节省的字节数。

本地回归命令为 `python -m unittest discover -s tests -p test_cache_first_playback.py -v`，使用目录内的插件入口与 Android 桥接模拟。本次只更新 Cache First 到 0.1.1，无共同版本标签。
