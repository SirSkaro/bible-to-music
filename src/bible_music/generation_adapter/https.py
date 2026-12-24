"""One bounded HTTPS exchange. The caller supplies the destination and credentials."""

from collections.abc import Callable
from contextlib import closing
from functools import cache
from http.client import HTTPException, HTTPResponse, HTTPSConnection
from ssl import SSLContext, create_default_context
from urllib.parse import urlsplit

from bible_music.app.generation.errors import RecoveryFailed


@cache
def _tls() -> SSLContext:
    return create_default_context()


def exchange(
    connect: Callable[..., HTTPSConnection],
    url: str,
    headers: dict[str, str],
    data: bytes | None,
    limit: int,
) -> tuple[int, bytes]:
    target = urlsplit(url)
    path = target.path + ("?" + target.query if target.query else "")
    try:
        with closing(connect(target.netloc, timeout=30, context=_tls())) as connection:
            connection.request("POST" if data else "GET", path, data, headers)
            with connection.getresponse() as response:
                return response.status, read_limited(response, limit)
    except (HTTPException, OSError, ValueError):
        pass
    raise RecoveryFailed("HTTPS communication interrupted.")


def read_limited(response: HTTPResponse, limit: int) -> bytes:
    length = response.length
    if length is not None and length > limit:
        raise RecoveryFailed("HTTPS reply exceeds the size limit.")
    raw = response.read(limit + 1)
    if len(raw) > limit:
        raise RecoveryFailed("HTTPS reply exceeds the size limit.")
    if length is not None and len(raw) != length:
        raise RecoveryFailed("HTTPS communication interrupted.")
    return raw
