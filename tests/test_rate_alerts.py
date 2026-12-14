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
