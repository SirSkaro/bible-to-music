"""Acoustic arrangements used in offline performance and review examples."""

from bible_music.domain.creative_direction import (
    Authority,
    Direction,
    ProducerBrief,
    Structure,
    Treatment,
)

_ACOUSTIC = ProducerBrief(
    structure=Direction(Authority.DELEGATED),
    genre=Direction(Authority.FIXED, "Acoustic folk"),
    prompt=Direction(Authority.GUIDED, "Keep the words clear."),
)
VERSE_ONLY = Treatment(
    _ACOUSTIC, Structure.VERSE, "Acoustic folk", "Sing each line over soft guitar."
)
TERMINAL_CHORUS = Treatment(
    _ACOUSTIC, Structure.TERMINAL, "Acoustic folk", "Build to a single closing chorus."
)
REPEATED_CHORUS = Treatment(
    _ACOUSTIC, Structure.REPEATED, "Acoustic folk", "Repeat the chorus in harmony."
)
