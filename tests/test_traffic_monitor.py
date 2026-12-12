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
    "java": module("java", jclass=lambda name: None, jlong=int),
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
        self.assertEqual(orig.name, "sample.mp4")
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

    def test_ball_moves_to_fullscreen_panel_shows_details_and_lock_detaches_it(self):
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
            return Obj(width=width, height=height)

        View.LayoutParams = staticmethod(layout)
        context = Obj(getResources=lambda: Obj(getDisplayMetrics=lambda: Obj(density=1.0)))
        decor, viewer_frame = View(context), View(context)
        activity = Obj(getWindow=lambda: Obj(getDecorView=lambda: decor))
        config = Obj(isWaitingForPasscodeEnter=False, appLocked=False)
        viewer = Obj(visible=False, getCurrentMessageObject=lambda: None)
        viewer.isVisible = lambda: viewer.visible
        theme = Obj(getColor=lambda k: k, key_dialogBackground=0, key_dialogTextBlack=1,
                    key_dialogTextGray2=2, key_dialogButton=3, key_dialogBackgroundGray=4)
        classes = {traffic.M + "SharedConfig": config, traffic.VIEWER: Obj(
            hasInstance=lambda: True, getInstance=lambda: viewer),
            "org.telegram.ui.ActionBar.Theme": theme, "android.widget.TextView": View,
            "android.widget.LinearLayout": View, "android.widget.ScrollView": View,
            "android.widget.FrameLayout$LayoutParams": layout,
            "android.graphics.drawable.GradientDrawable": lambda: View(context),
            "android.text.TextUtils$TruncateAt": Obj(END=0)}
        monitor = Obj(active=True, floating=True, observation_error=False,
                      native=Obj(available={"download", "events", "http_image", "http_file"}))
        with patch.object(traffic, "jclass", side_effect=classes.__getitem__):
            overlay = traffic.FloatingMonitor(monitor)
            overlay.zh = True
            overlay.viewer_container = Obj(get=lambda target: viewer_frame)
            row = traffic.Transfer(1, "down", traffic.FileInfo("video", "example.mp4", "alternate", 720),
                                   1, "00:00:01", total=1024, transferred=128)
            snapshot = ((1024, 0), [row], [])
            monitor.redraw = lambda: overlay.update(activity, 2, snapshot)
            monitor.redraw()
            self.assertEqual(decor.children[0].text, "↓ 1   ↑ 0")

            viewer.visible = True
            monitor.redraw()
            self.assertEqual(decor.children, [])
            viewer_frame.children[0].onClickListener(None)
            self.assertEqual(overlay.ball.visibility, 8)
            self.assertIn("转码视频 720p", overlay.item_views[0][1].text)
            self.assertIn("example.mp4", overlay.item_views[0][1].text)
            self.assertIn("实收 128 B", overlay.item_views[0][2].text)

            overlay.item_views[0][0].onClickListener(None)
            self.assertEqual(overlay.expanded, 1)
            overlay.item_views[0][0].onClickListener(None)
            self.assertIsNone(overlay.expanded)
            config.appLocked = True
            monitor.redraw()
            self.assertEqual(viewer_frame.children, [])


if __name__ == "__main__":
    unittest.main()
