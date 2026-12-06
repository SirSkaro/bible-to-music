# Bible Music

Bible Music is a local production workbench for turning Scripture into songs that people can memorize word for word. The producer chooses a Bible edition and a source passage, directs the music, and picks the recording to keep. The workbench’s job is to make it quicker to find performances worth hearing and easier to hear exactly where a promising take goes wrong.

A listener might transcribe *fulfillment* correctly while the singer audibly drops the first “l.” The producer needs the recording, the phrase to audition, and the option to repair or reject that take. The workbench therefore preserves the Scripture as written, the arrangement as intended, and the performance as heard. Each answers a different question in review.

## From passage to a keeper

See the [feature roadmap](docs/roadmap.md) for what works today and the milestones toward producing songs from a brief.

| Producer decision | How the workbench should respond |
| --- | --- |
| Choose the source | Resolve the translation, text edition and range. A whole book such as Titus is a **source passage**. Each contiguous span assigned to one song is a **song passage**. Reject a nonexistent chapter such as Titus 4. |
| Decide where songs end | Set every cut, pin particular cuts or delegate the plan to the artist. Choose sentence endings, sentence endings or semicolons, or any whole word. Optionally require verse ends as well. Preview conflicts, including at the final word. The approved songs cover the entire source exactly once in order. |
| Direct the artist | Set **structure**, **genre** and **generation prompt** independently to fixed, guided or delegated. Set how adventurous the artist may be about open choices, with guidance such as “let EDM lead and experiment with brass.” A fixed prompt passes verbatim. Surface conflicts between fixed instructions for the producer to resolve. Additional sung words require explicit permission. |
| Arrange and record | Capture the expected words in each section and vocal part, including declared echoes, overlapping lines and refrains. Generate full performances with Mureka or import recordings with their arrangements. Each performance is a **take**. |
| Listen and repair | First listen blind to the recording. Compare the observation against the arrangement, then perform targeted musical and pronunciation checks using the producer’s rubric. Jump to a finding when timing is available. A local SoundCraft edit or a region regeneration produces a new **audio revision** of the same take. Review the full render and its joins. |
| Audition finalists | Rank the strongest eligible recordings for **each song passage** under the same rubric revision. The default is three, pooled across genres and arrangements, with at most one revision of each distinct take. All three may be in one genre. The producer auditions the finalists, chooses a **keeper** and exports that exact WAV. |

One main run workspace should show the current passage, artist controls, selected QA model, progress, outstanding costs and remaining attempts alongside the audition queue. Settings hold provider configuration and credential references. The producer sets one dollar cap for the run and a full-generation attempt limit for each song passage. Every billable operation reserves its maximum expected cost first. A restart reconciles the original operation before more money is committed. [Production workflow and decision points](docs/workflows/production.md)

## The domain model

![Bible Music aggregates, their contents and the rules each root protects](docs/domain/domain-model.png)

The model treats Scripture music production as one bounded context. Each outlined group has a root responsible for a consistency rule. A **take** keeps its identity when repaired. An **audio revision** has identity within that take. An **audition window** is a value whose meaning comes from its endpoints and timing precision. A review names the exact revision it assessed. That distinction prevents a corrected recording from inheriting an obsolete verdict.

The diagram and the glossary use the same words as a producer auditioning a recording. A change to what *take* means belongs in that conversation, in the model and in the acceptance examples. Open the single-canvas model in diagrams.net or a compatible diagrams.net integration in PyCharm. [Editable domain model](docs/domain/domain-model.drawio) · [Ubiquitous language](docs/domain/ubiquitous-language.md) · [PyCharm diagram plugin](https://plugins.jetbrains.com/plugin/15635-diagrams-net-integration) · [Eric Evans, Domain-Driven Design Reference, mirrored copy](https://studylib.net/doc/26315235/ddd-reference-2015-03)

## Architecture

Open the [architecture diagram](docs/architecture.drawio) in diagrams.net or PyCharm’s diagrams.net integration. **Source dependencies** shows the concentric package boundaries and how adapters satisfy protocols owned by `app`. **Offline take review (runtime)** shows how prepared replays and imported takes reach review and audition.

Open the [generated module dependency matrix](docs/ground-truth/module-map.html) in a browser to inspect the current Python imports during a futures round. The [Pyreverse package diagram](docs/ground-truth/packages_bible_music.html) and [class diagram](docs/ground-truth/classes_bible_music.html) provide UML views. See [ADR 0015](docs/decisions/0015-observed-module-dependencies-for-futures-reviews.md) for the Codex hook and manual refresh command.

The workbench is a Python modular monolith using Clean Architecture and ports and adapters. The `app.take_review` and `app.passage_planning` packages own their use cases and application contracts. They share the domain model. A driving adapter calls an inbound protocol with a command or query and receives an application view. Use cases call injected outbound protocols that speak the domain language. The separate `storage_adapter` package owns SQLite. Source dependencies point inward. [Architecture decision](docs/decisions/0001-python-modular-monolith.md) · [Port contracts](docs/decisions/0011-port-contracts.md)

| Component | Responsibility |
| --- | --- |
| Domain | Validates a passage plan, preserves an arrangement’s permitted lyrics, accounts for reservations and selects eligible finalists. Plain Python expresses these rules. |
| Application | Coordinates review, repair, generation and audition. Defines narrow ports for reading Scripture, generating audio, listening, rendering and persistence. Chooses when to use each one. |
| Adapters | `desktop_adapter` provides the PySide6 review screen, `replay_adapter` reads prepared manifests and resolves local WAVs, `listener_adapter` translates local Whisper results, and `storage_adapter` persists imported takes, arrangements and reviews in SQLite. |
| Composition root | `bible_music.main.desktop` wires import, prepared take review, replay, the local listener, SQLite and the desktop. Durable execution can use LangGraph when paid-job recovery or a paused audition gives it a concrete job. |

Inside `replay_adapter`, `TakeReplay` supplies the recorded observation and exact arrangement from a prepared replay. For imported takes, the review loads the take and arrangement from SQLite. `LocalAudioFiles` matches candidate WAVs to their audio revision by SHA-256. Candidates include the stored location of an imported take and a file the producer locates after a move. The desktop plays the verified WAV for audition. [Review inputs and playback](docs/decisions/0013-offline-desktop-take-review.md)

## Try the offline take-review screen

In PyCharm, use the project’s `.venv/bin/python` interpreter, select **Offline Take Review** in the Run/Debug dropdown, and click **Run** or **Debug**. The shared configuration runs the supplied synthetic take and saves reviews to `.bible-music-demo.sqlite` in the project folder.

To do the same from the project root, use the launcher installed by the [locked development setup](#offline-verification).

```sh
.venv/bin/bible-music --database .bible-music-demo.sqlite \
  --replay tests/fixtures/replays/repeated-chorus/replay.json
```

Click **Assess replay** to see the omitted word **with**. Both authorized chorus placements are present. **Play audition window** starts at the inferred 220 ms mark and pauses once playback reaches the 1100 ms end. **Play take** starts the whole recording. Click **Save review**, relaunch, and open `review-repeat` under **Open saved review**.

Use **Open replay…** and choose `tests/fixtures/replays/terminal-chorus/replay.json` to switch to the matching verse, pre-chorus, and single terminal chorus. The WAVs contain synthetic spoken words at known positions so the replays are repeatable and the omission is audible.

Launch with only `--database` to start with the saved review store. If a recording has moved, open its saved review, click **Locate WAV…**, and choose the original WAV at its new location. The screen checks that its bytes match the review and remembers the location for the session. [Replay format and playback behavior](docs/decisions/0013-offline-desktop-take-review.md)

## Listen to one original WAV

From the workspace root, install the optional listener and download the pinned 3.09 GB checkpoint. The model files live in the Git-ignored `.models/` directory. After setup, listening uses the local CPU and runs offline. [Checkpoint](https://huggingface.co/Systran/faster-whisper-large-v2/tree/f0fe81560cb8b68660e564f55dd99207059c092e)

```sh
.venv/bin/python -m pip install --only-binary=:all: 'faster-whisper==1.2.1' 'av==18.1.1'
HF_HOME="$PWD/.models/huggingface" .venv/bin/hf download Systran/faster-whisper-large-v2 \
  config.json model.bin tokenizer.json vocabulary.txt \
  --revision f0fe81560cb8b68660e564f55dd99207059c092e \
  --local-dir .models/whisper-large-v2
.venv/bin/bible-music --database .bible-music-demo.sqlite
```

Faster-whisper 1.2.1 uses an audio decoding argument that PyAV 19 removed. The pinned PyAV wheel for Apple Silicon requires macOS 14 or later. [PyAV release notes](https://github.com/PyAV-Org/PyAV/releases/tag/v19.0.0) · [PyAV 18.1.1 release files](https://pypi.org/project/av/18.1.1/#files)

1. Prepare a `take.json` beside your WAV. Copy the `audio` and `arrangement` structure from the repeated chorus example and set `format` to `bible-music-live-take-v1`. Set `audio.take_id` to a unique take ID, `audio.file` to the WAV filename, and `audio.revision` to the SHA-256 from `shasum -a 256 path/to/take.wav`. Use the intended lyrics, including any word you believe is missing from the recording. [Repeated chorus example](tests/fixtures/replays/repeated-chorus/replay.json) · [Manifest fields](docs/decisions/0013-offline-desktop-take-review.md#prepared-live-take)
2. Click **Import take…** and choose `take.json`. The workbench verifies the WAV and stores the take, arrangement and WAV location. The WAV stays in its original location. To select this take in a later session, enter its take ID and click **Open imported take**.
3. Click **Review selected take** to run the listener. The workbench saves the review and shows its ID. If a finding has an inferred window, click **Play audition window** to hear the neighboring words. Compare what you hear with your own notes. [Listening evaluation](docs/workflows/listener-evaluation.md)
4. After relaunch, use **Open saved review** with the review ID to read the same evidence and audition the registered WAV. Opening a saved review works without the listener checkpoint. If the WAV has moved, use **Locate WAV…** to select a matching file for that session. To update the registered location, reimport the same take from a manifest beside the moved WAV.

For a one-off review of a prepared manifest, click **Listen to take…**. This saves the review directly. If the WAV is unavailable after relaunch, use **Locate WAV…** to audition it.

## Offline use cases

`ReviewTake(lookup)` implements `AssessTakePort`. It accepts an `AssessTakeQuery` with a review ID, an exact audio revision reference, and a recorded listener observation. The lookup supplies the take and its arrangement. The immutable `TakeReviewView` carries the revision identifiers, evidence, and findings. A finding includes an inferred audition window when both neighboring words have usable timing.

`ImportTake` registers a verified original WAV with its take and arrangement revision. `GetImportedTake` loads the registered take by ID. The desktop issues the existing `ListenToTakeCommand` for the exact audio revision returned by import or lookup. [Review and import decisions](docs/decisions/0013-offline-desktop-take-review.md#imported-take)

`PreviewPassage(scripture)` implements `PreviewPassagePort`. It accepts a `PreviewPassageQuery` with the edition, source reference, plan ID, song boundary policy, pins, and proposed cuts. Its immutable `PassagePlanPreviewView` provides the song passages or conflicts with word context and legal alternatives. Component tests supply an in-memory Scripture lookup. [Command and query conventions](docs/decisions/0007-command-query-separation.md)

`SaveTakeReview(lookup, store)` accepts a `SaveTakeReviewCommand` with a review ID, audio revision, displayed arrangement revision and content fingerprint, and recorded observation. `GetSavedTakeReview(store)` retrieves the stored evidence by ID. The SQLite review store implements the outbound storage port and preserves the exact revisions and audition window. Use `storage_adapter.sqlite.initialize_schema(connection)` to apply the packaged migrations. [Persistence decision](docs/decisions/0010-local-sqlite-persistence.md)

## Offline verification

`PassagePlan.preview` uses edition-marked words. `TakeReview.assess` compares ordered lyric placements for a match or a uniquely located single-word omission. It applies the same Unicode, case and apostrophe normalization to expected and observed words for comparison. More complex or ambiguous observations yield an inconclusive review.

Create a fresh CPython 3.13 environment and install the locked build, development, and desktop dependencies. The Qt wheels support macOS 13 or later on ARM64 and x86-64. On Linux they require glibc 2.34 or later on x86-64 and glibc 2.39 or later on ARM64. [Dependency lock policy](docs/decisions/0005-reproducible-development-builds.md)

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install --require-hashes -r requirements-build.lock
python -m pip install --no-build-isolation --require-hashes -r requirements-dev.lock
python -m pip install --no-index --no-build-isolation --check-build-dependencies -e '.[dev,desktop]'
python -m pip check
```

Run `bash scripts/verify.sh` with no arguments for the full offline gate. It runs all pytest cases and checks the test portfolio, lint, architecture, and mutation scores. Any failed step exits nonzero. Use `--help` for the available selectors. [Lint policy](docs/decisions/0009-python-lint-rules.md) · [Test scopes and quadrants](docs/decisions/0012-test-scope-and-quadrants.md)

The portfolio check collects the full suite even when the gate selects only some groups to execute. Every case needs one execution-group marker and one quadrant marker. The balance uses the total unit, component, and functional cases, with a 70% unit floor, a 25% component ceiling, and a 5% functional ceiling. Configure these limits under `tool.bible-music.verification.test-portfolio` in `pyproject.toml`.

Use `--package` to select tests owned by a top-level Python package. `--scope` accepts `unit`, `component`, `functional`, and `nfr`. `--quadrant` accepts `q1` through `q4`. `--acceptance` selects producer-facing scenarios with the `acceptance` marker. Values within a comma-separated list mean **or**. Separate filters combine with **and**. The desktop functional cases use Qt offscreen and a temporary file-backed review database.

```sh
bash scripts/verify.sh --package storage_adapter
bash scripts/verify.sh --package app --scope unit,component --quadrant q1,q2
bash scripts/verify.sh --package main --scope functional
bash scripts/verify.sh --acceptance
bash scripts/verify.sh --scope nfr --quadrant q4
bash scripts/verify.sh --package storage_adapter --nfr lint,mutation
bash scripts/verify.sh --nfr portfolio,architecture
```

`--nfr` explicitly selects standalone checks. Add `--scope`, `--quadrant`, or `--acceptance` to run selected pytest cases too. Package lint checks the package source and its owned test directories. Architecture combines the repository-wide pytest contracts with Import Linter. The portfolio also uses the full repository.

The mutation gate runs up to four Cosmic Ray workers, capped by the CPUs available to the process. Each file gets a fresh temporary copy of the source and tests and its own session. In both full and focused runs, each mutant is checked by the unit and component tests for its owning package. Survivors and untested mutants earn zero, incomplete runs fail, and declaration-only files with zero generated mutants are reported separately. The default mutation floor is 95% per covered file. A file override takes precedence over a package override, which takes precedence over the default. The default McCabe complexity cap is 10 per function.

The current package mutation floors are 98% for `domain`, 97% for `app`, and 95% for `storage_adapter`. Set and explain overrides in `pyproject.toml`. These examples show how to tighten the checks for individual files.

```toml
[tool.bible-music.verification.mutation-overrides]
"src/bible_music/domain/arrangement.py" = 100

[tool.bible-music.verification.complexity-overrides]
"src/bible_music/app/take_review/review_take.py" = 8
```
