"""Bound authentication attempts and concurrent Argon2 work per instance."""

from collections import OrderedDict
from contextlib import contextmanager
from ipaddress import ip_address, ip_network
from threading import BoundedSemaphore, Lock
from time import monotonic

from fastapi import HTTPException, Request

from backend.app.config import get_setting

WINDOW = 60
MAX_SOURCES = 4096
lock = Lock()
attempts: OrderedDict[tuple[str, str], tuple[float, int]] = OrderedDict()
argon_slots = BoundedSemaphore(3)


def source_address(request: Request) -> str:
    peer = request.client.host if request.client else ""
    try:
        address = ip_address(peer)
    except ValueError:
        return "unknown"
    # Render's public ingress supplies this single-value header. Outside Render,
    # use the ASGI peer instead of trusting caller-supplied forwarded addresses.
    if get_setting("RENDER") == "true" and address.is_private:
        headers = request.headers.getlist("cf-connecting-ip")
        if len(headers) == 1:
            try:
                address = ip_address(headers[0])
            except ValueError:
                pass
    if address.version == 6:
        return str(ip_network(f"{address}/64", strict=False))
    return str(address)


def limit_auth_attempt(request: Request, *, registration: bool = False) -> None:
    now = monotonic()
    key = ("registration" if registration else "login", source_address(request))
    limit = 5 if registration else 20
    with lock:
        while attempts and next(iter(attempts.values()))[0] <= now:
            attempts.popitem(last=False)
        if key not in attempts and len(attempts) >= MAX_SOURCES:
            raise retry_after(10)
        expires, count = attempts.get(key, (now + WINDOW, 0))
        if count >= limit:
            raise retry_after(max(1, int(expires - now) + 1))
        attempts[key] = (expires, count + 1)


def retry_after(seconds: int) -> HTTPException:
    return HTTPException(
        429, "Có quá nhiều yêu cầu xác thực. Vui lòng thử lại sau.",
        headers={"Retry-After": str(seconds), "Cache-Control": "no-store"},
    )


@contextmanager
def password_slot():
    if not argon_slots.acquire(blocking=False):
        raise retry_after(2)
    try:
        yield
    finally:
        argon_slots.release()
