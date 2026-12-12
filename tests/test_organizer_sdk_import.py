"""Run the real plugin import with a reduced SDK, then exercise hook setup."""
import importlib.machinery
import importlib.util
from pathlib import Path
import sys
from types import ModuleType
import unittest
from unittest.mock import Mock, patch

SOURCE = Path(__file__).resolve().parents[1] / "plugins/media_organizer.plugin"


class OrganizerSDKImportTest(unittest.TestCase):
    def load(self, methods, *, sdk_lookup=None, sdk_field=None):
        # Model the device's module surface; no Android functionality is simulated.
        klass = Mock()
        klass.getDeclaredMethods.return_value = methods

        def module(name, **attrs):
            result = ModuleType(name)
            vars(result).update(attrs)
            return result

        def jclass(name):
            if name == "org.telegram.ui.ChatActivity":
                return Mock(getClass=lambda: klass)
            return object()

        hook_utils = module("hook_utils")
        if sdk_lookup is not None:
            hook_utils.get_method = sdk_lookup
        if sdk_field is not None:
            hook_utils.get_private_field = sdk_field
        modules = {
            "android.content": module("android.content", ClipData=object),
            "android.content.res": module("android.content.res", Resources=object),
            "android.os": module("android.os", Build=object, Bundle=object),
            "android.view": module("android.view", DragEvent=object, View=object),
            "android.widget": module("android.widget", LinearLayout=object, ScrollView=object, TextView=object),
            "android_utils": module("android_utils", OnClickListener=object, OnLongClickListener=object,
                                    run_on_ui_thread=lambda fn: fn()),
            "base_plugin": module("base_plugin", BasePlugin=object, MethodHook=object),
            "hook_utils": hook_utils,
            "java": module("java", cast=Mock(), dynamic_proxy=lambda _: object, jclass=jclass),
            "java.lang": module("java.lang", Long=int),
            "java.lang.ref": module("java.lang.ref", WeakReference=object),
            "ui.settings": module("ui.settings", Switch=Mock(), Divider=Mock()),
            "ui.alert": module("ui.alert", AlertDialogBuilder=object),
        }
        loader = importlib.machinery.SourceFileLoader("organizer_sdk_import_test", str(SOURCE))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        plugin = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, modules | {loader.name: plugin}):
            loader.exec_module(plugin)
        return plugin, klass

    @staticmethod
    def method(name="updateSelectedMessageReactions", *params):
        return Mock(getName=lambda: name, getParameterTypes=lambda: params)

    def test_device_profile_imports_and_installs_exact_zero_arg_hook(self):
        overload = self.method("updateSelectedMessageReactions", object())
        correct = self.method()
        plugin, _ = self.load([overload, self.method("other"), correct], sdk_field=Mock())
        instance = plugin.MediaOrganizer()
        instance.hook_method = Mock()
        instance.on_plugin_load()
        self.assertTrue(instance.active)
        self.assertIs(instance.hook_method.call_args.args[0], correct)
        correct.setAccessible.assert_called_once_with(True)
        overload.setAccessible.assert_not_called()

    def test_uses_sdk_helpers_when_available(self):
        expected = self.method()
        lookup, field = Mock(return_value=expected), Mock(return_value=2)
        plugin, klass = self.load([], sdk_lookup=lookup, sdk_field=field)
        self.assertIs(plugin._selection_method(), expected)
        klass.getDeclaredMethods.assert_not_called()
        chat = object()
        self.assertEqual(plugin._selection_field(chat, "reportType"), 2)
        field.assert_called_once_with(chat, "reportType")

    def test_no_matching_hook_fails_closed(self):
        plugin, _ = self.load([self.method("updateSelectedMessageReactions", object())])
        instance = plugin.MediaOrganizer()
        instance.hook_method = Mock()
        instance.on_plugin_load()
        self.assertFalse(instance.active)
        instance.hook_method.assert_not_called()

    def test_report_mode_supports_both_chat_activity_layouts(self):
        from types import SimpleNamespace
        field = Mock(side_effect=lambda chat, name: chat.report)
        plugin, _ = self.load([], sdk_field=field)
        self.assertFalse(plugin._is_report_screen(SimpleNamespace(isReport=lambda: False)))
        self.assertTrue(plugin._is_report_screen(SimpleNamespace(isReport=lambda: True)))
        field.assert_not_called()
        self.assertFalse(plugin._is_report_screen(SimpleNamespace(report=-1)))
        self.assertTrue(plugin._is_report_screen(SimpleNamespace(report=0)))
        with self.assertRaises(AttributeError):
            plugin._is_report_screen(SimpleNamespace())

    def test_private_field_fallback_resolves_declared_field(self):
        plugin, klass = self.load([])
        field = klass.getDeclaredField.return_value
        field.get.return_value = -1
        chat = object()
        self.assertEqual(plugin._selection_field(chat, "reportType"), -1)
        klass.getDeclaredField.assert_called_once_with("reportType")
        field.setAccessible.assert_called_once_with(True)
        field.get.assert_called_once_with(chat)
