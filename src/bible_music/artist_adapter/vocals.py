"""A repeatable offline choice of lead vocal for each song passage."""

from bible_music.domain.arrangement import Arrangement


class OfflineVocalArtist:
    def lead_vocal(self, approval: Arrangement) -> str:
        # Vary the voice by source position without interpreting the producer's prose.
        return ("female", "male")[approval.song_passage.scripture.start % 2]
