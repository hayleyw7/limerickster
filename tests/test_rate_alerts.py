import json
import unittest
from unittest.mock import MagicMock, patch

import rate_alerts


EXAMPLE = "https://discord.com/api/webhooks/1234/Example_token"
STAMP = "2026-01-01T10:00:00+00:00"


class TestAlerts(unittest.TestCase):
    def test_metadata_only(self):
        with patch.object(rate_alerts, "build_opener") as opener:
            self.assertTrue(rate_alerts._deliver(EXAMPLE, STAMP))
            request = opener.return_value.open.call_args.args[0]
            self.assertEqual(request.full_url, EXAMPLE + "?wait=true")
            self.assertEqual(json.loads(request.data), {
                "content": f"Limerickster: Groq rate-limited a generation request ({STAMP}).",
                "allowed_mentions": {"parse": []},
            })

    def test_one_queue_entry_per_event(self):
        with patch.dict("os.environ", {"GROQ_RATE_LIMIT_DISCORD_WEBHOOK": EXAMPLE}), \
             patch.object(rate_alerts, "_WORKER", MagicMock()), \
             patch.object(rate_alerts, "_PENDING") as pending, self.assertLogs():
            rate_alerts.report_groq_rate_limit()
            rate_alerts.report_groq_rate_limit()
            self.assertEqual(pending.put_nowait.call_count, 2)

    def test_unconfigured_or_invalid_url_never_queues(self):
        for url in ("", "https://discord.com.example/api/webhooks/1234/token"):
            with patch.dict("os.environ", {"GROQ_RATE_LIMIT_DISCORD_WEBHOOK": url}), \
                 patch.object(rate_alerts, "_PENDING") as pending, self.assertLogs() as logs:
                rate_alerts.report_groq_rate_limit()
                pending.put_nowait.assert_not_called()
                self.assertTrue(any("groq_rate_limit timestamp=" in line for line in logs.output))
                if url:
                    self.assertNotIn(url, "\n".join(logs.output))
