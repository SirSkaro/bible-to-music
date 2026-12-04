from typing import Protocol


class TakeReviewScenario(Protocol):
    def open_saved_review(self, review_id: str) -> None: ...

    def expect_revisions(
        self,
        *,
        take_id: str,
        audio_revision: str,
        arrangement_id: str,
        arrangement_revision: str,
    ) -> None: ...

    def expect_observed_words(self, words: str) -> None: ...

    def expect_single_omission(
        self, word: str, *, inferred_window_ms: tuple[int, int]
    ) -> None: ...
