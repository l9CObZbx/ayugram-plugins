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
    "java": Obj(jclass=lambda n: None, jlong=int, jint=int, dynamic_proxy=lambda i: object),
    "ui.settings": Obj(Text=Obj, Divider=Obj, Switch=Obj, Selector=Obj),
}):
    loader.exec_module(m)


class Field:
    def __init__(self, name):
        self.name = name

    def get(self, obj):
        return getattr(obj, self.name)

    def setInt(self, obj, value):
        setattr(obj, self.name, value)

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
        self.assertEqual(m.window(100*m.MIB, 5, False), 1)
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

    def close(self, s, viewer_first=False):
        self.p.inline = Field("inline")
        s.viewer = Obj(inline=False)
        viewer = lambda: m.Closed(self.p, True).after_hooked_method(Obj(thisObject=s.viewer))
        if viewer_first:
            viewer()
        self.stream.opened = False
        m.Closed(self.p, False).after_hooked_method(Obj(thisObject=self.stream))
        if not viewer_first:
            viewer()
        return self.p.queue.postRunnable.call_args.args[0]

    def test_exit_without_any_refill_even_after_expiry(self):
        for delay in (0.1, 1.5, 4):
            for first in (True, False):
                with self.subTest(delay=delay, viewer_first=first):
                    self.setUp()
                    s = self.ready()
                    s.valid_until -= delay
                    self.p.limit = False
                    task = self.close(s, first)
                    task.run()
                    task.run()
                    self.op.cancel.assert_called_once_with()
                    self.assertFalse(self.p.sessions)
                    self.assertEqual(self.p.stops, 1)

    def test_recheck_ownership_on_queue(self):
        for case in ("token", "manual", "batch", "reopen", "shared", "off", "unload", "replaced"):
            with self.subTest(case=case):
                self.setUp()
                s = self.ready()
                task = self.close(s)
                if case == "token":
                    self.loader.tokens["video"] = object()
                elif case in ("manual", "batch"):
                    self.load(None, int(case == "batch"))
                elif case == "shared":
                    self.op.streamListeners = Obj(size=lambda: 1, get=lambda i: object())
                elif case == "reopen":
                    self.load(self.stream)
                    self.stream.opened = True
                elif case == "off":
                    self.p.stop = False
                elif case == "unload":
                    self.p.on_plugin_unload()
                else:
                    self.loader.paths["video"] = Native()
                task.run()
                self.op.cancel.assert_not_called()

    def test_pip_and_seek_do_not_cancel(self):
        s = self.ready()
        self.p.inline = Field("inline")
        s.viewer = Obj(inline=False)
        self.stream.opened = False
        m.Closed(self.p, False).after_hooked_method(Obj(thisObject=self.stream))
        with patch.object(self.p, "viewer_window", return_value=100):
            self.p.sample(s)
        self.p.queue.postRunnable.assert_not_called()
        self.load(self.stream)
        self.assertFalse(s.closed)
        s.viewer.inline = True
        m.Closed(self.p, True).after_hooked_method(Obj(thisObject=s.viewer))
        self.assertFalse(self.p.sessions)
        self.op.cancel.assert_not_called()

    def test_closed_old_quality_stops_after_grace_without_refills(self):
        s = self.ready()
        self.stream.opened = False
        s.closed = m.monotonic() - 2
        with patch.object(self.p, "viewer_window", return_value=100):
            self.p.sample(s)
        self.p.queue.postRunnable.call_args.args[0].run()
        self.op.cancel.assert_called_once_with()

    def test_boost_cap_is_temporary_and_never_raises_native_limit(self):
        s = self.ready()
        self.p.capacity = Field("cap")
        self.op.downloadedBytes = 0
        hook = m.Refill(self.p)
        for chunk, native, expected in ((128, 4, 4), (512, 8, 4), (1024, 12, 2),
                                         (1024, 2, 2), (1024, 16, 2)):
            self.op.currentDownloadChunkSize = chunk * 1024
            self.op.cap = native
            hook.before_hooked_method(self.param)
            self.assertEqual(self.op.cap, expected)
            hook.after_hooked_method(self.param)
            self.assertEqual(self.op.cap, native)
        self.p.limit = False
        hook.before_hooked_method(self.param)
        self.assertEqual(self.op.cap, 16)
        hook.after_hooked_method(self.param)
        self.param.setResult.assert_not_called()

    def test_delayed_parts_and_priority_reads_keep_native_scheduler(self):
        self.ready()
        self.p.capacity, self.p.delayed = Field("cap"), Field("delayed")
        self.op.cap = 12
        self.op.delayed = Obj(size=lambda: 2)
        self.assertIsNone(self.p.refill(self.p.sessions[self.op], self.param))
        self.op.delayed = None
        self.op.streamPriorityStartOffset = m.MIB
        self.assertIsNone(self.p.refill(self.p.sessions[self.op], self.param))
        self.param.setResult.assert_not_called()

    def test_hls_gap_waits_for_selected_quality_then_exits(self):
        s = self.ready()
        self.stream.opened = False
        s.closed, s.selected = m.monotonic() - 6, True
        with patch.object(self.p, "viewer_window", return_value=100):
            self.p.sample(s)
        self.assertIn(self.op, self.p.sessions)
        self.p.queue.postRunnable.assert_not_called()
        s.exiting = True
        self.p.sample(s)
        self.p.queue.postRunnable.call_args.args[0].run()
        self.op.cancel.assert_called_once_with()

    def test_settings_and_player_budget(self):
        stop, limit, seconds = self.p.create_settings()[:3]
        stop.on_change(False)
        self.assertFalse(self.p.stop)
        self.assertTrue(self.p.limit)
        for index, value in enumerate((5, 10, 20, 30)):
            seconds.on_change(index)
            self.assertEqual(self.p.seconds, value)
        seconds.on_change(-1)
        self.assertEqual(self.p.seconds, 10)
        self.assertEqual(m.window(100*m.MIB, 500, True, 10, 5000), m.MIB)
        self.assertEqual(m.window(100*m.MIB, 500, True, 10, 10000), 1)
        limit.on_change(False)
        self.assertFalse(self.p.limit)

    def test_media3_only_in_scoped_builder_and_preserve_startup(self):
        self.p.scope = Obj(goal=0)
        hook = m.BufferPolicy(self.p)
        args = [50000, 50000, 100, 5000]
        hook.before_hooked_method(Obj(args=args))
        self.assertEqual(args[0], 50000)
        self.p.scope.goal = 10000
        hook.before_hooked_method(Obj(args=args))
        self.assertEqual(args, [5000, 10000, 100, 5000])
        self.assertEqual(self.p.scope.goal, 0)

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
                getVideoPlayer=lambda: Obj(isStreaming=lambda: False, isPlaying=lambda: True))
        self.p.inline = Field("inline")
        viewer = Obj(hasInstance=lambda: True, getInstance=lambda: v)
        with patch.object(m, "jclass", return_value=viewer), patch.object(m, "eligible", return_value=True):
            self.assertEqual(self.p.viewer_window(s), 2*m.MIB)
            v.getVideoPlayer = lambda: Obj(isStreaming=lambda: True, isPlaying=lambda: True,
                                          getCurrentPosition=lambda: 22000, getBufferedPosition=lambda: 28000)
            self.assertEqual(self.p.viewer_window(s), int(0.8*m.MIB))
            self.assertEqual(self.p.peak_ms, 6000)
            v.inline = True
            self.assertEqual(self.p.viewer_window(s), 0)
            v.inline, msg.currentAccount = False, 0
            self.assertEqual(self.p.viewer_window(s), 0)
            msg.currentAccount, alt.id = 1, 99
            self.assertEqual(self.p.viewer_window(s), 0)

    def test_promoted_preload_only_without_manual_token(self):
        self.loader.paths["video"] = self.op
        self.op.isPreloadVideoOperation = lambda: True
        self.load(self.stream)
        self.assertFalse(self.p.sessions)
        self.loader.tokens.clear()
        self.load(self.stream)
        self.assertIn(self.op, self.p.sessions)
        self.assertFalse(self.p.exclusive(self.p.sessions[self.op]))
        self.load(None)
        self.assertFalse(self.p.sessions)

    def test_missing_timing_and_viewer_getters_still_cancel(self):
        s = self.ready()
        media = Obj(document=Obj(dc_id=4, id=50, size=100*m.MIB))
        msg = Obj(currentAccount=1, messageOwner=Obj(media=media), getDuration=lambda: 500)
        v = Obj(inline=False, isVisible=True, currentMessageObject=msg, videoPlayer=Obj())
        self.p.inline = Field("inline")
        with patch.object(m, "current_viewer", return_value=v), patch.object(m, "field", side_effect=lambda _, name: Field(name)), patch.object(m, "eligible", return_value=True):
            self.p.sample(s)
        self.assertEqual(self.p.timing, 1)
        self.assertIs(s.viewer, v)
        self.assertEqual(s.target, 2*m.MIB)
        self.close(s).run()
        self.op.cancel.assert_called_once_with()

    def test_short_range_does_not_fill_unrelated_holes(self):
        s = self.ready()
        self.p.remaining = Field("remaining")
        self.stream.remaining = 32768
        self.op.downloadedBytes = 32768
        self.op.currentDownloadChunkSize = m.MIB
        self.p.refill(s, self.param)
        self.param.setResult.assert_called_once_with(None)
        self.stream.remaining = m.MIB
        self.p.refill(s, self.param)
        self.assertFalse(s.holding)

    def test_refill_exception_keeps_cleanup(self):
        s = self.ready()
        self.p.cursor = Field("missing")
        hook = m.Refill(self.p)
        hook.before_hooked_method(self.param)
        hook.after_hooked_method(self.param)
        self.assertTrue(s.native_buffer)
        self.param.setResult.assert_not_called()
        self.close(s).run()
        self.op.cancel.assert_called_once_with()

    def test_deferred_player_release_stops_refill_before_decoder_close(self):
        s = self.ready()
        self.p.inline = Field("inline")
        s.viewer = Obj(inline=False)
        self.op.downloadedBytes = 0
        hook = m.PlayerReleased(self.p, True)
        hook.after_hooked_method(Obj(thisObject=s.viewer, args=[False]))
        self.assertFalse(s.exiting)
        hook.after_hooked_method(Obj(thisObject=s.viewer, args=[True]))
        self.p.refill(s, self.param)
        self.param.setResult.assert_called_once_with(None)
        self.op.cancel.assert_not_called()
        self.stream.opened = False
        m.Closed(self.p, False).after_hooked_method(Obj(thisObject=self.stream))
        self.p.queue.postRunnable.call_args.args[0].run()
        self.op.cancel.assert_called_once_with()
