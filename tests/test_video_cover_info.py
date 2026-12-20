"""Host-only tests. Java bridge doubles are not an Android integration test."""
import ctypes
import importlib.machinery
import importlib.util
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
from threading import get_native_id
from types import ModuleType, SimpleNamespace as Box
from unittest import TestCase, main
import sys
from unittest.mock import patch

class BasePlugin:
    def __init__(self):
        self.logs = []
        self.handles = []
        self.removed = []
    def hook_method(self, method, handler):
        self.handles.append(handler)
        return handler
    def unhook_method(self, handle):
        self.removed.append(handle)
    def log(self, value):
        self.logs.append(value)

bridge_modules = {}
for name, api in {
    "base_plugin": dict(BasePlugin=BasePlugin, MethodHook=object),
    "java": dict(jclass=None, jfloat=float, jint=int, jlong=int),
    "ui": {},
    "ui.settings": dict(Divider=Box, Text=Box),
    "android_utils": dict(run_on_ui_thread=lambda f:f()),
}.items():
    bridge_modules[name] = ModuleType(name)
    vars(bridge_modules[name]).update(api)

root = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader("cover_tested", str(root / "plugins/ayu_video_cover_info.plugin"))
spec = importlib.util.spec_from_loader(loader.name, loader)
cover = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, bridge_modules):
    loader.exec_module(cover)

class Thing:
    def equals(self, other):
        return self is other

class AppMessage(Thing):
    def __init__(self, doc):
        self.type, self.preview, self.sendPreview, self.isRepostPreview = 3, False, False, False
        self.spoiler = self.hidden = self.secret = self.blur = self.sponsored = False
        self.isMediaSpoilersRevealed = False
        self.messageOwner = Raw()
        self.messageOwner.media = Media(doc)
    def isSponsored(self): return self.sponsored
    def isSecretMedia(self): return self.secret
    def needDrawBluredPreview(self): return self.blur
    def isHiddenSensitive(self): return self.hidden
    def hasMediaSpoilers(self): return self.spoiler

class Raw:
    def __init__(self):
        self.id, self.ttl = 80, 0

class Media:
    def __init__(self, doc):
        self.document, self.ttl_seconds, self.extended_media = doc, 0, None

class List(list):
    get = list.__getitem__
    size = list.__len__
    def isEmpty(self): return not self

class Video:
    def __init__(self, duration):
        self.duration = duration

class Document(Thing):
    def __init__(self, size, duration=89):
        self.key = self.iv = None
        self.size = size
        self.attributes = List((Video(duration),))

class Image:
    def __init__(self):
        self.visible = True
        self.size = (200,160)
    def getVisible(self): return self.visible
    def hasImageSet(self): return True
    def getImageX(self): return 7.0
    def getImageY(self): return 16.0
    def getImageWidth(self): return self.size[0]
    def getImageHeight(self): return self.size[1]
    def getRoundRadius(self): return [12, 12, 12, 12]

class Cell(Thing):
    names = {
        "documentAttach": cover.TL+"Document", "documentAttachType":"int",
        **dict.fromkeys(("drawPhotoImage","imageDrawn","forceNotDrawTime","autoPlayingMedia","isSmallImage",
                         "drawMediaCheckBox","drawVideoImageButton"),"boolean"),
        **dict.fromkeys(("buttonState","miniButtonState","animatingDrawVideoImageButton"),"int"),
        **dict.fromkeys(("animatingDrawVideoImageButtonProgress","animatingLoadingProgressProgress",
                         "controlsAlpha","alphaInternal"),"float"),
        **dict.fromkeys(("infoLayout","docTitleLayout","loadingProgressLayout"),"android.text.StaticLayout"),
        "resourcesProvider": cover.THEME+"$ResourcesProvider",
        "DOCUMENT_ATTACH_TYPE_VIDEO": "int",
    }
    @classmethod
    def getClass(cls): return cls
    @classmethod
    def getDeclaredField(cls,name): return Field(name,cls.names[name])
    @classmethod
    def getDeclaredMethods(cls):
        return [
            Method("onDraw", ["android.graphics.Canvas"]),
            Method("drawOverlays", ["android.graphics.Canvas","boolean"]),
            Method("onDraw", ["android.graphics.Canvas"], "int"),
            Method("onDraw", ["android.graphics.Canvas"], "void", 8),
        ]
    def __init__(self):
        self.message = AppMessage(Document(900))
        self.image = Image()
        self.invalidates = 0
        self.photo = self.image
        self.position = None
        self.delegate = None
        self.drawFromPinchToZoom = False
        for name, kind in self.names.items():
            setattr(self, name, dict(boolean=False, int=0, float=0.0).get(kind))
        self.documentAttach = Document(300)
        self.documentAttachType = 4
        self.drawPhotoImage = True
        self.imageDrawn = True
        self.buttonState = self.miniButtonState = -1
        self.controlsAlpha = 1.0
        self.alphaInternal = 1.0
        self.transition = Box(animateBackgroundBoundsInner=False, messageEntering=False)
    def getMessageObject(self): return self.message
    def getPhotoImage(self): return self.photo
    def getCurrentPosition(self): return self.position
    def getDelegate(self): return self.delegate
    def getCheckBoxTranslation(self): return 0.0
    def getTransitionParams(self): return self.transition
    def getWidth(self): return 300
    def getHeight(self): return 300
    def invalidate(self): self.invalidates += 1
    def isAttachedToWindow(self): return True

class Method:
    def __init__(self,name,args,ret="void",mod=1):
        self.name,self.args,self.ret,self.mod = name,args,ret,mod
    def getName(self): return self.name
    def getParameterTypes(self): return [Box(getName=lambda t=t:t) for t in self.args]
    def getReturnType(self): return Box(getName=lambda:self.ret)
    def getModifiers(self): return self.mod
    def setAccessible(self, flag): assert flag

class Field:
    def __init__(self,name,kind): self.name,self.kind = name,kind
    def getType(self): return Box(getName=lambda:self.kind)
    def setAccessible(self, flag): assert flag
    def get(self, obj): return getattr(obj, self.name)
    def getInt(self, obj):
        return 4 if obj is None else int(self.get(obj))
    def getFloat(self, obj): return float(self.get(obj))
    def getBoolean(self, obj): return bool(self.get(obj))

class Paint:
    def __init__(self):
        self.color = 0xFFEEEEEE
        self.alpha = 255
    def set(self, other):
        self.color,self.alpha = other.color,other.alpha
    def getAlpha(self): return self.alpha
    def setAlpha(self, value): self.alpha = int(value)
    def setColor(self,color): self.color = color
    def measureText(self,text): return len(text)*6
    def ascent(self): return -10
    def descent(self): return 3

class Theme:
    chat_infoPaint = Paint()
    key_paint_chatTimeBackground, key_chat_mediaInfoText = "bg", 12
    paint = Paint()
    paint.alpha = 190
    @classmethod
    def getThemePaint(cls,key): return cls.paint
    @classmethod
    def getColor(cls,key,provider): return provider.color if provider is not None else 0xFFAEFEFE

class Utils:
    density = 1.0
    sizes = []
    durations = []
    @classmethod
    def formatFileSize(cls,n):
        cls.sizes.append(n)
        return f"{n} B"
    @classmethod
    def formatShortDuration(cls,n):
        cls.durations.append(n)
        return f"{n//60}:{n%60:02d}"

class Canvas:
    def __init__(self,error=False,visible=True):
        self.events, self.error, self.visible = [],error,visible
    def save(self): return 2
    def clipRect(self,*coords):
        self.events.append(("clip",coords))
        return self.visible
    def drawRoundRect(self,*coords):
        self.events.append(("rounded",coords[:-1],coords[-1].alpha))
    def drawText(self,label,x,y,p):
        if self.error: raise RuntimeError("mock canvas error")
        self.events.append(("text",label,x,y,p.color,p.alpha))
    def restoreToCount(self,count): self.events.append(("restore",count))

class PlainParam(Thing):
    def __init__(self,cell,canvas=None,broken=False):
        self.thisObject = cell
        self.args = [canvas]
        self.meta = {}
        self.broken = broken
    def hasThrowable(self): return self.broken

class Param(PlainParam):
    def setObjectExtra(self,k,v): self.meta[k]=v
    def getObjectExtra(self,k): return self.meta.get(k)

BRIDGE = {
    cover.CELL:Cell,
    cover.MESSENGER+"MessageObject":Box(TYPE_VIDEO=3,POSITION_FLAG_LEFT=1,POSITION_FLAG_RIGHT=2,
                                        isVideoDocument=lambda doc: getattr(doc, 'is_video', True)),
    "java.util.Collection": List,
    cover.TL+"TL_messageMediaDocument":Media, cover.TL+"TL_message":Raw,
    cover.TL+"TL_documentAttributeVideo":Video,
    cover.MESSENGER+"AndroidUtilities":Utils,
    cover.MESSENGER+"LocaleController":Box(getInstance=lambda: Box(getCurrentLocale=lambda: "zh_CN")),
    cover.THEME:Theme, "android.text.TextPaint":Paint, "android.graphics.Paint":Paint,
    "java.lang.ref.WeakReference":lambda obj:Box(get=lambda:obj),
    "java.lang.System":Box(identityHashCode=lambda value: id(getattr(value, "java_object", value))),
    "java.lang.Boolean":Box(TRUE=object()),
}
cover.jclass = BRIDGE.__getitem__

class TestCover(TestCase):
    def setUp(self):
        self.p = cover.VideoCoverInfoPlugin()
        self.p.on_plugin_load()
        self.assertTrue(self.p.active,self.p.logs)
        self.cell = Cell()
        Utils.sizes.clear()
        Utils.durations.clear()

    def frame(self, mutate=None, error=False, visible=True, native_error=False):
        c = Canvas(error,visible)
        param=Param(self.cell,c,broken=native_error)
        self.p.handle.before_hooked_method(param)
        if mutate: mutate()
        self.p.handle.after_hooked_method(param)
        return c.events

    def labels(self,*args,**kw):
        return [e[1] for e in self.frame(*args,**kw) if e[0]=="text"]

    def inject_timer(self):
        self.cell.infoLayout=object()
        self.cell.docTitleLayout=object()

    def test_keeps_download_document_not_base_or_cached_doc(self):
        self.assertEqual(self.labels(),["1:29 · 300 B"])
        self.assertEqual(Utils.sizes,[300])
        self.assertIsNot(self.cell.documentAttach,self.cell.message.messageOwner.media.document)

    def test_native_timer_only_adds_size_under_it(self):
        self.inject_timer()
        events=self.frame()
        self.assertEqual(events[1][1][1],38)
        self.assertEqual(events[2][1],"300 B")

    def test_native_animated_size_not_duplicated(self):
        self.inject_timer()
        self.cell.animatingDrawVideoImageButtonProgress=1
        self.assertEqual(self.labels(),[])
        self.assertEqual(Utils.sizes,[])

    def test_last_transition_frame_reserves_old_corner_without_hiding_label(self):
        self.cell.animatingDrawVideoImageButton=1
        e=self.frame(lambda:setattr(self.cell,"animatingDrawVideoImageButton",0))
        self.assertEqual(e[2][1], "1:29 · 300 B")
        self.assertGreaterEqual(e[1][1][0],7+36)
        self.assertEqual(self.labels(),["1:29 · 300 B"])

    def test_static_size_alpha_with_no_native_layout_is_not_a_badge(self):
        self.cell.animatingDrawVideoImageButtonProgress=1.0
        self.cell.buttonState=0
        self.assertEqual(self.labels(),["1:29 · 300 B"])

    def test_native_timer_with_nonzero_alpha_but_no_size_layout_only_gets_size(self):
        self.cell.infoLayout=object()
        self.cell.animatingDrawVideoImageButtonProgress=1.0
        self.cell.buttonState=0
        self.assertEqual(self.labels(),["300 B"])

    def test_size_layout_alone_without_native_render_gate_does_not_block(self):
        self.cell.docTitleLayout=object()
        self.cell.animatingDrawVideoImageButtonProgress=1.0
        self.cell.buttonState=0
        self.assertEqual(self.labels(),["1:29 · 300 B"])

    def test_center_button_does_not_block_left_corner(self):
        self.cell.buttonState=1
        self.cell.miniButtonState=1
        e=self.frame()
        self.assertEqual(e[2][1], "1:29 · 300 B")
        self.assertEqual(e[1][1][:2],(11,20))

    def test_explicit_corner_button_uses_adjacent_room(self):
        self.cell.drawVideoImageButton=True
        e=self.frame()
        self.assertEqual(e[2][1], "1:29 · 300 B")
        self.assertGreaterEqual(e[1][1][0],7+36)

    def test_corner_button_rectangle_is_read_not_guessed_when_available(self):
        self.p.fields["videoRadialProgress"]=Field("videoRadialProgress","org.telegram.ui.Components.RadialProgress2")
        self.cell.drawVideoImageButton=True
        self.cell.videoRadialProgress=Box(getProgressRect=lambda:Box(left=15,top=24,right=57,bottom=49))
        e=self.frame()
        self.assertEqual(e[2][1], "1:29 · 300 B")
        self.assertGreaterEqual(e[1][1][0],57+6)

    def test_absolute_native_progress_total_never_duplicated(self):
        self.cell.buttonState=1
        self.cell.loadingProgressLayout=Box(getText=lambda:"123 B / 300 B")
        self.cell.animatingLoadingProgressProgress=1.0
        e=self.frame()
        self.assertEqual(e[2][1],"1:29")
        self.assertGreaterEqual(e[1][1][1],38)

    def test_native_percentage_is_not_the_file_size(self):
        self.cell.buttonState=1
        self.cell.loadingProgressLayout=Box(getText=lambda:"25%")
        self.cell.animatingLoadingProgressProgress=1.0
        e=self.frame()
        self.assertEqual(e[2][1],"1:29 · 300 B")
        self.assertGreaterEqual(e[1][1][1],38)

    def test_native_time_plus_progress_total_does_not_get_duplicate_badge(self):
        self.inject_timer()
        self.cell.buttonState=1
        self.cell.drawVideoImageButton=True
        self.cell.animatingDrawVideoImageButtonProgress=1.0
        self.cell.animatingLoadingProgressProgress=1.0
        self.cell.loadingProgressLayout=Box(getText=lambda:"123 B / 300 B")
        self.assertEqual(self.frame(),[])
        self.assertGreater(self.p.reasons["native-duration-and-size"],0)

    def test_small_tile_avoids_real_center_obstruction(self):
        self.cell.photo.size=(67,77)
        self.cell.buttonState=1
        self.assertEqual(self.frame(),[])
        self.assertEqual(self.p.skipped_at,"no-space-beside-native-controls")

    def test_album_space_can_fall_back_to_duration(self):
        self.inject_timer()
        self.cell.position=Box(flags=1)
        self.cell.forceNotDrawTime=True
        self.cell.photo.size=(63,85)
        self.cell.animatingDrawVideoImageButtonProgress=1.0
        self.assertEqual(self.labels(),["1:29"])
        self.cell.photo.size=(35,60)
        self.assertEqual(self.labels(),[])

    def test_full_width_album_can_have_native_timer(self):
        self.inject_timer()
        self.cell.position=Box(flags=3)
        self.cell.forceNotDrawTime=True
        self.assertEqual(self.labels(),["300 B"])

    def test_size_unknown_never_formats_zero(self):
        self.cell.documentAttach.size=0
        self.assertEqual(self.labels(),["1:29"])
        self.assertEqual(Utils.sizes,[])
        self.inject_timer()
        self.assertEqual(self.labels(),[])

    def test_unknown_duration_omitted(self):
        self.cell.documentAttach.attributes=List([object(),Video(math.nan),Video(0)])
        self.assertEqual(self.labels(),["300 B"])
        self.assertEqual(Utils.durations,[])

    def test_no_metadata_no_badge(self):
        self.cell.documentAttach.size=0
        self.cell.documentAttach.attributes=List()
        self.assertEqual(self.frame(),[])

    def test_spoilers_need_reveal_hidden_sensitive_never_shown(self):
        m=self.cell.message
        m.spoiler=True
        self.assertEqual(self.labels(),[])
        m.isMediaSpoilersRevealed=True
        self.assertEqual(self.labels(),["1:29 · 300 B"])
        m.hidden=True
        self.assertEqual(self.labels(),[])

    def test_no_paid_secret_ttl_or_encrypted_metadata(self):
        m=self.cell.message
        for obj,key,new in ((m.messageOwner,"media",Box(document=Document(300))),
                            (m.messageOwner.media,"extended_media",object()),
                            (m.messageOwner.media,"ttl_seconds",3),
                            (m.messageOwner,"ttl",3),
                            (m,"secret",True),(m,"blur",True),(m,"preview",True),
                            (m,"sponsored",True),(m,"isRepostPreview",True),
                            (self.cell.documentAttach,"key",b"x")):
            old=getattr(obj,key)
            setattr(obj,key,new)
            self.assertEqual(self.frame(),[],key)
            setattr(obj,key,old)

    def test_no_on_nonvideo_or_hidden_media(self):
        m=self.cell.message
        m.type=6
        self.assertEqual(self.labels(),[])
        m.type=3
        self.cell.photo.visible=False
        self.assertEqual(self.labels(),[])

    def test_reused_cell_formats_current_message_and_delivery_doc(self):
        self.assertEqual(self.labels(),["1:29 · 300 B"])
        self.assertEqual(self.labels(),["1:29 · 300 B"])
        self.assertEqual(Utils.sizes,[300])
        self.cell.message=AppMessage(Document(900))
        self.cell.documentAttach=Document(600,25)
        self.assertEqual(self.labels(),["0:25 · 600 B"])
        self.assertEqual(Utils.sizes,[300,600])

    def test_resize_rechecks_geometry_and_visibility(self):
        self.assertEqual(self.labels(),["1:29 · 300 B"])
        self.cell.photo.size=(40,160)
        self.assertEqual(self.labels(),[])
        self.cell.photo.size=(200,160)
        self.assertEqual(self.labels(visible=False),[])
        self.assertEqual(self.labels(),["1:29 · 300 B"])
        self.assertEqual(Utils.sizes,[300])

    def test_native_paint_untouched_and_per_chat_theme_used(self):
        provider_paint=Paint()
        provider_paint.alpha=100
        self.cell.resourcesProvider=Box(color=654,getPaint=lambda _:provider_paint)
        self.cell.controlsAlpha=0.5
        e=self.frame()
        self.assertEqual(e[1][-1],50)
        self.assertEqual(e[2][-2],654)
        self.assertEqual(provider_paint.alpha,100)
        self.assertEqual(Theme.chat_infoPaint.alpha,255)

    def test_skips_pinching_and_selection(self):
        for key in ("drawFromPinchToZoom","drawMediaCheckBox","isSmallImage"):
            setattr(self.cell,key,True)
            self.assertEqual(self.labels(),[],key)
            setattr(self.cell,key,False)
        self.cell.delegate=Box(getPinchToZoomHelper=lambda:Box(isInOverlayModeFor=lambda _:True))
        self.assertEqual(self.labels(),[])

    def test_canvas_restored_before_hook_auto_disables(self):
        self.assertEqual(self.frame(error=True)[-1],("restore",2))
        self.assertFalse(self.p.active)
        self.assertIn("RuntimeError",self.p.logs[0])
        self.assertNotIn("mock canvas",self.p.logs[0])
        self.assertEqual(self.frame(),[])

    def test_leaves_native_errors_untouched(self):
        self.assertEqual(self.frame(native_error=True),[])
        self.assertTrue(self.p.active)

    def test_unload_unhooks_and_schedules_repaint(self):
        self.frame()
        with patch.dict(sys.modules, bridge_modules):
            self.p.on_plugin_unload()
        self.assertFalse(self.p.active)
        self.assertIsNone(self.p.handle)
        self.assertEqual(len(self.p.removed),1)
        self.assertEqual(self.cell.invalidates,1)
        self.assertEqual(len(self.p.labels),0)

    def test_required_field_type_drift_fails_closed(self):
        old=Cell.names["infoLayout"]
        Cell.names["infoLayout"]="java.lang.String"
        try:
            plugin=cover.VideoCoverInfoPlugin()
            plugin.on_plugin_load()
            self.assertFalse(plugin.active)
            self.assertEqual(plugin.status,"unsupported")
            self.assertEqual(plugin.handles,[])
        finally:
            Cell.names["infoLayout"]=old

    def test_invalid_canvas_positions_fail_closed(self):
        self.cell.photo.size=(math.nan,160)
        self.assertEqual(self.frame(),[])
        self.assertTrue(self.p.active)

    def load_without(self,*names):
        before=Cell.names.copy()
        try:
            for name in names:
                Cell.names.pop(name,None)
            self.p=cover.VideoCoverInfoPlugin()
            self.p.on_plugin_load()
        finally:
            Cell.names=before

    def test_real_empty_extended_media_is_not_restricted(self):
        self.cell.message.messageOwner.media.extended_media = List()
        self.assertEqual(self.labels(),["1:29 · 300 B"])
        self.cell.message.messageOwner.media.extended_media.append(object())
        self.assertEqual(self.labels(),[])

    def test_runtime_optional_fields_do_not_disable_bridge(self):
        self.load_without("DOCUMENT_ATTACH_TYPE_VIDEO", "resourcesProvider", "drawPhotoImage",
                          "docTitleLayout", "animatingDrawVideoImageButton", "controlsAlpha")
        self.assertTrue(self.p.active,self.p.logs)
        self.assertIn("DOCUMENT_ATTACH_TYPE_VIDEO", self.p.optional_missing)
        self.assertEqual(self.labels(),["1:29 · 300 B"])
        self.cell.documentAttach.is_video=False
        self.assertEqual(self.labels(),[])

    def test_loading_layout_substitutes_missing_progress_flag(self):
        self.load_without("animatingLoadingProgressProgress")
        self.assertTrue(self.p.active,self.p.logs)
        self.assertEqual(self.labels(),["1:29 · 300 B"])
        self.cell.buttonState=1
        self.cell.loadingProgressLayout=Box(getText=lambda:"123 B / 300 B")
        self.assertEqual(self.labels(),["1:29"])

    def test_unfamiliar_loading_state_still_fails_closed(self):
        self.load_without("animatingLoadingProgressProgress","loadingProgressLayout")
        self.assertFalse(self.p.active)
        self.assertTrue(self.p.failure.startswith("field/loading progress"))
        self.assertEqual(self.p.handles,[])

    def test_diagnostics_show_exact_missing_field(self):
        self.load_without("documentAttach")
        self.assertFalse(self.p.active)
        self.assertIn("field/documentAttach",self.p.failure)
        self.assertTrue(any("field/documentAttach" in row.text for row in self.p.live_diagnostics()))

    def test_no_unsafe_method_fallback(self):
        with patch.object(Cell,"getDeclaredMethods",return_value=[
            Method("drawOverlays",["android.graphics.Canvas"]),
            Method("onDraw",["android.graphics.Canvas","int"]),
        ]):
            self.load_without()
        self.assertFalse(self.p.active)
        self.assertIn("method/onDraw(Canvas)",self.p.failure)

    def test_old_hook_param_without_extras_works(self):
        cnv = Canvas()
        minimal=PlainParam(self.cell, cnv)
        self.p.handle.before_hooked_method(minimal)
        self.p.handle.after_hooked_method(minimal)
        self.assertTrue(self.p.badge_drawn)
        self.assertIn("1:29 · 300 B",[e[1] for e in cnv.events if e[0]=="text"])

    def test_foreign_native_thread_delivers_both_callbacks_and_draws(self):
        # Two independent Python entries on one foreign thread, like JNI.
        if sys.platform != "linux" or shutil.which("cc") is None:
            self.skipTest("requires a POSIX native thread and C compiler")
        with tempfile.TemporaryDirectory() as tmp:
            lib = str(Path(tmp) / "draw_bridge.so")
            subprocess.run(
                ["cc", "-x", "c", "-shared", "-fPIC", "-pthread", "-o", lib, "-"],
                input=b"""
                #include <pthread.h>
                typedef void (*Callback)(int);
                static void *worker(void *arg) {
                    Callback callback = *(Callback *) arg;
                    callback(0);
                    callback(1);
                    return 0;
                }
                int draw(Callback callback) {
                    pthread_t thread;
                    int error = pthread_create(&thread, 0, worker, &callback);
                    return error ? error : pthread_join(thread, 0);
                }
                """,
                capture_output=True, check=True,
            )
            bridge = ctypes.CDLL(lib)
            callback_type = ctypes.CFUNCTYPE(None, ctypes.c_int)
            bridge.draw.argtypes = [callback_type]
            bridge.draw.restype = ctypes.c_int
            param = Param(self.cell, Canvas())
            self.cell.animatingDrawVideoImageButton = 1
            ids, errors = [], []

            @callback_type
            def draw(stage):
                ids.append(get_native_id())
                try:
                    if stage == 0:
                        self.p.handle.before_hooked_method(param)
                        # Native draw has consumed the last frame reserving the corner.
                        self.cell.animatingDrawVideoImageButton = 0
                    else:
                        self.p.handle.after_hooked_method(param)
                except Exception as exc:
                    errors.append(exc)

            self.assertEqual(bridge.draw(draw), 0)
            self.assertEqual(len(ids), 2)
            self.assertEqual(ids[0], ids[1])
            self.assertNotEqual(ids[0], get_native_id())
            self.assertEqual(errors, [])
            self.assertTrue(self.p.video_seen)
            labels = [e[1] for e in param.args[0].events if e[0] == "text"]
            rows = [row.text for row in self.p.live_diagnostics()]
            self.assertEqual(labels, ["1:29 · 300 B"], rows)
            rect = next(e[1] for e in param.args[0].events if e[0] == "rounded")
            self.assertGreaterEqual(rect[0], 7 + 36)
            self.assertIn("label-drawn: 1", rows)


    def test_nested_callbacks_do_not_clear_outer_animation_guard(self):
        self.cell.animatingDrawVideoImageButton=1
        outer=PlainParam(self.cell, Canvas())
        self.p.handle.before_hooked_method(outer)
        self.cell.animatingDrawVideoImageButton=0
        inner=PlainParam(self.cell, Canvas())
        self.p.handle.before_hooked_method(inner)
        self.p.handle.after_hooked_method(inner)
        self.p.handle.after_hooked_method(outer)
        self.assertTrue(inner.args[0].events)
        outer_rect = next(e[1] for e in outer.args[0].events if e[0] == 'rounded')
        self.assertGreaterEqual(outer_rect[0],7+36)

    def test_separate_python_wrappers_match_one_java_invocation(self):
        class Wrapper(PlainParam):
            def __init__(self, java_object, cell, canvas):
                super().__init__(cell, canvas)
                self.java_object = java_object
            def equals(self, other):
                return self.java_object is other.java_object
        java_object, canvas = object(), Canvas()
        self.cell.animatingDrawVideoImageButton = 1
        self.p.handle.before_hooked_method(Wrapper(java_object, self.cell, canvas))
        self.cell.animatingDrawVideoImageButton = 0
        self.p.handle.after_hooked_method(Wrapper(java_object, self.cell, canvas))
        self.assertEqual(self.p.reasons, {"label-drawn": 1})
        rect = next(e[1] for e in canvas.events if e[0] == "rounded")
        self.assertGreaterEqual(rect[0], 7 + 36)
        self.assertFalse(self.p.pending)

    def test_unknown_start_coverage_is_reported_and_not_drawn(self):
        self.cell.animatingDrawVideoImageButtonProgress = math.nan
        self.assertEqual(self.labels(lambda: setattr(self.cell, "animatingDrawVideoImageButtonProgress", 0)), [])
        self.assertEqual(self.p.reasons, {"unknown-native-layout": 1})
        self.assertFalse(self.p.pending)
        self.assertEqual(self.labels(), ["1:29 · 300 B"])

    def test_missing_album_position_mask_does_not_block_standalone_video(self):
        self.p.full_mask = None
        self.cell.position = Box(flags=3)
        self.assertEqual(self.labels(), [])
        self.assertEqual(self.p.reasons, {"unknown-native-layout": 1})
        self.cell.position = None
        self.assertEqual(self.labels(), ["1:29 · 300 B"])

    def test_other_after_callback_can_neither_draw_nor_take_pending_snapshot(self):
        first, second = PlainParam(self.cell, Canvas()), PlainParam(self.cell, Canvas())
        with patch.object(self.p.system, "identityHashCode", return_value=7):
            self.p.handle.before_hooked_method(first)
            self.p.handle.after_hooked_method(second)
            self.assertEqual(self.p.reasons, {"unpaired-video-callback": 1})
            self.assertFalse(second.args[0].events)
            self.assertEqual(len(self.p.pending), 1)
            self.p.handle.after_hooked_method(first)
            self.assertTrue(first.args[0].events)
            self.assertFalse(self.p.pending)

    def test_pending_is_bounded_and_cleared_on_unload(self):
        frames = [PlainParam(self.cell, Canvas()) for _ in range(cover.FRAME_LIMIT + 2)]
        for param in frames:
            self.p.handle.before_hooked_method(param)
        self.assertEqual(len(self.p.pending), cover.FRAME_LIMIT)
        handle = self.p.handle
        self.p.on_plugin_unload()
        self.assertFalse(self.p.pending)
        handle.after_hooked_method(frames[-1])
        self.assertFalse(frames[-1].args[0].events)


    def test_runtime_diagnostic_reports_stage_not_exception_content(self):
        self.frame(error=True)
        self.assertIn("draw/theme and canvas", self.p.failure)
        self.assertIn("RuntimeError", self.p.failure)
        self.assertNotIn("mock canvas error", self.p.failure)

    def test_one_framework_hook_does_not_rely_on_inner_overlay(self):
        self.assertEqual(len(self.p.handles), 1)
        self.assertEqual(cover.find_cell_draw(Cell).getName(), "onDraw")
        self.assertEqual(self.labels(), ["1:29 · 300 B"])

    def test_diagnostics_live_subpage_ignores_settings_cache(self):
        settings_snapshot = self.p.create_settings()
        read_diagnostics = settings_snapshot[1].create_sub_fragment
        self.assertIn("no draw callback yet", read_diagnostics()[0].text)
        self.cell.imageDrawn = False
        self.assertEqual(self.labels(), [])
        self.assertIn("no label added yet", read_diagnostics()[0].text)
        self.assertIn("native-image-or-selection", read_diagnostics()[1].text)
        self.cell.imageDrawn = True
        self.assertEqual(self.labels(), ["1:29 · 300 B"])
        self.assertIn("Supplemental label drawn", read_diagnostics()[0].text)

    def test_native_frame_must_have_rendered_media(self):
        for name, value in (("imageDrawn", False), ("alphaInternal", 0.5)):
            with patch.object(self.cell, name, value):
                self.assertEqual(self.frame(), [])
        with patch.object(self.cell.transition, "animateBackgroundBoundsInner", True):
            self.assertEqual(self.frame(), [])
        with patch.object(self.cell.transition, "messageEntering", True):
            self.assertEqual(self.frame(), [])
        self.assertEqual(self.labels(), ["1:29 · 300 B"])

    def test_deleted_archive_is_not_augmented(self):
        self.cell.message.deleted = True
        self.assertEqual(self.frame(), [])

    def test_attached_geometry_remains_in_cell(self):
        with patch.object(self.cell.photo, "getImageY", return_value=1000):
            self.assertEqual(self.frame(), [])

    def test_combined_timer_layout_respects_rendered_width(self):
        self.assertEqual(cover.choose_label("1:29","300 B",False,24,len6),("1:29",24))
        self.assertIsNone(cover.choose_label("1:29","300 B",True,24,len6))

def len6(text): return len(text)*6

if __name__ == "__main__": main(verbosity=2)

