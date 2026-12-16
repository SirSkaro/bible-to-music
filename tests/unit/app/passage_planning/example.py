from bible_music.domain.scripture import VerseReference

WORKED_EXAMPLE = (
    "1 At dawn the singers gathered 2 beside the river; "
    "3 then the bells rang. The choir waited; everyone listened. 4 Dr. Vale called, “Ready?”"
)


class InMemoryScripture:
    def resolve(self, reference: str) -> tuple[VerseReference, ...]:
        last = {"Example 1:1": 1, "Example 1:1–2": 2, "Example 1:1–4": 4}[reference]
        return tuple(
            VerseReference("Example", 1, verse) for verse in range(1, last + 1)
        )
