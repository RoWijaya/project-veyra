from ipaddress import ip_address


def client_ip(remote_addr, forwarded_for, trusted_proxies):
    try:
        peer = ip_address(remote_addr)
    except (TypeError, ValueError):
        return "unknown"

    if not any(peer in network for network in trusted_proxies):
        return str(peer)

    forwarded = []
    if forwarded_for:
        try:
            forwarded = [ip_address(value.strip()) for value in forwarded_for.split(",")]
        except ValueError:
            return str(peer)
        if not forwarded:
            return str(peer)

    chain = [*forwarded, peer]
    for address in reversed(chain):
        if not any(address in network for network in trusted_proxies):
            return str(address)
    return str(peer)
