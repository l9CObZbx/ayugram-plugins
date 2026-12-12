"""Tap the installed selection action, edit its native view doubles, then capture Share."""
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

from test_media_organizer import item
import test_organizer_sdk_import as sdk


class Widget:
    def __init__(self, *args):
        self.children = []
        self.params = None

    def __getattr__(self, name):
        method = Mock()
        setattr(self, name, method)
        return method

    def addView(self, child, params=None):
        self.children.append(child)
        child.params = params

    def removeAllViews(self):
        self.children.clear()

    def getLayoutParams(self):
        return self.params

    def setLayoutParams(self, params):
        self.params = params

    def getPaddingLeft(self):
        return 0

    getPaddingRight = getPaddingLeft

    @staticmethod
    def LayoutParams(*args):
        return Mock(args=args)


class GridEntryTest(unittest.TestCase):
    def test_selection_toolbar_grid_drag_and_share(self):
        m, _ = sdk.OrganizerSDKImportTest().load([])
        p = m.MediaOrganizer()
        p.dialogs = []
        p.get_setting = lambda key, default: default
        p.active, p.epoch, p.busy, p.views, p._selection = True, object(), False, [], None
        p._t, p._dp = lambda en, zh: en, int
        p.classes = dict(Mark=NS(msg_media=1), Theme=Mock())
        p._label = lambda *args, **kwargs: Widget()
        p._thumbnail = lambda *args: Widget()
        ctx, chat, menu, action = Mock(), Mock(), Mock(), Mock()
        ctx.getResources.return_value.getConfiguration.return_value = NS(screenHeightDp=800, fontScale=1.0)
        chat.getParentActivity.return_value = ctx
        menu.getItem.return_value = None
        menu.addItem.return_value = action
        p._menu = lambda _: menu
        p._ordinary = lambda _: True
        p._scope = lambda _: (2, None)
        entries = [item(i, source_group=3 if i < 10 else 0) for i in range(11)]
        selected = NS(size=lambda: 11, valueAt=entries.__getitem__, keyAt=lambda i: i)
        p._selection_maps = lambda _: [selected]
        p._entry = lambda chat, ctl, msg, reasons: msg
        p._destinations, p._alert, p._log = Mock(), Mock(), Mock()
        builder = Mock()
        p._builder, p._shown = lambda _: builder, Mock()
        Widget.VISIBLE, Widget.GONE, Widget.INVISIBLE, Widget.LAYOUT_DIRECTION_LTR = 0, 8, 4, 0
        Widget.DragShadowBuilder = staticmethod(lambda v: v)
        event = NS(ACTION_DROP=3, ACTION_DRAG_ENDED=4, ACTION_DRAG_LOCATION=2, ACTION_DRAG_EXITED=6)
        sheet = Widget()
        def lookup(name):
            if name == "android.window.OnBackInvokedDispatcher":
                return NS(PRIORITY_OVERLAY=1000000)
            if name.endswith(".BottomSheet"):
                return lambda *a: sheet
            return Widget

        def click(view):
            view.setOnClickListener.call_args.args[0](view)

        def touch(tile, code, x):
            event = NS(getActionMasked=lambda: code, getRawX=lambda: x, getRawY=lambda: 50)
            return tile.setOnTouchListener.call_args.args[0].onTouch(tile, event)

        def start(tile):
            tile.performClick.side_effect = lambda: click(tile)
            if not touch(tile, 0, 0):
                return False
            return touch(tile, 2, 15)

        with patch.multiple(m, View=Widget, LinearLayout=Widget, ScrollView=Widget, DragEvent=event,
                            jclass=lookup, OnClickListener=lambda fn: fn, dynamic_proxy=lambda _: object,
                            run_on_ui_thread=lambda fn, *_: fn(),
                            Build=NS(VERSION=NS(SDK_INT=23)), ClipData=Mock(),
                            WeakReference=lambda value: NS(get=lambda: value)):
            p._after_selection(chat)
            action.setOnClickListener.call_args.args[0](action)
            p._alert.assert_not_called()
            sheet.show.assert_called_once()
            sheet.setCanDismissWithSwipe.assert_called_once_with(True)
            root = sheet.setCustomView.call_args.args[0]
            wrap, = root.children
            _, bar, info, scroll, footer = wrap.children
            _, undo, more, close = bar.children
            listing, = scroll.children
            layout = listing.addOnLayoutChangeListener.call_args.args[0]
            layout.onLayoutChange(listing, 0, 0, 320, 500, 0, 0, 0, 0)
            first_grid, second_grid = listing.children[1], listing.children[3]
            cells = first_grid.children[:-1]
            self.assertEqual([c.params.topMargin for c in cells], [0]*4 + [80]*4 + [160]*2)
            self.assertEqual([c.params.leftMargin for c in cells[:4]], [0, 80, 160, 240])
            self.assertTrue(all(c.params.args == (77, 77, 51) for c in cells))
            source = cells[0]
            source.performClick.side_effect = lambda: click(source)
            touch(source, 0, 1)
            touch(source, 2, 3)
            touch(source, 1, 3)
            source.startDrag.assert_not_called()
            source.setSelected.assert_called_with(True)
            self.assertEqual([v.params.args[1] for v in (bar, info, footer)], [48, 26, 68])
            listing.children[-2].setVisibility.assert_called_with(Widget.INVISIBLE)
            listing.children[0].children[1].setVisibility.assert_called_with(Widget.INVISIBLE)
            key = sheet.setOnKeyListener.call_args.args[0]
            released = NS(getAction=lambda: 1, isCanceled=lambda: False)
            self.assertFalse(key.onKey(sheet, 24, released))
            self.assertTrue(key.onKey(sheet, 4, NS(getAction=lambda: 0)))
            self.assertTrue(key.onKey(sheet, 4, NS(getAction=lambda: 1, isCanceled=lambda: True)))
            source.setSelected.assert_called_with(True)
            self.assertTrue(key.onKey(sheet, 4, released))
            source.setSelected.assert_called_with(False)
            sheet.setOnKeyListener.assert_called_with(None)
            sheet.dismiss.assert_not_called()
            m.Build.VERSION.SDK_INT = 36
            click(source)
            click(cells[1])
            dispatcher = sheet.getOnBackInvokedDispatcher.return_value
            priority, gesture = dispatcher.registerOnBackInvokedCallback.call_args.args
            self.assertEqual(priority, 1000000)
            click(footer.children[0])
            self.assertEqual(len(footer.children), 1)
            gesture.onBackInvoked()
            self.assertEqual(len(footer.children), 3)
            source.setSelected.assert_called_with(True)
            dispatcher.unregisterOnBackInvokedCallback.assert_not_called()
            gesture.onBackInvoked()
            sheet.dismiss.assert_not_called()
            dispatcher.unregisterOnBackInvokedCallback.assert_called_once_with(gesture)
            sheet.setOnKeyListener.assert_called_with(None)
            source.setSelected.assert_called_with(False)
            listing.children[-2].setVisibility.assert_called_with(Widget.VISIBLE)
            self.assertIs(listing.children[1].children[0], source)
            self.assertEqual([v.params.args[1] for v in (bar, info, footer)], [48, 26, 68])
            m.Build.VERSION.SDK_INT = 23
            click(source)
            click(cells[1])
            self.assertEqual(len(footer.children), 3)
            self.assertFalse(touch(cells[1], 0, 1))
            click(footer.children[0])
            click(second_grid.children[0])
            self.assertEqual([len(g.children)-1 for g in listing.children[1::2]], [8, 3, 0])
            click(undo)
            self.assertEqual([len(g.children)-1 for g in listing.children[1::2]], [10, 1, 0])
            for grid in listing.children[1:4:2]:
                for tile in grid.children[:-1]:
                    click(tile)
            click(footer.children[2])
            self.assertEqual(len(listing.children), 2)
            footer.children[-1].setEnabled.assert_called_with(False)
            click(footer.children[-1])
            sheet.dismiss.assert_not_called()
            click(undo)
            first_grid, second_grid = listing.children[1], listing.children[3]
            cells = first_grid.children[:-1]
            source = cells[0]
            other = second_grid.children[0]
            self.assertTrue(start(other))
            first_grid.setAlpha.assert_called_with(0.32)
            scroll.setOnDragListener.call_args.args[0].onDrag(scroll, NS(getAction=lambda: 4))
            first_grid.setAlpha.assert_called_with(1.0)
            touch(source, 0, 2)
            touch(source, 3, 2)
            source.performClick.assert_not_called()
            listener = scroll.setOnDragListener.call_args.args[0]
            scroll.getScrollY.return_value = 20
            scroll.getHeight.return_value = 440
            listing.getHeight.return_value = 500
            for view, top in zip(listing.children, (0, 30, 270, 300, 380, 410)):
                view.getTop.return_value = top

            def drag(action, x=0, y=0):
                return listener.onDrag(scroll, NS(getAction=lambda: action, getX=lambda: x, getY=lambda: y))

            self.assertTrue(start(source))
            for x, y, marker_x in ((5, 269, 0), (34, 310, 0), (45, 310, 80), (305, 310, 80)):
                self.assertTrue(drag(2, x, y))
                second_grid.children[-1].setTranslationX.assert_called_with(float(marker_x))
                second_grid.children[-1].setVisibility.assert_called_with(Widget.VISIBLE)
                self.assertIs(listing.children[1].children[0], source)
            drag(6)
            second_grid.children[-1].setVisibility.assert_called_with(Widget.INVISIBLE)
            source.setAlpha.assert_called_with(1.0)
            self.assertFalse(drag(3, 322, 310))
            self.assertTrue(start(source))
            drag(2, 121, 45)
            first_grid.children[-1].setTranslationX.assert_called_with(80.0)
            cells[1].animate.return_value.translationX.assert_called_with(-80.0)
            drag(4)
            self.assertIs(first_grid.children[0], source)
            self.assertTrue(start(source))
            drag(2, 121, 45)
            self.assertTrue(drag(3, 121, 45))
            self.assertEqual(source.startDrag.call_count, 3)
            p._destinations.assert_not_called()
            plan = ((entries[1], entries[0], *entries[2:10]), (entries[10],))
            first = listing.children[1].children[0]
            click(first)
            click(footer.children[1])
            self.assertEqual([len(g.children)-1 for g in listing.children[1::2]], [9, 1, 1, 0])
            click(listing.children[1].children[0])
            click(footer.children[2])
            self.assertEqual(len(listing.children[1].children), 9)
            click(undo)
            click(more)
            actions, pick = builder.set_items.call_args.args
            pick(None, actions.index("Regroup by size"))
            sizes, pick = builder.set_items.call_args.args
            pick(None, sizes.index("5"))
            ordered = (*plan[0][1:], *plan[1], entries[1])
            regrouped = (ordered[:5], ordered[5:10], ordered[10:])
            self.assertEqual([len(g.children)-1 for g in listing.children[1::2]], [5, 5, 1, 0])
            click(listing.children[0].children[1])
            actions, pick = builder.set_items.call_args.args
            pick(None, actions.index("Merge with next group"))
            self.assertEqual([len(g.children)-1 for g in listing.children[1::2]], [10, 1, 0])
            click(undo)
            click(more)
            actions, pick = builder.set_items.call_args.args
            pick(None, actions.index("Reset all"))
            self.assertEqual([len(g.children)-1 for g in listing.children[1::2]], [10, 1, 0])
            click(undo)
            # Commit across groups into an unused final-row slot on modern Android.
            m.Build.VERSION.SDK_INT = 24
            for view, top in zip(listing.children, (0, 30, 190, 220, 380, 410, 490, 520)):
                view.getTop.return_value = top
            cross = listing.children[1].children[1]
            self.assertTrue(start(cross))
            cross.startDragAndDrop.assert_called_once()
            drag(2, 285, 325)
            marker = listing.children[3].children[-1]
            marker.setTranslationX.assert_called_with(80.0)
            marker.setTranslationY.assert_called_with(80.0)
            self.assertTrue(drag(3, 285, 325))
            click(footer.children[-1])
            sheet.dismiss.assert_called_once()
            p._destinations.assert_not_called()
            attachment = wrap.addOnAttachStateChangeListener.call_args.args[0]
            attachment.onViewDetachedFromWindow(wrap)
            p._destinations.assert_called_once()
            self.assertEqual(p._destinations.call_args.args[2],
                             ((regrouped[0][0], *regrouped[0][2:]),
                              (*regrouped[1], regrouped[0][1]), regrouped[2]))
            self.assertFalse(start(source))
            self.assertEqual(listing.children, [])
            attachment.onViewDetachedFromWindow(wrap)
            p._destinations.assert_called_once()
            p._destinations.reset_mock()
            p._editor(chat, 2, entries, 0)
            reopened = sheet.setCustomView.call_args.args[0].children[0]
            click(reopened.children[-1].children[0])
            reopened.addOnAttachStateChangeListener.call_args.args[0].onViewDetachedFromWindow(reopened)
            p._destinations.assert_not_called()

            # A swipe-down dismissal during selection must release the gesture callback.
            m.Build.VERSION.SDK_INT = 36
            p._editor(chat, 2, entries, 0)
            reopened = sheet.setCustomView.call_args.args[0].children[0]
            grid_list = reopened.children[3].children[0]
            grid_list.addOnLayoutChangeListener.call_args.args[0].onLayoutChange(
                grid_list, 0, 0, 320, 500, 0, 0, 0, 0)
            click(grid_list.children[1].children[0])
            pending = dispatcher.registerOnBackInvokedCallback.call_args.args[1]
            reopened.addOnAttachStateChangeListener.call_args.args[0].onViewDetachedFromWindow(reopened)
            dispatcher.unregisterOnBackInvokedCallback.assert_called_with(pending)
            sheet.setOnKeyListener.assert_called_with(None)
            pending.onBackInvoked()
            p._destinations.assert_not_called()
