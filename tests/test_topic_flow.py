"""Drive the native picker delegate through confirmation and inspect unsent TL packets."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import test_organizer_sdk_import as sdk


class Vector(list):
    add = list.append
    get = list.__getitem__
    size = list.__len__


class TopicFlowTest(unittest.TestCase):
    def flow(self, topic, modern=True, forum=True, change=None, before=None, retry=False, outcome="success"):
        module, _ = sdk.OrganizerSDKImportTest().load([])
        p = module.MediaOrganizer()
        p.active, p.busy, p.epoch, p.pickers = True, False, object(), []
        p._t = lambda en, zh: en
        p._alert, p._success_notice, p._clear_sent_selection = Mock(), Mock(), Mock()
        p._log = Mock()
        screen = lambda: NS(getCurrentAccount=lambda: 2, getParentActivity=object)
        chat, picker, topics = screen(), screen(), screen()
        stack = Vector([chat])
        layout = NS(getFragmentStack=lambda: stack, getLastFragment=lambda: stack[-1],
                    getBackgroundFragment=lambda: stack[-2])
        chat.presentFragment = Mock(side_effect=lambda fragment: stack.append(fragment) or True)
        for f in (chat, picker, topics):
            f.getParentLayout = lambda: layout
            f.finishFragment = lambda animated: stack.pop() and True
        picker.removeSelfFromStack = lambda: stack.remove(picker)
        p.stack = stack
        picker.setDelegate = Mock()
        args, builder = Mock(), Mock()
        p._builder, p._shown = Mock(return_value=builder), Mock()
        group = NS(title="My group", min=False, restricted=False, migrated_to=None,
                   megagroup=True, slowmode_enabled=False, send_paid_messages_stars=0)
        selected = NS(id=topic, title="Testing", closed=False, hidden=False, isShort=False)
        lookup = Mock(return_value=selected)
        rights = NS(isNotInChat=lambda _: False, isKickedFromChat=lambda _: False,
                    canWriteToChat=lambda _: True, isChannel=lambda _: True,
                    isForum=lambda _: forum, canSendVideo=lambda _: True)
        controller = NS(getChat=lambda _: group, getTopicsController=lambda: NS(findTopic=lookup),
                        getSendPaidMessagesStars=lambda _: 0, getInputPeer=lambda _: "group",
                        processUpdates=Mock())
        packets = []

        def capture(packet, callback, flags):
            packets.append(packet)
            self.assertIs(stack[-1], topics if topic else picker)
            if len(packets) == 2 and outcome == "partial":
                callback.run(None, NS(code=400, text="CHAT_WRITE_FORBIDDEN"))
                return
            if len(packets) == 2 and outcome == "navigated":
                stack.append(screen())
            if len(packets) == 2 and outcome == "account":
                p.classes["User"].selectedAccount = 3
            if len(packets) == 2 and outcome == "owner":
                stack[1] = screen()
            if retry and len(packets) == 1:
                callback.run(None, NS(code=400, text="FILE_REFERENCE_EXPIRED"))
            else:
                callback.run(object(), None)

        def request(**kw):
            fields = {"reply_to": None} if modern else {"reply_to_msg_id": 0}
            return NS(flags=0, **fields, **kw)

        p.classes = dict(Dialogs=lambda _: picker, Controllers=NS(getInstance=lambda _: controller),
                         User=NS(selectedAccount=2, getInstance=lambda _: NS(getClientUserId=lambda: 3)),
                         Chats=rights, DialogsType=NS(isEncryptedDialog=lambda _: False),
                         InputPeerEmpty=type(None), One=request, Many=lambda: request(multi_media=Vector()),
                         Single=NS, DocMedia=NS, InputDocument=NS,
                         Delivery=NS(getInstance=lambda _: NS(sendRequest=capture), RequestFlagFailOnServerErrors=1))
        items = {}
        for i in (3, 1, 2):
            items[i] = module._Entry(i, NS(), NS(id=i, access_hash=2, file_reference=b"ref"),
                                     (42, i), "video", "clip", 8, 1, 1)
        # Three original singletons; insert video 3 before video 1 in its group.
        plan = module._grid_move(module._original_groups(items.values()), (2, 0), (0, 0))
        self.assertEqual(plan, ((items[3], items[1]), (items[2],)))
        p._entry = lambda chat, controller, msg: items[msg]
        if retry:
            p._refresh_copy_chunk = lambda *args: args[-1](args[-3])
        def java(name):
            if name.endswith("LaunchActivity"):
                return layout
            return NS if name.endswith("TL_inputReplyToMessage") else type(None)
        with patch.multiple(module, jclass=java, run_on_ui_thread=lambda fn, *_: fn(),
                            Bundle=lambda: args, WeakReference=lambda obj: NS(get=lambda: obj),
                            cast=lambda cls, value: value):
            p._destinations(chat, 2, plan, p.epoch)
            args.putBoolean.assert_any_call("canSelectTopics", True)
            chat.presentFragment.assert_called_once_with(picker)
            delegate, = picker.setDelegate.call_args.args
            if before:
                before(group, selected, rights, controller)
            key = Vector([NS(dialogId=-42, topicId=topic)])
            context = topics if topic else None
            if topic:
                stack.append(topics)
            initial_stack = list(stack)
            tail = (True, 0, 0, context) if modern else (context,)
            delegate.didSelectDialogs(picker, key, None, False, *tail)
            self.assertEqual(packets, [])
            if builder.set_positive_button.called and outcome != "cancel":
                if change:
                    change(group, selected, rights, controller)
                builder.set_positive_button.call_args.args[1]()
        if packets and outcome == "success":
            self.assertEqual(stack, [chat])
        elif outcome == "navigated":
            self.assertEqual(stack[:-1], initial_stack)
        elif outcome == "owner":
            self.assertEqual(stack[2:], initial_stack[2:])
            self.assertEqual(len(stack), len(initial_stack))
        else:
            self.assertEqual(stack, initial_stack)
        return p, packets, builder, lookup

    def test_ordinary_general_and_specific_topic_keep_plan(self):
        for modern in (False, True):
            for topic in (0, 1, 428):
                with self.subTest(modern=modern, topic=topic):
                    p, packets, builder, lookup = self.flow(topic, modern, forum=bool(topic))
                    p._alert.assert_not_called()
                    preview = builder.set_message.call_args.args[0]
                    self.assertIn({0: "My group?", 1: "General #1", 428: "Topic #428"}[topic], preview)
                    album, single = packets
                    self.assertEqual([m.media.id.id for m in album.multi_media], [3, 1])
                    self.assertEqual(single.media.id.id, 2)
                    for m in [*album.multi_media, single]:
                        self.assertEqual(m.message, "")
                    for packet in packets:
                        self.assertEqual(packet.peer, "group")
                        self.assertEqual(packet.flags, int(topic > 1))
                        if topic > 1:
                            reply = packet.reply_to if modern else packet
                            self.assertEqual(reply.reply_to_msg_id, topic)
                    self.assertEqual(lookup.call_count, 3 if topic else 0)

    def test_picker_retained_on_cancel_partial_failure_or_navigation_change(self):
        for outcome in ("cancel", "partial", "navigated", "account", "owner"):
            for topic in (0, 428):
                with self.subTest(topic=topic, outcome=outcome):
                    p, packets, _, _ = self.flow(topic, forum=bool(topic), outcome=outcome)
                    self.assertEqual(len(packets), 0 if outcome == "cancel" else 2)
                    if outcome == "partial":
                        self.assertIn("1/2", p._alert.call_args.args[1])

    def test_reference_retry_keeps_album_ids_and_topic(self):
        p, packets, _, _ = self.flow(428, retry=True)
        p._alert.assert_not_called()
        refused, retry, single = packets
        self.assertEqual([m.random_id for m in refused.multi_media],
                         [m.random_id for m in retry.multi_media])
        self.assertEqual([m.media.id.id for m in retry.multi_media], [3, 1])
        for packet in packets:
            self.assertEqual(packet.reply_to.reply_to_msg_id, 428)
            self.assertEqual(packet.flags, 1)

    def test_ambiguous_destination_has_no_confirmation(self):
        for topic, forum in ((0, True), (8, False), (-1, True)):
            p, packets, builder, _ = self.flow(topic, forum=forum)
            self.assertEqual(packets, [])
            builder.set_positive_button.assert_not_called()
            p._alert.assert_called_once()

    def test_revalidate_rights_and_topic_before_submitting(self):
        cases = [
            (lambda g,t,r,c: setattr(t, "closed", True), "closed"),
            (lambda g,t,r,c: setattr(t, "hidden", True), "hidden"),
            (lambda g,t,r,c: setattr(t, "id", 100), "details"),
            (lambda g,t,r,c: setattr(g, "slowmode_enabled", True), "Slow mode"),
            (lambda g,t,r,c: setattr(c, "getSendPaidMessagesStars", lambda _: 2), "charges"),
            (lambda g,t,r,c: delattr(c, "getSendPaidMessagesStars"), "fee"),
            (lambda g,t,r,c: setattr(r, "canSendVideo", lambda _: False), "media type"),
        ]
        for change, reason in cases:
            for stage in ("before", "change"):
                with self.subTest(reason=reason, stage=stage):
                    p, packets, _, _ = self.flow(12, **{stage: change})
                    self.assertEqual(packets, [])
                    self.assertIn(reason, p._alert.call_args.args[1])
