"""Optional, metadata-only owner alerts for visitor-visible Groq rate limits."""

from datetime import datetime, timezone
import json
import logging
import os
from queue import Full, Queue
import re
from threading import Lock, Thread
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener


LOG = logging.getLogger(__name__)
WEBHOOK = re.compile(r"https://discord\.com/api(?:/v10)?/webhooks/[0-9]+/[A-Za-z0-9_-]+")
_PENDING = Queue(maxsize=128)
_LOCK = Lock()
_WORKER = None


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _deliver(url, timestamp):
    content = f"Limerickster: Groq rate-limited a generation request ({timestamp})."
    req = Request(
        url + "?wait=true",
        data=json.dumps({"content": content, "allowed_mentions": {"parse": []}}).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "Limerickster-RateAlerts/1"},
        method="POST",
    )
    opener = build_opener(_NoRedirect)
    for attempt in range(3):
        try:
            with opener.open(req, timeout=3):
                return True
        except HTTPError as exc:
            delay = 0
            if exc.code == 429:
                try:
                    delay = float(exc.headers.get("Retry-After", "0"))
                except (TypeError, ValueError):
                    pass
            exc.close()
            if attempt < 2 and 0 < delay <= 30:
                time.sleep(delay)
                continue
            break
        except (OSError, URLError):
            # A request with an uncertain outcome may already have been delivered.
            break
    return False


def _send_pending():
    while True:
        url, timestamp = _PENDING.get()
        try:
            if not _deliver(url, timestamp):
                LOG.warning("groq_rate_limit_alert_not_delivered")
        except Exception:
            # A transport exception may contain the credential URL; do not log it.
            LOG.warning("groq_rate_limit_alert_not_delivered")
        finally:
            _PENDING.task_done()


def report_groq_rate_limit():
    """Record one event without reading or transmitting the user's request."""
    global _WORKER
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    LOG.warning("groq_rate_limit timestamp=%s", timestamp)
    url = os.environ.get("GROQ_RATE_LIMIT_DISCORD_WEBHOOK", "").strip()
    if not url:
        return
    if not WEBHOOK.fullmatch(url):
        LOG.warning("groq_rate_limit_alert_invalid_configuration")
        return
    with _LOCK:
        try:
            if _WORKER is None or not _WORKER.is_alive():
                _WORKER = Thread(target=_send_pending, name="groq-rate-alerts", daemon=True)
                _WORKER.start()
            _PENDING.put_nowait((url, timestamp))
        except (RuntimeError, Full):
            LOG.warning("groq_rate_limit_alert_not_queued")
