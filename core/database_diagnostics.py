import errno
import socket
import ssl

DATABASE_ERROR_CATEGORIES = frozenset(
    {
        "dns",
        "timeout",
        "connection_refused",
        "tls_verification",
        "authentication",
        "connection_exhausted",
        "other",
    }
)

_MESSAGE_SIGNATURES = (
    ("dns", ("could not translate host name", "name or service not known", "temporary failure in name resolution", "no address associated with hostname")),
    ("timeout", ("connection timed out", "operation timed out", "timeout expired")),
    ("connection_refused", ("connection refused",)),
    ("tls_verification", ("certificate verify failed", "certificate verification failed", "root certificate file", "ssl error", "tls error")),
    ("authentication", ("password authentication failed", "no password supplied", "authentication failed")),
    ("connection_exhausted", ("too many clients already", "too many connections", "remaining connection slots are reserved")),
)


def classify_database_error(error):
    """Return a fixed category without exposing driver messages or connection data."""
    current = error
    seen = set()
    chain = []
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        chain.append(current)
        current = current.__cause__ or current.__context__

    for item in chain:
        sqlstate = getattr(item, "sqlstate", None)
        if not isinstance(sqlstate, str):
            sqlstate = getattr(getattr(item, "diag", None), "sqlstate", None)
        if isinstance(sqlstate, str):
            if sqlstate.startswith("28"):
                return "authentication"
            if sqlstate == "53300":
                return "connection_exhausted"

    for item in chain:
        if isinstance(item, ssl.SSLError):
            return "tls_verification"
        if isinstance(item, socket.gaierror):
            return "dns"
        if isinstance(item, (TimeoutError, socket.timeout)):
            return "timeout"
        if isinstance(item, ConnectionRefusedError) or (
            isinstance(item, OSError) and item.errno == errno.ECONNREFUSED
        ):
            return "connection_refused"

    # libpq often wraps these failures in a generic OperationalError without
    # preserving a typed cause or SQLSTATE. Inspect text only for fixed phrases;
    # never return, log, or attach the original message.
    messages = " ".join(str(item).lower() for item in chain)
    for category, signatures in _MESSAGE_SIGNATURES:
        if any(signature in messages for signature in signatures):
            return category
    return "other"
