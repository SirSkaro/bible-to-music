"""One authenticated fal exchange per HTTPS connection."""

import json
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field
from functools import cache
from http.client import HTTPException, HTTPResponse, HTTPSConnection
from re import fullmatch
from ssl import SSLContext, create_default_context
from urllib.parse import urlsplit

from bible_music.app.generation.errors import RecoveryFailed
from bible_music.app.settings.commands import SupplyKeyCommand
from bible_music.app.settings.errors import CredentialUnavailable
from bible_music.app.settings.ports.inbound import SupplyKeyPort
from bible_music.domain.generation_progress import ProviderAccount

from .fal import FalEstimate
from .fal_recording import Original, require_wav

ENDPOINT = "mureka/api/generate/song"
_ESTIMATE = "https://api.fal.ai/v1/models/pricing/estimate?expand=account_pricing"


@cache
def _tls() -> SSLContext:
    return create_default_context()


@dataclass(frozen=True)
class FalService:
    """Composition supplies read costs and trusted account identity evidence."""

    connect: Callable[..., HTTPSConnection]
    supply: Callable[[Callable[[str], None]], SupplyKeyPort]
    reads_usd: str | None
    identify: Callable[[str], str | None]

    def session(self) -> "Session":
        keys: list[str] = []
        try:
            self.supply(keys.append)(SupplyKeyCommand())
        except CredentialUnavailable:
            keys.clear()
        if not keys or not fullmatch(r"[!-~]+", keys[0]):
            raise RecoveryFailed("Restore access to the fal key in Settings.")
        return Session(self, keys[0])

    def estimate(self, inputs: dict[str, str]) -> FalEstimate:
        try:
            total = self.session().estimate(inputs)
        except RecoveryFailed:
            total = None
        return FalEstimate(total, self.reads_usd, complete=total is not None)


@dataclass(frozen=True)
class Session:
    service: FalService
    key: str = field(repr=False)

    def estimate(self, inputs: dict[str, str]) -> str | None:
        reply = self._request(
            _ESTIMATE, {"items": [{"endpoint_id": ENDPOINT, "input": inputs}]}
        )
        return estimated_total(reply)

    def account(self) -> ProviderAccount:
        username = self._request("https://api.fal.ai/v1/account/billing").get(
            "username"
        )
        if isinstance(username, str) and username.strip():
            identity = self.service.identify(username)
            if identity:
                return ProviderAccount("fal", identity)
        raise RecoveryFailed("Could not establish the fal account.")

    def submit(self, inputs: dict[str, str]) -> str:
        reply = self._request(
            f"https://queue.fal.run/{ENDPOINT}",
            inputs,
            **{
                "X-Fal-No-Retry": "1",
                "X-Fal-Object-Lifecycle-Preference": '{"initial_acl":{"default":"forbid","rules":[]}}',
            },
        )
        job = request_id(reply.get("request_id"))
        validate_routes(job, reply)
        return job

    def completed(self, job: str) -> bool:
        status, reply = self._json(result_url(job) + "/status")
        validate_routes(job, reply)
        match status, reply.get("status"):
            case 202, ("IN_QUEUE" | "IN_PROGRESS"):
                return False
            case 200, "COMPLETED":
                return True
        raise RecoveryFailed("Unrecognized fal queue status.")

    def result(self, job: str) -> dict[str, object] | None:
        status, reply = self._json(result_url(job))
        match status, reply:
            case 422, {"detail": [dict(), *_]}:
                return None
            case 499, {"detail": str()}:
                return None
            case 200, {"audio": dict()}:
                return reply
        raise RecoveryFailed(
            "fal result unavailable. Check access and payload retention."
        )

    def download(self, original: Original) -> bytes:
        url = original.download_url()
        reply = self._request(
            "https://rest.fal.ai/storage/auth/token?storage_type=fal-cdn-v3",
            {"expiration_seconds": 300},
        )
        token = reply.get("token")
        if (
            token == self.key
            or not isinstance(token, str)
            or not fullmatch(r"[!-~]+", token)
        ):
            raise RecoveryFailed("No usable fal CDN token.")
        status, raw = self._exchange(
            url, {"Authorization": f"Bearer {token}"}, None, 134_217_728
        )
        if status != 200:
            raise RecoveryFailed("fal media unavailable.")
        require_wav(raw)
        return raw

    def _request(
        self, url: str, body: object = None, **headers: str
    ) -> dict[str, object]:
        status, reply = self._json(url, body, **headers)
        if status != 200:
            raise RecoveryFailed("fal request unsuccessful.")
        return reply

    def _json(
        self, url: str, body: object = None, **headers: str
    ) -> tuple[int, dict[str, object]]:
        headers["Authorization"] = f"Key {self.key}"
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode()
        status, raw = self._exchange(url, headers, data, 1_048_576)
        try:
            reply = json.loads(raw)
            if isinstance(reply, dict):
                return status, reply
        except (ValueError, RecursionError):
            pass
        raise RecoveryFailed("No usable fal reply.")

    def _exchange(
        self, url: str, headers: dict[str, str], data: bytes | None, limit: int
    ) -> tuple[int, bytes]:
        target = urlsplit(url)
        path = target.path + ("?" + target.query if target.query else "")
        try:
            with closing(
                self.service.connect(target.netloc, timeout=30, context=_tls())
            ) as connection:
                connection.request("POST" if data else "GET", path, data, headers)
                with connection.getresponse() as response:
                    return response.status, read_limited(response, limit)
        except (HTTPException, OSError, ValueError):
            pass
        raise RecoveryFailed("fal communication interrupted.")


def estimated_total(reply: dict[str, object]) -> str | None:
    match reply:
        case {
            "status": "complete",
            "currency": "USD",
            "pricing": "account",
            "cost_total": str(total),
            "items": [
                {
                    "endpoint_id": "mureka/api/generate/song",
                    "count": count,
                    "basis": "input",
                    "status": "complete",
                    "cost_total": amount,
                } as item
            ],
        } if (
            type(count) is int
            and count == 1
            and item.get("error") is None
            and amount == total
        ):
            return total
    return None


def request_id(job: object) -> str:
    if not isinstance(job, str) or not fullmatch(r"[A-Za-z0-9_-]+", job):
        raise RecoveryFailed("No usable fal request ID. Do not resubmit.")
    return job


def result_url(job: str) -> str:
    return f"https://queue.fal.run/mureka/api/requests/{request_id(job)}"


def validate_routes(job: str, reply: dict[str, object]) -> None:
    # Only this exact pair round-trips through the ledger's single opaque job ID.
    result = result_url(job)
    if (
        reply.get("request_id") != job
        or reply.get("response_url") != result
        or reply.get("status_url") != result + "/status"
    ):
        raise RecoveryFailed("Unrecognized fal queue routes.")


def read_limited(response: HTTPResponse, limit: int) -> bytes:
    length = response.length
    if length is not None and length > limit:
        raise RecoveryFailed("fal reply exceeds the size limit.")
    raw = response.read(limit + 1)
    if len(raw) > limit:
        raise RecoveryFailed("fal reply exceeds the size limit.")
    if length is not None and len(raw) != length:
        raise RecoveryFailed("fal communication interrupted.")
    return raw
