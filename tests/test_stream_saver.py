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

    def test_channel_access_without_mocking_eligibility(self):
        empty = Obj(isEmpty=lambda: True, size=lambda: 0)
        media = Obj(document=Obj(key=None), ttl_seconds=0, extended_media=empty, live_photo=False,
                    getClass=lambda: Obj(getName=lambda: m.TL+"TL_messageMediaDocument"))
        raw = Obj(media=media, ttl=0, ttl_period=0, noforwards=False, restriction_reason=empty,
                  id=3, send_state=0, getClass=lambda: Obj(getName=lambda: m.TL+"TL_message"))
        msg = Obj(messageOwner=raw, currentAccount=1, getDialogId=lambda: -11, isVideo=lambda: True,
                  isRestrictedMessage=False, isHiddenSensitive=lambda: False, hasMediaSpoilers=lambda: False,
                  isRoundVideo=lambda: False, isGif=lambda: False, isSecretMedia=lambda: False,
                  needDrawBluredPreview=lambda: False, canForwardMessage=lambda: True)
        chat = Obj(noforwards=False)
        controller = Obj(isPeerNoForwards=lambda did: False, getChat=lambda n: chat if n.value == 11 else None)
        classes = {m.M+"MessageObject": Obj(isEphemeral=lambda owner: owner.ttl > 0),
                   m.M+"UserConfig": Obj(selectedAccount=1),
                   m.M+"DialogObject": Obj(isEncryptedDialog=lambda did: False),
                   m.M+"MessagesController": Obj(getInstance=lambda a: controller),
                   "java.lang.Long": lambda n: Obj(value=n)}
        with patch.object(m, "jclass", side_effect=classes.__getitem__):
            self.assertTrue(m.eligible(msg))
            chat.noforwards = True
            self.assertFalse(m.eligible(msg))
            self.assertTrue(self.p.allowed(msg))
            raw.restriction_reason = array(Obj(reason="sensitive"))
            self.assertTrue(self.p.allowed(msg))
            msg.isHiddenSensitive = lambda: True
            self.assertFalse(self.p.allowed(msg))
            msg.isHiddenSensitive = lambda: False
            raw.restriction_reason = array(Obj(reason="other"))
            self.assertFalse(self.p.allowed(msg))
            raw.restriction_reason = empty
            chat.noforwards = False
            media.live_photo = True
            self.assertFalse(m.eligible(msg))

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

    def test_large_chunk_cannot_raise_a_small_or_paused_budget(self):
        s = self.ready()
        self.op.currentDownloadChunkSize = m.MIB
        self.op.downloadedBytes = m.MIB
        self.stream.offset = 64 * 1024
        s.target = m.window(60*m.MIB, 1200, True, 5)
        self.p.refill(s, self.param)
        self.param.setResult.assert_called_once_with(None)
        s.target = 1
        self.stream.offset = m.MIB - 1
        self.p.refill(s, self.param)
        self.assertEqual(self.param.setResult.call_count, 2)
        self.stream.offset = m.MIB
        self.p.refill(s, self.param)
        self.assertFalse(s.holding)
        self.assertEqual(self.param.setResult.call_count, 2)

    def test_layer_filter_does_not_admit_secret_messages(self):
        def layer(name):
            return Obj(getClass=lambda: Obj(getName=lambda: m.TL + name))
        self.assertTrue(m.ordinary_layer(layer("TL_message_layer117"), "TL_message"))
        self.assertTrue(m.ordinary_layer(layer("TL_messageMediaDocument_layer197_2"), "TL_messageMediaDocument"))
        for name in ["TL_message_secret", "TL_message_secret_layer72", "TL_message_layer", "TL_messageService"]:
            self.assertFalse(m.ordinary_layer(layer(name), "TL_message"))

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
        with patch.object(m, "jclass", return_value=viewer), patch.object(m, "playback_block", return_value=""):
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
        with patch.object(m, "current_viewer", return_value=v), patch.object(m, "field", side_effect=lambda _, name: Field(name)), patch.object(m, "playback_block", return_value=""):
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

def array(*entries):
    return Obj(size=lambda: len(entries), get=entries.__getitem__)


class PlaybackPathTests(unittest.TestCase):
    def setUp(self):
        self.p = p = m.StreamSaver()
        p.active = p.quality_ready = p.stream_ready = True
        p.errors = p.matches = p.stops = p.holds = 0
        p.pending_streams, p.sessions = {}, {}
        p.paths, p.ui_paths, p.account = Field("paths"), Field("tokens"), Field("account")
        p.cursor, p.opened, p.inline = Field("offset"), Field("opened"), Field("inline")
        p.fields = {n: Field(n) for n in ("state", "stream", "streamListeners", "downloadedBytes",
                    "notLoadedBytesRanges", "nextPartWasPreloaded", "streamPriorityStartOffset",
                    "currentDownloadChunkSize")}
        p.pacer, p.downloading, p.queue, p.warm = Field("tick"), 1, Mock(), object()
        self.loader = Obj(paths={}, tokens={}, account=1)
        self.docs = []
        self.player = Obj(isStreaming=lambda: True, isPlaying=lambda: True, getCurrentPosition=lambda: 5000,
                          getBufferedPosition=lambda: 25000)
        self.player.equals = lambda other: other is self.player
        self.original = self.quality(720, 565, True)
        self.high = self.quality(720, 159)
        self.low = self.quality(480, 93)
        self.alt = self.quality(480, 112)
        self.low.uris = array(self.alt.getDownloadUri(), self.low.getDownloadUri())
        self.choices = array(self.original, self.high, self.low)
        self.msg = Obj(currentAccount=1, getDuration=lambda: 1348,
                       messageOwner=Obj(media=Obj(document=self.docs[0], alt_documents=array(*self.docs[1:]))))
        self.viewer = Obj(inline=False, isVisible=lambda: True, getVideoPlayer=lambda: self.player,
                          getCurrentMessageObject=lambda: self.msg)
        self.player.getQuality = self.choices.get
        self.player.getQualitiesCount = self.choices.size
        self.player.getSelectedQuality = lambda: 2
        self.wifi = False
        classes = {m.LOADER: Obj(getAttachFileName=lambda doc: str(doc.id), getInstance=lambda a: self.loader),
                   m.M+"ApplicationLoader": Obj(isConnectedToWiFi=lambda: self.wifi),
                   "android.os.Looper": Obj(getMainLooper=lambda: Obj(isCurrentThread=lambda: True)),
                   m.VIEWER: Obj(hasInstance=lambda: True, getInstance=lambda: self.viewer),
                   "java.io.File": lambda path: Obj(isFile=lambda: True, length=lambda: self.length)}
        self.loader.equals = lambda other: other is self.loader
        for ctx in [patch.object(m, "eligible", return_value=True), patch.object(m, "playback_block", return_value=""),
                    patch.object(m, "jclass", side_effect=classes.__getitem__)]:
            ctx.start()
            self.addCleanup(ctx.stop)

    def quality(self, height, size, original=False):
        doc = Obj(key=None, mime_type="video/mp4", dc_id=4, id=len(self.docs)+1, size=size*m.MIB)
        self.docs.append(doc)
        uri = Obj(getScheme=lambda: "tg", getQueryParameter=lambda k: {"account": 1, "id": doc.id}[k])
        src = Obj(isCached=lambda: False, document=doc, docId=doc.id, currentAccount=1, size=doc.size, fileVideoOffset=0, uri=uri)
        q = Obj(original=original, p=lambda: height, getDownloadUri=lambda: src, uris=array(src))
        q.equals = lambda obj: q is obj
        return q

    def select(self, action, *args):
        param = Obj(thisObject=self.player, args=list(args), setResult=Mock())
        m.QualityPolicy(self.p, action).before_hooked_method(param)
        self.assertEqual(self.p.errors, 0)
        return param

    def test_visibility_change_during_pause_does_not_forget_verified_stream(self):
        p = self.p
        self.msg.getDuration = lambda: 958
        self.docs[0].size = 888*m.MIB
        self.player.getBufferedPosition = self.player.getCurrentPosition
        self.select("prepare", self.choices, None)
        op = self.start(self.docs[0], inner=True)
        op.stream.offset = op.downloadedBytes
        request = Obj(thisObject=op, setResult=Mock())
        s = p.sessions[op]
        with patch.object(m, "monotonic", return_value=100) as clock:
            p.sample(s)
            self.player.isPlaying = lambda: False
            with patch.object(m, "playback_block", return_value="hidden"):
                for step in range(1, 61):
                    clock.return_value = 100 + step / 4
                    p.sample(s)
                    p.refill(s, request)
                self.assertIs(p.sessions.get(op), s)
                self.assertEqual(request.setResult.call_count, 60)
                self.assertEqual((p.retained, p.paused_holds, p.matches), (60, 60, 1))
                self.assertNotEqual(p.gate, "hidden")
                m.PlayerReleased(p, True).after_hooked_method(Obj(thisObject=self.viewer, args=[True]))
                op.stream.opened = False
                m.Closed(p, False).after_hooked_method(Obj(thisObject=op.stream))
                task = p.queue.postRunnable.call_args.args[0]
                task.run()
                op.cancel.assert_called_once_with()
                self.assertEqual(p.stops, 1)

    def test_no_new_ownership_while_hidden_or_after_player_replacement(self):
        op = self.start(self.docs[2])
        s = self.p.sessions[op]
        with patch.object(m, "playback_block", return_value="hidden"):
            self.p.sample(s)
            self.assertEqual(s.valid_until, 0)
        self.p.sample(s)
        self.viewer.getVideoPlayer = lambda: object()
        with patch.object(m, "playback_block", return_value="hidden"):
            self.assertEqual(self.p.viewer_window(s), 0)
        self.assertEqual(self.p.retained, 0)
        op.cancel.assert_not_called()

    def test_empty_reader_pause_resume_and_full_buffer(self):
        op = self.start(self.docs[2])
        s = self.p.sessions[op]
        op.stream.offset = op.downloadedBytes
        request = Obj(thisObject=op, setResult=Mock())
        for playing, buffered, holds in [(False,0,1), (True,0,1), (True,10000,2), (True,1000,2)]:
            self.player.isPlaying = lambda: playing
            self.player.getBufferedPosition = lambda: 5000 + buffered
            self.p.sample(s)
            self.p.refill(s, request)
            self.assertEqual(request.setResult.call_count, holds)
        self.assertEqual((self.p.paused_holds, self.p.clock_holds), (1, 1))

    def test_playback_clock_limits_a_reader_that_drains_every_chunk(self):
        p = self.p
        self.docs[0].size = 888*m.MIB
        self.msg.getDuration = lambda: 958
        op = self.start(self.docs[0])
        op.currentDownloadChunkSize = m.MIB // 4
        s = p.sessions[op]
        position = 0
        self.player.getCurrentPosition = self.player.getBufferedPosition = lambda: position
        request = Obj(thisObject=op, setResult=Mock())
        with patch.object(m, "monotonic", return_value=100) as clock:
            p.sample(s)
            initial = op.downloadedBytes
            for i in range(543):
                op.stream.offset = op.downloadedBytes
                request.setResult.reset_mock()
                p.refill(s, request)
                if not request.setResult.called:
                    op.downloadedBytes += op.currentDownloadChunkSize
            budget = 888*m.MIB*10/958
            self.assertGreaterEqual(op.downloadedBytes - initial, budget)
            self.assertLess(op.downloadedBytes - initial, budget + op.currentDownloadChunkSize)
            self.assertGreater(p.clock_holds, 0)
            clock.return_value = 101
            p.sample(s)
            request.setResult.reset_mock()
            p.refill(s, request)
            request.setResult.assert_not_called()
            p.refill(s, request)
            request.setResult.assert_called_once_with(None)
            position = 120000
            p.sample(s)
            request.setResult.reset_mock()
            p.refill(s, request)
            request.setResult.assert_not_called()
            self.assertEqual(s.anchor_ms, position)

    def test_variable_bitrate_rebuffer_allows_a_probe_with_two_seconds_left(self):
        p = self.p
        op = self.start(self.docs[2])
        s = p.sessions[op]
        op.stream.offset = op.downloadedBytes
        self.player.getBufferedPosition = lambda: 7000
        self.player.isBuffering = lambda: True
        request = Obj(thisObject=op, setResult=Mock())
        with patch.object(m, "monotonic", return_value=100) as clock:
            p.sample(s)
            s.anchor_bytes = 0
            p.refill(s, request)
            request.setResult.assert_called_once_with(None)
            clock.return_value = 101
            p.sample(s)
            p.refill(s, request)
            self.assertEqual(request.setResult.call_count, 1)
            self.assertGreater(s.probe_after, 101)

    def test_tiers_distinguish_single_original_from_network_target(self):
        self.original.p = lambda: 1080
        self.assertIs(self.select("prepare", array(self.original), None).args[1], self.original)
        self.assertEqual((self.p.tiers, self.p.last_pick), ("1080", "1080p"))
        self.assertIs(self.select("prepare", self.choices, None).args[1], self.low)
        self.assertEqual(self.p.tiers, "480/720/1080")

    def test_start_auto_manual_and_same_height_codecs(self):
        self.assertIs(self.select("prepare", self.choices, self.original).args[1], self.low)
        self.select("manifest", self.choices).setResult.assert_called_once_with(None)
        self.assertEqual(self.select("auto", -1).args[0], 2)
        self.assertEqual(self.select("auto", 0).args[0], 0)
        self.wifi = True
        self.assertIs(self.select("prepare", self.choices, None).args[1], self.high)
        self.p.network_index("wifi", 5)
        self.assertIs(self.select("prepare", self.choices, None).args[1], self.original)
        self.p.pin = False
        self.assertIsNone(self.select("prepare", self.choices, None).args[1])
        self.select("manifest", self.choices).setResult.assert_not_called()

    def test_cache_requires_exact_length_and_account(self):
        source = self.high.getDownloadUri()
        source.uri = Obj(getScheme=lambda: "file", getAuthority=lambda: None, getQuery=lambda: None,
                         getFragment=lambda: None, getPath=lambda: "mock")
        self.length = source.size
        self.assertIs(self.select("prepare", self.choices, None).args[1], self.high)
        self.length -= 1
        self.assertIs(self.select("prepare", self.choices, None).args[1], self.low)
        source.currentAccount = 2
        self.length += 1
        self.assertIs(self.select("prepare", self.choices, None).args[1], self.low)

    def test_missing_tier_and_nonviewer(self):
        self.assertIs(m.choose([self.high, self.original], self.msg, 480)[2], self.high)
        self.assertIs(m.choose([self.low, self.original], self.msg, 720)[2], self.low)
        self.assertIs(m.choose([self.low, self.high], self.msg, 0)[2], self.low)
        self.viewer.inline = True
        self.assertIsNone(self.select("prepare", self.choices, None).args[1])
        self.viewer.inline = False
        with patch.object(m, "playback_block", return_value="private"):
            self.assertIsNone(self.select("prepare", self.choices, None).args[1])

    def start(self, doc, inner=False, manual=False, short=False):
        p, loader = self.p, self.loader
        stream = Obj(opened=False, offset=0, getClass=lambda: Obj(getName=lambda: m.STREAM))
        # Like a Java stream this reader is hashable.
        reader = Mock(spec=["opened", "offset", "getClass"])
        reader.opened, reader.offset, reader.getClass = False, 0, stream.getClass
        op = Native()
        op.stream, op.state, op.tick = reader, 1, object()
        op.streamListeners = array(reader)
        op.notLoadedBytesRanges = None
        op.streamPriorityStartOffset = op.nextPartWasPreloaded = 0
        op.downloadedBytes, op.currentDownloadChunkSize = 2*m.MIB, m.MIB
        op.cancel = Mock()
        a = [reader, doc, None, self.msg, 0, False, 3] + ([] if short else [0])
        call = Obj(args=a, thisObject=loader, getResult=lambda: op, hasThrowable=lambda: False)
        outer = m.ReaderLoad(p)
        outer.before_hooked_method(call)
        if manual:
            m.ManualLoad(p).before_hooked_method(Obj(thisObject=loader, args=[doc, self.msg, 1, 0]))
        if inner:
            hook = m.ObserveLoad(p)
            args = [doc]+[None]*8+[reader, 0, False, 0]
            request = Obj(args=args, thisObject=loader, getResult=lambda: op)
            hook.before_hooked_method(request)
        loader.paths[str(doc.id)], loader.tokens[str(doc.id)] = op, Obj(runnable=None)
        if inner:
            hook.after_hooked_method(request)
        outer.after_hooked_method(call)
        reader.opened = True
        self.assertEqual(p.errors, 0)
        return op

    def test_outer_reader_alone_to_refill_two_variants_and_exit(self):
        p = self.p
        self.select("prepare", self.choices, None)
        ops = [self.start(self.docs[2]), self.start(self.docs[1], short=True)]
        for op in ops:
            s = p.sessions[op]
            p.sample(s)
            self.assertEqual(s.target, 1)
            call = Obj(thisObject=op, setResult=Mock())
            p.refill(s, call)
            call.setResult.assert_called_once_with(None)
        self.assertEqual((p.stream_calls, p.recovered, p.matches), (2, 2, 2))
        self.assertEqual(p.peak_ms, 20000)
        ops[0].stream.opened = False
        m.Closed(p, False).after_hooked_method(Obj(thisObject=ops[0].stream))
        m.Closed(p, True).after_hooked_method(Obj(thisObject=self.viewer))
        ops[1].stream.opened = False
        m.Closed(p, False).after_hooked_method(Obj(thisObject=ops[1].stream))
        for call in p.queue.postRunnable.call_args_list:
            if isinstance(call.args[0], m.Release):
                call.args[0].run()
        self.assertEqual(p.stops, 2)
        for op in ops:
            op.cancel.assert_called_once_with()
        self.assertFalse(p.sessions)

    def test_both_hooks_and_manual_race(self):
        p = self.p
        op = self.start(self.docs[2], inner=True)
        self.assertEqual(len(p.sessions), 1)
        self.assertEqual(p.recovered, 0)
        m.ManualLoad(p).before_hooked_method(Obj(thisObject=self.loader, args=[self.docs[2], None, 0, 0]))
        self.assertNotIn(op, p.sessions)
        other = self.start(self.docs[1], manual=True)
        self.assertNotIn(other, p.sessions)
        self.loader.tokens["1"] = object()
        self.assertNotIn(self.start(self.docs[0]), p.sessions)

    def test_warmup_only_for_authorized_playback(self):
        param = Obj(args=[self.docs[0], self.msg], thisObject=self.loader, setResult=Mock())
        hook = m.SkipWarmup(self.p)
        hook.before_hooked_method(param)
        param.setResult.assert_called_once_with(None)
        self.msg.putInDownloadsStore = True
        hook.before_hooked_method(param)
        self.assertEqual(param.setResult.call_count, 2)
        self.p.stream_ready = False
        hook.before_hooked_method(param)
        self.assertEqual(param.setResult.call_count, 2)

    def test_pending_manual_token_blocks_inner_and_release(self):
        p = self.p
        p.manual_token = Field("runnable")
        marker = Obj(runnable=object())
        self.loader.tokens["3"] = marker
        self.start(self.docs[2], inner=True)
        self.assertFalse(p.sessions)
        self.loader.tokens.clear()
        op = self.start(self.docs[1])
        s = p.sessions[op]
        p.sample(s)
        s.ui_token = self.loader.tokens["2"] = marker
        op.stream.opened = False
        s.exiting = True
        m.Release(p, s).run()
        op.cancel.assert_not_called()

    def test_rapid_reopen_outer_reader_invalidates_exit(self):
        p = self.p
        op = self.start(self.docs[2])
        s = p.sessions[op]
        p.sample(s)
        op.stream.opened = False
        s.exiting = True
        p.release(s)
        old = p.queue.postRunnable.call_args.args[0]
        new = Mock()
        new.getClass.return_value.getName.return_value = m.STREAM
        new.opened = False
        hook = m.ReaderLoad(p)
        call = Obj(args=[new,self.docs[2],None,self.msg,0,False,3,0],thisObject=self.loader,
                   getResult=lambda: op,hasThrowable=lambda: False)
        hook.before_hooked_method(call)
        self.loader.tokens["3"] = object()
        op.stream, op.streamListeners = new, array(new)
        hook.after_hooked_method(call)
        old.run()
        self.assertIs(s.stream, new)
        self.assertFalse(s.exiting)
        op.cancel.assert_not_called()

    def test_nested_builder_keeps_budget_without_streaming_getter(self):
        p = self.p
        p.scope = Obj(goal=20000)
        param = Obj(thisObject=Obj(), args=[])
        hook = m.PlayerScope(p)
        hook.before_hooked_method(param)
        self.assertEqual(p.scope.goal, 20000)
        hook.after_hooked_method(param)
        self.assertEqual((p.scope.goal, p.errors), (0, 0))

    def test_selection_without_optional_quality_and_streaming_getters(self):
        for group in (self.original, self.high, self.low):
            group.width, group.height = group.p() - 8, 1280
            del group.p
        del self.player.isStreaming
        self.player.streamingFlag = True
        self.assertIs(self.select("prepare", self.choices, None).args[1], self.low)
        self.assertEqual(self.p.last_pick, "480p")
        op = self.start(self.docs[2])
        with patch.object(m, "field", return_value=Field("streamingFlag")):
            self.p.sample(self.p.sessions[op])
        self.assertEqual(self.p.peak_ms, 20000)
        with patch.object(m, "eligible", return_value=False):
            for source in m.items(self.low.uris):
                del source.isCached
            self.assertIs(self.select("prepare", self.choices, None).args[1], self.low)

    def test_view_reads_distinguish_same_height_sources_and_reset(self):
        p = self.p
        self.select("prepare", self.choices, None)
        self.assertEqual(p.network, "Mobile · 480p")
        op = self.start(self.docs[2])
        self.assertEqual(len(p.view_reads), 1)
        m.ReaderLoad(p).before_hooked_method(Obj(thisObject=self.loader,
            args=[op.stream,self.docs[2],None,self.msg,0,False,3,0]))
        self.assertEqual(len(p.view_reads), 1)
        self.start(self.docs[3])
        self.assertEqual(len(p.view_reads), 2)
        self.wifi = True
        self.select("prepare", self.choices, None)
        self.assertEqual((p.network, len(p.view_reads)), ("Wi-Fi · 720p", 0))

    def test_delayed_exit_survives_same_reader_retry_then_close(self):
        for inner in (False, True):
            with self.subTest(inner=inner):
                p, doc = self.p, self.docs[int(inner)]
                op = self.start(doc, inner=inner)
                s = p.sessions[op]
                p.sample(s)
                m.PlayerReleased(p, True).after_hooked_method(Obj(thisObject=self.viewer, args=[True]))
                self.assertTrue(s.exiting)
                when = s.exit_time
                call = Obj(args=[op.stream,doc,None,self.msg,0,False,3,0], thisObject=self.loader,
                           getResult=lambda: op, hasThrowable=lambda: False)
                raw = Obj(args=[doc]+[None]*4+[self.msg]+[None]*3+[op.stream,0,False,0],
                          thisObject=self.loader, getResult=lambda: op)
                outer, observe = m.ReaderLoad(p), m.ObserveLoad(p)
                outer.before_hooked_method(call)
                if inner:
                    observe.before_hooked_method(raw)
                self.loader.tokens[s.name] = object()
                if inner:
                    observe.after_hooked_method(raw)
                outer.after_hooked_method(call)
                self.assertTrue(s.exiting)
                self.assertEqual(s.exit_time, when)
                refill = Obj(setResult=Mock())
                p.refill(s, refill)
                refill.setResult.assert_called_once_with(None)
                op.stream.opened = False
                m.Closed(p, False).after_hooked_method(Obj(thisObject=op.stream))
                p.queue.postRunnable.call_args.args[0].run()
                op.cancel.assert_called_once_with()

    def test_repeated_listed_reads_retain_one_session(self):
        self.msg.putInDownloadsStore = True
        p, doc = self.p, self.docs[2]
        op = self.start(doc, inner=True)
        s = p.sessions[op]
        p.sample(s)
        outer, inner = m.ReaderLoad(p), m.ObserveLoad(p)
        a = Obj(args=[op.stream,doc,None,self.msg,0,False,3,0], thisObject=self.loader,
                getResult=lambda: op, hasThrowable=lambda: False)
        b = Obj(args=[doc]+[None]*4+[self.msg]+[None]*3+[op.stream,0,False,0],
                thisObject=self.loader, getResult=lambda: op)
        for _ in range(284):
            outer.before_hooked_method(a)
            inner.before_hooked_method(b)
            self.loader.tokens[s.name] = object()
            inner.after_hooked_method(b)
            outer.after_hooked_method(a)
        self.assertIs(p.sessions[op], s)
        self.assertEqual((p.reads, p.existing, p.skipped, p.errors), (285, 0, 0, 0))
        self.assertTrue(p.exclusive(s))

    def test_native_menu_pins_without_reading_files_or_changing_manifest(self):
        with patch.object(m, "eligible", return_value=False), patch.object(m, "source_kind", side_effect=AssertionError):
            self.assertIs(self.select("prepare", self.choices, None).args[1], self.low)
            self.select("manifest", self.choices).setResult.assert_not_called()
            self.high.getDownloadUri().isCached = lambda: True
            self.assertIs(self.select("prepare", self.choices, None).args[1], self.high)
            self.assertEqual(self.select("auto", 0).args[0], 0)

    def test_listed_reader_exit_and_manual_takeover(self):
        self.msg.putInDownloadsStore = True
        for inner in (True, False):
            op = self.start(self.docs[int(inner)], inner=inner)
            s = self.p.sessions[op]
            self.p.sample(s)
            self.assertTrue(s.valid_until)
            if inner:
                m.ManualLoad(self.p).before_hooked_method(Obj(thisObject=self.loader, args=[self.docs[1]]))
                self.assertNotIn(op, self.p.sessions)
            op.stream.opened = False
            m.Closed(self.p, True).after_hooked_method(Obj(thisObject=self.viewer))
            if not inner:
                self.p.queue.postRunnable.call_args.args[0].run()
                op.cancel.assert_called_once_with()
            else:
                op.cancel.assert_not_called()

    def test_boxed_priority_and_cache_modes(self):
        doc = self.docs[0]
        self.assertEqual(m.stream_block(doc, Obj(booleanValue=lambda: False), 1), "")
        self.assertEqual(m.stream_block(doc, True, 0), "priority")
        self.assertEqual(m.stream_block(doc, False, 2), "cache")
        self.assertEqual(m.stream_block(doc, False, 10), "cache")

    def test_auto_after_prepare_retries_once(self):
        selected = [-1]
        self.player.getSelectedQuality = lambda: selected[0]
        self.player.setSelectedQuality = lambda i: selected.__setitem__(0, i)
        hook = m.QualityPolicy(self.p, "prepare")
        param = Obj(thisObject=self.player, args=[self.choices, None], hasThrowable=lambda: False)
        hook.before_hooked_method(param)
        hook.after_hooked_method(param)
        self.assertEqual((selected[0], self.p.actual), (2, "480p"))
        selected[0] = 1
        hook.after_hooked_method(param)
        self.assertEqual(selected[0], 1)

    def test_first_batch_before_reader_returns_and_after_manual_takeover(self):
        p = self.p
        p.capacity = Field("capacity")
        self.select("prepare", self.choices, None)
        doc = self.docs[2]
        op = self.start(doc)
        op.capacity = 16
        s = p.sessions.pop(op)
        p.pending_streams[op.stream] = (1, s.video, s.name, s.paths, s.ui_paths, None, None)
        hook = m.Refill(p)
        param = Obj(thisObject=op, setResult=Mock())
        hook.before_hooked_method(param)
        self.assertEqual(op.capacity, 1)
        hook.after_hooked_method(param)
        self.assertEqual(op.capacity, 16)
        p.startup = (m.monotonic()-1, 1, {s.video})
        hook.before_hooked_method(param)
        self.assertEqual(op.capacity, 16)
        hook.after_hooked_method(param)
        p.remember_start(self.msg)
        m.ManualLoad(p).before_hooked_method(Obj(thisObject=self.loader, args=[doc, self.msg, 1, 0]))
        hook.before_hooked_method(param)
        self.assertEqual(op.capacity, 16)
        hook.after_hooked_method(param)
        param.setResult.assert_not_called()
        self.assertEqual(p.errors, 0)

    def test_single_uri_start_and_unrelated_file(self):
        p = self.p
        p.scope = Obj()
        p.capacity = Field("capacity")
        self.msg.messageOwner.media.alt_documents = array()
        prepare = m.PlayerScope(p, True)
        call = Obj(thisObject=self.player, args=[self.original.getDownloadUri().uri, "other", 2, 0])
        prepare.before_hooked_method(call)
        prepare.after_hooked_method(call)
        for doc, expected in [(self.docs[0], 1), (self.docs[1], 16)]:
            op = self.start(doc)
            op.capacity = 16
            hook = m.Refill(p)
            param = Obj(thisObject=op)
            hook.before_hooked_method(param)
            self.assertEqual(op.capacity, expected)
            hook.after_hooked_method(param)
            self.assertEqual(op.capacity, 16)

    def test_early_exit_before_first_sample(self):
        op = self.start(self.docs[0])
        self.viewer.isVisible = lambda: False
        release = m.PlayerReleased(self.p, True)
        param = Obj(thisObject=self.viewer, args=[True])
        release.before_hooked_method(param)
        self.viewer.getVideoPlayer = lambda: None
        release.after_hooked_method(param)
        op.cancel.assert_not_called()
        op.stream.opened = False
        m.Closed(self.p, False).after_hooked_method(Obj(thisObject=op.stream))
        self.p.queue.postRunnable.call_args.args[0].run()
        op.cancel.assert_called_once_with()

    def test_saved_quality_requires_exact_viewer_and_respects_manual_selection(self):
        self.msg.equals = lambda other: other is self.msg
        call = Obj(args=[self.choices, self.msg], hasThrowable=lambda: False, setResult=Mock())
        hook = m.Startup(self.p)
        hook.after_hooked_method(call)
        call.setResult.assert_called_once_with(self.low)
        self.viewer.getCurrentMessageObject = lambda: object()
        hook.after_hooked_method(call)
        self.assertEqual(call.setResult.call_count, 1)
        self.assertEqual(self.select("auto", 1).args[0], 1)

    def test_builder_fallback_and_settings_refresh(self):
        p = self.p
        p.scope = Obj()
        p.policy = True
        scope = m.QualityPolicy(p, "prepare")
        p.seconds = 20
        call = Obj(thisObject=self.player, args=[self.choices, None], hasThrowable=lambda: False)
        scope.before_hooked_method(call)
        config = Obj(args=[50000,50000,100,5000])
        m.BufferPolicy(p).before_hooked_method(config)
        scope.after_hooked_method(call)
        self.assertEqual(config.args, [5000,20000,100,5000])
        self.assertEqual(p.scope.goal, 0)
        dialog = Mock()
        with patch.dict(sys.modules, {"client_utils": Obj(get_last_fragment=Mock()),
                                      "ui.alert": Obj(AlertDialogBuilder=lambda activity: dialog)}):
            click = next(x.on_click for x in p.create_settings() if hasattr(x, "on_click"))
            click()
            self.assertIn("Reader calls 0", dialog.set_message.call_args.args[0])
            p.stream_calls = 4
            click()
            self.assertIn("Reader calls 4", dialog.set_message.call_args.args[0])
            self.assertEqual(dialog.show.call_count, 2)

    def test_registration_and_unload_for_both_reader_overloads(self):
        for count in (7, 8):
            p = self.p
            p.active = False
            p.get_setting = lambda key, default: default
            p.hook_method = Mock(side_effect=lambda target, callback: (target, callback))
            p.unhook_method = Mock()
            def lookup(owner, name, args, result, static=False):
                if name == "loadStreamFile" and len(args) != count:
                    raise LookupError()
                return name, args
            with patch.object(m, "field", return_value=Mock()), patch.object(m, "method", side_effect=lookup), patch.object(m, "jclass", return_value=Mock()):
                p.on_plugin_load()
                self.assertTrue(p.active and p.stream_ready and p.quality_ready)
                self.assertEqual([len(target[1]) for target, _ in p.handles if target[0] == "loadStreamFile"], [count])
                size = len(p.handles)
                p.on_plugin_unload()
                self.assertEqual(p.unhook_method.call_count, size)
                self.assertFalse(p.active)
