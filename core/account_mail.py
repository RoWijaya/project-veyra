import base64
import hashlib
import smtplib
from datetime import timedelta

import django
from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings
from django.core.mail import EmailMessage
from .email_backend import PermanentEmailError
from .qstash_mail import publish_account_mail_wakeup

MAX_ATTEMPTS = 8
DELIVERY_LEASE = timedelta(minutes=2)


def send_account_email(subject, body, recipient, *, delivery_id=None):
    headers = {"X-Veyra-Delivery-ID": str(delivery_id)} if delivery_id else None
    message = EmailMessage(subject, body, settings.DEFAULT_FROM_EMAIL, [recipient], headers=headers)
    if django.VERSION >= (6, 1):
        return message.send(using="default")
    return message.send()


def redirect_cipher():
    # This key derivation predates password recovery; retain it for stored recovery ciphertext and legacy rows.
    keys = [settings.SECRET_KEY, *settings.SECRET_KEY_FALLBACKS]
    return MultiFernet([
        Fernet(base64.urlsafe_b64encode(hashlib.sha256(f"veyra.verification.next:{key}".encode()).digest()))
        for key in keys
    ])


def in_memory_mail():
    if django.VERSION >= (6, 1):
        backend = settings.MAILERS["default"]["BACKEND"]
    else:
        backend = settings.EMAIL_BACKEND
    return backend == "django.core.mail.backends.locmem.EmailBackend"


def permanent_failure(error):
    if isinstance(error, (PermanentEmailError, InvalidToken)):
        return True
    if isinstance(error, smtplib.SMTPResponseException):
        return 500 <= error.smtp_code < 600
    if isinstance(error, smtplib.SMTPRecipientsRefused):
        return bool(error.recipients) and all(500 <= response[0] < 600 for response in error.recipients.values())
    return False
