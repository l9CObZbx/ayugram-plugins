# Android test checklist / 安卓真机测试

Status: **v0.1.12 Android test preview / v0.1.12 真机待复测**. Use your own media in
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
2. Short-tap a tile and use Move / split or Remove. Check the duration on a video and the
   icon and extension on a document. Check dark and light dialogs and spoiler placeholders.
   With auto-download off, compare native transfer state before and after opening the editor.
3. Long-press and move across a card center, a gutter, a group header and unused slots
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
短按格子可选「移动 / 拆组」或「移除」。拖动时格子左半边插在前面，右半边插在后面；
末行空位表示追加，下一组标题表示插在该组开头，底部标题用于新建组。需要一次性分组时，在「更多 → 按数量分组」选择每组上限。在「分享至…」选择目标，到确认页取消即可完成真机编辑器走查。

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


### Media Organizer selection codes / 媒体整理排除码

With v0.1.9, try the **same** forwarded copy that native forwarding accepts.
When nothing is eligible, the dialog shows a short MO code and reason. When
only part of a selection is eligible, open **More → Excluded items** in
the editor. A group with genuine forwarding protection must still be rejected.
No send, edit, or download is needed to see these diagnostics.

单测报告请只提供 AyuGram Full 构建号和 MO 编号，不需要发聊天内容。
重点区分 MO02（副本禁止转发）、MO03（AyuGram 保留标记）、MO07（媒体特殊封装）、
MO08（要求模糊预览）、MO11（所在聊天禁止转发）和 MO14（无法核实聊天设置）。
MO 编号是插件本地诊断，不是 Telegram 服务端错误。普通转发成功不能代替重组发送的授权校验。

## Cached fullscreen quality / 全屏缓存画质（实验）

See the [compatibility notes and offline Android test](cached-fullscreen-quality.md).
