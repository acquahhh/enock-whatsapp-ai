"""
Checks that incoming WhatsApp text messages are read correctly, including
from people who use a WhatsApp username (Meta then leaves out the phone
number), and that replies are addressed the right way.

Run from the backend folder:  python -m unittest discover tests
No database or API keys are needed: those modules are replaced with stubs.
"""

import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Stub out modules that need a database, keys or network access.
for name in ["supabase_client", "assistant", "persistence", "whatsapp_config", "httpx"]:
    sys.modules[name] = types.ModuleType(name)
sys.modules["supabase_client"].supabase = None
sys.modules["assistant"].process_message = None
sys.modules["assistant"].ESCALATION_ACKNOWLEDGEMENT = ""
for fn in ["get_or_create_contact", "get_or_create_conversation", "save_message", "write_audit_log"]:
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

import whatsapp_handler  # noqa: E402
import whatsapp_sender  # noqa: E402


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
        self.saved, self.audit = [], []
        h = whatsapp_handler
        self.originals = {name: getattr(h, name) for name in [
            "supabase", "get_or_create_contact", "get_or_create_conversation",
            "save_message", "write_audit_log", "process_message"]}
        self.original_post = httpx_stub.post

        h.get_or_create_contact = lambda wa_id, name: {"id": "contact-1", "wa_id": wa_id}
        h.get_or_create_conversation = lambda contact_id: {"id": "conv-1"}

        def save_message(**kwargs):
            self.saved.append(kwargs)
            return {"id": f"msg-{len(self.saved)}"}

        h.save_message = save_message
        h.write_audit_log = lambda **kwargs: self.audit.append(kwargs)
        h.process_message = lambda text: {
            "action": "reply", "reply_text": "yo, what's good?",
            "reason": "casual chat", "matched_knowledge": []}

        def ok_post(url, headers=None, json=None, timeout=None):
            sent.append((url, json))
            return FakeResponse()

        httpx_stub.post = ok_post

    def tearDown(self):
        for name, value in self.originals.items():
            setattr(whatsapp_handler, name, value)
        httpx_stub.post = self.original_post

    def payload(self):
        return webhook(
            {"from_user_id": self.BSUID, "id": "wamid.IN", "timestamp": "1",
             "type": "text", "text": {"body": "hey bot"}},
            {"profile": {"name": "youfoundme.e"}, "user_id": self.BSUID},
        )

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
        self.assertEqual(body["text"]["body"], "yo, what's good?")
        self.assertEqual(self.audit[-1]["action"], "auto_replied")

    def test_draft_mode_saves_draft_and_sends_nothing(self):
        self.use_settings({"reply_mode": "draft"})
        result = whatsapp_handler.handle_incoming(self.payload())
        self.assertEqual(result["status"], "drafted")
        self.assertEqual(sent, [])
        self.assertEqual(self.saved[-1]["status"], "draft")

    def test_escalation_sends_acknowledgement(self):
        self.use_settings({"reply_mode": "automatic"})
        whatsapp_handler.process_message = lambda text: {
            "action": "escalate", "reason": "needs a human", "matched_knowledge": []}
        result = whatsapp_handler.handle_incoming(self.payload())
        self.assertEqual(result["status"], "escalated")
        self.assertEqual(sent[0][1]["recipient"], self.BSUID)
        self.assertEqual(whatsapp_handler.supabase.inserted[0][0], "escalation_queue")


if __name__ == "__main__":
    unittest.main()
