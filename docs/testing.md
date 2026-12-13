# Android test checklist / 安卓真机测试

Status: **v0.1.14 Android test preview / v0.1.14 真机待复测**. Use your own media in
Saved Messages and a private test chat. Start with one plugin enabled.

## Batch Download / 批量缓存

1. Tap Batch Download for one fresh video. Expect immediate enqueue and one short
   count/size bulletin. Repeat with a duplicated album selection, an ordinary photo
   and a file. The count and known bytes should describe only newly queued items.
2. Cache a video by tapping its native cover. Select it while the player is still
   open and again after reopening the chat. Expect “All cached”, including when
   the native final file has a collision suffix. A partially streamed video should
   enter the full queue. A full download already in progress should say
   “Downloading”. A protected-only selection should say “Nothing to cache”.
   None of these actions should open a confirmation dialog.
3. Compare native progress and cancellation with tapping a video cover. Keep an
   eye on photo behavior separately: Telegram's Downloads UI can differ by
   media type. No new gallery or Downloads file should be created.
4. In a disposable chat with Auto-save to Gallery enabled, verify that Batch Download does not save publicly. Turn it off before the native-cache test if needed.
5. Once completion is reported, enable airplane mode and play a disposable video
   in its original chat. Verify it plays from the middle as well as the start.
6. Enable Wi-Fi-only, switch to cellular, and check that a fresh batch is blocked.
   Verify the selection is retained, disable the plugin, and verify the action disappears.

## Media Organizer / 媒体整理

1. Select two original albums and one standalone item in chat action mode and tap Media Organizer.
   Check separate numbered headers and counts. On a regular phone ten square tiles should wrap
   4+4+2, flush left. In split screen check four columns while four 48dp tiles plus gutters fit,
   then three, then two. Test landscape, large text, light and dark themes.
2. Tap multiple tiles and use Move, New group or Remove. Check target highlights,
   undo, reset, and the empty editor. Scroll to the bottom, select and deselect,
   and verify that the same thumbnails stay in place. In Move, use system Back
   to return to selection, then clear selection, then dismiss the sheet.
   Repeat with a cancelled edge swipe and the navigation button. Try merge, reverse and split from a group menu.
   Verify that a cancelled sheet never opens the destination picker. Check the duration on a video and the
   icon and extension on a document. Check dark and light dialogs and spoiler placeholders.
   With auto-download off, compare native transfer state before and after opening the editor.
3. Drag immediately across a card center, a gutter, a group header and unused slots
   in the last row. Check the square placeholder, neighboring tiles and position label.
   Release and compare the resulting sequence with the last preview. Try both sides of
   a group boundary, full and incompatible groups, a singleton and the new-group target.
   Hold near the top and bottom to scroll, exit, cancel, rotate and reopen. Check that
   rejected drops preserve order and all tiles are visible after cancellation.
   Exercise Android 24+ and pre-24 drag APIs on supported hosts.
4. With a second account or a disposable group, check a read-only destination and
   protected, TTL, or paid examples that you are authorized to inspect. The action
   must be refused even if AyuGram exposes other forwarding options. Don't use
   real private material to probe this.
5. Open Share from the edited grid. Cancel the send confirmation and check the picker
   stays usable. In an authorized device test, check an ordinary target and a specific
   forum topic. Only after the last group is acknowledged should the picker return to
   the originating chat. Verify retained UI on partial failure, failed preflight,
   account switch and navigation to another page while waiting.
6. Enable Batch Download and Media Organizer together and verify the buttons do not collide. Individually
   disable/uninstall them and reopen the chat. The built-in UI should be intact.

Report mismatches with the AyuGram Full build, plugin version, Android version,
step number, and a sanitized error. No private conversation content is required.

## 测试顺序建议

先只启用「批量缓存」，拿收藏消息中的自有视频试下载、断网和拖到中段播放。
再从聊天多选栏打开「媒体整理」。选中自己的两组相册与一条单独媒体，比较拖动前后的组号和数量。
点按多选，测试移动、新建组和移除，再撤销或全部重置。滑动组标题滚动；多选时也可以滑动缩略图浏览。拖动时格子左半边插在前面，右半边插在后面；
末行空位表示追加，两组间的「＋ 新建组」用于插入新组，下一组标题表示插在该组开头，底部标题用于新建组。需要一次性分组时，在「更多 → 按数量分组」选择每组上限。在「分享至…」选择目标，到确认页取消即可完成真机编辑器走查。

## 本地回归与真机复测 / Local coverage

运行 `python -m unittest discover -s tests -v`。话题测试从整理计划打开原生选择器，
驱动两种代理回调、确认按钮和模拟请求接收端；检查普通群、General、具体话题、
缺少话题、付费、慢速、关闭和权限变更。缓存测试从多选点击进入，覆盖改名的完整文件、
不同画质的封面文档、残留活动标记、流式部分文件、真正已入队、受限媒体及 Wi-Fi 限制。
这些是源码与测试替身验证；未连接手机，也未向真实聊天发送消息。

The picker regression uses the pinned [DialogsActivity](https://github.com/AyuGram/AyuGram4A/blob/7013145676d36d82ee13c02a89f72097b7490dcd/TMessagesProj/src/main/java/org/telegram/ui/DialogsActivity.java#L6526-L6535)
and [TopicsFragment](https://github.com/AyuGram/AyuGram4A/blob/7013145676d36d82ee13c02a89f72097b7490dcd/TMessagesProj/src/main/java/org/telegram/ui/TopicsFragment.java#L843)
callback path. Local doubles cover both delegate signatures, exact stack identities,
last-group success, partial failure and a confirmation that submits no request.
Android animation, bridge behavior and native navigation remain pending.

On Android, record the Full build and plugin versions when retesting. Test Wi-Fi
loss during a batch. Wi-Fi-only guards enqueue time; native transfers can continue
after a network change. With Wi-Fi-only off, one tap can use mobile data for the
whole selection, including files of unknown size.


### Media Organizer migration checks / 媒体整理迁移检查

In an upgraded group, select media from before and after migration. Check that
both appear in the editor. Cancel the preview without sending. A partial
selection shows an excluded count. An empty selection shows one short hint.

在升级过的超级群组里，分别选择升级前、升级后的普通媒体，再混选两者。
确认都能进入整理界面，取消预览即可。原群迁移目标不匹配、已退群、
被移除或禁止转发的情况仍应拦截。刷新媒体引用时也要重新核验迁移关系。

## Cache First / 缓存优先播放

See the [compatibility notes and offline Android test](cache-first-playback.md).

## Stream Saver 0.3.0 / 全屏播放省流

- Use Wi-Fi for the [device matrix](stream-saver.md). Check a cached lower tier, two encodings at the same height, one direct source, manual changes and Auto. Refresh stats after exit. Compare per-file bytes, not recent peak.
- 使用 Wi-Fi 做[真机核对](stream-saver.md)，覆盖低档已缓存、同高度多个编码、单文件、手动切档和自动选档。退出后刷新统计，查看各文件实收增量。

- On Wi-Fi, switch from cached medium to uncached high quality, close to chat and home. Check per-file received bytes after outstanding requests settle. Repeat with each switch independently off, each boost level and 5/10/20/30 s targets. Reopen the viewer each time. A stop request counter alone does not prove cancellation.
- 用 Wi-Fi 从已缓存的中画质切到未缓存的高清，退回频道和首页，检查在途请求结束后该文件接收量是否停止增长。分别关闭两个开关，切换加速档和目标秒数，每次重新打开视频。请求停止次数仅代表发出请求。


- On Wi-Fi, disable auto-download and use an ordinary uncached long MP4. Observe received bytes during play, pause for 30 seconds, seek beyond the buffer, resume and exit. Reopen settings to inspect stream matches and holds. Repeat with a comparable uncached clip and the plugin off. The player's own buffer and already issued requests still count.
- Start an explicit download before playback, then try starting one during playback. Check that it continues after closing the viewer. Repeat with batch caching and an unrelated concurrent transfer. Test switching quality, PiP, local playback and disabling the plugin during a hold.
- 在 Wi-Fi 下关闭自动下载，用未缓存的长视频测试播放、暂停 30 秒、快进、继续和退出。观察实际接收量，重新打开插件设置查看匹配与暂缓次数。关闭插件后用同画质、相近码率的另一条未缓存视频对照。
- 分别在播放前、播放中发起手动下载或批量缓存，退出播放器后检查下载能否继续。另测并行下载、切换画质、画中画、本地视频以及暂缓期间停用插件。
