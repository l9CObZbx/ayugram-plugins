# Repository instructions

- Keep each plugin as a standalone UTF-8 Python `.plugin` including translations.
  Do not rely on cross-plugin imports, APK patches, public-file copies, a backend, or a Telegram API key.
- Treat exteraGram SDK docs and pinned AyuGram Java source as separate evidence.
  Verify hook signatures and Java class names; fail closed when unavailable.
- Do not use AyuForward or attempt to bypass native access, paid media, content protection,
  forwarding restrictions, or ephemeral media. Do not read deleted-message archives.
- Do not log media names, URLs, paths, account/peer IDs, captions, or secrets.
  Log action state, aggregate counts, and exception type only. No telemetry.
- Cache only through the account's native loader; keep source messages unchanged.
  Any sending operation requires explicit preview and confirmation and must never
  silently retry via download and reupload.
- Preserve IDs on update. Use separate hook tokens and remove/neutralize them on
  unload. Keep a no-op safe fallback for unsupported app builds.
- Test with `python -m unittest discover -s tests -v`. After every plugin change,
  run `python scripts/build_index.py` and commit the resulting index. Then run
  `python scripts/build_index.py --check`.
- Release tags match all catalog plugin versions. Keep releases marked as Android test
  previews until the device checklist is performed; do not invent a runtime result.
