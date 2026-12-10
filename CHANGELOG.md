# Changelog / 更新日志

## 0.1.1 — SDK compatibility preview / SDK 兼容性测试版

- Media Organizer no longer requires `hook_utils.get_method` at import; it uses exact Java reflection when the SDK helper is unavailable. Added a full-module import regression test against the reduced SDK surface.
- 媒体整理兼容未提供 `hook_utils.get_method` 的 AyuGram SDK，新增完整模块导入回归测试。插件启动及按钮仍需真机复测。
- Batch Download has no behavior changes; its version is bumped to match the shared release tag.

## 0.1.0 — Android test preview / 安卓测试预览

- Batch Download: request native caching from selected messages.
- Media Organizer: build a proposed order and grouping before sending remote references.
- Add bilingual installation instructions, schema-1 Catalog index, cloud checks, and tag-based GitHub Releases.
- Android installation, hooks, caching, and send behavior are pending device verification.
