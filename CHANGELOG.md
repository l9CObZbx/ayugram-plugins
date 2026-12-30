# Changelog / 更新日志

## Unreleased / 未发布

- Forward Guard 0.1.3 keeps the single-message forward icon dim through the popup animation and reads action IDs from the live menu.
- 禁用受限转发 0.1.3 同步快捷图标的动画状态，从当前菜单读取转发图标和文案，避免弹出后恢复正常亮度。

- Forward Guard 0.1.2 dims protected popup actions in place and uses native selection toolbar state.
- 禁用受限转发 0.1.2 保留弹出菜单中转发项的位置并置灰，多选栏使用原生禁用样式。

- Forward Guard 0.1.1 checks both popup paths and blocks the single-message recipient picker. Android verification pending.
- 禁用受限转发 0.1.1 同时检查两种弹出菜单，补拦截单条消息的转发对象选择页。待真机复测。

- Removed Stream Saver from the repository and subscription catalog. Uninstall any existing copy in AyuGram.
- 已从仓库和订阅目录移除「全屏播放省流」。已安装的版本请在 AyuGram 中手动卸载。

## Video Cover Info 0.1.4 — Android compatibility preview / 安卓兼容验证版

- Match the native before/after drawing callbacks by Java invocation identity instead of Python thread-local state, which can disappear between JNI calls. Preserve native controls during animation and retain the existing media restrictions. Reproduced and verified with a native-thread host regression; device verification remains pending.
- 用 Java 绘制调用身份配对前后回调，避免两次 JNI 进入 Python 时丢掉画面状态。继续避让原生动画和按钮，不改变媒体限制。原生线程回归已验证，Android 真机待复验。

## Video Cover Info 0.1.3 — Android compatibility preview / 安卓兼容验证版

- Distinguish the centered native play/download control from the upper-left labels. Add only missing information in a free rectangle, without covering native progress or duplicating the total. The diagnostics page shows only local, aggregate drawing outcomes.
- 区分封面中央按钮和左上信息栏，有空位才补缺失的标签。保留原生进度和总量；诊断仅显示本地分类计数。20261104 Full 待真机复验。

## Video Cover Info 0.1.2 — Android compatibility preview / 安卓兼容验证版

- Observe the framework's chat-cell drawing callback rather than the optional inner overlay pass. Draw only where the native cell rendered its cover. Open **Live diagnostics** for current state; the normal settings list is cached by the client.
- 改用聊天气泡的框架绘制入口，仅在原生封面已绘出时补缺失标签。点「查看实时诊断」可读取当前状态。20261104 Full 待真机复验。

## Video Cover Info 0.1.1 — Android compatibility preview / 安卓兼容验证版

- Accept empty native extended-media lists on ordinary video messages, without exposing restricted media. Probe optional UI fields independently and report the failing stage in Settings.
- 修复普通视频的空扩展媒体列表被误判为受限的问题，并在设置里显示兼容性失败阶段。保留原生下载与播放行为，20261104 Full 真机待复验。

## Video Cover Info 0.1.0 — Android test preview / 安卓测试预览

- Fill missing duration and the cover-download document's size without changing playback or native progress. Unknown values are omitted.
- 补显普通聊天视频缺失的时长和封面下载大小。保留原生倒计时和下载进度，未知值不显示。

## Media Organizer 0.3.2 — Android test preview / 安卓测试预览

- Forward single videos and same-album video groups in source order by message ID. The preview shows which fraction of video groups use native forwarding. Merged or reordered groups retain their edited layout. Video quality options and cache reuse need device verification.
- 单个视频和保持原顺序的同相册视频组使用原生转发，隐藏来源和说明。合并或调序的组按编辑结果发送。请求提交后即可返回，全部成功后退出多选。需要刷新媒体引用时按来源批量查询。画质档位和缓存复用待真机验证。

## Cache First 0.2.9 — Android test preview / 安卓测试预览

- Verify active full-screen local playback for notices when the chat spoiler flag remains unset. Keep preview and quality selection unchanged.
- 带剧透遮罩的单档视频在全屏实际播放完整本地文件后可补提示。保持列表遮罩和选档逻辑不变。

## Cache First 0.2.8 — Android test preview / 安卓测试预览

- Check a player handed to the viewer for verified local playback. Report file checks in diagnostics.
- 全屏接手已有播放器时补查单档视频，核验完整本地文件后提示一次。播放诊断增加文件核验结果。

## Cache First 0.2.7 — Android test preview / 安卓测试预览

- Use the same “Playing locally” notice for verified single- and multi-quality playback. Wait for the viewer and recheck the active file before notifying.
- 单画质和多画质视频统一使用「本地播放」提示。等待全屏界面就绪，核实当前文件后再提示。

## Cache First 0.2.6 — Android test preview / 安卓测试预览

- For visible media with extra labels, check message and chat visibility with the client. Only select a verified cached native menu entry. Keep native sources, manifests and access restrictions intact.
- 带其他标记的可见视频由客户端核实消息和群组限制，仅从原生菜单选择已经完整缓存的档位。保留原生播放源、清单和权限检查。

## Cache First 0.2.5 — Android test preview / 安卓测试预览

- Distinguish native spoiler reveal from hidden media for visible videos with only a sensitivity label. Report separate skip reasons without recording restriction text.
- 对仅带敏感标记且当前可见的视频，区分已揭开和仍隐藏的遮罩。分别显示查档跳过原因，不记录限制原文。

## Cache First 0.2.4 — Android test preview / 安卓测试预览

- Check single-tier groups and the native cache directory. Verify local media items for missing notices. Separate recent startup checks by conversation type without storing identifiers.
- 单档也查完整缓存，补查原生缓存目录。根据播放器实际文件补充本地播放提示。诊断区按会话类型保留最近六次查档结果，不记录会话标识。

## Cache First 0.2.3 — Android test preview / 安卓测试预览

- Recognize legacy message and document layers in groups and channels. Use boxed chat IDs and report the latest startup selection or skip reason in playback diagnostics.
- 兼容群组和频道里的旧版消息与视频格式，适配频道 ID 参数类型。播放诊断显示最近一次起播选档或跳过原因。

## Stream Saver 0.3.4 / Traffic Monitor 0.2.15 — Android test preview / 安卓测试预览

- Retain verified streams across presentation changes. Gate new requests on pause and playback progress, including empty reader queues. Report available quality tiers.
- 保留已核实的播放任务，按暂停状态和播放进度控制补充请求，显示可选画质。共享和手动下载仍交给客户端。
- Reuse verified static viewer thumbnails while visible. Report missing previews directly in transfer rows.
- 复用全屏播放器正在显示且已核实的静态缩略图，文件行直接显示缺图原因。

## Stream Saver 0.3.3 / Traffic Monitor 0.2.14 — Android test preview / 安卓测试预览

- Support older message layers and missing quality helpers. Count distinct MP4 requests per playback. Respect sub-chunk budgets and retain exit state across deferred reader retries.
- 兼容旧版消息和部分缺失的画质接口，统计本次请求的不同 MP4 文件数。按剩余预算暂缓补充，保留延迟释放期间的退出标记。
- Correct photo checks, match video covers, reuse local thumbnails, number transfers, and reduce duplicate scans. Add an optional lightweight bubble.
- 修正普通照片检查，匹配视频封面并复用本地小图。增加传输编号，减少重复扫描，新增可选轻量悬浮球。

## Stream Saver 0.3.2 — Android test preview / 安卓测试预览

- Use the native quality menu independently of forwarding permission for authorized playback. Read back the starting selection and retry once if still on Auto. Distinguish stream-created download entries from explicit downloads.
- 已获准播放的视频可独立按原生画质菜单选档。起播后确认选中档位，仍为自动时重试一次。区分播放器创建的下载记录和手动下载。

## Stream Saver 0.3.1 / Traffic Monitor 0.2.13 — Android test preview / 安卓测试预览

- Check the viewer message at saved-quality lookup. Install quality hooks independently, limit the first verified stream batch before UI sampling and check ownership before deferred release. Show live counters in a timestamped dialog.
- 在读取画质偏好时核验全屏消息，各画质入口独立安装。首次采样前限制已核实的播放任务并发，延迟释放播放器前补查任务归属。统计改为点击时读取并显示时间。
- Use boxed channel IDs and support static ephemeral checks. Explain missing local previews while keeping access checks and local-only display.
- 兼容频道 ID 和临时消息检查接口。区分封面受限、接口不可用和缺少本地缩略图，保留权限检查，仅使用本地图片。

## Traffic Monitor 0.2.12 — Android test preview / 安卓测试预览

- Use native translation and opacity animations for the traffic bubble. Resize once per expansion or collapse, reuse the tint and let touches outside the reveal pass through to chat.
- 悬浮球改用原生位移和透明度动画，展开和收起各调整一次宽度。复用底色，过渡时未展开区域的滑动交给聊天页。

## Stream Saver 0.3.0 — Android test preview / 安卓测试预览

- Prefer complete local files, pin a starting tier by network and use the native direct source for a selected group. Preserve manual quality changes. Add reader-level tracking, manual queue guards and a settings refresh action.
- 完整缓存优先，按网络固定起播画质，选中档位后使用原生单文件路径。保留手动切档。增加播放器读取入口识别、手动入队保护和统计刷新。

## Traffic Monitor 0.2.11 — Android test preview / 安卓测试预览

- Recover the current message from the viewer field when its getter is unavailable. Refresh expired message references and reuse local video covers and native download thumbnails without requesting media.
- 兼容播放器消息读取接口缺失的版本，重新匹配失效的消息引用。补查本地视频封面与原生下载列表缩略图缓存，不发起额外下载。

## Stream Saver 0.2.1 — Android test preview / 安卓测试预览

- Recognize native preloads promoted to playback without a download token. Respect short range boundaries, watch deferred viewer releases and retain exit tracking on timing or refill errors. Show aggregate diagnostics and sampled peak player buffer.
- 识别没有下载标记、转为播放的原生预加载任务。按实际剩余范围限制补充，监听播放器延迟释放。读取进度或调度失败时保留退出检查。设置页增加累计统计和播放器提前缓冲峰值。

## Stream Saver 0.2.0 — Android test preview / 安卓测试预览

- Track viewer and stream closure independently of network callbacks. Recheck ownership before requesting cancellation. Add independent stop and buffer switches, scoped Media3 targets and temporary per-refill concurrency limits.
- 退出清理不再依赖下一次网络回调，取消前重新检查任务归属。增加独立的退出停止和提前缓冲开关，可选 5、10、20、30 秒。按实际分片临时限制本次补充的并发，不改全局下载加速。

## Traffic Monitor 0.2.10 — Android test preview / 安卓测试预览

- Undo 0.2.9's visibility handoff. Keep the chat bubble and frost in place, and follow the viewer backdrop opacity with only the upper tint on supported builds.
- 撤销 0.2.9 的跨窗口隐藏逻辑，主页面悬浮球和磨砂层保留。支持的版本仅调整全屏球的底色透明度，避免退出时整个球短暂消失。

## Traffic Monitor 0.2.9 — Android test preview / 安卓测试预览

- Hide the underlying bubble during full-screen viewing. Keep its frost registered and restore visibility during viewer detach to reduce tint flashes.
- 全屏查看图片或视频时隐藏下层悬浮球，保留主页面磨砂层。退出时直接交接显示，减少半透明底色叠加造成的闪烁。

## Traffic Monitor 0.2.8 — Android test preview / 安卓测试预览

- Keep the main bubble mounted while a reusable viewer bubble shares its screen position, drag settings and traffic sample. Use the viewer root when available to avoid the photo fade.
- 主页面悬浮球保持原位，全屏球复用同一份流量数据和屏幕位置。拖动后双向同步，兼容版本避开图片淡入淡出层。

## Traffic Monitor 0.2.7 — Android test preview / 安卓测试预览

- Keep the heartbeat visible with native line segments and move the direction arrow beside the speed. Use a translucent tint with native frost on supported chats and dialog lists.
- 悬浮球改用原生线段绘制心跳，移除旧的双向箭头。方向移到网速旁。底色改为半透明渐变，兼容的聊天页和会话列表叠加原生磨砂效果。

## Traffic Monitor 0.2.6 — Android test preview / 安卓测试预览

- The blue waveform expands inward to show the faster direction, then contracts after the six-second peak. Turn off Hide when idle to keep the waveform visible.
- 蓝色波形悬浮球向内展开，显示速度较高的方向。峰值保留六秒后收起。关闭「空闲时隐藏」可常驻显示波形球。

## Stream Saver 0.1.0 — Android test preview / 安卓测试预览

- New optional plugin for full-screen online video. Defers speculative refills, yields to manual and batch transfers, and reports session counters locally.
- 新增独立的全屏播放省流插件。按需补充视频数据，手动下载与批量缓存优先，设置内可查看本次启用以来的统计。

## Media Organizer 0.3.1 — Android test preview / 安卓测试预览

- Keep the media grid in place when selecting items. System Back leaves the destination chooser for a move, then clears selection before closing the editor.
- 切换多选时保持网格位置。选择移动目标时返回会保留已选项，多选时返回会取消选择，再次返回才关闭抽屉。

## Media Organizer 0.3.0 — Android test preview / 安卓测试预览

- Edit in a Telegram bottom sheet. Drag tiles immediately, tap to select across groups, move to a highlighted group, or create groups. Undo up to 30 edits or restore the opening selection. Destination confirmation is unchanged.
- 整理页改用原生底部抽屉。直接拖动或点按多选，支持批量移动、新建组、移除和组菜单。可撤销最近 30 步，全部重置可找回移除项。保留发送前确认。

## Media Organizer 0.2.1 — Android test preview / 安卓测试预览

- Allow eligible older media in a verified successor supergroup. Show one short hint for empty selections and a skipped count for partial selections.
- 修复普通群升级后旧媒体被误拦的问题。部分可用时仅显示跳过数量，全部不可用时仅提示一句原因。

## Traffic Monitor 0.2.5 — Android test preview / 安卓测试预览

- Reuse verified static previews on native download rows, match cached image thumbnails, and keep source metadata when video attributes are unavailable.
- 匹配原生下载行的静态封面和本地图片缩略图。视频属性读取失败时保留消息来源。回调报错时显示方法和异常类型。

## Traffic Monitor 0.2.4 — Android test preview / 安卓测试预览

- Separate unfinished and completed transfers. Match observed video files against chat cells and native download lists, retry local covers and explain missing previews.
- 未完成任务置顶，已完成记录单独分组。通过聊天消息和原生下载列表补充视频信息，重试本地封面并提示缺失原因。

## Traffic Monitor 0.2.3 — Android test preview / 安卓测试预览

- Center both empty states and remove the unused thumbnail gap from unattributed rows.
- 两个标签页的空列表提示居中显示，未归属记录不再预留封面位置。

## Traffic Monitor 0.2.2 — Android test preview / 安卓测试预览

- Use Telegram’s native bottom sheet. Show local thumbnails, chat sources, duration and progress. Mark inferred matches with ≈ and skip ambiguous matches.
- 流量监控使用 Telegram 原生底部面板，展示本地封面、聊天来源、时长和进度。推测的聊天来源标记 ≈，多个候选时不猜测。

## Cache First 0.2.2 / Traffic Monitor 0.2.1 — Android test previews

- Cache First uses native playback controls for local previews and removes the extra quality badge. 本地预览复用原生播放状态，移除右上角画质标识。
- Traffic Monitor hides at idle, shows speed and peak rates, remembers drag position and follows viewer transitions. The modal bottom panel supports dragging the handle, outside taps and Back. 流量监控增加峰值提醒、拖动贴边、播放器窗口切换跟随和可收起的底部面板。

## Cache First 0.2.1 — Android test preview / 安卓测试预览

- Show the best verified local quality on video covers. Allow eligible static covers to preview a complete local variant when both autoplay switches are enabled. Keep the native download target.
- 多画质视频封面可显示最高完整缓存档。两个自动播放开关均开启时，允许普通静态封面预览本地缓存，保留原下载目标。

## 0.2.0 — Android test preview / 安卓测试预览

- Cache First adds an opt-in local-only chat preview mode and a cache notice switch. 缓存优先播放增加仅本地自动预览和提示开关。
- Traffic Monitor adds expandable video request details and a trace switch. 流量监控支持展开视频来源、已有进度和调用栈，可关闭追踪。
- Batch Download can skip metered networks before queuing. 批量缓存增加计费网络限制，入队后仍由客户端处理。
- Media Organizer adds icon-only previews and larger tiles. 媒体整理可关闭缩略图或放大网格。
- All four plugin IDs and previous setting keys are preserved. 保留原安装 ID 和旧设置键。

## Traffic Monitor 0.1.0 — Android test preview / 安卓测试预览

- Add an in-app traffic bubble with native download and upload details, app traffic rates, and a separate history of spikes without a matching file event.
- 新增网络传输悬浮球，显示原生下载和上传详情、应用网速，以及没有匹配文件事件的波动记录。

## Cache First 0.1.7 — Android test preview / 安卓测试预览

- Show the same native cache notice when a single-quality video starts from a verified complete local file. Keep native playback and downloads for these videos.
- 单档视频从已核验的完整本地文件起播时，也显示原生“本地播放”提示。此类视频沿用原生播放和下载。

## Cache First 0.1.6 — Android test preview / 安卓测试预览

- Distinguish original and transcoded renditions in diagnostics and count observed video payloads by file. Skip the current video's automatic opening warmup for another rendition when a verified complete copy is available.
- 诊断区分原生档和转码档，并按文件统计观察到的视频数据。当前视频已有完整缓存时，跳过同一视频其他档的自动开场预读。

## Cache First 0.1.5 — Android test preview / 安卓测试预览

- Pair the verified cache choice with the native player preparation before checking viewer accessors. Add a viewer field fallback and identify failed playback and bulletin stages in diagnostics.
- 把已经核验的缓存档与实际起播的播放器和原画质列表配对。查看器访问器不可用时尝试读取原生字段，诊断显示直读和提示失败的具体阶段。

## Cache First 0.1.4 — Android test preview / 安卓测试预览

- Use Telegram's themed success and error bulletins above the video. Confirm the native local-selection branch without reflecting into Media3 source creation, and wait for the full-screen viewer before showing the notice.
- 改用 Telegram 原生的成功和错误短提示，显示在播放器上方。直接用原生选档分支确认本地直读，并等全屏查看器就绪后显示。

## Cache First 0.1.3 — Android test preview / 安卓测试预览

- Show a green local-playback bulletin above the video controls. Keep the cached rendition when an unavailable rendition is selected offline, and show file progress for the most recently opened multi-quality video in plugin settings.
- “本地播放”改为播放器上方的绿色短提示。离线点选未缓存档位时继续播放当前缓存。插件设置显示最近一条多档视频的本地播放状态和观察到的文件进度。

## Cache First 0.1.2 — Android test preview / 安卓测试预览

- Play complete local video on startup and on a cached quality switch. While the current video uses that file, skip its other variants’ chat manifests and reuse the file for its chat autoplay preview. Show “Playing from cache” after native source selection.
- 起播或切到完整缓存档时直接读文件。当前视频本地播放时，跳过其其他档位的聊天清单，并让聊天预览复用本地文件。播放器采用本地文件后提示“本地播放”。

## Cache First 0.1.1 — Android test preview / 安卓测试预览

- Show a short “Cached” toast once per cache-first startup. A verified multi-codec hit uses the player's local direct source at initial selection. Manual quality selection and downloads keep their native paths.
- 完整缓存命中时提示一次“已缓冲”。多编码档首次起播可跳过 HLS 清单，直接读取已核验的本地文件。仅更新本插件，无共同版本标签。

## Unreleased — Retire the old playback plugin / 下架旧播放插件

- Remove Cached fullscreen quality from the current branch and catalog. Keep the independent Cache First plugin and both other plugins unchanged.
- 下架旧版全屏缓存画质，保留新版缓存优先播放、批量缓存和媒体整理。历史标签保留。

## 0.1.19 — Isolate cached-quality checks / 修复缓存检查中断

- Read native lists with their Java accessors and isolate unavailable rendition checks. Verify the selected URI against its native path and complete private file.
- 单个画质检查异常不再中断扫描。真机待验证，其余两个插件仅同步版本号。

## 0.1.18 — Correct ordinary-video eligibility / 修正普通视频误跳过

- Permit eligible forwarded copies, verify incoming private-chat identities, and handle the absence of a full profile in verified Saved Messages. Explicit content protections and cache checks remain in place.
- 拆分跳过原因；本次仍待真机确认。其余插件仅同步版本号。

## 0.1.17 — Prefer complete cache on verified startup path / 起播优先完整缓存

- Bind the current message and native quality list to the newly created fullscreen player, and recognize verified complete private files at the native mapped path. Add fresh selection counters.
- 真机已确认起播入口；本次自动改选及离线播放仍待真机验证。其他插件仅同步版本号。

## 0.1.16 — Fresh playback counters / 实时读取起播计数

- Tap Show current counts to read the same live probe session without relying on cached settings rows. Playback is unchanged.
- 修正探针计数可能显示旧值。不是自动选档修复；其他插件仅同步版本号。

## 0.1.15 — Passive playback diagnostics / 只读起播诊断

- Optional in-memory counters compare native fullscreen startup with a manual quality change. Diagnostic mode pauses automatic cache selection and does not inspect media.
- 这不是自动选档修复。20261104 Full 真机待测；其余两个插件仅同步版本号。

## 0.1.14 — Fullscreen cache selection / 全屏缓存选档

- Android test preview. When the viewer message getter is absent, bind the native saved-quality lookup to its scoped startup call. Settings show the active path and capture count.
- 其他两个插件仅同步版本号。20261104 Full 离线起播与手动切档待真机复测。

## 0.1.13 — Read-only player diagnostics / 播放器只读诊断

- Adds startup failure stages and read-only Java declaration checks to the cache-quality settings.
  No video playback or private media access is needed to read the diagnostic report.
- 在全屏缓存画质设置页增加播放器接口诊断。选档逻辑未改；另两个插件仅同步版本号。

## 0.1.12 — Fullscreen cached startup / 全屏缓存起播

- Select a verified local quality at native player startup within the active PhotoViewer call. Add per-stage settings counters and offline regression coverage. Android test preview.

## 0.1.11 — Cached fullscreen quality in the catalog / 全屏缓存画质加入目录

- Adds the experimental Cached fullscreen quality plugin to the catalog and release.
  Android compatibility remains unverified; unsupported builds leave native playback unchanged.
- 可从订阅目录安装全屏缓存画质试验插件。批量缓存和媒体整理仅同步版本号。

## 0.1.10 — Android test preview / 安卓待测

- Short-tap an organizer tile for move, split and remove actions. Drag over a card,
  group header or unused slot to preview insertion with a square placeholder.
- 全部组获服务器确认后，普通目标与话题目标按原选择器身份返回分享前页面。
  Batch Download 仅同步版本号。真机待测项目见[测试清单](docs/testing.md)。

## 0.1.9 — Android grid editor preview / 安卓网格编辑器待测

- Media Organizer opens a four-column gallery with explicit album boundaries. Drag to insert,
  append or create a group. Tap a thumbnail for preview and accessible move/remove actions.
- 四列方格按实测宽度缩为三列或两列。格子两侧标记插入位置；不兼容和已满的组会提示原因。
  Batch Download 仅同步版本号。真机验收步骤见 [测试清单](docs/testing.md)。

## 0.1.8 — Media Organizer diagnostics / 媒体整理诊断

- Media Organizer reports short, localized MO codes for selection exclusions, including
  mixed selections. Existing checks and sending behavior are unchanged.
- 媒体整理细分选中项的排除原因。真实的转发限制照常拦截，批量缓存仅同步版本号。

## 0.1.7 — Android test preview / 安卓待测

- Media Organizer carries the native forum selection into the send confirmation,
  each regrouped request and its reference retry. General requires explicit selection.
- Batch Download checks the cover's document and complete private file before queue
  activity. Tap to enqueue with a short count/size notice. Wi-Fi checks still apply.
- 媒体整理支持明确选择的 General 和具体话题。批量缓存优先核实原生完整文件，
  按实际入队数量和大小轻提示。仅源码与模拟验证，真机待复测。

## 0.1.6 — Verified cache completion and forwarded copies / 完整缓存与转发副本

- Batch Download checks native activity state and the expected length of the final private attachment instead of treating Android existence flags or partial files as proof of completion.
- Media Organizer can preview eligible copies with empty file references and refreshes the selected copy in its own chat, never the original forwarded post. It now explains why an item is excluded.
- Full send success uses a transient notice and clears the original selection when it has not changed. Cancel, failure and partial success preserve selection.
- 修复未完整缓存的视频被误判。整理以当前聊天的可转发副本为准；成功后轻提示并退出原多选，取消、失败或部分成功不退出。真机待复测。

## 0.1.5 — Cache eligibility and reference refresh / 缓存判定和引用刷新

- Batch Download accepts the empty extended-media list used by newer client builds for ordinary videos. Cache destination and media protection checks are unchanged; diagnostics expose only aggregate skip reasons.
- Media Organizer refreshes original message metadata and retries the rejected group once on an explicit expired/empty/invalid file reference. Revalidates source and destination and retains request IDs, without downloading or reuploading files. No retry for unknown send outcomes.
- 修复普通视频被误排除。媒体整理遇到明确的引用失效会刷新原消息的引用并重试一组一次；不下载或上传文件。Android 真机待复测。

## 0.1.4 — Native selection and share compatibility / 多选和分享兼容性

- Batch Download clears native chat selection after a handled cache action and uses short, accurate bulletins. Canceling a new batch preserves selection.
- Media Organizer can open the native picker on builds without the Java forward-mode constant. If the picker cannot open, Saved Messages is available as an explicit fallback with send confirmation.
- 缓存操作完成后退出多选，取消则保留。媒体整理兼容更多客户端的聊天选择器；打开失败时可先确认再发到收藏消息。Android 真机待复测。

## 0.1.3 — Cache and organizer UX / 缓存和媒体整理体验

- Batch Download uses an offline-cache icon and transient feedback when there is nothing to queue.
- Media Organizer starts from the original album boundaries, shows larger native thumbnails, and previews regrouping in the editor. GIFs are eligible as single messages when permitted.
- The native chat picker opens directly; only a concise send confirmation remains. Group media permissions are checked by type, and send failures distinguish stale references, permissions, grouping, and unconfirmed requests.
- 离线缓存替换图标和空结果提示；媒体整理支持原相册预览、拆分合并、动图单发和原生聊天选择器。Android 新交互须真机复测。

## 0.1.2 — Selection toolbar compatibility / 多选工具栏兼容性

- Both plugins use the public `ChatActivity.isReport()` when available, with the older `reportType` layout as a fallback. Neither plugin enables its action in report mode.
- 两款插件兼容不同客户端的举报模式检测 API，修复私有字段缺失时入口可能不显示的问题。真机上按钮是否出现仍待验证。

## 0.1.1 — SDK compatibility preview / SDK 兼容性测试版

- Media Organizer no longer requires `hook_utils.get_method` at import; it uses exact Java reflection when the SDK helper is unavailable. Added a full-module import regression test against the reduced SDK surface.
- 媒体整理兼容未提供 `hook_utils.get_method` 的 AyuGram SDK，新增完整模块导入回归测试。插件启动及按钮仍需真机复测。
- Batch Download has no behavior changes; its version is bumped to match the shared release tag.

## 0.1.0 — Android test preview / 安卓测试预览

- Batch Download: request native caching from selected messages.
- Media Organizer: build a proposed order and grouping before sending remote references.
- Add bilingual installation instructions, schema-1 Catalog index, cloud checks, and tag-based GitHub Releases.
- Android installation, hooks, caching, and send behavior are pending device verification.
