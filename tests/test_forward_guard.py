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
        self.guard.forward_icon = None
        self.guard.menu_labels = set()
        self.guard.field = getattr
        self.chat = Obj(scrimPopupWindow=None, OPTION_FORWARD=2, OPTION_SAVE_MESSAGE=200, selectedObjectGroup=None,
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

    def test_album_blocks_forward_only(self):
        self.chat.selectedObjectGroup = Obj(messages=Column([msg(), msg(ayuNoforwards=True)]))
        for code in (2, 30, 200):
            self.guard.option(Obj(thisObject=self.chat, args=[code], setResult=self.results.append))
        self.assertEqual(self.results, [None, None])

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
        a, b = self.chat.selectedMessagesIds
        a.append(msg())
        b.append(msg(noforwards=True))
        param = Obj(thisObject=self.chat, setResult=self.results.append)
        self.guard.permission(Obj(thisObject=b[0], setResult=self.results.append))
        self.guard.open_forward(param)
        b.clear()
        self.guard.open_forward(param)
        self.guard.permission(Obj(thisObject=a[0], setResult=self.results.append))
        self.assertEqual(self.results, [False, None])

    def test_tap_menu_boxed_ids_without_static_fields(self):
        # The release build may lack both constant fields and the bottom bar.
        def boxed(code):
            return Obj(intValue=lambda: code)
        self.chat.getCurrentChat = lambda: Obj(ayuNoforwards=True)
        param = Obj(thisObject=self.chat, args=[boxed(2)], setResult=self.results.append)
        self.guard.option(param)
        self.guard.long_option(param)
        self.guard.context_forward(param)
        self.assertEqual(self.results, [None, True, True])

    def test_popup_fallback_and_normal_chat(self):
        def row(label):
            item = Obj(alpha=1, enabled=True)
            item.getTextView = lambda: Obj(getText=lambda: label)
            item.setAlpha = lambda value: setattr(item, "alpha", value)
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
            self.assertEqual([(r.alpha, r.enabled) for r in rows],
                             [(0.5, False), (1, True), (1, True)])

    def test_quick_action_keeps_layout_and_only_dims_forward(self):
        def button(icon):
            item = Obj(alpha=1, enabled=True, getTag=lambda: Obj(icon=icon))
            item.setEnabled = lambda v: setattr(item, "enabled", v)
            item.setAlpha = lambda v: setattr(item, "alpha", v)
            return item
        items = [button(21), button(83), button(42)]
        root = Obj(getTag=lambda: None, getChildAt=items.__getitem__, getChildCount=items.__len__)
        self.guard.dim_shortcut(root, 83)
        self.assertEqual([(r.alpha, r.enabled) for r in items],
                         [(1, True), (0.5, False), (1, True)])

    def test_popup_animation_reads_action_item_after_button_is_disabled(self):
        def button(icon):
            tag = Obj(icon=icon, enabled=True)
            item = Obj(alpha=0, enabled=True, getTag=lambda: tag)
            item.setEnabled = lambda v: setattr(item, "enabled", v)
            item.setAlpha = lambda v: setattr(item, "alpha", v)
            item.animate_in = lambda: item.setAlpha(1 if tag.enabled else 0.5)
            return item

        buttons = [button(17), button(99)]
        root = Obj(getTag=lambda: None, getChildAt=buttons.__getitem__, getChildCount=buttons.__len__)
        self.chat.scrimPopupWindow = Obj(getContentView=lambda: root)
        self.chat.scrimPopupWindowItems = []
        self.chat.selectedObject = msg(ayuNoforwards=True)
        # No R$string or R$drawable class. Use the live menu's resource IDs.
        param = Obj(thisObject=self.chat, args=[self.chat.selectedObject,
                    Column([17, 99]), Column(["复制链接", "转发"]), Column([30, 2])])
        self.guard.menu_resources(param)
        self.guard.menu(param)
        for item in buttons:
            item.animate_in()
        self.assertEqual([(v.enabled, v.alpha) for v in buttons], [(True, 1), (False, 0.5)])
        self.assertEqual(self.guard.menu_labels, {"转发"})
        self.chat.selectedObject = msg()
        buttons[1] = button(99)
        self.guard.menu(param)
        buttons[1].animate_in()
        self.assertEqual((buttons[1].enabled, buttons[1].alpha), (True, 1))
