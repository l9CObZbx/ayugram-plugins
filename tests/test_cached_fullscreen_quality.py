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

class SDK:
    enabled = True
    handle = None
    def hook_method(self, method, callback):
        self.hooks.append((method, callback))
        return callback
    def unhook_method(self, handle):
        self.removed.append(handle)
    def get_setting(self, key, default):
        return self.enabled

classes = {}
bridge = {}
for name, attrs in [
    ("base_plugin", dict(BasePlugin=SDK, MethodHook=object)),
    ("java", dict(jclass=classes.__getitem__, jlong=int)),
    ("ui.settings", dict(Switch=Obj)),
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
    return Obj(getAbsolutePath=const(str(path)))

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
        self.stack = [Obj(getClassName=const(p.P), getMethodName=const("getSavedQuality")),
                      Obj(getClassName=const(p.V), getMethodName=const("preparePlayer"))]
        self.peer = Obj(id=5, noforwards=False, min=False, migrated_to=None, restriction_reason=Items())
        self.full = Obj(id=5, noforwards_peer_enabled=False, noforwards_my_enabled=False)
        self.ctl = Obj(isPeerNoForwards=const(False), getChat=const(self.peer), getUserFull=const(self.full))
        self.folders = {0: java_file(self.cache), 1: None}
        classes.update({
            p.P: reflective(self.methods), p.Q: reflective([method("getDownloadUri", (), p.U, 1)]),
            "java.lang.Thread": Obj(currentThread=const(Obj(getStackTrace=const(self.stack)))),
            "java.util.Locale": Obj(getDefault=const(Obj(getLanguage=const("en")))),
            p.M+"MessagesController": Obj(getInstance=const(self.ctl)),
            p.M+"DialogObject": Obj(isEncryptedDialog=const(False)),
            p.MSG: Obj(TYPE_VIDEO=3, isVideoDocument=const(True)),
            p.M+"UserConfig": Obj(selectedAccount=0),
            p.M+"ApplicationLoader": Obj(applicationContext=Obj(
                getApplicationInfo=const(Obj(dataDir=str(self.root/"data"))), getPackageName=const("demo"))),
            "android.os.Environment": Obj(getExternalStorageDirectory=const(java_file(self.root/"sd"))),
            p.M+"FileLoader": Obj(MEDIA_DIR_VIDEO=1, MEDIA_DIR_CACHE=0,
                checkDirectory=self.folders.get, getAttachFileName=lambda d: f"{d.dc_id}_{d.id}.mp4")})
        self.hi = self.quality(12, 1920, 1080, True)
        self.lo = self.quality(13, 1280, 720, False)
        self.media = typed(p.TL+"TL_messageMediaDocument", document=self.hi.uris[0].document,
                           alt_documents=Items([self.lo.uris[0].document]), ttl_seconds=0, extended_media=Items())
        self.raw = typed(p.TL+"TL_message", media=self.media, id=9, send_state=0, action=None,
                         fwd_from=None, ttl=0, ttl_period=0, destroyTime=0, destroyTimeMillis=0,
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
        self.writes = []

    def quality(self, n, w, h, original):
        doc = Obj(id=n, dc_id=2, size=8, key=None, localPath=None, mime_type="video/mp4")
        file = self.cache/f"2_{n}.mp4"
        uri = Obj(getScheme=const("file"), getPath=const(str(file)), getAuthority=const(""),
                  getQuery=const(None), getFragment=const(None))
        u = Obj(document=doc, docId=n, size=8, width=w, height=h, original=original, uri=uri,
                fileVideoOffset=0, currentAccount=0)
        return Obj(uris=Items([u]), getDownloadUri=const(u), width=w, height=h, original=original)

    def save(self, q, size=8):
        path = Path(q.uris[0].uri.getPath())
        path.write_bytes(b"x"*size)
        return path

    def fire(self, expected=None):
        self.cb.after_hooked_method(Obj(args=(self.choices, self.msg), hasThrowable=lambda:self.throw,
            getResult=lambda:self.native, setResult=self.writes.append))
        self.assertEqual(len(self.writes), int(expected is not None))
        if expected is not None:
            self.assertIs(self.writes[0], expected)
        self.assertEqual(self.plugin.errors, 0)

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
    def test_foreign_document_same_ids(self):
        self.media.alt_documents[0]=Obj(**vars(self.lo.uris[0].document)); self.save(self.lo); self.fire()
    def test_other_codec(self):
        self.lo.uris.append(self.lo.uris[0]); self.save(self.lo); self.fire()
    def test_different_download_uri(self):
        self.lo.getDownloadUri=const(self.hi.uris[0]); self.save(self.lo); self.fire()
    def test_manual_caller(self):
        self.stack[-1].getMethodName=const("setSelectedQuality"); self.save(self.lo); self.fire()
    def test_disabled(self):
        self.plugin.enabled=False; self.save(self.lo); self.fire()
    def test_throwable(self):
        self.throw=True; self.save(self.lo); self.fire()
    def test_unload_reload(self):
        self.plugin.on_plugin_unload(); self.assertEqual(self.plugin.removed,[self.cb])
        self.plugin.on_plugin_load(); self.save(self.lo); self.fire()
    def test_exact_hook(self):
        self.plugin.on_plugin_load()
        self.assertEqual(len(self.plugin.hooks),1)
        self.assertIs(self.plugin.hooks[0][0], self.methods[1])
    def test_missing_overload(self):
        self.plugin.on_plugin_unload(); self.methods.pop(1); self.plugin.on_plugin_load()
        self.assertIsNone(self.plugin.callback)
        self.assertIn("No usable hook", self.plugin.create_settings()[0].subtext)
    def test_wrong_return(self):
        self.plugin.on_plugin_unload(); self.methods[1].getReturnType=const(Obj(getName=const("int")))
        self.plugin.on_plugin_load(); self.assertIsNone(self.plugin.callback)
    def test_nonstatic(self):
        self.plugin.on_plugin_unload(); self.methods[1].getModifiers=const(1)
        self.plugin.on_plugin_load(); self.assertIsNone(self.plugin.callback)
    def test_settings_zh(self):
        classes["java.util.Locale"].getDefault=const(Obj(getLanguage=const("zh")))
        self.assertIn("已挂钩", self.plugin.create_settings()[0].subtext)
    def test_broken_api(self):
        del self.msg.canForwardMessage
        self.cb.after_hooked_method(Obj(args=(self.choices,self.msg), hasThrowable=const(False),
                                       setResult=self.writes.append))
        self.assertEqual(self.writes,[]); self.assertEqual(self.plugin.errors,1)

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
