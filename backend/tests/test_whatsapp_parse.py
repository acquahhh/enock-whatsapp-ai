"""
Checks that incoming WhatsApp text messages are read correctly, including
from people who use a WhatsApp username (Meta then leaves out the phone
number), that replies are addressed and quoted the right way, that the
model sees the recent chat, and that a burst of texts gets one reply.

Run from the backend folder:  python -m unittest discover tests
No database or API keys are needed: those modules are replaced with stubs.
"""

import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Stub out modules that need a database, keys, a model download or network
# access. The real assistant module is used, on top of these stubs.
for name in ["supabase_client", "embeddings", "openrouter_client", "persistence",
             "whatsapp_config", "httpx"]:
    sys.modules[name] = types.ModuleType(name)
sys.modules["supabase_client"].supabase = None
sys.modules["embeddings"].embed_text = lambda text: [0.0] * 384
sys.modules["openrouter_client"].generate_reply = None
for fn in ["get_or_create_contact", "get_or_create_conversation", "get_recent_messages",
           "save_message", "write_audit_log"]:
    setattr(sys.modules["persistence"], fn, None)
config = sys.modules["whatsapp_config"]
config.WHATSAPP_API_BASE = "https://graph.example"
config.WHATSAPP_ACCESS_TOKEN = "test-token"
config.WHATSAPP_PHONE_NUMBER_ID = "111"

httpx_stub = sys.modules["httpx"]
httpx_stub.HTTPStatusError = type("HTTPStatusError", (Exception,), {})
sent = []


def fake_post(url, headers=None, json=None, timeout=None):
    sent.append((url, json))
    raise RuntimeError("not really sending in tests")


httpx_stub.post = fake_post

import assistant  # noqa: E402
import whatsapp_handler  # noqa: E402
import whatsapp_sender  # noqa: E402
import media  # noqa: E402


def webhook(message: dict, contact: dict) -> dict:
    return {
        "object": "whatsapp_business_account",
        "entry": [{
            "id": "102290129340398",
            "changes": [{
                "field": "messages",
                "value": {
                    "messaging_product": "whatsapp",
                    "metadata": {"display_phone_number": "233599860691", "phone_number_id": "999"},
                    "contacts": [contact],
                    "messages": [message],
                },
            }],
        }],
    }


class ParseIncomingTests(unittest.TestCase):
    def test_text_with_phone_number(self):
        payload = webhook(
            {"from": "250780522282", "id": "wamid.A", "timestamp": "1", "type": "text", "text": {"body": "hey"}},
            {"profile": {"name": "Aliane"}, "wa_id": "250780522282", "user_id": "RW.111"},
        )
        parsed = whatsapp_handler.parse_incoming(payload)
        self.assertEqual(parsed["wa_id"], "250780522282")
        self.assertEqual(parsed["text"], "hey")
        self.assertEqual(parsed["phone_number_id"], "999")

    def test_text_from_username_user_without_phone_number(self):
        # Meta's documented shape when the sender uses a username and no
        # phone number may be shared: no "from" and no contacts[].wa_id.
        payload = webhook(
            {"from_user_id": "RW.13491208655302741918", "id": "wamid.B", "timestamp": "1",
             "type": "text", "text": {"body": "hello"}},
            {"profile": {"name": "Sam", "username": "samvibes"}, "user_id": "RW.13491208655302741918"},
        )
        parsed = whatsapp_handler.parse_incoming(payload)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["wa_id"], "RW.13491208655302741918")
        self.assertEqual(parsed["name"], "Sam")

    def test_sticker_and_voice_note_are_read(self):
        sticker = webhook(
            {"from": "250780522282", "id": "wamid.S", "timestamp": "1", "type": "sticker",
             "sticker": {"id": "STK", "sha256": "x", "mime_type": "image/webp"}},
            {"profile": {"name": "A"}, "wa_id": "250780522282"},
        )
        parsed = whatsapp_handler.parse_incoming(sticker)
        self.assertEqual(parsed["kind"], "sticker")
        self.assertEqual(parsed["media"]["id"], "STK")
        voice = webhook(
            {"from": "250780522282", "id": "wamid.V", "timestamp": "1", "type": "audio",
             "audio": {"id": "AUD", "mime_type": "audio/ogg; codecs=opus", "voice": True}},
            {"profile": {"name": "A"}, "wa_id": "250780522282"},
        )
        self.assertEqual(whatsapp_handler.parse_incoming(voice)["kind"], "audio")

    def test_image_is_still_ignored(self):
        image = webhook(
            {"from": "250780522282", "id": "wamid.I", "timestamp": "1", "type": "image",
             "image": {"id": "IMG"}},
            {"profile": {"name": "A"}, "wa_id": "250780522282"},
        )
        self.assertIsNone(whatsapp_handler.parse_incoming(image))

    def test_status_update_is_ignored(self):
        payload = {"entry": [{"changes": [{"field": "messages", "value": {
            "statuses": [{"status": "delivered", "recipient_id": "250780522282"}]}}]}]}
        self.assertIsNone(whatsapp_handler.parse_incoming(payload))


class SendAddressingTests(unittest.TestCase):
    def setUp(self):
        sent.clear()

    def test_phone_number_goes_in_to(self):
        whatsapp_sender.send_text_message("250780522282", "hi", "999")
        url, body = sent[0]
        self.assertEqual(url, "https://graph.example/999/messages")
        self.assertEqual(body["to"], "250780522282")
        self.assertNotIn("recipient", body)

    def test_reply_to_adds_quote_context(self):
        whatsapp_sender.send_text_message("250780522282", "hi", "999", reply_to="wamid.Q")
        _, body = sent[0]
        self.assertEqual(body["context"], {"message_id": "wamid.Q"})

    def test_no_quote_without_reply_to(self):
        whatsapp_sender.send_text_message("250780522282", "hi", "999")
        self.assertNotIn("context", sent[0][1])

    def test_sticker_payload(self):
        whatsapp_sender.send_sticker_message("RW.1", "MEDIA9", "999")
        url, body = sent[0]
        self.assertEqual(url, "https://graph.example/999/messages")
        self.assertEqual(body["type"], "sticker")
        self.assertEqual(body["sticker"], {"id": "MEDIA9"})
        self.assertEqual(body["recipient"], "RW.1")

    def test_user_id_goes_in_recipient(self):
        whatsapp_sender.send_text_message("RW.13491208655302741918", "hi", "999")
        _, body = sent[0]
        self.assertEqual(body["recipient"], "RW.13491208655302741918")
        self.assertNotIn("to", body)


class FakeQuery:
    """Stands in for a Supabase query: table().select().eq().limit().execute()."""

    def __init__(self, db, table):
        self.db, self.table = db, table

    def select(self, *args, **kwargs):
        return self

    def eq(self, *args, **kwargs):
        return self

    def limit(self, *args, **kwargs):
        return self

    def order(self, *args, **kwargs):
        return self

    def insert(self, row):
        self.db.inserted.append((self.table, row))
        return self

    def execute(self):
        return types.SimpleNamespace(data=self.db.rows.get(self.table, []))


class FakeSupabase:
    def __init__(self, rows):
        self.rows, self.inserted = rows, []

    def table(self, name):
        return FakeQuery(self, name)


class FakeResponse:
    def raise_for_status(self):
        pass

    def json(self):
        return {"messages": [{"id": "wamid.REPLY"}]}


class HandleIncomingEndToEndTests(unittest.TestCase):
    """Runs the whole webhook path for a username sender, with only the
    database, the AI and Meta's API faked."""

    BSUID = "GH.1157763610762980"

    def setUp(self):
        sent.clear()
        self.rows, self.audit, self.model_calls = [], [], []
        h = whatsapp_handler
        self.originals = {name: getattr(h, name) for name in [
            "supabase", "get_or_create_contact", "get_or_create_conversation",
            "get_recent_messages", "save_message", "write_audit_log",
            "process_message", "REPLY_WAIT_SECONDS", "REPLY_GAP_SECONDS", "time",
            "download_media", "transcribe_audio", "save_sticker", "list_stickers",
            "media_id_for", "get_memory", "maybe_learn"]}
        self.original_post = httpx_stub.post

        h.REPLY_WAIT_SECONDS = 0
        h.REPLY_GAP_SECONDS = 0
        h.get_or_create_contact = lambda wa_id, name: {"id": "contact-1", "wa_id": wa_id}
        h.get_or_create_conversation = lambda contact_id: {"id": "conv-1"}
        h.save_message = self.save_message
        h.get_recent_messages = lambda conversation_id, limit=20: self.rows[-limit:]
        h.write_audit_log = lambda **kwargs: self.audit.append(kwargs)

        self.saved_stickers = []
        h.download_media = lambda media_id: (b"OggS-audio", "audio/ogg; codecs=opus")
        h.transcribe_audio = lambda data, mime: "I'm outside, come down"
        h.save_sticker = lambda sticker, context: self.saved_stickers.append((sticker, context))
        h.list_stickers = lambda: [{"id": "st-1", "context": "LMAO", "times_seen": 3}]
        h.media_id_for = lambda sticker_id, phone_number_id: "MEDIA-" + sticker_id
        self.memory, self.learned = "", []
        h.get_memory = lambda contact_id: self.memory
        h.maybe_learn = lambda contact_id: self.learned.append(contact_id) or "not yet"

        def fake_brain(texts, history=None, stickers=None, memory="", **_):
            self.model_calls.append((texts, history))
            self.given_memory = memory
            self.offered_stickers = stickers
            reply = "nice, Kigali in December is a vibe"
            return {"action": "reply", "reply_text": reply,
                    "replies": [{"reply_to": len(texts), "text": reply}],
                    "reason": "casual chat", "matched_knowledge": []}

        h.process_message = fake_brain

        def ok_post(url, headers=None, json=None, timeout=None):
            sent.append((url, json))
            return FakeResponse()

        httpx_stub.post = ok_post

    def tearDown(self):
        for name, value in self.originals.items():
            setattr(whatsapp_handler, name, value)
        httpx_stub.post = self.original_post

    def save_message(self, direction="inbound", body="", wa_message_id=None,
                     status="sent", **kwargs):
        self.rows.append({"direction": direction, "body": body,
                          "wa_message_id": wa_message_id, "status": status})
        return {"id": f"msg-{len(self.rows)}"}

    def payload(self, text="hey bot", msg_id="wamid.IN"):
        return webhook(
            {"from_user_id": self.BSUID, "id": msg_id, "timestamp": "1",
             "type": "text", "text": {"body": text}},
            {"profile": {"name": "youfoundme.e"}, "user_id": self.BSUID},
        )

    def media_payload(self, kind, media, msg_id="wamid.MEDIA"):
        return webhook(
            {"from_user_id": self.BSUID, "id": msg_id, "timestamp": "1",
             "type": kind, kind: media},
            {"profile": {"name": "youfoundme.e"}, "user_id": self.BSUID},
        )

    def test_notes_about_this_person_reach_the_model_and_learning_runs(self):
        self.use_settings({"reply_mode": "automatic"})
        self.memory = "Ayomide lands in Kigali on 18 December."
        result = whatsapp_handler.handle_incoming(self.payload("any tips?", "wamid.MEM"))
        self.assertEqual(self.given_memory, "Ayomide lands in Kigali on 18 December.")
        self.assertEqual(result["status"], "auto_replied")
        self.assertEqual(self.learned, ["contact-1"])

    def test_learning_problems_never_stop_a_reply(self):
        def broken(contact_id):
            raise RuntimeError("table missing")
        whatsapp_handler.get_memory = broken
        whatsapp_handler.maybe_learn = broken
        self.use_settings({"reply_mode": "automatic"})
        result = whatsapp_handler.handle_incoming(self.payload("hey", "wamid.BRK"))
        self.assertEqual(result["status"], "auto_replied")
        self.assertEqual(self.given_memory, "")
        self.assertTrue(sent)

    def test_voice_note_is_transcribed_and_answered(self):
        self.use_settings({"reply_mode": "automatic"})
        result = whatsapp_handler.handle_incoming(self.media_payload(
            "audio", {"id": "AUDIO1", "mime_type": "audio/ogg; codecs=opus", "voice": True},
            "wamid.VOICE"))
        self.assertEqual(result["status"], "auto_replied")
        self.assertEqual(self.rows[0]["body"], "[voice note] I'm outside, come down")
        self.assertEqual(self.model_calls[0][0], ["[voice note] I'm outside, come down"])
        self.assertEqual(sent[0][1]["context"], {"message_id": "wamid.VOICE"})

    def test_voice_note_that_cant_be_transcribed_is_still_saved(self):
        self.use_settings({"reply_mode": "automatic"})
        whatsapp_handler.transcribe_audio = lambda data, mime: None
        whatsapp_handler.handle_incoming(self.media_payload(
            "audio", {"id": "AUDIO2", "mime_type": "audio/ogg"}))
        self.assertEqual(self.rows[0]["body"], "[voice note]")

    def test_incoming_sticker_is_saved_with_what_was_being_said(self):
        self.use_settings({"reply_mode": "automatic"})
        self.rows.append({"direction": "inbound", "body": "the guy can't take banter",
                          "status": "sent"})
        sticker = {"id": "STK1", "sha256": "abc", "mime_type": "image/webp", "animated": False}
        whatsapp_handler.handle_incoming(self.media_payload("sticker", sticker, "wamid.STK"))
        self.assertEqual(self.saved_stickers, [(sticker, "the guy can't take banter")])
        self.assertEqual(self.rows[1]["body"], "[sticker]")

    def test_bot_sends_a_saved_sticker_when_the_model_picks_one(self):
        self.use_settings({"reply_mode": "automatic"})
        whatsapp_handler.process_message = lambda texts, history=None, stickers=None, **_: {
            "action": "reply", "reply_text": "LMAO", "replies": [{"reply_to": 1, "text": "LMAO"}],
            "sticker": stickers[0]["label"], "reason": "banter", "matched_knowledge": []}
        result = whatsapp_handler.handle_incoming(self.payload("he can't take banter", "wamid.B"))
        self.assertTrue(result["send_result"]["sent"])
        self.assertEqual(sent[0][1]["text"]["body"], "LMAO")
        self.assertEqual(sent[1][1]["type"], "sticker")
        self.assertEqual(sent[1][1]["sticker"], {"id": "MEDIA-st-1"})
        self.assertEqual(sent[1][1]["recipient"], self.BSUID)
        self.assertEqual(self.rows[-1], {"direction": "outbound", "body": "[sticker]",
                                         "wa_message_id": None, "status": "sent"})

    def test_sticker_in_gets_a_fitting_sticker_back_even_after_a_recent_one(self):
        self.use_settings({"reply_mode": "automatic"})
        whatsapp_handler.list_stickers = lambda: [
            {"id": "theirs", "sha256": "abc", "context": "", "times_seen": 9},
            {"id": "sleepy", "sha256": "zzz", "context": "goodnight, going to bed", "times_seen": 5},
            {"id": "laugh", "sha256": "lol", "context": "that banter was crazy", "times_seen": 2},
        ]
        self.rows.append({"direction": "inbound", "body": "the banter tonight", "status": "sent"})
        self.rows.append({"direction": "outbound", "body": "[sticker]", "status": "sent"})
        sticker = {"id": "STK1", "sha256": "abc", "mime_type": "image/webp"}
        whatsapp_handler.handle_incoming(self.media_payload("sticker", sticker, "wamid.STK"))
        self.assertEqual([o["label"] for o in self.offered_stickers], ["s1", "s2"])
        self.assertEqual(sent[0][1]["type"], "text")
        self.assertEqual(sent[1][1]["sticker"], {"id": "MEDIA-laugh"})

    def test_message_is_saved_before_the_sticker_is_downloaded(self):
        self.use_settings({"reply_mode": "automatic"})
        seen = []
        whatsapp_handler.save_sticker = lambda sticker, context: seen.append(len(self.rows))
        whatsapp_handler.handle_incoming(self.media_payload(
            "sticker", {"id": "STK2", "sha256": "def"}, "wamid.STK2"))
        self.assertEqual(seen, [1])

    def test_no_sticker_offered_right_after_one_was_sent(self):
        self.use_settings({"reply_mode": "automatic"})
        self.rows.append({"direction": "outbound", "body": "[sticker]", "status": "sent"})
        whatsapp_handler.handle_incoming(self.payload("haha", "wamid.H"))
        self.assertEqual(self.offered_stickers, [])

    def test_saved_stickers_are_offered_to_the_model(self):
        self.use_settings({"reply_mode": "automatic"})
        whatsapp_handler.handle_incoming(self.payload("haha", "wamid.H"))
        self.assertEqual(self.offered_stickers, [{"label": "s1", "context": "LMAO"}])

    def use_settings(self, agent):
        whatsapp_handler.supabase = FakeSupabase({"agent_settings": [agent], "contact_settings": []})

    def test_automatic_mode_replies_to_username_sender(self):
        self.use_settings({"reply_mode": "automatic", "is_paused": False})
        result = whatsapp_handler.handle_incoming(self.payload())
        self.assertEqual(result["status"], "auto_replied")
        self.assertTrue(result["send_result"]["sent"])
        url, body = sent[0]
        self.assertEqual(url, "https://graph.example/999/messages")
        self.assertEqual(body["recipient"], self.BSUID)
        self.assertEqual(body["text"]["body"], "nice, Kigali in December is a vibe")
        self.assertEqual(self.audit[-1]["action"], "auto_replied")

    def test_reply_quotes_the_message_it_answers(self):
        self.use_settings({"reply_mode": "automatic"})
        whatsapp_handler.handle_incoming(self.payload("hey", "wamid.ONE"))
        self.assertEqual(sent[0][1]["context"], {"message_id": "wamid.ONE"})

    def test_model_sees_the_earlier_chat(self):
        self.use_settings({"reply_mode": "automatic"})
        self.rows += [
            {"direction": "inbound", "body": "A friend is coming to Kigali", "status": "sent"},
            {"direction": "outbound", "body": "oh nice, who?", "status": "sent"},
            {"direction": "inbound", "body": "Ayomide, on the 18th", "status": "sent"},
            {"direction": "outbound", "body": "unsent draft", "status": "draft"},
            {"direction": "outbound", "body": "got it", "status": "sent"},
        ]
        whatsapp_handler.handle_incoming(self.payload("any tips for them?", "wamid.NEW"))
        text, history = self.model_calls[0]
        self.assertEqual(text, ["any tips for them?"])
        self.assertEqual(history, [
            {"role": "user", "content": "A friend is coming to Kigali"},
            {"role": "assistant", "content": "oh nice, who?"},
            {"role": "user", "content": "Ayomide, on the 18th"},
            {"role": "assistant", "content": "got it"},
        ])

    def test_burst_waits_then_tags_a_reply_to_each_text_that_needs_one(self):
        self.use_settings({"reply_mode": "automatic"})
        h = whatsapp_handler
        h.REPLY_WAIT_SECONDS = 8

        def sleep_while_another_text_arrives(seconds):
            # While "Guy" waits, the next text comes in and is saved by its own run.
            self.save_message(body="I'm on a call with my mum", wa_message_id="wamid.2")

        h.time = types.SimpleNamespace(sleep=sleep_while_another_text_arrives, monotonic=lambda: 0.0)
        first = h.handle_incoming(self.payload("Guy", "wamid.1"))
        self.assertEqual(first["status"], "batched")
        self.assertEqual(sent, [])

        # The middle text was overtaken too, so only the newest text's run answers.
        h.process_message = lambda texts, history=None, stickers=None, **_: (
            self.model_calls.append((texts, history)) or {
                "action": "reply", "reply_text": "Okay\nAt night?",
                "replies": [{"reply_to": 2, "text": "Okay"},
                            {"reply_to": 3, "text": "At night?"}],
                "reason": "casual chat", "matched_knowledge": []})
        h.time = types.SimpleNamespace(sleep=lambda seconds: None, monotonic=lambda: 0.0)
        last = h.handle_incoming(self.payload("7 pm Sawa", "wamid.3"))
        self.assertEqual(last["status"], "auto_replied")
        self.assertEqual(self.model_calls[0][0], ["Guy", "I'm on a call with my mum", "7 pm Sawa"])
        # Two replies, each quoting the text it answers; "Guy" gets none.
        self.assertEqual([(b["text"]["body"], b["context"]["message_id"]) for _, b in sent],
                         [("Okay", "wamid.2"), ("At night?", "wamid.3")])
        self.assertTrue(last["send_result"]["sent"])
        self.assertEqual([r["body"] for r in self.rows if r["direction"] == "outbound"],
                         ["Okay", "At night?"])

    def test_text_already_answered_gets_no_second_reply(self):
        self.use_settings({"reply_mode": "automatic"})

        def sleep_while_bot_answers(seconds):
            # A newer text came in and its run answered both.
            self.rows.append({"direction": "inbound", "body": "newer", "wa_message_id": "wamid.NEWER",
                              "status": "sent"})
            self.rows.append({"direction": "outbound", "body": "already answered",
                              "status": "sent"})

        whatsapp_handler.REPLY_WAIT_SECONDS = 8
        whatsapp_handler.time = types.SimpleNamespace(sleep=sleep_while_bot_answers, monotonic=lambda: 0.0)
        result = whatsapp_handler.handle_incoming(self.payload())
        self.assertEqual(result["status"], "batched")
        self.assertEqual(sent, [])

    def test_text_sent_while_the_last_reply_was_written_still_gets_answered(self):
        # "Hi" was answered with "hey", but "How're you?" came in while that
        # answer was being written, so it was saved before "hey".
        self.use_settings({"reply_mode": "automatic"})
        self.rows += [
            {"direction": "inbound", "sender": "contact", "body": "Hi",
             "wa_message_id": "wamid.HI", "status": "sent"},
        ]
        whatsapp_handler.REPLY_WAIT_SECONDS = 8

        def sleep_while_old_reply_lands(seconds):
            self.rows.append({"direction": "outbound", "sender": "ai", "body": "hey 👋",
                              "wa_message_id": None, "status": "sent"})

        whatsapp_handler.time = types.SimpleNamespace(sleep=sleep_while_old_reply_lands, monotonic=lambda: 0.0)
        result = whatsapp_handler.handle_incoming(self.payload("How're you?", "wamid.HRU"))
        self.assertEqual(result["status"], "auto_replied")
        texts, history = self.model_calls[-1]
        self.assertEqual(texts, ["How're you?"])
        self.assertEqual([t["content"] for t in history][-2:], ["Hi", "hey 👋"])
        self.assertEqual(sent[-1][1]["context"]["message_id"], "wamid.HRU")

    def test_answer_is_dropped_when_a_newer_text_came_in_while_thinking(self):
        self.use_settings({"reply_mode": "automatic"})
        h = whatsapp_handler

        def brain_while_they_type(texts, history=None, stickers=None, **_):
            self.model_calls.append((texts, history))
            if len(self.model_calls) == 1:
                self.save_message(direction="inbound", body="How're you?", wa_message_id="wamid.HRU")
            reply = "hey 👋 I'm good, you?"
            return {"action": "reply", "reply_text": reply,
                    "replies": [{"reply_to": len(texts), "text": reply}],
                    "reason": "casual chat", "matched_knowledge": []}

        h.process_message = brain_while_they_type
        first = h.handle_incoming(self.payload("Hi", "wamid.HI"))
        self.assertEqual(first["status"], "batched")
        self.assertEqual(sent, [])

        # The newer text's own run answers both, quoting the newest.
        self.rows.pop()  # its webhook saves it again below
        second = h.handle_incoming(self.payload("How're you?", "wamid.HRU"))
        self.assertEqual(second["status"], "auto_replied")
        self.assertEqual(self.model_calls[-1][0], ["Hi", "How're you?"])
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0][1]["context"]["message_id"], "wamid.HRU")

    def test_draft_mode_saves_draft_and_sends_nothing(self):
        self.use_settings({"reply_mode": "draft"})
        result = whatsapp_handler.handle_incoming(self.payload())
        self.assertEqual(result["status"], "drafted")
        self.assertEqual(sent, [])
        self.assertEqual(self.rows[-1]["status"], "draft")

    def test_escalation_sends_acknowledgement(self):
        self.use_settings({"reply_mode": "automatic"})
        whatsapp_handler.process_message = lambda text, history=None, stickers=None, **_: {
            "action": "escalate", "reason": "needs a human", "matched_knowledge": []}
        result = whatsapp_handler.handle_incoming(self.payload())
        self.assertEqual(result["status"], "escalated")
        self.assertEqual(sent[0][1]["recipient"], self.BSUID)
        self.assertEqual(sent[0][1]["context"], {"message_id": "wamid.IN"})
        self.assertEqual(whatsapp_handler.supabase.inserted[0][0], "escalation_queue")
        self.assertEqual(len(sent), 1)  # no owner number set, so nothing is forwarded

    def escalate_with_owner(self, number):
        self.use_settings({"reply_mode": "automatic"})
        whatsapp_handler.process_message = lambda text, history=None, stickers=None, **_: {
            "action": "escalate", "reason": "needs a human", "matched_knowledge": []}
        os.environ["OWNER_WHATSAPP_NUMBER"] = number
        try:
            return whatsapp_handler.handle_incoming(self.payload("can you sign this contract"))
        finally:
            del os.environ["OWNER_WHATSAPP_NUMBER"]

    def test_escalation_is_copied_to_the_owner_number(self):
        self.escalate_with_owner("+250 780 000 000")
        self.assertEqual(len(sent), 2)
        copy = sent[1][1]
        self.assertEqual(copy["to"], "250780000000")
        self.assertIn("youfoundme.e", copy["text"]["body"])
        self.assertIn("can you sign this contract", copy["text"]["body"])
        self.assertIn("needs a human", copy["text"]["body"])
        self.assertNotIn("context", copy)

    def test_owner_texting_the_bot_is_not_forwarded_to_themselves(self):
        self.escalate_with_owner(self.BSUID)
        self.assertEqual(len(sent), 1)


class ParseRepliesTests(unittest.TestCase):
    def test_json_in_a_code_fence(self):
        raw = '```json\n{"replies": [{"reply_to": 3, "text": "At night?"}, {"reply_to": 2, "text": "Okay"}]}\n```'
        self.assertEqual(assistant.parse_replies(raw, 3), [
            {"reply_to": 2, "text": "Okay"}, {"reply_to": 3, "text": "At night?"}])

    def test_plain_text_becomes_one_reply_to_the_newest_text(self):
        self.assertEqual(assistant.parse_replies("haha nice", 2),
                         [{"reply_to": 2, "text": "haha nice"}])

    def test_out_of_range_numbers_are_kept_in_range(self):
        raw = '{"replies": [{"reply_to": 9, "text": "late"}, {"reply_to": "x", "text": "odd"}]}'
        self.assertEqual(assistant.parse_replies(raw, 2),
                         [{"reply_to": 2, "text": "late\nodd"}])

    def test_newest_text_is_always_quoted(self):
        raw = '{"replies": [{"reply_to": 1, "text": "hey 👋"}]}'
        self.assertEqual(assistant.parse_replies(raw, 2), [{"reply_to": 2, "text": "hey 👋"}])

    def test_prompt_says_a_question_after_a_greeting_gets_answered(self):
        self.assertIn("How're you?", assistant._build_system_prompt("", []))

    def test_greeting_and_question_each_get_a_tagged_reply(self):
        replies = assistant.answer_greeting(
            ["Hi", "Have you eaten?"], [{"reply_to": 2, "text": "not yet o, you don chop?"}])
        self.assertEqual(replies, [{"reply_to": 1, "text": "hey 👋"},
                                   {"reply_to": 2, "text": "not yet o, you don chop?"}])

    def test_no_extra_greeting_when_the_reply_already_greets(self):
        replies = [{"reply_to": 2, "text": "hey 👋 I'm good, you?"}]
        self.assertEqual(assistant.answer_greeting(["Hi", "How are you"], replies), replies)

    def test_two_hellos_get_one_greeting(self):
        replies = [{"reply_to": 2, "text": "yo"}]
        self.assertEqual(assistant.answer_greeting(["Hi", "hey"], replies), replies)

    def test_good_morning_is_answered_in_kind(self):
        replies = assistant.answer_greeting(["Good morning!", "you up?"], [{"reply_to": 2, "text": "yeah"}])
        self.assertEqual(replies[0], {"reply_to": 1, "text": "good morning 👋"})

    def test_prompt_asks_for_a_reply_to_the_greeting_and_the_question(self):
        prompt = assistant._build_system_prompt("", [])
        self.assertIn('{"reply_to": 1, "text": "hey 👋"}', prompt)
        self.assertNotIn("send one reply that greets and answers", prompt)

    def test_broken_json_sends_nothing(self):
        self.assertEqual(assistant.parse_replies('{"replies": [{"reply_to": 1, "text": ', 1), [])


class TranscriptionTests(unittest.TestCase):
    def setUp(self):
        sent.clear()
        self.original_key, self.original_post = media.GROQ_API_KEY, httpx_stub.post

    def tearDown(self):
        media.GROQ_API_KEY, httpx_stub.post = self.original_key, self.original_post

    def test_no_key_means_no_transcription(self):
        media.GROQ_API_KEY = ""
        self.assertIsNone(media.transcribe_audio(b"audio", "audio/ogg"))
        self.assertEqual(sent, [])

    def test_voice_note_goes_to_groq_whisper(self):
        media.GROQ_API_KEY = "test-key"
        calls = []

        class Reply:
            def raise_for_status(self):
                pass

            def json(self):
                return {"text": " see you at 7 "}

        def groq_post(url, headers=None, data=None, files=None, timeout=None):
            calls.append((url, data, files))
            return Reply()

        httpx_stub.post = groq_post
        self.assertEqual(media.transcribe_audio(b"audio", "audio/ogg; codecs=opus"), "see you at 7")
        url, data, files = calls[0]
        self.assertEqual(url, "https://api.groq.com/openai/v1/audio/transcriptions")
        self.assertEqual(data["model"], "whisper-large-v3-turbo")
        self.assertEqual(files["file"][0], "voice.ogg")
        self.assertEqual(files["file"][2], "audio/ogg")


class StickerChoiceTests(unittest.TestCase):
    def test_only_offered_stickers_can_be_chosen(self):
        raw = '{"replies": [], "sticker": "s2"}'
        self.assertEqual(assistant.parse_sticker_choice(raw, ["s1", "s2"]), "s2")
        self.assertIsNone(assistant.parse_sticker_choice(raw, ["s1"]))
        self.assertIsNone(assistant.parse_sticker_choice("haha", ["s1"]))

    def test_sticker_list_appears_in_the_prompt_only_when_offered(self):
        with_stickers = assistant._build_system_prompt(
            "", [], [{"label": "s1", "context": "LMAO"}])
        self.assertIn('[s1] people sent it around: "LMAO"', with_stickers)
        self.assertNotIn("STICKERS YOU CAN SEND", assistant._build_system_prompt("", []))


class AssistantHistoryTests(unittest.TestCase):
    def test_history_to_turns_skips_unsent_and_merges_runs(self):
        rows = [
            {"direction": "inbound", "body": "Hey", "status": "sent"},
            {"direction": "inbound", "body": "You there?", "status": "sent"},
            {"direction": "outbound", "body": "draft", "status": "draft"},
            {"direction": "outbound", "body": "thrown away", "status": "discarded"},
            {"direction": "outbound", "body": "yep, here", "status": "sent"},
        ]
        self.assertEqual(assistant.history_to_turns(rows), [
            {"role": "user", "content": "Hey\nYou there?"},
            {"role": "assistant", "content": "yep, here"},
        ])

    def test_split_unanswered(self):
        rows = [
            {"direction": "inbound", "body": "a"},
            {"direction": "outbound", "body": "b"},
            {"direction": "inbound", "body": "c"},
            {"direction": "inbound", "body": "d"},
        ]
        earlier, unanswered = whatsapp_handler.split_unanswered(rows)
        self.assertEqual([r["body"] for r in earlier], ["a", "b"])
        self.assertEqual([r["body"] for r in unanswered], ["c", "d"])

    def test_process_message_sends_history_to_the_model(self):
        calls = []
        originals = (assistant._search_knowledge, assistant._get_disclosure_message,
                     assistant.generate_reply)
        assistant._search_knowledge = lambda message: []
        assistant._get_disclosure_message = lambda: ""
        assistant.generate_reply = lambda system, message, history=None: (
            calls.append((system, message, history))
            or '{"replies": [{"reply_to": 1, "text": "near Kimihurura is nice"}]}')
        try:
            history = [{"role": "user", "content": "Ayomide lands on the 18th"},
                       {"role": "assistant", "content": "got it"}]
            result = assistant.process_message("where should they stay?", history)
        finally:
            (assistant._search_knowledge, assistant._get_disclosure_message,
             assistant.generate_reply) = originals
        self.assertEqual(result["replies"], [{"reply_to": 1, "text": "near Kimihurura is nice"}])
        system, message, sent_history = calls[0]
        self.assertEqual(message, "[1] where should they stay?")
        self.assertEqual(sent_history, history)
        self.assertIn("AI assistant", system)
        self.assertNotIn("lemme check and get back", system)


if __name__ == "__main__":
    unittest.main()


class StickerAlwaysGetsATextTests(unittest.TestCase):
    def setUp(self):
        self.originals = (assistant._search_knowledge, assistant._get_disclosure_message,
                          assistant.generate_reply)
        assistant._search_knowledge = lambda message: []
        assistant._get_disclosure_message = lambda: ""

    def tearDown(self):
        (assistant._search_knowledge, assistant._get_disclosure_message,
         assistant.generate_reply) = self.originals

    def answer(self, raw, texts, stickers=None):
        assistant.generate_reply = lambda system, message, history=None: raw
        return assistant.process_message(texts, [], stickers=stickers)

    def test_hi_then_question_gets_two_tagged_replies(self):
        result = self.answer('{"replies": [{"reply_to": 2, "text": "not yet o"}]}',
                             ["Hi", "Have you eaten?"])
        self.assertEqual(result["replies"], [{"reply_to": 1, "text": "hey 👋"},
                                             {"reply_to": 2, "text": "not yet o"}])

    def test_stickers_with_no_reply_get_a_light_text_not_an_escalation(self):
        result = self.answer('{"replies": []}', ["[sticker]", "[sticker]", "[sticker]"])
        self.assertEqual(result["action"], "reply")
        self.assertEqual(result["replies"], [{"reply_to": 3, "text": "😂"}])

    def test_sticker_only_answer_still_comes_with_a_text(self):
        result = self.answer('{"replies": [], "sticker": "s1"}', ["lol"],
                             [{"label": "s1", "context": "lol"}])
        self.assertEqual(result["sticker"], "s1")
        self.assertEqual(result["replies"], [{"reply_to": 1, "text": "😂"}])

    def test_empty_answer_to_a_text_still_escalates(self):
        self.assertEqual(self.answer('{"replies": []}', ["what's your rate?"])["action"],
                         "escalate")

    def test_prompt_asks_for_a_sticker_back(self):
        prompt = assistant._build_system_prompt("", [], [{"label": "s1", "context": "lol"}])
        self.assertIn("always send one back", prompt)

    def test_closest_sticker_matches_the_chat(self):
        options = {"s1": {"context": "happy birthday"}, "s2": {"context": "see you at the match"}}
        recent = [{"body": "are you watching the match"}, {"body": "[sticker]"}]
        self.assertEqual(whatsapp_handler._closest_sticker(options, recent), "s2")
        self.assertEqual(whatsapp_handler._closest_sticker(options, [{"body": "yo"}]), "s1")
        self.assertIsNone(whatsapp_handler._closest_sticker({}, recent))

    def test_prompt_asks_for_a_text_reply_to_stickers(self):
        prompt = assistant._build_system_prompt("", [])
        self.assertIn("Always answer it with a short, light text", prompt)
        self.assertNotIn("doesn't always need a reply", prompt)


class MediaErrorTests(unittest.TestCase):
    def test_meta_error_text_is_kept(self):
        class Bad:
            status_code = 400
            text = '{"error":{"message":"Param file must be a file with one of the following types"}}'
        with self.assertRaises(RuntimeError) as caught:
            media._check(Bad(), "media upload")
        self.assertIn("media upload failed (400)", str(caught.exception))
        self.assertIn("Param file must be a file", str(caught.exception))


class SensitiveCheckTests(unittest.TestCase):
    """Sensitive words count only as whole words, so ordinary chat isn't escalated."""

    def test_words_that_only_contain_a_keyword_are_not_flagged(self):
        for text in ["What is one weakness in your design that your developer should improve?",
                     "I'll assign it to you", "there's an issue with the app", "went shopping",
                     "that's the ideal plan", "what's your opinion?", "let's investigate this"]:
            self.assertEqual(assistant._screen_for_sensitive(text), (None, None), text)

    def test_real_sensitive_words_are_still_flagged(self):
        cases = {"can you sign this for me": ("legal", "sign"),
                 "I need your signature": ("legal", "sign"),
                 "send me the OTP": ("financial", "otp"),
                 "what's your pin": ("financial", "pin"),
                 "we'll sue you": ("legal", "sue"),
                 "bank details please": ("financial", "bank"),
                 "can you confirm?": ("commitment", "confirm"),
                 "she was diagnosed last week": ("medical", "diagnose")}
        for text, expected in cases.items():
            self.assertEqual(assistant._screen_for_sensitive(text), expected, text)


class OpenConversationTests(unittest.TestCase):
    """The bot can help with any topic, with long answers kept within WhatsApp's limit."""

    def test_prompt_lets_it_help_with_any_topic(self):
        prompt = assistant._build_system_prompt("", [])
        self.assertIn("TALK ABOUT ANYTHING", prompt)
        self.assertIn("never give personal medical, legal or financial advice", prompt)

    def test_short_text_is_sent_as_it_is(self):
        self.assertEqual(whatsapp_sender.fit_whatsapp_limit("hey"), "hey")

    def test_long_text_is_cut_to_whatsapps_limit(self):
        text = whatsapp_sender.fit_whatsapp_limit("word " * 2000)
        self.assertLessEqual(len(text), whatsapp_sender.WHATSAPP_TEXT_LIMIT)
        self.assertTrue(text.endswith("word…"))
