"""Script one offline fal purchase and return a known WAV inline."""

from bible_music.domain.generation_progress import GenerationProgress, GenerationReport
from bible_music.domain.generation_request import GeneratedPerformance
from bible_music.domain.production_run import Evidence, GenerationQuote, Status
from bible_music.generation_adapter.fal import FalEstimate, FalPricing


class FalStudio(FalPricing):
    def __init__(self, audio: bytes, estimates: tuple[str | None, ...]) -> None:
        super().__init__(self._check)
        self._audio = audio
        self._prices = iter(estimates)
        self.checks = 0
        self.submissions = 0

    def _check(self, inputs: dict[str, str]) -> FalEstimate:
        self.checks += 1
        assert inputs == {
            "model": "mureka-o2",
            "lyrics": "[Verse]\nBegin again today.",
            "prompt": "Muted brass",
            "gender": "female",
            "output_format": "wav",
        }
        return FalEstimate(next(self._prices), "0", complete=True)

    def submit_quoted(
        self, run_id: str, operation_id: str, quote: GenerationQuote
    ) -> tuple[GenerationReport, tuple[GeneratedPerformance, ...]]:
        self.submissions += 1
        assert quote.work.choices == 1 and quote.request.generator == self.identity()
        report = GenerationReport(Evidence(Status.ACCEPTED, "job"), ("song",))
        return report, (GeneratedPerformance("song", self._audio),)

    def retrieve(self, progress: GenerationProgress, result_id: str) -> bytes:
        raise AssertionError("The original was delivered with the reply.")
