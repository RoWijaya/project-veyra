import json

from django.conf import settings
from django.http import Http404, HttpResponse, HttpResponseNotAllowed, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from qstash import Receiver

from .account_mail_batch import deliver_account_mail_batch
from .observability import logger

MAIL_BATCH_LIMIT = 3


@csrf_exempt
def qstash_account_mail(request):
    if not settings.QSTASH_MAIL_ENABLED:
        raise Http404
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    body = request.body
    signature = request.headers.get("Upstash-Signature", "")
    if not signature or len(body) > 256:
        return HttpResponse(status=401)
    try:
        Receiver(
            current_signing_key=settings.QSTASH_CURRENT_SIGNING_KEY,
            next_signing_key=settings.QSTASH_NEXT_SIGNING_KEY,
        ).verify(
            signature=signature,
            body=body.decode("utf-8"),
            url=settings.QSTASH_ENDPOINT_URL,
        )
    except Exception:
        return HttpResponse(status=401)
    try:
        payload = json.loads(body)
    except (UnicodeDecodeError, ValueError):
        return HttpResponse(status=400)
    if payload != {"task": "account_mail"}:
        return HttpResponse(status=400)
    try:
        processed = deliver_account_mail_batch(limit=MAIL_BATCH_LIMIT)
    except Exception:
        logger.error(
            "QStash account-mail batch failed",
            extra={"event": "account_mail.qstash_batch_failed"},
            exc_info=True,
        )
        return HttpResponse(status=503)
    return JsonResponse({"status": "ok", "processed": processed})
