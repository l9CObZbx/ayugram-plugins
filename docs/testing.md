# Android test checklist / 安卓真机测试

Status: **v0.1.6 device retest pending / v0.1.6 真机待复测**. Use your own media in
Saved Messages and a private test chat. Start with one plugin enabled.

## Batch Download / 批量缓存

1. On Wi-Fi start with one own, fresh, uncached video whose cover shows the native download button; the cache preview should offer to queue it. Play part of an uncached video first and verify it still offers the queue rather than reporting all cached. Then select two small videos, a photo, a document, and an album. Invoke
   Batch Download. Check that the dialog's count and known total match selection
   and that an album item is not counted twice.
2. Start one of the videos manually first. Invoke Batch Download again; the
   running video should not start again. Repeat with only cached items and then with no eligible items; each case should exit multi-select without leaving the chat, then show a short bulletin. Canceling a real queue confirmation must preserve selection.
3. Compare native progress and cancellation with tapping a video cover. Keep an
   eye on photo behavior separately: Telegram's Downloads UI can differ by
   media type. No new gallery or Downloads file should be created.
4. In a disposable chat with Auto-save to Gallery enabled, verify that Batch Download does not save publicly. Turn it off before the native-cache test if needed.
5. Once completion is reported, enable airplane mode and play a disposable video
   in its original chat. Verify it plays from the middle as well as the start.
6. Enable Wi-Fi-only, switch to cellular, and check that a fresh batch is blocked.
   Dismiss confirmation, disable the plugin, and verify the action disappears.

## Media Organizer / 媒体整理

1. In an ordinary test chat select standalone media and an album. The default display should keep original album boundaries and show photo/video thumbnails when available. Tap a thumbnail, drag to another position, then try sorting and removing a single item.
2. Choose a group size and verify every group header and member updates in place. Try manual split/join, 11 compatible items, and a GIF (must be sent alone). Source messages must remain unchanged.
3. Use Share to open the native chat picker. If the build still cannot open it, report the displayed P code and verify the Saved Messages fallback opens a separate send confirmation. Try Saved Messages, then an ordinary group where you may send the selected media. Cancel once
   before confirmation; confirm once and verify actual groups/order in the target.
   Try an older album to exercise expired references. Only explicit file-reference errors allow one refresh/retry of the rejected group. Never download/reupload as a fallback; never retry an unknown send outcome.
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
