"""One bounded HTTPS exchange. The caller supplies the destination and credentials."""

from collections.abc import Callable
from contextlib import closing
from functools import cache
from http.client import HTTPException, HTTPResponse, HTTPSConnection
from ssl import SSLContext, create_default_context
from urllib.parse import urlsplit

from bible_music.app.generation.errors import RecoveryFailed


class TemporaryFailure(RecoveryFailed):
    def __init__(self, message: str, retry_after: str | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


@cache
def _tls() -> SSLContext:
    return create_default_context()


def exchange(
    connect: Callable[..., HTTPSConnection],
    url: str,
    headers: dict[str, str],
    data: bytes | None,
    limit: int,
    *,
    temporary: tuple[int, ...] = (),
) -> tuple[int, bytes]:
    target = urlsplit(url)
    path = target.path + ("?" + target.query if target.query else "")
    try:
        with closing(connect(target.netloc, timeout=30, context=_tls())) as connection:
            connection.request("POST" if data else "GET", path, data, headers)
            with connection.getresponse() as response:
                if response.status in temporary:
                    raise TemporaryFailure(
                        "Service temporarily unavailable.",
                        response.getheader("Retry-After"),
                    )
                return response.status, read_limited(response, limit)
    except (HTTPException, OSError, ValueError):
        pass
    raise TemporaryFailure("HTTPS communication interrupted.")


def read_limited(response: HTTPResponse, limit: int) -> bytes:
    length = response.length
    if length is not None and length > limit:
        raise RecoveryFailed("HTTPS reply exceeds the size limit.")
    raw = response.read(limit + 1)
    if len(raw) > limit:
        raise RecoveryFailed("HTTPS reply exceeds the size limit.")
    if length is not None and len(raw) != length:
        raise TemporaryFailure("HTTPS communication interrupted.")
    return raw
