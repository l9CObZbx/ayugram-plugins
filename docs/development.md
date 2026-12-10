# Development / 开发与调试

## Sources

- [AyuGram4A public rewrite](https://github.com/AyuGram/AyuGram4A/tree/7013145676d36d82ee13c02a89f72097b7490dcd):
  source reference for the Telegram classes. This tree is **not** a verified
  source match for the November Full APK's entire plugin engine.
- [AyuGram release channel](https://t.me/s/ayugramreleases): evidence that
  2026-11-04 Full has plugins and is based on exteraGram 13.1.1; Lite lacks plugins.
- [exteraGram source reference](https://github.com/exteraSquad/exteraGram/tree/b4d852f48f2734a0bee1a74a0939be621612262a),
  [SDK documentation](https://plugins.exteragram.app/docs) and
  [SDK builds](https://github.com/exteraSquad/plugins-pysdk-builds). The standalone
  `exteraSquad/plugins-pysdk` URL did not resolve publicly during development.
- [exteraSkill reference](https://github.com/fossSquad/exteraSkill/tree/0f5bde5296ba06a3fce4751228d26acd112d51bb):
  development reference only. No external bootstrap or ADB push script is
  required. No upstream sources, skill files, or SDK are redistributed.

The MIT license covers the original standalone scripts in this repository;
it does not relicense the upstream GPL-licensed clients/skill or any SDK.
The [GNU license list](https://www.gnu.org/licenses/license-list.html#Expat) identifies
this form of MIT (Expat) as compatible with the GNU GPL.
Do not vendor upstream code in this repository without reviewing applicable terms.

## Local checks

Use Python 3.11:

```sh
python scripts/build_index.py
python scripts/build_index.py --check
python -m unittest discover -s tests -v
```

The index generator parses metadata with AST and compiles plugin syntax without
executing plugin code. Unit tests use Python or Android-bridge test doubles.
Neither test shows that a real Chaquopy/Xposed installation works.

## Release

Review the changed source, read generated index entries, run checks, and make a
tag matching both plugin versions (such as `v0.1.0`). GitHub Actions verifies
the committed index and attaches both standalone scripts and their checksums.
The catalog reads the default branch, not the Releases tag, unless explicitly
pointed at a tag. Do not publish a positive runtime claim without a device run.

## 手机调试

先用收藏消息或自己的测试群，选择小文件。若加载失败，记下 Full 版的
版本/构建号、安卓版本、插件版本、失败步骤和不含个人信息的报错类型。
能从插件管理器取得日志就用那里；已连接 ADB 时可通过
`adb logcat` 查找对应的插件名。不必发送完整日志、聊天内容、下载链接或账号凭证。
如发现异常，先禁用该插件并再次打开聊天验证客户端恢复；不要为测试清空自己的媒体缓存。

## Scope of the preview

- Wi-Fi-only checks the network while adding work, not after Telegram owns it.
- For ordinary photos, the plugin uses native photo loading and cache storage.
  Telegram's Download Manager registration is document-oriented; photo progress,
  cancel, and offline behavior need separate checks on the phone.
- Organizer sends new messages using server-side media references, without
  forward attribution. It deliberately excludes unsupported or unverified
  destinations (including forum topics, slow mode, recipients requiring a fee,
  and secret chats). A stale reference or service rejection stops remaining
  groups without downloading or reuploading. Earlier accepted groups are not
  reverted; inspect the target before manually repeating a send.
- Channel or per-message restrictions are checked before use. When comparing
  AyuGram and exteraGram, do not use the AyuForward setting as evidence that
  restricted media are eligible.
