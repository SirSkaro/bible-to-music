from typing import Optional, Protocol

from bible_music.domain.arrangement import Arrangement
from bible_music.domain.artist_proposal import ArtistProposal
from bible_music.domain.creative_direction import ProducerBrief
from bible_music.domain.scripture import SongPassage


class SongWords(Protocol):
    def song_words(self, song: SongPassage) -> tuple[str, ...]:
        """Read the approved song's mapped words or raise KeyError."""
        ...


class ArrangementArtist(Protocol):
    def propose(
        self, song: SongPassage, words: tuple[str, ...], brief: ProducerBrief
    ) -> ArtistProposal: ...


class ArrangementWriter(Protocol):
    def save_arrangement(self, arrangement: Arrangement) -> None:
        """Save an approval against the same song and words, or raise KeyError if gone."""
        ...


class ArrangementReader(Protocol):
    def latest_arrangement(self, song: SongPassage) -> Optional[Arrangement]: ...
