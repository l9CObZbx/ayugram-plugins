from pathlib import Path
import runpy
import sys
import unittest
from types import SimpleNamespace as Obj
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
peers = {}
classes = {
    "org.telegram.messenger.MessagesController": Obj(
        getInstance=lambda account: Obj(getChat=lambda key: peers.get((account, key)))),
    "java.lang.Integer": Obj(valueOf=int),
    "java.lang.Boolean": Obj(FALSE=False, TRUE=True),
    "java.lang.ref.WeakReference": lambda view: Obj(get=lambda: view),
}
with patch.dict(sys.modules, {
    "android_utils": Obj(run_on_ui_thread=lambda task: task()),
    "base_plugin": Obj(BasePlugin=object, MethodHook=object),
    "java": Obj(jclass=classes.get),
    "java.lang": Obj(Long=int),
}):
    mod = runpy.run_path(str(root / "plugins/ayu_forward_guard.plugin"))


class Column(list):
    size = list.__len__
    valueAt = get = list.__getitem__

    def subList(self, start, end):
        return Obj(clear=lambda: self.__delitem__(slice(start, end)))


def msg(peer=0, **flags):
    return Obj(currentAccount=1, getChatId=lambda: peer, messageOwner=Obj(**flags))


class ForwardTests(unittest.TestCase):
    def setUp(self):
        peers.clear()
        self.guard = mod["ForwardGuard"]()
        self.guard.ids = {}
        self.guard.field = getattr
        self.guard.hidden = []
        self.chat = Obj(OPTION_FORWARD=2, OPTION_SAVE_MESSAGE=200, selectedObjectGroup=None,
                        selectedObject=msg(), selectedMessagesIds=[Column(), Column()])
        self.results = []

    def test_flags_and_accounts(self):
        check = mod["restricted"]
        self.assertFalse(check(msg()))
        self.assertTrue(check(msg(noforwards=True)))
        self.assertTrue(check(msg(ayuNoforwards=True, noforwards=False)))
        peers[2, 9] = Obj(ayuNoforwards=True)
        self.assertFalse(check(msg(9)))
        peers[1, 9] = Obj(migrated_to=Obj(channel_id=10))
        peers[1, 10] = Obj(noforwards=True)
        self.assertTrue(check(msg(9)))
        peers[1, 9] = Obj(ayuNoforwards=True)
        self.assertTrue(check(msg(9)))

    def test_album_menu_keeps_gallery_and_link(self):
        self.chat.selectedObjectGroup = Obj(messages=Column([msg(), msg(ayuNoforwards=True)]))
        columns = [Column([11, 22, 33, 44]), Column(["link", "forward", "gallery", "save"]),
                   Column([10, 2, 30, 200])]
        self.guard.filter_menu(Obj(thisObject=self.chat, args=[msg(), *columns]))
        self.assertEqual(columns, [[11, 33], ["link", "gallery"], [10, 30]])

    def test_send_and_option(self):
        batch = Column([msg()])
        param = Obj(thisObject=self.chat, args=[batch], setResult=self.results.append)
        self.guard.send(param)
        self.assertEqual(self.results, [])
        batch.append(msg(ayuNoforwards=True))
        with patch.dict(sys.modules, {"ui.bulletin": None}):
            self.guard.send(param)
        self.assertEqual(self.results, [0])
        self.assertEqual(len(batch), 2)
        self.chat.selectedObject = batch[1]
        for option in (2, 200, 30):
            param.args = [option]
            self.guard.option(param)
        self.assertEqual(self.results, [0, None, None])

    def test_mixed_selection_and_restore(self):
        view = Obj(state=0)
        view.equals = lambda other: other is view
        view.getVisibility = lambda: view.state
        view.setVisibility = lambda state: setattr(view, "state", state)
        self.chat.getActionBar = lambda: Obj(getActionMode=lambda: Obj(getItem=lambda _: view))
        self.chat.forward = 11
        self.chat.forwardButton = None
        self.guard.fields = {}
        a, b = self.chat.selectedMessagesIds
        a.append(msg())
        b.append(msg(noforwards=True))
        param = Obj(thisObject=self.chat, setResult=self.results.append)
        self.guard.selection(param)
        self.assertEqual(view.state, 8)
        self.guard.open_forward(param)
        b.clear()
        self.guard.selection(param)
        self.guard.open_forward(param)
        self.assertEqual(view.state, 0)
        self.assertEqual(self.results, [None])

    def test_tap_menu_boxed_ids_without_static_fields(self):
        # The release build may lack both constant fields and the bottom bar.
        def boxed(code):
            return Obj(intValue=lambda: code)
        self.chat.getCurrentChat = lambda: Obj(ayuNoforwards=True)
        options = Column([boxed(2), boxed(30), boxed(200)])
        labels = Column(["forward", "gallery", "save"])
        icons = Column([1, 2, 3])
        param = Obj(thisObject=self.chat, args=[None, icons, labels, options],
                    setResult=self.results.append)
        self.guard.filter_menu(param)
        self.assertEqual((icons, labels), ([2], ["gallery"]))
        self.assertEqual(options[0].intValue(), 30)
        param.args = [boxed(2)]
        self.guard.option(param)
        self.guard.long_option(param)
        self.guard.context_forward(param)
        self.assertEqual(self.results, [None, True, True])

    def test_popup_fallback_and_normal_chat(self):
        def row(label):
            item = Obj(visible=0, enabled=True)
            item.getTextView = lambda: Obj(getText=lambda: label)
            item.setVisibility = lambda value: setattr(item, "visible", value)
            item.setEnabled = lambda value: setattr(item, "enabled", value)
            return item
        rows = [row("转发"), row("保存到相册"), row("复制链接")]
        self.chat.scrimPopupWindowItems = rows
        param = Obj(thisObject=self.chat, args=[2], setResult=self.results.append)
        with patch.dict(classes, {
            mod["CORE"] + "R$string": Obj(Forward=1, Save=2),
            mod["CORE"] + "LocaleController": Obj(getString=lambda key: {1: "转发", 2: "保存"}[key])
        }):
            self.guard.menu(param)
            self.guard.context_forward(param)
            self.guard.option(param)
            self.assertEqual(self.results, [])
            self.assertTrue(rows[0].enabled)
            self.chat.selectedObject = msg(ayuNoforwards=True)
            self.guard.menu(param)
            self.assertEqual([(r.visible, r.enabled) for r in rows],
                             [(8, False), (0, True), (0, True)])
