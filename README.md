# AyuGram Plugins

[简体中文](README.zh-CN.md) · [Android testing](docs/testing.md) · [Development & debugging](docs/development.md) · [Changelog](CHANGELOG.md)

Separate, unofficial Python plugins for Android. No bot, separate APK, server,
API key, telemetry, or third-party Python requirements.

| Plugin | What it does |
| --- | --- |
| [Batch Download](plugins/batch_download.plugin) | Select media from a chat to request native caching, with an offline-cache icon, non-blocking empty-state feedback, an immediate count/size bulletin, and an optional Wi-Fi guard. |
| [Media Organizer](plugins/media_organizer.plugin) | Start with the original album boundaries, and reorder or regroup on a thumbnail grid before choosing a permitted chat or explicit forum topic in the native picker. Original messages stay untouched. |
| [Cached fullscreen quality](plugins/ayu_cached_fullscreen_quality.plugin) | Experimental: prefer the highest verified complete local video quality on fullscreen startup; leave manual switching and unsupported builds alone. [Details and Android testing](docs/cached-fullscreen-quality.md). |
| [Cache First · 缓存优先播放](plugins/ayu_cache_first_playback.plugin) | Independent v0.1.0 preview for AyuGram 20261104 Full: prefer complete cached video at startup. Disable the older cached fullscreen plugin before enabling this one. [Details](docs/cache-first-playback.md). |

**Compatibility:** use a plugin-capable AyuGram **Full** build, not Lite. The
2026-11-04 Full release is based on exteraGram 13.1.1. Source review and Python
tests are not a substitute for Android runtime testing. Both plugins are a
**device-test preview**. This project is not affiliated with AyuGram, exteraGram,
or Telegram.

## Installation and updates

1. In the repository's **Releases** section, open the newest test release and
   download the individual `.plugin` asset, not the source ZIP. If a release
   hasn't been published, install a raw `.plugin` from the table above.
2. In AyuGram Full use **Settings → Plugins → Install from file** if available;
   otherwise open the downloaded `.plugin` in AyuGram. Review the source and
   the security report before confirming. A Git-based repository can require
   **Unknown sources**. Prefer enabling this only while installing an audited
   plugin.
3. Enable each plugin independently and open an ordinary chat. Long-press a
   media message, then add more messages if desired. Use the plugin's action in
   the selection bar. Follow the [device checklist](docs/testing.md) before
   using it for a large batch.
4. To update manually, install a newer version with the same plugin ID. Disable
   or uninstall a plugin under **Plugins** to stop its hooks. This does not
   undo downloads or messages that the user previously confirmed.

With Wi-Fi-only off, tapping Batch Download can use cellular data for the entire selection.

## Catalog

If your Full build displays **Plugins → Catalog → Repositories**, add this
repository's HTTPS GitHub URL. The default branch contains
[`extera-plugins.json`](extera-plugins.json) in the official schema-1 format.
For exteraGram builds which fall back to jsDelivr, specifying the explicit
`/tree/main` branch may help; the mirror can lag. If the Catalog or repository
menu is absent, install manually. Custom Git catalogs on the released AyuGram
build still require device verification.

Media stays in the selected account's native Telegram cache. If Telegram's
Save to Gallery settings could send a request to public storage, the plugin
skips the affected media. The organizer
does not use AyuForward or download/upload as a workaround. Protected, expired,
view-once, secret, or other unsupported media must not be processed in a way
that bypasses native restrictions.

[Official AyuGram releases](https://t.me/s/ayugramreleases) ·
[exteraGram SDK](https://plugins.exteragram.app/docs) ·
[Catalog spec](https://plugins.exteragram.app/docs/plugin-repositories)
