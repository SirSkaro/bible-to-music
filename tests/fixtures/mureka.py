"""Synthetic exchanges from docs/mureka-api-contract.md. No network fallback."""

import json
from collections.abc import Callable
from urllib.request import Request

from bible_music.domain.usd import USD

ORIGIN = "https://api.mureka.ai"


class Exchanges:
    def __init__(self) -> None:
        self.charges: dict[str, USD] = {}
        self._expected: list[tuple[str, str, str | None, object]] = []
        self._received: list[tuple[str, str, str | None, object]] = []
        self._replies: list[
            tuple[tuple[int, bytes] | None, Callable[[], None] | None]
        ] = []

    def expect(
        self,
        method: str,
        path: str,
        key: str | None,
        reply: object,
        *,
        body: object = None,
        status: int = 200,
        before_reply: Callable[[], None] | None = None,
    ) -> None:
        url = ORIGIN + path if path.startswith("/") else path
        self._expected.append((method, url, f"Bearer {key}" if key else None, body))
        data = reply if isinstance(reply, bytes) else json.dumps(reply).encode()
        self._replies.append((None if reply is None else (status, data), before_reply))

    def __call__(self, request: Request) -> tuple[int, bytes]:
        body = None
        if request.data is not None:
            assert request.get_header("Content-type") == "application/json"
            body = json.loads(request.data)
        self._received.append(
            (
                request.get_method(),
                request.full_url,
                request.get_header("Authorization"),
                body,
            )
        )
        self.verify()
        reply, before = self._replies.pop(0)
        if before is not None:
            before()
        if reply is None:
            raise TimeoutError("Lost reply")
        return reply

    def verify(self) -> None:
        assert self._received == self._expected[: len(self._received)]

    def complete(self) -> None:
        assert self._received == self._expected
        assert not self._replies
