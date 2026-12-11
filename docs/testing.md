# Android test checklist / 安卓真机测试

Status: **v0.1.8 device retest pending / v0.1.8 真机待复测**. Use your own media in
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

1. In an ordinary test chat select standalone media and an album. The default display should keep original album boundaries and show photo/video thumbnails when available. Tap a thumbnail, drag to another position, then try sorting and removing a single item.
2. Choose a group size and verify every group header and member updates in place. Try manual split/join, 11 compatible items, and a GIF (must be sent alone). Source messages must remain unchanged.
3. Use Share to open the native chat picker. If the build still cannot open it, report the displayed P code and verify the Saved Messages fallback opens a separate send confirmation. Try Saved Messages, then an ordinary group where you may send the selected media. Cancel once
   before confirmation; confirm once and verify actual groups/order in the target.
   Try an older album to exercise expired references. Only explicit file-reference errors allow one refresh/retry of the rejected group. Never download/reupload as a fallback; never retry an unknown send outcome.
   Repeat in an open forum: explicitly select General, then a named topic. Verify
   the preview names the chosen topic and ID. Check the album order, group sizes,
   empty captions and absence of attribution in each destination. A forum chat
   selection without a topic must stop. Close the chosen topic between preview
   and confirmation; the send should stop without redirecting to General.
4. With a second account or a disposable group, check a read-only destination and
   protected, TTL, or paid examples that you are authorized to inspect. The action
   must be refused even if AyuGram exposes other forwarding options. Don't use
   real private material to probe this.
5. Enable both plugins and verify the buttons do not collide. Individually
   disable/uninstall them and reopen the chat. The built-in UI should be intact.

Report mismatches with the AyuGram Full build, plugin version, Android version,
step number, and a sanitized error. No private conversation content is required.

## 测试顺序建议

先只启用「批量缓存」，拿收藏消息中的自有视频试下载、断网和拖到中段播放。
然后试「媒体整理」：选 3 张自己的图片，拖动第 3 张到最前面，把每组数量设成 2；
确认预览是「2 + 1」，第一次点取消，第二次确认发送到收藏消息。最后再尝试普通群。

For an ordinary forwarded copy of your own media, select the copy in its current chat and verify the editor can show it if Telegram still permits forwarding. After a full successful send, verify the notice is transient and the original selection is cleared; cancel and failed/partially successful sends must preserve selection.

## 本地回归与真机复测 / Local coverage

运行 `python -m unittest discover -s tests -v`。话题测试从整理计划打开原生选择器，
驱动两种代理回调、确认按钮和模拟请求接收端；检查普通群、General、具体话题、
缺少话题、付费、慢速、关闭和权限变更。缓存测试从多选点击进入，覆盖改名的完整文件、
不同画质的封面文档、残留活动标记、流式部分文件、真正已入队、受限媒体及 Wi-Fi 限制。
这些是源码与测试替身验证；未连接手机，也未向真实聊天发送消息。

On Android, record the Full build and plugin versions when retesting. Test Wi-Fi
loss during a batch. Wi-Fi-only guards enqueue time; native transfers can continue
after a network change. With Wi-Fi-only off, one tap can use mobile data for the
whole selection, including files of unknown size.


### Media Organizer selection codes / 媒体整理排除码

With v0.1.8, try the **same** forwarded copy that native forwarding accepts.
When nothing is eligible, the dialog shows a short MO code and reason. When
only part of a selection is eligible, open **Why items were excluded** in
the editor. A group with genuine forwarding protection must still be rejected.
No send, edit, or download is needed to see these diagnostics.

单测报告请只提供 AyuGram Full 构建号和 MO 编号，不需要发聊天内容。
重点区分 MO02（副本禁止转发）、MO03（AyuGram 保留标记）、MO07（媒体特殊封装）、
MO08（要求模糊预览）、MO11（所在聊天禁止转发）和 MO14（无法核实聊天设置）。
MO 编号是插件本地诊断，不是 Telegram 服务端错误。普通转发成功不能代替重组发送的授权校验。
