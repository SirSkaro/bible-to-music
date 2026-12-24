"""One authenticated fal exchange per HTTPS connection."""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from http.client import HTTPSConnection
from re import fullmatch

from bible_music.app.generation.errors import RecoveryFailed
from bible_music.app.settings.commands import SupplyKeyCommand
from bible_music.app.settings.errors import CredentialUnavailable
from bible_music.app.settings.ports.inbound import SupplyKeyPort

from .fal import FalEstimate
from .fal_recording import Original
from .https import exchange
from .pcm import require_wav

ENDPOINT = "mureka/api/generate/song"
_ESTIMATE = "https://api.fal.ai/v1/models/pricing/estimate?expand=account_pricing"


@dataclass(frozen=True)
class FalService:
    connect: Callable[..., HTTPSConnection]
    supply: Callable[[Callable[[str], None]], SupplyKeyPort]
    reads_usd: str | None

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
        status, raw = exchange(
            self.service.connect,
            url,
            {"Authorization": f"Bearer {token}"},
            None,
            134_217_728,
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
        status, raw = exchange(self.service.connect, url, headers, data, 1_048_576)
        try:
            reply = json.loads(raw)
            if isinstance(reply, dict):
                return status, reply
        except (ValueError, RecursionError):
            pass
        raise RecoveryFailed("No usable fal reply.")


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
