import threading
import time
import unittest
import tempfile
from pathlib import Path
from unittest.mock import Mock
import orchestrator

class ActionPlanTests(unittest.TestCase):
    def test_plan_requires_exact_typed_arguments(self):
        plan = orchestrator.create_action_plan("send_email", {"to":"person@example.com","subject":"Hello","body":"Body"})
        self.assertEqual(plan.name, "send_email")
        self.assertTrue(plan.requires_approval)
        with self.assertRaises(ValueError):
            orchestrator.create_action_plan("send_email", {"to":"x","subject":"y","body":"z","shell":"bad"})
    def test_gmail_read_plan_is_non_approvable_and_retry_safe(self):
        plan = orchestrator.create_action_plan("list_gmail_messages", {"max_results":"10"})
        self.assertFalse(plan.requires_approval)
        self.assertTrue(plan.retry_safe)

    def test_gmail_read_plan_rejects_unbounded_result_counts(self):
        for count in ("0", "51", "many"):
            with self.subTest(count=count), self.assertRaises(ValueError):
                orchestrator.create_action_plan("list_gmail_messages", {"max_results":count})

    def test_calendar_read_plan_is_non_approvable_and_retry_safe(self):
        plan = orchestrator.create_action_plan("list_calendar_events", {
            "time_min":"2026-12-28T10:00:00+05:30",
            "time_max":"2026-12-29T10:00:00+05:30",
            "time_zone":"Asia/Colombo",
        })
        self.assertFalse(plan.requires_approval)
        self.assertTrue(plan.retry_safe)

    def test_calendar_read_plan_rejects_unknown_timezone(self):
        with self.assertRaises(ValueError):
            orchestrator.create_action_plan("list_calendar_events", {
                "time_min":"2026-12-28T10:00+05:30", "time_max":"2026-12-28T11:00+05:30",
                "time_zone":"Pacific/Honolulu"
            })

    def test_calendar_read_plan_requires_timezone_and_forward_window(self):
        with self.assertRaises(ValueError):
            orchestrator.create_action_plan("list_calendar_events", {
                "time_min":"2026-12-28T10:00", "time_max":"2026-12-28T11:00",
                "time_zone":"Asia/Colombo"
            })
        with self.assertRaises(ValueError):
            orchestrator.create_action_plan("list_calendar_events", {
                "time_min":"2026-12-28T11:00+05:30", "time_max":"2026-12-28T10:00+05:30",
                "time_zone":"Asia/Colombo"
            })

    def test_application_allowlist_rejects_arbitrary_application(self):
        with self.assertRaises(ValueError):
            orchestrator.create_action_plan("open_application", {"app":"powershell"})
    def test_unknown_action_stays_rejected(self):
        with self.assertRaises(ValueError):
            orchestrator.create_action_plan("run_arbitrary_shell", {})

class ActionExecutionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.journal = orchestrator.ActionJournal(Path(self.temp.name) / "actions.sqlite3")
    def tearDown(self):
        self.temp.cleanup()
    def test_approval_is_checked_before_executor(self):
        plan = orchestrator.create_action_plan("send_email", {"to":"person@example.com","subject":"Hello","body":"Body"})
        executor = Mock()
        with self.assertRaises(PermissionError):
            orchestrator.execute_action(plan, {"send_email":executor}, journal=self.journal)
        executor.assert_not_called()
        self.assertEqual(self.journal.list_history(), [])
    def test_read_action_can_execute_without_approval_and_redacts_private_results(self):
        plan = orchestrator.create_action_plan("list_gmail_messages", {"max_results":"10"})
        result = orchestrator.execute_action(
            plan,
            {"list_gmail_messages": lambda args, cancel: [
                {"subject":"Private subject", "from":"person@example.com", "snippet":"Private snippet"}
            ]},
            journal=self.journal,
        )
        self.assertEqual(result[0]["subject"], "Private subject")
        record = self.journal.list_history()[0]
        self.assertEqual(record["status"], "succeeded")
        self.assertEqual(record["result"][0]["subject"], "[REDACTED]")
        self.assertEqual(record["result"][0]["from"], "[REDACTED]")
        self.assertEqual(record["result"][0]["snippet"], "[REDACTED]")

    def test_success_is_logged_with_sensitive_values_redacted(self):
        plan = orchestrator.create_action_plan("send_email", {"to":"person@example.com","subject":"Hello","body":"private body"})
        result = orchestrator.execute_action(plan, {"send_email":lambda args,cancel:{"message_id":"m-1","body":"private body"}},
                                             user_approved=True, journal=self.journal)
        self.assertEqual(result["message_id"], "m-1")
        row = self.journal.list_history()[0]
        self.assertEqual(row["status"], "succeeded")
        self.assertEqual(row["arguments"]["to"], "[REDACTED]")
        self.assertEqual(row["arguments"]["body"], "[REDACTED]")
        self.assertEqual(row["result"]["body"], "[REDACTED]")
    def test_retry_safe_action_retries_and_logs_each_attempt(self):
        plan = orchestrator.create_action_plan("get_status", {"scope":"assistant"})
        calls = {"count":0}
        def executor(args,cancel):
            calls["count"] += 1
            if calls["count"] == 1: raise RuntimeError("temporary failure")
            return {"scope":args["scope"]}
        result = orchestrator.execute_action(plan, {"get_status":executor}, retries=1, journal=self.journal)
        self.assertEqual(result["scope"], "assistant")
        self.assertEqual([r["status"] for r in self.journal.list_history()], ["succeeded","failed"])
    def test_external_actions_are_approval_gated(self):
        plan = orchestrator.create_action_plan(
            "send_whatsapp", {"recipient": "+94771234567", "message": "Hello"}
        )
        executor = Mock()
        with self.assertRaises(PermissionError):
            orchestrator.execute_action(plan, {"send_whatsapp": executor}, journal=self.journal)
        executor.assert_not_called()

    def test_extract_screen_text_is_a_sensitive_approved_action(self):
        plan = orchestrator.create_action_plan("extract_screen_text", {})
        with self.assertRaises(PermissionError):
            orchestrator.execute_action(plan, {"extract_screen_text": Mock()}, journal=self.journal)

    def test_external_action_can_use_client_bounded_timeout_without_runner_abandonment(self):
        plan = orchestrator.create_action_plan(
            "send_whatsapp", {"recipient": "+94771234567", "message": "Hello"}
        )
        result = orchestrator.execute_action(
            plan, {"send_whatsapp": lambda args, cancel: {"status": "sent"}},
            user_approved=True, timeout_seconds=None, journal=self.journal
        )
        self.assertEqual(result["status"], "sent")
        self.assertEqual(self.journal.list_history()[0]["status"], "succeeded")

    def test_non_retry_safe_action_cannot_be_retried(self):
        plan = orchestrator.create_action_plan("send_message", {"recipient":"+94771234567","message":"Hi"})
        with self.assertRaises(ValueError):
            orchestrator.execute_action(plan, {"send_message":Mock()}, user_approved=True, retries=1, journal=self.journal)
    def test_timeout_signals_cooperative_cancellation(self):
        plan = orchestrator.create_action_plan("open_application", {"app":"calculator"})
        event, started = threading.Event(), threading.Event()
        def slow(args,cancel):
            started.set()
            while not cancel.is_set(): time.sleep(0.005)
            raise orchestrator.ActionCancelled("cancelled by timeout")
        with self.assertRaises(orchestrator.ActionTimeoutError):
            orchestrator.execute_action(plan, {"open_application":slow}, timeout_seconds=0.05, cancellation=event, journal=self.journal)
        self.assertTrue(started.is_set()); self.assertTrue(event.is_set())
        self.assertEqual(self.journal.list_history()[0]["status"], "timed_out")
    def test_executor_cancellation_is_logged(self):
        plan = orchestrator.create_action_plan("open_application", {"app":"calculator"})
        def cancelled(args,event): raise orchestrator.ActionCancelled("user cancelled")
        with self.assertRaises(orchestrator.ActionCancelled):
            orchestrator.execute_action(plan, {"open_application":cancelled}, journal=self.journal)
        self.assertEqual(self.journal.list_history()[0]["status"], "cancelled")
    def test_single_memory_delete_requires_key(self):
        with self.assertRaises(ValueError):
            orchestrator.create_action_plan("delete_data", {"target":"single_memory"})
        plan = orchestrator.create_action_plan("delete_data", {"target":"single_memory","key":"name"})
        self.assertEqual(plan.arguments["key"], "name")
    def test_pre_cancelled_action_never_runs(self):
        plan = orchestrator.create_action_plan("open_application", {"app":"calculator"})
        event = threading.Event(); event.set()
        executor = Mock()
        with self.assertRaises(orchestrator.ActionCancelled):
            orchestrator.execute_action(plan, {"open_application":executor}, cancellation=event, journal=self.journal)
        executor.assert_not_called()
        self.assertEqual(self.journal.list_history()[0]["status"], "cancelled")
    def test_history_limit_is_enforced(self):
        plan = orchestrator.create_action_plan("open_application", {"app":"calculator"})
        orchestrator.execute_action(plan, {"open_application":lambda args,cancel:"ok"}, journal=self.journal)
        with self.assertRaises(ValueError): self.journal.list_history(limit=0)

if __name__ == "__main__":
    unittest.main()
