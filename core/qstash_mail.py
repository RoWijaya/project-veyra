import requests
from django.conf import settings

from .observability import logger

MAIL_BATCH_BODY = b'{"task":"account_mail"}'


def qstash_error_category(response):
    """Classify a structured QStash error without retaining its message."""
    if response is None:
        return "other"
    try:
        body = response.json()
    except ValueError:
        return "other"
    if not isinstance(body, dict) or not isinstance(body.get("error"), str):
        return "other"
    return {
        401: "authentication_rejected",
        400: "bad_request",
        429: "rate_limited",
    }.get(response.status_code, "other")


def publish_account_mail_wakeup(delivery_id):
    if not settings.QSTASH_MAIL_ENABLED or not settings.QSTASH_MAIL_PREVIEW_ENABLED:
        return
    bypass_secret = settings.VERCEL_AUTOMATION_BYPASS_SECRET
    if not bypass_secret:
        logger.error(
            "QStash mail wake-up skipped because Preview protection bypass is unavailable",
            extra={"event": "account_mail.qstash_bypass_missing"},
        )
        return
    try:
        response = requests.post(
            f"{settings.QSTASH_URL}/v2/publish/{settings.QSTASH_ENDPOINT_URL}",
            data=MAIL_BATCH_BODY,
            headers={
                "Authorization": f"Bearer {settings.QSTASH_TOKEN}",
                "Content-Type": "application/json",
                "Upstash-Retries": "3",
                "Upstash-Retry-Delay": "pow(2, retried) * 1000",
                "Upstash-Deduplication-Id": f"veyra-account-mail-{delivery_id}",
                "Upstash-Timeout": "45s",
                "Upstash-Redact-Fields": "body",
                "Upstash-Forward-x-vercel-protection-bypass": bypass_secret,
            },
            timeout=(2, 5),
            allow_redirects=False,
        )
        response.raise_for_status()
    except requests.HTTPError as error:
        response = error.response
        status_code = getattr(response, "status_code", None)
        logger.warning(
            "QStash mail publish rejected",
            extra={
                "event": "account_mail.qstash_publish_failed",
                "qstash_http_status": status_code,
                "qstash_error_category": qstash_error_category(response),
            },
        )
    except requests.RequestException:
        logger.warning(
            "QStash mail wake-up failed; scheduled sweep will retry",
            extra={"event": "account_mail.qstash_publish_failed"},
            exc_info=True,
        )
