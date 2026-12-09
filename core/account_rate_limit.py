from django.conf import settings
from django.core.cache import cache, caches
from django.core.cache.backends.redis import RedisCache
from redis.connection import parse_url as parse_redis_url
from redis.exceptions import RedisError

from .observability import logger

ATTEMPT_WINDOW = 600
INCREMENT_WITH_EXPIRY = """
local count = redis.call('INCR', KEYS[1])
if redis.call('TTL', KEYS[1]) == -1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return count
"""


def log_account_cache_failure(request, operation, error):
    if not settings.REGISTRATION_DB_DIAGNOSTICS:
        return
    cache_config = settings.CACHES["default"]
    if (
        isinstance(error, ValueError)
        and cache_config["BACKEND"] == "django.core.cache.backends.redis.RedisCache"
    ):
        try:
            parse_redis_url(cache_config["LOCATION"])
        except ValueError:
            operation = "redis_url_parse"
    route = request.resolver_match
    logger.warning(
        "Account rate limiter unavailable",
        extra={
            "event": "account.cache_failed",
            "account_cache_operation": operation,
            "request_id": getattr(request, "request_id", None),
            "route": route.route if route else "unresolved",
        },
        exc_info=True,
    )


def account_attempt_count(request, key):
    operation = "counter_add"
    try:
        backend = caches["default"]
        if isinstance(backend, RedisCache):
            operation = "counter_increment_with_expiry"
            # Reuse Django's cache key namespace and configured Redis write client.
            redis_key = backend.make_and_validate_key(key)
            client = backend._cache.get_client(redis_key, write=True)
            return client.eval(INCREMENT_WITH_EXPIRY, 1, redis_key, ATTEMPT_WINDOW)
        if cache.add(key, 1, timeout=ATTEMPT_WINDOW):
            return 1
        operation = "counter_increment"
        try:
            return cache.incr(key)
        except ValueError:
            # The key can expire between the failed add and the increment.
            operation = "counter_reinitialize"
            if cache.add(key, 1, timeout=ATTEMPT_WINDOW):
                return 1
            operation = "counter_retry_increment"
            return cache.incr(key)
    except (RedisError, ValueError) as error:
        log_account_cache_failure(request, operation, error)
        return None
