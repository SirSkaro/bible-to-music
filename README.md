# Bible Music

Bible Music is a local production workbench for turning Scripture into songs that people can memorize word for word. The producer chooses a Bible edition and a source passage, directs the music, and picks the recording to keep. The workbench’s job is to make it quicker to find performances worth hearing and easier to hear exactly where a promising take goes wrong.

A listener might transcribe *fulfillment* correctly while the singer audibly drops the first “l.” The producer needs the recording, the phrase to audition, and the option to repair or reject that take. The workbench therefore preserves the Scripture as written, the arrangement as intended, and the performance as heard. Each answers a different question in review.

## From passage to a keeper

The [creative principles](docs/creative-principles.md) explain how the producer weighs meaning, memorization and musical choices. See the [feature roadmap](docs/roadmap.md) for what works today and the milestones toward producing songs from a brief. The [futures roadmap](docs/futures.md) tracks design improvements to the existing workbench.

| Producer decision | How the workbench should respond |
| --- | --- |
| Choose the source | Resolve the translation, text edition and range. A whole book such as Titus is a **source passage**. Each contiguous span assigned to one song is a **song passage**. Reject a nonexistent chapter such as Titus 4. |
| Decide where songs end | Set every cut, pin particular cuts or delegate the plan to the artist. Choose sentence endings, sentence endings or semicolons, or any whole word. Optionally require verse ends as well. Preview conflicts, including at the final word. The approved songs cover the entire source exactly once in order. |
| Direct the artist | Set **structure**, **genre** and **generation prompt** independently to fixed, guided or delegated. Set how adventurous the artist may be about open choices, with guidance such as “let EDM lead and experiment with brass.” A fixed prompt passes verbatim. Surface conflicts between fixed instructions for the producer to resolve. Additional sung words require explicit permission. |
| Arrange and record | Capture the expected words in each section and vocal part, including declared echoes, overlapping lines and refrains. Generate full performances with Mureka. Each performance is a **take**. |
| Listen and repair | First listen blind to the recording. Compare the observation against the arrangement, then perform targeted musical and pronunciation checks using the producer’s rubric. Jump to a finding when timing is available. A local SoundCraft edit or a region regeneration produces a new **audio revision** of the same take. Review the full render and its joins. |
| Audition finalists | Rank the strongest eligible recordings for **each song passage** under the same rubric revision. The default is three, pooled across genres and arrangements, with at most one revision of each distinct take. All three may be in one genre. The producer auditions the finalists, chooses a **keeper** and exports that exact WAV. |

One main run workspace should show the current passage, artist controls, selected QA model, progress, outstanding costs and remaining attempts alongside the audition queue. The producer sets one dollar cap for the run and a full-generation attempt limit for each song passage. Each billable operation reserves its full price before submission. Acceptance counts that amount as calculated expenditure until a receipt confirms the debit. A restart reconciles the original operation before more money is committed. [Production workflow and decision points](docs/workflows/production.md)

**[Settings](docs/decisions/0022-provider-settings-and-credentials.md)** selects a generator for each workspace. Speech is the offline default. **WaveSpeed · Mureka O2** can spend real money after you authorize a request. Opening a workspace with unfinished WaveSpeed purchases can contact the provider immediately. No key is needed to try the offline workbench or run the tests.

## The domain model

![Bible Music aggregates, their contents and the rules each root protects](docs/domain/domain-model.png)

See [Conditional authority](docs/domain/conditional-authority.md) for when each production action is available, who enforces the decision and how to continue if it is blocked.

The model treats Scripture music production as one bounded context. Each outlined group has a root responsible for a consistency rule. A **take** keeps its identity when repaired. An **audio revision** has its own identity within that take and a checksum for verifying the exact recording. An **audition window** is a value whose meaning comes from its endpoints and timing precision. A review names the exact revision it assessed. That distinction prevents a corrected recording from inheriting an obsolete verdict.

The diagram and the glossary use the same words as a producer auditioning a recording. A change to what *take* means belongs in that conversation, in the model and in the acceptance examples. Open the single-canvas model in diagrams.net or a compatible diagrams.net integration in PyCharm. [Editable domain model](docs/domain/domain-model.drawio) · [Ubiquitous language](docs/domain/ubiquitous-language.md) · [PyCharm diagram plugin](https://plugins.jetbrains.com/plugin/15635-diagrams-net-integration) · [Eric Evans, Domain-Driven Design Reference, mirrored copy](https://studylib.net/doc/26315235/ddd-reference-2015-03)

## Architecture

Open the [architecture diagram](docs/architecture.drawio) in diagrams.net or PyCharm’s diagrams.net integration. **Source dependencies** shows the concentric package boundaries and how adapters satisfy protocols owned by `app`. **Offline take review (runtime)** shows how the desktop loads registered takes, records reviews, and auditions exact audio revisions. **Settings and provenance** shows the [design](docs/decisions/0022-provider-settings-and-credentials.md) for choosing a generator, preserving a take’s origin and recovering outstanding work.

Open the [generated module dependency matrix](docs/ground-truth/module-map.html) in a browser to inspect the current Python imports during a futures round. The [Pyreverse package diagram](docs/ground-truth/packages_bible_music.html) and [class diagram](docs/ground-truth/classes_bible_music.html) provide UML views. See [ADR 0015](docs/decisions/0015-observed-module-dependencies-for-futures-reviews.md) for the Codex hook and manual refresh command.

The workbench is a Python modular monolith using Clean Architecture and ports and adapters. The `app.take_review`, `app.passage_planning`, `app.arranging`, `app.generation` and `app.production_runs` packages own their use cases and application contracts. They share the domain model. A driving adapter calls an inbound protocol with a command or query and receives an application view. Use cases call injected outbound protocols that speak the domain language. The separate `storage_adapter` package owns SQLite. Source dependencies point inward. [Architecture decision](docs/decisions/0001-python-modular-monolith.md) · [Port contracts](docs/decisions/0011-port-contracts.md)

| Component | Responsibility |
| --- | --- |
| Domain | Validates a passage plan, preserves an arrangement’s permitted lyrics, accounts for reservations and selects eligible finalists. Plain Python expresses these rules. |
| Application | Coordinates planning, arrangement, generation, run reservations, review, repair and audition. Owns the ports each use case needs. |
| Adapters | `desktop_adapter` provides the PySide6 workbench, `scripture_adapter` resolves references in the offline Bible edition, `generation_adapter` renders speech, prepares Mureka input and handles WaveSpeed submission and recovery, `listener_adapter` translates local Whisper results, and `storage_adapter` owns SQLite persistence and verified audio. |
| Composition root | `bible_music.main.desktop` wires the desktop, passage planning, arrangement, generation and review use cases, local Scripture lookup and listener, and workspace storage. `bible_music.main.production` wires the offline run ledger to SQLite independently of Qt. |

The storage adapter reconstitutes aggregates from SQLite by identity or exact revision reference. It restores compressed recordings and verifies the original WAV bytes against the recording's checksum. The desktop reads audition audio through an application query and plays it from memory. [Review inputs and playback](docs/decisions/0013-offline-desktop-take-review.md) · [Aggregate lifecycle](docs/decisions/0016-explicit-aggregate-lifecycle.md) · [Audio compression](docs/decisions/0017-lossless-wavpack-storage.md)

### Development workspaces

There is currently no production data requiring backward compatibility. A schema change may require a fresh SQLite workspace. If the workbench reports an incompatible database, choose a new path with `--database`. The old file stays intact and contains its recordings.

The storage adapter ships one [current schema](src/bible_music/storage_adapter/schema.sql). Its [initializer](src/bible_music/storage_adapter/sqlite.py) creates an empty workspace in one transaction and checks existing workspaces before opening them. When changing storage, edit the schema and affected fixtures together. Git keeps the history. [SQLite policy](docs/decisions/0010-local-sqlite-persistence.md#development-schema-policy)

## Try the offline take-review screen

The launcher opens the SQLite workspace you choose and initializes it if the file is new. To audition recordings immediately, use a workspace with registered takes or a saved review. In PyCharm, use the project’s `.venv/bin/python` interpreter and the **Offline Take Review** configuration, which opens `.bible-music-demo.sqlite`. Set the path to your database in the configuration or pass it to the launcher from the project root.

```sh
.venv/bin/bible-music --database path/to/workspace.sqlite
```

The workspace opens to **Passages**. Choose **New passage**, type the translation and Scripture reference, and paste the numbered text through the end of the final verse. For a partial final verse, use a reference such as `Titus 1:1–3a` and select the last word in **Source endpoint** after previewing. Choose **Preview plan** to set your own cuts. Choose **Ask artist to propose cuts** to delegate any cuts you leave open. Check a boundary to pin it. Choose **Remove selected cut** to drop a suggestion. After an edit, preview again and read the song texts before choosing **Save passage**. [How the offline artist chooses](docs/roadmap.md#how-the-offline-artist-chooses)

Open a saved source passage to read its song passages and browse their takes. Choose **Existing takes** for recordings registered without a saved source passage. [Paste format](docs/scripture-editions.md#paste-format) · [Passage planning](docs/decisions/0004-song-passages-and-creative-authority.md) · [Desktop review](docs/decisions/0013-offline-desktop-take-review.md)

Open a take from the list to see its arrangement and review history for the selected audio revision. Each review shows when it was created in UTC, with the newest reviews first. Open a review from that history to read its findings in performance order. Under **Existing takes**, you can also open a take or saved review directly by ID. The workbench loads the exact recording and enables playback when it is ready. [Desktop review](docs/decisions/0013-offline-desktop-take-review.md)

Each blind review shows [what the built-in rubric can establish](docs/listening-rubric.md#built-in-screening). Select a finding for a question to check by ear. If the transcript skips a word, listen for whether the singer actually skipped it. Reopening uses the saved evidence without another listen. A match leaves pronunciation, musical quality and the effect on memorization open.

Select a saved song passage and choose **Arrange song passage**. Fix, guide or delegate structure, genre and prompt independently. Choose **Preview arrangement** to inspect the artist’s proposal, then **Approve arrangement** to save the exact performance instructions in the workspace. Reopen the same song passage to see the latest approval. This step runs offline and creates no recording. [Direct the artist](docs/workflows/production.md#direct-the-artist)

After approval, open **[Production objective](docs/workflows/production.md#save-a-production-objective)** to save a target number of performances and a blind review preference for this arrangement and generator. Saving starts no work. Check the request, run limits and ceiling before choosing **[Delegate batch and start first request](docs/workflows/production.md#delegate-a-batch)**. Each **Next request** advances the batch once. [Pause, resume or permanently stop](docs/workflows/production.md#pause-resume-or-stop-a-batch) future requests independently of work already admitted. Reopening and resuming a batch spend nothing. Return to **Arrangement** or **Request preview** for manual generation. Batch controls require a [fresh development workspace](docs/decisions/0010-local-sqlite-persistence.md#production-objectives).

For a local blind review of each new original, check **Review generated recordings automatically** before generating. The choice applies to this request only. You can work on another song while the listener runs. Open the take’s review history to audition findings. If [local Whisper](#listen-to-one-original-wav) is unavailable, set it up and reopen the workspace to resume. You can always play a saved recording without the listener. This feature requires a [fresh development workspace](docs/decisions/0010-local-sqlite-persistence.md#development-schema-policy).

On **Passages**, open **Settings…**. Choose a generator and use **Save preference**. **Close** discards an unsaved choice. The preference applies to new work in this workspace. Existing recordings and **Resume generation** keep their original generator.

| Generator | What you can do |
| --- | --- |
| **macOS speech** | Make one spoken take offline. This is the default. |
| **WaveSpeed · Mureka O2** | Preview one WAV locally. To purchase it, use **Save key…** under **WaveSpeed API key** and authorize the estimate in the arrangement editor. |
| **Mureka · O2** | Preview a pair through the direct Mureka renderer. Direct submission is disabled. A Mureka key cannot pay for WaveSpeed. |

With direct **Mureka · O2** selected, approve or reopen an arrangement and choose **Request preview** to inspect the lyrics, exact prompt, requested model, vocal preference and two proposed performances. Conflicts appear in the generation panel. Inspection works without a key, spends no attempts and makes no network requests. [Rendering assumptions and limits](docs/mureka-api-contract.md#preparing-the-approved-arrangement)

**Save key…**, **Replace key…** and **Remove key…** take effect immediately for the named provider across all workspaces for this OS user, including closed ones. **Configured locally** says only that a key is stored. Settings checks only the local store. If the OS store is unavailable, restore access and reopen Settings. A failed replacement can leave no key on macOS. Keep a separate secure copy. [OS backends and limitations](docs/decisions/0022-provider-settings-and-credentials.md#credential-handling)

[Avoid switching provider accounts](docs/production-opportunities.md#recovery-after-a-credential-change) while work is pending. WaveSpeed uses the current key to recover a saved job. Changing accounts can charge a different wallet or interrupt recovery. Local playback needs no key.

Open a **fresh development workspace** for [recovery timing and permanent delivery loss](docs/decisions/0010-local-sqlite-persistence.md#offline-generation). Older databases remain untouched. [Workspace policy](docs/decisions/0010-local-sqlite-persistence.md#development-schema-policy)

Set **Run cap (US cents)** and **Attempts per song in this plan** on the approved arrangement. The first admission fixes both limits for the plan revision. Each song has its own attempts. All songs share the budget. The cap defaults to zero. The display separates calculated expenditure, settled charges, reservations and available funds. It shows at least two decimal places and keeps all significant digits down to $0.000000001.

**To buy a WaveSpeed performance**, choose **Request preview** and check the lyrics, prompt, count and price. **Authorize 1 performance · $0.07 estimate** sends the lyrics and prompt for pricing and can purchase the song immediately if the price matches. A changed price requires another preview and authorization. The final charge can differ. The workspace records calculated spending. [Worked example](docs/workflows/production.md#authorize-a-quoted-request)

**Recording privacy.** Anyone with the provider’s recording link may be able to download it. Bible Music keeps the link in memory only and saves the delivered WAV in the workspace. Check that you may send the text to the provider. [Exposure and fidelity](docs/wavespeed-o2-research.md#open-questions-before-installation)

On macOS with a local system voice, **Start run and generate take** uses one attempt at no charge and reads the arranged lyrics aloud into a recording. **Generate take** uses the same run after a restart. One voice reads the lines in order, including repeats. It ignores musical direction and reads simultaneous parts in sequence.

Choose **Back to song passages**, select the song and choose **Open song passage**. Select the saved take, then **Open selected take** and **Play take**. Scroll down in **Arrangement** to compare the approved prompt with the lyrics and settings sent to speech. A later approval changes the editor while this take keeps its original direction. Speech uses the built-in `/usr/bin/say` and requires neither a provider account nor the optional listener. [Offline generation and listening check](docs/workflows/production.md#generate-a-spoken-take)

After an interruption, open **Arrange song passage** and select the outstanding request. Its history stays visible even if the preference for new work cannot be read. **Resume generation** is available when the original generator’s recovery implementation is installed. It checks that operation and retrieves any missing recordings still available. A new **Generate take** spends a fresh attempt. Local speech has no remote job history or download service. [Recovery behavior and controlled examples](docs/workflows/production.md#resume-generation)

WaveSpeed checks eligible purchases and retrieves recordings while you work on another song and when you reopen the workspace, even if you now prefer speech. Closing waits for active checks. A missing key or full disk can pause automatic checks. Resolve the problem and choose **Resume generation** for that request. [Workspace recovery](docs/decisions/0024-workspace-generation-recovery.md)

Use **Recording limit…** in Passages to set the workspace limit in bytes. Passages shows the stored recording usage, available space on disk, and any overage. Open a saved source passage to see the recording usage for its plan revision. [Storage-aware production](docs/workflows/production.md#storage-aware-production)

Choose **Delete take…** from an open take or **Delete passage plan…** from a saved source passage. Review the affected data and estimated reusable recording space before confirming. Outstanding generation protects its plan. If the affected records change, preview plan deletion again. [Production deletion](docs/workflows/production.md#deletion-and-passage-cleanup)

To record a repair, open the take and select the **Audio revision** you edited. Enter any join positions in milliseconds on the repaired recording, separated by commas, then choose **Import repaired WAV…** and select the complete WAV. The workbench opens the new revision. Select each join and click **Play repair join**, then use **Review selected take** to review the full mix. Use the revision picker to return to the original or compare another repair and its saved reviews.

To choose a keeper, open **Keeper selection** from a registered take. Save a rubric review for each recording you’ve auditioned, then use **Compare finalists** to see eligible revisions for that song passage under the same rubric. Audition the finalists and choose a keeper. **Audition keeper** and **Export keeper…** use the exact audio revision you chose. [Keeper workflow](docs/decisions/0013-offline-desktop-take-review.md#choose-and-export-a-keeper)

With a saved keeper, choose **Clean up song passage…** in **Keeper selection**. Choose which takes to retain and review the affected recordings, reviews, and saved finalist lists before confirming. [Passage cleanup](docs/workflows/production.md#deletion-and-passage-cleanup)

To move or back up a workspace, close the workbench and move or copy its SQLite file. Open the copied or moved database with `--database` as usual. Use **Export WAV…** from an open review to save a copy of its exact audio revision to a location you choose. Set up [WavPack](#wavpack-setup) to open recordings. [Workspace audio](docs/decisions/0013-offline-desktop-take-review.md#workspace-audio)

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

1. Open the database containing the take you want to review. Open its source and song passage from **Passages**. For a take registered without a saved plan, choose **Existing takes** and open it from the list or enter its ID.
2. Click **Review selected take** to run the listener. The workbench saves the review and shows its ID. Select a finding to compare the arranged and heard lyrics. Click **Play audition window** to hear the words bracketing an omission or the words heard in a substitution or extra-lyrics finding. If timing is unavailable, use **Play take**. Compare what you hear with your own notes. [Listening evaluation](docs/workflows/listener-evaluation.md)
3. After relaunch, select the review in the take’s history to read the same evidence and audition the registered WAV. From **Existing takes**, you can also use **Open saved review** with the review ID. Opening a saved review works without the listener checkpoint.

## Offline use cases

**From Scripture to two reviews.** The [desktop example](docs/workflows/production.md#review-a-recovered-pair) saves one performance, recovers the second after a restart and reviews both against the arrangement they performed. Run both billing cases with synthetic provider replies and recorded listener observations. No key, model download or purchase is needed.

```sh
.venv/bin/python -m pytest tests/acceptance/main/test_settings.py -k recovers_a_pair
```

**Production runs.** [Offline examples](tests/acceptance/main/test_production_runs.py) exercise a $10 budget, six attempts per song passage and one repair per take. The [accounting interface](src/bible_music/main/production.py) reserves artist work, listening and region repair, records evidence and reopens runs by ID. Only [generation](src/bible_music/app/generation/generation.py) reserves full performances, saving the approved request and holds together. The examples spend no money and generate no audio. [Run limits and recovery](docs/workflows/production.md#reserve-work-and-reconcile-charges)

`BrowseTakes` lists registered takes by song passage. `GetTake` loads a registered take, its arrangement and the selected audio revision. `RegisterRepair` imports a complete WAV under an existing revision of the take. The desktop sends the selected audio revision in `ListenToTakeCommand`. `ListenToTake` loads the relevant take and arrangement, listens to verified audio, and saves a new review. The immutable `TakeReviewView` carries the exact revision identifiers, evidence, and ordered findings. A finding carries the applicable arranged or heard words, or both, and an audition window when its timing evidence supports one. `GetAuditionAudio` supplies the exact WAV separately from the review view. `ExportWav` uses the displayed review’s audio revision to export a verified copy. [Desktop review](docs/decisions/0013-offline-desktop-take-review.md)

`PreviewPassage(scripture, parser)` implements `PreviewPassagePort`. Its query carries the translation label, source reference, pasted text, song boundary policy, pins, proposed cuts, and an optional source endpoint as a word position. The preview includes song texts or conflicts and any supported endpoint edits. `ProposeSongBoundaries(scripture, parser, artist)` uses the same validation before and after asking the local artist for additional cuts. Saving rechecks the exact proposed cuts and pins without another artist call. [Artist strategies](docs/decisions/0021-replaceable-artist-strategies.md) · [Command and query conventions](docs/decisions/0007-command-query-separation.md) · [Endpoint advice](docs/decisions/0019-actionable-source-endpoints.md)

`ListSavedTakeReviews` reads the summaries for an exact audio revision, newest first. `GetSavedTakeReview` retrieves the stored evidence by ID. The SQLite review store preserves creation times, exact revisions, findings, and audition windows. [Persistence decision](docs/decisions/0010-local-sqlite-persistence.md)

## Offline verification

`preview_source_passage` uses edition-marked words. For review, the arrangement and Whisper use the same [lyric word rules](docs/decisions/0013-offline-desktop-take-review.md#lyric-comparison). They identify whole words before folding case, so `İsa` keeps its timing as a single word.

`TakeReview.create` compares the ordered lyric placements and the listener’s words for a match or uniquely located omissions, substitutions, and extra lyrics. An inconclusive review can still show clear findings alongside unresolved lyric differences when matching words establish where each occurs. Unresolved differences show the arranged and heard words and can be checked with whole-take playback.

Create a fresh CPython 3.13 environment and install the development and desktop extras. The direct Python dependencies are pinned in `pyproject.toml`. Pip resolves indirect dependencies and selects distributions compatible with your platform. The Qt wheels support macOS 13 or later on ARM64 and x86-64. On Linux they require glibc 2.34 or later on x86-64 and glibc 2.39 or later on ARM64. [Dependency policy](docs/decisions/0005-reproducible-development-builds.md)

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev,desktop]'
python -m pip check
```

For the Python installation step on Windows PowerShell, use the virtual environment's interpreter directly.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.[dev,desktop]'
.\.venv\Scripts\python.exe -m pip check
```

Complete the [WavPack setup](#wavpack-setup), then run `bash scripts/verify.sh` with no arguments for the full offline gate. It runs all pytest cases and checks the test portfolio, lint, architecture, and mutation scores. Any failed step exits nonzero. Use `--help` for the available selectors. [Lint policy](docs/decisions/0009-python-lint-rules.md) · [Test scopes and quadrants](docs/decisions/0012-test-scope-and-quadrants.md)

The command prints a one-line result with the path to its full console log in the system temporary directory. Put `--verbose` first to stream the full output, for example `bash scripts/verify.sh --verbose --nfr mutation`.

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

The mutation gate runs up to four Cosmic Ray workers, capped by the CPUs available to the process. Each file gets a fresh temporary copy of the source and tests and its own session. In both full and focused runs, the default checks each mutant with the unit and component tests for its owning package. The runner reports per-file copy, baseline, mutant inventory, cache restore, and test timings, plus total mutation time. Survivors and untested mutants earn zero, incomplete runs fail, and declaration-only files with zero generated mutants are reported separately. The default mutation floor is 95% per covered file. A file override takes precedence over a package override, which takes precedence over the default. The default McCabe complexity cap is 10 per function.

Mutation runs reuse confirmed kills from `.pytest_cache/bible-music-mutation.json` by default, including the **Mutation Tests** configuration in PyCharm. Set `BIBLE_MUSIC_MUTATION_HISTORY` to a different path to use a separate history file. Set it to `off` to execute every mutant for a run.

```sh
BIBLE_MUSIC_MUTATION_HISTORY=off bash scripts/verify.sh --nfr mutation
```

The first passing run records confirmed kills and the pytest test that failed when available. Later runs can reuse a kill when the mutant, its source file, and the killing test's file match. Kills without an identified test require the same source and test snapshot. Changes to shared pytest configuration, package initializers, non-Python inputs in the snapshot, verification code, or the recorded toolchain and environment invalidate all cached kills. The rule assumes that other dependency changes rarely flip a kill. [PIT incremental analysis](https://pitest.org/quickstart/incremental_analysis/)

Every run checks the clean package baseline and generates the current mutant inventory. Survivors, incomplete results, and cache misses follow the ordinary mutation path. The report shows cached and fresh verdict counts. Set `BIBLE_MUSIC_MUTATION_REPORT` to a local file path to export the individual results for comparison.

The current package mutation floors are 98% for `domain`, 97% for `app`, and 95% for `storage_adapter`. Set and explain overrides in `pyproject.toml`. These examples show how to tighten the checks for individual files.

```toml
[tool.bible-music.verification.mutation-overrides]
"src/bible_music/domain/arrangement.py" = 100

[tool.bible-music.verification.complexity-overrides]
"src/bible_music/app/take_review/listen_to_take.py" = 8
```

### WavPack setup

With the virtual environment active, build the pinned WavPack 5.9.0 command-line tools. This requires a C compiler, `make`, and the platform's `iconv` development files. On macOS, the Xcode Command Line Tools supply these dependencies. The script verifies the source archive's SHA-256 and installs `wavpack` and `wvunpack` into the virtual environment. [WavPack build instructions](https://github.com/dbry/WavPack/tree/5.9.0#building) · [Published source checksum](https://github.com/dbry/WavPack/releases/expanded_assets/5.9.0)

```sh
bash scripts/install-wavpack.sh
```

For an offline setup, pass a local copy of the pinned release archive to `bash scripts/install-wavpack.sh /path/to/wavpack-5.9.0.tar.xz`. The storage adapter looks next to the Python interpreter first and then on `PATH`. Compression, playback and export run offline after setup.
