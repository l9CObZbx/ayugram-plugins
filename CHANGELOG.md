# Changelog / 更新日志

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
