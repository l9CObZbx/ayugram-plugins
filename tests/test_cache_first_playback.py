"""Regression tests for the independent cache-first playback plugin."""
import importlib.machinery
import importlib.util
from collections import Counter
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch


class Obj(types.SimpleNamespace):
    def equals(self, other):
        return self is other


class List(list):
    size = list.__len__
    get = list.__getitem__


class Hook:
    pass


def module(name, **attrs):
    result = types.ModuleType(name)
    vars(result).update(attrs)
    return result


files = {}
bridge = {
    "base_plugin": module("base_plugin", BasePlugin=type("Base", (), {}), MethodHook=Hook),
    "java": module("java", jclass=lambda name: files[name], jlong=int),
    "ui.settings": module("ui.settings", Divider=Obj, Text=Obj),
}
path = Path(__file__).resolve().parents[1] / "plugins/ayu_cache_first_playback.plugin"
loader = importlib.machinery.SourceFileLoader("cache_first_tested", str(path))
spec = importlib.util.spec_from_loader(loader.name, loader)
p = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, bridge):
    loader.exec_module(p)


def uri(scheme, path):
    return Obj(getScheme=lambda: scheme, getPath=lambda: path,
               getAuthority=lambda: None, getQuery=lambda: None, getFragment=lambda: None)


class Source(Obj):
    def isCached(self):
        return self.uri.getScheme() == "file"

    def updateCached(self, queue):
        self.uri = self.refreshed or self.uri
        self.m3u8uri = uri("file", "manifest")


class Quality(Obj):
    def getDownloadUri(self):
        return next((u for u in self.uris if u.isCached()), self.uris[0])


class Param:
    def __init__(self, choices, msg, result=None):
        self.args = [choices, msg]
        self.result = result
        self.writes = 0

    def hasThrowable(self):
        return False

    def getResult(self):
        return self.result

    def setResult(self, result):
        self.result = result
        self.writes += 1


class CacheFirstTests(unittest.TestCase):
    def setUp(self):
        self.sizes = {}
        files["java.io.File"] = lambda path: Obj(
            isFile=lambda: path in self.sizes,
            length=lambda: self.sizes[path])
        self.msg = Obj(currentAccount=0, messageOwner=Obj(
            media=Obj(document=Obj(id=0, dc_id=2), alt_documents=List())))
        self.plugin = Obj(active=True, counts=Counter())
        self.hook = p.StartupHook(self.plugin)
        self.addCleanup(files.clear)

    def quality(self, height, local=False, refresh=False, size=100):
        doc = Obj(id=height, dc_id=2, key=None, size=100)
        self.msg.messageOwner.media.alt_documents.append(doc)
        file_path = str(height)
        if local or refresh:
            self.sizes[file_path] = size
        source = Source(document=doc, currentAccount=0, fileVideoOffset=0,
                        size=100, docId=height,
                        uri=uri("file" if local else "tg", file_path),
                        m3u8uri=None,
                        refreshed=uri("file", file_path) if refresh else None)
        return Quality(width=height * 2, height=height, uris=List([source]))

    def run_hook(self, choices, native=None, eligible=True):
        param = Param(List(choices), self.msg, native)
        with patch.object(p, "eligible", return_value=eligible):
            self.hook.after_hooked_method(param)
        return param

    def test_highest_complete_not_network(self):
        low = self.quality(480, local=True)
        mid = self.quality(720, local=True)
        high = self.quality(1080)
        result = self.run_hook([low, mid, high])
        self.assertIs(result.result, mid)
        self.assertEqual(result.writes, 1)

    def test_partial_and_absent_preserve_native(self):
        low = self.quality(480, refresh=True, size=99)
        high = self.quality(1080)
        original = low.uris[0].uri
        result = self.run_hook([low, high], high)
        self.assertIs(result.result, high)
        self.assertEqual(result.writes, 0)
        self.assertIs(low.uris[0].uri, original)
        self.assertIsNone(low.uris[0].m3u8uri)

    def test_refresh_complete_is_used_only_for_winner(self):
        low = self.quality(480, refresh=True)
        high = self.quality(720, refresh=True)
        original = low.uris[0].uri
        result = self.run_hook([low, high])
        self.assertIs(result.result, high)
        self.assertTrue(high.uris[0].isCached())
        self.assertIs(low.uris[0].uri, original)
        self.assertIsNone(high.uris[0].m3u8uri)

    def test_protected_or_inactive_preserves_native(self):
        low = self.quality(480, local=True)
        high = self.quality(1080)
        self.assertEqual(self.run_hook([low, high], high, eligible=False).writes, 0)
        self.plugin.active = False
        self.assertEqual(self.run_hook([low, high], high).writes, 0)

    def test_native_exception_is_not_overwritten(self):
        low = self.quality(480, local=True)
        high = self.quality(1080)
        param = Param(List([low, high]), self.msg, high)
        param.hasThrowable = lambda: True
        self.hook.after_hooked_method(param)
        self.assertEqual(param.writes, 0)


if __name__ == "__main__":
    unittest.main()
