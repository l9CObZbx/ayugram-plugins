"""Exercise the standalone cache-quality plugin with a mocked Android bridge."""
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

def const(value):
    return lambda *args: value

class Obj(types.SimpleNamespace):
    def equals(self, other):
        return self is other

class Items(list):
    size = list.__len__
    get = list.__getitem__
    def isEmpty(self):
        return not self

class MethodHook:
    def before_hooked_method(self, param):
        pass

    def after_hooked_method(self, param):
        pass


class OpaqueParam:
    def __getattribute__(self, key):
        raise AssertionError("probe read a callback parameter")

    def __setattr__(self, key, value):
        raise AssertionError("probe wrote a callback parameter")


def sdk_phase(callback, phase):
    # The pinned SDK skips inherited no-ops, caches the bound phase and
    # passes one Java MethodHookParam to it.
    name = phase + "_hooked_method"
    bound = getattr(callback, name)
    if bound.__func__ is not getattr(MethodHook, name):
        return bound(OpaqueParam())


class SDK:
    enabled = True
    handle = None
    def hook_method(self, method, callback):
        self.hooks.append((method, callback))
        return callback
    def unhook_method(self, handle):
        self.removed.append(handle)
    def get_setting(self, key, default):
        return self.enabled if key == "enabled" else default

classes = {}
bridge = {}
for name, attrs in [
    ("base_plugin", dict(BasePlugin=SDK, MethodHook=MethodHook)),
    ("java", dict(jclass=classes.__getitem__, jlong=int)),
    ("ui.settings", dict(Switch=Obj, Divider=Obj, Text=Obj)),
]:
    module = types.ModuleType(name)
    vars(module).update(attrs)
    bridge[name] = module
path = Path(__file__).resolve().parents[1] / "plugins/ayu_cached_fullscreen_quality.plugin"
loader = importlib.machinery.SourceFileLoader("tested_plugin", str(path))
spec = importlib.util.spec_from_loader(loader.name, loader)
p = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, bridge):
    loader.exec_module(p)

def typed(name, **attrs):
    return Obj(getClass=const(Obj(getName=const(name))), **attrs)

def method(name, args, result, flags):
    return Obj(getName=const(name), getModifiers=const(flags),
               getParameterTypes=const([Obj(getName=const(a)) for a in args]),
               getReturnType=const(Obj(getName=const(result))))

def java_file(path):
    path = Path(path)
    return Obj(getAbsolutePath=const(str(path)), getCanonicalPath=lambda: str(path.resolve()),
               isDirectory=path.is_dir, isFile=path.is_file, length=lambda: path.stat().st_size)

class Entry(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cache = self.root / "data/cache"
        self.cache.mkdir(parents=True)
        self.methods = [method("getSavedQuality", (p.AL, "long", "int"), p.Q, 9),
                        method("getSavedQuality", (p.AL, p.MSG), p.Q, 9),
                        method("preparePlayer", (p.AL, p.Q), "void", 1)]
        def reflective(methods):
            return Obj(getClass=const(Obj(getDeclaredMethods=const(methods))))
        self.views = [method("r8$short", p.SHORT, "void", 2),
                      method("r8$long", p.LONG, "void", 2),
                      method("getCurrentMessageObject", (), p.MSG, 1),
                      method("getVideoPlayer", (), p.P, 1)]
        self.player = Obj(player=None)
        self.viewer = Obj(getVideoPlayer=lambda: self.player, getCurrentMessageObject=lambda: self.msg)
        self.tid = 3
        class IdentityMap:
            def __init__(self):
                self.keys = []
            def put(self, key, value):
                self.keys.append(key)
            def containsKey(self, key):
                return any(item is key for item in self.keys)
        self.peer = Obj(id=5, noforwards=False, min=False, migrated_to=None, restriction_reason=Items())
        self.full = Obj(id=5, noforwards_peer_enabled=False, noforwards_my_enabled=False)
        self.ctl = Obj(isPeerNoForwards=const(False), getChat=const(self.peer), getUserFull=const(self.full))
        self.folders = {0: java_file(self.cache), 1: None}
        classes.update({
            p.P: reflective(self.methods), p.Q: reflective([method("getDownloadUri", (), p.U, 1)]),
            p.V: reflective(self.views), "java.util.IdentityHashMap": IdentityMap,
            "java.lang.Thread": Obj(currentThread=const(Obj(getId=lambda: self.tid))),
            "java.util.Locale": Obj(getDefault=const(Obj(getLanguage=const("en")))),
            p.M+"MessagesController": Obj(getInstance=const(self.ctl)),
            p.M+"DialogObject": Obj(isEncryptedDialog=const(False)),
            p.MSG: Obj(TYPE_VIDEO=3, isVideoDocument=const(True)),
            p.M+"UserConfig": Obj(selectedAccount=0, getInstance={0: Obj(getClientUserId=const(17))}.__getitem__),
            p.M+"ApplicationLoader": Obj(applicationContext=Obj(
                getApplicationInfo=const(Obj(dataDir=str(self.root/"data"))), getPackageName=const("demo"))),
            "android.os.Environment": Obj(getExternalStorageDirectory=const(java_file(self.root/"sd"))),
            p.M+"FileLoader": Obj(MEDIA_DIR_VIDEO=1, MEDIA_DIR_CACHE=0,
                checkDirectory=self.folders.get, getAttachFileName=lambda d: f"{d.dc_id}_{d.id}.mp4")})
        classes["java.io.File"] = java_file
        self.loader = classes[p.M+"FileLoader"]
        self.loader.getInstance = lambda account: self.loader if account == 0 else None
        self.mapped = {}
        def resolve(doc, ext, force_cache, queue):
            self.assertIsNone(ext)
            self.assertIs(queue, True)
            if not force_cache and doc.id in self.mapped:
                return java_file(self.mapped[doc.id])
            folder = (None if force_cache else self.folders[1]) or self.folders[0]
            return java_file(Path(folder.getAbsolutePath()) / self.loader.getAttachFileName(doc))
        self.loader.getPathToAttach = resolve
        self.hi = self.quality(12, 1920, 1080, True)
        self.lo = self.quality(13, 1280, 720, False)
        self.media = typed(p.TL+"TL_messageMediaDocument", document=self.hi.uris[0].document,
                           alt_documents=Items([self.lo.uris[0].document]), ttl_seconds=0, extended_media=Items())
        self.raw = typed(p.TL+"TL_message", media=self.media, id=9, send_state=0, action=None,
                         out=True, from_id=None, guestchat_via_from=None, fwd_from=None, ttl=0, ttl_period=0, destroyTime=0, destroyTimeMillis=0,
                         video_processing_pending=False, noforwards=False, restriction_reason=Items(),
                         peer_id=Obj(user_id=0, chat_id=5, channel_id=0))
        self.msg = Obj(type=3, currentAccount=0, messageOwner=self.raw, deleted=False, scheduled=False,
                       isRepostPreview=False, isRestrictedMessage=False, canForwardMessage=const(True),
                       getDialogId=const(-5))
        for name in ("isEphemeral","isLivePhoto","isSecretMedia","shouldEncryptPhotoOrVideo",
                     "needDrawBluredPreview","isSponsored","isRoundVideo","isGif","hasRevealedExtendedMedia"):
            setattr(self.msg, name, const(False))
        self.native = self.hi
        self.choices = Items([self.hi, self.lo])
        self.throw = False
        self.plugin = p.CachedFullscreenQuality()
        self.plugin.hooks, self.plugin.removed = [], []
        self.plugin.on_plugin_load()
        self.cb = self.plugin.callback

    def quality(self, n, w, h, original):
        doc = Obj(id=n, dc_id=2, size=8, key=None, localPath=None, mime_type="video/mp4")
        file = self.cache/f"2_{n}.mp4"
        uri = Obj(getScheme=const("file"), getPath=const(str(file)), getAuthority=const(""),
                  getQuery=const(None), getFragment=const(None))
        u = Obj(document=doc, docId=n, size=8, width=w, height=h, original=original, uri=uri,
                fileVideoOffset=0, currentAccount=0, m3u8uri=None)
        return Obj(uris=Items([u]), getDownloadUri=const(u), width=w, height=h, original=original)

    def save(self, q, size=8):
        path = Path(q.uris[0].uri.getPath())
        path.write_bytes(b"x"*size)
        return path

    def fire(self, expected=None, errors=0):
        # Replay installed hooks in Java order, including both nested viewer
        # overloads. Capture what the native prepare body actually receives.
        short, long, prepare = [hook for method, hook in self.plugin.hooks[:3]]
        ui = Obj(thisObject=self.viewer, args=[self.choices, None, True, False, False])
        inner = Obj(thisObject=self.viewer, args=[self.choices, None, True, False, None, False, 0])
        call = Obj(thisObject=self.player, args=[self.choices, self.native], hasThrowable=lambda:self.throw)
        short.before_hooked_method(ui)
        try:
            long.before_hooked_method(inner)
            try:
                prepare.before_hooked_method(call)
                self.assertIs(call.args[0], self.choices)
                self.assertIs(call.args[1], self.native if expected is None else expected)
            finally:
                long.after_hooked_method(inner)
        finally:
            short.after_hooked_method(ui)
        self.assertFalse(self.plugin.frames)
        self.assertEqual(self.plugin.errors, errors)

    def test_original_remote(self):
        self.save(self.lo)
        self.hi.uris[0].uri.getScheme = const("tg")
        self.fire(self.lo)
    def test_two_complete(self):
        self.save(self.hi); self.save(self.lo); self.native=self.lo
        self.fire(self.hi)
    def test_native_already_highest(self):
        self.save(self.hi); self.save(self.lo); self.fire()
    def test_partial_original(self):
        self.save(self.hi, 7); self.save(self.lo); self.fire(self.lo)
    def test_no_complete(self):
        self.save(self.lo, 7); self.fire()
    def test_auto(self):
        self.native=None; self.save(self.lo); self.fire(self.lo)
    def test_native_tie(self):
        self.hi.width=self.hi.uris[0].width=self.lo.width
        self.hi.height=self.hi.uris[0].height=self.lo.height
        self.native=self.lo; self.save(self.lo); self.save(self.hi); self.fire()
    def test_public_native_directory(self):
        f=self.root/"public"; f.mkdir(); self.folders[1]=java_file(f)
        self.lo.uris[0].uri.getPath=const(str(f/"2_13.mp4")); self.save(self.lo); self.fire()
    def test_private_wrong_directory(self):
        f=self.cache/"parts"; f.mkdir()
        self.lo.uris[0].uri.getPath=const(str(f/"2_13.mp4")); self.save(self.lo); self.fire()
    def test_symlink(self):
        dest=self.root/"other"; dest.write_bytes(b"x"*8)
        os.symlink(dest, self.lo.uris[0].uri.getPath()); self.fire()
    def test_symlink_directory(self):
        f=self.root/"public"; f.mkdir(); link=self.cache/"link"; link.symlink_to(f)
        self.folders[1]=java_file(link); self.lo.uris[0].uri.getPath=const(str(link/"2_13.mp4"))
        self.save(self.lo); self.fire()
    def test_app_external(self):
        f=self.root/"sd/Android/data/demo/files/Video"; f.mkdir(parents=True)
        self.folders[1]=java_file(f); self.lo.uris[0].uri.getPath=const(str(f/"2_13.mp4"))
        self.save(self.lo); self.fire(self.lo)
    def test_native_extensionless_key(self):
        u = self.lo.getDownloadUri()
        u.document.mime_type = "video/webm"
        classes[p.M+"FileLoader"].getAttachFileName = lambda d: f"{d.dc_id}_{d.id}"
        u.uri.getPath = const(str(self.cache / "2_13"))
        self.save(self.lo)
        self.fire(self.lo)

    def test_temp_uri(self):
        u=self.lo.uris[0]
        u.uri.getPath=const(str(self.cache/"2_13.mp4.temp"))
        self.save(self.lo); self.fire()
    def test_stale_media_exists(self):
        self.msg.mediaExists=True
        self.fire()
    def test_non_regular(self):
        os.mkfifo(self.lo.uris[0].uri.getPath())
        self.fire()
    def test_local_path_override(self):
        self.lo.uris[0].document.localPath=str(self.save(self.lo)); self.fire()
    def test_unknown_quality_api(self):
        self.plugin.on_plugin_unload()
        del classes[p.Q]
        self.plugin.on_plugin_load()
        self.assertIsNone(self.plugin.callback)
    def test_protected_before_storage(self):
        self.raw.noforwards=True; del classes[p.M+"FileLoader"]; self.fire()
    def test_user_missing_full(self):
        self.msg.getDialogId=const(5); self.raw.peer_id=Obj(user_id=5,chat_id=0,channel_id=0)
        self.ctl.getUserFull=const(None); self.save(self.lo); self.fire()
    def test_user_protection(self):
        self.msg.getDialogId=const(5); self.raw.peer_id=Obj(user_id=5,chat_id=0,channel_id=0)
        self.full.noforwards_peer_enabled=True; self.save(self.lo); self.fire()
    def user_peer(self, uid):
        return Obj(user_id=uid, chat_id=0, channel_id=0)

    def test_forwarded_copy_selects_cached_medium(self):
        self.d6_setup()
        self.raw.fwd_from = Obj()
        self.short.before_hooked_method(self.ui)
        self.lookup(native=self.hi)
        self.assertIs(self.prepared(native=self.hi), self.lo)
        self.short.after_hooked_method(self.ui)
        self.assertEqual((self.plugin.calls, self.plugin.complete, self.plugin.changed), (1, 1, 1))

    def test_saved_messages_missing_full(self):
        self.msg.getDialogId = const(17)
        self.raw.peer_id = self.raw.from_id = self.user_peer(17)
        self.ctl.getUserFull = const(None)
        self.save(self.lo)
        self.fire(self.lo)
        self.raw.from_id = self.user_peer(5)
        self.fire()
        self.assertEqual(self.plugin.skips["peer-id"], 1)

    def test_incoming_dm_checks_sender_dialog(self):
        self.msg.getDialogId = const(5)
        self.raw.peer_id = self.user_peer(17)
        self.raw.from_id = self.user_peer(5)
        self.raw.out = False
        self.save(self.lo)
        self.fire(self.lo)
        self.full.noforwards_my_enabled = True
        self.fire()
        self.assertEqual(self.plugin.skips["peer-protected"], 1)
        self.raw.peer_id = self.user_peer(9)
        self.fire()
        self.assertEqual(self.plugin.skips["peer-id"], 1)

    def test_saved_forwarded_copy_requires_all_protection_checks(self):
        self.raw.fwd_from = Obj()
        self.msg.getDialogId = const(17)
        self.raw.peer_id = self.user_peer(17)
        self.save(self.lo)
        self.full.id = 17
        self.full.noforwards_my_enabled = True
        self.fire()
        self.assertEqual(self.plugin.skips["peer-protected"], 1)
        self.ctl.getUserFull = const(None)
        self.raw.ayuNoforwards = True
        self.fire()
        self.assertEqual(self.plugin.skips["msg-protected"], 1)
        self.raw.ayuNoforwards = False
        self.msg.canForwardMessage = const(False)
        self.fire()
        self.assertEqual(self.plugin.skips["native-denied"], 1)
        self.assertEqual(self.plugin.calls, 0)

    def test_missing_full_live_reason(self):
        self.d6_setup()
        self.raw.peer_id = self.user_peer(5)
        self.msg.getDialogId = const(5)
        self.ctl.getUserFull = const(None)
        self.short.before_hooked_method(self.ui)
        self.lookup(native=self.hi)
        self.assertIs(self.prepared(native=self.hi), self.hi)
        self.short.after_hooked_method(self.ui)
        for zh, reason in ((True, "缺少用户详情 1"), (False, "user-missing 1")):
            self.assertIn(reason, [r.text for r in self.plugin._selection_rows(zh)])
        self.assertEqual((self.plugin.captures, self.plugin.calls, self.plugin.errors), (1, 0, 0))

    def test_foreign_document_same_ids(self):
        self.media.alt_documents[0]=Obj(**vars(self.lo.uris[0].document)); self.save(self.lo); self.fire()
    def test_other_codec(self):
        other = self.quality(14, 1280, 720, False).uris[0]
        self.lo.uris.insert(0, other)
        self.media.alt_documents.append(other.document)
        Path(self.lo.getDownloadUri().uri.getPath()).write_bytes(b"x"*8)
        self.fire(self.lo)
    def test_different_download_uri(self):
        self.lo.getDownloadUri=const(self.hi.uris[0]); self.save(self.lo); self.fire()
    def test_manual_caller(self):
        self.save(self.lo)
        self.fire(self.lo)
        manual = Obj(args=[self.choices, self.hi], thisObject=self.player, hasThrowable=const(False))
        self.cb.before_hooked_method(manual)  # Retry outside the viewer, even on the same player.
        self.assertIs(manual.args[1], self.hi)
        self.assertEqual(self.plugin.skips["scope"], 1)
        self.assertFalse(any(m.getName() == "setSelectedQuality" for m, _ in self.plugin.hooks))
    def test_disabled(self):
        self.plugin.enabled=False; self.save(self.lo); self.fire()
        self.assertEqual((self.plugin.entries,self.plugin.calls,self.plugin.skips["off"]), (1,0,1))
    def test_throwable(self):
        self.throw=True; self.save(self.lo); self.fire()
        self.assertEqual((self.plugin.entries,self.plugin.calls,self.plugin.skips["throw"]), (1,0,1))
    def test_unload_reload(self):
        handles = [cb for m,cb in self.plugin.hooks]
        self.plugin.on_plugin_unload()
        self.assertEqual(self.plugin.removed, handles[::-1])
        self.plugin.on_plugin_load(); self.save(self.lo); self.fire()
        del self.plugin.hooks[:3]
        self.fire(self.lo)
    def test_probe_counts_sdk_phases_without_accessing_playback(self):
        for _, spec in p.LIVE_METHODS:
            owner, name, args, result, static, *visibility = spec
            if name in ("getSavedQuality",) or args == (p.AL, p.Q):
                continue
            methods = self.views if owner == p.V else self.methods
            methods.append(method(name, args, result, (visibility or [1])[0]))
        toggle = next(r for r in self.plugin.create_settings()
                      if getattr(r, "key", None) == "playback_probe")
        select_handles = list(self.plugin.handles)
        toggle.on_change(True)
        self.assertEqual(self.plugin.removed, select_handles[::-1])
        self.assertIsNone(self.plugin.callback)
        self.assertIsNone(self.plugin.capture)
        probe = self.plugin.probe
        labels = ["V5", "V7", "Menu", "Set", "D5", "D6", "U2", "U4", "Make", "Src"]
        self.assertEqual(list(probe.registered), labels)
        # Act on the same main settings row before and after playback.
        report = next(r for r in self.plugin.create_settings()
                      if getattr(r, "text", "") == "Show current counts")
        first = report.create_sub_fragment()
        self.assertIn("Menu 0/0   ·   Set 0/0", [r.text for r in first])
        for label in ("D6", "D5", "Make", "Menu", "Set", "Src"):
            hook = probe.registered[label]
            self.assertIsNone(sdk_phase(hook, "before"))
            self.assertIsNone(sdk_phase(hook, "after"))
        sdk_phase(probe.registered["U4"], "after")
        rows = [r.text for r in report.create_sub_fragment()]
        self.assertIn("Menu 1/1   ·   Set 1/1", rows)
        self.assertIn("Menu 0/0   ·   Set 0/0", [r.text for r in first])
        self.assertIs(self.plugin.probe, probe)
        self.assertIn("U2 0/0   ·   U4 0/1", rows)
        self.assertIn("D5 1/1   ·   D6 1/1", rows)
        self.assertIn("Before first control · D5 D6 Make", rows)
        self.assertIn("D6 raw calls · correlated capture off", rows)
        self.assertEqual((self.plugin.captures, self.plugin.changed, self.plugin.frames), (0, 0, {}))
        handles = list(self.plugin.handles)
        toggle.on_change(False)
        self.assertEqual(self.plugin.removed[-len(handles):], handles[::-1])
        self.assertIsNotNone(self.plugin.callback)
        self.assertEqual([row.text for row in report.create_sub_fragment()], ["Probe is off"])
        for phase in ("before", "after"):
            sdk_phase(probe.registered["Set"], phase)
        self.assertEqual(probe.cell("Set"), "Set 1/1")

    def test_saved_probe_setting_partial_registration_and_unload(self):
        self.plugin.on_plugin_unload()
        self.plugin.get_setting = lambda key, default: True if key == "playback_probe" else default
        self.views.pop(0)
        self.views.pop(1)  # D3 unavailable
        self.methods.append(method("setSelectedQuality", ("int",), "void", 9))  # static decoy
        self.plugin.hook_method = lambda m, cb: None if m is self.methods[2] else cb
        self.plugin.on_plugin_load()
        probe = self.plugin.probe
        self.assertEqual([probe.cell(k) for k in ("V5", "V7", "Set", "D5", "D6")],
                         ["V5 —", "V7 0/0", "Set —", "D5 !", "D6 0/0"])
        self.assertIsNone(self.plugin.callback)
        self.assertIsNone(probe.prior)
        handles = list(self.plugin.handles)
        self.plugin.on_plugin_load()
        self.assertEqual(self.plugin.handles, handles)
        self.plugin.on_plugin_unload()
        self.assertEqual(self.plugin.removed[-len(handles):], handles[::-1])
        sdk_phase(probe.registered["D6"], "before")
        self.assertEqual(probe.cell("D6"), "D6 0/0")

    def test_exact_hook(self):
        self.plugin.on_plugin_load()
        self.assertEqual([m for m, cb in self.plugin.hooks], self.views[:2] + self.methods[2:])
    def test_missing_overload(self):
        self.plugin.on_plugin_unload(); self.methods.pop(2); self.plugin.on_plugin_load()
        self.assertIsNone(self.plugin.callback)
        self.assertIn("No usable hook", self.plugin.create_settings()[0].subtext)
    def test_settings_probe_keeps_working_after_startup_mismatch(self):
        self.plugin.on_plugin_unload()
        self.views[2:] = [method("msgObfuscated", (), p.MSG, 2),
                          method("getVideoPlayer", (), p.P, 1)]
        self.plugin.on_plugin_load()
        rows = [row.text for row in self.plugin.create_settings()]
        self.assertIn("D0 · OK", rows)
        self.assertIn("D3 · getCurrentMessageObject LookupError", rows)
        self.assertIn("D5 · preparePlayer OK", rows)
        self.assertIn("D6 · getSavedQuality OK", rows)
        self.assertTrue(any("msgObfuscated" in row for row in rows))

    def d6_setup(self):
        self.plugin.on_plugin_unload()
        self.plugin.hooks.clear()
        self.views.pop(2)
        self.viewer_player = None
        self.viewer.getVideoPlayer = lambda: self.viewer_player
        del self.viewer.getCurrentMessageObject
        self.plugin.on_plugin_load()
        self.assertEqual([m for m, _ in self.plugin.hooks],
                         self.views[:2] + [self.methods[2], self.methods[1]])
        self.short, self.long, self.prepare, self.saved = [h for _, h in self.plugin.hooks]
        self.ui = Obj(thisObject=self.viewer, args=[self.choices, None, True, False, False])
        self.inner = Obj(thisObject=self.viewer, args=[self.choices, None, True, False, None, False, 0])
        low = self.quality(14, 640, 360, False)
        self.choices.append(low)
        self.media.alt_documents.append(low.uris[0].document)
        self.save(self.lo)

    def lookup(self, choices=None, fail=False, native=None):
        self.viewer_player = self.player
        call = Obj(args=[self.choices if choices is None else choices, self.msg],
                   hasThrowable=const(fail), getResult=const(native))
        self.saved.before_hooked_method(call)
        self.saved.after_hooked_method(call)

    def prepared(self, choices=None, player=None, native=None):
        call = Obj(thisObject=self.player if player is None else player,
                   args=[self.choices if choices is None else choices, native], hasThrowable=const(False))
        self.prepare.before_hooked_method(call)
        return call.args[1]

    def test_d6_three_levels_and_nested_one_shot(self):
        self.d6_setup()
        self.short.before_hooked_method(self.ui)
        self.long.before_hooked_method(self.inner)
        self.lookup(native=self.hi)
        self.assertIs(self.prepared(native=self.hi), self.lo)
        self.assertIsNone(self.prepared())
        self.long.after_hooked_method(self.inner)
        self.assertIsNone(self.prepared())  # inner capture cannot escape to short
        self.short.after_hooked_method(self.ui)
        self.assertFalse(self.plugin.frames)
        rows = [r.text for r in self.plugin.create_settings()]
        self.assertIn("Path D6 · D6 captures 1", rows)
        self.assertEqual((self.plugin.complete, self.plugin.changed), (1, 1))

    def test_d6_fresh_selector_and_manual_source(self):
        self.d6_setup()
        # Medium has a manifest and two codecs. Native getDownloadUri returns
        # the first cached one. Only that file has all eight bytes.
        other = self.quality(15, 1280, 720, False).uris[0]
        self.lo.uris.insert(0, other)
        other.m3u8uri = Obj()
        self.media.alt_documents.append(other.document)
        self.short.before_hooked_method(self.ui)
        self.long.before_hooked_method(self.inner)
        self.lookup()
        selected = self.prepared()
        self.assertIs(selected, self.lo)
        self.assertEqual(Path(selected.getDownloadUri().uri.getPath()).stat().st_size, 8)
        self.assertIs(self.prepared(native=self.hi), self.hi)
        self.long.after_hooked_method(self.inner)
        self.short.after_hooked_method(self.ui)
        self.assertFalse(any(m.getName() in ("chooseQuality", "setSelectedQuality")
                             for m, _ in self.plugin.hooks))

    def test_d6_java_lists_only_expose_indexed_access(self):
        class JavaList:
            def __init__(self, items):
                self.size = items.size
                self.get = items.get
                self.isEmpty = items.isEmpty

        self.d6_setup()
        self.lo.uris.append(self.lo.getDownloadUri())  # Also exercise the manifest scan.
        for quality in self.choices:
            quality.uris = JavaList(quality.uris)
        self.choices = self.ui.args[0] = JavaList(self.choices)
        self.media.alt_documents = JavaList(self.media.alt_documents)
        self.short.before_hooked_method(self.ui)
        self.lookup()
        self.assertIs(self.prepared(), self.lo)
        self.short.after_hooked_method(self.ui)
        self.assertEqual((self.plugin.complete, self.plugin.changed, self.plugin.errors), (1, 1, 0))

    def test_android_nofollow_stat_when_python_lstat_unavailable(self):
        path = self.save(self.lo)
        info = os.lstat(path)
        # Only the Android bridge is used for canonicalization on-device.
        classes["java.io.File"] = lambda path: Obj(getCanonicalPath=const(str(path)))
        classes["android.system.Os"] = Obj(lstat=lambda target: info if target == str(path) else None)
        with patch.object(os, "lstat", side_effect=NotImplementedError):
            self.fire(self.lo)

    def test_d6_incompatible_first_quality_does_not_hide_middle(self):
        self.d6_setup()
        del self.hi.uris  # The old eager whole-list codec pass raised here.
        self.short.before_hooked_method(self.ui)
        self.lookup()
        self.assertIs(self.prepared(), self.lo)
        self.short.after_hooked_method(self.ui)
        self.assertEqual((self.plugin.complete, self.plugin.changed, self.plugin.errors), (1, 1, 1))
        self.assertIn("source · AttributeError", [r.text for r in self.plugin._selection_rows(True)])

    def test_native_account_getter_for_mapped_file(self):
        path = self.cache / "middle.webm"
        self.lo.uris[0].uri.getPath = const(str(path))
        self.save(self.lo)
        self.loader.getPathToAttachForAccount = lambda doc: java_file(
            path if doc is self.lo.getDownloadUri().document else self.cache / "absent")
        self.fire(self.lo)

    def test_assignment_failure_retains_native_choice(self):
        class ReadOnlyArgs(list):
            def __setitem__(self, index, value):
                raise TypeError("private information")
        self.d6_setup()
        self.short.before_hooked_method(self.ui)
        self.lookup()
        args = ReadOnlyArgs([self.choices, None])
        self.prepare.before_hooked_method(Obj(thisObject=self.player, args=args, hasThrowable=const(False)))
        self.short.after_hooked_method(self.ui)
        self.assertIsNone(args[1])
        self.assertEqual((self.plugin.complete, self.plugin.changed, self.plugin.errors), (1, 0, 1))
        self.assertEqual(self.plugin.last_file_error, ("assignment", "TypeError"))

    def test_no_complete_after_first_bridge_error(self):
        self.d6_setup()
        del self.hi.getDownloadUri
        self.save(self.lo, 7)
        self.short.before_hooked_method(self.ui)
        self.lookup()
        self.assertIsNone(self.prepared())
        self.short.after_hooked_method(self.ui)
        self.assertEqual((self.plugin.complete, self.plugin.changed, self.plugin.errors), (0, 0, 1))

    def test_unavailable_external_root_and_video_directory(self):
        def unavailable(*args):
            raise RuntimeError("private information")
        classes["android.os.Environment"].getExternalStorageDirectory = unavailable
        self.loader.checkDirectory = lambda k: self.folders[0] if k == 0 else unavailable()
        self.save(self.lo)
        self.fire(self.lo, errors=2)
        self.assertNotIn("private information", str(self.plugin._selection_rows(False)))

    def test_force_cache_after_normal_resolver_error(self):
        resolve = self.loader.getPathToAttach
        def only_cache(doc, ext, force_cache, queue):
            if not force_cache:
                raise TypeError("normal overload")
            return resolve(doc, ext, True, queue)
        self.loader.getPathToAttach = only_cache
        self.save(self.lo)
        self.fire(self.lo, errors=2)

    def test_selection_snapshot_reads_counts_on_open(self):
        self.d6_setup()
        report = next(row for row in self.plugin.create_settings()
                      if row.text == "Show current selection counts")
        def snapshot():
            return [row.text for row in report.create_sub_fragment()]
        self.assertIn("Changed 0 · Errors 0", snapshot())
        self.short.before_hooked_method(self.ui)
        self.lookup()
        self.assertIs(self.prepared(), self.lo)
        self.short.after_hooked_method(self.ui)
        self.assertIn("Changed 1 · Errors 0", snapshot())
        self.assertIn("Lookup 1 · Captured 1", snapshot())
        self.assertIn("missing 2", snapshot())

    def test_d6_reused_swapped_or_prepared_player(self):
        self.d6_setup()
        for case in ("reuse", "swap", "prepared", "ambiguous-source"):
            with self.subTest(case=case):
                self.viewer_player = self.player if case == "reuse" else None
                self.ui.args[1] = Obj() if case == "ambiguous-source" else None
                self.short.before_hooked_method(self.ui)
                self.lookup()
                if case == "swap":
                    self.viewer_player = Obj(player=None)
                self.player.player = Obj() if case == "prepared" else None
                self.assertIsNone(self.prepared(player=self.viewer_player))
                self.short.after_hooked_method(self.ui)
        self.assertEqual(self.plugin.calls, 0)

    def test_d6_private_mapped_source_and_partial_file(self):
        self.d6_setup()
        folder = self.root / "data/files/Media"
        folder.mkdir(parents=True)
        path = folder / "cached.webm"
        self.lo.uris[0].uri.getPath = const(str(path))
        self.mapped[13] = path
        for length, expected in ((7, None), (8, self.lo)):
            path.write_bytes(b"x" * length)
            self.viewer_player = None
            self.short.before_hooked_method(self.ui)
            self.lookup()
            self.assertIs(self.prepared(), expected)
            self.short.after_hooked_method(self.ui)
        self.assertEqual(self.plugin.changed, 1)

    def test_distinct_message_with_equal_dialog_and_id(self):
        self.msg.equals = const(True)  # MessageObject.equals(MessageObject)
        self.save(self.lo)
        ui = Obj(thisObject=self.viewer, args=[self.choices, None, True, False, False])
        self.plugin.scope.before_hooked_method(ui)
        self.msg = Obj(**vars(self.msg))
        call = Obj(thisObject=self.player, args=[self.choices, None], hasThrowable=const(False))
        self.cb.before_hooked_method(call)
        self.assertIsNone(call.args[1])
        self.plugin.scope.after_hooked_method(ui)

    def test_d6_inner_cannot_borrow_outer(self):
        self.d6_setup()
        self.short.before_hooked_method(self.ui)
        self.lookup()
        self.long.before_hooked_method(self.inner)
        self.assertIsNone(self.prepared())
        self.long.after_hooked_method(self.inner)
        self.assertIs(self.prepared(), self.lo)
        self.short.after_hooked_method(self.ui)

    def test_d6_rejects_stale_or_unrelated_calls(self):
        self.d6_setup()
        for case in ("absent", "lookup-thread", "prepare-thread", "lookup-list", "prepare-list",
                     "player", "saved-result", "repeat-lookup", "throw", "expired", "unload",
                     "account", "protected"):
            with self.subTest(case=case):
                self.viewer_player = None
                self.short.before_hooked_method(self.ui)
                self.tid = 4 if case == "lookup-thread" else 3
                if case != "absent":
                    self.lookup(Items(self.choices) if case == "lookup-list" else None,
                                fail=case == "throw", native=self.hi if case == "saved-result" else None)
                if case == "repeat-lookup":
                    self.lookup()
                if case == "expired":
                    self.short.after_hooked_method(self.ui)
                    self.short.before_hooked_method(self.ui)
                if case == "unload":
                    self.plugin.on_plugin_unload()
                    self.plugin.on_plugin_load()
                    self.lookup()  # callbacks from prior installation
                self.msg.currentAccount = int(case == "account")
                self.raw.noforwards = case == "protected"
                self.tid = 4 if case == "prepare-thread" else 3
                self.assertIsNone(self.prepared(Items(self.choices) if case == "prepare-list" else None,
                                                Obj(player=None) if case == "player" else None))
                self.tid = 3
                self.msg.currentAccount = 0
                self.raw.noforwards = False
                if case != "prepare-thread":
                    self.assertIsNone(self.prepared())
                self.short.after_hooked_method(self.ui)
                self.assertFalse(self.plugin.frames)
                if case == "unload":
                    self.short, self.long, self.prepare, self.saved = [h for _, h in self.plugin.hooks[-4:]]
        self.assertEqual(self.plugin.changed, 0)

    def test_d6_wrong_signature_without_d3(self):
        self.plugin.on_plugin_unload()
        self.views.pop(2)
        self.methods[1].getModifiers = const(1)
        self.plugin.on_plugin_load()
        self.assertIsNone(self.plugin.callback)
        self.assertEqual((self.plugin.load_stage, self.plugin.load_error), ("D6", "LookupError"))

    def test_viewer_probe_reports_nonmatching_shape_without_hook(self):
        self.plugin.on_plugin_unload()
        self.views[:2] = [method("viewerCandidate", p.SHORT[:4], "void", 2)]
        self.plugin.on_plugin_load()
        prior = len(self.plugin.hooks)
        rows = [row.text for row in self.plugin.create_settings()]
        self.assertIn("D1 · Viewer 0/2", rows)
        self.assertTrue(any("viewerCandidate" in row for row in rows))
        self.assertEqual(len(self.plugin.hooks), prior)

    def test_registration_failure_has_distinct_stage(self):
        self.plugin.on_plugin_unload()
        self.plugin.hook_method = lambda method, callback: None
        self.plugin.on_plugin_load()
        self.assertIn("D0 · H-V1 / LookupError",
                      [row.text for row in self.plugin.create_settings()])

    def test_wrong_return(self):
        self.plugin.on_plugin_unload(); self.methods[2].getReturnType=const(Obj(getName=const("int")))
        self.plugin.on_plugin_load(); self.assertIsNone(self.plugin.callback)
    def test_static_prepare(self):
        self.plugin.on_plugin_unload(); self.methods[2].getModifiers=const(9)
        self.plugin.on_plugin_load(); self.assertIsNone(self.plugin.callback)
    def test_settings_zh(self):
        classes["java.util.Locale"].getDefault=const(Obj(getLanguage=const("zh")))
        self.assertIn("已挂钩", self.plugin.create_settings()[0].subtext)
    def test_broken_api(self):
        del self.msg.canForwardMessage
        self.fire(errors=1)
        self.assertEqual(self.plugin.changed, 0)
        self.assertEqual(self.plugin.errors, 1)

    def test_auto_three_qualities(self):
        low = self.quality(14,640,360,False)
        self.media.alt_documents.append(low.uris[0].document)
        self.choices.append(low)
        self.native = None
        self.save(self.lo)
        self.fire(self.lo)
        self.assertEqual((self.plugin.ui_calls, self.plugin.entries, self.plugin.calls,
                          self.plugin.complete, self.plugin.changed), (2,1,1,1,1))

    def test_unrelated_nested_player_or_message(self):
        self.save(self.lo)
        ui = Obj(thisObject=self.viewer, args=[self.choices, None, True, False, False])
        self.plugin.scope.before_hooked_method(ui)
        original = self.msg
        for receiver, choices, msg, tid in [(Obj(player=None),self.choices,original,3),
                (self.player,Items(self.choices),original,3), (self.player,self.choices,Obj(),3),
                (self.player,self.choices,original,4)]:
            self.msg, self.tid = msg, tid
            call = Obj(thisObject=receiver, args=[choices,None], hasThrowable=const(False))
            self.cb.before_hooked_method(call)
            self.assertIsNone(call.args[1])
        self.tid = 3
        self.plugin.scope.after_hooked_method(ui)
        self.assertEqual((self.plugin.skips["context"],self.plugin.skips["scope"]), (3,1))
        self.assertFalse(self.plugin.frames)

    def test_viewer_returns_before_prepare(self):
        ui = Obj(thisObject=self.viewer, args=[self.choices,None,True,False,False])
        self.plugin.scope.before_hooked_method(ui)
        self.plugin.scope.after_hooked_method(ui)
        self.assertEqual((self.plugin.ui_calls,self.plugin.entries,self.plugin.calls), (1,0,0))
        self.assertFalse(self.plugin.frames)

    def test_database_renamed(self):
        u = self.lo.uris[0]
        path = str(self.cache/"medium (1).mp4")
        u.uri.getPath = const(path)
        self.save(self.lo)
        self.mapped[13] = path
        self.fire(self.lo)
        self.mapped[13] = self.cache/"different.mp4"
        self.fire()

    def test_partial_install_rollback(self):
        self.plugin.on_plugin_unload()
        self.plugin.removed.clear()
        install = self.plugin.hook_method
        self.plugin.hook_method = lambda m,c: None if m is self.methods[2] else install(m,c)
        self.plugin.on_plugin_load()
        self.assertIsNone(self.plugin.scope)
        self.assertIsNone(self.plugin.callback)
        self.assertEqual(len(self.plugin.removed), 2)

    def test_remaining_viewer_descriptor(self):
        self.plugin.on_plugin_unload()
        self.views.pop(0)
        self.plugin.hooks.clear()
        self.plugin.on_plugin_load()
        self.assertEqual(len(self.plugin.hooks), 2)
        self.save(self.lo)
        ui = Obj(thisObject=self.viewer, args=[self.choices,None,True,False,None,False,0])
        call = Obj(thisObject=self.player, args=[self.choices,None], hasThrowable=const(False))
        self.plugin.scope.before_hooked_method(ui)
        self.cb = self.plugin.callback
        self.cb.before_hooked_method(call)
        self.plugin.scope.after_hooked_method(ui)
        self.assertIs(call.args[1], self.lo)

    def test_ambiguous_viewer_descriptor(self):
        self.plugin.on_plugin_unload()
        self.views[:2] = [method("x",p.SHORT,"void",2), method("y",p.SHORT,"void",2)]
        self.plugin.on_plugin_load()
        self.assertIsNone(self.plugin.scope)

    def test_preview_shadows_outer(self):
        self.save(self.lo)
        ui = Obj(thisObject=self.viewer, args=[self.choices,None,True,False,False])
        preview = Obj(thisObject=self.viewer, args=[self.choices,None,True,True,None,False,0])
        call = Obj(thisObject=self.player, args=[self.choices,None], hasThrowable=const(False))
        scope = self.plugin.scope
        scope.before_hooked_method(ui)
        scope.before_hooked_method(preview)
        self.cb.before_hooked_method(call)
        scope.after_hooked_method(preview)
        self.assertIsNone(call.args[1])
        self.cb.before_hooked_method(call)
        self.assertIs(call.args[1], self.lo)
        scope.after_hooked_method(ui)

    def test_manifest_multi_verified_selector(self):
        self.lo.uris.append(self.lo.uris[0])
        self.lo.uris[0].m3u8uri = Obj()
        selector = Obj(getCurrentMappedTrackInfo=const(None))
        field = Obj(setAccessible=const(None), get=lambda obj: selector if obj is self.player else None)
        classes[p.P].getClass().getDeclaredField = lambda name: field if name == "trackSelector" else None
        self.save(self.lo)
        self.fire(self.lo)
        selector.getCurrentMappedTrackInfo = const(Obj())
        self.fire()

    def test_manifest_multi_unverified(self):
        self.lo.uris.append(self.lo.uris[0])
        self.lo.uris[0].m3u8uri = Obj()
        self.save(self.lo)
        self.fire(errors=1)
        self.assertEqual(self.plugin.skips["codec"],1)

# Each mutation passes through the installed after-hook against a valid complete file.
def rejection_test(mutate):
    def test(self):
        self.save(self.lo); mutate(self); self.fire()
    return test

for label, mutate in {
    "chat_protected": lambda s:setattr(s.peer, "noforwards", True),
    "host_protection": lambda s:setattr(s.ctl, "isPeerNoForwards", const(True)),
    "missing_peer": lambda s:setattr(s.ctl, "getChat", const(None)),
    "ttl": lambda s:setattr(s.media,"ttl_seconds",1),
    "raw_wrapper": lambda s:setattr(s.raw,"media",typed(p.TL+"TL_messageMediaPaidMedia")),
    "service": lambda s:setattr(s.raw,"getClass",const(Obj(getName=const(p.TL+"TL_messageService")))),
    "extended": lambda s:s.media.extended_media.append(Obj()),
    "ephemeral": lambda s:setattr(s.msg,"isEphemeral",const(True)),
    "restriction": lambda s:s.raw.restriction_reason.append(Obj()),
    "encrypted": lambda s:setattr(classes[p.M+"DialogObject"],"isEncryptedDialog",const(True)),
    "wrong_account": lambda s:setattr(s.msg,"currentAccount",1),
    "other_resource_account": lambda s:setattr(s.lo.uris[0],"currentAccount",1),
    "wrong_doc_id": lambda s:setattr(s.lo.uris[0],"docId",12),
    "partial_name": lambda s:Path(s.save(s.lo)).rename(s.cache/"2_13.mp4.temp"),
    "stream_only": lambda s:setattr(s.lo.uris[0].uri,"getScheme",const("tg")),
    "file_authority": lambda s:setattr(s.lo.uris[0].uri,"getAuthority",const("server")),
    "zero_expected": lambda s:setattr(s.lo.uris[0].document,"size",0),
    "single_quality": lambda s:s.choices.pop(0),
}.items():
    setattr(Entry,"test_"+label,rejection_test(mutate))

if __name__=="__main__":
    unittest.main(verbosity=2)
