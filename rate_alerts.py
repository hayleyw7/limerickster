"""Optional, metadata-only owner alerts for visitor-visible Groq rate limits."""

from datetime import datetime, timezone
import json
import logging
import os
from queue import Full, Queue
import re
from threading import Lock, Thread
import time
from uuid import uuid4
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener


LOG = logging.getLogger(__name__)
EMAIL_ENDPOINT = "https://api.resend.com/emails"
EMAIL_ADDRESS = re.compile(r"[^\s@,;<>]+@[^\s@,;<>]+\.[^\s@,;<>]+")
_PENDING = Queue(maxsize=128)
_LOCK = Lock()
_WORKER = None


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _deliver(api_key, sender, recipient, timestamp, alert_id):
    req = Request(
        EMAIL_ENDPOINT,
        data=json.dumps({
            "from": sender,
            "to": [recipient],
            "subject": "Limerickster reached its Groq rate limit",
            "text": f"Groq rate-limited a Limerickster generation at {timestamp}.",
        }).encode(),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Idempotency-Key": alert_id,
            "User-Agent": "Limerickster-RateAlerts/1",
        },
        method="POST",
    )
    opener = build_opener(_NoRedirect)
    for attempt in range(3):
        delay = 0
        try:
            with opener.open(req, timeout=3):
                return True
        except HTTPError as exc:
            if exc.code == 429:
                try:
                    delay = float(exc.headers.get("Retry-After", "1"))
                except (TypeError, ValueError):
                    delay = 1
            elif 500 <= exc.code < 600:
                delay = 2 ** attempt
            exc.close()
        except (OSError, URLError):
            delay = 2 ** attempt
        if attempt == 2 or not 0 < delay <= 30:
            break
        time.sleep(delay)
    return False


def _send_pending():
    while True:
        event = _PENDING.get()
        try:
            if not _deliver(*event):
                LOG.warning("groq_rate_limit_alert_not_delivered")
        except Exception:
            # A transport exception may contain the request configuration; do not log it.
            LOG.warning("groq_rate_limit_alert_not_delivered")
        finally:
            _PENDING.task_done()


def report_groq_rate_limit():
    """Record one event without reading or transmitting the user's request."""
    global _WORKER
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    LOG.warning("groq_rate_limit timestamp=%s", timestamp)
    api_key = os.environ.get("GROQ_ALERT_RESEND_API_KEY", "").strip()
    if not api_key:
        return
    sender = os.environ.get("GROQ_ALERT_FROM", "onboarding@resend.dev").strip()
    recipient = os.environ.get("GROQ_ALERT_TO", "").strip()
    if (not EMAIL_ADDRESS.fullmatch(sender) or not EMAIL_ADDRESS.fullmatch(recipient)
            or not re.fullmatch(r"re_[A-Za-z0-9_-]+", api_key)):
        LOG.warning("groq_rate_limit_alert_invalid_configuration")
        return
    with _LOCK:
        try:
            if _WORKER is None or not _WORKER.is_alive():
                _WORKER = Thread(target=_send_pending, name="groq-rate-alerts", daemon=True)
                _WORKER.start()
            _PENDING.put_nowait((api_key, sender, recipient, timestamp, str(uuid4())))
        except (RuntimeError, Full):
            LOG.warning("groq_rate_limit_alert_not_queued")
