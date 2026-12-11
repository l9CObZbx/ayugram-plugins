# 全屏缓存画质 / Cached fullscreen quality (experimental)

独立实验插件 ID 为 `ayu_cached_fullscreen_quality`。在支持 Python 插件的 AyuGram Full 中，用插件安装器打开同名 .plugin，启用后查看设置。开关默认开启，设置页按系统语言显示中英文。重新打开设置页可刷新本次加载以来的检查、改选、错误计数。“无可用挂钩”表示该版本的播放器或插件 SDK 未通过入口检测。

## 选择规则

仅在 PhotoViewer.preparePlayer 首次选档时读取当前账号的普通视频消息。比较传入的原生 Quality，以像素总数、短边长度排序；相同分辨率保留原生已选的合格档，否则取列表中的首个最高档。多 URI 档、转发消息、受保护或临时内容、未知保护状态都跳过。私聊需已有原生 UserFull 保护资料。选档缺少必要 API 时保留原生返回值。

候选必须是该消息原画或 alt_documents 的同一 Java 文档，且只有一个播放器实际选用的 file URI。仅接受主存储应用专属 files/cache 或内部 files/cache 下由 FileLoader.checkDirectory 返回的视频或缓存目录，文件名须与 FileLoader.getAttachFileName 及原生文档编号相符。支持 mp4、m4v、webm、mkv、mov。仅检查普通文件的元数据和正数字节数，不读取媒体内容；相同大小的损坏文件无法由长度判断识别。数据库重命名的文件、副存储卷及不能确认的路径均保留原生选择。缓存若在检查后被清理，结果取决于原生播放器。

插件只持有一处 after-hook，运行时只在需要改选时返回原列表中的对象。手动切换仍走客户端原有流程。诊断仅在设置页显示计数。禁用或卸载后，已打开播放器的现有状态由原生继续管理。

## 复核

在项目根目录运行：

    python3 -m unittest discover -s tests -p test_cached_fullscreen_quality.py

测试通过模拟 SDK 安装的回调进入真实插件，对临时目录中的真实文件执行校验。覆盖 720p 与未缓存原画、两档完整、部分文件、假本地 URI、保护状态、同大小不同文档、多 codec、账户、开关、卸载重载和签名回退。模拟不覆盖 ART、Chaquopy/Xposed 的真实调用栈、Android 文件系统布局或实际解码。

真机尚未验证。任选自己的非保护普通聊天测试视频，确认有 720p 和原画，设置原生“优先原画”。先只完整下载 720p，退出播放器，开启飞行模式并关闭 Wi-Fi，重新打开视频，核对画质，拖至中段、接近结尾继续播放。重新打开插件设置核对改选计数。第二轮联网完整缓存更高档，退出后断网重开，核对更高档；测试中手动切换一次。关闭插件后重开同一视频，对照原生结果。若显示已挂钩但检查数一直为零，该构建的调用路径尚未得到证实。

## 源码依据

- SDK 与生命周期基线：https://github.com/l9CObZbx/ayugram-plugins/tree/v0.1.9
- 固定 PhotoViewer：https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/PhotoViewer.java#L11582-L11586
- 固定 VideoPlayer：https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/Components/VideoPlayer.java#L829-L837
- 原生文件命名与目录：https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/messenger/FileLoader.java
