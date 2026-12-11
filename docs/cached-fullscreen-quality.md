# 全屏缓存画质（实验）

在支持 Python 插件的 AyuGram Full 中安装并启用 `ayu_cached_fullscreen_quality`。v0.1.14 对普通视频首次全屏起播，从当前消息的原生档位中选像素数最高的完整私有成品。像素数相同时比较短边，再优先保留原生已选档。找不到合格档时继续原生起播。仅在起播前传入一个原列表中的 Quality，菜单、播放中手动切换、全局设置及消息保持原生行为。

## 入口与兼容范围

固定 exteraGram 源码中，PhotoViewer.onActionClick 为多档普通视频构建 Quality 列表，再调用五参准备方法；五参转入七参，其他调用者也可直接进入七参。七参方法在 newPlayerCreated 分支内先调用 getSavedQuality(list, currentMessageObject)，再将返回值传给 VideoPlayer.preparePlayer(list, select)。播放器在该方法内设置初始索引、选择媒体源并开始 prepare。画质菜单调用 setSelectedQuality。见 [PhotoViewer 入口](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/PhotoViewer.java#L21974-L22101)、[查看器准备方法](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/PhotoViewer.java#L11216-L11586)、[播放器起播](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/Components/VideoPlayer.java#L457-L492)。

插件按声明类、私有实例修饰符、完整参数类型和 void 返回值识别两个查看器入口，仅安装各自唯一匹配的签名。任一个保留即可建立同步调用范围，重命名无需匹配栈帧文字。起播回调同时核对 Java 线程、同一个列表（引用相等）、查看器当前消息和播放器实例，要求 ExoPlayer 尚未创建。预览、编辑、已创建的播放器、非多档、无可信上下文、消息或保护状态不明时跳过。若两个描述符都被内联或更改，或构建改用其他播放器，无法证明关联。仓库固定的 [AyuGram 公开树](https://github.com/AyuGram/AyuGram4A/tree/7013145676d36d82ee13c02a89f72097b7490dcd) 无此多档起播接口；上述 exteraGram 路径仍需在具体 Full APK 验证。

## 缓存判定

只检查原生 getDownloadUri() 选中的资源。多编码档要求全列表无清单，或能确认没有已映射轨道。若无法读取私有 trackSelector，D6 路径仅在查看器进入后换成新播放器、D6 和 D5 对应同一播放器且尚未准备时使用固定源码的新选择器语义。另一个编码可离线播放并不足以判定整档。资源必须属于当前账号、同一消息的原画或替代文档，播放器所见分辨率和字节数须匹配。见 [原生选源与手动切档](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/Components/VideoPlayer.java#L776-L854)、[清单构建](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/Components/VideoPlayer.java#L1137-L1179)、[编码与本地 URI 选择](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/Components/VideoPlayer.java#L1296-L1439)。

标准文档键可以位于原生视频或缓存目录内；其他私有目录中的文件要求当前账号文件数据库精确匹配。两者均限应用内部或主存储应用专属 files/cache 中的常规文件。支持 mp4、m4v、webm、mkv 和 mov，以及原生返回的无后缀文档键。文件名须符合原生文档键；若已重命名，当前账号原生 FilePathDatabase 的文档 ID、数据中心和视频目录类型必须映射到播放器 URI 的精确路径。只查元数据和正数长度，不读媒体内容，不创建缓存或替换 URI。公开目录、软链接、部分文件、tg URI 均回退。同长度损坏及检查后文件被移除仍须由原生播放器处理。见 [FileLoader 文档路径映射](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/messenger/FileLoader.java#L1388-L1480)。

## 真机复测（待验证）

1. 使用已有的高、中、低三档普通视频，其中只有中档已缓存。保持离线，先记下插件设置计数，退出并重新打开全屏。
2. 在点画质菜单切换之前，确认初始档显示“中等”，拖至中段和接近结尾继续播放。再手动换档，确认菜单响应且插件改选数没有因手动操作增加。关闭插件并重开同一条视频，对照原生起播。
3. 每轮重新打开设置查看增量。查看器统计两个重载，单次打开可能增加两次。起播计数在任何资格检查前增加，检查是进入本地缓存判定的次数，完整按档累计，改选按实际写入累计。查看器增加而起播为零，表示该次未经过已安装的播放器入口；起播增加而检查为零，可看禁用、无上下文、对象不匹配、保护状态等计数。检查增加而完整为零，可看 URI、目录、映射、长度等原因。只需记录构建号与计数，无需提供媒体或路径。

本地回归命令为 `python -m unittest discover -s tests -p test_cached_fullscreen_quality.py`。测试模拟 SDK 注册、嵌套 UI 和 Java 起播回调，并对临时目录中的文件进行校验。ART 装载、设备目录、离线解码和菜单显示仍待真机验证。

### 20261104 Full（v0.1.14 待真机复测）

设置截图保留 D0–D6。此构建预期显示 D0 OK、D3 LookupError、路径 D6。按上述三档离线步骤重开全屏，比较 D6 捕获、完整和改选计数。原生已选中档时改选不会增加。

D3 可用时仍核对查看器当前消息。缺少 D3 时，仅接受在同一线程、同一层查看器、同一列表上成功返回的静态 getSavedQuality(ArrayList, MessageObject)。下一次起播须匹配其返回档（含自动档空值）及当前查看器播放器。退出查看器、重复查档、匹配失败或已消费时，保留原生档位。

### 使用选择功能复测（20261104 Full）

本次真机探针在首次手选前见到 V5、V7、D5、D6、Make、Src。全程进入/返回次数为 Menu、Set 各 3/3，V5、V7、D5、D6、Make 各 4/4，Src 7/7，U2、U4 各 0/0。D3 仍缺失。该视频离线时自动档无法播放，手选唯一完整的中档可播。探针统计进程内回调，无法据此确认具体对象、文件路径或哪一项选择检查失败。

保持只读探针关闭，启用缓存选择，点「查看本次选择计数」记下基线。保持离线并从自动档重新打开视频，手选前查看起播画质并拖动播放。再次点同一项读取 D6 查档/捕获、D5 起播、检查、完整、改选和跳过原因的增量。手选一档后再点一次比较改选数。计数只保存在内存。

固定源码里只有新建播放器的查看器分支执行这对 D6/D5 调用。构造器新建轨道选择器，D5 才初始化 ExoPlayer，随后用选定档位创建源。文件数据库可将同一文档指向其他路径。上述条件在本地模拟回归中验证；手机使用了哪一种缓存布局、改选后能否离线起播仍待确认。见[播放器构造器](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/Components/VideoPlayer.java#L228-L240)、[查档及起播](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/PhotoViewer.java#L11547-L11586)。

### 只读播放探针（待 Full 真机验证）

20261104 Full 离线实测：自动档无法播放，手选已缓存中档可播。v0.1.14 设置显示查看器 2/2、D5/D6 存在、路径 D6；旧主设置行保留了打开视频前的零值。此前 D6 捕获只统计关联成功的返回，无法判断 D6 是否被单独调用。

如果上次手选过中档，先把同一个视频切回“自动”并退出全屏。然后打开插件设置里的“只读播放探针”（默认关闭），退出设置，保持离线，只重开这一个视频一次，再手选中档一次。重开设置，点「查看本次计数」并截图。旧版 v0.1.15 的主设置行可能由客户端缓存，截图里的 0 并不足以判定未触发。若要重测，关掉探针再打开。探针开启时只装计数回调，不装缓存选择和 D6 关联回调。计数留在内存，无持久记录，不读参数、结果、消息、文件、地址或媒体，不调用播放器。关闭后恢复原有设置下的选择逻辑。

面板每格为已取得注册句柄的“进入/返回回调次数”，包括 0/0。返回回调也可发生在原方法抛异常后。— 表示没有唯一匹配，? 表示查询出错，! 表示找到声明但未取得句柄。V5/V7 是原有两个查看器描述符；D5 是列表起播，D6 是原始查档调用。U2/U4 是 URI 准备方法的两参和四参重载。Make 是 ensurePlayerCreated()，Src 是四参 mediaSourceFromUri。Menu 是查看器的 chooseQuality(int)，Set 是播放器的 setSelectedQuality(int)。“切档前命中”记录本轮首次收到 Menu 或 Set 进入回调之前，有过进入回调的探针标签。未收到对照回调时显示等待。计数来自整个进程，不绑定具体视频或实例。

若 Menu 或 Set 有命中，说明至少这个手选对照收到了回调。切档前仅 U4/Make 等有命中而 D5 为零，可据此缩小起播入口调查范围。所有已注册项均为零时，仍无法区分 Full 的实际播放路径、ART 内联或此构建的 SDK 分发差异；不能据此选择其他重载来改档。固定 SDK 检查 MethodHook 覆写的前后回调，Java 桥分别以单个 MethodHookParam 调用；原插件的回调签名符合该源码。实际 Full APK 和设备 ART 路径尚未核实。

[菜单对照入口](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/PhotoViewer.java#L9103-L9114) · [播放器重载及公共准备路径](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/ui/Components/VideoPlayer.java#L380-L495) · [SDK 注册](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/plugins-pysdk/src/base_plugin.py#L760-L824) · [Java 前后分发](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/full/java/com/exteragram/messenger/plugins/xposed/PyMethodHook.kt#L110-L145)
