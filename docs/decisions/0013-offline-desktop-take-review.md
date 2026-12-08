# ADR 0013 · Audition and persist one local take review

**Decision.** The `bible-music` entry point takes the path to a local SQLite database. The composition root initializes the packaged schema and wires the review use cases, local audio files, and optional listener into the desktop adapter. The screen consumes application views. Qt Multimedia owns local decoding, seek, play, and pause. [Launch instructions](../../README.md#try-the-offline-take-review-screen) · [ADR 0001](0001-python-modular-monolith.md)

**Reason.** The producer can hear the evidence and return to the same assessment after restarting. SQLite holds the expected arrangement and recorded evidence for exact revisions. Opening a saved review needs the database alone. Auditioning it needs a verified location for the exact WAV. [ADR 0010](0010-local-sqlite-persistence.md) · [ADR 0016](0016-explicit-aggregate-lifecycle.md)

## Review a registered take

**Open take** retrieves a registered take by ID from SQLite. **Review selected take** asks `ListenToTake` to load that take and its arrangement for the exact audio revision. The use case checks the revision references and passes the verified WAV bytes and a neutral ID through the blind-listener port. The optional local Whisper adapter reports ordered words, estimated word times, and listener provenance. The domain applies Unicode normalization, case folding, and apostrophe normalization when comparing words, and retains the supplied words, lyric positions, and timings as evidence. The use case saves a new review and returns its ID and findings. [Listener setup](../../README.md#listen-to-one-original-wav)

**Open saved review** retrieves the recorded evidence by review ID. The desktop keeps the selected take only if both its audio and arrangement revisions match the displayed review. The audio adapter checks a candidate WAV against its revision’s SHA-256 digest. It can resolve a workspace WAV, the registered location, or a recording chosen via **Locate WAV…** for the current session. The evidence stays readable even when the review opens without a verified WAV for audition or export.

**Desktop I/O.** The window runs one background operation at a time for lookups, review, and WAV verification. The storage adapter opens a fresh SQLite connection for database access. Qt delivers completion to the window thread, where widgets and playback are updated. The screen gives progress feedback and disables conflicting actions while a task is running. A close request waits for the active operation. A failure keeps the review visible and shows the error. [Qt QThread](https://doc.qt.io/qtforpython-6/PySide6/QtCore/QThread.html)

**Playback.** For an audition window, wait for loaded, seekable media with a known duration. Seek to the start and pause on the first position notification at or after the end. The notification cadence can move the audible endpoint slightly past the requested time. The screen displays the recorded timing precision and offers whole-take playback when the review lacks a window. [Qt QMediaPlayer](https://doc.qt.io/qtforpython-6/PySide6/QtMultimedia/QMediaPlayer.html)

## Workspace audio

The workspace root is the folder containing the SQLite database. The audio adapter stores WAVs under `audio/<sha256>.wav` and publishes a complete file before returning the revision digest. A repeated write with the same bytes reuses the existing WAV. A conflicting file at that location is preserved and reported. The digest already recorded in a review also locates its workspace WAV when the database and audio folder move together.

Distinct takes can share a WAV when their bytes match. A saved review identifies the audio revision by both the take ID and the revision key.

**Export WAV…** copies the displayed review’s exact audio revision to the producer’s chosen path outside the workspace’s managed `audio/` folder. The export verifies the source again before writing and leaves the stored revision intact. Registered external paths and session locations are also eligible when the bytes match.

**Verification.** Desktop acceptance scenarios seed SQLite before the producer acts and inject a recorded listener through the application port. The production composition reviews synthetic spoken WAVs, reopens recorded evidence in a fresh session, recovers a moved external WAV, auditions a review after moving its workspace, and exports exact WAV bytes. Local audio component tests check revision verification and immutable storage. Desktop component tests use inbound port doubles to check playback and responsiveness. Player unit tests drive Qt readiness and position signals with a media double. Interactive audition covers physical audio output. [Acceptance scenarios](../../tests/acceptance/main/test_take_review.py) · [ADR 0003](0003-replay-and-live-evaluation.md) · [ADR 0012](0012-test-scope-and-quadrants.md)
