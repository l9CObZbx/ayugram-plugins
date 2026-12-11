# 缓存优先播放 · Cache First

新插件 ID：ayu_cache_first_playback，首版 v0.1.0。针对 AyuGram 20261104 Full（基于 exteraGram 13.1.1）设计，尚未取得该 Full APK 或完成真机测试。

安装 plugins/ayu_cache_first_playback.plugin 前，禁用旧的 ayu_cached_fullscreen_quality，避免两个插件同时修改起播选择。两者有独立 ID，不会互相覆盖；不要删除缓存。

## 实现

仅挂钩静态 VideoPlayer.getSavedQuality(ArrayList, MessageObject) 的返回阶段。固定源码中 PhotoViewer 新建播放器时直接把该返回值传给 preparePlayer；手动切档走 setSelectedQuality，不挂钩它。按分辨率面积排序，平局比较短边，再保留原生档位。只验证原生 getDownloadUri 选择的本地资源及完整文档长度；当 URI 尚未刷新时调用原生 updateCached(true)，无效或非获选候选的 URI 和清单会恢复。不主动下载、不修改画质偏好、不替换文件。缺少完整候选或接口异常保留原生结果。只接受普通、非受保护的多档视频。

[原生查档及起播](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/Components/VideoPlayer.java#L457-L504) · [原生缓存 URI](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/Components/VideoPlayer.java#L1296-L1365)

## 最短验证步骤

禁用旧插件并启用新插件，保持离线，打开之前能手动播放已缓存中档但自动档不能播放的视频。不要先手选画质；确认是否直接播放。随后可手动切档验证原生操作不被覆盖。若仍失败，插件设置 → 查看播放结果，直接读取运行中的计数（无单独探针开关、无需重新配置）；不需要提交媒体、路径或账号信息。

本地回归：python -m unittest discover -s tests -p test_cache_first_playback.py -v。模拟测试不是 Full APK / ART 真机验证。该插件独立版本从 0.1.0 开始，下一次共同版本标签发布前需要同步版本号；本次不创建 Release。
