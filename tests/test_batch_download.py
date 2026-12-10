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
        "ui.settings": types.SimpleNamespace(Switch=Mock()),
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
        rows, skipped, failed = PLUGIN.collect_plan(selected, shape, lambda row: row[0] != "cached")
        self.assertEqual((rows, skipped, failed), ([("a", 42), ("b", 42)], 3, 1))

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

    def test_cached_and_active_native_entries(self):
        loader = Mock()
        loader.isLoadingFile.return_value = True
        message = NS(mediaExists=False, attachPathExists=False)
        row = ("native_key", 42, message, object(), None)
        self.assertFalse(PLUGIN.BatchDownload._available(loader, row))
        loader.getPathToAttach.assert_not_called()
        loader.isLoadingFile.return_value = False
        message.mediaExists = True
        self.assertFalse(PLUGIN.BatchDownload._available(loader, row))
        message.mediaExists = False
        loader.getPathToAttach.return_value.isFile.return_value = True
        self.assertFalse(PLUGIN.BatchDownload._available(loader, row))
        loader.getPathToAttach.return_value.isFile.return_value = False
        self.assertTrue(PLUGIN.BatchDownload._available(loader, row))

    def test_queue_uses_document_and_photo_native_overloads(self):
        plugin, loader = PLUGIN.BatchDownload(), Mock()
        plugin._active = True
        plugin._loader = NS(PRIORITY_NORMAL=1, PRIORITY_NORMAL_UP=2)
        plugin._screen_allowed = Mock(return_value=True)
        plugin._wifi = Mock(return_value=True)
        plugin._available = Mock(return_value=True)
        plugin._notice = Mock()
        plugin._log_count = Mock()
        video = NS(loadingCancelled=True, putInDownloadsStore=False, isVideo=lambda: True)
        photo = NS(loadingCancelled=True, putInDownloadsStore=False)
        doc, size, loc = object(), object(), object()
        rows = [("v", 22, video, doc, None), ("p", 11, photo, size, loc)]
        plugin._candidate = Mock(side_effect=rows)
        plugin._queue(object(), loader, rows, object())
        self.assertEqual([call.args for call in loader.loadFile.call_args_list],
                         [(doc, video, 1, 0), (loc, photo, None, 1, 0)])
        self.assertTrue(video.putInDownloadsStore)
        self.assertFalse(photo.putInDownloadsStore)
        self.assertFalse(video.loadingCancelled)

    def test_queue_does_not_bypass_network_gate_or_disabled_state(self):
        plugin, loader = PLUGIN.BatchDownload(), Mock()
        plugin._active = False
        plugin._queue(object(), loader, ["unused"], object())
        loader.loadFile.assert_not_called()
        plugin._active = True
        plugin._screen_allowed = Mock(return_value=True)
        plugin._wifi = Mock(return_value=False)
        plugin._notice, plugin._log_count = Mock(), Mock()
        plugin._queue(object(), loader, ["unused"], object())
        loader.loadFile.assert_not_called()

    def test_queue_restores_flags_on_native_exception(self):
        plugin, loader = PLUGIN.BatchDownload(), Mock()
        plugin._active = True
        plugin._loader = NS(PRIORITY_NORMAL=1, PRIORITY_NORMAL_UP=2)
        plugin._screen_allowed = Mock(return_value=True)
        plugin._wifi = Mock(return_value=True)
        plugin._available = Mock(return_value=True)
        plugin._notice, plugin._log_count = Mock(), Mock()
        loader.loadFile.side_effect = RuntimeError("unexpected Android overload")
        msg = NS(loadingCancelled=True, putInDownloadsStore=False, isVideo=lambda: False)
        row = ("file", 10, msg, object(), None)
        plugin._candidate = Mock(return_value=row)
        plugin._queue(object(), loader, [row], object())
        self.assertTrue(msg.loadingCancelled)
        self.assertFalse(msg.putInDownloadsStore)


if __name__ == "__main__":
    unittest.main()
