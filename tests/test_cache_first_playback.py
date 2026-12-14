"""Regression tests for the independent cache-first playback plugin."""
import importlib.machinery
import importlib.util
import json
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
    contains = list.__contains__


class Hook:
    pass


def module(name, **attrs):
    result = types.ModuleType(name)
    vars(result).update(attrs)
    return result


files = {}
bridge = {
    "base_plugin": module("base_plugin", BasePlugin=type("Base", (), {}), MethodHook=Hook),
    "java": module("java", jclass=lambda name: files[name], jint=int, jlong=int),
    "ui.settings": module("ui.settings", Divider=Obj, Text=Obj, Switch=Obj),
}
root = Path(__file__).resolve().parents[1]
catalog = json.loads((root / "extera-plugins.json").read_text())
path = root / next(row["file"] for row in catalog["plugins"] if row["id"] == "ayu_cache_first_playback")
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
            media=Obj(document=Obj(id=0, dc_id=2), alt_documents=List())),
            getId=lambda: 2, getDialogId=lambda: 1)
        self.notices = []
        self.language = "zh"
        files["android.os.Looper"] = Obj(getMainLooper=lambda: Obj(isCurrentThread=lambda: True))
        files["java.lang.ref.WeakReference"] = lambda player: Obj(get=lambda: player)
        files[p.M + "ApplicationLoader"] = Obj(applicationContext=object())
        files[p.M + "LocaleController"] = Obj(getInstance=lambda: Obj(
            getCurrentLocale=lambda: Obj(getLanguage=lambda: self.language)))
        ui = module("android_utils", run_on_ui_thread=lambda fn, delay=0: fn())
        self.enterContext(patch.dict(sys.modules, {"android_utils": ui}))
        self.viewer = Obj(isVisible=lambda: True, getCurrentMessageObject=lambda: self.msg)
        parent = Obj(isAttachedToWindow=lambda: True)
        field = Obj(setAccessible=lambda value: None, get=lambda viewer: parent)
        files[p.VIEWER] = Obj(getInstance=lambda: self.viewer,
                             getClass=lambda: Obj(getDeclaredField=lambda name: field))
        notice_layout = Obj(setTop=lambda top: None)

        def make_bulletin(text):
            bulletin = Obj(getLayout=lambda: notice_layout, isShowing=lambda: True)
            bulletin.wrapContent = lambda: bulletin
            bulletin.show = lambda top: self.notices.append((text, top))
            return bulletin

        files["org.telegram.ui.Components.BulletinFactory"] = Obj(of=lambda parent, provider:
            Obj(createSuccessBulletin=make_bulletin, createErrorBulletin=make_bulletin))
        self.plugin = p.CacheFirstPlayback()
        self.plugin.active = self.plugin.direct = True
        self.plugin.counts = Counter()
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
                        manifestDocument=Obj(id=height + 10_000, dc_id=2),
                        refreshed=uri("file", file_path) if refresh else None)
        return Quality(width=height * 2, height=height, original=False, uris=List([source]))

    def run_hook(self, choices, native=None, eligible=True):
        param = Param(List(choices), self.msg, native)
        with patch.object(p, "check_message", return_value="" if eligible else "blocked"):
            self.hook.after_hooked_method(param)
        return param

    def ordinary_message(self):
        raw = self.msg.messageOwner
        raw.getClass = lambda: Obj(getName=lambda: p.TL + "TL_message")
        raw.media.getClass = lambda: Obj(getName=lambda: p.TL + "TL_messageMediaDocument")
        raw.id, raw.send_state, raw.noforwards = 1, 0, False
        raw.ttl = raw.ttl_period = raw.media.ttl_seconds = 0
        raw.restriction_reason = raw.media.extended_media = Obj(isEmpty=lambda: True)
        raw.media.document.key = None
        self.msg.isVideo = self.msg.canForwardMessage = lambda: True
        for name in ("isRoundVideo", "isGif", "isSecretMedia", "needDrawBluredPreview",
                     "isEphemeral", "isLivePhoto"):
            setattr(self.msg, name, lambda: False)
        self.msg.getDialogId = lambda: 1
        files[p.M + "UserConfig"] = Obj(selectedAccount=0)
        files[p.M + "DialogObject"] = Obj(isEncryptedDialog=lambda did: False)
        files[p.M + "MessagesController"] = Obj(getInstance=lambda account: Obj(
            isPeerNoForwards=lambda did: False, getUserFull=lambda did: None))

    def channel(self, did=-10000000001, chat=None):
        self.ordinary_message()
        self.msg.getDialogId = lambda: did
        files["java.lang.Long"] = lambda value: Obj(value=value)
        files[p.M+"MessagesController"] = Obj(getInstance=lambda account: Obj(
            isPeerNoForwards=lambda peer: False,
            getChat=lambda peer: chat if peer.value == -did else None))

    def test_same_cached_file_in_saved_channel_and_legacy_group(self):
        choices = List([self.quality(480, local=True), self.quality(1080)])
        self.plugin.status = "ready"
        for saved, message, media in [(True, "", ""), (False, "", ""),
                                      (False, "_layer117", ""), (False, "", "_layer197"),
                                      (False, "_layer117", "_layer187")]:
            with self.subTest(saved=saved, message=message, media=media):
                if saved:
                    self.ordinary_message()
                else:
                    self.channel(chat=Obj(noforwards=False))
                raw = self.msg.messageOwner
                raw.getClass = lambda: Obj(getName=lambda: p.TL + "TL_message" + message)
                raw.media.getClass = lambda: Obj(getName=lambda: p.TL + "TL_messageMediaDocument" + media)
                hit = Param(choices, self.msg)
                self.hook.after_hooked_method(hit)
                self.assertIs(hit.result, choices[0])
                self.assertIn("480p", self.plugin._status()[1].text)
                player = Obj(player=object(), getQualitiesCount=lambda: 2, getQuality=choices.__getitem__)
                self.viewer.getVideoPlayer = lambda: player
                select = Param(True, hit.result)
                select.thisObject = player
                hook = p.SelectionHook(self.plugin)
                hook.before_hooked_method(select)
                hook.after_hooked_method(select)
                self.assertEqual(self.notices.pop(), ("本地播放", True))

    def test_channel_legacy_checks_fail_closed_and_explain(self):
        choices = List([self.quality(480, local=True), self.quality(720)])
        for chat, suffix, reason in [(None, "_layer197", "未取得"),
                                    (Obj(noforwards=True), "_layer197", "限制转发"),
                                    (Obj(noforwards=False, ayuNoforwards=True), "_layer197", "限制转发"),
                                    (Obj(noforwards=False), "_layer197_secret", "格式不支持")]:
            self.channel(chat=chat)
            raw = self.msg.messageOwner
            raw.media.getClass = lambda: Obj(getName=lambda: p.TL + "TL_messageMediaDocument" + suffix)
            hit = Param(choices, self.msg)
            self.hook.after_hooked_method(hit)
            self.assertEqual(hit.writes, 0)
            self.assertIn(reason, self.plugin.last_check)
        self.channel(chat=Obj(noforwards=False))
        del self.msg.isEphemeral, self.msg.isLivePhoto
        files[p.M+"MessageObject"] = Obj(isEphemeral=lambda raw: raw.ttl > 0)
        self.assertFalse(p.eligible(self.msg))
        self.msg.messageOwner.media.live_photo = False
        self.assertTrue(p.eligible(self.msg))
        self.msg.messageOwner.media.live_photo = True
        self.assertFalse(p.eligible(self.msg))

    def test_single_group_tier_with_multi_flag_selects_cache_and_notifies(self):
        self.channel(chat=Obj(noforwards=False))
        self.msg.hasVideoQualities = lambda: True
        q = self.quality(480, local=True)
        call = Param(List([q]), self.msg)
        self.hook.after_hooked_method(call)
        self.assertIs(call.result, q)
        config = Obj(uri=q.uris[0].uri)
        player = Obj(player=Obj(getCurrentMediaItem=lambda: Obj(localConfiguration=config)))
        self.viewer.getVideoPlayer = lambda: player
        prep = Param(call.args[0], q)
        prep.thisObject = player
        p.PrepareHook(self.plugin).after_hooked_method(prep)
        self.assertEqual(self.notices, [("本地播放", True)])
        self.ordinary_message()
        self.hook.after_hooked_method(Param(List(), self.msg))
        self.assertIn("私聊/收藏 · 0 档", self.plugin.recent_checks[0])
        self.assertIn("群组/频道 · 1 档 · 选中缓存 480p", self.plugin.recent_checks[1])

    def test_unconfirmed_native_selection_checks_real_media_item(self):
        self.channel(chat=Obj(noforwards=False))
        self.msg.hasVideoQualities = lambda: True
        low, high = self.quality(480, local=True), self.quality(1080)
        config = Obj(uri=high.uris[0].uri)
        player = Obj(player=Obj(getCurrentMediaItem=lambda: Obj(localConfiguration=config)))
        self.viewer.getVideoPlayer = lambda: player
        prep = Param(List([low, high]), low)
        prep.thisObject = player
        hook = p.PrepareHook(self.plugin)
        hook.after_hooked_method(prep)
        self.assertEqual(self.notices, [])
        config.uri = low.uris[0].uri
        hook.after_hooked_method(prep)
        self.assertEqual(self.notices, [("本地播放", True)])

    def test_channel_stale_uri_uses_exact_cache_file_only(self):
        self.channel(chat=Obj(noforwards=False))
        q = self.quality(480)
        file = Obj(isFile=lambda: True, length=lambda: self.sizes["disk480"])
        files["android.net.Uri"] = Obj(fromFile=lambda f: uri("file", "disk480"))
        files[p.M+"FileLoader"] = Obj(getInstance=lambda a: Obj(
            getPathToAttach=lambda doc, cache: file if cache and doc.id == 480 else None))
        self.sizes["disk480"] = 99
        hit = Param(List([q, self.quality(1080)]), self.msg)
        self.hook.after_hooked_method(hit)
        self.assertIsNone(hit.result)
        self.sizes["disk480"] = 100
        self.hook.after_hooked_method(hit)
        self.assertIs(hit.result, q)
        self.assertEqual(q.getDownloadUri().uri.getPath(), "disk480")

    def test_only_visible_sensitive_label_with_no_protection(self):
        chat = Obj(noforwards=False)
        self.channel(chat=chat)
        reasons = List([Obj(reason="sensitive")])
        reasons.isEmpty = lambda: False
        self.msg.messageOwner.restriction_reason = reasons
        self.msg.isRestrictedMessage = False
        self.msg.isHiddenSensitive = self.msg.hasMediaSpoilers = lambda: False
        self.viewer.getVideoPlayer = Obj
        self.assertTrue(p.eligible(self.msg))
        chat.noforwards = True
        self.assertFalse(p.eligible(self.msg))
        chat.noforwards = False
        self.viewer.isVisible = lambda: False
        self.assertFalse(p.eligible(self.msg))
        self.viewer.isVisible = lambda: True
        reasons[0].reason = "other"
        self.assertIn("其他限制类型", p.skip_reason(self.msg))

    def test_revealed_group_media_still_requires_visible_authorized_viewer(self):
        chat = Obj(noforwards=False)
        self.channel(chat=chat)
        reasons = List([Obj(reason="sensitive")])
        reasons.isEmpty = lambda: False
        self.msg.messageOwner.restriction_reason = reasons
        self.msg.isRestrictedMessage = False
        self.msg.isHiddenSensitive = lambda: False
        self.msg.hasMediaSpoilers = lambda: True
        self.viewer.getVideoPlayer = Obj
        choices = List([self.quality(480, local=True), self.quality(720), self.quality(1080)])

        def attempt():
            call = Param(choices, self.msg)
            self.hook.after_hooked_method(call)
            return call.result

        self.assertIsNone(attempt())
        self.assertIn("遮罩", self.plugin.last_check)
        self.msg.isMediaSpoilersRevealed = True
        self.assertIs(attempt(), choices[0])
        self.msg.isHiddenSensitive = lambda: True
        self.assertIsNone(attempt())
        self.assertIn("隐藏敏感", self.plugin.last_check)
        self.msg.isHiddenSensitive = lambda: False
        self.viewer.isVisible = lambda: False
        self.assertIsNone(attempt())
        self.viewer.isVisible = lambda: True
        chat.noforwards = True
        self.assertIsNone(attempt())
        chat.noforwards = False
        reasons.append(Obj(reason="other"))
        self.assertIsNone(attempt())
        self.assertIn("其他限制类型", self.plugin.last_check)
        reasons.pop()
        with patch.object(p, "on_ui_thread", return_value=False):
            self.assertIsNone(attempt())
            self.assertIn("非界面线程", self.plugin.last_check)

    def test_other_label_uses_only_authorized_native_cached_group(self):
        chat = Obj(noforwards=False, restriction_reason=List())
        self.channel(chat=chat)
        controller = files[p.M+"MessagesController"].getInstance(0)
        controller.getRestrictionReason = lambda reasons: None
        files[p.M+"MessagesController"].getInstance = lambda a: controller
        reasons = List([Obj(reason="other")])
        reasons.isEmpty = lambda: False
        self.msg.messageOwner.restriction_reason = reasons
        self.msg.isRestrictedMessage = False
        self.msg.isHiddenSensitive = self.msg.hasMediaSpoilers = lambda: False
        choices = List([self.quality(480, local=True), self.quality(720), self.quality(1080)])
        low = choices[0]
        src = low.uris[0]
        low.getDownloadDocument = lambda: src.document
        config = Obj(uri=choices[1].uris[0].uri)
        player = Obj(player=Obj(getCurrentMediaItem=lambda: Obj(localConfiguration=config)))
        self.viewer.getVideoPlayer = lambda: player

        def attempt():
            call = Param(choices, self.msg)
            self.hook.after_hooked_method(call)
            return call.result

        with patch.object(p, "candidate", side_effect=AssertionError):
            self.assertIs(attempt(), low)
            self.assertIn("原生菜单选中缓存 480p", self.plugin.last_check)
            self.assertFalse(p.eligible(self.msg))
            self.assertIsNone(self.plugin.pending)
            prep = Param(choices, low)
            prep.thisObject = player
            hook = p.PrepareHook(self.plugin)
            hook.after_hooked_method(prep)
            self.assertFalse(self.notices)
            config.uri = src.uri
            hook.after_hooked_method(prep)
            self.assertEqual(self.notices, [("本地播放", True)])
            self.sizes["480"] = 99
            self.assertIsNone(attempt())
            self.sizes["480"] = 100
            chat.noforwards = True
            self.assertIsNone(attempt())
            self.assertIn("限制转发", self.plugin.last_check)
            chat.noforwards = False
            for denied in (reasons, chat.restriction_reason):
                controller.getRestrictionReason = lambda x: "denied" if x is denied else None
                self.assertIsNone(attempt())
                self.assertIn("客户端限制", self.plugin.last_check)
            del controller.getRestrictionReason
            self.assertIsNone(attempt())
            self.assertIn("无法核实", self.plugin.last_check)

    def list_preview(self, choices, enabled=True, system=True, image_filter="g", other=False):
        self.ordinary_message()
        self.plugin._previews_changed(enabled)
        self.msg.hasVideoQualities = lambda: choices is not None
        self.msg.videoQualities = List(choices or [])
        files[p.M + "ImageLoader"] = Obj(AUTOPLAY_FILTER="g", AUTOPLAY_FILTER_NONLOOP="gl")
        files[p.M + "ImageLocation"] = Obj(getForVideoPath=lambda path: "local:" + path)
        files[p.M + "SharedConfig"] = Obj(isAutoplayVideo=lambda: system)
        files[p.CELL] = Obj
        cell = Obj(getMessageObject=lambda: self.msg)
        receiver = Obj(getParentView=lambda: cell)
        cell.getPhotoImage = lambda: object() if other else receiver
        param = Param("remote", image_filter)
        param.thisObject = receiver
        param.args.extend(["photo", "filter", "thumb", "small", "placeholder", 999, None, self.msg, 0])
        original = param.args[2:]
        p.PreviewHook(self.plugin).before_hooked_method(param)
        self.assertEqual(param.args[2:], original)
        self.assertEqual(param.writes, 0)
        return param.args[:2]

    def static_cover(self, system=True, flags=None):
        self.ordinary_message()
        self.plugin.cached_previews = True
        self.plugin.marked = {}
        msg = self.msg
        msg.type = 3
        msg.isHiddenSensitive = msg.hasVideoCover = msg.hasMediaSpoilers = lambda: False
        msg.isRepostPreview = msg.isMediaSpoilersRevealed = False
        msg.sendPreviewEntry = msg.videoEditedInfo = None
        msg.hasVideoQualities = lambda: True
        msg.videoQualities = List([self.quality(1080), self.quality(480, True)])
        msg.highestQuality = msg.videoQualities[0].uris[0]
        msg.mediaExists = False
        msg_class = type("Message", (Obj,), {"TYPE_VIDEO": 3})
        msg.__class__ = msg_class
        files[p.M + "MessageObject"] = msg_class
        files[p.M + "ImageLoader"] = Obj(AUTOPLAY_FILTER="g", AUTOPLAY_FILTER_NONLOOP="gl")
        files[p.M + "ImageLocation"] = Obj(getForVideoPath=lambda path: "local:" + path)
        files[p.M + "SharedConfig"] = Obj(isAutoplayVideo=lambda: system)
        files[p.CELL] = Obj
        files[p.VIEWER].isPlayingMessage = lambda m: False
        cell = Obj(getMessageObject=lambda: msg, getCurrentPosition=lambda:
                   None if flags is None else Obj(flags=flags))
        receiver = Obj(getParentView=lambda: cell)
        cell.getPhotoImage = lambda: receiver
        param = Param(None, None)
        param.thisObject = receiver
        param.args.extend(["photo", "filter", "thumb", "small", "placeholder", 0, None, msg, 0])
        return param

    def test_static_cover_uses_480p_without_retargeting_1080p_download(self):
        param = self.static_cover(flags=3)
        before = param.args[2:]
        p.PreviewHook(self.plugin).before_hooked_method(param)
        self.assertEqual(param.args[:2], ["local:480", "g"])
        self.assertEqual(param.args[2:], before)
        self.assertFalse(self.msg.mediaExists)
        self.assertEqual(self.msg.highestQuality.docId, 1080)
        self.assertEqual(self.plugin.counts["封面转本地预览"], 1)
        self.assertEqual(param.writes, 0)

    def test_static_cover_checks_stale_stream_without_mutating_uri(self):
        param = self.static_cover()
        src = self.msg.videoQualities[1].uris[0]
        src.uri = uri("tg", "480")
        file = Obj(isFile=lambda: True, length=lambda: 100, getAbsolutePath=lambda: "cached480")
        loader = Obj(getPathToAttach=lambda doc, force: file if force and doc.id == 480 else None)
        files[p.M + "FileLoader"] = Obj(getInstance=lambda a: loader)
        p.PreviewHook(self.plugin).before_hooked_method(param)
        self.assertEqual(param.args[:2], ["local:cached480", "g"])
        self.assertFalse(src.isCached())
        file.length = lambda: 99
        self.assertIsNone(p.cached_variant(self.msg))

    def test_static_cover_respects_system_switch_and_message_guards(self):
        param = self.static_cover()
        hook = p.PreviewHook(self.plugin)
        for owner, field, value in [
                (self.plugin, "cached_previews", False),
                (files[p.M + "SharedConfig"], "isAutoplayVideo", lambda: False),
                (files[p.VIEWER], "isPlayingMessage", lambda m: True),
                (self.msg, "hasMediaSpoilers", lambda: True),
                (self.msg, "hasVideoCover", lambda: True),
                (self.msg, "isHiddenSensitive", lambda: True),
                (self.msg.messageOwner, "noforwards", True),
                (param.thisObject.getParentView(), "getCurrentPosition", lambda: Obj(flags=1)),
                (param.thisObject.getParentView(), "getMessageObject", lambda: None)]:
            with self.subTest(field=field), patch.object(owner, field, value):
                hook.before_hooked_method(param)
                self.assertEqual(param.args[:2], [None, None])
        self.sizes["480"] = 99
        hook.before_hooked_method(param)
        self.assertEqual(param.args[:2], [None, None])

    def test_native_countdown_is_local_to_matching_cell(self):
        param = self.static_cover()
        receiver = param.thisObject
        cell = receiver.getParentView()
        cell.playing = False
        cell.updateButtonState = lambda *args: None
        cell.invalidate = lambda: None
        location = Obj()
        receiver.getMediaLocation = lambda: location
        files[p.M + "ImageLocation"].getForVideoPath = lambda path: location
        files["java.lang.System"] = Obj(identityHashCode=id)
        self.plugin.autoplay_field = Obj(getBoolean=lambda c: c.playing,
                                         setBoolean=lambda c, val: setattr(c, "playing", val))
        hook = p.PreviewHook(self.plugin)
        hook.before_hooked_method(param)
        self.assertTrue(cell.playing)
        self.assertFalse(self.msg.mediaExists)
        self.assertEqual(self.msg.highestQuality.docId, 1080)
        self.plugin._previews_changed(False)
        self.assertFalse(cell.playing)
        p.mark_local_preview(self.plugin, cell, self.msg, location)
        receiver.getMediaLocation = lambda: Obj()
        self.plugin._reset_previews()
        self.assertTrue(cell.playing)  # a different binding belongs to the client

    def test_cache_settings_preserve_existing_defaults(self):
        preview, notice, diagnostics = self.plugin.create_settings()
        self.assertFalse(preview.default)
        self.assertTrue(notice.default)
        preview.on_change(True)
        notice.on_change(False)
        self.assertTrue(self.plugin.cached_previews)
        self.assertFalse(self.plugin.show_notice)
        self.assertTrue(callable(diagnostics.create_sub_fragment))

    def test_list_preview_without_viewer_uses_best_verified_copy(self):
        choices = [self.quality(480, True), self.quality(1080, True, size=99), self.quality(720, True)]
        self.assertEqual(self.list_preview(choices), ["local:720", "g"])
        del self.sizes["720"]
        self.assertEqual(self.list_preview(choices), ["local:480", "g"])
        self.sizes.clear()
        self.assertEqual(self.list_preview(choices), [None, None])
        self.assertIsNone(self.plugin.local)

    def test_list_preview_preserves_disabled_manual_and_unrelated_calls(self):
        choices = [self.quality(480, True)]
        self.assertEqual(self.list_preview(choices, system=False), [None, None])
        self.assertEqual(self.list_preview(choices, enabled=False), ["remote", "g"])
        self.assertEqual(self.list_preview(choices, image_filter="tap"), ["remote", "tap"])
        self.assertEqual(self.list_preview(choices, other=True), ["remote", "g"])
        self.msg.messageOwner.ayuNoforwards = True
        self.assertEqual(self.list_preview(choices), ["remote", "g"])

    def test_list_preview_single_file_and_wrong_account(self):
        raw = self.msg.messageOwner
        raw.media.document.size = 100
        raw.attachPath = "single"
        self.msg.attachPathExists = True
        self.sizes["single"] = 100
        self.assertEqual(self.list_preview(None)[0], "local:single")
        self.sizes["single"] = 50
        files[p.M + "FileLoader"] = Obj(getInstance=lambda a: Obj(getPathToAttach=lambda d,c: None))
        self.assertEqual(self.list_preview(None), [None, None])
        q = self.quality(480, True)
        q.uris[0].currentAccount = 1
        self.assertEqual(self.list_preview([q]), [None, None])

    def test_notice_can_be_disabled_without_affecting_selection(self):
        self.plugin._notice_changed(False)
        self.assertIsNotNone(self.multi_hit().getResult())
        self.assertEqual(self.notices, [])

    def multi_hit(self):
        mid = self.quality(720, local=True)
        mid.uris.append(self.quality(721).uris[0])
        return self.run_hook([mid, self.quality(1080)])

    def select(self, player, choices, quality, start=True):
        player.player = object()
        player.getCurrentQuality = lambda: quality
        player.getQualitiesCount = lambda: len(choices)
        player.getQuality = lambda i: choices[i]
        self.viewer.getVideoPlayer = lambda: player
        param = Param(start, quality)
        param.thisObject = player
        with patch.object(p, "eligible", return_value=True):
            p.SelectionHook(self.plugin).before_hooked_method(param)
        return param

    def manifest(self, player, choices):
        param = Param(None, None, "native-hls")
        param.thisObject, param.args = player, [choices]
        with patch.object(p, "eligible", return_value=True):
            p.ManifestHook(self.plugin).before_hooked_method(param)
        return param

    def finish(self, call):
        p.SelectionHook(self.plugin).after_hooked_method(call)

    def test_spoiler_notice_waits_for_native_playback_without_revealing(self):
        self.channel(chat=Obj(noforwards=False))
        raw = self.msg.messageOwner
        raw.restriction_reason = List([Obj(reason="sensitive")])
        raw.restriction_reason.isEmpty = lambda: False
        self.msg.isRestrictedMessage = self.msg.isMediaSpoilersRevealed = False
        self.msg.hasMediaSpoilers = lambda: True
        self.msg.isHiddenSensitive = self.msg.hasVideoQualities = lambda: False
        raw.attachPath = "local"
        raw.media.document.size = self.sizes["local"] = 100
        local = uri("file", "local")
        config = Obj(uri=local)
        engine = Obj(isPlaying=lambda: False, getCurrentMediaItem=lambda: Obj(localConfiguration=config))
        player = Obj(player=engine, getCurrentUri=lambda: local)
        self.viewer.getVideoPlayer = lambda: player
        queue = []
        ui = module("android_utils", run_on_ui_thread=lambda fn, delay=0: queue.append(fn))
        with patch.dict(sys.modules, {"android_utils": ui}):
            self.plugin.check_local_item(player, local)
            queue.pop(0)()
            self.assertFalse(self.notices)
            engine.isPlaying = lambda: True
            queue.pop(0)()
            self.assertFalse(queue)
        self.assertEqual(self.notices, [("本地播放", True)])
        self.assertFalse(self.msg.isMediaSpoilersRevealed)
        self.assertIn("遮罩", p.check_message(self.msg))
        self.assertIsNone(self.plugin.local)
        self.plugin.single = None
        self.notices.clear()
        config.uri = uri("tg", "stream")
        self.plugin.check_local_item(player, local)
        self.assertFalse(self.notices)
        self.assertIn(p.WAIT_PLAYBACK, self.plugin.recent_checks[0])
        config.uri = local
        self.msg.isHiddenSensitive = lambda: True
        self.plugin.check_local_item(player, local)
        self.msg.isHiddenSensitive = lambda: False
        raw.noforwards = True
        self.plugin.check_local_item(player, local)
        self.assertFalse(self.notices)

    def test_group_direct_then_injected_player_notifies_each_video_once(self):
        self.channel(chat=Obj(noforwards=False))
        self.language = "en"
        self.msg.hasVideoQualities = lambda: False
        raw = self.msg.messageOwner
        raw.media.document.size = 100
        player = Obj(getCurrentUri=lambda: active)
        self.viewer.getVideoPlayer = lambda: player
        hook = p.ViewerSourceHook(self.plugin)
        for n in (1, 2):
            self.msg.getId = lambda: n
            raw.attachPath = str(n)
            self.sizes[str(n)] = 100
            active = uri("file", str(n))
            if n == 1:
                direct = Param(active, "other")
                direct.args.extend([1, 0])
                direct.thisObject = player
                p.SingleSourceHook(self.plugin).after_hooked_method(direct)
            event = Param(None, active)
            event.args.extend([True, False, None, False, 0])
            event.thisObject = self.viewer
            hook.after_hooked_method(event)
            self.assertEqual(event.writes, 0)
            self.assertEqual(self.notices, [("Playing locally", True)] * n)

    def test_viewer_current_item_fallback_and_stale_quality_flag(self):
        self.channel(chat=Obj(noforwards=False))
        self.msg.hasVideoQualities = lambda: True
        raw = self.msg.messageOwner
        raw.media.document.size = self.sizes["cache"] = 100
        local = uri("file", "cache")
        config = Obj(uri=uri("tg", "cache"))
        player = Obj(getCurrentUri=lambda: None, player=Obj(
            getCurrentMediaItem=lambda: Obj(localConfiguration=config)))
        self.viewer.getVideoPlayer = lambda: player
        files[p.M + "FileLoader"] = Obj(getInstance=lambda account: Obj(
            getPathToAttach=lambda doc, cache_only: Obj(getAbsolutePath=lambda: "cache")))
        event = Param(None, local)
        event.args.extend([True, False, None, False, 0])
        event.thisObject = self.viewer
        hook = p.ViewerSourceHook(self.plugin)
        hook.after_hooked_method(event)
        self.assertIn("非本地地址", self.plugin.recent_checks[0])
        config.uri = local
        raw.noforwards = True
        hook.after_hooked_method(event)
        self.assertFalse(self.notices)
        raw.noforwards = False
        hook.after_hooked_method(event)
        self.assertEqual(self.notices, [("本地播放", True)])

    def test_single_file_delayed_viewer_and_native_menu_label(self):
        self.language = "en"
        self.channel(chat=Obj(noforwards=False, restriction_reason=List()))
        controller = files[p.M+"MessagesController"].getInstance(0)
        controller.getRestrictionReason = lambda reasons: None
        files[p.M+"MessagesController"].getInstance = lambda a: controller
        reasons = List([Obj(reason="other")])
        reasons.isEmpty = lambda: False
        self.msg.messageOwner.restriction_reason = reasons
        self.msg.isRestrictedMessage = False
        self.msg.isHiddenSensitive = self.msg.hasMediaSpoilers = self.msg.hasVideoQualities = lambda: False
        raw = self.msg.messageOwner
        raw.attachPath = "single"
        raw.media.document.size = self.sizes["single"] = 100
        local = uri("file", "single")
        player = Obj(getCurrentUri=lambda: local)
        self.viewer.getVideoPlayer = lambda: player
        self.viewer.isVisible = lambda: False
        param = Param(local, "other")
        param.thisObject = player
        queue = []
        ui = module("android_utils", run_on_ui_thread=lambda fn, delay=0: queue.append((fn, delay)))
        with patch.dict(sys.modules, {"android_utils": ui}):
            p.SingleSourceHook(self.plugin).after_hooked_method(param)
            self.assertEqual(queue[0][1], 250)
            queue.pop(0)[0]()
            self.assertFalse(self.notices)
            self.viewer.isVisible = lambda: True
            queue.pop(0)[0]()
            self.assertEqual(self.notices, [("Playing locally", True)])
            self.assertFalse(queue)
            self.assertEqual(param.writes, 0)

    def test_single_file_pending_notice_checks_switch_and_exit(self):
        self.ordinary_message()
        self.msg.hasVideoQualities = lambda: False
        raw = self.msg.messageOwner
        raw.attachPath = "single"
        raw.media.document.size = self.sizes["single"] = 100
        local = uri("file", "single")
        player = Obj(getCurrentUri=lambda: local)
        self.viewer.getVideoPlayer = lambda: player
        queue = []
        ui = module("android_utils", run_on_ui_thread=lambda fn, delay=0: queue.append(fn))
        with patch.dict(sys.modules, {"android_utils": ui}):
            self.plugin.check_local_item(player, local)
            player.getCurrentUri = lambda: uri("tg", "video")
            queue.pop()()
            player.getCurrentUri = lambda: local
            self.plugin.check_local_item(player, local)
            self.plugin._notice_changed(False)
            queue.pop()()
            self.plugin._notice_changed(True)
            self.plugin.check_local_item(player, local)
            self.viewer.getVideoPlayer = Obj
            while queue:
                queue.pop()()
        self.assertFalse(self.notices)

    def test_single_rendition_native_file_shows_top_notice_without_intercepting(self):
        self.ordinary_message()
        self.msg.hasVideoQualities = lambda: False
        raw = self.msg.messageOwner
        raw.media.document.size = self.sizes["video.mp4"] = 100
        raw.attachPath = ""
        files[p.M + "FileLoader"] = Obj(getInstance=lambda account: Obj(
            getPathToAttach=lambda doc, cache_only: Obj(
                getAbsolutePath=lambda: "video.mp4" if cache_only else "missing.mp4")))
        player = Obj()
        self.viewer.getVideoPlayer = lambda: player
        param = Param(uri("file", "video.mp4"), "other")
        param.thisObject = player
        param.args.extend([1, 0])
        original_args = list(param.args)
        player.getCurrentUri = lambda: param.args[0]
        hook = p.SingleSourceHook(self.plugin)

        hook.after_hooked_method(param)
        hook.after_hooked_method(param)

        self.assertEqual(self.notices, [("本地播放", True)])
        self.assertEqual(param.args, original_args)
        self.assertEqual(param.writes, 0)
        self.assertIsNone(self.plugin.local)
        self.assertIsNone(self.plugin.observation)

    def test_single_rendition_notice_requires_active_viewer_and_complete_local_source(self):
        self.ordinary_message()
        self.msg.hasVideoQualities = lambda: False
        raw = self.msg.messageOwner
        raw.media.document.size, raw.attachPath = 100, "video.mp4"
        self.sizes["video.mp4"] = 99
        player = Obj()
        self.viewer.getVideoPlayer = lambda: player
        param = Param(None, None)
        param.thisObject = player
        player.getCurrentUri = lambda: param.args[0]
        hook = p.SingleSourceHook(self.plugin)
        local = uri("file", "video.mp4")
        param.args = [local, "other"]
        hook.after_hooked_method(param)

        self.sizes["video.mp4"] = 100
        for source, offset in ((uri("tg", "video.mp4"), 0), (local, 1)):
            param.args = [source, "other", 1, offset]
            hook.after_hooked_method(param)
        param.args = [local, "other"]
        self.msg.hasVideoQualities = lambda: True
        hook.after_hooked_method(param)
        self.msg.hasVideoQualities = lambda: False
        self.viewer.getVideoPlayer = Obj
        hook.after_hooked_method(param)

        self.assertEqual(self.notices, [])
        self.assertEqual(param.writes, 0)
        self.assertIsNone(self.plugin.single)

    def test_single_rendition_list_uses_native_media_item_for_notice(self):
        self.ordinary_message()
        self.msg.hasVideoQualities = lambda: False
        quality = self.quality(720, local=True)
        config = Obj(uri=uri("tg", "720"))
        player = Obj(player=Obj(getCurrentMediaItem=lambda: Obj(localConfiguration=config)))
        self.viewer.getVideoPlayer = lambda: player
        param = Param(List([quality]), None)
        param.thisObject = player
        hook = p.PrepareHook(self.plugin)

        hook.after_hooked_method(param)
        self.assertEqual(self.notices, [])
        config.uri = quality.getDownloadUri().uri
        hook.after_hooked_method(param)

        self.assertEqual(self.notices, [("本地播放", True)])
        self.assertEqual(param.writes, 0)
        self.assertIsNone(self.plugin.local)

    def test_cached_start_manual_cached_and_explicit_network_selection(self):
        player = Obj()
        hit = self.multi_hit()
        choices, quality = hit.args[0], hit.result
        sources = list(quality.uris)
        call = self.select(player, choices, quality)
        self.assertEqual(self.manifest(Obj(), choices).writes, 0)
        self.assertEqual(self.manifest(player, List([choices[1]])).writes, 0)
        self.assertIsNone(self.manifest(player, choices).result)
        self.assertEqual(self.notices, [])
        self.finish(call)
        self.assertEqual(self.notices, [("本地播放", True)])
        for manual in (choices[1], None):
            self.finish(self.select(player, choices, manual, False))
            self.assertEqual(self.manifest(player, choices).result, "native-hls")
            self.assertIsNone(self.plugin.local)
        call = self.select(player, choices, quality, False)
        self.assertIsNone(self.manifest(player, choices).result)
        self.finish(call)
        self.assertEqual(quality.uris, sources)
        self.assertEqual(len(choices), 2)
        self.assertEqual(self.notices, [("本地播放", True), ("本地播放", True)])

    def test_unconfirmed_manifest_or_shrunken_file_never_shows_notice(self):
        player = Obj()
        hit = self.multi_hit()
        choices, quality = hit.args[0], hit.result
        call = self.select(player, choices, quality)
        self.sizes["720"] -= 1
        self.assertEqual(self.manifest(player, choices).writes, 0)
        self.finish(call)
        self.sizes["720"] += 1
        call = self.select(player, choices, quality)
        self.assertEqual(self.manifest(Obj(), choices).writes, 0)
        self.finish(call)
        self.assertEqual(self.notices, [])
        self.assertIsNone(self.plugin.local)

    def test_single_codec_repeat_open_and_notice_failure(self):
        mid = self.quality(720, local=True)
        choices = [mid, self.quality(1080)]
        self.language = "en"
        self.assertIs(self.run_hook(choices).result, mid)
        for _ in range(2):
            call = self.select(Obj(), choices, mid)
            self.finish(call)
        self.assertEqual(self.notices, [("Playing locally", True)] * 2)
        del files["org.telegram.ui.Components.BulletinFactory"]
        call = self.select(Obj(), choices, mid)
        self.finish(call)
        self.assertEqual(self.plugin.counts["本地直读"], 3)

    def test_delayed_bulletin_is_dropped_after_switching_away_from_local_playback(self):
        choices = [self.quality(720, local=True), self.quality(1080)]
        player = Obj()
        pending = []
        ui = module("android_utils", run_on_ui_thread=lambda fn, delay=0: pending.append((fn, delay)))
        with patch.dict(sys.modules, {"android_utils": ui}):
            self.finish(self.select(player, choices, choices[0]))
            self.assertEqual(len(pending), 1)
            self.assertGreater(pending[0][1], 0)
            self.finish(self.select(player, choices, choices[1], False))
            pending.pop()[0]()
            self.assertEqual(self.notices, [])
            self.finish(self.select(player, choices, choices[0], False))
            pending.pop()[0]()
            self.assertEqual(self.notices, [("本地播放", True)])

    def test_startup_binds_exact_native_list_without_viewer_accessors(self):
        class IdentityMap:
            def put(self, key, value):
                self.key = key

            def containsKey(self, key):
                return key is self.key

        files["java.util.IdentityHashMap"] = IdentityMap
        self.plugin.track_preparation = True
        player = Obj()
        queued = []
        ui = module("android_utils", run_on_ui_thread=lambda fn, delay=0: queued.append(fn))
        with patch.dict(sys.modules, {"android_utils": ui}):
            first = self.multi_hit()
            wrong = Param(List(first.args[0]), first.result)
            wrong.thisObject = player
            p.PrepareHook(self.plugin).before_hooked_method(wrong)
            self.assertIsNone(self.plugin.prepared)

            hit = self.multi_hit()
            prepare = Param(hit.args[0], hit.result)
            prepare.thisObject = player
            p.PrepareHook(self.plugin).before_hooked_method(prepare)
            select = Param(True, hit.result)
            select.thisObject = player
            p.SelectionHook(self.plugin).before_hooked_method(select)
            self.assertEqual(self.manifest(player, List(hit.args[0])).writes, 0)
            self.assertIsNone(self.manifest(player, hit.args[0]).result)
            self.finish(select)
            p.PrepareHook(self.plugin).after_hooked_method(prepare)

        for callback in queued:
            callback()
        self.assertEqual(self.plugin.counts["起播配对成功"], 1)
        self.assertEqual(self.plugin.counts["本地直读"], 1)
        self.assertEqual(self.notices, [("本地播放", True)])
        self.assertIsNone(self.plugin.prepared)

    def test_offline_unavailable_quality_does_not_reach_native_selection(self):
        choices = [self.quality(720, local=True), self.quality(1080)]
        call = self.select(Obj(), choices, choices[0])
        self.finish(call)
        app = files[p.M + "ApplicationLoader"]
        app.isNetworkOnline = lambda: False

        def choose(index):
            param = Param(index, None)
            param.thisObject = self.viewer
            p.OfflineQualityHook(self.plugin).before_hooked_method(param)
            return param.writes

        self.assertEqual(choose(1), 1)
        self.assertEqual(self.notices[-1], ("该画质未缓存", True))
        self.assertEqual(choose(0), 0)
        self.assertEqual(choose(p.AUTO), 0)
        app.isNetworkOnline = lambda: True
        self.assertEqual(choose(1), 0)

    def test_observation_retains_matching_file_progress_across_reopen(self):
        self.plugin.observe_downloads = True
        choices = [self.quality(720, local=True), self.quality(1080)]
        files[p.M + "FileLoader"] = Obj(getAttachFileName=lambda doc: str(doc.id))
        nc, other_account = Obj(), Obj()
        files[p.M + "NotificationCenter"] = Obj(
            fileLoadProgressChanged=1, fileLoaded=2, getInstance=lambda account: nc)
        self.assertIs(self.run_hook(choices, native=choices[1]).result, choices[0])
        call = self.select(Obj(), choices, choices[0])
        self.finish(call)
        self.assertEqual(self.plugin.observation.playback, "转码 720p · 本地播放")

        def notify(event, args, center=nc):
            param = Param(event, args)
            param.thisObject = center
            p.DownloadObservationHook(self.plugin).before_hooked_method(param)

        notify(1, ["neighbor", 25, 100])
        notify(1, ["1080", 25, 100], other_account)
        self.assertEqual(self.plugin.observation.progress, {})
        notify(1, ["1080", 27, 100])
        self.assertEqual(self.plugin.observation.progress, {"1080": 27})
        self.run_hook(choices, native=choices[1])
        self.assertEqual(self.plugin.observation.progress, {"1080": 27})
        notify(2, ["1080", Obj(isFile=lambda: True, length=lambda: 100)])
        self.assertEqual(self.plugin.observation.progress, {"1080": 100})
        self.msg.getId = lambda: 3
        self.run_hook(choices)
        self.assertEqual(self.plugin.observation.progress, {})

    def test_payload_tracks_original_separately_and_ignores_disk_and_repeat_chunks(self):
        self.plugin.observe_downloads = True
        middle, original = self.quality(720, local=True), self.quality(720)
        original.original = True
        original.uris[0].document.id = original.uris[0].docId = 10_720
        files[p.M + "FileLoader"] = Obj(getAttachFileName=lambda doc: str(doc.id))
        self.run_hook([middle, original])
        self.assertEqual(self.plugin.observation.files, {
            "720": ("转码 720p", 100), "10720": ("原生 720p", 100),
        })

        self.plugin.payload_fields = (
            Obj(getInt=lambda request: request.token), Obj(get=lambda request: request.response),
        )
        source = Obj(getFileName=lambda: "10720", currentAccount=0)
        other = Obj(getFileName=lambda: "neighbor", currentAccount=0)
        response = Obj(bytes=Obj(limit=lambda: 64))

        def receive(operation, token, error=None):
            param = Param(Obj(token=token, response=response), error)
            param.thisObject = operation
            p.DownloadPayloadHook(self.plugin).before_hooked_method(param)
            self.assertEqual(param.writes, 0)

        receive(source, 0)
        receive(other, 1)
        receive(source, 2, "failed")
        receive(source, 3)
        receive(source, 3)
        self.assertEqual(self.plugin.observation.received, {"10720": 64})

    def test_opening_warmup_skips_only_other_rendition_with_complete_cache(self):
        middle, high = self.quality(720, local=True), self.quality(1080)
        self.msg.videoQualities = List([middle, high])
        self.msg.hasVideoQualities = lambda: True
        loader = Obj()
        files[p.M + "FileLoader"] = Obj(getInstance=lambda account: loader)

        def warmup(doc, receiver=loader):
            param = Param(doc, self.msg)
            param.thisObject = receiver
            with patch.object(p, "eligible", return_value=True):
                p.StreamWarmupHook(self.plugin).before_hooked_method(param)
            return param.writes

        self.assertEqual(warmup(high.uris[0].document), 1)
        self.assertEqual(warmup(middle.uris[0].document), 0)
        self.assertEqual(warmup(Obj(id=9090, dc_id=2)), 0)
        self.assertEqual(warmup(high.uris[0].document, Obj()), 0)
        self.sizes.clear()
        self.assertEqual(warmup(high.uris[0].document), 0)

    def test_automatic_quality_returns_to_cache_and_skips_when_none(self):
        choices = [self.quality(720, local=True), self.quality(1080)]
        player = Obj(getQualitiesCount=lambda: 2, getQuality=lambda i: choices[i])
        self.viewer.getVideoPlayer = lambda: player
        for index, expected in ((p.AUTO, 0), (1, 1)):
            param = Param(index, None)
            param.thisObject = player
            with patch.object(p, "eligible", return_value=True):
                p.AutoQualityHook(self.plugin).before_hooked_method(param)
            self.assertEqual(param.args[0], expected)
        self.sizes.clear()
        param = Param(p.AUTO, None)
        param.thisObject = player
        with patch.object(p, "eligible", return_value=True):
            p.AutoQualityHook(self.plugin).before_hooked_method(param)
        self.assertEqual(param.args[0], p.AUTO)

    def test_background_requests_only_match_current_message_and_other_variants(self):
        player = Obj()
        choices = [self.quality(720, local=True), self.quality(1080)]
        cached, other = (q.uris[0] for q in choices)
        call = self.select(player, choices, choices[0])
        self.finish(call)
        neighbor = Obj(currentAccount=0, getId=lambda: 3, getDialogId=lambda: 1)
        other_account = Obj(currentAccount=1, getId=lambda: 2, getDialogId=lambda: 1)
        loader = Obj()
        files[p.M + "FileLoader"] = Obj(PRIORITY_NORMAL=1, getInstance=lambda a: loader)

        def request(doc, msg, priority=1, cache_type=0):
            param = Param(doc, msg)
            param.args.extend((priority, cache_type))
            param.thisObject = loader
            p.ManifestDownloadHook(self.plugin).before_hooked_method(param)
            return param.writes

        self.assertEqual(request(other.manifestDocument, self.msg), 1)
        self.assertEqual(request(other.manifestDocument, neighbor), 0)
        self.assertEqual(request(other.manifestDocument, other_account), 0)
        self.assertEqual(request(cached.manifestDocument, self.msg), 0)
        self.assertEqual(request(other.manifestDocument, self.msg, 0, 10), 0)
        self.assertEqual(request(other.document, self.msg), 0)
        files[p.M + "ImageLoader"] = Obj(AUTOPLAY_FILTER="g", AUTOPLAY_FILTER_NONLOOP="gl")
        files[p.M + "ImageLocation"] = Obj(getForVideoPath=lambda path: "local:" + path)

        def preview(doc, msg, image_filter="g"):
            media = Obj(document=doc)
            param = Param(media, image_filter)
            param.args.extend([None] * 7 + [msg, 0])
            p.PreviewHook(self.plugin).before_hooked_method(param)
            return param.args[0]

        self.assertEqual(preview(other.document, self.msg), "local:720")
        self.assertIs(preview(other.document, neighbor).document, other.document)
        self.assertIs(preview(other.document, self.msg, "manual").document, other.document)
        self.assertIs(preview(cached.document, self.msg).document, cached.document)
        self.viewer.isVisible = lambda: False
        self.assertEqual(request(other.manifestDocument, self.msg), 0)
        self.assertIsNone(self.plugin.local)

    def test_load_registers_only_exact_player_overloads_and_unloads(self):
        array, quality = "java.util.ArrayList", p.P + "$Quality"
        def method(name, args, result, flags):
            def java_type(value):
                return Obj(getName=lambda: value)
            return Obj(getName=lambda: name, getModifiers=lambda: flags,
                       getParameterTypes=lambda: list(map(java_type, args)),
                       getReturnType=lambda: java_type(result), setAccessible=lambda flag: None)
        methods = [
            method("getSavedQuality", (array, p.M + "MessageObject"), quality, 9),
            method("preparePlayer", ("android.net.Uri", "java.lang.String", "int", "long"), "void", 1),
            method("setSelectedQuality", ("boolean", quality), "void", 2),
            method("makeManifest", (array,), "android.net.Uri", 1),
            method("preparePlayer", (array, quality), "void", 1),
            method("setSelectedQuality", ("int",), "void", 1),
        ]
        location, string = p.M + "ImageLocation", "java.lang.String"
        download = method("loadFile", (p.TL + "Document", "java.lang.Object", "int", "int"),
                          "void", 1)
        preview = method("setImage", (location, string, location, string, location, string,
                                      "android.graphics.drawable.Drawable", "long", string,
                                      "java.lang.Object", "int"), "void", 1)
        files[p.P] = Obj(getClass=lambda: Obj(getDeclaredMethods=lambda: methods))
        files[p.M + "FileLoader"] = Obj(getClass=lambda: Obj(getDeclaredMethods=lambda: [download]))
        files[p.M + "ImageReceiver"] = Obj(getClass=lambda: Obj(getDeclaredMethods=lambda: [preview]))
        viewer_prepare = method("preparePlayer", (array, "android.net.Uri", "boolean", "boolean",
                                p.M + "MediaController$SavedFilterState", "boolean", "long"), "void", 2)
        for private_available in (True, False):
            viewer_class = files[p.VIEWER].getClass()
            viewer_class.getDeclaredMethods = lambda: [viewer_prepare] if private_available else []
            files[p.VIEWER].getClass = lambda: viewer_class
            plugin = p.CacheFirstPlayback()
            plugin.get_setting = lambda key, default: default
            installed, removed, hooks = [], [], {}
            def install(member, hook):
                if member is methods[2] and not private_available:
                    return None
                hooks[type(hook).__name__] = hook
                installed.append(member)
                return member
            plugin.hook_method, plugin.unhook_method = install, removed.append
            plugin.on_plugin_load()
            self.assertTrue(plugin.active)
            self.assertEqual(plugin.direct, private_available)
            self.assertEqual(plugin.track_preparation, private_available)
            self.assertEqual(installed, methods[:1] + ([viewer_prepare] if private_available else []) + methods[1:2] + [preview] + (methods[2:] + [download] if private_available else []))
            # Follow PhotoViewer's getSavedQuality -> preparePlayer -> initial selection chain.
            choices = List([self.quality(720, local=True), self.quality(1080)])
            choices[0].uris.append(self.quality(721).uris[0])
            player = Obj(player=object(), getCurrentQuality=lambda: choices[0], getQualitiesCount=lambda: 2,
                         getQuality=lambda i: choices[i])
            self.viewer.getVideoPlayer = lambda: player
            hit = Param(choices, self.msg)
            self.ordinary_message()
            hooks["StartupHook"].after_hooked_method(hit)
            self.assertIs(hit.result, choices[0])
            if private_available:
                select = Param(True, hit.result)
                select.thisObject = player
                hooks["SelectionHook"].before_hooked_method(select)
                manifest = Param(choices, None, "native-hls")
                manifest.thisObject = player
                hooks["ManifestHook"].before_hooked_method(manifest)
                self.assertIsNone(manifest.result)
                hooks["SelectionHook"].after_hooked_method(select)
                self.assertEqual(self.notices.pop(), ("本地播放", True))
            self.assertEqual(self.notices, [])
            plugin.on_plugin_unload()
            self.assertEqual(removed, installed[::-1])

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
        self.assertEqual(self.notices, [])

    def test_refresh_complete_is_used_only_for_winner(self):
        low = self.quality(480, refresh=True)
        high = self.quality(720, refresh=True)
        original = low.uris[0].uri
        result = self.run_hook([low, high])
        self.assertIs(result.result, high)
        self.assertTrue(high.uris[0].isCached())
        self.assertIs(low.uris[0].uri, original)
        self.assertIsNone(high.uris[0].m3u8uri)

    def test_no_cached_source_leaves_native_hls_available_without_notice(self):
        choices = [self.quality(720), self.quality(1080)]
        hit = self.run_hook(choices, choices[1])
        self.assertEqual(hit.writes, 0)
        player = Obj()
        self.select(player, choices, choices[1])
        self.assertEqual(self.manifest(player, hit.args[0]).writes, 0)
        self.assertEqual(self.notices, [])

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
