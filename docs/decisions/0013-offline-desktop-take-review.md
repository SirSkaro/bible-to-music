# ADR 0013 · Audition and persist one local take review

**Decision.** The `bible-music` entry point requires the path to a local review database and accepts an optional startup replay. The composition root initializes the packaged SQLite schema and injects the saved-review query and a replay loader into the desktop adapter. **Open replay…** reads and assesses the selected manifest. Each prepared replay supplies its own take and arrangement to the assess and save use cases. The screen consumes application views. Qt Multimedia owns local decoding, seek, play and pause. [Launch examples](../../README.md#try-the-offline-take-review-screen) · [ADR 0001](0001-python-modular-monolith.md)

**Reason.** A producer can hear the evidence, save the assessment and return to it on another launch. Keeping the replay in ordinary files makes the source arrangement and the recorded observation inspectable. Opening a saved review needs the database alone. Auditioning it needs a verified location for its exact WAV.

## Prepared replay

A UTF-8 JSON manifest and its WAV live in the same directory. Use the checked-in [repeated chorus](../../tests/fixtures/replays/repeated-chorus/replay.json) and [single terminal chorus](../../tests/fixtures/replays/terminal-chorus/replay.json) as examples.

| Field | Meaning |
| --- | --- |
| `format` | `bible-music-replay-v1`. |
| `review_id` | A stable identity for this recorded assessment. |
| `audio` | The `take_id`, sibling WAV `file`, and lowercase SHA-256 `revision` of the WAV bytes. |
| `arrangement` | The arrangement `id` and `revision`, `plan_id`, `plan_revision`, and `edition`. The zero-based `start` and normalized `words` define the song passage. Ordered `placements` identify the `section`, `voice`, half-open absolute `start` and `stop` word positions, and explicit `repeat` flag. |
| `observation` | The recorded `take_id` and `audio_revision`, `listener`, `source` code (`FULL_MIX` or `ISOLATED_VOCAL`), and ordered `words`. Each word carries `text`, a `timing_ms` pair or null, and a `precision` code (`PRECISE`, `APPROXIMATE` or `INFERRED`). |

**Revision identity.** Assessment checks both parts of the observation's audio revision reference. A save also checks the arrangement revision shown in the assessment. A separate audio lookup remembers candidate paths by take and audio revision for the current session. It checks the WAV digest before audition. **Locate WAV…** verifies and registers a moved recording for the displayed review. A missing or replaced WAV disables audition while the evidence remains readable. SQLite stores the assessment and recorded evidence. [ADR 0010](0010-local-sqlite-persistence.md)

## Prepared live take

**Listen to take…** opens a UTF-8 JSON manifest beside the original WAV. Set `format` to `bible-music-live-take-v1` and supply the `audio` and `arrangement` fields described above. List each source word once in `words`. Keep internal apostrophes and hyphens and omit surrounding punctuation. List `placements` in performance order, with `repeat: true` for each intentional reuse of an earlier span. The manifest needs no recorded observation or review ID. Keep the producer's known omission and listening notes outside the input.

The `ListenToTake` command resolves the take and checks its audio and arrangement revisions, then reads and verifies the WAV. It passes the verified bytes and a neutral ID through the application's blind-listener port. The optional local Whisper adapter reports ordered words, estimated word times and listener provenance. The command compares the observation with the arrangement, saves a new review under its own ID and returns the same view used for replay. Use **Locate WAV…** after a restart to audition the saved evidence. [Listener setup](../../README.md#listen-to-one-original-wav)

Both live and replay assessment use the same lyric comparison. It compares each expected and observed word after applying Unicode normalization, case folding and apostrophe normalization. The review retains the supplied words, lyric positions and reported timing in its evidence.

The desktop acceptance scenario injects a recorded listener through the application port. Adapter tests supply a canned model response and exercise the translation of that response. The producer's separately labeled recording is used for the explicit live evaluation. [ADR 0003](0003-replay-and-live-evaluation.md)

**Desktop I/O.** The window runs one background operation at a time for opening replays, reading or saving reviews, and verifying WAV files. The storage adapter opens a fresh SQLite connection within each operation. Qt delivers completion to the window thread, where widgets and playback are updated. The screen gives progress feedback and disables conflicting actions while a task is running. A close request waits for the active operation. A failure keeps the review visible and shows the error. [Qt QThread](https://doc.qt.io/qtforpython-6/PySide6/QtCore/QThread.html)

**Playback.** For an audition window, wait for loaded, seekable media with a known duration. Seek to the start and pause on the first position notification at or after the end. The notification cadence can move the audible endpoint slightly past the requested time. The screen displays the recorded timing precision and offers whole-take playback when the review lacks a window. [Qt QMediaPlayer](https://doc.qt.io/qtforpython-6/PySide6/QtMultimedia/QMediaPlayer.html)

**Verification.** Acceptance scenarios run offscreen with synthetic spoken WAVs and the production composition. They save and reopen a review through a fresh window, recover a moved WAV, and switch to the matching terminal-chorus replay. The local audio component tests check that a different revision is rejected. Desktop component tests show that rejection and use inbound port doubles to check playback bounds and responsiveness. Player unit tests drive the Qt readiness and position signals with a media double. Physical audio output is checked in an interactive desktop audition. [Acceptance scenarios](../../tests/acceptance/main/test_take_review.py) · [ADR 0012](0012-test-scope-and-quadrants.md)

### Responsiveness measurement

Three offscreen trials per action used a generated five-minute stereo WAV at 96 kHz and 24 bits, which occupied 164.8 MiB. The file cache was warm. A separate SQLite connection held the write lock for about 500 ms after the save click. The table shows the median of the largest gaps between ticks of a 10 ms Qt timer during each action.

| Action | Synchronous I/O | Background I/O |
| --- | ---: | ---: |
| Assess replay and verify its WAV | 109 ms | 12 ms |
| Save review while another connection holds the write lock | 693 ms | 13 ms |

The contended save completed in about 690 ms with background I/O. The window processed events during the wait.
