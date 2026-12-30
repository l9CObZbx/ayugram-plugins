# Android test checklist / 安卓真机测试

Status: **v0.1.14 Android test preview / v0.1.14 真机待复测**. Use your own media in
Saved Messages and a private test chat. Start with one plugin enabled.

## Video Cover Info / 视频封面信息

1. In Full 20261104, open ordinary uncached and cached videos, with autoplay on and off. Check that the supplement does not duplicate the native timer or size.
2. For a multivariant clip, compare against the native cover download's total size rather than the size of the selected playback quality. Start and cancel a small test download; native controls must still work.
3. Scroll away and return, then disable the plugin. Check that reused cells never retain the prior clip's label and that disabled behavior matches the native UI.
4. 窄相册格优先时长；未揭示剧透、阅后即焚和未解锁付费媒体不能被补显。云端检查未替代本组手机验证。

5. If no label appears after scrolling a normal chat video into view, reopen plugin settings and tap **Live diagnostics / 查看实时诊断**. Record only the version and the reported stage, not chat details.

6. Try a clip with its download/play button centered and one with the small upper-left download button. Check cached videos, an active download showing a total, and an album tile showing only a percentage. Where geometry permits, absent values may appear to either side of a button or just under the native label; no icon, progress, timer, or total should be covered or duplicated.

The host suite also creates one native C thread and invokes the Python before/after
callbacks separately. This reproduced the old missing-label/no-outcome symptom,
and now verifies a drawn label that still leaves the animated button unobstructed.
It does not replace verification on AyuGram Android.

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
   forum topic. Check that the picker returns when the first request is queued.
   Clear the selection only on full success. Check the accepted group count on
   partial failure, and verify that navigation or account changes never pop a different screen.
6. Enable Batch Download and Media Organizer together and verify the buttons do not collide. Individually
   disable/uninstall them and reopen the chat. The built-in UI should be intact.

Report mismatches with the AyuGram Full build, plugin version, Android version,
step number, and a sanitized error. No private conversation content is required.

## 测试顺序建议

先只启用「批量缓存」，拿收藏消息中的自有视频试下载、断网和拖到中段播放。
再从聊天多选栏打开「媒体整理」。选中自己的两组相册与一条单独媒体，比较拖动前后的组号和数量。
点按多选，测试移动、新建组和移除，再撤销或全部重置。滑动组标题滚动；多选时也可以滑动缩略图浏览。拖动时格子左半边插在前面，右半边插在后面；
末行空位表示追加，两组间的「＋ 新建组」用于插入新组，下一组标题表示插在该组开头，底部标题用于新建组。需要一次性分组时，在「更多 → 按数量分组」选择每组上限。在「分享至…」选择目标，到确认页取消即可完成真机编辑器走查。

### 媒体整理 0.3.2

关闭自动下载，选择一个允许转发、仅中档已完整缓存的视频。先确认原消息能离线播放。
联网后单独发到收藏消息，确认框应显示「原生转发 1/1 组视频」。收到成功提示后重新进入收藏，
检查来源、说明和画质菜单，再断网播放并拖动进度，观察是否提示「本地播放」。
同一个原相册保持顺序再试一次。合并不同相册或颠倒组内顺序时，检查提示、分组和排列是否符合预览。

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

## Forward Guard / 禁用受限转发

- 点按受限消息，等一秒让菜单动画结束，检查转发图标仍为半透明且不可用。再点普通消息，转发应保持正常亮度。分别检查快捷图标和文字菜单。
- Wait one second after tapping a protected message. Check the shortcut and text row stay dim, then verify a normal message still offers forwarding.

- 在测试频道开关内容保护，重新进入聊天。分别检查点按单条消息的弹出菜单（含长按转发图标）、长按多选菜单、快捷图标、侧边箭头、多选栏和全屏查看器。普通消息仍可转发。菜单和多选栏的转发保留原位、置灰，点击和长按均不能打开选择页或触发下载重传，复制链接、本地保存和手动上传保持原状。
- 在允许转发的频道测试单条受保护消息。混选时整批阻止，取消选中受限项后普通项应恢复转发。禁用插件后重新进入聊天复测。
- Test channel and individual protection in the menu, quick actions, selection bar and viewer. Verify no automatic reupload, normal forwarding after deselection, unchanged local saves and manual uploads, and native behavior after disabling and reopening the chat.
