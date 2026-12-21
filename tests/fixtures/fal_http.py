"""Synthetic examples from docs/generation-provider-comparison.md, never live traffic."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from http.client import HTTPSConnection
from io import BytesIO
from ssl import CERT_REQUIRED, SSLContext
from unittest.mock import Mock

WAV_URL = "https://v3b.fal.media/files/b/sample/original.wav"
WAV_FILE = {"url": WAV_URL, "content_type": "audio/wav"}
TOKEN = "https://rest.fal.ai/storage/auth/token?storage_type=fal-cdn-v3"
ACCOUNT = "https://api.fal.ai/v1/account/billing"
SUBMIT = "https://queue.fal.run/mureka/api/generate/song"
RESULT = "https://queue.fal.run/mureka/api/requests/job-1"
STATUS = RESULT + "/status"
ROUTES = {"request_id": "job-1", "status_url": STATUS, "response_url": RESULT}
ESTIMATE = "https://api.fal.ai/v1/models/pricing/estimate?expand=account_pricing"
ENDPOINT = "mureka/api/generate/song"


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


class FalExchanges:
    """Use the standard library HTTP serializer and parser over an in-memory socket."""

    def __init__(self) -> None:
        self._expected: list[Exchange] = []
        self._sockets: list[Mock] = []
        self._attempted = 0
        self._matched = 0

    def estimate(
        self,
        body: dict[str, str],
        price: str,
        *,
        status: int = 200,
        reply: object = None,
    ) -> None:
        self.expect(
            "POST",
            ESTIMATE,
            reply
            if reply is not None
            else {
                "status": "complete",
                "currency": "USD",
                "pricing": "account",
                "cost_total": price,
                "items": [
                    {
                        "endpoint_id": ENDPOINT,
                        "status": "complete",
                        "count": 1,
                        "basis": "input",
                        "cost_total": price,
                    }
                ],
            },
            status=status,
            body={"items": [{"endpoint_id": ENDPOINT, "input": body}]},
        )

    def account(self, username: object = "studio", *, key: str = "test-key") -> None:
        self.expect("GET", ACCOUNT, {"username": username}, authorization=f"Key {key}")

    def submit(
        self,
        body: dict[str, str],
        *,
        status: int = 200,
        reply: object = None,
        before_reply: Callable[[], None] | None = None,
    ) -> None:
        self.expect(
            "POST",
            SUBMIT,
            ROUTES | {"status": "IN_QUEUE"} if reply is None else reply,
            body=body,
            status=status,
            before_reply=before_reply,
            **{
                "X-Fal-No-Retry": "1",
                "X-Fal-Object-Lifecycle-Preference": '{"initial_acl":{"default":"forbid","rules":[]}}',
            },
        )

    def poll(
        self, state: str = "COMPLETED", *, key: str = "test-key", **changes: str
    ) -> None:
        self.expect(
            "GET",
            STATUS,
            ROUTES | {"status": state} | changes,
            status=200 if state == "COMPLETED" else 202,
            authorization=f"Key {key}",
        )

    def completed(self, reply: object, *, status: int = 200) -> None:
        self.account()
        self.poll()
        self.expect("GET", RESULT, reply, status=status)

    def token(self, token: object) -> None:
        self.expect("POST", TOKEN, {"token": token}, body={"expiration_seconds": 300})

    def download(
        self,
        reply: object,
        *,
        token: str = "temporary",
        url: str = WAV_URL,
        status: int = 200,
        declared_length: int | None = None,
        before_reply: Callable[[], None] | None = None,
    ) -> None:
        self.token(token)
        self.expect(
            "GET",
            url,
            reply,
            status=status,
            authorization=f"Bearer {token}",
            declared_length=declared_length,
            before_reply=before_reply,
        )

    def expect(
        self,
        method: str,
        url: str,
        reply: object,
        *,
        body: object = None,
        status: int = 200,
        authorization: str = "Key test-key",
        before_reply: Callable[[], None] | None = None,
        declared_length: int | None = None,
        **headers: str,
    ) -> None:
        headers["Authorization"] = authorization
        if body is not None:
            headers["Content-Type"] = "application/json"
        self._expected.append(
            Exchange(
                method, url, headers, body, reply, status, before_reply, declared_length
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
            return (
                f"HTTP/1.1 {exchange.status} Reply\r\nContent-Length: {length}\r\n\r\n".encode()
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
