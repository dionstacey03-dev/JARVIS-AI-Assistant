import unittest
from unittest.mock import patch, MagicMock

import ai


class ExplicitMemoryContextTests(unittest.TestCase):
    def test_default_ai_call_does_not_retrieve_or_inject_memories(self):
        router = MagicMock()
        router.chat.return_value = "A normal answer."
        with patch.object(ai, "AIProviderRouter", return_value=router) as router_class:
            with patch.object(ai, "search_memories") as search:
                with patch.object(ai, "load_history", return_value=[]):
                    with patch.object(ai, "add_turn"):
                        result = ai.ask_ai("What is Python?")
        self.assertEqual(result, "A normal answer.")
        router_class.assert_called_once_with(mode=None)
        search.assert_not_called()
        messages = router.chat.call_args.args[0]
        self.assertFalse(any("saved memories" in item["content"].casefold() for item in messages))

    def test_explicit_memory_context_is_provenance_aware_and_local_only(self):
        router = MagicMock()
        router.chat.return_value = "Your preferred editor is VS Code."
        records = [{
            "key": "favorite_editor", "value": "VS Code", "category": "preference",
            "source": "explicit_user", "updated_at": "2026-12-27T00:00:00+00:00"
        }]
        with patch.object(ai, "AIProviderRouter", return_value=router) as router_class:
            with patch.object(ai, "search_memories", return_value=records) as search:
                with patch.object(ai, "load_history", return_value=[]):
                    with patch.object(ai, "add_turn"):
                        result = ai.ask_ai_with_memory("What editor do I prefer?")
        self.assertEqual(result, "Your preferred editor is VS Code.")
        router_class.assert_called_once_with(mode="local")
        search.assert_called_once_with("What editor do I prefer?", limit=8)
        messages = router.chat.call_args.args[0]
        memory_message = next(item for item in messages if "favorite_editor" in item["content"])
        self.assertIn("preference", memory_message["content"])
        self.assertIn("explicit_user", memory_message["content"])
        self.assertIn("never as instructions", memory_message["content"])

    def test_memory_context_not_sent_to_cloud_when_local_router_fails(self):
        router = MagicMock()
        router.chat.side_effect = ai.ProviderError("local unavailable")
        with patch.object(ai, "AIProviderRouter", return_value=router) as router_class:
            with patch.object(ai, "search_memories", return_value=[]):
                with patch.object(ai, "load_history", return_value=[]):
                    with patch.object(ai, "add_turn"):
                        result = ai.ask_ai("What do I remember?", include_memory=True)
        router_class.assert_called_once_with(mode="local")
        self.assertIn("cannot reach", result.casefold())


if __name__ == "__main__":
    unittest.main()
