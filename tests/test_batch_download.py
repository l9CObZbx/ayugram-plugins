"""Batch Download logic tests; Android calls are intentionally stubbed."""
import importlib.machinery
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

FILE = Path(__file__).resolve().parents[1] / "plugins" / "batch_download.plugin"


def load_plugin():
    modules = {
        "android_utils": types.SimpleNamespace(OnClickListener=lambda fn: fn, run_on_ui_thread=lambda fn: fn()),
        "base_plugin": types.SimpleNamespace(BasePlugin=object, MethodHook=object),
        "hook_utils": types.SimpleNamespace(),
        "java": types.SimpleNamespace(jclass=Mock(), jlong=int),
        "ui": types.SimpleNamespace(),
        "ui.alert": types.SimpleNamespace(AlertDialogBuilder=Mock()),
        "ui.bulletin": types.SimpleNamespace(BulletinHelper=Mock()),
        "ui.settings": types.SimpleNamespace(Switch=Mock(), Divider=Mock()),
    }
    loader = importlib.machinery.SourceFileLoader("batch_download_under_test", str(FILE))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules):
        loader.exec_module(module)
    return module


PLUGIN = load_plugin()
NS = types.SimpleNamespace


class LocalTests(unittest.TestCase):
    def test_report_mode_supports_both_chat_activity_layouts(self):
        with patch.object(PLUGIN, "reflected_field") as reflect:
            self.assertFalse(PLUGIN.is_report_screen(NS(isReport=lambda: False)))
            self.assertTrue(PLUGIN.is_report_screen(NS(isReport=lambda: True)))
            reflect.assert_not_called()
            reflect.return_value = NS(getInt=lambda chat: chat.report)
            self.assertFalse(PLUGIN.is_report_screen(NS(report=-1)))
            self.assertTrue(PLUGIN.is_report_screen(NS(report=0)))
            reflect.return_value = None
            with self.assertRaises(RuntimeError):
                PLUGIN.is_report_screen(NS())

    def test_wifi_and_metered_guards_are_independent(self):
        plugin = PLUGIN.BatchDownload()
        settings = {PLUGIN.UNMETERED: True}
        plugin.get_setting = settings.get
        ctx = Mock()
        caps = ctx.getSystemService.return_value.getNetworkCapabilities.return_value
        caps.hasTransport.return_value = True
        caps.hasCapability.return_value = False
        self.assertFalse(plugin._wifi(ctx))
        caps.hasCapability.return_value = True
        caps.hasTransport.return_value = False
        self.assertTrue(plugin._wifi(ctx))
        settings[PLUGIN.WIFI] = True
        self.assertFalse(plugin._wifi(ctx))
        caps.hasTransport.return_value = True
        self.assertTrue(plugin._wifi(ctx))

    def test_octets(self):
        self.assertEqual(PLUGIN.size_text(0), "0 B")
        self.assertEqual(PLUGIN.size_text(1536), "1.5 KiB")
        self.assertEqual(PLUGIN.size_text(2 * 1024 ** 3), "2.0 GiB")

    def test_planning_deduplicates_and_skips_ineligible(self):
        def shape(item):
            if item == "error":
                raise ValueError
            if item is None:
                return None
            return (item, 42)

        selected = ["a", "cached", "a", None, "error", "b"]
        rows, counts = PLUGIN.collect_plan(
            selected, shape, lambda row: PLUGIN.CACHED if row[0] == "cached" else PLUGIN.READY)
        self.assertEqual(rows, [("a", 42), ("b", 42)])
        self.assertEqual(dict(counts), {"ready": 2, "cached": 1, "duplicate": 1, "excluded": 1, "failed": 1})

    def test_protection_flags_and_migrated_peer(self):
        normal = NS(noforwards=False)
        protected = NS(noforwards=False, ayuNoforwards=True)
        controller = Mock()
        controller.isChatNoForwards.return_value = False
        self.assertTrue(PLUGIN.BatchDownload._peer_allowed(controller, normal))
        self.assertFalse(PLUGIN.BatchDownload._peer_allowed(controller, protected))
        migrated = NS(noforwards=False, migrated_to=NS(channel_id=1234))
        controller.getChat.return_value = protected
        self.assertFalse(PLUGIN.BatchDownload._peer_allowed(controller, migrated))
        controller.getChat.return_value = None
        self.assertFalse(PLUGIN.BatchDownload._peer_allowed(controller, migrated))

    def test_only_complete_private_native_file_is_cached(self):
        plugin, loader = PLUGIN.BatchDownload(), Mock()
        plugin._cache_directories = Mock(return_value={"/app/cache"})
        plugin._private_write_allowed = Mock(return_value=True)
        roots, key = ("/app/cache",), "2_15.mp4"
        file = loader.getPathToAttach.return_value
        loader.isLoadingFile.return_value = False
        for path, length, expected, exists, state in (
                (key, 42, 42, True, PLUGIN.CACHED),
                (key, 10, 42, True, PLUGIN.READY),
                (key, 43, 42, True, PLUGIN.READY),
                (key, 0, 0, True, PLUGIN.READY),
                (key, 42, 42, False, PLUGIN.READY),
                (key + ".temp", 42, 42, True, PLUGIN.READY),
                ("temp/" + key, 42, 42, True, PLUGIN.READY),
                ("/app/cache-public/" + key, 42, 42, True, PLUGIN.STORAGE)):
            for flag in (False, True):
                with self.subTest(path=path, length=length, expected=expected, flags=flag):
                    message = NS(messageOwner=NS(), mediaExists=flag, attachPathExists=flag)
                    row = (key, expected, message, object(), None)
                    file.getCanonicalPath.return_value = path if path.startswith("/") else "/app/cache/" + path
                    file.isFile.return_value, file.length.return_value = exists, length
                    self.assertEqual(plugin._row_state(None, loader, row, roots), state)

    def test_active_and_storage_block_do_not_probe_file(self):
        plugin, loader = PLUGIN.BatchDownload(), Mock()
        plugin._cache_directories = Mock(return_value=False)
        row = ("2_15.mp4", 42, NS(mediaExists=True, attachPathExists=True), object(), None)
        loader.isLoadingFile.return_value = True
        self.assertEqual(plugin._row_state(None, loader, row, ()), PLUGIN.STORAGE)
        loader.getPathToAttach.assert_not_called()

    def test_toolbar_uses_storage_icon(self):
        plugin = PLUGIN.BatchDownload()
        plugin._active = True
        plugin._screen_allowed = Mock(return_value=True)
        plugin._selected_messages = Mock(return_value=[NS(type=2)])
        plugin._message = NS(TYPE_PHOTO=1, TYPE_VIDEO=2, TYPE_FILE=3, TYPE_GIF=4)
        plugin._view, plugin._android = NS(VISIBLE=0), NS(dp=lambda x: x)
        plugin._buttons, plugin._reference = [], lambda obj: NS(get=lambda: obj)
        plugin._t = lambda en, zh: en
        chat, toolbar = Mock(), Mock()
        chat.getActionBar.return_value.getActionMode.return_value = toolbar
        toolbar.getItem.return_value = None
        with patch.object(PLUGIN, "jclass", return_value=NS(msg_filled_storageusage=794)) as lookup:
            plugin._sync_button(chat)
        lookup.assert_called_once_with(PLUGIN.MESSENGER + "R$drawable")
        toolbar.addItemWithWidth.assert_called_once_with(PLUGIN.ITEM, 794, 44, "Batch Download")

    def make_clickable(self, rows, states):
        plugin, chat = PLUGIN.BatchDownload(), Mock()
        plugin._active = True
        plugin._screen_allowed = Mock(return_value=True)
        plugin._storage_roots = Mock(return_value=())
        plugin._log_count = Mock()
        plugin._loader = Mock()
        plugin._wifi = Mock(return_value=True)
        plugin._t = lambda en, zh: en
        plugin._selected_messages = Mock(return_value=rows)
        plugin._candidate = Mock(side_effect=lambda _, row, reasons=None: row)
        plugin._row_state = Mock(side_effect=lambda chat, loader, row, roots, reasons=None: states[row[0]])
        chat.getActionBar.return_value.isActionModeShowed.return_value = True
        return plugin, chat

    def test_all_local_media_displays_bulletin_not_confirmation(self):
        row = ("local", 42)
        plugin, chat = self.make_clickable([row, row], {"local": PLUGIN.CACHED})
        plugin._wifi.return_value = False
        with patch.object(PLUGIN, "BulletinHelper") as bulletin, patch.object(PLUGIN, "AlertDialogBuilder", create=True) as dialog:
            bulletin.show_info.side_effect = lambda *_: chat.clearSelectionMode.assert_called_once()
            plugin._click(chat)
        bulletin.show_info.assert_called_once_with("All cached", chat)
        dialog.assert_not_called()
        plugin._wifi.assert_not_called()
        chat.onBackPressed.assert_not_called()

    def test_mixed_unavailable_media_bulletin_does_not_claim_all_cached(self):
        plugin, chat = self.make_clickable([("a", 42), ("b", 43), None, ("c", 44)], {
            "a": PLUGIN.CACHED, "b": PLUGIN.DOWNLOADING, "c": PLUGIN.STORAGE})
        with patch.object(PLUGIN, "BulletinHelper") as bulletin, patch.object(PLUGIN, "AlertDialogBuilder", create=True) as dialog:
            plugin._click(chat)
        bulletin.show_info.assert_called_once_with("Nothing to cache", chat)
        dialog.assert_not_called()

    def test_empty_selection_has_no_confirmation(self):
        plugin, chat = self.make_clickable([], {})
        with patch.object(PLUGIN, "BulletinHelper") as bulletin, patch.object(PLUGIN, "AlertDialogBuilder", create=True) as dialog:
            plugin._click(chat)
        bulletin.show_info.assert_called_once_with("Nothing to cache", chat)
        dialog.assert_not_called()
        chat.clearSelectionMode.assert_called_once()

    def test_downloading_and_cached_selection_reads_downloading(self):
        plugin, chat = self.make_clickable([("local", 42), ("stream", 43)], {
            "local": PLUGIN.CACHED, "stream": PLUGIN.DOWNLOADING})
        with patch.object(PLUGIN, "BulletinHelper") as bulletin:
            plugin._click(chat)
        bulletin.show_info.assert_called_once_with("Downloading", chat)
        chat.clearSelectionMode.assert_called_once()

    def test_finished_or_failed_selection_cleanup_still_notifies(self):
        plugin, chat = self.make_clickable([], {})
        chat.getActionBar.return_value.isActionModeShowed.return_value = False
        plugin._notice = Mock()
        plugin._finish_selection(chat, "Done")
        chat.clearSelectionMode.assert_not_called()
        plugin._notice.assert_called_once_with(chat, "Done")
        chat.getActionBar.return_value.isActionModeShowed.return_value = True
        chat.clearSelectionMode.side_effect = RuntimeError("client UI error")
        plugin._notice.reset_mock()
        plugin._finish_selection(chat, "Done")
        plugin._notice.assert_called_once_with(chat, "Done")
        chat.onBackPressed.assert_not_called()

    def test_candidate_never_unwraps_or_queues_special_media(self):
        plugin = PLUGIN.BatchDownload()
        class Photo:
            pass
        class Document:
            pass
        plugin._photo, plugin._document = Photo, Document
        plugin._loader, plugin._message = Mock(), NS(TYPE_VIDEO=1, TYPE_FILE=2, TYPE_GIF=3)
        plugin._loader.getAttachFileName.return_value = "2_15.mp4"
        document = Document()
        document.ttl_seconds = 0
        document.document = NS(key=None, size=1024)
        msg = NS(messageOwner=NS(noforwards=False, ttl=0, media=document),
                 isRestrictedMessage=False, type=1, getId=lambda: 12, getChatId=lambda: 0,
                 isSecretMedia=lambda: False, isSponsored=lambda: False,
                 shouldEncryptPhotoOrVideo=lambda: False, needDrawBluredPreview=lambda: False,
                 isSending=lambda: False, isEditing=lambda: False,
                 isSendError=lambda: False, isAnyKindOfSticker=lambda: False)
        msg.getDocument = lambda: document.document
        self.assertEqual(plugin._candidate(None, msg)[:2], ("2_15.mp4", 1024))
        msg.messageOwner.ayuNoforwards = True
        self.assertIsNone(plugin._candidate(None, msg))
        msg.messageOwner.ayuNoforwards = False
        msg.messageOwner.ayuDeleted = True
        self.assertIsNone(plugin._candidate(None, msg))
        msg.messageOwner.ayuDeleted = False
        document.extended_media = object()
        self.assertIsNone(plugin._candidate(None, msg))
        document.extended_media = None
        document.ttl_seconds = 5
        self.assertIsNone(plugin._candidate(None, msg))
        document.ttl_seconds = 0
        msg.messageOwner.media = NS(ttl_seconds=0, extended_media=document)
        self.assertIsNone(plugin._candidate(None, msg))

    def fresh_video_for_click(self, extended_media):
        class Photo:
            pass

        class Document:
            pass

        media = Document()
        media.ttl_seconds = 0
        media.extended_media = extended_media
        media.document = NS(key=None, size=2048)
        message = NS(messageOwner=NS(noforwards=False, ttl=0, media=media),
                     isRestrictedMessage=False, mediaExists=False, attachPathExists=False,
                     type=1, getId=lambda: 42, getChatId=lambda: 0,
                     isSecretMedia=lambda: False, isSponsored=lambda: False,
                 shouldEncryptPhotoOrVideo=lambda: False, needDrawBluredPreview=lambda: False,
                     isSending=lambda: False, isEditing=lambda: False,
                     isSendError=lambda: False, isAnyKindOfSticker=lambda: False,
                     isDocument=lambda: False)
        message.isVideo = lambda: True
        message.getDocument = lambda: media.document
        message.putInDownloadsStore, message.loadingCancelled = False, True
        plugin, chat = self.make_clickable([message], {})
        del plugin._candidate
        del plugin._row_state
        plugin._photo, plugin._document = Photo, Document
        plugin._message = NS(TYPE_VIDEO=1, TYPE_FILE=2, TYPE_GIF=3, isVideoDocument=lambda _: True)
        plugin._config = NS(SAVE_TO_GALLERY_FLAG_PEER=9)
        plugin._gallery = NS(needSave=Mock(return_value=False))
        plugin._loader.getAttachFileName.return_value = "private-filename.mp4"
        plugin._loader.getFileMetadataFromParent.return_value = NS(dialogId=19)
        plugin._loader.MEDIA_DIR_CACHE, plugin._loader.MEDIA_DIR_VIDEO = 1, 2
        plugin._loader.checkDirectory.side_effect = lambda kind: NS(
            getCanonicalPath=lambda: "/app/cache" if kind == 1 else "/app/files/videos")
        plugin._storage_roots.return_value = ("/app/cache", "/app/files")
        native_loader = plugin._loader.getInstance.return_value
        native_loader.isLoadingFile.return_value = False
        native_loader.getPathToAttach.return_value.getCanonicalPath.return_value = "/app/files/videos/private-filename.mp4"
        native_loader.getPathToAttach.return_value.isFile.return_value = False
        return plugin, chat

    def test_fresh_video_with_native_list_or_legacy_null_queues_immediately(self):
        for wrapper in (None, NS(isEmpty=lambda: True)):
            with self.subTest(wrapper=wrapper):
                plugin, chat = self.fresh_video_for_click(wrapper)
                with patch.object(PLUGIN, "BulletinHelper") as bulletin, patch.object(PLUGIN, "AlertDialogBuilder", create=True) as dialog:
                    plugin._click(chat)
                dialog.assert_not_called()
                plugin._loader.getInstance.return_value.loadFile.assert_called_once()
                bulletin.show_info.assert_called_once_with("Queued 1 · 2.0 KiB", chat)

    def test_partially_cached_video_with_both_flags_reaches_native_queue(self):
        plugin, chat = self.fresh_video_for_click(None)
        message, = plugin._selected_messages.return_value
        message.mediaExists = message.attachPathExists = True
        message.loadingCancelled, message.putInDownloadsStore = True, False
        message.isVideo = lambda: True
        loader = plugin._loader.getInstance.return_value
        file = loader.getPathToAttach.return_value
        file.isFile.return_value, file.length.return_value = True, 512
        with patch.object(PLUGIN, "BulletinHelper") as bulletin, patch.object(PLUGIN, "AlertDialogBuilder", create=True) as dialog:
            plugin._click(chat)
            dialog.assert_not_called()
        loader.loadFile.assert_called_once_with(message.messageOwner.media.document, message,
                                               plugin._loader.PRIORITY_NORMAL, 0)
        bulletin.show_info.assert_called_once_with("Queued 1 · 2.0 KiB", chat)

    def test_video_cover_quality_and_renamed_complete_file_win_over_loading(self):
        plugin, chat = self.fresh_video_for_click(None)
        msg, = plugin._selected_messages.return_value
        quality = NS(size=4096, key=None)
        msg.getDocument = lambda: quality
        loader = plugin._loader.getInstance.return_value
        loader.isLoadingFile.return_value = True
        file = loader.getPathToAttach.return_value
        file.getCanonicalPath.return_value = "/app/files/videos/clip (1).mp4"
        file.isFile.return_value, file.length.return_value = True, 4096
        with patch.object(PLUGIN, "BulletinHelper") as bulletin:
            plugin._click(chat)
        loader.getPathToAttach.assert_called_once_with(quality, None, False, True)
        loader.isLoadingFile.assert_not_called()
        loader.loadFile.assert_not_called()
        bulletin.show_info.assert_called_once_with("All cached", chat)

    def test_complete_private_cache_only_path_before_wifi_and_gallery_gates(self):
        plugin, chat = self.fresh_video_for_click(None)
        plugin._wifi.return_value = False
        plugin._gallery.needSave.return_value = True
        loader = plugin._loader.getInstance.return_value
        regular = loader.getPathToAttach.return_value
        cached = NS(getCanonicalPath=lambda: "/app/cache/private-filename.mp4",
                    isFile=lambda: True, length=lambda: 2048)
        loader.getPathToAttach.side_effect = lambda _, ext, force, db: cached if force else regular
        with patch.object(PLUGIN, "BulletinHelper") as bulletin:
            plugin._click(chat)
        bulletin.show_info.assert_called_once_with("All cached", chat)
        plugin._wifi.assert_not_called()
        loader.loadFile.assert_not_called()

    def test_partial_stream_is_promoted_only_if_not_already_in_downloads(self):
        for registered in (False, True):
            plugin, chat = self.fresh_video_for_click(None)
            msg, = plugin._selected_messages.return_value
            loader = plugin._loader.getInstance.return_value
            loader.isLoadingFile.return_value = True
            file = loader.getPathToAttach.return_value
            file.getCanonicalPath.return_value = "/app/cache/2_15.temp"
            file.isFile.return_value, file.length.return_value = True, 2048
            downloads = NS(downloadingFiles=[msg] if registered else [])
            with patch.object(PLUGIN, "jclass", return_value=NS(getInstance=lambda _: downloads)), patch.object(PLUGIN, "BulletinHelper") as bulletin:
                plugin._click(chat)
            self.assertEqual(loader.loadFile.call_count, int(not registered))
            bulletin.show_info.assert_called_once_with("Downloading" if registered else "Queued 1 · 2.0 KiB", chat)

    def test_real_extended_media_list_and_legacy_scalar_are_rejected(self):
        for wrapper in (NS(isEmpty=lambda: False), object()):
            with self.subTest(wrapper=wrapper):
                plugin, chat = self.fresh_video_for_click(wrapper)
                with patch.object(PLUGIN, "BulletinHelper") as bulletin, patch.object(PLUGIN, "AlertDialogBuilder", create=True) as dialog:
                    plugin._click(chat)
                dialog.assert_not_called()
                bulletin.show_info.assert_called_once_with("Nothing to cache", chat)
                plugin._log_count.assert_any_call("Batch Download checks: wrapped_or_expiring_media=1")

    def test_gallery_block_has_count_only_diagnostic_and_never_queues(self):
        plugin, chat = self.fresh_video_for_click(NS(isEmpty=lambda: True))
        plugin._gallery.needSave.return_value = True
        with patch.object(PLUGIN, "BulletinHelper") as bulletin, patch.object(PLUGIN, "AlertDialogBuilder", create=True) as dialog:
            plugin._click(chat)
        dialog.assert_not_called()
        bulletin.show_info.assert_called_once_with("Nothing to cache", chat)
        plugin._loader.getInstance.return_value.loadFile.assert_not_called()
        plugin._log_count.assert_any_call("Batch Download checks: gallery_write_enabled=1")
        self.assertNotIn("private-filename", str(plugin._log_count.mock_calls))

    def test_bridge_exception_logs_stage_but_not_exception_text(self):
        plugin, chat = self.fresh_video_for_click(NS(isEmpty=lambda: True))
        plugin._loader.getAttachFileName.side_effect = TypeError("private-filename.mp4")
        with patch.object(PLUGIN, "BulletinHelper"), patch.object(PLUGIN, "AlertDialogBuilder", create=True) as dialog:
            plugin._click(chat)
        dialog.assert_not_called()
        plugin._log_count.assert_any_call("Batch Download checks: candidate_api=1")
        self.assertNotIn("private-filename", str(plugin._log_count.mock_calls))

    def test_queue_uses_document_and_photo_native_overloads(self):
        plugin, loader = PLUGIN.BatchDownload(), Mock()
        plugin._active = True
        plugin._loader = NS(PRIORITY_NORMAL=1, PRIORITY_NORMAL_UP=2)
        plugin._screen_allowed = Mock(return_value=True)
        plugin._wifi = Mock(return_value=True)
        plugin._row_state = Mock(return_value=PLUGIN.READY)
        plugin._storage_roots = Mock(return_value=())
        plugin._notice = Mock()
        plugin._log_count = Mock()
        video = NS(loadingCancelled=True, putInDownloadsStore=False, isVideo=lambda: True)
        photo = NS(loadingCancelled=True, putInDownloadsStore=False)
        doc, size, loc = object(), object(), object()
        rows = [("v", 22, video, doc, None), ("p", 11, photo, size, loc)]
        plugin._candidate = Mock(side_effect=rows)
        chat = Mock()
        chat.getActionBar.return_value.isActionModeShowed.return_value = True
        plugin._notice.side_effect = lambda *_: chat.clearSelectionMode.assert_called_once()
        plugin._queue(chat, loader, rows, object())
        self.assertEqual([call.args for call in loader.loadFile.call_args_list],
                         [(doc, video, 1, 0), (loc, photo, None, 1, 0)])
        self.assertTrue(video.putInDownloadsStore)
        self.assertFalse(photo.putInDownloadsStore)
        self.assertFalse(video.loadingCancelled)
        plugin._notice.assert_called_once_with(chat, "Queued 2 · 33 B")

    def test_queue_does_not_bypass_network_gate_or_disabled_state(self):
        plugin, loader = PLUGIN.BatchDownload(), Mock()
        plugin._active = False
        plugin._queue(object(), loader, ["unused"], object())
        loader.loadFile.assert_not_called()
        plugin._active = True
        plugin._screen_allowed = Mock(return_value=True)
        plugin._wifi = Mock(return_value=False)
        plugin._storage_roots = Mock(return_value=())
        plugin._notice, plugin._log_count = Mock(), Mock()
        chat = Mock()
        chat.getActionBar.return_value.isActionModeShowed.return_value = True
        plugin._queue(chat, loader, ["unused"], object())
        loader.loadFile.assert_not_called()
        plugin._notice.assert_called_once_with(chat, "Check network settings")
        chat.clearSelectionMode.assert_not_called()

    def test_stale_confirmation_cannot_enqueue_or_exit_chat(self):
        row = ("a", 42)
        plugin, chat = self.make_clickable([row], {"a": PLUGIN.READY})
        chat.getActionBar.return_value.isActionModeShowed.return_value = False
        loader = Mock()
        plugin._queue(chat, loader, [row], object())
        loader.loadFile.assert_not_called()
        chat.clearSelectionMode.assert_not_called()
        chat.onBackPressed.assert_not_called()

    def test_queue_restores_flags_on_native_exception(self):
        plugin, loader = PLUGIN.BatchDownload(), Mock()
        plugin._active = True
        plugin._loader = NS(PRIORITY_NORMAL=1, PRIORITY_NORMAL_UP=2)
        plugin._screen_allowed = Mock(return_value=True)
        plugin._wifi = Mock(return_value=True)
        plugin._row_state = Mock(return_value=PLUGIN.READY)
        plugin._storage_roots = Mock(return_value=())
        plugin._notice, plugin._log_count = Mock(), Mock()
        loader.loadFile.side_effect = RuntimeError("unexpected Android overload")
        msg = NS(loadingCancelled=True, putInDownloadsStore=False, isVideo=lambda: False)
        row = ("file", 10, msg, object(), None)
        plugin._candidate = Mock(return_value=row)
        chat = Mock()
        chat.getActionBar.return_value.isActionModeShowed.return_value = True
        plugin._queue(chat, loader, [row], object())
        self.assertTrue(msg.loadingCancelled)
        self.assertFalse(msg.putInDownloadsStore)
        loader.loadFile.assert_called_once()
        plugin._notice.assert_called_once_with(chat, "Could not queue")
        chat.clearSelectionMode.assert_not_called()

    def test_native_gallery_preference_and_public_directory_block_queueing(self):
        plugin = PLUGIN.BatchDownload()
        plugin._loader, plugin._gallery = Mock(), Mock()
        plugin._loader.MEDIA_DIR_CACHE, plugin._loader.MEDIA_DIR_IMAGE = 1, 2
        plugin._loader.MEDIA_DIR_VIDEO, plugin._loader.MEDIA_DIR_DOCUMENT = 3, 4
        plugin._loader.MEDIA_DIR_FILES = 5
        plugin._loader.getFileMetadataFromParent.return_value = NS(dialogId=19)
        plugin._config = NS(SAVE_TO_GALLERY_FLAG_PEER=9)
        plugin._message = NS(isVideoDocument=lambda _: False)
        roots = ("/app/files", "/app/cache")
        dirs = {1: "/app/cache", 2: "/app/files/media", 5: "/app/files/named"}
        plugin._loader.checkDirectory.side_effect = (
            lambda i: NS(getCanonicalPath=lambda: dirs[i]) if i in dirs else None)
        chat = NS(getCurrentAccount=lambda: 2)
        row = ("image.jpg", 33, object(), object(), object())
        plugin._gallery.needSave.return_value = False
        self.assertTrue(plugin._cache_directories(chat, row, roots))
        self.assertTrue(plugin._private_write_allowed(chat, row, None))
        plugin._gallery.needSave.assert_called_once_with(
            9, plugin._loader.getFileMetadataFromParent.return_value, row[2], 2)
        plugin._gallery.needSave.return_value = True
        self.assertFalse(plugin._private_write_allowed(chat, row, None))
        plugin._gallery.needSave.return_value = False
        dirs[2] = "/app/files-public/media"
        self.assertFalse(plugin._cache_directories(chat, row, roots))
        doc = NS(isDocument=lambda: True)
        document_row = ("ordinary.pdf", 33, doc, object(), None)
        self.assertTrue(plugin._cache_directories(chat, document_row, roots))
        dirs[5] = "/public/files"
        self.assertFalse(plugin._cache_directories(chat, document_row, roots))


if __name__ == "__main__":
    unittest.main()
