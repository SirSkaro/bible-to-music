"""An offline pair offer for accounting examples, independent of vendor pricing."""

from collections.abc import Callable
from functools import partial
from pathlib import Path

from bible_music.app.generation.errors import RecoveryFailed
from bible_music.app.generation.generation import (
    GenerateTakes,
    GeneratorSelection,
    GetGenerationHistory,
    GetGenerationOffer,
    PreviewedGenerator,
    ResumeGeneration,
)
from bible_music.app.generation.submission import QuotedJobSubmission
from bible_music.app.settings.preferences import GeneratorPreferences
from bible_music.domain.arrangement import Arrangement, ArrangementRevision
from bible_music.domain.generation_progress import GenerationProgress, GenerationReport
from bible_music.domain.generation_request import (
    GenerationRequest,
    GeneratorIdentity,
)
from bible_music.domain.production_run import GenerationQuote, RequestPrice
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.usd import USD
from bible_music.storage_adapter.arrangements import SqliteArrangementStore
from bible_music.storage_adapter.preferences import SqlitePreferences
from bible_music.storage_adapter.production_runs import SqliteProductionRuns
from bible_music.storage_adapter.sqlite import connect
from bible_music.storage_adapter.takes import SqliteTakeStore
from bible_music.storage_adapter.wavpack import WavPackCodec

SONG = SongPassage(
    PassagePlanRevision("synthetic-plan", "1"),
    ScriptureRange("synthetic-edition-1", 10, 16),
)
APPROVAL = ArrangementRevision("terminal-chorus", "1")


def approve_song(database: Path) -> None:
    with connect(database) as connection:
        connection.executescript("""
            INSERT INTO passage_plans VALUES (
                'synthetic-plan', '1', 'synthetic-edition-1', 'Song 1:1', 10, 16,
                'SENTENCE', 1, 'Synthetic', '1 we sing with joy give thanks',
                '[["we","Song 1:1","OTHER",false],["sing","Song 1:1","OTHER",false],
                  ["with","Song 1:1","OTHER",false],["joy","Song 1:1","OTHER",false],
                  ["give","Song 1:1","OTHER",false],["thanks","Song 1:1","SENTENCE",true]]'
            );
            INSERT INTO planned_song_passages VALUES
                ('synthetic-plan', '1', 10, 16, 'SENTENCE', 1, 0);
            INSERT INTO approved_arrangements (arrangement_id, revision)
                VALUES ('terminal-chorus', '1');
        """)


class PairResults:
    def identity(self) -> GeneratorIdentity:
        return GeneratorIdentity("studio", "pair")

    def retrieve(self, progress: GenerationProgress, result_id: str) -> bytes:
        raise AssertionError("An empty set has no recordings to retrieve.")


class EmptyFinalSet(PairResults):
    def reconcile(self, progress: GenerationProgress) -> GenerationReport:
        return GenerationReport(None, ())


class QuotedPair(QuotedJobSubmission, PairResults):
    """The submission reply is lost. A later check can confirm an empty final set."""

    def performance_count(self) -> int:
        return 2

    def prepare(self, approval: Arrangement) -> GenerationRequest:
        return GenerationRequest(
            approval.revision,
            self.identity(),
            " ".join(approval.scripture_words),
            approval.treatment.prompt,
            "Two voices",
        )

    def preview_price(
        self, request: GenerationRequest, performances: int
    ) -> RequestPrice:
        return RequestPrice(USD(3_000_000_000))

    check_price = preview_price

    def _prepare_job(self, quote: GenerationQuote) -> Callable[[], str]:
        def lose_reply() -> str:
            raise RecoveryFailed("No reply from the studio.")

        return lose_reply


class PairSession:
    def __init__(self, database: Path) -> None:
        connection = partial(connect, database)
        ledger = SqliteProductionRuns(connection)
        arrangements = SqliteArrangementStore(connection)
        takes = SqliteTakeStore(connection, WavPackCodec())
        pair = QuotedPair(ledger)
        identity = pair.identity()
        preferences = GeneratorPreferences(
            SqlitePreferences(connection), {identity: "Pair"}, identity
        )
        selection = GeneratorSelection(
            preferences,
            (PreviewedGenerator(pair, pair),),
            max_ledger_amount=ledger.max_ledger_amount,
        )
        self.inspect = GetGenerationOffer(ledger, selection, arrangements)
        self.generate = GenerateTakes(arrangements, ledger, selection, takes)
        recovery = {identity: EmptyFinalSet}
        self.history = GetGenerationHistory(ledger, recovery)
        self.resume = ResumeGeneration(ledger, recovery, takes)
