"""Offline HTTP for synthetic examples and sanitized fal observations."""

from collections.abc import Callable

from .https import HttpsExchanges

WAV_URL = "https://v3b.fal.media/files/b/sample/original.wav"
WAV_FILE = {"url": WAV_URL, "content_type": "audio/wav"}
TOKEN = "https://rest.fal.ai/storage/auth/token?storage_type=fal-cdn-v3"
SUBMIT = "https://queue.fal.run/mureka/api/generate/song"
RESULT = "https://queue.fal.run/mureka/api/requests/job-1"
STATUS = RESULT + "/status"
ROUTES = {"request_id": "job-1", "status_url": STATUS, "response_url": RESULT}
ESTIMATE = "https://api.fal.ai/v1/models/pricing/estimate?expand=account_pricing"
ENDPOINT = "mureka/api/generate/song"


class FalExchanges(HttpsExchanges):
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
            authorization="Key test-key",
            body={"items": [{"endpoint_id": ENDPOINT, "input": body}]},
        )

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
            authorization="Key test-key",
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
        self.poll()
        self.expect("GET", RESULT, reply, status=status, authorization="Key test-key")

    def token(self, token: object) -> None:
        self.expect(
            "POST",
            TOKEN,
            {"token": token},
            body={"expiration_seconds": 300},
            authorization="Key test-key",
        )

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
