import secrets
import time

from authlib.integrations.django_client import OAuth
from channels.db import database_sync_to_async
from django.conf import settings
from django.contrib.auth import login
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme

from .models import User


def google_client():
    oauth = OAuth()
    return oauth.register(
        "google",
        client_id=settings.GOOGLE_CLIENT_ID,
        client_secret=settings.GOOGLE_CLIENT_SECRET,
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={
            "scope": "openid email profile",
            "code_challenge_method": "S256",
            "timeout": 10,
        },
    )


def local_next(request, value):
    return (
        value
        if url_has_allowed_host_and_scheme(
            value, allowed_hosts={request.get_host()}, require_https=request.is_secure()
        )
        else "/app/"
    )


def primary_login(request, user, next_url="/app/"):
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    request.session["primary_at"] = time.time()
    return redirect(local_next(request, next_url))


class AuthenticatedSessionWebsocketMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        user = scope.get("user")
        if user and user.is_authenticated:

            @database_sync_to_async
            def allowed():
                current_user = User.objects.filter(pk=user.pk, is_active=True).first()
                if current_user is None:
                    return False
                current_session = scope["session"].load()
                if str(current_user.pk) != current_session.get(
                    "_auth_user_id"
                ) or not secrets.compare_digest(
                    current_session.get("_auth_user_hash", ""), current_user.get_session_auth_hash()
                ):
                    return False
                return True

            scope["veyra_session_authorized"] = allowed
            if not await allowed():
                await send({"type": "websocket.close", "code": 4403})
                return
            closed = False

            async def protected_send(message):
                nonlocal closed
                if closed:
                    return
                if message["type"] == "websocket.send" and not await allowed():
                    closed = True
                    await send({"type": "websocket.close", "code": 4403})
                    return
                await send(message)

            return await self.app(scope, receive, protected_send)
        return await self.app(scope, receive, send)
