"""Replay native transfer events through the standalone monitor."""
import importlib.machinery
import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace as Obj
import unittest
from unittest.mock import patch


def module(name, **attrs):
    stub = ModuleType(name)
    vars(stub).update(attrs)
    return stub


root = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader("tested_traffic_monitor", str(root / "plugins/ayu_traffic_monitor.plugin"))
spec = importlib.util.spec_from_loader(loader.name, loader)
traffic = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {
    "base_plugin": module("base_plugin", BasePlugin=object, MethodHook=object),
    "android_utils": module("android_utils", OnClickListener=lambda fn: fn,
                            OnLongClickListener=lambda fn: fn, run_on_ui_thread=lambda fn, *args: None),
    "java": module("java", jclass=lambda name: None, jlong=int, dynamic_proxy=lambda interface: object),
    "ui.settings": module("ui.settings", Text=Obj, Switch=Obj),
}):
    loader.exec_module(traffic)


class TrafficMonitorTests(unittest.TestCase):
    def setUp(self):
        self.book = traffic.TrafficBook()
        self.monitor = Obj(book=self.book, active=True, observation_error=False)
        self.native = traffic.NativeTransfers(self.monitor)

    def test_preview_source_and_initial_progress_are_sampled_once(self):
        key = traffic.task_key("down", 0, "doc")
        info = lambda: traffic.FileInfo("video", message=12, chat="Channel", message_id=42)
        with patch.object(traffic, "request_frames", return_value=("ChatMessageCell.bind",)) as capture:
            self.book.request(key, "preview", False, 12, 1)
            self.book.request(key, "animation", False, 12, 2)
            self.book.payload(key, 1, 100, 500, info, 3, False, lambda: 150)
            self.book.request(key, "animation", False, 12, 4)
            self.book.payload(key, 2, 100, 500, info, 4, False, lambda: 250)
            capture.assert_called_once()
        row = self.book.snapshot(4, None)[1][0]
        self.assertEqual((row.trace.source, row.initial, row.transferred), ("preview", 150, 200))
        panel = traffic.FloatingMonitor(self.monitor)
        panel.zh = True
        self.assertIn("Channel", panel._row_text(row, 4)[0])
        self.assertNotIn("Channel", panel._row_text(row, 4)[1])
        panel.expanded = row.number
        body = panel._row_text(row, 4)[1]
        for text in ("Channel  #42", "可能续传", "ChatMessageCell.bind", "疑似列表自动播放"):
            self.assertIn(text, body)

    def test_source_rejects_stale_mismatched_or_cleared_requests(self):
        for i, (tag, now, clear) in enumerate(((3, 2, False), (4, 30, False), (4, 2, True))):
            key = traffic.task_key("down", i, "doc")
            with patch.object(traffic, "request_frames", return_value=()):
                self.book.request(key, "preview", False, tag, 1)
            if clear:
                self.book.clear()
            self.book.payload(key, 1, 100, 500, lambda: traffic.FileInfo("video", message=4), now, False)
            self.assertIsNone(self.book.files[key].trace)

    def test_install_only_one_stream_overload_on_both_versions(self):
        for supported in (7, 8):
            installed = []
            def install(owner, name, args, result, callback, after=False):
                if name == "loadStreamFile":
                    if len(args) > supported:
                        raise LookupError(name)
                    installed.append(len(args))
            self.monitor.install = install
            with patch.object(traffic, "field", return_value=None):
                self.native._install_sources()
            self.assertEqual(installed, [supported])

    def test_chat_receiver_after_hook_skips_local_path_and_correlates_remote(self):
        self.monitor.tracing = True
        self.native.loader = Obj(getAttachFileName=lambda doc: "v.mp4")
        self.native.msg_class = Obj
        parent = Obj(currentAccount=0, getId=lambda: 1, getDialogId=lambda: -3,
                     putInDownloadsStore=False)
        parent.equals = lambda obj: parent is obj
        cell = Obj(getMessageObject=lambda: parent)
        receiver = Obj(getParentView=lambda: cell)
        cell.getPhotoImage = lambda: receiver
        receiver.equals = lambda obj: obj is receiver
        loc = Obj(document=None)
        param = Obj(thisObject=receiver, args=[loc, "g"] + [None]*7 + [parent, 0])
        classes = {traffic.IMAGE: Obj(AUTOPLAY_FILTER="g"), "org.telegram.ui.Cells.ChatMessageCell": Obj}
        with patch.object(traffic, "jclass", side_effect=classes.__getitem__), patch.object(
                traffic, "request_frames", return_value=()):
            self.native.preview(param)
            self.assertFalse(self.book.requests)
            loc.document = Obj(mime_type="video/mp4")
            self.native.preview(param)
            key = traffic.task_key("down", 0, "v.mp4")
            self.assertEqual(self.book.requests[key].source, "preview")
            self.book.finish(key, "done")
            self.assertFalse(self.book.requests)

    def test_stream_capture_is_read_only_and_optional(self):
        self.native.account = Obj(getInt=lambda obj: 2)
        self.native.loader = Obj(getAttachFileName=lambda doc: "v.mp4")
        self.native.msg_class = Obj
        stream = Obj(getClass=lambda: Obj(getName=lambda: traffic.M + "FileStreamLoadOperation"))
        param = Obj(args=[stream, Obj(mime_type="video/mp4"), None, None], thisObject=object())
        self.monitor.tracing = False
        self.native.stream(param)
        self.assertFalse(self.book.requests)
        self.monitor.tracing = True
        with patch.object(traffic, "request_frames", return_value=()):
            self.native.stream(param)
        self.assertEqual(self.book.requests[traffic.task_key("down", 2, "v.mp4")].source, "player")
        self.assertEqual(traffic.origin("file", True, ()), "manual")
        self.assertEqual(traffic.origin("file", False, ("DownloadController.process",)), "auto")
        self.assertEqual(traffic.origin("file", False, ()), "unknown")

    def test_download_observes_live_video_fragments_and_ignores_cached_and_duplicate_parts(self):
        native = self.native
        native.token = Obj(getInt=lambda r: r.token)
        native.responses = [Obj(get=lambda r: r.response)]
        native.events = {1: "fileLoadProgressChanged", 2: "fileLoaded"}
        native.current_account = Obj(getInt=lambda center: center.account)
        operation = Obj(currentAccount=1, getFileName=lambda: "internal.mp4", totalBytesCount=1000,
                        isPreloadVideoOperation=lambda: True)
        native.metadata = lambda op, name: traffic.FileInfo("video", "sample.mp4", "alternate", 720)
        response = Obj(bytes=Obj(limit=lambda: 128))
        cached = Obj(token=0, response=response)
        live = Obj(token=45, response=response)
        with patch.object(traffic, "monotonic", return_value=1):
            for request in (cached, live, live):
                native.download(Obj(thisObject=operation, args=(request, None)))
        center = Obj(account=1)
        native.event(Obj(thisObject=center, args=(1, ("internal.mp4", 512, 1000))))

        rows = self.book.snapshot(2, None)[1]
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual((row.direction, row.info.name, row.info.rendition, row.info.height),
                         ("down", "sample.mp4", "alternate", 720))
        self.assertTrue(row.preload)
        self.assertEqual((row.transferred, row.progress, row.total), (128, 512, 1000))
        native.event(Obj(thisObject=center, args=(2, ("internal.mp4", object()))))
        native.event(Obj(thisObject=center, args=(2, ("some-cached-file.mp4", object()))))
        rows = self.book.snapshot(3, None)[1]
        self.assertEqual([(r.done, r.progress) for r in rows], [("done", 1000)])

    def test_video_metadata_matches_file_key_and_keeps_equal_resolutions_distinct(self):
        self.native.kinds = {1: "video"}
        self.native.loader = Obj(getAttachFileName=lambda doc: doc.native_key)
        self.native.msg_class = Obj
        video = Obj(w=1280, h=720, getClass=lambda: Obj(getSimpleName=lambda: "TL_documentAttributeVideo"))
        title = Obj(file_name="/do-not-display/sample.mp4",
                    getClass=lambda: Obj(getSimpleName=lambda: "TL_documentAttributeFilename"))
        original = Obj(native_key="original", mime_type="video/mp4", attributes=[video, title])
        alternate = Obj(native_key="alternate", mime_type="video/mp4", attributes=[video])
        media = Obj(document=original, alt_documents=Obj(size=lambda: 1, get=lambda i: alternate))
        parent = Obj(messageOwner=Obj(media=media, noforwards=False), currentAccount=1,
                     getDialogId=lambda: 2, getId=lambda: 3, isSecretMedia=lambda: False)
        operation = Obj(getCurrentType=lambda: 1, parentObject=parent)

        orig = self.native.metadata(operation, "original")
        alt = self.native.metadata(operation, "alternate")
        self.assertEqual((orig.rendition, alt.rendition), ("original", "alternate"))
        self.assertEqual((orig.height, alt.height), (720, 720))
        self.assertEqual(orig.name, "")
        self.assertEqual(orig.message, alt.message)
        self.assertEqual(self.native.metadata(operation, "unknown").rendition, "")
        parent.messageOwner.noforwards = True
        self.assertEqual(self.native.metadata(operation, "original").name, "")

    def test_upload_uses_ack_progress_and_avoids_resumed_bytes_in_first_rate(self):
        native = self.native
        native.events = {1: "fileUploadProgressChanged", 2: "fileUploaded"}
        native.current_account = Obj(getInt=lambda center: 1)
        path = "/private/myfile.mp4"
        self.book.snapshot(1, (100, 100))
        with patch.object(traffic, "monotonic", return_value=1.5):
            native.event(Obj(thisObject=None, args=(1, (path, 800, 1000, False))))
        row = self.book.snapshot(2, (100, 140))[1][0]
        self.assertEqual((row.direction, row.info.name, row.progress, row.rate), ("up", "myfile.mp4", 800, 0))

        with patch.object(traffic, "monotonic", return_value=2.5):
            for _ in range(2):
                native.event(Obj(thisObject=None, args=(1, (path, 900, 1000, False))))
        row = self.book.snapshot(3, (100, 240))[1][0]
        self.assertEqual((row.progress, row.rate), (900, 100))
        native.event(Obj(thisObject=None, args=(2, (path, None, None, None, None, 1000))))
        row = self.book.snapshot(4, (100, 240))[1][0]
        self.assertEqual((row.done, row.progress), ("done", 1000))
        self.assertFalse(row.active(4))

    def test_http_progress_uses_its_source_and_absorbs_out_of_order_ui_updates(self):
        url = "https://test.invalid/private/link"
        key = traffic.task_key("down", 0, url)
        self.book.cumulative(key, 100, 500, lambda: traffic.FileInfo("http_file"), 1)
        self.book.progress(key, 50, 500)
        self.book.cumulative(key, 150, 500, lambda: traffic.FileInfo("http_file"), 2)

        row = self.book.snapshot(2, None)[1][0]
        self.assertEqual((row.transferred, row.progress, row.info.name), (150, 150, ""))
        self.assertEqual(traffic.local_name(url), "")

    def test_spikes_require_a_full_sample_and_wait_for_a_matching_file(self):
        kb = 1024
        snapshot = self.book.snapshot
        self.assertEqual(snapshot(0, (0, 0))[0], (0, 0))
        self.assertEqual(snapshot(1, (90 * kb, 70 * kb))[2], [])
        key = traffic.task_key("down", 0, "file")
        self.book.payload(key, 1, 80 * kb, 100 * kb, lambda: traffic.FileInfo("file"), 1.5, False)

        _, _, spikes = snapshot(2, (90 * kb, 80 * kb))
        self.assertEqual([(s.direction, s.rate) for s in spikes], [("up", 70 * kb)])
        self.assertEqual(snapshot(302, (90 * kb, 80 * kb))[1:], ([], []))
        self.assertIsNone(snapshot(303, None)[0])

    def test_clear_keeps_deduplication_but_drops_ui_history(self):
        key = traffic.task_key("down", 0, "file")
        info = lambda: traffic.FileInfo("file")
        self.book.payload(key, 1, 100, 1000, info, 1, False)
        self.book.clear()
        self.book.payload(key, 1, 100, 1000, info, 2, False)
        self.assertEqual(self.book.snapshot(3, None)[1], [])
        self.book.payload(key, 2, 100, 1000, info, 4, False)
        self.assertEqual(self.book.snapshot(4, None)[1][0].transferred, 100)

    def test_monitor_hook_matches_the_exact_overload_and_never_changes_its_result(self):
        def java_type(name):
            return Obj(getName=lambda: name)

        def method(signature, flags):
            return Obj(getName=lambda: "reportProgress", getModifiers=lambda: flags,
                       getReturnType=lambda: java_type("void"),
                       getParameterTypes=lambda: list(map(java_type, signature)),
                       setAccessible=lambda _: None)

        correct = method(("long", "long"), 2)
        other = [method(("int", "long"), 2), method(("long", "long"), 8)]
        bridge = Obj(getClass=lambda: Obj(getDeclaredMethods=lambda: [correct, *other]))
        handles = []
        observed = []
        calls = []
        monitor = Obj(active=True, observation_error=False, handles=handles,
                      plugin=Obj(hook_method=lambda member, callback: calls.append((member, callback)) or "handle"))
        with patch.object(traffic, "jclass", return_value=bridge):
            traffic.Monitor.install(monitor, "Owner", "reportProgress", ("long", "long"), "void",
                                    lambda param: observed.append(param.args))
        self.assertEqual(handles, ["handle"])
        self.assertIs(calls[0][0], correct)
        param = Obj(args=[2, 4], result=object())
        result = param.result
        calls[0][1].before_hooked_method(param)
        monitor.active = False
        calls[0][1].before_hooked_method(param)
        self.assertEqual(observed, [[2, 4]])
        self.assertIs(param.result, result)

    def test_alert_settings_default_to_quiet_mode_and_keep_explicit_off(self):
        plugin = traffic.TrafficMonitorPlugin()
        plugin.get_setting = lambda key, default: False if key == traffic.FLOATING else default
        plugin.monitor = traffic.Monitor(plugin)
        self.assertTrue(plugin.monitor.quiet)
        self.assertFalse(plugin.monitor.floating)
        switches = {s.key: s for s in plugin.create_settings() if hasattr(s, "key")}
        self.assertTrue(switches[traffic.QUIET].default)
        self.assertFalse(switches[traffic.SENSITIVE].default)
        switches[traffic.SENSITIVE].on_change(True)
        self.assertEqual(plugin.monitor.threshold, 32768)
        switches[traffic.QUIET].on_change(False)
        self.assertFalse(plugin.monitor.quiet)

    def test_threshold_for_both_directions_peak_hold_and_reset(self):
        self.monitor.threshold = traffic.ALERT_RATE
        ui = traffic.FloatingMonitor(self.monitor)
        ui.sample(1, ((traffic.ALERT_RATE - 1, 0), [], []))
        self.assertEqual(ui.peak, (0, 0))
        ui.sample(2, ((0, traffic.ALERT_RATE), [], []))
        ui.sample(3, ((262144, 0), [], []))
        ui.sample(4, ((0, 0), [], []))
        self.assertEqual(ui.last_burst, 3)
        self.assertEqual(ui.peak, (262144, 131072))
        self.monitor.threshold = traffic.SPIKE_MIN
        ui.sample(12, ((32768, 0), [], []))
        self.assertEqual(ui.peak, (32768, 0))
        ui.reset_peak()
        self.assertEqual(ui.peak, (0, 0))

    def test_window_transition_redraw_does_not_resample(self):
        from unittest.mock import Mock
        seen = []
        monitor = Obj(activity=object(), floating=True, overlay=Obj(open=False), redraw=Mock())
        with patch.object(traffic, "run_on_ui_thread", side_effect=lambda fn, delay: seen.append((fn, delay))):
            traffic.Monitor.window_changed(monitor, True)
            monitor.redraw.assert_called_once_with()
            traffic.Monitor.window_changed(monitor, False)
        self.assertEqual(seen, [(monitor.redraw, 1)])

    def test_viewer_exit_only_fades_matching_tint_and_never_hides_bubbles(self):
        from unittest.mock import Mock
        main = self.monitor.overlay = traffic.FloatingMonitor(self.monitor)
        other = main.mirror = traffic.FloatingMonitor(self.monitor, main)
        main.ball, other.ball, other.tint = Mock(), Mock(), Mock()
        other.backdrop = Mock()
        other.backdrop.equals.side_effect = lambda x: x is other.backdrop
        change = lambda obj, a: traffic.Monitor.backdrop_changed(self.monitor, Obj(thisObject=obj, args=[a]))
        change(object(), 0)
        change(other.backdrop, 255)
        other.tint.setAlpha.assert_not_called()
        for value in (127, 31, 0, 255):
            change(other.backdrop, value)
            other.tint.setAlpha.assert_called_with(value / 255.0)
        main.ball.setVisibility.assert_not_called()
        other.ball.setVisibility.assert_not_called()
        other.ball.setAlpha.assert_not_called()
        main.mirror = None
        change(other.backdrop, 0)
        self.assertEqual(other.tint.setAlpha.call_count, 4)

    def test_screen_anchor_and_fullscreen_drag_use_decor_coordinates(self):
        params = patch.object(traffic, "jclass", return_value=lambda w,h,g: Obj(width=w, height=h, gravity=g))
        params.start()
        self.addCleanup(params.stop)
        from unittest.mock import Mock
        self.monitor.viewer_layout = True
        self.monitor.plugin = Mock()
        self.monitor.plugin.get_setting.side_effect = lambda k,d: d
        main = traffic.FloatingMonitor(self.monitor)
        mirror = main.mirror = traffic.FloatingMonitor(self.monitor, main)
        for ui, width, height in ((main, 400, 800), (mirror, 450, 1020)):
            ui.density, ui.host, ui.ball = 1, Mock(), Mock()
            ui.host.getWidth.return_value, ui.host.getHeight.return_value = width, height
            ui.ball_mode, ui.ball_width = "idle", 44
            ui.ball.getWidth.return_value = 44
            ui.ball.getLayoutParams.return_value = Obj(topMargin=0, gravity=0)
            ui._align_ball = Mock()
        main.host.getPaddingTop.return_value = 12
        main.host.getPaddingLeft.return_value = 0
        main.host.getPaddingRight.return_value = 0
        mirror._screen_origin = lambda host: (18, 70) if host is main.host else (4, 10)
        main._dock()
        mirror._layout_viewer()
        x, y, right, bottom = mirror.ball.layout.call_args.args
        self.assertEqual(x + 4, 18 + 400 - 44 - 8)
        self.assertEqual(y + 10, 82 + main.ball.setLayoutParams.call_args.args[0].topMargin)
        self.assertEqual((right - x, bottom - y), (44, 44))
        mirror.ball.isLayoutRequested.return_value = False
        mirror._layout_viewer()
        mirror.ball.measure.assert_called_once()
        mirror.ball.getLeft.return_value, mirror.ball.getTop.return_value = x, y
        for action, dx, dy in [(0,0,0), (2,-310,90), (1,-310,90)]:
            mirror._move(mirror.ball, Obj(getActionMasked=lambda: action, getRawX=lambda: x+dx,
                                          getRawY=lambda: y+dy))
        self.assertTrue(main.left)
        self.assertEqual(main.height_fraction, mirror.height_fraction)
        self.assertEqual(main.ball.setLayoutParams.call_args.args[0].topMargin, y + 90 - 72)
        self.assertEqual(mirror.ball.layout.call_args.args[:2], (22, y + 90))

    def test_glass_uses_page_source_once_and_releases_on_video(self):
        from unittest.mock import Mock
        ui = traffic.FloatingMonitor(self.monitor)
        ui.density, ui.host, ui.frost = 2, Mock(), Mock()
        self.monitor.activity = Mock()
        decor = self.monitor.activity.getWindow().getDecorView()
        ui.host.equals.side_effect = lambda v: v is decor
        page, engine, factory = Mock(), Mock(), Mock()
        page.equals.side_effect = lambda v: v is page
        page.getClass().getName.return_value = "org.telegram.ui.ChatActivity"
        factory.getSource().getClass().getName.return_value = "org.telegram.utils.glass.source.GlassSourceRenderNode"
        def lookup(owner, name):
            return Obj(get=lambda target: {"engine": engine, "glassBackgroundDrawableFactoryFrosted": factory}[name])
        with patch.object(traffic, "jclass", return_value=Obj(getLastFragment=lambda: page)), patch.object(
                traffic, "field", side_effect=lookup):
            ui._sync_glass()
            ui._sync_glass()
            engine.registerDrawable.assert_called_once_with(ui.frost, factory.create.return_value)
            ui.host.equals.return_value = False
            ui.host.equals.side_effect = None
            ui._sync_glass()
            engine.unregisterDrawable.assert_called_once_with(factory.create.return_value)
            ui.frost.setBackground.assert_called_with(None)
            self.assertIsNone(ui.glass)

    def test_translucent_tint_without_native_blur(self):
        from unittest.mock import Mock
        ui = traffic.FloatingMonitor(self.monitor)
        ui.density, ui.tint, ui._background = 1, Mock(), Mock()
        with patch.object(traffic, "jclass", side_effect=LookupError):
            for mode in ("idle", "live", "peak"):
                ui._style_ball(mode)
                alpha = (ui._background.call_args.args[0] >> 24) & 255
                self.assertTrue(0 < alpha < 255)
                ui.tint.setBackground.assert_called_with(ui._background.return_value)

    def motion_fixture(self, width, left=False):
        from unittest.mock import Mock
        ui = traffic.FloatingMonitor(self.monitor)
        ui.density, ui.left = 1, left
        ui.ball, ui.surface, ui.readout = Mock(), Mock(), Mock()
        ui.ball_mode = "idle" if width == 44 else "live"
        ui.ball_width, ui.ball_alpha = width, 1.0
        params = Obj(width=width)
        ui.ball.getLayoutParams.return_value = params
        ui.ball.getWidth.side_effect = lambda: params.width
        for view in (ui.ball, ui.surface, ui.readout):
            animator = view.animate.return_value
            for name in ("translationX", "alpha", "setDuration", "setInterpolator", "withEndAction"):
                getattr(animator, name).return_value = animator
        classes = {"android.animation.ValueAnimator": Obj(areAnimatorsEnabled=lambda: True),
                   "android.view.animation.DecelerateInterpolator": object}
        ctx = patch.object(traffic, "jclass", side_effect=classes.__getitem__)
        ctx.start()
        self.addCleanup(ctx.stop)
        return ui

    def test_ball_reverses_mid_fade_without_jumping_or_hiding(self):
        ui = self.motion_fixture(152)
        ui._animate_ball("hidden")
        old = ui.motion
        ui.surface.animate.return_value.withEndAction.assert_called_once_with(old)
        ui._animate_ball("live")
        ui.surface.animate.return_value.cancel.assert_called_once()
        ui.surface.setTranslationX.assert_not_called()
        old.run()
        self.assertIsNotNone(ui.motion)
        ui.motion.run()
        self.assertEqual((ui.ball_width, ui.ball_alpha), (152, 1.0))
        self.assertIsNone(ui.motion)
        ui.ball.setVisibility.assert_called_with(0)
        ui.ball.setLayoutParams.assert_not_called()

    def test_native_reveal_one_resize_per_transition_and_touch_passthrough(self):
        for left in (False, True):
            ui = self.motion_fixture(44, left)
            ui._animate_ball("live")
            sign = -1 if left else 1
            ui.surface.setTranslationX.assert_called_once_with(sign * 108.0)
            ui.readout.setTranslationX.assert_called_once_with(-sign * 108.0)
            ui.ball.setLayoutParams.assert_called_once()
            ui.ball.setClickable.assert_called_with(False)
            action = ui.motion
            ui._animate_ball("peak")
            self.assertIs(ui.motion, action)
            ui.surface.animate.return_value.start.assert_called_once()
            for offset in range(108, 0, -1):
                ui.surface.getTranslationX.return_value = sign * offset
                self.assertTrue(ui._hit_ball(10 if left else 142))
                self.assertFalse(ui._hit_ball(152 if left else 0))
            event = Obj(getActionMasked=lambda: 0, getRawX=lambda: 2, getRawY=lambda: 3,
                        getX=lambda: 152 if left else 0)
            self.assertFalse(ui._move(ui.ball, event))
            self.assertIsNone(ui.drag)
            action.run()
            ui.ball.setLayoutParams.assert_called_once()
            ui.ball.setClickable.assert_called_with(True)
            ui._animate_ball("idle")
            ui.surface.animate.return_value.translationX.assert_called_with(sign * 108.0)
            ui.ball.setLayoutParams.assert_called_once()
            ui.motion.run()
            self.assertEqual(ui.ball.setLayoutParams.call_count, 2)
            self.assertEqual(ui.ball.getLayoutParams().width, 44)
            ui.readout.setAlpha.assert_called_with(0.0)

    def test_native_completion_after_detach_is_inert(self):
        ui = self.motion_fixture(44)
        ui._animate_ball("live")
        action = ui.motion
        ui._stop_motion()
        ui.ball = ui.surface = ui.readout = None
        action.run()
        self.assertIsNone(ui.motion)

    def test_disabled_animations_and_mirrored_ball(self):
        from unittest.mock import Mock
        ui = traffic.FloatingMonitor(self.monitor)
        ui.density = 2
        ui.ball, ui.glyph, ui.readout, ui.surface = Mock(), Mock(), Mock(), Mock()
        ui.ball.getLayoutParams.return_value = Obj(width=304)
        ui.ball_width, ui.ball_alpha, ui.ball_side, ui.ball_mode = 152, 1.0, None, "live"
        with patch.object(traffic, "jclass", side_effect={
                "android.animation.ValueAnimator": Obj(areAnimatorsEnabled=lambda: False),
                "android.widget.FrameLayout$LayoutParams": lambda w,h,g: Obj(gravity=g)}.__getitem__):
            ui._animate_ball("idle")
            self.assertEqual(ui.ball.getLayoutParams().width, 88)
            ui.readout.setAlpha.assert_called_with(0.0)
            ui._align_ball()
            self.assertEqual(ui.readout.setLayoutParams.call_args.args[0].rightMargin, 72)
            ui.left = True
            ui._align_ball()
            self.assertEqual(ui.readout.setLayoutParams.call_args.args[0].leftMargin, 72)
            ui._animate_ball("hidden")
            ui.ball.setVisibility.assert_called_with(8)

    def test_drag_persists_side_and_clamped_height_without_opening(self):
        from unittest.mock import Mock
        self.monitor.plugin = Mock()
        self.monitor.plugin.get_setting.side_effect = lambda key, default: default
        ui = traffic.FloatingMonitor(self.monitor)
        ui.host, ui.density, ui._dock = Mock(), 1, Mock()
        ui.host.getWidth.return_value = 400
        ui.host.getHeight.return_value = 800
        view = Mock()
        view.getLeft.return_value = 330
        view.getTop.return_value = 400
        view.getWidth.return_value = 60
        for action, x, y in [(0, 350, 405), (2, 15, 9), (1, 15, 9)]:
            ui._move(view, Obj(getActionMasked=lambda: action, getRawX=lambda: x, getRawY=lambda: y))
        self.assertTrue(ui.left)
        self.assertEqual(ui.height_fraction, 0)
        self.monitor.plugin.set_setting.assert_any_call("dock_left", True)
        self.monitor.plugin.set_setting.assert_any_call("dock_y", 0)
        view.performClick.assert_not_called()

    def test_scroll_leaves_top_edge_for_native_swipe(self):
        from unittest.mock import Mock
        ui = traffic.FloatingMonitor(self.monitor)
        ui.scroll = Mock()
        for scrolled in (False, True):
            ui.scroll.canScrollVertically.return_value = scrolled
            self.assertFalse(ui._scroll_touch(None, Obj(getActionMasked=lambda: 0)))
            self.assertEqual(ui.scroll.requestDisallowInterceptTouchEvent.called, scrolled)
        ui.scroll.requestDisallowInterceptTouchEvent.assert_called_once_with(True)

    def test_stream_context_requires_unique_recent_account_file_match(self):
        self.monitor.tracing = True
        self.native.kinds = {1: "video"}
        self.native.loader = Obj(getAttachFileName=lambda doc: doc.native_key)
        self.native.msg_class = Obj
        self.native.chat_details = lambda msg: "Channel"
        doc = Obj(native_key="v.mp4", mime_type="video/mp4", attributes=[])
        msg = Obj(currentAccount=1, getId=lambda: 42, getDialogId=lambda: -10,
                  isVideo=lambda: True, messageOwner=Obj(media=Obj(document=doc)))
        op = Obj(currentAccount=1, getCurrentType=lambda: 1, parentObject=None)
        lookup = lambda: self.native.metadata(op, "v.mp4")
        with patch.object(traffic, "preview_issue", return_value=""), patch.object(
                traffic, "jclass", return_value=lambda v: Obj(get=lambda: v)), patch.object(
                traffic, "monotonic", return_value=1) as clock:
            self.native.remember(msg)
            self.assertEqual(lookup().chat, "Channel")
            self.assertTrue(lookup().inferred)
            self.assertIs(lookup().cover_ref.get(), msg)
            op.currentAccount = 2
            self.assertFalse(lookup().chat)
            op.currentAccount = 1
            self.native.remember(Obj(**{**vars(msg), "getDialogId": lambda: -11}))
            self.assertFalse(lookup().chat)
            clock.return_value = 50
            self.native.remember(msg)
            self.assertTrue(lookup().chat)
            clock.return_value = 96
            self.assertFalse(lookup().chat)

    def test_native_lists_recover_ended_video_without_importing_other_files(self):
        self.monitor.tracing = True
        self.native.loader = Obj(getAttachFileName=lambda doc: doc.native_key)
        self.native.chat_details = lambda msg: "Channel"
        doc = Obj(native_key="v.mp4", mime_type="video/mp4", attributes=[])
        msg = Obj(currentAccount=1, getId=lambda: 42, getDialogId=lambda: -1,
                  isVideo=lambda: True, messageOwner=Obj(media=Obj(document=doc)))
        other = Obj(**{**vars(msg), "getDialogId": lambda: -2})
        entries = lambda rows: Obj(size=lambda: len(rows), get=rows.__getitem__)
        controller = Obj(downloadingFiles=entries([other]), recentDownloadingFiles=entries([msg]))
        classes = {traffic.M + "UserConfig": Obj(selectedAccount=1),
                   traffic.M + "DownloadController": Obj(getInstance=lambda account: controller),
                   "java.lang.ref.WeakReference": lambda v: Obj(get=lambda: v)}
        key = traffic.task_key("down", 1, "v.mp4")
        self.book.payload(key, 1, 16, 19, lambda: traffic.FileInfo("video"), 1, False)
        self.book.finish(key, "ended")
        with patch.object(traffic, "jclass", side_effect=classes.__getitem__), patch.object(
                traffic, "preview_issue", return_value=""):
            self.native.match_downloads(2)
            self.assertFalse(self.book.files[key].info.chat)
            controller.downloadingFiles = entries([])
            self.native.match_downloads(9)
            row = self.book.files[key]
            self.assertEqual((row.info.chat, row.done, row.transferred), ("Channel", "ended", 16))
            self.assertTrue(row.info.from_queue)
            self.assertIs(row.info.cover_ref.get(), msg)
            self.assertEqual(len(self.book.files), 1)
            row.info = traffic.replace(row.info, cover_ref=Obj(get=lambda: None))
            self.native.match_downloads(15)
            self.assertIs(row.info.cover_ref.get(), msg)

    def test_viewer_message_field_when_getter_missing(self):
        msg, viewer = object(), Obj()
        with patch.object(traffic, "field", return_value=Obj(get=lambda v: msg)) as field:
            self.assertIs(traffic.viewer_message(viewer), msg)
            field.assert_called_once_with(traffic.VIEWER, "currentMessageObject")
            viewer.getCurrentMessageObject = lambda: None
            self.assertIsNone(traffic.viewer_message(viewer))

    def test_native_cover_memory_filters_and_access_guard(self):
        from unittest.mock import Mock, call
        location = Obj(volume_id=31, local_id=9)
        thumb = Obj(w=90, h=160, location=location, getClass=lambda: Obj(getSimpleName=lambda: "TL_photoSize"))
        media = Obj(document=Obj(thumbs=[]), video_cover=Obj(key=None, sizes=[thumb]))
        msg = Obj(currentAccount=1, getDialogId=lambda: -1, getId=lambda: 5, messageOwner=Obj(media=media))
        info = traffic.FileInfo("video", message=traffic.message_tag(msg), cover_ref=Obj(get=lambda: msg))
        image, loader, cache, drawable = Mock(), Mock(), Mock(), Mock()
        cache.getImageFromMemory.side_effect = [None, drawable]
        bitmap = drawable.getBitmap.return_value
        bitmap.isRecycled.return_value = False
        bitmap.getWidth.return_value, bitmap.getHeight.return_value = 90, 160
        classes = {traffic.IMAGE: Obj(getInstance=lambda: cache),
                   traffic.M+"FileLoader": Obj(getInstance=lambda a: loader),
                   "android.graphics.Bitmap$Config": Obj(ARGB_8888=1)}
        with patch.object(traffic, "safe_preview", return_value=False) as safe, patch.object(
                traffic, "jclass", side_effect=classes.__getitem__):
            self.assertFalse(traffic.local_cover(info, image))
            cache.getImageFromMemory.assert_not_called()
            safe.return_value = True
            self.assertTrue(traffic.local_cover(info, image))
            self.assertEqual(cache.getImageFromMemory.call_args_list,
                             [call(location, None, "40_40"), call(location, None, "40_40_b")])
            image.setImageBitmap.assert_called_once_with(bitmap.copy.return_value)
            loader.getPathToAttach.assert_not_called()
            image.setImage.assert_not_called()
            media.video_cover.key = b"private"
            self.assertEqual(list(traffic.cover_sizes(msg)), [])
            media.video_cover = None
            msg.photoThumbs = [thumb]
            self.assertEqual(list(traffic.cover_sizes(msg)), [thumb])

    def test_bound_download_cell_recovers_video_and_thumbnail_after_completion(self):
        from unittest.mock import Mock
        indexed = lambda *items: Obj(size=lambda: len(items), get=items.__getitem__)
        self.native.loader = Obj(getAttachFileName=lambda item: item.native_key)
        self.native.msg_class = Obj
        self.monitor.tracing = True
        self.native.chat_details = lambda msg: "Group"
        attr = Obj(w=720, h=1280, duration=22, getClass=lambda: Obj(getSimpleName=lambda: "TL_documentAttributeVideo"))
        thumb = Obj(location=1, native_key="3_8.jpg", w=160, h=90,
                    getClass=lambda: Obj(getSimpleName=lambda: "TL_photoSize"))
        doc = Obj(native_key="2_47.mp4", mime_type="video/mp4", attributes=indexed(attr), thumbs=indexed(thumb))
        msg = Obj(currentAccount=1, getId=lambda: 42, getDialogId=lambda: -10,
                  messageOwner=Obj(media=Obj(document=doc, alt_documents=indexed())))
        msg.equals = lambda other: msg is other
        keys = []
        for name, kind in [(doc.native_key, "video"), (thumb.native_key, "image")]:
            key = traffic.task_key("down", 1, name)
            keys.append(key)
            self.book.payload(key, len(keys), 3, 19, lambda: traffic.FileInfo(kind), 1, False)
            self.book.finish(key, "done")
        cell, loader, image = Mock(), Mock(), Mock()
        cell.getMessage.return_value = msg
        drawable = cell.getImageView.return_value.getImageReceiver.return_value.getDrawable.return_value
        drawable.getClass.return_value.getName.return_value = "android.graphics.drawable.BitmapDrawable"
        bitmap = drawable.getBitmap.return_value
        bitmap.isRecycled.return_value = False
        bitmap.getWidth.return_value = bitmap.getHeight.return_value = 100
        loader.getAttachFileName = self.native.loader.getAttachFileName
        loader.getPathToAttach.return_value.isFile.return_value = False
        classes = {"java.lang.ref.WeakReference": lambda value: Obj(get=lambda: value),
                   "android.graphics.Bitmap$Config": Obj(ARGB_8888=1),
                   traffic.M + "FileLoader": Obj(getInstance=lambda account: loader)}
        with patch.object(traffic, "jclass", side_effect=classes.__getitem__), patch.object(
                traffic, "preview_issue", return_value=""), patch.object(traffic, "monotonic", return_value=100):
            self.native.bound_document(Obj(thisObject=cell, args=[msg, True]))
            video, photo = (self.book.files[key].info for key in keys)
            self.assertEqual((video.chat, video.height, video.duration), ("Group", 720, 22))
            self.assertEqual((photo.kind, photo.chat, photo.thumb_key), ("image", "Group", hash(thumb.native_key)))
            self.assertTrue(traffic.local_cover(video, image))
            image.setImageBitmap.assert_called_once_with(bitmap.copy.return_value)
            cell.getMessage.return_value = object()
            self.assertFalse(traffic.local_cover(video, image))
            bitmap.copy.assert_called_once()
            file = loader.getPathToAttach.return_value
            file.isFile.return_value = True
            file.length.return_value = 12000
            file.getAbsolutePath.return_value = "/cache/3_8.jpg"
            self.assertTrue(traffic.local_cover(photo, image))
            image.setImage.assert_called_once_with("/cache/3_8.jpg", "52_52", None)
            self.book.clear()
            self.assertFalse(self.book.cells)

    def test_real_preview_checks_and_categorized_fallback(self):
        self.monitor.tracing = True
        empty = Obj(isEmpty=lambda: True)
        media = Obj(document=Obj(key=None), ttl_seconds=0, extended_media=empty,
                    getClass=lambda: Obj(getName=lambda: traffic.T+"TLRPC$TL_messageMediaDocument"))
        raw = Obj(media=media, ttl=0, ttl_period=0, noforwards=False, restriction_reason=empty)
        msg = Obj(messageOwner=raw, currentAccount=1, getId=lambda: 7, getDialogId=lambda: -11,
                  isVideo=lambda: True, isSecretMedia=lambda: False, needDrawBluredPreview=lambda: False,
                  isHiddenSensitive=lambda: False, hasMediaSpoilers=lambda: False, canForwardMessage=lambda: True)
        chat = Obj(title="Channel", noforwards=False)
        controller = Obj(isPeerNoForwards=lambda did: False, getChat=lambda n: chat if n.value == 11 else None)
        classes = {traffic.M+"MessageObject": Obj(isEphemeral=lambda owner: owner.ttl > 0),
                   traffic.M+"UserConfig": Obj(selectedAccount=1),
                   traffic.M+"DialogObject": Obj(isEncryptedDialog=lambda did: False),
                   traffic.M+"MessagesController": Obj(getInstance=lambda a: controller),
                   "java.lang.Long": lambda n: Obj(value=n),
                   "java.lang.ref.WeakReference": lambda v: Obj(get=lambda: v)}
        with patch.object(traffic, "jclass", side_effect=classes.__getitem__):
            enrich = lambda: self.native.enrich(msg, traffic.FileInfo("video"))
            info = enrich()
            self.assertEqual(info.chat, "Channel")
            self.assertIs(info.cover_ref.get(), msg)
            msg.hasMediaSpoilers = lambda: True
            msg.isMediaSpoilersRevealed = False
            self.assertEqual(traffic.preview_issue(msg, visible=True), "spoiler")
            msg.isMediaSpoilersRevealed = True
            self.assertEqual(traffic.preview_issue(msg, visible=True), "")
            self.assertEqual(traffic.preview_issue(msg), "spoiler")
            raw.noforwards = True
            self.assertEqual(traffic.preview_issue(msg, visible=True), "protection")
            raw.noforwards = False
            msg.hasMediaSpoilers = lambda: False
            chat.noforwards = True
            self.assertEqual(enrich().cover_issue, "restricted")
            self.assertIsNone(enrich().cover_ref)
            chat.noforwards = False
            del msg.isHiddenSensitive
            self.assertEqual(enrich().cover_issue, "api")

    def test_attribute_errors_do_not_lose_source_or_trace(self):
        self.monitor.tracing = True
        self.native.chat_details = lambda msg: "Group"
        self.native.loader = Obj(getAttachFileName=lambda doc: "v.mp4")
        doc = Obj(mime_type="video/mp4", attributes=Obj(size=lambda: 1, get=lambda i: object()))
        msg = Obj(currentAccount=1, getId=lambda: 123, getDialogId=lambda: -15,
                  messageOwner=Obj(media=Obj(document=doc)))
        with patch.object(traffic, "preview_issue", return_value=""), patch.object(
                traffic, "jclass", return_value=lambda value: Obj(get=lambda: value)):
            info = self.native.describe(msg, "v.mp4", "video")
            self.assertEqual((info.height, info.chat), (0, "Group"))
            self.assertTrue(self.book.request("key", "preview", False, info.message, 1, doc))
            self.assertEqual(self.book.requests["key"].source, "preview")

    def test_photo_sizes_checked_against_message_and_access(self):
        self.monitor.tracing = True
        self.native.loader = Obj(getAttachFileName=lambda thumb: thumb.native_key)
        self.native.chat_details = lambda msg: "Group"
        thumb = Obj(native_key="pic.jpg", location=1)
        media = Obj(photo=Obj(sizes=[thumb]), ttl_seconds=0, extended_media=Obj(isEmpty=lambda: True),
                    getClass=lambda: Obj(getName=lambda: traffic.T + "TLRPC$TL_messageMediaPhoto"))
        raw = Obj(media=media, noforwards=False, ttl=0, ttl_period=0, restriction_reason=Obj(isEmpty=lambda: True))
        msg = Obj(currentAccount=1, getDialogId=lambda: 12, getId=lambda: 123, messageOwner=raw,
                  isSecretMedia=lambda: False, needDrawBluredPreview=lambda: False, isEphemeral=lambda: False,
                  isHiddenSensitive=lambda: False, hasMediaSpoilers=lambda: False, canForwardMessage=lambda: True)
        classes = {traffic.M + "UserConfig": Obj(selectedAccount=1),
                   traffic.M + "MessagesController": Obj(getInstance=lambda a: Obj(isPeerNoForwards=lambda d: False)),
                   traffic.M + "DialogObject": Obj(isEncryptedDialog=lambda d: False),
                   "java.lang.ref.WeakReference": lambda value: Obj(get=lambda: value)}
        with patch.object(traffic, "jclass", side_effect=classes.__getitem__):
            self.assertIs(self.native.describe(msg, "pic.jpg", "image").cover_ref.get(), msg)
            self.assertIsNone(self.native.describe(msg, "other.jpg", "image").cover_ref)
            media.getClass = lambda: Obj(getName=lambda: traffic.T + "TLRPC$TL_messageMediaPhoto_layer223")
            self.assertEqual(traffic.preview_issue(msg), "")
            thumb.location = Obj(key=b"secret")
            self.assertEqual(traffic.preview_issue(msg), "restricted")
            thumb.location = Obj(key=None)
            raw.noforwards = True
            self.assertIsNone(self.native.describe(msg, "pic.jpg", "image").cover_ref)

    def test_large_photo_uses_same_photo_small_cache_only(self):
        from unittest.mock import Mock
        def size(name, width):
            return Obj(location=Obj(key=None), native_key=name, w=width, h=width,
                       getClass=lambda: Obj(getSimpleName=lambda: "TL_photoSize"))
        large, small = size("large", 1920), size("small", 90)
        photo = Obj(sizes=[large, small])
        msg = Obj(currentAccount=1, getDialogId=lambda: 1, getId=lambda: 2,
                  messageOwner=Obj(media=Obj(photo=photo)))
        info = traffic.FileInfo("image", message=traffic.message_tag(msg),
                                thumb_key=hash("large"), cover_ref=Obj(get=lambda: msg))
        image, loader = Mock(), Mock()
        loader.getAttachFileName = lambda t: t.native_key
        file = loader.getPathToAttach.return_value
        file.length.return_value = 4000
        file.getAbsolutePath.return_value = "/cache/small.jpg"
        with patch.object(traffic, "safe_preview", return_value=True), patch.object(
                traffic, "jclass", return_value=Obj(getInstance=lambda account: loader)):
            self.assertTrue(traffic.local_cover(info, image))
            loader.getPathToAttach.assert_called_once_with(small, True)
            photo.sizes = [small]
            self.assertFalse(traffic.local_cover(info, image))
            image.setImage.assert_called_once_with("/cache/small.jpg", "52_52", None)

    def test_large_static_thumbnail_is_scaled_without_recycling_original(self):
        from unittest.mock import Mock
        bitmap, image, android = Mock(), Mock(), Mock()
        bitmap.isRecycled.return_value = False
        bitmap.getWidth.return_value, bitmap.getHeight.return_value = 1280, 720
        with patch.object(traffic, "jclass", return_value=android):
            self.assertTrue(traffic.copy_cover(bitmap, image))
        android.createScaledBitmap.assert_called_once_with(bitmap, 160, 90, True)
        image.setImageBitmap.assert_called_once_with(android.createScaledBitmap.return_value)
        bitmap.recycle.assert_not_called()

    def test_viewer_thumb_checks_exact_document_parent_account_and_visibility(self):
        doc = Obj(native_key="v.mp4", thumbs=[])
        msg = Obj(currentAccount=1, getDialogId=lambda: 1, getId=lambda: 2,
                  messageOwner=Obj(media=Obj(document=doc)))
        msg.equals = lambda other: other is msg
        receiver = Obj(getParentObject=lambda: msg, getCurrentAccount=lambda: 1)
        viewer = Obj(isVisible=lambda: True, getCurrentMessageObject=lambda: msg, centerImage=receiver)
        info = traffic.FileInfo("video", message=traffic.message_tag(msg), document_key=hash("v.mp4"))
        classes = {traffic.M+"FileLoader": Obj(getAttachFileName=lambda d: d.native_key),
                   traffic.VIEWER: Obj(getInstance=lambda: viewer, hasInstance=lambda: True)}
        with patch.object(traffic, "jclass", side_effect=classes.__getitem__), patch.object(
                traffic, "preview_issue", return_value="") as check:
            self.assertIs(traffic.visible_receiver(info)[0], receiver)
            check.return_value = "protection"
            self.assertEqual(traffic.visible_receiver(info), (None, "protection"))
            check.return_value = ""
            doc.native_key = "changed"
            self.assertIsNone(traffic.visible_receiver(info)[0])
            doc.native_key = "v.mp4"
            receiver.getCurrentAccount = lambda: 2
            self.assertIsNone(traffic.visible_receiver(info)[0])
            receiver.getCurrentAccount = lambda: 1
            receiver.getParentObject = lambda: None
            self.assertIsNone(traffic.visible_receiver(info)[0])
            receiver.getParentObject = lambda: msg
            viewer.isVisible = lambda: False
            self.assertIsNone(traffic.visible_receiver(info)[0])

    def test_viewer_only_thumbnail_cleared_on_close_and_protection(self):
        from unittest.mock import Mock
        self.monitor.tracing = True
        panel = traffic.FloatingMonitor(self.monitor)
        panel.context, panel.density, panel.frame_params = object(), 1, Mock()
        panel.colors = list(range(5))
        panel._text, panel._background = Mock(), Mock()
        slot = traffic.TransferViews(None, None, None, Mock(), None, None)
        info = traffic.FileInfo("video", message=(1, 2, 3), document_key=12, cover_issue="spoiler")
        row = traffic.Transfer(1, "down", info, 1, "")
        panel.message = info.message
        receiver = Mock()
        with patch.object(traffic, "visible_receiver", return_value=(receiver, "")) as live, patch.object(
                traffic, "jclass", return_value=Mock()), patch.object(traffic, "copy_cover", return_value=True) as copy:
            panel._bind_cover(slot, row)
            self.assertEqual(slot.reason, "")
            live.return_value = None, "protection"
            panel._bind_cover(slot, row)
            self.assertEqual(slot.reason, "protection")
            panel.message = None
            panel._bind_cover(slot, row)
            self.assertEqual(slot.reason, "spoiler")
            self.assertEqual(copy.call_count, 1)
            self.assertEqual(slot.icon.removeAllViews.call_count, 3)

    def test_static_chat_thumb_rechecks_cell_and_document(self):
        from unittest.mock import Mock
        doc = Obj(native_key="video", thumbs=[])
        media = Obj(document=doc)
        msg = Obj(currentAccount=1, getDialogId=lambda: 1, getId=lambda: 2, messageOwner=Obj(media=media))
        msg.equals = lambda other: other is msg
        receiver, image = Mock(), Mock()
        cell = Obj(isAttachedToWindow=lambda: True, getMessageObject=lambda: msg, getPhotoImage=lambda: receiver)
        loader = Obj(getAttachFileName=lambda d: d.native_key)
        info = traffic.FileInfo("video", message=traffic.message_tag(msg), document_key=hash("video"),
                                cover_ref=Obj(get=lambda: msg), cell_ref=Obj(get=lambda: cell))
        with patch.object(traffic, "safe_preview", return_value=True), patch.object(
                traffic, "copy_cover", return_value=True) as copy, patch.object(
                traffic, "jclass", return_value=Obj(getInstance=lambda account: loader)):
            self.assertTrue(traffic.local_cover(info, image))
            cell.getMessageObject = lambda: Obj(equals=lambda o: False)
            self.assertFalse(traffic.local_cover(info, image))
            cell.getMessageObject = lambda: msg
            doc.native_key = "edited"
            self.assertFalse(traffic.local_cover(info, image))
            copy.assert_called_once_with(receiver.getThumbBitmap.return_value, image)

    def test_binding_burst_skips_repeat_scan_but_not_download_row_or_clear(self):
        from unittest.mock import Mock
        self.monitor.tracing = True
        self.native.loader = Obj(getAttachFileName=Mock(return_value="file"))
        self.native.msg_class = Obj
        msg = Obj(currentAccount=1, getDialogId=lambda: 1, getId=lambda: 2,
                  messageOwner=Obj(media=Obj(document=Obj(mime_type="video/mp4"))))
        with patch.object(traffic, "jclass", return_value=lambda v: Obj(get=lambda: v)), patch.object(
                traffic, "monotonic", return_value=1):
            for _ in range(30):
                self.native.remember(msg)
            self.assertEqual(self.native.loader.getAttachFileName.call_count, 1)
            self.native.remember(msg, bound=True)
            self.book.clear()
            self.native.remember(msg)
            self.assertEqual(self.native.loader.getAttachFileName.call_count, 3)

    def test_light_bubble_avoids_resize_and_animations_across_quiet_cycles(self):
        ui = self.motion_fixture(152)
        self.monitor.light = True
        ui._animate_ball("hidden")
        ui.ball.setVisibility.assert_called_with(4)
        ui._animate_ball("live")
        ui.ball.setVisibility.assert_called_with(0)
        ui.ball.setLayoutParams.assert_not_called()
        ui.ball.animate.assert_not_called()
        ui.surface.animate.assert_not_called()

    def test_cover_only_uses_cached_thumb_and_rechecks_access(self):
        from unittest.mock import Mock
        image, loader = Mock(), Mock()
        thumb = Obj(location=1, w=160, h=90, getClass=lambda: Obj(getSimpleName=lambda: "TL_photoSize"))
        doc = Obj(mime_type="video/mp4", thumbs=[thumb])
        msg = Obj(currentAccount=0, getDialogId=lambda: -1, getId=lambda: 12,
                  messageOwner=Obj(media=Obj(document=doc)))
        info = traffic.FileInfo("video", message=traffic.message_tag(msg), cover_ref=Obj(get=lambda: msg))
        file = loader.getPathToAttach.return_value
        file.length.return_value = 4000
        file.getAbsolutePath.return_value = "/cache/cover.jpg"
        with patch.object(traffic, "safe_preview", return_value=True) as safe, patch.object(
                traffic, "jclass", return_value=Obj(getInstance=lambda account: loader)):
            self.assertTrue(traffic.local_cover(info, image))
            loader.getPathToAttach.assert_called_once_with(thumb, True)
            file.isFile.return_value = False
            self.assertFalse(traffic.local_cover(info, image))
            safe.return_value = False
            file.isFile.return_value = True
            self.assertFalse(traffic.local_cover(info, image))
            image.setImage.assert_called_once_with("/cache/cover.jpg", "52_52", None)

    def test_dual_balls_share_panel_and_lock_detaches_both(self):
        class View:
            def __init__(self, context):
                self.context = context
                self.children = []
                self.parent = None
                self.visibility = 0
                self.text = ""

            def __getattr__(self, name):
                if name.startswith("set"):
                    return lambda *args: setattr(self, name[3].lower() + name[4:], args[0])
                raise AttributeError(name)

            def equals(self, other):
                return self is other

            def addView(self, view, params=None):
                self.children.append(view)
                view.parent = self
                view.layoutParams = params

            def removeAllViews(self):
                self.children.clear()

            def removeView(self, view):
                self.children.remove(view)
                view.parent = None

            getContext = lambda self: self.context
            getTypeface = lambda self: None
            getText = lambda self: self.text
            getParent = lambda self: self.parent
            getLayoutParams = lambda self: self.layoutParams
            getWidth = lambda self: 380
            getHeight = lambda self: 760
            isAttachedToWindow = lambda self: True

        def layout(width, height, *args):
            return Obj(width=width, height=height, gravity=args[0] if args else 0)

        class Dialog(View):
            def __init__(self, context, *args):
                super().__init__(context)

            def requestWindowFeature(self, feature):
                pass

            def getWindow(self):
                return self

            def addFlags(self, flags):
                pass

            def show(self):
                self.showing = True

            def dismiss(self):
                self.showing = False
                self.onDismissListener.onDismiss(self)

        View.LayoutParams = staticmethod(layout)
        context = Obj(getResources=lambda: Obj(getDisplayMetrics=lambda: Obj(density=1.0)))
        decor, viewer_frame = View(context), View(context)
        activity = Obj(getWindow=lambda: Obj(getDecorView=lambda: decor))
        config = Obj(isWaitingForPasscodeEnter=False, appLocked=False)
        viewer = Obj(visible=False, getCurrentMessageObject=lambda: None)
        viewer.isVisible = lambda: viewer.visible
        theme = Obj(getColor=lambda k: k, key_dialogBackground=0, key_dialogTextBlack=1,
                    key_dialogTextGray2=2, key_dialogButton=3, key_dialogBackgroundGray=4)
        classes = {"android.app.Dialog": Dialog, "android.graphics.drawable.ColorDrawable": lambda color: color,
                   traffic.M + "SharedConfig": config, traffic.VIEWER: Obj(
            hasInstance=lambda: True, getInstance=lambda: viewer),
            "org.telegram.ui.ActionBar.Theme": theme, "android.widget.TextView": View,
            "android.widget.LinearLayout": View, "android.widget.ScrollView": View,
            "android.widget.FrameLayout$LayoutParams": layout, "android.widget.FrameLayout": View,
            "org.telegram.ui.ActionBar.BottomSheet": Dialog, "org.telegram.ui.Components.LineProgressView": View,
            "android.graphics.drawable.GradientDrawable": lambda: View(context),
            "android.text.TextUtils$TruncateAt": Obj(END=0)}
        monitor = Obj(active=True, floating=True, observation_error=False, quiet=True, threshold=131072, activity=activity,
                      native=Obj(available={"download", "events", "http_image", "http_file"}))
        with patch.object(traffic, "jclass", side_effect=classes.__getitem__):
            overlay = traffic.FloatingMonitor(monitor)
            overlay.zh = True
            overlay.viewer_container = Obj(get=lambda target: viewer_frame)
            row = traffic.Transfer(1, "down", traffic.FileInfo("video", "example.mp4", "alternate", 720),
                                   1, "00:00:01", total=1024, progress=256, transferred=128)
            snapshot = ((1024, 0), [row], [])
            monitor.redraw = lambda: overlay.update(activity, 9 if viewer.visible else 2, snapshot)
            monitor.redraw()
            self.assertFalse(decor.children)
            snapshot = ((262144, 0), [row], [])
            overlay.sample(2, snapshot)
            monitor.redraw()
            original = decor.children[0]
            self.assertEqual(len(overlay.glyph.children), 5)
            self.assertEqual(overlay.readout.text, "↓ 256 KiB/s")
            self.assertEqual(original.layoutParams.width, 152)
            overlay.sample(2.5, ((262144, 524288), [row], []))
            overlay.update(activity, 2.5, snapshot)
            self.assertEqual(len(overlay.glyph.children), 5)
            self.assertEqual(overlay.readout.text, "↑ 512 KiB/s")
            self.assertEqual(original.layoutParams.width, 152)
            overlay.sample(3, ((0, 0), [row], []))
            overlay.update(activity, 3, snapshot)
            self.assertIn("峰值", overlay.readout.text)
            overlay.update(activity, 8.5, snapshot)
            self.assertEqual(original.visibility, 8)
            monitor.quiet = False
            overlay.update(activity, 8.5, snapshot)
            self.assertEqual(original.layoutParams.width, 44)
            self.assertEqual(original.alpha, 1.0)
            self.assertEqual(len(overlay.glyph.children), 5)
            self.assertLess(overlay.glyph.children[1].rotation, 0)
            self.assertGreater(overlay.glyph.children[2].rotation, 0)
            self.assertEqual(overlay.readout.alpha, 0.0)
            monitor.quiet = True
            overlay.sample(9, snapshot)

            from unittest.mock import Mock
            engine = Mock()
            overlay.glass = (engine, object())
            viewer.visible = True
            monitor.redraw()
            engine.unregisterDrawable.assert_not_called()
            self.assertEqual(decor.children, [original])
            second = viewer_frame.children[0]
            self.assertIsNot(second, original)
            self.assertEqual((original.visibility, second.visibility), (0, 0))
            self.assertEqual(original.layoutParams.topMargin, second.layoutParams.topMargin)
            self.assertEqual(overlay.readout.text, overlay.mirror.readout.text)
            monitor.redraw()
            self.assertEqual(viewer_frame.children, [second])
            self.assertEqual(original.visibility, 0)
            engine.unregisterDrawable.assert_not_called()
            viewer.visible = False
            monitor.redraw()
            self.assertEqual(decor.children, [original])
            self.assertEqual(viewer_frame.children, [])
            self.assertEqual(original.visibility, 0)
            viewer.visible = True
            monitor.redraw()
            self.assertIs(viewer_frame.children[0], second)
            second.onClickListener(None)
            self.assertEqual(second.visibility, 8)
            self.assertTrue(overlay.dialog.cancelable)
            self.assertTrue(overlay.dialog.canceledOnTouchOutside)
            self.assertTrue(overlay.dialog.canDismissWithSwipe)
            self.assertIs(overlay.dialog.customView, overlay.sheet_root)
            self.assertEqual(overlay.item_views[0].bar.progress, 0.25)
            self.assertIn("25%", overlay.item_views[0].detail.text)
            self.assertIn("最近峰值", overlay.summary.text)
            self.assertEqual(overlay.ball.visibility, 8)
            self.assertIn("转码视频 720p", overlay.item_views[0].title.text)
            self.assertNotIn("example.mp4", overlay.item_views[0].title.text)
            self.assertIn("实收 128 B", overlay.item_views[0].detail.text)

            overlay.item_views[0].row.onClickListener(None)
            self.assertEqual(overlay.expanded, 1)
            overlay.item_views[0].row.onClickListener(None)
            self.assertIsNone(overlay.expanded)
            snapshot = ((0, 0), [], [])
            monitor.redraw()
            self.assertEqual(overlay.scroll.visibility, 8)
            self.assertEqual(overlay.empty_hint.visibility, 0)
            self.assertEqual(overlay.empty_hint.gravity, 17)
            self.assertEqual(overlay.empty_hint.layoutParams.width, -1)
            self.assertIn("文件传输", overlay.empty_hint.text)
            overlay.show_spikes = True
            monitor.redraw()
            self.assertIn("未归属", overlay.empty_hint.text)
            snapshot = ((0, 0), [], [Obj(direction="down", rate=50000, stamp="12:00")] * 2)
            monitor.redraw()
            self.assertEqual(overlay.empty_hint.visibility, 8)
            self.assertEqual(overlay.scroll.visibility, 0)
            self.assertEqual([slot.icon.visibility for slot in overlay.item_views], [8, 8])
            overlay.show_spikes = False
            snapshot = ((0, 0), [row], [])
            monitor.redraw()
            self.assertEqual(overlay.item_views[0].icon.visibility, 0)
            ended = traffic.replace(row, done="ended")
            active = traffic.replace(row, number=2, seen=9)
            completed = traffic.replace(row, number=3, seen=8, done="done", info=traffic.FileInfo("image"))
            snapshot = ((0, 0), [completed, ended, active], [])
            monitor.redraw()
            self.assertEqual([v.number for v in snapshot[1]], [2, 1, 3])
            self.assertEqual(overlay.item_views[0].section.text, "未完成  2")
            self.assertEqual(overlay.item_views[1].section.visibility, 8)
            self.assertEqual(overlay.item_views[2].section.text, "已完成  1")
            overlay.item_views[1].row.onClickListener(None)
            self.assertEqual(overlay.expanded, 1)
            self.assertIn("未匹配到原消息", overlay.item_views[1].detail.text)
            classes["org.telegram.ui.Components.BackupImageView"] = View
            ended.info = traffic.FileInfo("video", message=42, cover_ref=object())
            with patch.object(traffic, "local_cover", side_effect=[False, True]) as cover, patch.object(
                    traffic, "monotonic", return_value=10) as clock:
                monitor.redraw()
                monitor.redraw()
                self.assertEqual(cover.call_count, 1)
                self.assertIn("本地封面暂不可用", overlay.item_views[1].detail.text)
                clock.return_value = 13
                monitor.redraw()
                self.assertEqual(cover.call_count, 2)
                self.assertNotIn("本地封面暂不可用", overlay.item_views[1].detail.text)
            overlay.dialog.dismiss()
            self.assertFalse(overlay.open)
            self.assertIsNone(overlay.dialog)
            self.assertEqual(overlay.ball.visibility, 0)
            del classes["org.telegram.ui.ActionBar.BottomSheet"]
            second.onClickListener(None)
            dialog = overlay.dialog
            self.assertEqual(dialog.gravity, 81)
            config.appLocked = True
            monitor.redraw()
            self.assertEqual(viewer_frame.children, [])
            self.assertEqual(decor.children, [])
            self.assertFalse(dialog.showing)


if __name__ == "__main__":
    unittest.main()
