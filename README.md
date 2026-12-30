# AyuGram Plugins

[简体中文](README.zh-CN.md) · [Android testing](docs/testing.md) · [Development & debugging](docs/development.md) · [Changelog](CHANGELOG.md)

Separate, unofficial Python plugins for Android. No bot, separate APK, server,
API key, telemetry, or third-party Python requirements.

| Plugin | What it does |
| --- | --- |
| [Forward Guard](plugins/ayu_forward_guard.plugin) | Dim protected forward actions and block the entire selection if any item is protected. Local saves are unchanged. |
| [Batch Download](plugins/batch_download.plugin) | Queue selected media with optional Wi-Fi and unmetered network checks. |
| [Media Organizer](plugins/media_organizer.plugin) | Arrange albums and confirm the destination. Switch to icons or larger tiles. |
| [Cache First](plugins/ayu_cache_first_playback.plugin) | Prefer complete cached videos and optionally restrict chat autoplay to local files. [Details](docs/cache-first-playback.md) |
| [Video Cover Info](plugins/ayu_video_cover_info.plugin) | Fill in missing duration and cover-download size for ordinary chat videos without changing playback. |
| [Traffic Monitor](plugins/ayu_traffic_monitor.plugin) | Tap a video transfer to inspect its likely source, initial progress and call stack. [Details](docs/traffic-monitor.md) |

**Playback settings** Keep automatic downloads off. To preview local videos, turn on Cache First → Autoplay cached videos only and Power Saving → Autoplay Videos, then reopen the chat. Traffic Monitor hides when idle and shows transfers from 128 KiB/s by default. The two selection tools are optional.

**Compatibility:** use a plugin-capable AyuGram **Full** build, not Lite. The
2026-11-04 Full release is based on exteraGram 13.1.1. Source review and Python
tests are not a substitute for Android runtime testing. The plugins are a
**device-test preview**. This project is not affiliated with AyuGram, exteraGram,
or Telegram.

## Installation and updates

1. In the repository's **Releases** section, open the newest test release and
   download the individual `.plugin` asset, not the source ZIP. If a release
   does not include the current plugin, use the catalog or the raw `.plugin` above.
2. In AyuGram Full use **Settings → Plugins → Install from file** if available;
   otherwise open the downloaded `.plugin` in AyuGram. Review the source and
   the security report before confirming. A Git-based repository can require
   **Unknown sources**. Prefer enabling this only while installing an audited
   plugin.
3. Enable each plugin independently and open an ordinary chat. Video Cover Info
   adds missing labels without an extra tap. For Batch Download and Media
   Organizer, select media and use the action in the selection bar. Follow the
   [device checklist](docs/testing.md) before using it for a large batch.
4. To update manually, install a newer version with the same plugin ID. Disable
   or uninstall a plugin under **Plugins** to stop its hooks. This does not
   undo downloads or messages that the user previously confirmed.

With Wi-Fi-only off, tapping Batch Download can use cellular data for the entire selection.

## Catalog

If your Full build displays **Plugins → Catalog → Repositories**, add this
repository's HTTPS GitHub URL. The default branch contains
[`extera-plugins.json`](extera-plugins.json) in the official schema-1 format.
Catalog updates are always published on `main`, with the `.plugin` file and
its regenerated `extera-plugins.json` committed together. Keep the same
repository subscription URL and refresh the catalog to see updates. A single
index lists only the current version of each plugin ID, not its version history.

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
