import ipaddress
from pathlib import Path
from ssl import PROTOCOL_TLS_CLIENT, SSLContext, SSLError
from urllib.parse import urlparse


def env_bool_value(value, default=False):
    if value is None:
        return default
    return value.strip().casefold() in {"1", "true", "yes"}


def _is_local_host(host, service_names=()):
    if not host:
        return False
    if host.casefold() in {"localhost", *service_names}:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def validate_database_security(host, options, vercel=False):
    if not _is_local_host(host, () if vercel else ("postgres",)):
        if options.get("sslmode") != "verify-full":
            raise RuntimeError("Remote PostgreSQL requires sslmode=verify-full.")
    ca_file = options.get("sslrootcert")
    if ca_file:
        try:
            ca_path = Path(ca_file)
            if not ca_path.is_absolute():
                raise ValueError
            SSLContext(PROTOCOL_TLS_CLIENT).load_verify_locations(cafile=str(ca_path))
        except (OSError, SSLError, ValueError):
            raise RuntimeError(
                "PostgreSQL sslrootcert must point to a valid CA certificate."
            ) from None


def validate_redis_url(value, vercel=False):
    try:
        parsed = urlparse(value)
        # Access port to reject malformed port syntax without including input in errors.
        port = parsed.port
    except ValueError:
        raise RuntimeError("REDIS_URL must be a valid Redis URL.") from None
    if parsed.scheme not in {"redis", "rediss"} or not parsed.hostname:
        raise RuntimeError("REDIS_URL must use redis:// or rediss:// with a hostname.")
    local = _is_local_host(parsed.hostname, () if vercel else ("redis",))
    if parsed.scheme == "redis" and (vercel or not local):
        raise RuntimeError("Non-local Redis requires TLS with rediss://.")
    if port is not None and not 1 <= port <= 65535:
        raise RuntimeError("REDIS_URL contains an invalid port.")
    return parsed
