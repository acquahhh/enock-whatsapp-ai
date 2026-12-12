import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.modules.setdefault("supabase_client", types.ModuleType("supabase_client"))
sys.modules["supabase_client"].supabase = None

import conversations  # noqa: E402


class Query:
    """Filters a list of rows the way the Supabase client calls would."""

    def __init__(self, rows):
        self.rows, self.count_rows = list(rows), None

    def select(self, *args, count=None):
        self.want_count = count == "exact"
        return self

    def eq(self, field, value):
        self.rows = [r for r in self.rows if r.get(field) == value]
        return self

    def in_(self, field, values):
        self.rows = [r for r in self.rows if r.get(field) in values]
        return self

    def ilike(self, field, pattern):
        needle = pattern[1:-1].replace("\\%", "%").replace("\\_", "_").lower()
        self.rows = [r for r in self.rows if needle in (r.get(field) or "").lower()]
        return self

    def order(self, field, desc=False):
        self.rows.sort(key=lambda r: r[field], reverse=desc)
        return self

    def limit(self, n):
        self.count_rows = len(self.rows)
        self.rows = self.rows[:n]
        return self

    def range(self, start, end):
        self.rows = self.rows[start:end + 1]
        return self

    def execute(self):
        total = self.count_rows if self.count_rows is not None else len(self.rows)
        return types.SimpleNamespace(data=self.rows, count=total)


class FakeDB:
    def __init__(self, tables):
        self.tables = tables

    def table(self, name):
        return Query(self.tables.get(name, []))


CONTACTS = [
    {"id": "c1", "wa_id": "250780000001", "display_name": "Ama", "created_at": "2026-12-01"},
    {"id": "c2", "wa_id": "RW.123", "display_name": None, "created_at": "2026-12-02"},
]
MESSAGES = [
    {"id": "m1", "contact_id": "c1", "direction": "inbound", "sender": "contact",
     "body": "are we still on for 50% off?", "status": "sent", "created_at": "2026-12-10T10:00"},
    {"id": "m2", "contact_id": "c1", "direction": "outbound", "sender": "ai",
     "body": "yes, see you at 7", "status": "sent", "created_at": "2026-12-10T10:01"},
    {"id": "m3", "contact_id": "c2", "direction": "inbound", "sender": "contact",
     "body": "yo, quote me, \"hi\"", "status": "sent", "created_at": "2026-12-11T09:00"},
]


class ConversationRecordTests(unittest.TestCase):
    def setUp(self):
        conversations.supabase = FakeDB({"contacts": CONTACTS, "messages": MESSAGES})

    def test_list_shows_everyone_newest_first_with_last_message(self):
        rows = conversations.list_conversations()
        self.assertEqual([r["contact_id"] for r in rows], ["c2", "c1"])
        self.assertEqual(rows[1]["last_message"], "yes, see you at 7")
        self.assertEqual(rows[1]["message_count"], 2)

    def test_one_contact_full_chat_oldest_first(self):
        rows = conversations.contact_messages("c1")
        self.assertEqual([r["id"] for r in rows], ["m1", "m2"])

    def test_search_matches_text_and_names_the_contact(self):
        rows = conversations.search_messages("50%")
        self.assertEqual([r["id"] for r in rows], ["m1"])
        self.assertEqual(rows[0]["display_name"], "Ama")
        self.assertEqual(conversations.search_messages("x"), [])

    def test_search_pattern_escapes_wildcards(self):
        self.assertEqual(conversations.search_pattern(" 50%_off "), "%50\\%\\_off%")

    def test_export_has_every_message_with_contact_and_quotes_safely(self):
        text = conversations.export_csv()
        lines = text.strip().splitlines()
        self.assertEqual(lines[0], "time,contact,number,direction,sent_by,status,message")
        self.assertEqual(len(lines), 4)
        self.assertIn('RW.123', lines[3])
        self.assertIn('"yo, quote me, ""hi"""', lines[3])

    def test_export_for_one_contact(self):
        self.assertEqual(len(conversations.export_csv("c2").strip().splitlines()), 2)

    def test_export_pages_through_more_than_one_page(self):
        conversations.PAGE, original = 2, conversations.PAGE
        try:
            self.assertEqual(len(conversations.all_messages()), 3)
        finally:
            conversations.PAGE = original
