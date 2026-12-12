# 流量监控 · Traffic Monitor

插件 ID 为 `ayu_traffic_monitor`。0.2.0 是 AyuGram Full 的安卓测试预览，可以与「缓存优先播放」一起启用。

## 查看流量

点屏幕右侧的 **↕ 网络** 打开面板，长按可以换边。聊天和全屏播放器内都可以使用。插件设置中可以隐藏悬浮球，也可以直接打开面板。

| 面板项目 | 含义 |
| --- | --- |
| 应用流量 | Android 对当前应用 UID 的收发速率，每秒刷新。包含协议开销。 |
| 文件 | 按文件显示最近五分钟的下载和上传。文件名可用时显示文件名，其余用会话编号区分。视频文档匹配成功时标记原生或转码档和分辨率；原生入口能验证时标记预读。 |
| 实收 | 插件从 Telegram 文件响应观察到的数据量。已经缓存的部分可以计入原生文件进度。HTTP 文件显示客户端提供的进度。 |
| 上传进度 | 由客户端原生上传进度提供。使用新收到的进度差计算速率，首次观察到的累计上传进度可能含续传前的数据。 |
| 未归属 | 应用速率超过 32 KiB/s，且附近未观察到同方向文件传输时，记录时间和速率。这是待定位的波动，具体请求类型仍未知。 |

文件数据和应用总流量来自两种计数。它们的采样时机和口径不同，有文件活动时也可能同时存在其他流量。应用外的流量由设备侧工具查看。

记录限于插件运行期间的内存，点击「清空」或禁用插件可移除。插件只读取原生的传输元数据和数据长度，文件名只供应用内查看。下载、上传和缓存行为均由 AyuGram 处理。

## 视频请求来源

「追踪视频来源」默认开启。点视频下载记录展开，查看能匹配到的频道或群名、消息编号、首次观察到有效分片前的原生进度，以及最多八个 Telegram 类名和方法名。关闭追踪会清空记录，保留基础流量统计。清空记录不会取消下载。

- 在请求入口采样调用栈，按账号与文件匹配 12 秒内的请求，双方均有消息标识时再校验消息。请求本身不会增加实收，只有文件响应才计入。预览与实际下载异步发生，多个入口可共用同一任务，来源只供排查。无法判断时显示未知。
- 播放器串流包含全屏等场景；下载队列可能来自手动或批量。已有进度可能来自本次监控开始前，不能据此断定断点续传。缺少原生字段或消息上下文时省略相应信息。
- 对比开启和关闭列表自动播放的两次进频道操作，再手动点一个视频，检查来源、展开详情、滚动更新、清空及关闭追踪。分享截图前遮挡文件名和聊天信息。

[串流和下载入口](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/messenger/FileLoader.java#L1212-L1225) · [AyuGram 旧版串流接口](https://github.com/AyuGram/AyuGram4A/blob/7013145676d36d82ee13c02a89f72097b7490dcd/TMessagesProj/src/main/java/org/telegram/messenger/FileLoader.java)

## 真机复核

1. 在收藏消息打开一段未缓存的小视频，点悬浮球，查看原生或转码档、进度和实收。之后打开同一视频的完整缓存，查看是否还有该文件的实收增量。
2. 上传一个自己的小文件到收藏消息，确认 `↑` 行记录文件名、上传进度和完成状态。
3. 清空面板，返回收藏消息，只打开列表。出现网络波动时先看「文件」，再看「未归属」。用应用速率对照状态栏总速率。
4. 在全屏播放器与聊天之间切换并测试横屏。分别禁用悬浮球和插件，确认面板入口和浮层按设置工作。

接口对照 [exteraGram 下载分片](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/messenger/FileLoadOperation.java#L1865-L1897)、[exteraGram 文件进度回调](https://github.com/exteraSquad/exteraGram/blob/b4d852f48f2734a0bee1a74a0939be621612262a/TMessagesProj/src/main/java/org/telegram/messenger/ImageLoader.java#L2199-L2225) 和 [Android TrafficStats](https://developer.android.com/reference/android/net/TrafficStats#getUidRxBytes(int))。本地回归使用替身，AyuGram 20261104 Full 的真机界面和回调仍待复核。
