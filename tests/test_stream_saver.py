import importlib.machinery
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace as Obj
import unittest
from unittest.mock import Mock, patch

path = Path(__file__).resolve().parents[1] / "plugins/ayu_stream_saver.plugin"
loader = importlib.machinery.SourceFileLoader("tested_stream_saver", str(path))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
with patch.dict(sys.modules, {
    "base_plugin": Obj(BasePlugin=object, MethodHook=object),
    "android_utils": Obj(run_on_ui_thread=lambda *args: None),
    "java": Obj(jclass=lambda n: None, jlong=int, dynamic_proxy=lambda i: object),
    "ui.settings": Obj(Text=Obj, Divider=Obj),
}):
    loader.exec_module(m)


class Field:
    def __init__(self, name):
        self.name = name

    def get(self, obj):
        return getattr(obj, self.name)

    getInt = getLong = getBoolean = get


class Native:
    def isPaused(self):
        return False

    def isPreloadVideoOperation(self):
        return False


class SaverTests(unittest.TestCase):
    def setUp(self):
        p = self.p = m.StreamSaver()
        p.active, p.sessions, p.handles = True, {}, []
        p.errors = p.holds = p.matches = 0
        p.paths, p.ui_paths, p.account = Field("paths"), Field("tokens"), Field("account")
        p.warm, p.cursor, p.opened = object(), Field("offset"), Field("opened")
        p.fields = {n: Field(n) for n in ("state", "stream", "streamListeners", "downloadedBytes",
                    "notLoadedBytesRanges", "nextPartWasPreloaded", "streamPriorityStartOffset",
                    "currentDownloadChunkSize")}
        p.pacer, p.downloading, p.queue = Field("tick"), 1, Mock()
        self.loader = Obj(paths={}, tokens={"video": object()}, account=1)
        self.stream = Obj(opened=True, offset=0, getClass=lambda: Obj(getName=lambda: m.STREAM))
        op = self.op = Native()
        op.stream, op.state, op.tick = self.stream, 1, object()
        op.streamListeners = op.notLoadedBytesRanges = None
        op.streamPriorityStartOffset = op.nextPartWasPreloaded = 0
        op.downloadedBytes, op.currentDownloadChunkSize = 3 * m.MIB, m.MIB // 4
        op.cancel = Mock()
        self.hook = m.ObserveLoad(p)
        self.param = Obj(thisObject=op, setResult=Mock())

    def load(self, stream, cache=0):
        doc = Obj(key=None, mime_type="video/mp4", dc_id=4, id=50, size=100*m.MIB)
        args = [doc] + [None]*8 + [stream, 0, False, cache]
        param = Obj(args=args, thisObject=self.loader, getResult=lambda: self.op)
        with patch.object(m, "jclass", return_value=Obj(getAttachFileName=lambda d: "video")):
            self.hook.before_hooked_method(param)
            self.loader.paths["video"] = self.op
            self.hook.after_hooked_method(param)
        self.assertEqual(self.p.errors, 0)

    def ready(self):
        self.load(self.stream)
        s = self.p.sessions[self.op]
        s.valid_until, s.target = m.monotonic() + 1, 2*m.MIB
        return s

    def test_download_first_is_never_adopted(self):
        self.load(None)
        self.load(self.stream)
        self.assertFalse(self.p.sessions)

    def test_stream_first_yields_permanently_to_manual(self):
        s = self.ready()
        self.p.refill(s, self.param)
        self.load(None)
        self.load(self.stream)
        self.assertFalse(self.p.sessions)
        self.op.cancel.assert_not_called()

    def test_warmup_then_stream_then_batch(self):
        self.load(self.p.warm)
        self.assertIsNone(self.p.sessions[self.op].stream)
        self.load(self.stream)
        self.assertIs(self.p.sessions[self.op].stream, self.stream)
        self.load(None, 1)
        self.assertFalse(self.p.sessions)

    def test_shared_stream_relinquishes(self):
        self.ready()
        other = Obj(opened=True, getClass=self.stream.getClass, offset=55)
        self.load(other)
        self.assertFalse(self.p.sessions)

    def test_window_and_sparse_seek(self):
        self.assertEqual(m.window(100*m.MIB, 500, True), 2*m.MIB)
        self.assertEqual(m.window(100*m.MIB, 5, True), 4*m.MIB)
        self.assertEqual(m.window(100*m.MIB, 5, False), m.MIB//4)
        holes = [(85, 95), (30, 45)]
        self.assertEqual(m.contiguous(15, 100, 75, holes), 15)
        self.assertEqual(m.contiguous(35, 100, 75, holes), 0)
        self.assertEqual(m.contiguous(45, 100, 75, holes), 40)

    def test_refill_hysteresis_and_seek(self):
        s = self.ready()
        for offset in (0, int(1.5*m.MIB), int(2.5*m.MIB), 70*m.MIB):
            self.stream.offset = offset
            self.p.refill(s, self.param)
        self.assertEqual(self.param.setResult.call_count, 2)
        self.assertEqual(self.p.holds, 1)
        self.p.queue.postRunnable.assert_called_with(self.op.tick, 250)
        self.p.on_plugin_unload()
        self.assertFalse(self.p.sessions)
        self.op.cancel.assert_not_called()

    def test_no_suppression_without_timer_or_fresh_viewer(self):
        s = self.ready()
        self.p.queue.postRunnable.return_value = False
        self.p.refill(s, self.param)
        s.valid_until = 0
        self.p.queue.postRunnable.return_value = True
        self.p.refill(s, self.param)
        self.param.setResult.assert_not_called()

    def test_closed_seek_grace_and_pending_manual_request(self):
        s = self.ready()
        self.stream.opened = False
        self.p.refill(s, self.param)
        self.op.cancel.assert_not_called()
        s.closed -= 2
        self.loader.tokens["video"] = object()
        self.p.refill(s, self.param)
        self.op.cancel.assert_not_called()

    def test_closed_exclusive_stream_releases_without_deletion(self):
        s = self.ready()
        self.stream.opened = False
        s.closed = m.monotonic() - 2
        self.p.refill(s, self.param)
        self.op.cancel.assert_called_once_with()
        self.assertFalse(self.p.sessions)

    def test_legacy_wake_respects_native_pause_after_unload(self):
        self.p.request = Mock()
        wake = m.LegacyWake(self.p, self.op)
        self.p.on_plugin_unload()
        self.op.isPaused = lambda: True
        wake.run()
        self.p.request.invoke.assert_not_called()
        self.op.isPaused = lambda: False
        wake.run()
        self.p.request.invoke.assert_called_once_with(self.op)

    def test_full_screen_variant_only_on_matching_account(self):
        s = self.ready()
        alt = Obj(dc_id=4, id=50, size=100*m.MIB)
        media = Obj(document=Obj(dc_id=4, id=51, size=500*m.MIB),
                    alt_documents=Obj(size=lambda: 1, get=lambda i: alt))
        msg = Obj(currentAccount=1, messageOwner=Obj(media=media), getDuration=lambda: 500)
        v = Obj(inline=False, isVisible=lambda: True, getCurrentMessageObject=lambda: msg,
                getVideoPlayer=lambda: Obj(isPlaying=lambda: True))
        self.p.inline = Field("inline")
        viewer = Obj(hasInstance=lambda: True, getInstance=lambda: v)
        with patch.object(m, "jclass", return_value=viewer), patch.object(m, "eligible", return_value=True):
            self.assertEqual(self.p.viewer_window(s), 2*m.MIB)
            v.inline = True
            self.assertEqual(self.p.viewer_window(s), 0)
            v.inline, msg.currentAccount = False, 0
            self.assertEqual(self.p.viewer_window(s), 0)
            msg.currentAccount, alt.id = 1, 99
            self.assertEqual(self.p.viewer_window(s), 0)
