"""Run planner, authorization predicates and packet construction without Android."""
import ast
import sys
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

SOURCE = Path(__file__).resolve().parents[1] / "plugins/media_organizer.plugin"
TREE = ast.parse(SOURCE.read_text(encoding="utf-8"), str(SOURCE))
NATIVE_ONLY = {"_BackKey", "_Touch", "_Hook", "_Drop", "_Layout", "_Attach", "_Chooser", "_Reply"}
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
    def test_forward_only_representable_video_groups(self):
        native = fixture["_native_video_group"]
        a, b = (item(i, "video", source_group=77) for i in (1, 2))
        self.assertTrue(native((a,)))
        self.assertTrue(native((a, b)))
        self.assertFalse(native((b, a)))
        self.assertFalse(native((item(1),)))
        self.assertFalse(native((a, item(3, "video", source_group=78))))
        b.key = (-12, 2)
        self.assertFalse(native((a, b)))
        self.assertFalse(native((item(1, "video"), item(2, "video"))))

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


class GridPlanTest(unittest.TestCase):
    def test_transactional_insert_append_and_split(self):
        a, b, c, d = [item(i, source_group=1 if i < 2 else 2) for i in range(4)]
        original = fixture["_original_groups"]([d, b, a, c])
        self.assertEqual(original, ((a, b), (c, d)))
        move = fixture["_grid_move"]
        self.assertEqual(move(original, (0, 0), (0, 2)), ((b, a), (c, d)))
        self.assertEqual(move(original, (1, 0), (0, 1)), ((a, c, b), (d,)))
        self.assertEqual(move(original, (0, 1), (1, 2)), ((a,), (c, d, b)))
        split = move(original, (0, 0), (2, 0))
        self.assertEqual(split, ((b,), (c, d), (a,)))
        self.assertEqual(move(split, (0, 0), (1, 0)), ((b, c, d), (a,)))
        for target in (None, (-1, 0), (1, -1), (2, 1), (3, 0)):
            self.assertIsNone(move(original, (0, 1), target))
        self.assertEqual(original, ((a, b), (c, d)))

    def test_constraints_match_sender(self):
        items = [item(i, source_group=2) for i in range(11)] + [item(11, "gif"), item(12, "file")]
        groups = fixture["_original_groups"](items)
        self.assertEqual([len(g) for g in groups], [10, 1, 1, 1])
        for source in ((1, 0), (2, 0), (3, 0)):
            self.assertIsNone(fixture["_grid_move"](groups, source, (0, 0)))
        for dest in (2, 3):
            self.assertIsNone(fixture["_grid_move"](groups, (0, 0), (dest, 0)))
        for g in groups:
            self.assertEqual(plan(g, 10), (g,))

    def test_batch_moves_follow_grid_order_and_keep_other_groups(self):
        batch = fixture["_batch"]
        a, b, c, d = map(item, range(4))
        groups = ((a, b), (c,), (d,))
        keys = {c.key, a.key}
        self.assertEqual(batch(groups, keys, 2), ((b,), (d, a, c)))
        self.assertEqual(batch(groups, keys, 3), ((b,), (d,), (a, c)))
        self.assertEqual(batch(groups, keys), ((b,), (d,)))
        self.assertEqual(batch(groups, keys, 0), ((b, a, c), (d,)))
        self.assertEqual(batch(groups, {a.key, b.key, c.key, d.key}), ())
        self.assertIsNone(batch(groups, keys, 4))
        self.assertEqual(groups, ((a, b), (c,), (d,)))

    def test_batch_respects_limits_and_families(self):
        batch = fixture["_batch"]
        group = tuple(map(item, range(10)))
        extra = item(11)
        gif = item(12, "gif")
        groups = (group, (extra,), (gif,))
        self.assertIsNone(batch(groups, {extra.key}, 0))
        self.assertIsNone(batch(groups, {gif.key}, 1))
        keys = {e.key for g in groups for e in g}
        self.assertEqual(batch(groups, keys, 3), groups)
        self.assertIsNone(fixture["_merge_next"](groups, 0))
        self.assertIsNone(fixture["_merge_next"](groups, 1))

    def test_insert_between_groups_preserves_original_boundary(self):
        insert = fixture["_insert_group"]
        a, b, c, d = map(item, range(4))
        groups = ((a,), (b, c), (d,))
        self.assertEqual(insert(groups, (0, 0), 2), ((b, c), (a,), (d,)))
        self.assertEqual(insert(groups, (1, 1), 1), ((a,), (c,), (b,), (d,)))

    def test_grid_uses_content_pixels(self):
        dimensions = fixture["_grid_dimensions"]
        self.assertEqual(dimensions(354, 76, 3, 3)[0], 3)
        for width, columns in ((354, 4), (201, 4), (200, 3), (149, 2)):
            count, side = dimensions(width, 48, 3)
            self.assertEqual(count, columns)
            self.assertLessEqual(side * count + 3 * (count - 1), width)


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
        self.chat = NS(getChatMode=lambda: 0, getDialogId=lambda: -42, getCurrentChat=lambda: self.source, getCurrentAccount=lambda: 1)
        self.message = NS(currentAccount=1, canForwardMessage=lambda: True, isSecretMedia=lambda: False,
                          getId=lambda: 12, getDialogId=lambda: -42, scheduled=False,
                          needDrawBluredPreview=lambda: False)
        self.owner = NS(noforwards=False, ayuNoforwards=False, ayuDeleted=False, ttl=0, ttl_period=0)
        self.media = NS(ttl_seconds=0)

    def allowed(self):
        return self.p._source_rejection(self.chat, self.controller, self.message, self.owner, self.media) is None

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

    def test_selection_hints_cover_message_and_chat_restrictions(self):
        cases = [
            (self.owner, "ayuNoforwards", True, "protected"),
            (self.message, "isRestrictedMessage", True, "protected"),
            (self.owner, "ayuDeleted", True, "unsupported"),
            (self.owner, "ephemeralReceiverBotId", 42, "unsupported"),
            (self.message, "isEphemeral", lambda: True, "unsupported"),
            (self.media, "ttl_seconds", 1, "unsupported"),
            (self.media, "extended_media", NS(size=lambda: 1), "unsupported"),
            (self.message, "needDrawBluredPreview", lambda: True, "unsupported"),
            (self.source, "ayuNoforwards", True, "protected"),
            (self.source, "restricted", True, "protected"),
            (self.source, "left", True, "unavailable"),
        ]
        for obj, field, value, code in cases:
            with self.subTest(code=code), patch.object(obj, field, value, create=True):
                self.assertEqual(self.p._source_rejection(
                    self.chat, self.controller, self.message, self.owner, self.media), code)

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

    def test_migrated_history_allows_only_verified_deactivated_origin(self):
        self.source.id = 42
        self.source.deactivated = True
        self.assertFalse(self.allowed())
        self.owner.peer_id = NS(chat_id=42, channel_id=0, user_id=0)
        self.source.migrated_to = NS(channel_id=91)
        current = NS(id=91, noforwards=False, min=False, migrated_to=None)
        self.chat.getDialogId = lambda: -91
        self.chat.getCurrentChat = lambda: current
        self.controller.getChat = lambda did: {42: self.source, 91: current}.get(did)
        self.assertTrue(self.allowed())
        for group in (self.source, current):
            for flag in ("left", "kicked", "noforwards", "ayuNoforwards", "restricted", "min"):
                with self.subTest(flag=flag, group=group.id), patch.object(group, flag, True, create=True):
                    self.assertFalse(self.allowed())
        with patch.object(current, "deactivated", True, create=True):
            self.assertFalse(self.allowed())
        for migration in (None, NS(channel_id=92)):
            with patch.object(self.source, "migrated_to", migration):
                self.assertFalse(self.allowed())
        with patch.object(self.owner.peer_id, "channel_id", 42):
            self.assertFalse(self.allowed())
        self.controller.isChatNoForwards = lambda g: g is self.source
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

    def test_private_copy_namespace_and_unrelated_display(self):
        self.message.messageOwner = self.owner
        self.owner.id = 12
        self.owner.peer_id = NS(user_id=7, channel_id=0, chat_id=0)
        self.owner.from_id = NS(user_id=18)
        self.assertEqual(self.p._copy_channel_id(self.message, (18, 12)), 0)
        self.assertIsNone(self.p._copy_channel_id(self.message, (19, 12)))
        self.owner.peer_id = NS(user_id=0, channel_id=0, chat_id=42)
        self.chat.getDialogId = lambda: -43
        self.assertEqual(self.p._source_rejection(self.chat, self.controller, self.message, self.owner, self.media),
                         "unverified")

    def test_forwarded_group_copy_with_empty_reference_reaches_editor(self):
        class Photo:
            pass

        p = self.p
        p.classes["Photo"] = Photo
        media = self.owner.media = Photo()
        media.ttl_seconds = 0
        media.photo = NS(id=31, access_hash=71, file_reference=None)
        self.owner.id = 12
        self.owner.peer_id = NS(channel_id=42, chat_id=0, user_id=0)
        self.owner.fwd_from = NS(channel_post=88, from_id=NS(channel_id=900))
        self.owner.date = 100
        self.message.messageOwner = self.owner
        self.message.getSize = lambda: 72
        self.chat.getActionBar = lambda: NS(isActionModeShowed=lambda: True)
        p._scope = lambda chat: (1, self.controller)
        p._selection_maps = lambda _: [NS(size=lambda: 1, keyAt=lambda _: 12, valueAt=lambda _: self.message)]
        p._editor, p._alert, p._log = Mock(), Mock(), Mock()
        p._t = lambda en, zh: zh
        self.controller.getChat = Mock(side_effect=lambda ident: self.source if ident == 42 else None)
        with patch.dict(fixture, {"WeakReference": lambda chat: NS(get=lambda: chat)}):
            p._open(self.chat)
        entry, = p._editor.call_args.args[2]
        self.assertEqual((entry.key, entry.reference.file_reference), ((-42, 12), b""))
        self.assertEqual(entry.selection[1:], (1, -42, ((12,),)))
        self.controller.getChat.assert_called_once_with(42)
        self.assertEqual(self.owner.fwd_from.channel_post, 88)
        p._alert.assert_not_called()

        p._editor.reset_mock()
        self.message.canForwardMessage = lambda: False
        p._open(self.chat)
        p._editor.assert_not_called()
        self.assertEqual("所选消息不允许转发。", p._alert.call_args.args[1])
        self.message.canForwardMessage = lambda: True
        self.owner.noforwards = True
        p._open(self.chat)
        p._editor.assert_not_called()
        self.assertEqual("所选消息不允许转发。", p._alert.call_args.args[1])
        self.owner.noforwards = False
        self.controller.getChat.return_value = None
        self.controller.getChat.side_effect = None
        p._open(self.chat)
        p._editor.assert_not_called()
        self.assertEqual("请重新打开聊天后再选择媒体。", p._alert.call_args.args[1])

        p._editor.reset_mock()
        p._alert.reset_mock()
        self.controller.getChat.return_value = self.source
        blocked_owner = NS(**dict(vars(self.owner), noforwards=True))
        blocked = NS(**dict(vars(self.message), messageOwner=blocked_owner))
        p._selection_maps = lambda _: [NS(size=lambda: 2, keyAt=lambda i: 12 + i,
                                         valueAt=lambda i: [self.message, blocked][i])]
        with patch.dict(fixture, {"WeakReference": lambda chat: NS(get=lambda: chat)}):
            p._open(self.chat)
        self.assertEqual(len(p._editor.call_args.args[2]), 1)
        self.assertEqual(p._editor.call_args.args[3], 1)
        self.assertEqual(len(p._editor.call_args.args), 4)
        p._alert.assert_not_called()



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


class ThumbnailTest(unittest.TestCase):
    def test_icon_mode_never_requests_a_thumbnail(self):
        plugin = Plugin()
        plugin.show_thumbnails = False
        plugin._dp = int
        view = Mock()
        plugin.classes = {"Thumb": lambda ctx: view}
        with patch.dict(fixture, {"jclass": lambda _: NS(ic_menu_gallery=1)}):
            plugin._thumbnail(Mock(), 1, item(1, "video", media=NS(spoiler=False)))
        view.setImageResource.assert_called_once_with(1)
        view.setImage.assert_not_called()

    def test_snapshot_still_uses_native_attachment_for_thumbnail(self):
        plugin, ctx, location = Plugin(), Mock(), Mock()
        plugin._dp = int
        plugin.classes = {"Thumb": Mock(), "Location": location}
        size = NS(w=96, h=80)
        variants = [size, NS(w=2000, h=1800)]
        sizes = NS(size=lambda: len(variants), get=variants.__getitem__)
        attachment = NS(sizes=sizes, thumbs=sizes, id=7, access_hash=77, file_reference=[-2])
        snapshot = fixture["_Reference"].snapshot(attachment)
        self.assertEqual(snapshot.file_reference, bytes([254]))
        for kind, field, resolver in (("photo", "photo", location.getForPhoto),
                                      ("video", "document", location.getForDocument)):
            entry = item(1, kind, media=NS(spoiler=False, **{field: attachment}), reference=snapshot)
            with patch.dict(fixture, {"jclass": lambda _: NS(ic_menu_gallery=1)}):
                plugin._thumbnail(ctx, 4, entry)
            resolver.assert_called_once_with(size, attachment)

        variants.pop()
        photo = item(1, media=NS(spoiler=False, photo=attachment))
        with patch.dict(fixture, {"jclass": lambda _: NS(ic_menu_gallery=1)}):
            plugin._thumbnail(ctx, 4, photo)
            variants.append(NS(w=2048, h=1536))
            photo.media.spoiler = True
            plugin._thumbnail(ctx, 4, photo)
        location.getForPhoto.assert_called_once_with(size, attachment)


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
            self.chat, 4, -42, self.plan, self.plugin.epoch, self.picker, 0, self.picker)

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


class SendFeedbackTest(unittest.TestCase):
    def test_preview_has_one_explicit_send_action_and_cancel_never_sends(self):
        p = Plugin()
        p.epoch, p.active, p.busy = object(), True, False
        p._t = lambda en, zh: zh
        p._target = lambda *_: ("test", object())
        builder = Mock()
        p._builder, p._shown, p._send_confirmed = Mock(return_value=builder), Mock(), Mock()
        p.classes = {"Controllers": NS(getInstance=lambda _: object())}
        chat = NS(getParentActivity=object, getCurrentAccount=lambda: 1)
        plan = ((item(1),),)
        with patch.dict(fixture, {"run_on_ui_thread": lambda fn, *_: fn()}):
            p._preview(chat, 1, 7, plan, p.epoch)
            p._shown.assert_called_once_with(builder)
            builder.set_negative_button.assert_called_once_with("取消", None)
            p._send_confirmed.assert_not_called()
            builder.set_positive_button.assert_called_once()
            builder.set_positive_button.call_args.args[1]()
        p._send_confirmed.assert_called_once_with(chat, chat, 1, 7, plan, p.epoch, 0, None)

    def test_cleanup_requires_original_attached_chat_and_selection(self):
        for change in ("account", "switched", "dialog", "detached", "closed", "keys", "reselected"):
            with self.subTest(change=change):
                p, chat = Plugin(), Mock()
                p.classes = {"User": NS(selectedAccount=2 if change == "switched" else 1)}
                chat.getCurrentAccount.return_value = 2 if change == "account" else 1
                chat.getDialogId.return_value = 43 if change == "dialog" else 42
                chat.getParentActivity.return_value = None if change == "detached" else object()
                chat.getActionBar.return_value.isActionModeShowed.return_value = change != "closed"
                stamp = p._selection = (NS(get=lambda: chat), 1, 42, ((5,),))
                p._selection_maps = lambda _: [NS(size=lambda: 1, keyAt=lambda _: 6 if change == "keys" else 5)]
                if change == "reselected":
                    p.active, p._menu = True, lambda _: None
                    p._after_selection(chat)
                p._clear_sent_selection(chat, 1, stamp)
                chat.clearSelectionMode.assert_not_called()
                chat.onBackPressed.assert_not_called()

    def test_success_uses_bulletin_or_short_toast(self):
        p = Plugin()
        fragment, bulletin, toast = Mock(), Mock(), Mock()
        with patch.dict(sys.modules, {"ui.bulletin": NS(BulletinHelper=bulletin)}), patch.dict(
                fixture, {"jclass": Mock(return_value=toast)}):
            p._success_notice(fragment, "done")
            bulletin.show_info.assert_called_once_with("done", fragment)
            toast.makeText.assert_not_called()
        with patch.dict(sys.modules, {"ui.bulletin": None}), patch.dict(
                fixture, {"jclass": Mock(return_value=toast)}):
            p._success_notice(fragment, "done")
        toast.makeText.assert_called_once_with(fragment.getParentActivity(), "done", toast.LENGTH_SHORT)
        toast.makeText.return_value.show.assert_called_once()


class SendFlowTest(unittest.TestCase):
    def send(self, results, refresh=False, first_reference=b"old", cleanup_error=False):
        plugin = Plugin()
        plugin.epoch = object()
        plugin.active, plugin.busy = True, False
        plugin._t = lambda en, zh: zh
        answers, requests = [], []
        plugin._alert = Mock(side_effect=lambda _, message: answers.append(message))
        plugin._success_notice = Mock(side_effect=lambda _, message: answers.append(message))
        plugin._log = lambda *args: None
        entries = tuple((item(i, reference=NS(id=i, access_hash=77, file_reference=first_reference if i == 1 else b"old")),) for i in (1, 2))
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
        plugin._refresh_copy_chunk = Mock()
        if refresh:
            from dataclasses import replace

            def load_fresh(*args):
                *_, group, epoch, done = args
                done(tuple(replace(entry, reference=NS(id=entry.reference.id, access_hash=77, file_reference=b"new"))
                           for entry in group))
            plugin._refresh_copy_chunk.side_effect = load_fresh
        chat = NS(getCurrentAccount=lambda: 1, getParentActivity=object, getDialogId=lambda: 42,
                  getActionBar=lambda: NS(isActionModeShowed=lambda: True), clearSelectionMode=Mock())
        plugin.classes["User"] = NS(selectedAccount=1)
        plugin._selection_maps = lambda _: [NS(size=lambda: 2, keyAt=lambda i: i + 1)]
        plugin._selection = (NS(get=lambda: chat), 1, 42, ((1, 2),))
        for chunk in entries:
            chunk[0].selection = plugin._selection
        if cleanup_error:
            chat.clearSelectionMode.side_effect = RuntimeError()
        mocked = {"_Reply": lambda call: call, "run_on_ui_thread": lambda call: call(),
                  "cast": lambda cls, value: value, "jclass": lambda _: type(None)}
        with patch.dict(fixture, mocked):
            plugin._send_confirmed(chat, chat, 1, 123, entries, plugin.epoch)
        self.assertFalse(plugin.busy)
        if "已接受" in answers[0]:
            chat.clearSelectionMode.assert_called_once_with()
            plugin._success_notice.assert_called_once()
            plugin._alert.assert_not_called()
        else:
            chat.clearSelectionMode.assert_not_called()
            plugin._alert.assert_called_once()
            plugin._success_notice.assert_not_called()
        return answers, requests, plugin._refresh_copy_chunk

    def test_cleanup_error_keeps_success_and_partial_send_preserves_selection(self):
        answers, _, _ = self.send([(object(), None), (object(), None)], cleanup_error=True)
        self.assertIn("已接受 2 组", answers[0])
        answers, _, _ = self.send([(object(), None), (None, NS(text="TIMEOUT", code=500))])
        self.assertIn("1/2", answers[0])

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

    def test_empty_reference_is_resolved_before_submission(self):
        answers, requests, refresh = self.send([(object(), None), (object(), None)],
                                               refresh=True, first_reference=b"")
        refresh.assert_called_once()
        self.assertEqual(len(requests), 2)
        self.assertEqual(requests[0].entries[0].reference.file_reference, b"new")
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


class CopyRefreshTest(unittest.TestCase):
    # Only synthetic, self-owned media. Run the real selection and refresh checks.
    def refresh(self, source=7, channel=False, saved_topic=False, element="java.lang.Integer",
                protected=False, changed=False, error=False, missing=False, local_id=12,
                migrated=False, unchanged=False, fresh_flags=None, fresh_group=None, batch=False):
        class Vec(list):
            add, size, get = list.append, list.__len__, list.__getitem__

        class Photo:
            pass

        def request(api):
            field = NS(getGenericType=lambda: NS(getActualTypeArguments=lambda: [NS(getTypeName=lambda: element)]))
            return NS(api=api, id=Vec(), getClass=lambda: NS(getField=lambda _: field))

        plugin = Plugin()
        epoch = plugin.epoch = object()
        plugin.active, plugin._log = True, Mock()
        plugin._t = lambda en, zh: en
        user = NS(getClientUserId=lambda: 7)
        plugin.classes = {"Photo": Photo, "Document": type("Doc", (), {}), "TLMessage": NS,
                          "User": NS(getInstance=lambda _: user),
                          "DialogsType": NS(isEncryptedDialog=lambda _: False)}
        peer = NS(channel_id=-source if channel else 0, user_id=max(0, source),
                  chat_id=-source if source < 0 and not channel else 0)
        raw = bytearray([1, 254])
        def owner(fresh):
            media = Photo()
            media.ttl_seconds = 0
            media.photo = NS(id=11 if fresh and changed else 10,
                             access_hash=77 if unchanged or not fresh else 88,
                             file_reference=raw if unchanged or not fresh else bytes(raw))
            value = NS(id=12, peer_id=peer, fwd_from=NS(channel_post=99, saved_from_msg_id=98),
                       noforwards=protected and fresh, ttl=0, ttl_period=0, date=100, media=media)
            if fresh and fresh_flags:
                for field, setting in fresh_flags.items():
                    setattr(value, field, setting)
            return value

        def wrap(raw_owner, selected=False):
            return NS(messageOwner=raw_owner, getId=lambda: local_id if selected else raw_owner.id,
                      getDialogId=lambda: source, currentAccount=4, getRealId=Mock(return_value=99),
                      getChannelId=Mock(return_value=123), scheduled=False, getSize=lambda: 12,
                      needDrawBluredPreview=lambda: False, canForwardMessage=lambda: True, isSecretMedia=lambda: False)

        group = NS(id=-source, min=False, noforwards=False, deactivated=migrated, migrated_to=NS(channel_id=91) if migrated else None)
        destination_group = NS(id=91, min=False, noforwards=False, migrated_to=None)
        chat = NS(MODE_SAVED=8, getChatMode=lambda: 8 if saved_topic else 0,
                  getCurrentAccount=lambda: 4, getDialogId=lambda: -91 if saved_topic or migrated else source,
                  getCurrentChat=lambda: None if source > 0 else destination_group if migrated else group,
                  getCurrentEncryptedChat=lambda: None, isReport=lambda: False)
        controller = NS(getChat=lambda ident: {-source: group, 91: destination_group}.get(ident), isChatNoForwards=lambda _: False,
                        getInputChannel=Mock(return_value=object()))
        selected = wrap(owner(False), True)
        original = plugin._entry(chat, controller, selected)
        self.assertIsNotNone(original)
        # Native byte arrays can be modified after selection/submission.
        if not unchanged:
            raw[0] = 42
        fresh = owner(True)
        result = NS(messages=Vec([] if missing else [fresh]), chats=Vec([NS(**{**vars(group), **(fresh_group or {})})]) if source < 0 else Vec())
        originals = [original]
        if batch:
            for n in (25, 19, 14, 18, 13):
                other, reply = owner(False), owner(True)
                other.id = reply.id = n
                other.media.photo.id = reply.media.photo.id = n * 10
                originals.append(plugin._entry(chat, controller, wrap(other)))
                result.messages.insert(0, reply)
        requests, results = [], []

        def send(req, callback, flags):
            requests.append(req)
            if error:
                callback(None, object())
            else:
                callback(result, None)

        classes = {"TL_channels_getMessages": lambda: request("channels"), "TL_inputChannelEmpty": type(None),
                   "TL_messages_getMessages": lambda: request("messages"), "TL_inputMessageID": NS,
                   "messages_Messages": NS, "Integer": int, "MessageObject": lambda account, obj, *_: wrap(obj)}
        mocked = {"jclass": lambda path: classes[path.rsplit("$", 1)[-1].rsplit(".", 1)[-1]],
                  "cast": lambda cls, value: value, "_Reply": lambda callback: callback,
                  "run_on_ui_thread": lambda callback: callback()}
        with patch.dict(fixture, mocked):
            plugin._refresh_copy_chunk(chat, chat, 4, controller, NS(sendRequest=send),
                                       1, originals, epoch, lambda *args: results.append(args))
        selected.getRealId.assert_not_called()
        selected.getChannelId.assert_not_called()
        if not channel:
            controller.getInputChannel.assert_not_called()
        self.assertEqual(original.reference.file_reference, bytes([1, 254]))
        self.assertEqual(len(results), 1)
        return requests, results[0]

    def test_six_items_one_read_reconstructs_edited_order_or_rejects_entire_group(self):
        ids = [12, 25, 19, 14, 18, 13]
        for source, channel in ((7, False), (-42, True)):
            requests, (entries,) = self.refresh(source=source, channel=channel, batch=True)
            self.assertEqual([r.id for r in requests], [ids])
            self.assertEqual([e.key[1] for e in entries], ids)
        for options, reason in ((dict(missing=True), "copy_missing"), (dict(protected=True), "copy_policy"),
                                (dict(changed=True), "copy_identity"), (dict(fresh_flags={"id": 25}), "copy_identity")):
            requests, result = self.refresh(batch=True, **options)
            self.assertEqual(len(requests), 1)
            self.assertEqual(result, (None, reason))

    def test_forwarded_copy_in_saved_and_saved_topic(self):
        for topic in (False, True):
            with self.subTest(topic=topic):
                requests, (entries,) = self.refresh(saved_topic=topic)
                self.assertEqual([(r.api, r.id) for r in requests], [("messages", [12])])
                self.assertEqual(entries[0].reference.access_hash, 88)
                self.assertEqual(entries[0].reference.file_reference, bytes([42, 254]))

    def test_channel_and_pre_migration_message_namespaces(self):
        for channel in (True, False):
            requests, (entries,) = self.refresh(source=-42, channel=channel, migrated=not channel,
                                               element=fixture["_TL"] + "InputMessage")
            self.assertEqual(len(requests), 1)
            self.assertEqual(requests[0].api, "channels" if channel else "messages")
            self.assertEqual(requests[0].id[0].id, 12)
            self.assertEqual(entries[0].key, (-42, 12))

    def test_migrated_refresh_rejects_changed_or_protected_group(self):
        for flags in ({"migrated_to": None}, {"migrated_to": NS(channel_id=92)},
                      {"left": True}, {"kicked": True}, {"noforwards": True}, {"min": True}):
            with self.subTest(flags=flags):
                requests, result = self.refresh(source=-42, migrated=True, fresh_group=flags)
                self.assertEqual(len(requests), 1)
                self.assertEqual(result, (None, "copy_policy"))

    def test_failures_have_distinct_stages_and_no_fallback(self):
        for options, stage, reads in (
                (dict(protected=True), "copy_policy", 1),
                (dict(fresh_flags={"ayuDeleted": True}), "copy_policy", 1),
                (dict(fresh_flags={"ttl": 1}), "copy_policy", 1),
                (dict(changed=True), "copy_identity", 1),
                (dict(fresh_flags={"peer_id": NS(user_id=88, chat_id=0, channel_id=0)}), "copy_identity", 1),
                (dict(fresh_flags={"media": NS(extended_media=object())}), "copy_policy", 1),
                (dict(unchanged=True), "copy_unchanged", 1),
                (dict(missing=True), "copy_missing", 1),
                (dict(error=True), "copy_read", 1),
                (dict(local_id=87), "copy_route", 0),
                (dict(element="unsupported"), "copy_api", 0)):
            with self.subTest(options=options):
                requests, result = self.refresh(**options)
                self.assertEqual(len(requests), reads)
                self.assertEqual(result, (None, stage))


if __name__ == "__main__":
    unittest.main()
