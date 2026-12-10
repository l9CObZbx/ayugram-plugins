"""Run planner, authorization predicates and packet construction without Android."""
import ast
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

SOURCE = Path(__file__).resolve().parents[1] / "plugins/media_organizer.plugin"
TREE = ast.parse(SOURCE.read_text(encoding="utf-8"), str(SOURCE))
NATIVE_ONLY = {"_Hook", "_Drop", "_Chooser", "_Reply"}
fixture = {"BasePlugin": object, "Long": int, "__name__": __name__}
# Keep every production method and pure helper. Skip imports/proxy types unavailable on CPython.
safe = [
    node for node in TREE.body
    if (
        not isinstance(node, (ast.Import, ast.ImportFrom, ast.ClassDef))
        or (isinstance(node, ast.ImportFrom) and node.module == "dataclasses")
        or (isinstance(node, ast.ClassDef) and node.name not in NATIVE_ONLY)
    )
]
exec(compile(ast.Module(body=safe, type_ignores=[]), str(SOURCE), "exec"), fixture)
Entry = fixture["_Entry"]
Plugin = fixture["MediaOrganizer"]
plan = fixture["_plan"]
sort = fixture["_sort"]
move = fixture["_move"]


def item(n, kind="photo", **kw):
    values = dict(
        message=None, media=None, reference=None, key=(42, n), kind=kind,
        name=f"file {n:02d}", size=n, duration=2*n, date=1000+n,
    )
    return Entry(**(values | kw))


class PlannerTest(unittest.TestCase):
    def test_album_size_caps_and_no_reordering(self):
        items = [item(i, "video" if i % 2 else "photo") for i in range(25)]
        chunks = plan(items, 10)
        self.assertEqual([len(chunk) for chunk in chunks], [10, 10, 5])
        self.assertEqual([entry for chunk in chunks for entry in chunk], items)

    def test_group_compatibility_and_single_item(self):
        items = [item(i, kind) for i, kind in enumerate(("photo", "video", "file", "file", "music", "video"))]
        self.assertEqual([len(x) for x in plan(items, 10)], [2, 2, 1, 1])
        self.assertEqual([len(x) for x in plan(items, 1)], [1] * len(items))
        with self.assertRaises(ValueError):
            plan(items, 11)
        self.assertEqual(plan([], 10), ())

    def test_initial_groups_and_manual_regroup(self):
        items = [
            item(1, source_group=11),
            item(2, source_group=11),
            item(3, source_group=22),
            item(4, source_group=22),
            item(5, source_group=22),
        ]
        start = fixture["_original_order"](list(reversed(items)))
        self.assertEqual(start, items)
        breaks = fixture["_original_breaks"](start)
        recipe = fixture["_editor_plan"]
        self.assertEqual(recipe(start, 10, breaks), (tuple(items[:2]), tuple(items[2:])))
        self.assertEqual([len(chunk) for chunk in recipe(start, 3, None)], [3, 2])
        self.assertEqual([len(chunk) for chunk in recipe(start, 10, set())], [5])

    def test_gif_is_always_a_single_message(self):
        entries = [item(i, kind) for i, kind in enumerate(("photo", "gif", "gif", "video"))]
        self.assertEqual([len(chunk) for chunk in plan(entries, 10)], [1, 1, 1, 1])

    def test_server_error_classifies_without_raw_detail(self):
        failure = fixture["_server_failure"]
        self.assertEqual(failure("FILE_REFERENCE_EXPIRED"), "reference")
        self.assertEqual(failure("CHAT_SEND_PHOTOS_FORBIDDEN"), "rights")
        self.assertEqual(failure("SLOWMODE_WAIT_10"), "rate")
        self.assertEqual(failure("MEDIA_INVALID"), "format")
        self.assertEqual(failure("anything else"), "server")

    def test_sort_drag_remove(self):
        items = [item(1, name="Z"), item(2, name="a"), item(3, name="B")]
        self.assertEqual([i.key[1] for i in sort(items, "name")], [2, 3, 1])
        for key in ("size", "duration", "date"):
            self.assertEqual([i.key[1] for i in sort(items, key, True)], [3, 2, 1])
        self.assertFalse(move(items, 0, -1))
        self.assertTrue(move(items, 0, 2))
        self.assertEqual([i.key[1] for i in items], [2, 3, 1])
        del items[1]
        self.assertEqual([i.key[1] for i in items], [2, 1])


class AuthorizationsTest(unittest.TestCase):
    def setUp(self):
        self.p = Plugin()
        self.p._ordinary = lambda chat: True
        self.p.classes = {
            "TLMessage": NS,
            "DialogsType": NS(isEncryptedDialog=lambda peer: peer == 999),
            "User": NS(getInstance=lambda account: NS(getClientUserId=lambda: 7)),
        }
        self.source = NS(noforwards=False, ayuNoforwards=False, min=False, migrated_to=None)
        self.full = NS(noforwards_my_enabled=False, noforwards_peer_enabled=False)
        self.controller = NS(
            getChat=lambda did: self.source if did == 42 else None,
            getUser=lambda did: NS(restricted=False, deleted=False),
            getUserFull=lambda did: self.full,
            isChatNoForwards=lambda chat: False,
        )
        self.chat = NS(getDialogId=lambda: -42, getCurrentChat=lambda: self.source, getCurrentAccount=lambda: 1)
        self.message = NS(currentAccount=1, canForwardMessage=lambda: True, isSecretMedia=lambda: False,
                          getId=lambda: 12, getDialogId=lambda: -42, scheduled=False,
                          needDrawBluredPreview=lambda: False)
        self.owner = NS(noforwards=False, ayuNoforwards=False, ayuDeleted=False, ttl=0, ttl_period=0)
        self.media = NS(ttl_seconds=0)

    def allowed(self):
        return self.p._source_allowed(self.chat, self.controller, self.message, self.owner, self.media)

    def test_raw_and_ayu_flags_fail_closed_even_with_permissive_controller(self):
        self.assertTrue(self.allowed())
        for obj, fields in (
            (self.owner, ("noforwards", "ayuNoforwards", "ayuDeleted", "ttl", "ttl_period")),
            (self.source, ("noforwards", "ayuNoforwards", "min")),
            (self.media, ("ttl_seconds",)),
            (self.message, ("scheduled",)),
        ):
            for field in fields:
                with self.subTest(field=field):
                    orig = getattr(obj, field)
                    setattr(obj, field, 1)
                    self.assertFalse(self.allowed())
                    setattr(obj, field, orig)
        self.source.migrated_to = NS(channel_id=43)
        self.assertFalse(self.allowed())

    def test_unknown_or_nonempty_extended_media_is_not_eligible(self):
        for field, expected in ((None, True), (NS(size=lambda: 0), True), (NS(size=lambda: 1), False), (object(), False)):
            self.media.extended_media = field
            self.assertEqual(self.allowed(), expected)

    def test_native_guard_account_and_secrets(self):
        self.message.canForwardMessage = lambda: False
        self.assertFalse(self.allowed())
        self.message.canForwardMessage = lambda: True
        self.message.currentAccount = 2
        self.assertFalse(self.allowed())
        self.message.currentAccount = 1
        self.message.getDialogId = lambda: 999
        self.assertFalse(self.allowed())

    def test_direct_chat_no_forward_snapshot(self):
        self.chat.getCurrentChat = lambda: None
        self.chat.getDialogId = lambda: 18
        self.message.getDialogId = lambda: 18
        self.assertTrue(self.allowed())
        self.full.noforwards_peer_enabled = True
        self.assertFalse(self.allowed())
        self.full = None
        self.assertFalse(self.allowed())


class PacketTest(unittest.TestCase):
    def test_build_only_reference_requests_and_preserve_album_order(self):
        class Vec(list):
            def add(self, value):
                self.append(value)

            def size(self):
                return len(self)

        p = Plugin()
        p.classes = {k: NS for k in ("InputPhoto", "InputDocument", "PhotoMedia", "DocMedia")}
        p.classes.update({
            "One": lambda: NS(flags=0),
            "Many": lambda: NS(flags=0, multi_media=Vec()),
            "Single": lambda: NS(flags=0),
        })
        photo = item(1, "photo", reference=NS(id=12, access_hash=2, file_reference=b"ref"), media=NS(spoiler=True),
                     message=NS(messageOwner=NS(message="one", entities=Vec([object()]))))
        video = item(2, "video", reference=NS(id=23, access_hash=3, file_reference=b"ref2"), media=NS(spoiler=False),
                     message=NS(messageOwner=NS(message="two", entities=Vec())))
        req = p._request("destination", (photo, video))
        self.assertEqual([m.media.id.id for m in req.multi_media], [12, 23])
        self.assertTrue(req.multi_media[0].media.spoiler)
        self.assertEqual(req.multi_media[0].flags, 0)
        self.assertNotEqual(req.multi_media[0].random_id, req.multi_media[1].random_id)
        self.assertFalse(hasattr(req, "allow_paid_stars"))
        self.assertFalse(hasattr(req.multi_media[0].media, "file"))
        single = p._request("destination", (photo,))
        self.assertEqual(single.flags, 0)
        self.assertEqual(single.message, "")
        self.assertEqual(photo.message.messageOwner.message, "one")
        self.assertEqual(single.media.id.file_reference, b"ref")


class PickerTest(unittest.TestCase):
    def setUp(self):
        self.plugin = Plugin()
        self.plugin.active = True
        self.plugin.epoch = object()
        self.plugin.pickers = []
        self.plugin._log = Mock()
        self.plugin._t = lambda en, zh: zh
        self.plugin._preview = Mock()
        self.picker = NS(getCurrentAccount=lambda: 4, setDelegate=Mock(), setCurrentAccount=Mock())
        self.args = {}
        self.bundle = NS(putBoolean=self.args.__setitem__, putInt=self.args.__setitem__)
        self.chat = NS(getCurrentAccount=lambda: 4, getParentActivity=object,
                       presentFragment=Mock(return_value=True))
        self.plan = ((item(1),),)
        self.plugin.classes = {"Dialogs": Mock(return_value=self.picker),
                               "User": NS(getInstance=lambda _: NS(getClientUserId=lambda: 42))}
        self.mocked = {
            "Bundle": lambda: self.bundle, "_Chooser": lambda callback: callback,
            "WeakReference": lambda value: NS(get=lambda: value),
            "run_on_ui_thread": lambda callback, *_: callback(),
        }

    def pick(self):
        with patch.dict(fixture, self.mocked):
            self.plugin._pick_chat(self.chat, 4, self.plan, self.plugin.epoch)

    def test_open_native_picker_without_java_enum_field(self):
        self.plugin.classes["Dialogs"] = lambda args: self.picker
        self.pick()
        self.assertTrue(self.args["onlySelect"])
        self.assertEqual(self.args["dialogsType"], 3)
        self.picker.setCurrentAccount.assert_not_called()
        self.chat.presentFragment.assert_called_once_with(self.picker)
        self.plugin._preview.assert_not_called()
        callback = self.picker.setDelegate.call_args.args[0]
        targets = NS(size=lambda: 1, get=lambda _: NS(topicId=0, dialogId=-42))
        with patch.dict(fixture, self.mocked):
            self.assertFalse(callback(self.picker, targets))
        self.plugin._preview.assert_called_once_with(
            self.chat, 4, -42, self.plan, self.plugin.epoch, self.picker)

    def test_constructor_failure_offers_real_saved_messages_confirmation(self):
        self.plugin.classes["Dialogs"].DIALOGS_TYPE_FORWARD = 3
        self.plugin.classes["Dialogs"].side_effect = RuntimeError("constructor")
        builder = Mock()
        self.plugin._builder = Mock(return_value=builder)
        self.plugin._shown = Mock()
        self.pick()
        self.chat.presentFragment.assert_not_called()
        self.plugin._preview.assert_not_called()
        self.assertIn("P2", builder.set_message.call_args.args[0])
        name, action = builder.set_positive_button.call_args.args
        self.assertEqual(name, "收藏消息")
        with patch.dict(fixture, self.mocked):
            action()
            self.chat.getCurrentAccount = lambda: 5
            action()
        self.plugin._preview.assert_called_once_with(self.chat, 4, 42, self.plan, self.plugin.epoch)

    def test_picker_does_not_present_under_wrong_account(self):
        self.plugin.classes["Dialogs"] = lambda args: self.picker
        self.picker.getCurrentAccount = lambda: 5
        self.plugin._picker_fallback = Mock()
        self.pick()
        self.picker.setCurrentAccount.assert_called_once_with(4)
        self.chat.presentFragment.assert_not_called()
        self.plugin._picker_fallback.assert_called_once_with(
            self.chat, 4, self.plan, self.plugin.epoch, "P3")


class SendFlowTest(unittest.TestCase):
    def send(self, results, refresh=False):
        plugin = Plugin()
        plugin.epoch = object()
        plugin.active, plugin.busy = True, False
        plugin._t = lambda en, zh: zh
        answers, requests = [], []
        plugin._alert = lambda _, message: answers.append(message)
        plugin._log = lambda *args: None
        entries = tuple((item(i, reference=NS(id=i, access_hash=77, file_reference=b"old")),) for i in (1, 2))
        by_message = {entry.key: entry for chunk in entries for entry in chunk}
        for chunk in entries:
            chunk[0].message = chunk[0].key
        for_result = iter(results)

        def request(req, callback, flags):
            requests.append(req)
            callback(*next(for_result))

        def cannot_refresh(*args):
            raise RuntimeError("local display error")

        controller = NS(processUpdates=cannot_refresh)
        plugin.classes = {
            "Controllers": NS(getInstance=lambda _: controller),
            "Delivery": NS(getInstance=lambda _: NS(sendRequest=request),
                           RequestFlagFailOnServerErrors=1),
        }
        plugin._entry = lambda chat, controller, msg: by_message[msg]
        plugin._target = lambda *args: ("target", object())
        def make_packet(_, entries, ids=None):
            return NS(random_id=(ids[0] if ids else 100 + entries[0].key[1]), entries=entries)
        plugin._request = make_packet
        plugin._refresh_origin_chunk = Mock()
        if refresh:
            from dataclasses import replace

            def load_fresh(*args):
                *_, group, epoch, done = args
                done(tuple(replace(entry, reference=NS(id=entry.reference.id, access_hash=77, file_reference=b"new"))
                           for entry in group))
            plugin._refresh_origin_chunk.side_effect = load_fresh
        chat = NS(getCurrentAccount=lambda: 1)
        mocked = {"_Reply": lambda call: call, "run_on_ui_thread": lambda call: call(),
                  "cast": lambda cls, value: value, "jclass": lambda _: type(None)}
        with patch.dict(fixture, mocked):
            plugin._send_confirmed(chat, chat, 1, 123, entries, plugin.epoch)
        self.assertFalse(plugin.busy)
        return answers, requests, plugin._refresh_origin_chunk

    def test_refresh_failure_does_not_report_zero_or_abort_accepted_groups(self):
        answers, requests, _ = self.send([(object(), None), (object(), None)])
        self.assertEqual(len(requests), 2)
        self.assertIn("已接受 2 组", answers[0])
        self.assertIn("重新打开目标聊天", answers[0])

    def test_server_permission_error_stops_remaining_groups(self):
        answers, requests, _ = self.send([(None, NS(text="CHAT_SEND_PHOTOS_FORBIDDEN"))])
        self.assertEqual(len(requests), 1)
        self.assertIn("0/2", answers[0])
        self.assertIn("聊天权限", answers[0])
        self.assertNotIn("CHAT_SEND_PHOTOS_FORBIDDEN", answers[0])

    def test_valid_reference_rejection_refreshes_only_failed_group_once(self):
        expired = NS(text="FILE_REFERENCE_0_EXPIRED", code=400)
        answers, requests, refresh = self.send([(None, expired), (object(), None), (object(), None)], refresh=True)
        self.assertEqual(len(requests), 3)
        self.assertEqual(requests[0].random_id, requests[1].random_id)
        self.assertEqual(requests[1].entries[0].reference.file_reference, b"new")
        self.assertEqual(requests[0].entries[0].reference.file_reference, b"old")
        self.assertEqual(requests[2].entries[0].reference.file_reference, b"old")
        refresh.assert_called_once()
        self.assertIn("已接受 2 组", answers[0])

    def test_repeated_expiry_is_not_retried_again(self):
        expired = NS(text="FILEREF_EXPIRED", code=400)
        answers, requests, refresh = self.send([(None, expired), (None, expired)], refresh=True)
        self.assertEqual(len(requests), 2)
        refresh.assert_called_once()
        self.assertIn("0/2", answers[0])

    def test_no_retry_when_failure_is_ambiguous_or_code_not_explicit(self):
        for code, message in ((400, "TIMEOUT"), (500, "FILE_REFERENCE_EXPIRED"),
                              (400, "FILE_REFERENCE_UNEXPECTED")):
            with self.subTest(code=code, message=message):
                _, requests, refresh = self.send([(None, NS(text=message, code=code))], refresh=True)
                self.assertEqual(len(requests), 1)
                refresh.assert_not_called()


class OriginRefreshTest(unittest.TestCase):
    def refresh(self, group_flags, returned_media_id=10):
        from dataclasses import replace

        class Vec(list):
            add = list.append
            size = list.__len__
            get = list.__getitem__

        def packet():
            return NS(id=Vec())

        class EmptyChannel:
            pass

        plugin = Plugin()
        epoch = plugin.epoch = object()
        plugin.active = True
        plugin._log = Mock()
        plugin.classes = {"TLMessage": NS}
        chat = NS(getCurrentAccount=lambda: 4)
        original = NS(getRealId=lambda: 7, getChannelId=lambda: 42)
        older = item(7, key=(-42, 7), message=original,
                     reference=NS(id=10, access_hash=77, file_reference=b"old"))
        response = NS(messages=Vec([NS(id=7)]), chats=Vec([NS(id=42, min=False, **group_flags)]))
        newer = replace(older, reference=NS(id=returned_media_id, access_hash=77, file_reference=b"new"))
        plugin._entry = lambda chat, controller, message: older if message is original else newer
        requests, results = [], []
        channel = object()
        controller = NS(getInputChannel=lambda ident: channel if ident == 42 else None)

        def send(req, callback, flags):
            requests.append(req)
            callback(response, None)

        classes = {"TL_channels_getMessages": packet, "TL_inputChannelEmpty": EmptyChannel,
                   "messages_Messages": NS, "Integer": int, "MessageObject": lambda *args: object()}
        mocked = {"jclass": lambda path: classes[path.rsplit("$", 1)[-1].rsplit(".", 1)[-1]],
                  "cast": lambda cls, value: value, "_Reply": lambda callback: callback,
                  "run_on_ui_thread": lambda callback: callback()}
        with patch.dict(fixture, mocked):
            plugin._refresh_origin_chunk(chat, chat, 4, controller, NS(sendRequest=send),
                                         1, (older,), epoch, results.append)
        self.assertIs(requests[0].channel, channel)
        self.assertEqual(requests[0].id, [7])
        self.assertEqual(older.reference.file_reference, b"old")
        return results

    def test_get_messages_refetches_same_channel_source_without_mutating_original(self):
        results = self.refresh({"noforwards": False})
        self.assertEqual(results[0][0].reference.file_reference, b"new")

    def test_rejects_fresh_protection_and_changed_media(self):
        self.assertEqual(self.refresh({"noforwards": True}), [None])
        self.assertEqual(self.refresh({"noforwards": False}, returned_media_id=11), [None])


if __name__ == "__main__":
    unittest.main()
