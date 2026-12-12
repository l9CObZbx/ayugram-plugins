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
        p.get_setting = lambda key, default: default
        p.active, p.epoch, p.busy, p.views, p._selection = True, object(), False, [], None
        p._t, p._dp = lambda en, zh: en, int
        p.classes = dict(Mark=NS(msg_media=1), Theme=Mock())
        p._label = lambda *args, **kwargs: Widget()
        p._thumbnail = lambda *args: Widget()
        ctx, chat, menu, action = Mock(), Mock(), Mock(), Mock()
        ctx.getResources.return_value.getConfiguration.return_value.screenHeightDp = 800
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
        with patch.multiple(m, View=Widget, LinearLayout=Widget, ScrollView=Widget, DragEvent=event,
                            jclass=lambda name: Widget, OnClickListener=lambda fn: fn,
                            OnLongClickListener=lambda fn: fn, run_on_ui_thread=lambda fn, *_: fn(),
                            Build=NS(VERSION=NS(SDK_INT=23)), ClipData=Mock(),
                            WeakReference=lambda value: NS(get=lambda: value)):
            p._after_selection(chat)
            action.setOnClickListener.call_args.args[0](action)
            p._alert.assert_not_called()
            wrap = builder.set_view.call_args.args[0]
            _, scroll = wrap.children
            listing, = scroll.children
            layout = listing.addOnLayoutChangeListener.call_args.args[0]
            layout.onLayoutChange(listing, 0, 0, 320, 500, 0, 0, 0, 0)
            first_grid, second_grid = listing.children[1], listing.children[3]
            cells = first_grid.children[:-1]
            self.assertEqual([c.params.topMargin for c in cells], [0]*4 + [80]*4 + [160]*2)
            self.assertEqual([c.params.leftMargin for c in cells[:4]], [0, 80, 160, 240])
            self.assertTrue(all(c.params.args == (77, 77, 51) for c in cells))
            source = cells[0]
            source.setOnClickListener.call_args.args[0](source)
            self.assertEqual(builder.set_items.call_args.args[0], ["Move / split…", "Remove"])
            listener = scroll.setOnDragListener.call_args.args[0]
            scroll.getScrollY.return_value = 20
            scroll.getHeight.return_value = 440
            listing.getHeight.return_value = 500
            for view, top in zip(listing.children, (0, 30, 270, 300, 380, 410)):
                view.getTop.return_value = top

            def drag(action, x=0, y=0):
                return listener.onDrag(scroll, NS(getAction=lambda: action, getX=lambda: x, getY=lambda: y))

            start = source.setOnLongClickListener.call_args.args[0]
            self.assertTrue(start(source))
            for x, y, marker_x in ((5, 257, 0), (34, 310, 0), (45, 310, 80), (305, 310, 80)):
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
            share = builder.set_positive_button.call_args_list[0].args[1]
            share()
            plan = p._destinations.call_args.args[2]
            self.assertEqual(plan, ((entries[1], entries[0], *entries[2:10]), (entries[10],)))
            # Non-drag path: tap → Move / split → New group.
            first = listing.children[1].children[0]
            first.setOnClickListener.call_args.args[0](first)
            builder.set_items.call_args.args[1](None, 0)
            labels, pick = builder.set_items.call_args.args
            self.assertEqual(labels[-1], "New group")
            pick(None, len(labels) - 1)
            share()
            self.assertEqual(p._destinations.call_args.args[2], (plan[0][1:], plan[1], (entries[1],)))
            # Bulk regroup remains available from More, without altering media order.
            more = wrap.children[0].children[1]
            more.setOnClickListener.call_args.args[0](more)
            actions, pick = builder.set_items.call_args.args
            pick(None, actions.index("Regroup by size"))
            sizes, pick = builder.set_items.call_args.args
            pick(None, sizes.index("5"))
            share()
            regrouped = p._destinations.call_args.args[2]
            self.assertEqual(tuple(map(len, regrouped)), (5, 5, 1))
            self.assertEqual(tuple(e for group in regrouped for e in group),
                             (*plan[0][1:], *plan[1], entries[1]))
            # Commit across groups into an unused final-row slot on modern Android.
            m.Build.VERSION.SDK_INT = 24
            for view, top in zip(listing.children, (0, 30, 190, 220, 380, 410, 490, 520)):
                view.getTop.return_value = top
            cross = listing.children[1].children[1]
            self.assertTrue(cross.setOnLongClickListener.call_args.args[0](cross))
            cross.startDragAndDrop.assert_called_once()
            drag(2, 285, 325)
            marker = listing.children[3].children[-1]
            marker.setTranslationX.assert_called_with(80.0)
            marker.setTranslationY.assert_called_with(80.0)
            self.assertTrue(drag(3, 285, 325))
            share()
            self.assertEqual(p._destinations.call_args.args[2],
                             ((regrouped[0][0], *regrouped[0][2:]),
                              (*regrouped[1], regrouped[0][1]), regrouped[2]))
            attachment = wrap.addOnAttachStateChangeListener.call_args.args[0]
            attachment.onViewDetachedFromWindow(wrap)
            self.assertFalse(start(source))
            self.assertEqual(listing.children, [])
