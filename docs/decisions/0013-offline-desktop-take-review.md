# ADR 0013 · Audition and persist one local take review

**Decision.** The `bible-music` entry point requires the path to a local review database and accepts one prepared replay at launch. The composition root initializes the packaged SQLite schema and injects the review, save, and reopen use cases into the desktop adapter. The screen consumes application views and sends the matching audio revision to the replay adapter for playback. Qt Multimedia owns local decoding, seek, play and pause. [Launch examples](../../README.md#try-the-offline-take-review-screen) · [ADR 0001](0001-python-modular-monolith.md)

**Reason.** A producer can hear the evidence, save the assessment and return to it on another launch. Keeping the replay in ordinary files makes the source arrangement and the recorded observation inspectable. Opening a saved review needs the database alone. Auditioning it requires the prepared replay and its exact WAV.

## Prepared replay

A UTF-8 JSON manifest and its WAV live in the same directory. Use the checked-in [repeated chorus](../../tests/functional/main/replays/repeated-chorus/replay.json) and [single terminal chorus](../../tests/functional/main/replays/terminal-chorus/replay.json) as examples.

| Field | Meaning |
| --- | --- |
| `format` | `bible-music-replay-v1`. |
| `review_id` | A stable identity for this recorded assessment. |
| `audio` | The `take_id`, sibling WAV `file`, and lowercase SHA-256 `revision` of the WAV bytes. |
| `arrangement` | The arrangement `id` and `revision`, `plan_id`, `plan_revision`, and `edition`. The zero-based `start` and normalized `words` define the song passage. Ordered `placements` identify the `section`, `voice`, half-open absolute `start` and `stop` word positions, and explicit `repeat` flag. |
| `observation` | The recorded `take_id` and `audio_revision`, `listener`, `source` code (`FULL_MIX` or `ISOLATED_VOCAL`), and ordered `words`. Each word carries `text`, a `timing_ms` pair or null, and a `precision` code (`PRECISE`, `APPROXIMATE` or `INFERRED`). |

**Revision identity.** Assessment checks both parts of the observation's audio revision reference. Playback requires the view's take ID and audio revision to match the configured replay and rechecks the WAV digest immediately before playing it. A missing or replaced WAV disables audition while the evidence remains readable. Saving stores the assessment and evidence in SQLite. The WAV stays in the replay directory. [ADR 0010](0010-local-sqlite-persistence.md)

**Playback.** For an audition window, wait for loaded, seekable media with a known duration. Seek to the start and pause on the first position notification at or after the end. The notification cadence can move the audible endpoint slightly past the requested time. The screen displays the recorded timing precision and offers whole-take playback when the review lacks a window. [Qt QMediaPlayer](https://doc.qt.io/qtforpython-6/PySide6/QtMultimedia/QMediaPlayer.html)

**Verification.** Functional tests run offscreen with both synthetic spoken WAVs and exercise the production composition. The repeated-chorus case saves an omission and opens it through a new composition. The terminal-chorus case verifies a match. Desktop tests use inbound port doubles and check the requested playback bounds. Player unit tests drive the Qt readiness and position signals with a media double. Physical audio output is checked in an interactive desktop audition. [ADR 0012](0012-test-scope-and-quadrants.md)
