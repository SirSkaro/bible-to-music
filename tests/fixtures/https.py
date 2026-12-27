"""Offline HTTP for synthetic examples and sanitized observations."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from http.client import HTTPSConnection
from io import BytesIO
from ssl import CERT_REQUIRED, SSLContext
from unittest.mock import Mock


@dataclass
class Exchange:
    method: str
    url: str
    headers: dict[str, str]
    body: object
    reply: object
    status: int
    before_reply: Callable[[], None] | None
    declared_length: int | None
    retry_after: str | None


class HttpsExchanges:
    """Use the standard library HTTP serializer and parser over an in-memory socket."""

    def __init__(self) -> None:
        self._expected: list[Exchange] = []
        self._sockets: list[Mock] = []
        self._attempted = 0
        self._matched = 0

    def expect(
        self,
        method: str,
        url: str,
        reply: object,
        *,
        body: object = None,
        status: int = 200,
        authorization: str | None = None,
        before_reply: Callable[[], None] | None = None,
        declared_length: int | None = None,
        retry_after: str | None = None,
        **headers: str,
    ) -> None:
        if authorization is not None:
            headers["Authorization"] = authorization
        if body is not None:
            headers["Content-Type"] = "application/json"
        self._expected.append(
            Exchange(
                method,
                url,
                headers,
                body,
                reply,
                status,
                before_reply,
                declared_length,
                retry_after,
            )
        )

    def __call__(
        self, host: str, *, timeout: int, context: SSLContext
    ) -> HTTPSConnection:
        self._attempted += 1
        assert timeout == 30
        assert context.check_hostname and context.verify_mode == CERT_REQUIRED
        assert self._expected, f"Unexpected request to {host}"
        exchange = self._expected.pop(0)
        connection = HTTPSConnection(host, timeout=timeout, context=context)
        sock = Mock()
        self._sockets.append(sock)
        connection.sock = sock
        connection.auto_open = False
        wire = BytesIO()
        sock.sendall.side_effect = wire.write

        def respond() -> bytes:
            head, _, data = wire.getvalue().partition(b"\r\n\r\n")
            line, *fields = head.decode().split("\r\n")
            method, path, _ = line.split()
            assert (method, f"https://{host}{path}") == (exchange.method, exchange.url)
            headers = dict(field.split(": ", 1) for field in fields)
            assert len(headers) == len(fields)
            assert headers.pop("Host") == host
            assert headers.pop("Accept-Encoding") == "identity"
            if data:
                assert headers.pop("Content-Length") == str(len(data))
            assert headers == exchange.headers
            assert (json.loads(data) if data else None) == exchange.body
            if exchange.before_reply:
                exchange.before_reply()
            self._matched += 1
            raw = exchange.reply
            if isinstance(raw, Exception):
                raise raw
            if not isinstance(raw, bytes):
                raw = json.dumps(raw).encode()
            length = (
                exchange.declared_length
                if exchange.declared_length is not None
                else len(raw)
            )
            retry = (
                ""
                if exchange.retry_after is None
                else f"Retry-After: {exchange.retry_after}\r\n"
            )
            return (
                f"HTTP/1.1 {exchange.status} Reply\r\n{retry}Content-Length: {length}\r\n\r\n".encode()
                + raw
            )

        sock.makefile.return_value = _Response(respond)
        return connection

    def complete(self) -> None:
        assert self._matched == self._attempted
        assert not self._expected
        for sock in self._sockets:
            sock.makefile.assert_called_once()
            sock.close.assert_called_once()


class _Response(BytesIO):
    """Interrupt the first read only after HTTPResponse owns the stream."""

    def __init__(self, respond: Callable[[], bytes]) -> None:
        super().__init__()
        self._respond = respond

    def readline(self, size: int = -1, /) -> bytes:
        if not self.tell():
            self.write(self._respond())
            self.seek(0)
        return super().readline(size)
