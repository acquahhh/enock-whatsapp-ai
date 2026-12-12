"""
Checks what the bot learns from chats: notes about each person built only
from their own chat, facts about Acquah taken only from his own replies and
held for his approval, and the rule that keeps chats apart.

Run from the backend folder:  python -m unittest discover tests
"""

import json
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for name in ["supabase_client", "openrouter_client", "persistence", "embeddings"]:
    sys.modules.setdefault(name, types.ModuleType(name))
sys.modules["supabase_client"].supabase = getattr(sys.modules["supabase_client"], "supabase", None)
for fn in ["get_or_create_conversation", "get_recent_messages"]:
    if not hasattr(sys.modules["persistence"], fn):
        setattr(sys.modules["persistence"], fn, None)
if not hasattr(sys.modules["openrouter_client"], "generate_reply"):
    sys.modules["openrouter_client"].generate_reply = None
if not hasattr(sys.modules["embeddings"], "embed_text"):
    sys.modules["embeddings"].embed_text = lambda text: [0.0] * 384

import learning  # noqa: E402


class Table:
    def __init__(self, db, name):
        self.db, self.name, self.filters, self.op, self.values = db, name, [], "select", None
        self.want_count = False

    def select(self, *args, count=None):
        self.want_count = count == "exact"
        return self

    def insert(self, values):
        self.op, self.values = "insert", values
        return self

    def update(self, values):
        self.op, self.values = "update", values
        return self

    def delete(self):
        self.op = "delete"
        return self

    def eq(self, field, value):
        self.filters.append((field, value))
        return self

    def order(self, *args, **kwargs):
        return self

    def limit(self, n):
        return self

    def _match(self, row):
        return all(row.get(f) == v for f, v in self.filters)

    def execute(self):
        rows = self.db.setdefault(self.name, [])
        if self.op == "insert":
            row = {"id": f"{self.name}-{len(rows) + 1}", "status": "pending", **self.values}
            rows.append(row)
            data = [row]
        elif self.op == "update":
            data = [r for r in rows if self._match(r)]
            for r in data:
                r.update(self.values)
        elif self.op == "delete":
            data = [r for r in rows if self._match(r)]
            self.db[self.name] = [r for r in rows if not self._match(r)]
        else:
            data = [r for r in rows if self._match(r)]
        return types.SimpleNamespace(data=data, count=len(data))


class FakeDB:
    def __init__(self):
        self.tables = {}

    def table(self, name):
        return Table(self.tables, name)


def chat(*lines):
    rows = []
    for who, text in lines:
        rows.append({
            "contact_id": "c1",
            "direction": "inbound" if who == "them" else "outbound",
            "sender": {"them": "contact", "ai": "ai", "me": "human"}[who],
            "body": text,
            "status": "sent",
        })
    return rows


class LearningTests(unittest.TestCase):
    def setUp(self):
        self.db = FakeDB()
        self.prompts = []
        self.answer = {"summary": "Ayomide, a friend from school, lands in Kigali on 18 December.",
                       "facts_about_acquah": ["I study software engineering at ALU."]}
        self.originals = {n: getattr(learning, n) for n in
                          ["supabase", "generate_reply", "get_or_create_conversation",
                           "get_recent_messages", "LEARN_EVERY"]}
        learning.supabase = self.db
        learning.LEARN_EVERY = 3
        learning.get_or_create_conversation = lambda contact_id: {"id": "conv-1"}
        learning.get_recent_messages = lambda conversation_id, limit=20: self.db.tables["messages"][-limit:]

        def fake_model(system_prompt, user_text, history):
            self.prompts.append((system_prompt, user_text))
            return json.dumps(self.answer)

        learning.generate_reply = fake_model

    def tearDown(self):
        for name, value in self.originals.items():
            setattr(learning, name, value)

    def test_waits_until_enough_new_messages(self):
        self.db.tables["messages"] = chat(("them", "yo"), ("ai", "what's good"))
        self.assertEqual(learning.maybe_learn("c1"), "not yet")
        self.assertEqual(self.prompts, [])

    def test_writes_notes_and_suggests_only_from_acquahs_own_lines(self):
        self.db.tables["messages"] = chat(
            ("them", "Ayomide lands 18 Dec"), ("ai", "nice"), ("me", "I study at ALU btw"))
        learning.maybe_learn("c1")
        self.assertIn("Kigali", learning.get_memory("c1"))
        _, transcript = self.prompts[0]
        self.assertIn("Them: Ayomide lands 18 Dec", transcript)
        self.assertIn("Acquah: I study at ALU btw", transcript)
        self.assertIn("AI: nice", transcript)
        pending = self.db.tables["knowledge_suggestions"]
        self.assertEqual([s["content"] for s in pending], ["I study software engineering at ALU."])
        self.assertEqual(pending[0]["status"], "pending")

    def test_no_facts_without_a_reply_acquah_typed(self):
        self.db.tables["messages"] = chat(("them", "he studies at ALU"), ("ai", "yep"), ("them", "cool"))
        learning.maybe_learn("c1")
        self.assertEqual(self.db.tables.get("knowledge_suggestions", []), [])
        self.assertTrue(learning.get_memory("c1"))

    def test_same_fact_is_not_suggested_twice(self):
        self.db.tables["messages"] = chat(("them", "a"), ("me", "b"), ("ai", "c"))
        learning.maybe_learn("c1")
        self.db.tables["messages"] += chat(("them", "d"), ("me", "e"), ("ai", "f"))
        learning.maybe_learn("c1")
        self.assertEqual(len(self.db.tables["knowledge_suggestions"]), 1)
        self.assertEqual(self.db.tables["contact_memory"][0]["messages_learned"], 6)

    def test_drafts_never_count_as_said(self):
        rows = chat(("them", "hi"), ("ai", "hey"))
        rows.append({"direction": "outbound", "sender": "ai", "body": "unsent draft", "status": "draft"})
        self.assertNotIn("unsent draft", learning.transcript(rows))

    def test_broken_model_answer_changes_nothing(self):
        self.db.tables["messages"] = chat(("them", "a"), ("me", "b"), ("ai", "c"))
        learning.generate_reply = lambda *a: "sorry, no"
        self.assertEqual(learning.maybe_learn("c1"), "model gave no notes")
        self.assertEqual(learning.get_memory("c1"), "")

    def test_forget_removes_the_notes(self):
        self.db.tables["messages"] = chat(("them", "a"), ("me", "b"), ("ai", "c"))
        learning.maybe_learn("c1")
        learning.forget("c1")
        self.assertEqual(learning.get_memory("c1"), "")
        self.assertEqual(len(self.db.tables["messages"]), 3)

    def test_a_suggestion_is_decided_only_once(self):
        self.db.tables["knowledge_suggestions"] = [{"id": "s1", "content": "x", "status": "pending"}]
        self.assertTrue(learning.decide_suggestion("s1", "rejected"))
        self.assertIsNone(learning.decide_suggestion("s1", "approved"))


class PromptTests(unittest.TestCase):
    def test_notes_and_privacy_rule_in_prompt(self):
        import assistant
        prompt = assistant._build_system_prompt("", [], memory="Loves Afrobeats.")
        self.assertIn("WHAT YOU REMEMBER ABOUT THIS PERSON", prompt)
        self.assertIn("Loves Afrobeats.", prompt)
        self.assertIn("PRIVACY BETWEEN CHATS", prompt)
        bare = assistant._build_system_prompt("", [])
        self.assertNotIn("WHAT YOU REMEMBER", bare)
        self.assertIn("PRIVACY BETWEEN CHATS", bare)


if __name__ == "__main__":
    unittest.main()
