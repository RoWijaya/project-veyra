import time

from authlib.integrations.base_client.errors import OAuthError
from django.conf import settings
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_safe
from joserfc.errors import JoseError
from requests.exceptions import RequestException

from .identity import google_client, local_next, primary_login
from .models import AuditEvent, GoogleIdentity, User


def recent_primary(request):
    password = request.POST.get("password", "")
    if request.user.has_usable_password():
        return bool(password and request.user.check_password(password))
    return time.time() - request.session.get("primary_at", 0) < 300


@never_cache
@require_POST
def google_start(request):
    def unavailable(detail, status):
        return render(request, "core/google_unavailable.html", {"detail": detail}, status=status)

    if not (
        settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET and settings.GOOGLE_REDIRECT_URI
    ):
        return unavailable("Google sign-in is unavailable here. Use email and password to continue.", 503)
    intent = request.POST.get("intent", "login")
    if intent == "link" and (not request.user.is_authenticated or not recent_primary(request)):
        return unavailable("Sign in again before connecting your Google account.", 403)
    if intent not in {"login", "link"}:
        return HttpResponse(status=400)
    request.session["google_intent"] = {
        "mode": intent,
        "user_id": request.user.pk if intent == "link" else None,
        "next": local_next(request, request.POST.get("next", "/app/")),
        "started": time.time(),
    }
    try:
        return google_client().authorize_redirect(
            request, settings.GOOGLE_REDIRECT_URI, prompt="select_account"
        )
    except (OAuthError, RequestException, ValueError):
        return unavailable("Google is temporarily unavailable. Try again or sign in with email.", 503)


@never_cache
@require_safe
def google_callback(request):
    intent = request.session.pop("google_intent", None)
    try:
        if not intent or time.time() - intent["started"] > 600:
            raise ValueError("Expired authorization")
        token = google_client().authorize_access_token(request, leeway=30)
        claims = token.get("userinfo", {})
        subject, email = claims.get("sub"), claims.get("email", "").strip().lower()
        if (
            not isinstance(subject, str)
            or not subject
            or len(subject) > 255
            or not email
            or claims.get("email_verified") is not True
        ):
            raise ValueError("Unverified identity")
        with transaction.atomic():
            identity = GoogleIdentity.objects.select_related("user").filter(subject=subject).first()
            if intent["mode"] == "link":
                if not request.user.is_authenticated or request.user.pk != intent["user_id"]:
                    raise ValueError("Linking session changed")
                if identity and identity.user_id != request.user.pk:
                    raise ValueError("Identity belongs to another account")
                linked, _ = GoogleIdentity.objects.get_or_create(
                    user=request.user, defaults={"subject": subject, "email": email}
                )
                if linked.subject != subject:
                    raise ValueError("A different Google identity is already connected")
                AuditEvent.objects.create(actor=request.user, action="account.google_linked")
                return redirect("workspace_home")
            if identity:
                user = identity.user
                if not user.is_active:
                    raise ValueError("Account disabled")
            else:
                if User.objects.filter(email=email).exists():
                    raise ValueError("Sign in to the existing account before connecting Google")
                user = User.objects.create_user(email, password=None)
                GoogleIdentity.objects.create(user=user, subject=subject, email=email)
            AuditEvent.objects.create(actor=user, action="account.google_sign_in")
        return primary_login(request, user, intent["next"])
    except (OAuthError, JoseError, RequestException, ValueError, IntegrityError, KeyError):
        return render(
            request,
            "core/auth.html",
            {
                "title": "Welcome back",
                "error": "Google sign-in could not be completed. Sign in with email "
                "to connect an existing account, or try Google again.",
            },
            status=400,
        )
