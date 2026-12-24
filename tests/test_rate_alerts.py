import json
import unittest
from unittest.mock import MagicMock, patch

import rate_alerts


CONFIG = {"GROQ_ALERT_RESEND_API_KEY": "re_test", "GROQ_ALERT_TO": "owner@example.com"}
STAMP = "2026-01-01T10:00:00+00:00"


class TestAlerts(unittest.TestCase):
    def test_email_contains_only_delivery_addresses_and_event_metadata(self):
        with patch.object(rate_alerts, "build_opener") as opener:
            self.assertTrue(rate_alerts._deliver("re_test", "send@example.com", "owner@example.com", STAMP, "event-1"))
            request = opener.return_value.open.call_args.args[0]
            self.assertEqual(request.full_url, "https://api.resend.com/emails")
            self.assertEqual(request.get_header("Idempotency-key"), "event-1")
            self.assertEqual(json.loads(request.data), {
                "from": "send@example.com",
                "to": ["owner@example.com"],
                "subject": "Limerickster reached its Groq rate limit",
                "text": f"Groq rate-limited a Limerickster generation at {STAMP}.",
            })

    def test_each_event_has_one_queue_entry_and_a_separate_id(self):
        with patch.dict("os.environ", CONFIG, clear=True), \
             patch.object(rate_alerts, "_WORKER", MagicMock()), \
             patch.object(rate_alerts, "_PENDING") as pending, self.assertLogs():
            rate_alerts.report_groq_rate_limit()
            rate_alerts.report_groq_rate_limit()
            self.assertEqual(pending.put_nowait.call_count, 2)
            self.assertNotEqual(*(call.args[0][-1] for call in pending.put_nowait.call_args_list))

    def test_missing_or_invalid_configuration_never_queues(self):
        for env in ({}, {**CONFIG, "GROQ_ALERT_TO": "owner@example.com,other@example.com"}):
            with patch.dict("os.environ", env, clear=True), \
                 patch.object(rate_alerts, "_PENDING") as pending, self.assertLogs() as logs:
                rate_alerts.report_groq_rate_limit()
                pending.put_nowait.assert_not_called()
                self.assertTrue(any("groq_rate_limit timestamp=" in line for line in logs.output))
                self.assertNotIn("re_test", "\n".join(logs.output))
                self.assertNotIn("owner@example.com", "\n".join(logs.output))


class TestVisitorVisibleRateLimit(unittest.TestCase):
    def setUp(self):
        import ai
        import app
        self.ai = ai
        self.app = app
        self.profile = {
            "name": "Fern",
            "location": "Testville",
            "pronouns": "they/them",
            "hobby_1": "gardening",
            "hobby_2": "painting",
            "hobby_3": "reading",
            "tone": "whimsical",
        }

    @staticmethod
    def provider_rate_limit():
        from openai import RateLimitError
        response = MagicMock(status_code=429, headers={}, request=MagicMock())
        return RateLimitError(
            "Fixture upstream rate limit",
            response=response,
            body={"error": {"message": "fixture provider failure"}},
        )

    def test_upstream_failure_returns_safe_message_and_one_alert(self):
        with patch.dict("os.environ", {"GROQ_API_KEY": "fixture-key"}), \
                patch.object(self.ai, "OpenAI") as client, \
                patch.object(self.ai, "report_groq_rate_limit") as alert:
            client.return_value.chat.completions.create.side_effect = self.provider_rate_limit()
            with self.app.app.test_client() as visitor:
                response = visitor.post("/api/generate", json=self.profile)

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json(), {
            "error": "Groq rate limit reached. Wait a moment and try again.",
        })
        alert.assert_called_once_with()

    def test_rate_limit_after_usable_fallback_does_not_alert(self):
        from types import SimpleNamespace
        poem = "First line\nSecond line\nThird line\nFourth line\nFifth line"
        result = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            content=json.dumps({"limerick": poem})
        ))])
        with patch.dict("os.environ", {"GROQ_API_KEY": "fixture-key"}), \
                patch.object(self.ai, "OpenAI") as client, \
                patch.object(self.ai, "check_limerick", return_value=(poem, ["Line 1 needs one more syllable"])), \
                patch.object(self.ai, "report_groq_rate_limit") as alert:
            client.return_value.chat.completions.create.side_effect = [result, self.provider_rate_limit()]
            self.assertEqual(self.ai.generate_kit(self.profile)["limerick"], poem)
        alert.assert_not_called()

    def test_app_rate_limit_is_not_a_provider_alert(self):
        with patch.object(self.ai, "report_groq_rate_limit") as alert:
            with self.app.app.app_context():
                response, status = self.app.rate_limit_exceeded(None)
        self.assertEqual(status, 429)
        self.assertIn("Too many requests", response.get_json()["error"])
        alert.assert_not_called()


class TestDeliveryRetry(unittest.TestCase):
    def test_retry_reuses_same_idempotency_key(self):
        from email.message import Message
        from urllib.error import HTTPError
        headers = Message()
        headers["Retry-After"] = "1"
        failure = HTTPError(rate_alerts.EMAIL_ENDPOINT, 429, "fixture", headers, None)
        with patch.object(rate_alerts, "build_opener") as opener, \
                patch.object(rate_alerts.time, "sleep") as sleep:
            sender = opener.return_value.open
            sender.side_effect = [failure, MagicMock()]
            self.assertTrue(rate_alerts._deliver("re_test", "send@example.com", "owner@example.com", STAMP, "event-1"))
            self.assertEqual(sender.call_count, 2)
            for call in sender.call_args_list:
                self.assertEqual(call.args[0].get_header("Idempotency-key"), "event-1")
                self.assertEqual(json.loads(call.args[0].data)["to"], ["owner@example.com"])
            sleep.assert_called_once_with(1)
