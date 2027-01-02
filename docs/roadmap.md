# Bible Music feature roadmap

The [creative principles](creative-principles.md) guide the six cycles below. See the [futures roadmap](futures.md) for design work on existing behavior and [longer-term production opportunities](production-opportunities.md) for ideas still open for exploration.

**Next · [5.3.2 · Targeted listening](#targeted-listening).** [5.3.1](#5355-screening-decisions-and-execution) explains an exact blind review under the built-in rubric without another listen. [5.2](#52-production-objectives) closes with [two songs sharing one run across restarts](workflows/production.md#two-songs-sharing-a-run). The producer delegates each batch and commissions one request at a time. [5.1](#51-automatic-blind-review) adds optional local blind review of generated originals. [Cycle 4](#47-from-scripture-to-two-reviewable-takes) closes with an offline desktop example covering generation through review. [4.6.6e.3](#466e-enable-the-selected-provider) installs WaveSpeed, tested with controlled HTTPS. **4.6.6e.4** is on hold pending fresh authorization. The [one previous purchase](wavespeed-o2-research.md#one-live-purchase) was outside the desktop. Hold fal funding. Use a fresh development workspace for [5.2.3’s batch controls](decisions/0010-local-sqlite-persistence.md#production-objectives).

**Preferred implementation summary.** Open with **what changed** for the producer and a concrete example. Highlight the most consequential **architecture** and **domain** decisions and explain why they matter. Include a **formalism** when a useful law emerged, with its assumptions and an executable example. Report **verification** with results, pending checks and any live or offline limits. Close with the next slice, reasoning recommendation and decisions worth carrying across compaction.

## At a glance

| Capability | Status |
| --- | --- |
| Supply Scripture text and resolve references offline | [Available](#passages-home) |
| Pin song cuts, validate boundaries and revise the source endpoint | [Available](#passages-home) |
| Save and reopen passage plans | [Available](#passages-home) |
| Monitor recording usage and set a workspace limit | [Available](#storage-aware-production) |
| Browse registered takes and reopen reviews | [Available](#offline-take-review) |
| Review an exact audio revision with local Whisper | [Available](#offline-take-review) |
| Locate omissions, substitutions and unplanned lyrics | [Available](#offline-take-review) |
| Account for arranged repeats, echoes and overlapping vocals | [Available](#offline-take-review) |
| Register a repaired WAV and review the new audio revision | [Available](#offline-take-review) |
| Rank eligible takes and audition finalists | [Available](#offline-take-review) |
| Choose a keeper and export its exact WAV | [Available](#offline-take-review) |
| Delete a take or a passage plan revision | [Available](#delete-production-data) |
| Clean up a song passage while retaining the keeper or saved finalists | [Available](#passage-cleanup) |
| Direct the artist and approve an arrangement offline | [Available · 1](#1-creative-direction-and-arrangement) |
| Delegate some or all song boundaries | [Available · 2](#2-artist-proposed-song-boundaries) |
| Enforce production budgets, attempts and recording limits | [Available offline · 3](#3-production-runs-and-limits) |
| Generate, register and audition a spoken take on macOS | [Available offline · 4.1](#41-one-offline-performance-in-the-desktop) |
| Preserve the submitted performance across changes of direction | [Available offline · 4.2](#42-the-approved-performance) |
| Register several performances from one request | [Verified with a controlled pair · 4.3](#43-several-performances-from-one-request) |
| Recover interrupted generation and reconcile charges | [Verified offline · 4.4](#44-generation-progress-and-billing) |
| Protect outstanding work during deletion and storage pressure | [Verified offline · 4.5](#45-when-an-action-is-allowed) |
| Review the official Mureka contract | [Documented · 4.6.1](mureka-api-contract.md) · [Live questions open](mureka-api-contract.md#what-remains-open) |
| Choose a generator per workspace, preserve each take’s origin and share a credential across workspaces | [Implemented offline · 4.6.2](#462-settings-and-credentials) |
| Inspect a prepared Mureka request before spending | [Implemented offline · 4.6.3](#463-prepare-a-mureka-request) |
| Authorize a bounded request with an exact fractional charge | [Implemented offline · 4.6.4](#464-paid-generation-authority) |
| Verify paid generation and recovery against controlled HTTP | [Implemented offline · 4.6.5](#465-submission-and-recovery) |
| Choose a sustainable way to generate lossless performances | [Research complete · 4.6.6a](generation-provider-comparison.md) · WaveSpeed O2 selected after inconclusive fal pricing |
| Inspect an estimate and finish accepted work without a receipt | [Implemented offline · 4.6.6b](#466b-calculated-expenditure-and-price-estimates) |
| Submit one private fal O2 request and retrieve its WAV through controlled HTTP | [Implemented offline · 4.6.6c.1](#466c1-fal-http-communication) |
| Keep the desktop responsive and recover an interrupted fal request across restarts | [Implemented offline · 4.6.6c.2](#466c2-desktop-responsiveness-and-recovery) |
| Submit a quoted request once and recover the original job with the current key | [Implemented offline · 4.6.6d.3](#466d-bounded-live-exploration) · Direct Mureka and fal |
| Prepare, price, submit and recover one WaveSpeed O2 WAV through controlled HTTP | [Implemented offline · 4.6.6d.4](#466d-bounded-live-exploration) · [Replay examples](../tests/component/generation_adapter/test_wavespeed_generation.py) |
| Recover one interrupted WaveSpeed download across desktop sessions and audition locally | [Implemented offline · 4.6.6d.5](#466d5-wavespeed-in-the-offline-desktop) |
| Preserve exact USD estimates, reservations and settlements | [Implemented offline · Accounting](#exact-usd-amounts) |
| Respect recovery deadlines across restarts and distinguish provider deletion from a failed lookup | [Implemented offline · 4.6.6e.1](decisions/0024-workspace-generation-recovery.md#timing-and-intervention) |
| Recover eligible purchases while working on another song and after reopening | [Implemented offline · 4.6.6e.2](decisions/0024-workspace-generation-recovery.md) · WaveSpeed with free reads |
| Enable live generation in the installed desktop | [Installed · 4.6.6e.3](#466e-enable-the-selected-provider) · WaveSpeed O2, tested offline. Live desktop purchase unverified |
| Generate and review two takes across a restart | [Demonstrated offline · 4.7](#47-from-scripture-to-two-reviewable-takes) · With and without a receipt |
| Automatically review each original from an authorized request | [Available · 5.1](#51-automatic-blind-review) |
| Save and reopen a fixed batch for one song | [Available · 5.2.1](#52-production-objectives) |
| Delegate a fixed batch and commission one request at a time | [Available · 5.2.2](#52-production-objectives) |
| Pause, resume or permanently stop new work on a batch | [Available · 5.2.3](#52-production-objectives) |
| Interrupt and reopen two songs sharing one production run | [Demonstrated offline · 5.2.4](workflows/production.md#two-songs-sharing-a-run) |
| Explain a blind review under a versioned screening rubric | [Available · 5.3.1](#5355-screening-decisions-and-execution) |
| Coordinate generation, review, repair and ranking across restarts | [Planned · 5](#5-automated-production-and-review) |
| Monitor a production run in the desktop workspace | [Planned · 6](#6-production-workspace-and-monitoring) |
| Investigate pronunciation despite a matching transcript | [Next · 5.3.2](#targeted-listening) |

## Available today

The desktop workbench opens a registered take by ID from SQLite. Manual and [automatic](#51-automatic-blind-review) blind reviews use local Whisper large-v2 on CPU. The blind listener receives the verified WAV and a neutral ID, and the app compares the observed words with the arranged placements. It reports uniquely located omissions, substitutions, and unplanned lyrics. An inconclusive review can still show clear findings and the arranged and heard lyrics for each unresolved difference that can be located. [Try the offline review screen](../README.md#try-the-offline-take-review-screen)

### Passages home

The desktop opens to saved source passages ordered by production activity. Each entry shows the Scripture reference, the producer’s translation label, and progress such as **Keepers selected · 1 of 2**. Open a source passage to read the text of its song passages, then browse takes and reopen reviews or the saved keeper. **Existing takes** provides access to takes without a matching saved plan.

In **New passage**, the producer types a translation label and Scripture reference and pastes the numbered text through the final verse. The workbench resolves the reference offline and shows the mapped verses for inspection. The producer can end the source inside its final verse, pin song cuts, and choose an available endpoint when the current one conflicts with the ending policy. An approved plan saves the paste and the selected word positions. [Production workflow](workflows/production.md#supply-and-plan-the-source-passage)

### Storage-aware production

Passages shows the workspace's stored recording bytes, free disk space, and available capacity or overage under an optional **Recording limit**. A saved source passage shows the recording usage for its exact plan revision. [Storage-aware production](workflows/production.md#storage-aware-production)

### Offline take review

The workspace database holds recordings with their takes and reviews. New recordings use lossless WavPack in SQLite. The workbench can reopen and audition an exact WAV after the closed database moves and export it from a saved review. [Workspace audio](decisions/0013-offline-desktop-take-review.md#workspace-audio) · [Lossless storage](decisions/0017-lossless-wavpack-storage.md)

The workbench browses registered takes by song passage and shows the arrangement and review history for the selected take's audio revision. Every review has a UTC creation date, and the newest reviews appear first. Opening a review restores its findings in performance order. The producer can select a finding and play its audition window on the exact WAV when the evidence supports a time interval. Findings with unavailable timing remain visible. [Desktop review](decisions/0013-offline-desktop-take-review.md#review-a-registered-take)

Take review accounts for intentional echoes and two arranged parts that overlap. It preserves each part’s word order, identifies the vocal part when supported, and shows possible parts when the full mix leaves attribution unclear.[^overlap-review] [Desktop review](decisions/0013-offline-desktop-take-review.md#review-a-registered-take)

The producer can import a repaired WAV as a new audio revision of the same take. Any existing revision of that take can be the parent. The workbench stores the complete recording, lets the producer audition supplied edit joins, and reviews the full mix under its own revision. The producer can switch back to any earlier revision and reopen its review. [Record a repair](decisions/0013-offline-desktop-take-review.md#record-a-repair)

The producer can review recordings under a versioned rubric, compare and audition the strongest eligible revisions for a song passage, and choose a keeper. The workspace preserves the chosen audio revision and the list the producer auditioned. The workbench can reopen and export that exact WAV after a repair changes the current rankings. [Choose and export a keeper](decisions/0013-offline-desktop-take-review.md#choose-and-export-a-keeper)

[^overlap-review]: If ambiguous overlaps become a recurring problem, consider a producer-requested second opinion. An LLM could reassess the finding against the arrangement and available evidence. A separate vocal isolation pass could supply new evidence for reviewing each part individually.

### Delete production data

The producer can delete an open take or a saved passage plan revision. Before confirmation, the workbench shows affected arrangements, takes, audio revisions, reviews and saved finalist lists, with an estimate of reusable recording space. Shared arrangements stay available to retained takes. [Production workflow](workflows/production.md#deletion-and-passage-cleanup)

### Passage cleanup

After choosing a keeper, the producer can use **Clean up song passage…** to preview removing other takes. **Keep the keeper’s take** retains the chosen take and its complete audio revision history. **Keep the saved finalists’ takes** retains the complete histories of every take on the saved shortlist. The preview shows affected production data, any replacement of the saved shortlist, and the recording bytes available for reuse. After reopening the workspace, the producer can audition retained finalists and export the exact keeper WAV. [Production workflow](workflows/production.md#deletion-and-passage-cleanup)

## Produce songs from a brief

The producer supplies Scripture and a brief. The artist proposes song boundaries and arrangements within the authority the producer grants. Once the producer approves the plan and arrangements, the workbench generates takes, reviews each recording and presents eligible finalists for each song passage. The producer auditions them, chooses a keeper and exports the exact WAV. [Production workflow and decision points](workflows/production.md#produce-review-and-choose)

The six cycles below describe a suggested build order. At runtime, plan the song passages before arranging them. Manual planning made it possible to build arrangement first. [Targeted listening](#targeted-listening) can proceed in parallel once the producer has labeled examples.

### 1. Creative direction and arrangement

**Available offline.** [Try it in the desktop workbench](workflows/production.md#direct-the-artist). A producer opens one song passage from a saved plan, requests a single chorus at the end, fixes the genre to acoustic folk and delegates the prompt. The artist returns a proposed prompt and arrangement. The producer can inspect the sections, voices and source words, see the chorus exactly once at the end and approve the arrangement revision. No live provider, paid request or workflow engine is needed.

For each song passage, the producer assigns authority independently for three decisions. Treat a finished producer-supplied value as fixed by default.

| Decision | Fixed | Guided | Delegated |
| --- | --- | --- | --- |
| Structure | Use the specified sections and placements. | Follow directions about how the song should unfold. | Artist chooses the structure. |
| Genre | Use the named genre. | Follow stylistic guidance such as “let EDM lead and experiment with brass.” | Artist chooses the genre. |
| Generation prompt | Pass the exact text verbatim. | Develop a prompt from the producer’s guidance. | Artist writes the prompt. |

Creative latitude varies only the choices still open. Even the widest latitude leaves fixed choices and permissions for extra lyrics intact. [Creative authority](decisions/0004-song-passages-and-creative-authority.md)

Start with the [existing arrangement rules](../src/bible_music/domain/arrangement.py) for coverage, repeats, echoes and simultaneous lines. Trace each Scripture placement to the approved plan revision and word span. Preserve its section and voice so the same arrangement describes what the generator should perform and what the listener’s observations will be compared against.

Grow the first example one decision at a time.

| Producer direction or artist proposal | Expected outcome |
| --- | --- |
| Use a single terminal chorus. | The chorus occurs once, at the end. |
| Repeat a Scripture chorus. | Every repeat is intentional and points to the declared source span. |
| Keep my prompt exactly as written. | The approved prompt preserves every character. Check the same text at submission in cycle 4. |
| Choose a genre while keeping my structure. | The artist can vary genre while the fixed structure survives each proposal. |
| Two fixed directions conflict. | Identify both directions for the producer to resolve before submission. |
| The artist omits a required word. | Identify the gap in Scripture coverage and withhold approval. |
| The artist adds unauthorized lyrics. | Reject the extra words even when the artist has broad latitude. |
| The producer authorizes a shared custom refrain. | Permit the approved words only in authorized placements across songs. Preserve their origin separately from Scripture. |

The [desktop examples](../tests/acceptance/main/test_passages_home.py) cover approval, restart and sharing a custom refrain across songs. [Application examples](../tests/unit/app/arranging/test_arranging.py) use a recorded artist proposal. Generation will need the exact approved revision and verbatim prompt.

### 2. Artist-proposed song boundaries

**Available offline.** In [New passage](workflows/production.md#supply-and-plan-the-source-passage), choose every cut, pin some and ask the artist to propose the rest, or delegate the whole division. Inspect the words of each song passage, revise the cuts and save the exact plan. After restart, open one of those song passages and [direct its arrangement](#1-creative-direction-and-arrangement).

The [creative goal](creative-principles.md#let-the-thought-shape-the-song) is to keep a thought together so someone can learn it in context. Let the amount of Scripture inform the arrangement. Two to three minutes is a preference. A cohesive passage can justify a shorter or longer song.

#### What works today

| Capability | Where to find it |
| --- | --- |
| Map the paste and resolve a partial verse | [Source resolution](../src/bible_music/app/passage_planning/_scripture.py) maps through the last verse. The artist receives only the selected words, with their original verse endings. |
| Check pins, proposals and the source endpoint | The [passage plan](../src/bible_music/domain/passage_plan.py) applies one ending policy. Even a failed preview keeps the producer’s pins and the additional cuts distinct. |
| Ask for additional cuts | [ProposeSongBoundaries](../src/bible_music/app/passage_planning/preview_passage.py) calls the [offline strategy](../src/bible_music/artist_adapter/boundaries.py) through the [artist port](decisions/0021-replaceable-artist-strategies.md). |
| Inspect and edit the plan | The [presenter](../src/bible_music/desktop_adapter/passage_presenter.py) keeps removable suggestions separate from pins. The [planner](../src/bible_music/desktop_adapter/passage_planner.py) shows the words on both sides of each cut. |
| Save and reopen the approved division | [SavePassage](../src/bible_music/app/passage_planning/save_passage.py) revalidates the inspected cuts. [SQLite](../tests/component/storage_adapter/test_passages.py) reopens the ranges and pins under the same revision. |

#### Producer control

Keep **Preview plan**, **Ask artist to propose cuts** and **Save passage** distinct. An empty set of pins says nothing about delegation. With no cuts and a legal endpoint, a manual preview gives one song. Asking the artist with no pins leaves every eligible internal position open.

| Internal position | Ends a song in this preview? | Must survive another proposal? |
| --- | --- | --- |
| Available | No | No |
| Artist proposed | Yes | No |
| Producer pinned | Yes | Yes |

A pin fixes one boundary. Pinning the end of verse 10 still permits the artist to end an earlier song at verse 5. Even two pins allow another cut between them. Protecting a whole song from subdivision would require a separate [pinned range](production-opportunities.md#more-precise-producer-direction). The fixed source endpoint always ends the last song.

#### First worked proposal

Use the [four synthetic verses](decisions/0004-song-passages-and-creative-authority.md#worked-examples-of-song-boundaries). Allow sentence endings or semicolons, with verse endings optional. Pin **river;** at word 8. The legal internal positions are 8, 12, 15 and 17. The artist sees all 21 words, the pin and the open choices 12, 15 and 17. A recorded artist proposes **rang.** at word 12.

| Song passage | Words, counted from 1 | Reason for ending |
| --- | --- | --- |
| At dawn the singers gathered beside the river; | 1–8 | Producer pin |
| then the bells rang. | 9–12 | Artist proposal |
| The choir waited; everyone listened. Dr. Vale called, “Ready?” | 13–21 | Source endpoint |

The [application example](../tests/unit/app/passage_planning/test_propose_song_boundaries.py) supplies a recorded answer. The [desktop examples](../tests/acceptance/main/test_passages_home.py) use a longer synthetic passage. Two 55-word sentences support a split with the real artist. The producer can inspect both parts of one verse, remove the cut, or pin it before asking again. A second example opens a saved song after restart and approves a verse-only arrangement.

#### How the offline artist chooses

Treat each span between fixed endings independently. Leave a span of up to 100 words together. For longer spans consider only available positions that leave at least 30 words on each side. Prefer a sentence ending, then a semicolon, then another permitted word. Among equally preferred positions take the one closest to the middle, breaking an exact tie toward the earlier cut. Repeat on each side while possible.

For example, in 120 words an eligible sentence ending at 89 wins over a semicolon at 50. A sentence ending at 91 would leave just 29 words, so the semicolon wins instead. If the only legal cut leaves those 29 words, the artist leaves the full span intact. A producer can still pin that cut. These are [strategy examples](../tests/unit/artist_adapter/test_offline_boundary_artist.py). The numbers guide this heuristic and do not predict duration or constrain approval.

#### Cases worth preserving

| Producer action or artist response | Expected outcome |
| --- | --- |
| Preview or save manually, with zero or more pins | Use exactly the selected cuts. No artist call. |
| Switch the worked passage to sentence endings only | Keep the conflict at 8. Offer 12 and 17. Requiring verse endings as well leaves only 17. Stop before asking the artist. |
| Request a partial final verse without choosing its last word | Ask for the missing selection before delegation. |
| End the source at “rang.” and require verse endings, even with no pins | Word 12 ends a sentence inside 1:3. Flag the endpoint before delegation. Respect the [reference and available edits](decisions/0019-actionable-source-endpoints.md). |
| Artist proposes no cuts, or every legal internal boundary is pinned | The pins alone determine the songs. A legal source can be one song. |
| Artist returns the pin at 8 along with 12 | Count the pin once. The three songs match the worked proposal. |
| Artist proposes 18 after “Dr.” or 22 beyond the source | Identify the proposed cut. The abbreviation ends no sentence and position 22 has no matching word. Withhold approval. |
| Artist request fails | Show the failure. Never pass it off as a successful empty proposal or allow approval of a stale result. |
| Producer pins a suggestion and asks again | Keep that boundary. Other suggestions remain open. Identical inputs can yield the same offline proposal. |

**Before adding another artist.** Keep manual preview and save independent of the artist. Preserve the no-work path when no legal choice remains. A live or billable request needs a command and the [run protections below](#3-production-runs-and-limits). [Alternative strategies, album direction and runtime artist skills](production-opportunities.md) remain open. There is no workflow for revising an approved plan.

### 3. Production runs and limits

**Available through the offline application interface.** [Start and reopen a run](../src/bible_music/main/production.py) without Qt, credentials or a provider. [Headless examples](../tests/acceptance/main/test_production_runs.py) exercise the real composition and SQLite. See the [worked budget](workflows/production.md#reserve-work-and-reconcile-charges) for the effect of each decision. The [desktop](#464-paid-generation-authority) now shows the run budget alongside generation. WaveSpeed uses this same ledger.

The [production run](../src/bible_music/domain/production_run.py) owns the caps and one ledger. Each run specifies its budget in [exact USD](#exact-usd-amounts), attempts per song passage and repairs per take. Reserve the full request price **before every billable operation**. A maximum or an estimate can supply that price. Missing prices block submission. Artist work and listening need funds. Full performances also require one attempt per choice against the exact song passage. Region regeneration holds a repair slot on the parent revision’s take. [F10](futures.md#f10-admit-generation-through-one-application-contract) retired the standalone generation reservation. [GenerateTakes](../src/bible_music/app/generation/generation.py) saves the prepared request with its holds. First admission links the plan revision to the named run that paid for planning or starts a new run when none is specified. All arrangements for the same song draw from the same attempts.

**Offline example.** With a $10 budget and six attempts per song, [five accepted choices](../tests/unit/domain/test_production_run.py) leave one attempt. Decline a request for two more in full. Neither the budget nor the single remaining attempt changes. With $6 settled and $1 held, two concurrent $3 requests compete for the last $3. Only one succeeds. The [SQLite store](../src/bible_music/storage_adapter/production_runs.py) takes the write lock before the domain decides. The same protection applies when only two attempt slots remain.

| Provider evidence | Effect on the run |
| --- | --- |
| Accepted, then failed | Consume every requested attempt and the full calculated amount. A receipt replaces the calculation. |
| Confirmed rejection with no work or charge | Release the reserved funds and slots. |
| Timeout with uncertain acceptance | Keep the reservations across restart. Poll a known job or reconcile the original operation before risking another charge. |

The [recording limit](workflows/production.md#storage-aware-production) applies at admission. One byte remaining suffices. A full workspace still permits settlement, listening and repairs within their own limits.

**Future · Adjust the budget for a passage.** Let the producer raise or lower the spending cap on the existing production run for a passage plan. With $6 consumed and $1 reserved, lowering a $10 cap to $8 leaves $1 available. Reject a cap below $7. Recheck under the same write lock as admission. Preserve the original operations, attempts and repair counts. Changing the cap never submits work or changes the provider wallet.

**Future · Correct an expense.** Keep a producer correction separate from a change in spending authority. Record the adjustment against the original operation and preserve the earlier amount and reason for the correction. A later audit could compare the ledger with provider records. The producer reports that Mureka's dashboard shows key, service type, amount and timestamp. Those fields alone may match several operations.

**Handoff to generation.** Retain the run ID and a stable operation ID for each request. Only a fresh successful reservation grants submission. After a crash even a plain reservation may represent paid work. Reopen it, poll a known job or reconcile the original identity. Never infer rejection from a timeout, missing job ID or missing recording. [Evidence and recovery rules](decisions/0002-replaceable-workflow-steps.md#offline-accounting-contract)

The ledger records the accounting target. Offline generation binds the approved performance to the operation and protects the affected plan during generation. Generation progress preserves result identities before retrieval. Registration links each result to its original take. Save results already admitted if disk space allows, even after crossing the recording limit. Reuse the existing usage display to show any overage.

### 4. Generate and register takes

**Implemented.** The desktop shows which arrangement will be performed, what the run can afford and what happened to each request. The producer can review each saved original independently. [Cycle 6](#6-production-workspace-and-monitoring) brings monitoring together across the whole run.

| Slice | Demonstration | Estimated effort | Recommended reasoning |
| --- | --- | --- | --- |
| 4.1 · Done | [Generate and audition one take offline](#41-one-offline-performance-in-the-desktop) | Small–moderate | — |
| 4.2 · Done | [Preserve the approved performance](#42-the-approved-performance) across a change of direction | Small–moderate | — |
| 4.3 · Done | [Register several performances](#43-several-performances-from-one-request) from one request | Small | High |
| 4.4 · Done | [Recover interrupted work](#44-generation-progress-and-billing) without paying twice | Moderate–substantial | Extra High |
| 4.5 · Done | [Protect work in progress](#45-when-an-action-is-allowed) during deletion and storage pressure | Small–moderate | High |
| 4.6 · Installed | [Exercise Mureka offline](#46-mureka) and [evaluate fal and WaveSpeed with O2](#466-live-verification) | See estimates below | High to Extra High |
| 4.7 · Done | [Prove the complete path](#47-from-scripture-to-two-reviewable-takes) through restart and review | Small–moderate | High |

Use **High** for changes with established contracts and local invariants. Budget **Extra High** for independent lifecycles in 4.4 and provider uncertainty in 4.6.

#### 4.1 One offline performance in the desktop

**Available offline.** The [desktop examples](../tests/acceptance/main/test_passages_home.py) approve a repeated chorus, generate one spoken take and play the exact original after a restart. A second example refuses generation at the recording limit, admits a request with a single byte free, saves the whole recording and shows the overage. [Try it and check the speech](workflows/production.md#generate-a-spoken-take)

**Run lifetime.** Choose attempts per song and a run cap on the approved arrangement. The first admission fixes both limits for the saved plan revision. The default cap is zero. Subsequent songs have independent allowances under that same limit. A changed arrangement never resets the count. The [SQLite transaction](decisions/0010-local-sqlite-persistence.md#offline-generation) checks the displayed approval, locks in the limits and reserves one slot together. A concurrent change to the approval or limits requires reopening the song. The [presenter](../src/bible_music/desktop_adapter/arrangement_presenter.py) refreshes the offer after success or failure. Reopening an exhausted run leaves generation disabled.

**What the generator knows.** [GenerateTakes](../src/bible_music/app/generation/generation.py) passes the approved arrangement to a [PerformanceGenerator](../src/bible_music/app/generation/ports/outbound.py). [SpokenPerformance](../src/bible_music/generation_adapter/speech.py) reads each placement in order through macOS speech. It preserves repeated wording, treats simultaneous parts sequentially and ignores musical directions. The artist and generator remain independently replaceable. The existing treatment still carries the approved prompt. A successful system command can return an empty WAV, so check for audio frames before registration.

**Attempt accounting.** The desktop creates one operation ID per deliberate submission. Only a fresh reservation starts speech. A confirmed failure to start releases the slot. A completed or failed synthesis consumes one attempt at zero cost, even if registration fails. The [generation request](#42-the-approved-performance) links the operation to the approval. The speech adapter offers one performance per operation. It has no history of past jobs. [Recovery limitations](workflows/production.md#resume-generation)

**Test boundary.** Replay means supplying known responses, audio and failures in tests. Use it to reproduce timeouts, partial deliveries and duplicate results cheaply. Exercise the real desktop, application, SQLite and adapter translations with controlled inputs at the external boundaries. A lightweight in-process library can run in focused tests. Keep speech models, system voices, live services and charges outside the automated suite and mutation runs. [Evaluation policy](decisions/0003-replay-and-live-evaluation.md)

#### 4.2 The approved performance

**Available offline.** The [desktop example](../tests/acceptance/main/test_passages_home.py) pauses the voice while another window approves a terminal chorus in the same workspace. After restart the editor opens the terminal chorus. The saved take still shows the repeated chorus and its original prompt, and the blind lyric review matches the earlier arrangement. [Inspect the original performance](workflows/production.md#generate-a-spoken-take)

**Which approval?** The editor currently creates a fresh arrangement ID with revision `1` for each approval. Compare both parts of the reference. The [storage examples](../tests/component/storage_adapter/test_generation_registration.py) also cover revisions `3` and `4` of one arrangement. The latest approval controls admission. Once admitted, registration and review follow the saved reference, even after a repair.

**Prepare before reserving.** The [generator](../src/bible_music/app/generation/ports/outbound.py) renders the lyrics and effective settings without starting work. Unsupported direction can fail here without consuming an attempt. The [request](../src/bible_music/domain/generation_request.py) checks the approved revision and exact prompt whenever a prompt is sent. The [application example](../tests/unit/app/generation/test_generation.py) carries fixed whitespace, line breaks and Unicode to a prompt-taking generator double. The [speech adapter](../src/bible_music/generation_adapter/speech.py) explicitly takes lyrics alone. Its settings describe the system default voice and output format. Keep provider tags, field names and input limits in the adapter. Never silently rewrite or truncate direction. Revisit [other kinds of direction](production-opportunities.md#generation-controls) when a concrete workflow needs them.

**Handoff.** [Admission](decisions/0010-local-sqlite-persistence.md#offline-generation) rechecks the latest approval under the write lock and commits the prepared input with the reservation. This proves what was prepared. Only subsequent evidence can establish acceptance. The generator receives the same immutable input after commit. Registration links the take and original recording to the run and operation atomically. All results from one operation share this request.

#### 4.3 Several performances from one request

**Verified offline.** The [desktop example](../tests/acceptance/main/test_passages_home.py) substitutes a controlled pair at the generator boundary. With three attempts available, one click reserves two together and leaves one. Another pair is disabled. Both takes survive restart even with identical audio. The shipping macOS voice still offers one performance. No producer setting chooses the number of results.

**Which performance?** The [adapter contract](../src/bible_music/app/generation/ports/outbound.py) supplies the configured count and translates each usable result to an opaque identity and its original WAV. The [take store](../src/bible_music/storage_adapter/takes.py) returns the saved take ID for the same run, operation and result. The [storage examples](../tests/component/storage_adapter/test_generation_registration.py) reprocess the pair in reverse order, refuse a third identity and reuse an ID under a fresh operation. Checksums verify the bytes. Order and checksums cannot identify a performance.

**Attempts and recordings.** [Generation](../src/bible_music/app/generation/generation.py) accounts for all accepted choices even when only one or neither yields audio. Each recording commits separately. A failed registration leaves the other recording eligible to save. The desktop reports the saved IDs, any missing recordings and registration errors. A confirmed refusal releases the whole reservation.

**Repeated delivery.** A provider can return the same completed job on every status check. Recovery can also encounter a result that another window has saved. The [registration transaction](decisions/0010-local-sqlite-persistence.md#offline-generation) skips encoding an existing result, rechecks after encoding and preserves a deliberate deletion.

#### 4.4 Generation progress and billing

**Verified offline.** Open the saved song in **Arrange song passage**, select an outstanding request and choose **Resume generation**. The desktop shows its original arrangement revision, the held, calculated or settled amount, how many recordings are saved and which work remains. The request can belong to an older approval. New attempts can be exhausted. [Producer walkthrough](workflows/production.md#resume-generation)

**Two independent questions.** Which recordings are safely in the workspace? What charge has been confirmed? The [run ledger](#3-production-runs-and-limits) remains authoritative for money and slots. [Generation progress](../src/bible_music/domain/generation_progress.py) combines its evidence with the original prepared request and the results known so far. Only a new submission can spend an attempt. The [recovery port](../src/bible_music/app/generation/ports/outbound.py) gives the use case no way to submit. Keep this distinction when adding a workflow engine in cycle 5.

| Where the application stops | What reopening must allow |
| --- | --- |
| Reservation saved, acceptance unknown | Preserve the hold and reconcile the original operation. Never assume a missing job ID makes another submission safe. |
| Provider job known | Query that job without paying for a new one. |
| Results identified, first recording saved | Recover the missing recording. Keep the first take and its reviews. |
| Settlement recorded, audio missing | Resume retrieval without submitting or settling again. Explain any unavailable result. |
| Audio saved, charge unknown | Allow audition. Count the admitted amount as calculated expenditure. |
| Work complete | Return the existing takes and calculated or settled expenditure. |

**What the examples prove.** One [desktop example](../tests/acceptance/main/test_passages_home.py) settles a pair and interrupts the second download. With zero attempts left, reopening retrieves just that result. Another loses the initial reply, changes the approval and reopens with a known job. The producer auditions and reviews the original and reopens that same review without a receipt. Both generators are controlled at the external boundary. The installed speech adapter delivers its WAV immediately. It cannot reconstruct a lost WAV or resolve an unknown submission after the local process disappears. Never repeat speech as a recovery strategy.

**Durability.** A [report](decisions/0002-replaceable-workflow-steps.md#generation-recovery) can add billing evidence, a final set of result IDs or both. Save it before downloading. No final set yet and an empty final set have different meanings. Later checks can repeat or reorder the set. Conflicting identities require investigation. Keep unavailable results and deliberate deletions distinct from retryable errors. [Report transactions](../tests/component/storage_adapter/test_generation_progress.py) cover a $3 hold settling at $1.75, interleaved evidence and rollback. [Registration examples](../tests/component/storage_adapter/test_generation_registration.py) cover simultaneous registration and reprocessing. [Deletion examples](../tests/component/storage_adapter/test_generation_deletion.py) protect pending recordings and prevent replay of a deleted take. [F12](futures.md#f12-separate-financial-and-generation-evidence) preserves a first job ID after settlement and recovers verified results for the same job despite a disputed receipt. The [application examples](../tests/unit/app/generation/test_recovery.py) cover optional receipts, expired audio and repeat recovery without further provider calls.

#### 4.5 When an action is allowed

The [conditional authority reference](domain/conditional-authority.md) covers the full workflow, including [which decisions survive a new comparison](domain/conditional-authority.md#judge-compare-and-choose) and [what each deletion checks](domain/conditional-authority.md#delete-and-clean-up).

| Producer action | Decision |
| --- | --- |
| Start generation | Check approval, run and operation identity, full request price, available budget, slots and recording capacity together at admission. |
| Delete a plan revision needed for outstanding work | Block both preview and confirmation. Identify the first affected song and direct the producer to **Resume generation**. |
| Confirm plan deletion after the impact changes | Refuse the old confirmation. Show why and require a fresh preview, even if all generation has finished. |
| Save an admitted result above the recording limit | Save it if disk space permits. Show the overage and block new admissions until usage drops below the limit. |
| Recover after a disk write failure | Retain the job and result identities. Leave no take without its original recording. Retry retrieval while available. |

**Competing actions.** The [desktop examples](../tests/acceptance/main/test_passages_home.py) exercise both orders through independent connections. Admission first protects the plan. Deletion first prevents submission from a stale editor. The [write transaction](decisions/0010-local-sqlite-persistence.md#offline-generation) decides even if the display is out of date. An uncertain submission, a known job with unresolved results or a pending download protects the plan. A missing receipt alone permits deletion. Another approval can still be saved. Recovery keeps the original request and cannot submit work.

**Confirmation.** If a fourth take arrives after the producer reviewed three, even a completed job can invalidate the preview. The [plan deletion writer](../src/bible_music/storage_adapter/production_deletion.py) checks the [confirmation](decisions/0011-port-contracts.md) against the exact plan revision and every affected identity under the same lock. Equal counts alone are insufficient. Changes to unrelated plans leave the confirmation usable. This rule covers plan deletion. Individual take deletion and keeper cleanup retain their own contracts. [Conversational delivery and reactive updates](production-opportunities.md#conversational-production-and-reactive-updates) could introduce another caller in the same window.

**Two kinds of space.** The [workspace limit](../src/bible_music/storage_adapter/recording_storage.py) counts stored [WavPack payloads](decisions/0017-lossless-wavpack-storage.md) across all revisions, including repairs. Decoded audio and exported files are excluded. At or above the limit, new generation waits. Recovery, repair, audition and deletion remain available. The desktop example admits a pair below the limit, saves the first above it and interrupts the second download. With no attempts left, retrieval encounters a full disk, then succeeds after restart. The [storage example](../tests/component/storage_adapter/test_generation_registration.py) uses SQLite’s page limit to fail a real recording write, verifies no partial take and recovers with the same $1.75 settlement.

**Handoff to 4.6.** Preserve result identities before downloading. A disk failure can happen after settlement. Retry only the original retrieval while available. An expired result needs a permanent explanation. Distinguish an unavailable original from an optional paid request for a different format. Keep paid operations explicit. The speech adapter has no second copy to fetch.

#### 4.6 Mureka

Keep offline speech available throughout. Develop and verify 4.6.1–4.6.5 without an account, a real key, a top-up or requests to the live API. Even free endpoints stay outside the verification and mutation suites. Record live interoperability separately.

| Step | Demonstration | Estimated effort | Recommended reasoning |
| --- | --- | --- | --- |
| 4.6.1 · Done | [Document the provider contract](#461-provider-contract-research) and representative exchanges | Small–moderate | High |
| 4.6.2 · Implemented | [Manage Settings](#462-settings-and-credentials) across two workspaces while preserving generation history | Moderate | High |
| 4.6.3 · Implemented | [Inspect a prepared request](#463-prepare-a-mureka-request) or explain a conflict before spending | Moderate | High |
| 4.6.4 · Implemented | [Authorize paid generation](#464-paid-generation-authority) within the producer’s limits | Moderate–substantial | Extra High |
| 4.6.5 · Implemented | [Submit and recover](#465-submission-and-recovery) through controlled HTTP | Substantial | Extra High |
| 4.6.6a · Done | [Compare providers and models](generation-provider-comparison.md) using public evidence | Small–moderate | High |
| 4.6.6b · Implemented | [Calculate expenditure](#466b-calculated-expenditure-and-price-estimates) from a whole-request estimate | Moderate | Extra High |
| 4.6.6c.1 · Implemented | [Exercise fal HTTP communication offline](#466c1-fal-http-communication) with controlled exchanges | Moderate–large | High |
| 4.6.6c.2 · Implemented | [Verify desktop responsiveness and recovery](#466c2-desktop-responsiveness-and-recovery) with slow and interrupted responses | Small–moderate | High |
| 4.6.6d · Done | [Explore the selected API and prove the adapter offline](#466d-bounded-live-exploration) | See individual steps | High–Extra High |
| Accounting · Implemented offline | [Preserve exact USD amounts](#exact-usd-amounts) | Moderate–large | Extra High |
| F10–F19 · Implemented | [Review generation, production runs and domain laws](futures.md#generation-and-production-runs) | See individual steps | High–Extra High |
| 4.6.6e.1 · Implemented offline | [Respect provider timing and distinguish permanent loss](#466e-enable-the-selected-provider) | Moderate | Extra High |
| 4.6.6e.2 · Implemented offline | [Recover throughout the workspace and on reopening](decisions/0024-workspace-generation-recovery.md) | Moderate–large | Extra High |
| 4.6.6e.2 · Compared offline | [Keep synchronous steps and desktop observation](decisions/0024-workspace-generation-recovery.md#when-to-reconsider-synchronous-ports) | Small–moderate | High |
| 4.6.6e.3 · Installed | [Enable WaveSpeed in the installed desktop](#466e-enable-the-selected-provider) | Small–moderate | High |
| 4.6.6e.4 · On hold | Try one live desktop purchase with fresh producer authorization | Small | High |

**From 4.4.** A generator gets the original run ID, operation ID and prepared request at submission. Reconciliation gets the saved progress, including any known job ID. Retrieval gets the progress and a stable result ID. Provider-specific URLs, credentials and job lookup details stay in the adapter. Supply a final result set only when it is stable. Check whether results can expire before that point. Revisit the contract if the provider requires incremental retrieval. Free speech and quoted generation use separate submission ports and share one ledger.

##### 4.6.1 Provider contract research

**Complete · 2026-12-18.** The [provider contract note](mureka-api-contract.md) records the public schemas, [synthetic exchanges](mureka-api-contract.md#representative-offline-exchanges) and [evidence still needed](mureka-api-contract.md#what-remains-open). No live requests or charges. The producer prefers O2 for its genre choices with Scripture lyrics. Consumer website experience and third-party integrations cannot establish API behavior.

The published O2 rate includes half a cent per song. Billing exposes account totals in cents. Task lookup supplies no final debit. The [ledger](decisions/0002-replaceable-workflow-steps.md#offline-accounting-contract) keeps the half-cent component exactly. [4.6.6b](#466b-calculated-expenditure-and-price-estimates) allows completion without independent settlement evidence.

##### 4.6.2 Settings and credentials

**Implemented offline · High reasoning.** The [desktop examples](../tests/acceptance/main/test_settings.py) exercise both workspaces, interrupted speech, local playback and a shared credential double. Use a fresh development database for the new schema. No OS credential store or Mureka account participates in the tests.

| Step | Demonstrate | Effort |
| --- | --- | --- |
| 4.6.2a | Distinguish [provider, generator and model](domain/ubiquitous-language.md#who-made-a-performance). Give a generator stable identity independent of its label. A local engine needs no invented model. | Small–moderate |
| 4.6.2b | Preserve that identity on the generation request through admission, SQLite and restart. Require the original generator for recovery. Reject a mismatch before contacting either provider. | Small–moderate |
| 4.6.2c | Save the preferred generator per workspace through `app/settings`. Use it for new work. Keep speech usable without a credential store. | Small |
| 4.6.2d | Manage one credential per provider for the current OS user. Isolate the OS store behind `credential_adapter`. Give a generator access only to its own credential. | Moderate |
| 4.6.2e | Deliver desktop Settings. Explain which choices apply to this workspace and which affect every workspace. Distinguish a configured key, a missing key and an inaccessible store. | Moderate |
| 4.6.2f | Reopen after a change. Verify the original performance, recovery route, remaining attempts and reservations through the existing production views and contracts. | Small–moderate |

**Two workspaces, one credential.** Choose speech in one and Mureka in the other. Configure a key once, reopen both, then select Mureka in the first workspace. The same credential is available. Cancel a change, then replace and remove the key. Check the effect across both workspaces, including one closed during the change. Simulate a locked or unavailable store. Use a shared double and keep secrets out of workspace data, views and diagnostics.

**Changing preference preserves the original performance.** Generate a speech take and interrupt a separate speech request. Select Mureka and reopen. Inspect the saved take in **Arrangement** and audition it locally. **Resume** still checks the original speech operation. With no evidence of its outcome, keep the hold and start no new performance. Mureka remains selectable for future work. Explain why new generation is unavailable until it is implemented and authorized. Never silently run speech in its place.

The [billing schema](mureka-api-contract.md#settings-and-account-identity) includes an `account_id`. [ADR 0022](decisions/0022-provider-settings-and-credentials.md#provider-account-identity) explains why the workbench leaves account management to the producer. Settings stays local.

[ADR 0022](decisions/0022-provider-settings-and-credentials.md) records backend selection and the risk of a failed macOS key replacement. See **Settings and provenance** in the [architecture diagram](architecture.drawio), [enforced authority](domain/conditional-authority.md#settings-and-generation-history) and [deferred decisions](production-opportunities.md#provider-identity-and-production-history).

##### 4.6.3 Prepare a Mureka request

**Implemented offline · High reasoning.** In a workspace that prefers Mureka · O2, approve or reopen a song and inspect **Request preview** beside **Arrangement**. The [desktop example](../tests/acceptance/main/test_settings.py) reopens a repeated chorus and verbatim prompt with the key store locked. A new approval with an oversized prompt replaces the preview with an explanation. Editing removes the old input. Existing operations remain recoverable even when the current input is incompatible.

The [offer query](../src/bible_music/app/generation/generation.py) reads the workspace preference once per offer. The editor combines this proposal with a [single snapshot of allowance and history](futures.md#f13-distinguish-offers-history-and-recovery). Both queries check the displayed approval against the latest saved revision before rendering. [RequestPreparation](../src/bible_music/app/generation/ports/outbound.py) can render without submission or recovery. Only speech is registered for free submission. The [composition root](../src/bible_music/main/desktop.py) wires the [offline vocal artist](../src/bible_music/artist_adapter/vocals.py) into [Mureka preparation](../src/bible_music/generation_adapter/mureka.py). Preparing a request uses no credential, provider traffic, operation or reservation. The installed WaveSpeed service uses [SupplyKey](../src/bible_music/app/settings/credentials.py) only for authenticated work.

The preview uses two performances, the published default. The minimum and input grammar remain open. The [rendering decisions](mureka-api-contract.md#preparing-the-approved-arrangement) are local assumptions. Keep [vendor controls](production-opportunities.md#generation-controls) deferred.

##### 4.6.4 Paid generation authority

**Implemented offline · Extra High reasoning.** The [desktop example](../tests/acceptance/main/test_settings.py) uses real O2 preparation, Qt and SQLite with a controlled quote. Direct Mureka submission remains disabled. A missing maximum leaves the proposed pair inspectable with zero submittable performances. The production run keeps its original history and **Resume generation** even when one attempt remains. Use a fresh development workspace for the new schema.

| Decision | Outcome in the controlled example |
| --- | --- |
| Inspect a pair at $0.09 with one attempt or an $0.08 cap | Explain the shortfall. No work starts. |
| Allow five attempts and $0.14 for the plan | Opening **Request preview** enables **Authorize 2 performances · up to $0.09**. Only admission fixes the limits. |
| Settle the first pair at $0.045 while awaiting recordings | Three attempts and $0.095 remain. Keep the actual debit exactly. |
| Lose the next reply and reopen | One attempt and $0.005 remain available. Hold $0.09 and both slots. The producer can inspect the pair again. |

**Why a quote is a value.** The [generation quote](../src/bible_music/domain/production_run.py) joins the exact prepared input, song, count, whole-request price and its basis. [GenerateTakes](../src/bible_music/app/generation/generation.py) checks the preference and approval, prepares and prices again and compares a confirmation of all those terms. Even a cheaper price requires reinspection. Give the ledger and the quoted submission port the same quote. Under one write lock [SQLite](decisions/0010-local-sqlite-persistence.md#offline-generation) rechecks the saved preference, approval, limits, recording usage and operation identity and reserves funds and slots. Only after commit can submission run. [Conditional authority](domain/conditional-authority.md#generate-and-recover)

**Precision and evidence.** Enter the run cap in whole US cents. Store and compute in [whole billionths of a dollar](#exact-usd-amounts). The [ledger](decisions/0002-replaceable-workflow-steps.md#offline-accounting-contract) keeps maximum, actual charge and available funds distinct. The example supplies synthetic settlement evidence. Provider balance, credits and producer authority remain separate. Neither the $0.09 bound nor the $0.045 debit establishes [actual billing](mureka-api-contract.md#price-and-settlement).

##### 4.6.5 Submission and recovery

**Implemented offline · Extra High reasoning.** The [desktop scenarios](../tests/acceptance/main/test_settings.py) now exercise the [Mureka adapter](../src/bible_music/generation_adapter/mureka_generation.py) through Qt, Settings, SQLite and WavPack. Tests supply a synthetic credential store, [expected HTTP exchanges](../tests/fixtures/mureka.py), a whole-request maximum and independent task-specific settlement evidence. The installed desktop has no direct Mureka transport.

| Interruption or change | What the examples prove |
| --- | --- |
| No key is available before submission | Release the reservation. No generation request left the adapter. An HTTP error **on the POST** cannot establish this. |
| Submission reached the transport and the reply was lost | One POST across restart, credential replacement, a switch to speech and Resume. With no task ID, hold both attempts and $0.09. Make no speculative lookup. |
| A replacement key cannot read the original task | Check the saved job with the current key. A 401 or 404 preserves the $0.09 calculation and pending results. Restore access and resume the same task. |
| A result link expires after saving the first WAV | Keep both song identities. Accept reordered results with renewed links, retrieve only the missing original and audition both locally with the key store locked. |
| A receipt arrives while polling, or never arrives | Record a confirmed debit separately from task status. With no receipt, finish at the calculated amount once every original is accounted for. |

**Where authority changes hands.** Only fresh admission can reach [quoted submission](../src/bible_music/app/generation/ports/outbound.py). The [F14 application coordinator](futures.md#f14-consolidate-quoted-submission-policy) consumes permission once against the exact quote before sending. A competing local refusal can release only a fresh reservation. Resume opens a fresh recovery capability for the original generator. Temporary links last for one invocation. The [adapter cases](../tests/component/generation_adapter/test_mureka_generation.py) cover rate limits, ambiguous replies, incomplete and conflicting results, and retries.

**Keep the inspected proposal.** Encoding uses the admitted lyrics, prompt, model, lead vocal and count. The display label is presentation only. Today’s offline artist is free and repeatable. Before introducing a nondeterministic or billable artist, preserve its proposal for inspection and revalidate that saved choice without purchasing another.

##### 4.6.6 Live verification

**Producer direction · 2026-12-20.** Try **fal with Mureka O2** first. Explicitly request `mureka-o2`, approved lyrics and prompt, the artist’s vocal choice and one WAV. Keep WaveSpeed as a second route to O2 and local ACE-Step 1.5 as an alternative to audition if O2 disappears. These are separate producer choices. Never switch automatically. Defer [model discovery and editable rates](production-opportunities.md#settings-for-several-models).

###### 4.6.6a Compare providers and models

**Research complete · 2026-12-20 · $0.** The [comparison](generation-provider-comparison.md) recommends trying fal first. Its general Mureka endpoint lists O2 at $0.045 with approved lyrics, one song, vocal gender direction and selectable lossless WAV. The published $1 minimum differs from the $10 the producer later saw at checkout. WaveSpeed lists O2 at $0.07. [Local ACE-Step 1.5](generation-provider-comparison.md#if-o2-disappears) is the first alternative to audition if O2 disappears. No credential, API probe, wallet purchase, support inquiry or code change.

**Before enabling fal**, check purchase identity, native lossless delivery and private retrieval across restart in the [bounded experiment](generation-provider-comparison.md#smallest-experiment-that-could-change-the-decision). The [direct adapter](#465-submission-and-recovery) proves a different protocol. Keep each provider's credentials, submitted request and recovery identity distinct even when both offer O2.

**Criteria for rechecking the choice**

**Why reasoning matters.** With Scripture lyrics the producer has heard other models repeatedly drift toward gospel despite diverse musical direction. Start with O2 and look for documented reasoning or musical planning in alternatives. Record what the developer actually claims about reasoning or chain of thought. A label alone cannot establish comparable musical behavior. Flag a promising alternative with uncertain reasoning capability for producer review.

| Evaluate each provider and model together | Evidence to record |
| --- | --- |
| Required for production | Supply approved lyrics and fixed prompts, explicitly select the model, recover the same task and distinct performances after restart, obtain the original lossless performance for each take and fund repeated use economically. |
| Recording fidelity | Identify the exact WAV or other lossless output, any separate charge, link lifetime and renewal. Check whether the workbench can preserve and export the original. Reject MP3-only delivery. A conversion cannot restore lost audio. |
| Strong preferences | A single performance per request, vocal gender direction and competitive cost per usable performance. Accept the smallest supported batch when one is unavailable. |
| Additional value | Task-specific billing evidence, access to multiple models, region regeneration and optional stem extraction. Compare repair costs with the possibility of [local separation](production-opportunities.md#recording-quality-and-surgical-repair). |
| Operational fit | Check purchase and result identity, polling costs, lost replies, retention, model retirement, usage rights, data handling and evidence of authorized integration. Note task-level charges, repair options and [shared services](production-opportunities.md#several-services-through-one-provider) where available. |
| Evidence gaps | Distinguish documented support, a sample, producer experience, a missing guarantee and an explicit incompatibility. Give each unresolved question a cheap way to test it if possible. |

**Compare cash required with usage.** Use [730 performances and roughly 32 keepers](production-opportunities.md#measure-the-work-saved-and-the-keepers-missed) as an illustrative year. Show the first purchase, smallest repeat purchase, credit expiry and renewal, unused credit, per-song cost and cost per keeper. Include a lower-volume case if fewer attempts produce a keeper. Separate generation from optional stems, repairs and listening. The producer's roughly $12/month web subscription is useful context. Compare what it actually includes.

Keep the [cash comparison](generation-provider-comparison.md#cash-and-cost-per-keeper) separate from keeper quality. In any listening comparison, hold lyrics and prompt constant across models within each example, vary genre across examples and include an [unexpected genre choice](creative-principles.md#an-unexpected-keeper). Leave listening and the final choice to the producer.

###### 4.6.6b Calculated expenditure and price estimates

**Implemented offline · Extra High reasoning.** The original example used a synthetic price and inline WAV. The table records the subsequent [fal example](#466c2-desktop-responsiveness-and-recovery). The shared desktop scenarios now use [WaveSpeed](#466d5-wavespeed-in-the-offline-desktop). The table uses [exact USD](#exact-usd-amounts) for the fractional fal example. Start a fresh development workspace for the new price columns.

| Producer action or evidence | What happens to the $1 run with one attempt |
| --- | --- |
| Inspect one fal O2 performance | Show a local $0.045 estimate, vocal preference, approved lyrics, verbatim prompt and WAV. No key lookup or price exchange. |
| Authorize and receive an incomplete estimate | Keep the input inspectable. No submission, run or attempt consumed. |
| Authorize and receive $0.048000001 | Show $0.048000001. Reopen **Request preview** to authorize the changed terms. |
| Confirm again at the same price | Reserve $0.048000001 and one attempt together before submitting. |
| Receive acceptance and save the original | Count $0.048000001 calculated, $0 reserved and $0.951999999 available. No attempts remain. Reopen and audition without a receipt or another purchase. The operation still identifies its original estimate even when the current offer changes. |

**Keep inspection local.** The [desktop](../src/bible_music/desktop_adapter/arrangement_presenter.py) refreshes offers automatically. [Quoted submission](../src/bible_music/app/generation/ports/outbound.py) separates local `preview_price` from the free `check_price` allowed only after explicit consent. [GeneratorSelection](../src/bible_music/app/generation/generation.py) retains a revised quote for the same request and work in the open session. Changing the price basis alone also requires fresh consent. The check happens before the admission transaction. A price check can disclose lyrics, so never move it into approval, refresh or Resume.

**Keep pricing at the edge.** [FalPricing](../src/bible_music/generation_adapter/fal.py) expects complete costs for generation and all required reads. It shares the [exact total calculation](../src/bible_music/generation_adapter/pricing.py) with WaveSpeed. Both the local offer and the authorized price check include the configured cost of required reads. Without that cost there is no complete offer. The [direct Mureka example](#465-submission-and-recovery) supplies a synthetic maximum. Neither path grants spending authority. Preserve [the original price and basis](decisions/0010-local-sqlite-persistence.md#persisted-state) through restart and settlement. A provider can exceed an estimate. Show any overrun, preserve existing holds and authorize no further paid work beyond available funds. Reject a contradictory charge above a promised maximum. Keep the original evidence if a receipt cannot be represented exactly.

**Recovery.** [Acceptance](decisions/0002-replaceable-workflow-steps.md#offline-accounting-contract) consumes every requested attempt and the whole price once, even on failure or partial delivery. A receipt replaces that calculation. Uncertainty keeps both holds. Rejection before work and cost releases both. [Resume and deletion](domain/conditional-authority.md#generate-and-recover) depend on acceptance and missing results. Never poll just to get a receipt. Manual expense corrections and budget changes remain [future work](#3-production-runs-and-limits).

**Handoff to 4.6.6c.** The [fal examples](../tests/unit/generation_adapter/test_fal.py) describe interpreted pricing evidence. They establish no live response schema. Keep price checks, submission, queue reads and private downloads distinct. Use controlled local exchanges to exercise those boundaries. [Live questions](generation-provider-comparison.md#what-fal-would-have-to-prove) include O2 estimate coverage, required read costs, job identity, precision, event finality, permissions and original WAV quality.

###### 4.6.6c.1 fal HTTP communication

**Implemented offline · High reasoning · $0.** The [fal adapter](../src/bible_music/generation_adapter/fal_generation.py) implements the existing quoted submission and recovery ports. Its [contract examples](../tests/component/generation_adapter/test_fal_generation.py) use synthetic replies based on [public documentation](generation-provider-comparison.md#what-fal-would-have-to-prove). No live observation, key, provider selection or desktop change. The [installed desktop](../src/bible_music/main/desktop.py) has no fal service.

| Evidence | Adapter behavior |
| --- | --- |
| Explicitly authorized [price check](https://fal.ai/docs/platform-apis/v1/models/pricing/estimate) | Send the same one-song input used for submission. Require a complete account-priced USD total matching the single input item. Include the configured cost of required reads exactly. Unknown costs block admission. |
| Fresh admission | Commit uncertainty against the exact quote before sending once with the current key. Request [owner-only files](https://fal.ai/docs/documentation/model-apis/file-access-controls) and disable [queue retries](https://fal.ai/docs/api-reference/inference-api). No client retries or redirects. |
| Lost response or unrecognized queue routes | Leave acceptance uncertain and hold the attempt and price. Without a usable job identity Resume stops before credential access. |
| Accepted request | Save the request ID only when both supplied URLs match the canonical owner/app routes for that ID. They round-trip through this single value. Reject mismatched IDs and routes on polling. If fal varies the routes, revisit adapter-owned persistence before enabling it. |
| Resume | Poll the saved job once with the current key. Even a completed job needs a separate result read. Recognized validation failure or cancellation ends with no recording and the calculated expense. Missing metadata, contradictory results and ambiguous errors stay unresolved. |
| [One performance](../src/bible_music/generation_adapter/fal_recording.py) | Match the top-level song with its optional nested copy. Keep its song ID or use the request ID with a distinct prefix when absent. Save the identity before retrieving the companion or primary WAV. Conflicting IDs or multiple songs stop recovery. |
| Missing media | Preserve the pending result. On a fresh Resume, reread the result and request a fresh five-minute token for the trusted CDN v3 file. A missing object alone proves neither permanent loss nor a refund. |

**Transport.** The [client](../src/bible_music/generation_adapter/fal_http.py) uses a verified TLS context, a 30-second socket timeout and separate 1 MiB JSON and 128 MiB audio limits. Each exchange closes its connection. Only the temporary bearer token goes to `v3b.fal.media`. The adapter checks a complete RIFF PCM WAV and returns the original bytes unchanged. These checks cannot establish how the provider rendered the audio.

**Before enabling live submission.** The desktop scenarios assume zero read costs. An [adapter example](../tests/component/generation_adapter/test_fal_generation.py) adds a synthetic $0.000000001 for reads. Establish permissions, cost of reads and coverage of the exact O2 input. Confirm status and error shapes, WAV format and fidelity, ACL enforcement, token lifetime, expiry and restart behavior.

###### 4.6.6c.2 Desktop responsiveness and recovery

**Implemented offline · High reasoning · $0.** This step first exercised the production Qt editor, application, SQLite, WavPack and fal adapter together. The table records those results under the original whole-mill accounting rule. See [exact USD](#exact-usd-amounts) for the later replay of the price change. The [composition root](../src/bible_music/main/desktop.py) still accepts a `FalService` and opens a fresh recovery adapter per Resume. The [shared functional scenarios](#466d5-wavespeed-in-the-offline-desktop) moved to WaveSpeed in 4.6.6d.5. The installed desktop still offers direct Mureka inspection and local speech generation.

| Producer experience | Independent evidence |
| --- | --- |
| Inspect a $0.045 estimate, encounter an incomplete price, then inspect and authorize the former rounded price of $0.049 | Preview never reads the fal key. Only the newly authorized price reaches submission. Acceptance recorded $0.049 calculated before any recording arrived. Resume fetches the result and WAV. |
| Click Generate again while the submission reply is held, then lose the reply | A second session already sees $0.045 reserved, $0.955 available and zero attempts left. After switching to speech and reopening, Resume keeps both holds. Exactly one submission across both sessions. No key lookup or speculative poll without a usable request ID. |
| Click Resume again while the original download is held, then request close | Another session already sees one pending recording. The window closes after the truncated response. Reopen with speech selected and Resume the original fal job with a fresh token. One saved recording, one attempt and $0.045 calculated once. |
| Lock the key store, reopen and audition | The desktop plays the exact WAV from SQLite with no key read or provider traffic. |

**Why the second session matters.** While the worker waits, the [Qt driver](../tests/acceptance/main/qt_passages_driver.py) queues a repeated click and observes its delivery with the control disabled. A separate window writes a generator preference to the same workspace and reads progress before the reply is released. That checks both the commit point and writer availability through public behavior. The existing [background worker](../src/bible_music/desktop_adapter/background.py) and per-operation connection factories suffice. This example covers an orderly close and reopen. Process termination and network timeout guarantees remain outside its scope.

**Test boundary.** [FalExchanges](../tests/fixtures/fal_http.py) continues to exercise the [fal adapter](../tests/component/generation_adapter/test_fal_generation.py), including private retrieval with a renewed token. The [WaveSpeed fixture](../tests/fixtures/wavespeed.py) now supplies the slow and interrupted exchanges across desktop sessions. [Direct Mureka exchanges](../tests/fixtures/mureka.py) cover two-choice delivery. Provider setup and traffic assertions live outside [PassagesScenario](../tests/acceptance/main/passages_scenario.py) and the driver. [ADR 0014](decisions/0014-acceptance-test-driven-development.md#choosing-a-representative-adapter) · [ADR 0003](decisions/0003-replay-and-live-evaluation.md#controlled-provider-traffic)

**If revisiting fal.** Check the [open contract questions](#466c1-fal-http-communication) against authorized observations before enabling fal. Revisit which desktop examples to repeat with fal if it becomes a production option.

###### 4.6.6d Bounded live exploration

**21 December 2026 · Free checks only · $0 spent.** The [replacement key](generation-provider-comparison.md#replacement-key-with-all-models-allowed) priced fal's example with an empty wallet. Versioned Mureka endpoints reported unsupported estimates. The shared O2 route still returned [endpoint_not_found](../tests/fixtures/replays/fal/o2-unavailable.json). Hold funding. Verify that fal can serve O2 before considering a published-rate policy. WaveSpeed remains the fallback.

**22 December 2026 · [WaveSpeed research](wavespeed-o2-research.md) · $0 spent.** The producer has $1 in WaveSpeed signup credit. A dedicated O2 route lists $0.07 for one WAV. Check trial eligibility, purchase identity, media privacy, original encoding and actual billing before selecting a live implementation. No WaveSpeed credential or credit used.

**23 December 2026 · [Authenticated WaveSpeed discovery](wavespeed-o2-research.md#authenticated-discovery) · $0 spent.** The dedicated O2 route quoted $0.07 for one WAV and $0.14 total for two. A filtered billing search succeeded. A dummy prediction lookup returned 404. The balance stayed at $1.00. Four sanitized HTTP exchanges are ready for offline tests. Trial eligibility, successful retrieval, WAV provenance and actual billing remain open.

**23 December 2026 · [WaveSpeed purchase and recovery](wavespeed-o2-research.md#one-live-purchase) · $0.07 spent.** One approved O2 submission for 2 Peter 2:1–3 in electro swing. The trial balance fell from $1.00 to $0.93. A fresh process recovered the same prediction and two downloads matched byte for byte. WavPack restored the complete WAV. The single debit was already visible during processing. Five sanitized exchanges extend the discovery examples. This completes the authorized purchase. No more live spending without separate approval.

**WaveSpeed installation decision.** The producer accepts that the observed media link worked without credentials. Preserve the exact file locally and distinguish delivered PCM from evidence of native lossless generation. Link renewal, expiry, failed-job refunds and settlement finality remain open. No further purchase is needed for the offline work.

| Step | Evidence to leave for the next step | Effort | Reasoning |
| --- | --- | --- | --- |
| 4.6.6d.1 · Done | [Discover WaveSpeed](wavespeed-o2-research.md#authenticated-discovery) with synthetic input. Catalog, access, read costs and one vs two WAV estimates checked without inference. | Small | High |
| 4.6.6d.2 · Done | [Observe one purchase](wavespeed-o2-research.md#one-live-purchase). A single prediction identified the sole WAV. The same debit changed order state without changing its timestamp. | Small–moderate | Extra High |
| 4.6.6d.3 · Implemented offline | [Remove account tracking](decisions/0022-provider-settings-and-credentials.md#provider-account-identity). Both quoted adapters check the exact quote before one submission. Current access can recover the original job. | Moderate | Extra High |
| 4.6.6d.4 · Implemented offline | [WaveSpeed O2](wavespeed-o2-research.md#offline-adapter) prepares one WAV, checks its total estimate, submits once and recovers by prediction ID. The media GET carries no credentials. | Moderate | High |
| 4.6.6d.5 · Implemented offline | [Recover one WAV across desktop sessions](#466d5-wavespeed-in-the-offline-desktop) after changing generator and key. Verify one attempt and local audition without a receipt. | Moderate | High |
| Accounting · Implemented offline | [Preserve exact USD amounts](#exact-usd-amounts) from consent to settlement. | Moderate–large | Extra High |

**4.6.6d.3 · 23 December 2026 · Offline.** Removed the account value, persisted account ID, username mapping and account lookups. Use a fresh development workspace. [Settings](../src/bible_music/desktop_adapter/settings.py) advises against switching accounts during pending work. [Direct Mureka](../tests/acceptance/main/test_settings.py) uses a replacement key from another workspace for the saved task. [fal](../tests/component/generation_adapter/test_fal_generation.py) still checks the price available to the key. Access failures cannot prove rejection, settle the operation or retire a recording.

**Two decisions protect a purchase.** Admission prevents reserving the same operation twice. It cannot stop an adapter from sending twice against one reservation. Before the generation POST, [SubmissionAuthority](../src/bible_music/app/generation/ports/outbound.py) loads the operation under a [write lock](decisions/0010-local-sqlite-persistence.md#offline-generation). [Generation progress](../src/bible_music/domain/generation_progress.py) checks the request, song, count, amount and basis and changes reserved to uncertain. Only a successful commit allows sending. No new state or account identifier is needed. A crash immediately after commit can leave a hold even if nothing left the machine. Resume never resubmits.

**Interruption check.** For each adapter, a file-backed SQLite exercise changed the prompt, then sent the original quote once and discarded the reply before recording progress. After reopening, the same submission failed before transport. A separate exercise with four SQLite connections competing for the same Mureka operation reached the controlled transport exactly once. The [storage examples](../tests/component/storage_adapter/test_generation_admission.py) cover quote equality and reopening. The [adapter examples](../tests/component/generation_adapter/test_fal_generation.py) cover the order of the write and POST.

**4.6.6d.4 · 23 December 2026 · Offline.** The [third paid adapter](../src/bible_music/generation_adapter/wavespeed_generation.py) uses the same ports, domain, credential supply and schema. [Direct Mureka](../src/bible_music/generation_adapter/mureka.py) and [fal](../src/bible_music/generation_adapter/fal.py) now call the [O2 renderer](../src/bible_music/generation_adapter/o2.py) independently. Each route owns its limits, performance count and use of a vocal artist. WaveSpeed preserves the prompt and leaves the separate preference absent. See the [observed and synthetic cases](wavespeed-o2-research.md#offline-adapter).

**Separate integration exercise.** A temporary SQLite workspace and controlled HTTP exercised the application without Qt. A synthetic discount from $0.07 to $0.035 stopped admission for fresh consent. An independent connection saw the $0.035 hold before the submission reply, then the saved result before an interrupted download. After switching to speech, replacing the synthetic key and reopening, Resume returned the same one take twice. Its original WAV matched byte for byte. One submission, one attempt, $0.035 calculated, $0.965 available from $1 and no settlement. A second exercise lost the submission reply. Two restarts preserved both holds without a key lookup or another HTTP request. These development observations motivated the following scenarios.

###### 4.6.6d.5 WaveSpeed in the offline desktop

**Implemented offline · High · $0.** Select **WaveSpeed · Mureka O2** in the [controlled workspace](../tests/acceptance/main/test_wavespeed_generation.py). The [composition root](../src/bible_music/main/desktop.py) binds quoted submission to the workspace ledger and opens a fresh recovery adapter per Resume. [4.6.6e.3](#466e-enable-the-selected-provider) now runs these examples through the installed service. No real credential, billing search or generation is needed.

| Producer action | Evidence from the desktop and [controlled traffic](../tests/fixtures/wavespeed_http.py) |
| --- | --- |
| Inspect the approved song, authorize, then encounter an incomplete price and a discount | Preview shows one WAV, the approved prompt and lyrics, no separate vocal preference and $0.07 estimated. No WaveSpeed key lookup or traffic during inspection. The drop to $0.035 and a further change to $0.034999999 each require fresh consent. After acceptance $0.965000001 remains from $1. The recording is playable without a receipt. |
| Try Generate again while the worker awaits a reply, then lose the reply | A second window sees $0.07 reserved and no attempts left. After switching to speech, two restarts and two Resume actions preserve both holds. No prediction ID means no key lookup, polling or resubmission. |
| Request close during a truncated download, change preference and replace the synthetic key | Another window sees one recording pending before the download ends. Reopen with speech selected. Resume checks the saved prediction with the replacement key. The media GET carries no credential. One submission, one attempt, $0.07 calculated once and one take. After another restart the locked key store stays untouched and the playback buffer matches the WAV byte for byte. |

**Decision to revisit.** [ADR 0014](decisions/0014-acceptance-test-driven-development.md#choosing-a-representative-adapter) chooses WaveSpeed for the shared single-performance functional scenarios. Keep provider contracts at component scope. Before enabling a second paid route, consider whether to run selected scenarios against more than one fixture configuration. Keep the benefit of finding provider-specific wiring defects in view alongside the cost of multiplying desktop tests.

###### Exact USD amounts

**Implemented offline · Moderate–large · Extra High.** The observed $0.07 WaveSpeed price needed no rounding. The pressure came from other valid amounts. [fal billing](https://fal.ai/docs/platform-apis/v1/models/billing-events) reports billionths of a dollar and [WaveSpeed billing](https://wavespeed.ai/docs/check-billings) reports millionths. Two distinct prices could previously round up to the same mill and share consent.

| Example | What the workbench preserves |
| --- | --- |
| [WaveSpeed desktop](../tests/acceptance/main/test_wavespeed_generation.py) | A change from $0.035 to $0.034999999 stops before admission. Reinspect and authorize the new price. Reopen to see $0.965000001 available from $1. |
| [fal estimate](../tests/component/generation_adapter/test_fal_generation.py) and [settlement](../tests/unit/domain/test_production_run.py) | A complete $0.048000001 estimate leaves $0.951999999. A synthetic $0.048 final receipt restores $0.000000001 once. The original price and basis survive settlement. |
| [Submission after reopening](../tests/component/storage_adapter/test_generation_admission.py) | A change of one billionth or only the basis fails the quote check. The original reservation still permits exactly one submission. |
| [Competing holds](../tests/unit/domain/test_production_run.py) and [storage range](../tests/component/storage_adapter/test_production_runs.py) | One billionth short blocks admission. A confirmed overrun preserves other holds. An out-of-range receipt rolls back. A known zero remains distinct from missing evidence. |

**Where precision belongs.** [USD](../src/bible_music/domain/usd.py) owns exact nonnegative amounts. The [run](../src/bible_music/domain/production_run.py) owns authority over artist work, generation, listening and region repair. It reserves the complete price without a cushion. The [pricing adapters](../src/bible_music/generation_adapter/pricing.py) combine the provider total and required reads using exact arithmetic. [F15](futures.md#f15-distill-production-accounting) moved the workspace range check into the application. The [run balance](decisions/0002-replaceable-workflow-steps.md#run-balance) keeps totals exact even when they exceed the largest single entry. A view exposes integer billionths. The desktop still accepts a new cap in whole cents and displays two to nine decimal places. [Accounting decision](decisions/0002-replaceable-workflow-steps.md#offline-accounting-contract) · [Fresh workspace required](decisions/0010-local-sqlite-persistence.md#persisted-state)

**Offline experiments.** A temporary SQLite workspace and controlled fal HTTP reproduced the fal example, including repeated settlement across restarts. The permanent desktop example stays with [WaveSpeed](decisions/0014-acceptance-test-driven-development.md#choosing-a-representative-adapter). A separate check compared 5,000 amounts through both adapters and desktop display under reduced decimal precision. A [permanent storage example](../tests/component/storage_adapter/test_production_runs.py) now reopens two maximum-sized charges whose sum exceeds a single SQLite integer. Keep totals derived from individual entries if the ledger changes.

**What remains unknown.** A precise estimate still cannot establish the wallet debit. Require independent final evidence and keep [reconciliation](production-opportunities.md#reconcile-a-production-run) separate from recovery. If a future spending policy adds a cushion, show the estimate, amount held and reason separately.

**Scope.** [Switching accounts during work](production-opportunities.md#recovery-after-a-credential-change) remains the producer’s responsibility. Keep Settings available and allow credentials to change between pricing and admission. Keep [producer-directed reconciliation](production-opportunities.md#reconcile-a-production-run) independent of delivery and [model discovery](production-opportunities.md#settings-for-several-models) independent of request validation. Neither feature is required to demonstrate O2.

Record dated observations separately from assumptions. Turn sanitized exchanges into offline contract tests. Replace identifiers and exclude credentials, signed URLs and private material. Keep all live traffic outside verification and mutation suites.

###### 4.6.6e Enable the selected provider

**Decisions.** The producer accepts [link-based media access and unknown upstream fidelity](wavespeed-o2-research.md#open-questions-before-installation). Preserve the delivered WAV exactly. Keep the link transient and out of logs and views. Start with [synchronous application steps and workspace scheduling](decisions/0024-workspace-generation-recovery.md). Use controlled HTTP and virtual time throughout implementation.

**4.6.6e.1 · Implemented offline.** [WaveSpeed Resume](../tests/acceptance/main/test_wavespeed_generation.py) enforces the two-second interval on status reads and link renewal. A failed read can extend the deadline or require intervention. [Timing guidance](decisions/0024-workspace-generation-recovery.md#timing-and-intervention) survives reopening. Explicit deletion of the matching prediction ends delivery even if the final result set remains unknown. [Replay examples](../tests/unit/domain/test_generation_progress.py) preserve prior outcomes, retrieval order and accounting in either receipt order. Use a fresh workspace.

**4.6.6e.2 · Implemented offline.** [Discover due purchases](../src/bible_music/app/generation/recovery.py) across the workspace and recover each under its original identity. [One desktop timer and two workers](../src/bible_music/desktop_adapter/workspace_recovery.py) let a second song finish during a slow download. A time limit on status reads cannot prevent overlapping downloads. Hold each operation through registration. On reopening, respect backoff, skip finished work and use current access for the original generator. [Examples](../tests/acceptance/main/test_wavespeed_generation.py) cover missing IDs, interruption, full disk, navigation, selection and draft preservation. Both designs passed the [reactive comparison](decisions/0024-workspace-generation-recovery.md#when-to-reconsider-synchronous-ports). Keep the synchronous application steps.

**4.6.6e.3 · Installed · High · $0 spent.** The [desktop](../src/bible_music/main/desktop.py) defaults to macOS speech. Direct Mureka remains preview-only. **WaveSpeed · Mureka O2** can buy one WAV. The [two key panels](decisions/0022-provider-settings-and-credentials.md#credential-handling) bind to separate provider IDs regardless of preference. The workbench never reads the research key. Opening Settings checks local status. Preview and history stay local. Authorizing sends the lyrics and prompt for pricing and permits a purchase on matching terms.

**What the tests establish.** [Desktop scenarios](../tests/acceptance/main/test_wavespeed_generation.py) use the installed service with a controlled HTTPS connection, OS store, clock and alarm. A direct Mureka key alone sends no request to WaveSpeed. Replace the WaveSpeed key, authorize once and remove it independently. The existing scenarios cover changed estimates, a lost reply, recovery after switching to speech and local audition with locked credentials. Keep [the absent-service example](decisions/0014-acceptance-test-driven-development.md#choosing-a-representative-adapter) when changing installation defaults.

**Operational limits.** [Pricing evidence and open questions](wavespeed-o2-research.md#installed-desktop) support the assumption of zero-cost reads. Opening a workspace can immediately use the current key for outstanding jobs with a known ID. A missing ID can leave a reservation unresolved. Recovery never submits. The actual charge can differ from the estimate. Preserve calculated expenditure until independent reconciliation is justified.

**4.6.6e.4 · Optional live experiment on hold.** Obtain fresh authorization for the exact request and spend before any purchase. Observe desktop submission, recovery and local playback. Record sanitized evidence separately from the offline suite. Use an isolated workspace and the Settings entry for WaveSpeed. Check for one generation POST, the original prediction after reopening and local playback with provider access removed. Stop on an ambiguous response. Never purchase again to recover a missing ID.

#### 4.7 From Scripture to two reviewable takes

**Demonstrated offline.** The [desktop example](../tests/acceptance/main/test_settings.py) starts with a supplied verse, approves a verse-only arrangement with the fixed prompt “Muted brass” and submits one request for two performances. The first WAV saves and the second link expires. After reopening, the producer approves a repeated chorus and a different prompt before choosing **Resume generation**. The provider lists the choices in reverse order. Only the missing WAV downloads. The first take keeps its identity.

| Evidence for the same two attempts | Calculated | Settled | Reserved | Available under a $0.09 cap |
| --- | --- | --- | --- | --- |
| Accepted without a receipt | $0.09 | $0.00 | $0.00 | $0.00 |
| $0.045 debit confirmed before the second download | $0.00 | $0.045 | $0.00 | $0.045 |

In both cases the first recorded observation omits “with” and the second matches. Each saved review names its own take and original audio revision and the same earlier arrangement revision. After another restart with the key store locked, the producer reopens each review and plays the exact WAV from SQLite. The [controlled direct Mureka service](decisions/0014-acceptance-test-driven-development.md#choosing-a-representative-adapter) supplies the pair. Installed WaveSpeed still offers one performance per request.

**Handoff to cycle 5.** The producer drives each step here. Keep the operation identity for recovery, the take and audio revision for review, and the performed arrangement for comparison. A finished delivery can have calculated expenditure. A second review or a new approval gives no authority to submit again. Reuse [workspace recovery](decisions/0024-workspace-generation-recovery.md) when deciding how automation should resume unfinished work.

### 5. Automated production and review

**Goal.** Find a performance the producer would happily keep, within the resources granted and without requiring the producer to hear every take. Screen for lyric errors, unremarkable performances and musical treatments that work poorly with the words. Surface the strongest candidates for audition. The producer chooses the keeper and can [spot-check any retained recording](creative-principles.md#screening-and-retention).

**Provisional sequence.** Demonstrate each step offline through the desktop. Revisit the order as we learn which judgments require [targeted listening](#targeted-listening). Cycle 6 brings progress and controls together.

| Slice | Demonstration | Effort | Reasoning |
| --- | --- | --- | --- |
| 5.1 | Available · [Review generated originals automatically](#51-automatic-blind-review) | Moderate | High |
| 5.2 | Available · [Express a song’s production objective and the work authorized to pursue it](#52-production-objectives) | Substantial | Extra High |
| 5.3 | [In progress · Screen recordings and explain machine judgments](#5355-screening-decisions-and-execution) | Substantial | Extra High |
| 5.4 | Decide when to continue, stop, defer a repair or ask the producer | Substantial | Extra High |
| 5.5 | Pursue a bounded objective across restarts with ordinary Python calls | Substantial | Extra High |
| 5.6 | [Compare orchestration designs](#56-orchestration-experiment) on the same examples | Moderate–substantial | Extra High |
| 5.7 | Investigate SoundCraft separation and render a local surgical repair | Substantial | Extra High |
| 5.8 | Regenerate a region where supported and authorized | Substantial | Extra High |
| 5.9 | Explore several treatments within delegated creative authority | Moderate–substantial | High |
| 5.10 | Reopen an interrupted production and audition the best available results | Moderate | High |

#### 5.1 Automatic blind review

**Available.** Check [Review generated recordings automatically](workflows/production.md#automatic-blind-review) for one request. The local listener works off the UI thread. Leave it unchecked to review manually. Neither path authorizes another purchase, targeted assessment, repair or eligibility decision.

| Offline desktop example | What it demonstrates |
| --- | --- |
| [WaveSpeed across two restarts](../tests/acceptance/main/test_wavespeed_generation.py) | Close before delivery. Reopen, recover the original purchase and review the WAV without visiting the song. Audition the omission of “lights”. Reopen again with one take, one purchase and one listen. |
| [Two performances and a stalled download](../tests/acceptance/main/test_settings.py) | The first review finishes while the second download is blocked. After the link expires, reopen and resume. Only the missing original needs a review. Neither listen waits for a receipt. |
| [Immediate speech delivery](../tests/acceptance/main/test_passages_home.py) | A later approval changes the lyric sequence. The original matches the earlier arrangement. A deliberate second opinion still works. |

**Recovery.** [Admission](decisions/0010-local-sqlite-persistence.md#automatic-review-identity) saves the instruction. Each registered original identifies one requested listen. Discovery subtracts committed automatic reviews. A manual opinion or identical WAV bytes cannot satisfy another request. Save the marker and evidence atomically after checking the original still exists. Interrupted local inference can repeat. A deleted take cannot acquire a late review.

**Architectural finding.** [Wake on each registration](decisions/0013-offline-desktop-take-review.md#automatic-blind-review). A generation response can arrive much later than the first committed recording. The desktop also scans on workspace open. It needs neither a polling timer for listening nor a durable workflow engine. The listener sees only verified audio and a neutral identifier.

**Handoff to 5.2.** Keep the explicit opt-in and manual controls. Start with an offline example of the producer expressing success and authorizing a bounded amount of work for one song. Consider creative approval separately from the lyric sequence and delegated direction. A saved blind review is evidence. It says nothing by itself about musical merit or whether to commission another take. Revisit the one-listen identity when a request can authorize several listeners or billable work.

#### 5.2–5.5 Production decisions

**A budget establishes a limit. It doesn't establish an intention to spend.** A production objective describes success for a song passage. A [production run](#3-production-runs-and-limits) can fund several songs pursuing different objectives. Remaining attempts give no permission to substitute free speech for a paid musical performance. Preserve [exact request authorization](domain/conditional-authority.md#generate-and-recover) until the producer explicitly delegates a bounded class of new purchases.

##### 5.2 Production objectives

**Producer direction · 2026-12-29.** One active objective per song passage. Several creative treatments can serve the same objective. A later objective leaves the earlier history and run usage intact. Keep the shared run budget and per-song attempt limits. [Revisit allocation and sequencing](production-opportunities.md#producing-songs-in-sequence) if a difficult song crowds out the rest.

| Slice | Offline desktop demonstration | Effort | Reasoning |
| --- | --- | --- | --- |
| 5.2.1 | Available · [Save and reopen](workflows/production.md#save-a-production-objective) an intention to commission five performances of one exact approved arrangement with one generator. Show the count and optional automatic blind review. Saving alone authorizes no purchase, reserves nothing and starts no work. | Moderate | High |
| 5.2.2 | Available · [Delegate bounded work](workflows/production.md#delegate-a-batch). Admit one request against both the objective and the run. Show how much authority remains and explain any refusal. Keep manual generation available independently. | Substantial | Extra High |
| 5.2.3 | Available · [Pause new work](workflows/production.md#pause-resume-or-stop-a-batch), resume within remaining authority or stop permanently. Distinguish a producer stop from success. Continue recovery and already-requested reviews in every case. | Moderate | High |
| 5.2.4 | Demonstrated offline · [Interrupt and reopen production for two songs sharing a run](workflows/production.md#two-songs-sharing-a-run). Account for unresolved purchases, an unavailable recording and intervention on one song while the other can proceed. | Moderate | High |

**5.2.1 evidence.** In the [WaveSpeed example](../tests/acceptance/main/test_wavespeed_generation.py) save five performances and automatic blind review with one proposed attempt. Change the workspace preference to speech. The objective retains WaveSpeed while manual speech still offers a fresh run. In the [locked key store example](../tests/acceptance/main/test_settings.py) a three-performance target survives a new approval with an invalid prompt for the two-performance renderer. Neither example needs credentials or a provider exchange.

**5.2.2 evidence.** Saving an objective still commissions nothing. The producer explicitly delegates the inspected batch and starts one request. Each **Next request** uses that same authority. Reopening never starts another purchase.

| Offline example | What it establishes |
| --- | --- |
| [WaveSpeed](../tests/acceptance/main/test_wavespeed_generation.py) | Authorize an estimate of $0.07 per request. The first checks at $0.035. Reopen and commission the second at $0.07. In a separate example a lost reply holds the last choice even in a second session with run attempts to spare. |
| [Controlled pair](../tests/acceptance/main/test_settings.py) | Commission two of three. The last choice cannot buy a pair. An independent manual request still fits the run and leaves the batch alone. |
| [Speech](../tests/acceptance/main/test_passages_home.py) | A free request spends an attempt. The saved objective’s automatic review instruction triggers one blind listen. |
| [Contending admissions](../tests/component/storage_adapter/test_delegated_admission.py) | Two callers see room. The first gets the last pair. Only a proven rejection releases it. A failed delegation write leaves no partial admission. |

**Count commissions.** [Batch authority](../src/bible_music/domain/production_objective.py) projects the run operations linked to this objective. With target `N`, accepted choices `A` and held choices `H`, require `0 ≤ A + H ≤ N`. A pair fits only if at least two choices remain. Acceptance transfers holds into commissions. Five commissions satisfy a batch of five even if only four WAVs arrive and three reviews finish. Show losses and pending work separately. Delivery, deletion, repair and settlement after acceptance restore no authority. [Examples](../tests/unit/domain/test_batch_authority.py)

**Price authority.** The delegated ceiling applies to the whole request. Check the same input, count and price basis. A lower checked amount fits. An estimate cannot bound the final debit. [Manual authorization](domain/conditional-authority.md#generate-and-recover) still requires an exact match. Both paths use the [same admission transaction and submission guard](decisions/0023-generation-authority-and-evidence.md#batch-delegation).

**5.2.3 evidence.** [Offline WaveSpeed](../tests/acceptance/main/test_wavespeed_generation.py) commissions one performance at $0.035, pauses across restart, resumes without buying and then commissions the second at the original $0.07 ceiling. In separate paused and stopped examples the original still arrives and receives its requested review once. The stopped batch can be replaced with identical terms. Its successor starts without authority and inherits no commissions. The run retains its spending and attempts.

**Intervention and progress.** [Stop is permanent](decisions/0023-generation-authority-and-evidence.md#batch-intervention) even when later evidence releases a hold or completes the target. While paused or stopped, the producer can inspect the original input independently of current generator availability. [Admission](../tests/component/storage_adapter/test_delegated_admission.py) checks the current delegation again under the write lock. A request admitted first can still be sent.

**5.2.4 evidence.** In [the two-batch desktop example](../tests/acceptance/main/test_wavespeed_generation.py), a paused song retains one commission with permanently unavailable audio and one unresolved $0.07 hold. The second song commits the remaining $0.07. Reopening recovers one take and saves one matching blind review. Both editors show $0.14 calculated and $0.07 reserved against the same $0.21 cap. [Song progress stays local while funds are shared](decisions/0002-replaceable-workflow-steps.md#intention-and-authority). The existing desktop, ledger and controlled provider supported this without production or schema changes.

**Creative approval.** Start with the exact approved arrangement. In 5.9 explore preserving the [lyric sequence](domain/ubiquitous-language.md#directing-and-recording) while varying delegated musical choices, then working within an approved brief. A different chorus boundary can change placements while singing every Scripture word as written. Preserve wording, order, coverage and explicit permissions for repeats and additional lyrics. Keep the sequence fixed unless the producer explicitly delegates those choices. [Creative direction](workflows/production.md#direct-the-artist), latitude and the requirement to approve each arrangement are separate decisions.

##### 5.3–5.5 Screening, decisions and execution

**5.3.1 evidence.** Reopen “The hills sing” in [the two-song example](workflows/production.md#two-songs-sharing-a-run). Before anyone has judged a take by ear, [Built-in screening, revision 1](listening-rubric.md#built-in-screening) explains why the saved full-mix report agrees with the performed arrangement. The entire example uses one local listen. Memorization, pronunciation and musical quality remain unassessed.

**What the evidence supports.** [An apparent omission, an ambiguous echo and a repair](workflows/production.md#inspect-a-blind-review) each call for different checks. Each [screened finding](../src/bible_music/domain/blind_screening.py) retains its original evidence and adds a question. Removing the questions recovers the original sequence, including [clear differences beside unresolved ones](../tests/unit/domain/test_blind_screening.py). A discrepancy can coexist with a welcome musical choice. Screening leaves eligibility, ranking and retention unchanged.

**Handoff to 5.3.2 · Extra High.** Start with [the context experiment](#targeted-listening) and the producer's recordings if available. A transcript can agree on “fulfillment” while a targeted listener hears a missing consonant. Preserve both accounts. A question for the producer in 5.3.1 does not define what context a reviewer needs. Keep the blind listener's inputs unchanged and the offline path free. Defer exclusion thresholds, automated ranking, the rubric editor and [passage adoption](production-opportunities.md#adopting-a-rubric-for-a-passage). Leave autonomous purchasing and restart preferences for 5.5.

| Slice | Offline desktop demonstration | Effort | Reasoning |
| --- | --- | --- | --- |
| 5.3.1 | Available · [Explain a saved blind review before the first human judgment.](decisions/0013-offline-desktop-take-review.md#screening-a-blind-review) | Moderate–substantial | Extra High |
| 5.3.2 | Request targeted evidence through a distinct port. Replay a pronunciation defect despite a matching transcript. Show the source, uncertainty and audition cue. | Substantial | Extra High |
| 5.3.3 | Combine judgments under the producer's rules. Explain eligibility, holistic musical merit and missing evidence. Preserve exceptional qualities of a take that needs repair. | Substantial | Extra High |
| 5.3.4 | Correct a machine judgment. Reopen after a late assessment and preserve producer precedence. Keep repairs and changed rubrics independent. | Moderate–substantial | Extra High |
| 5.3.5 | Compare eligible producer and machine judgments on the same scale. Show authorship and keep one revision per distinct take. | Moderate–substantial | Extra High |
| 5.3.6 | Reopen an explained shortlist after generation and screening. Spot-check a rejection and audition a finalist. | Moderate | High |

**Versioning boundary.** [Screening](decisions/0013-offline-desktop-take-review.md#screening-a-blind-review) is a current interpretation of an immutable report. No new stored judgment or schema was needed. The [manual rubric store](../src/bible_music/storage_adapter/rubric_reviews.py) still records fixed criteria by name and revision across a workspace and discovers rubrics through reviews for one song. Before saving a targeted assessment, bind it to the exact recording, evidence and rules used. A change in the standard needs a new rubric revision. A new model, another listen or a correction under the same standard does not. Reuse evidence only within its original scope. Never silently transfer judgments to a new rubric or repair, reinterpret a saved keeper or buy another listen on a rubric edit.

**5.3.4 · Producer authority.** Today's [manual rubric review](../src/bible_music/domain/rubric_review.py) requires a reason and listening confirmations. Let the producer reject or override without justifying the choice. Keep teaching feedback voluntary. Require attributable evidence and explanations for automated judgments. Preserve whole-mix and marked-join review for repaired finalists. Never count a decision as testimony that someone checked the audio.

Resolve precedence in the domain. For the same audio and rubric revisions, the latest producer judgment governs future comparisons even if machine evidence arrives later. Retain that evidence. Start with comparable scores under one rubric and [revisit calibration](production-opportunities.md#when-several-listeners-disagree) if rankings suffer.

**Evaluation.** Try cheap screening of clear failures and targeted investigation of ambiguous ones. Agree on evidence sufficient for early exclusion before enabling it. A missing model answer leaves that criterion unassessed. For a nonempty set of mandatory criteria, explore three-valued conjunction. One established violation can settle eligibility. All must be satisfied to pass. Otherwise the result is undetermined. Short-circuiting eligibility may still leave a reason to assess repair potential. [Dimensions and triggers](production-opportunities.md#how-much-should-a-reviewer-decide) · [Targeted listening experiment](#targeted-listening)

**Satisficing.** After fixed batches, seek a requested number of qualifying distinct takes. For example, seek three within twelve delegated performances even if the run allows twenty. Explore a producer-defined early stopping rule for an exceptional first result. Keep the number to audition independent of the stopping rule. Stop commissioning further work when satisfied and account for every outstanding purchase. A song awaiting judgment can coexist with another that is still progressing.

**5.5 restart policy.** Recover existing operations and resume requested local reviews on open. For new purchases use a global producer preference across workspaces. **Default to waiting for explicit resumption.** Opting in changes when existing authority can be exercised. It grants no additional authority. Automatic continuation applies only to previously started, active objectives. Recheck all authority before admission. Opening a workspace cannot activate a saved intention, undo a pause or revive a stopped objective.

**Decision policy.** Intersect the actions allowed by creative direction, delegated work, resource limits, workflow state and available tools. Explore [stacking strategies](production-opportunities.md#stacking-production-strategies) so a cheap rule can resolve clear cases before consulting a model. A model can recommend an action within that set. Recheck authority at execution. Test what makes the process stop even when a step costs nothing, a rejection releases its holds or the artist keeps revisiting the same choices. Waiting for new evidence should leave the workflow idle.

**Intelligence can improve the choice of action without increasing the authority to act.** Test monotonicity for a fixed production state. Narrowing one permission while holding the others constant can only preserve or shrink the set of permitted actions. A strategy may change its recommendation within that set.

**Termination example to test.** Suppose every proposed submission is rejected before acceptance. The ledger correctly releases the money and slots each time. Neither remaining balance nor remaining attempts decreases. Explore [how to bound autonomous decisions](production-opportunities.md#when-autonomous-production-should-pause) across restarts while preserving recovery of existing purchases.

#### 5.6 Orchestration experiment

The proposed runtime below complements the [producer workflow](workflows/production.md#produce-review-and-choose). The alternatives for driving steps are an experiment. Keep framework types outside the application.

```mermaid
flowchart TD
    D[Desktop] --> A[Application reads objective and committed evidence]
    A --> P{Choose permitted next action}
    P -->|Generate| G[Admit a new authorized request]
    P -->|Recover| R[Reconcile the original operation]
    G --> S[Save progress in the workspace]
    R --> S
    P -->|Review| L[Listen to an exact revision and assess evidence]
    P -->|Repair| E[Render a child revision]
    P -->|Explore| T[Propose a treatment within the brief]
    L --> S
    E --> S
    T --> S
    S --> A
    P -->|Wait| W[Await evidence or producer input]
    W -->|New information| A
    P -->|Stop| F[Explain why and present available results]
```

Compare ordinary Python with a LangGraph adapter under the same offline crash, pause, intervention and replay examples. Measure coordination code owned, changes needed for a new branch, recovery at each side effect, ease of explaining decisions, test time and fixtures, dependency cost and the work to remove the adapter. Include a stale checkpoint after a successful purchase or review. The [ledger](decisions/0002-replaceable-workflow-steps.md) and saved evidence remain authoritative. Keep ordinary calls if deriving the next step from those facts remains simpler.

#### 5.7–5.10 Repair, exploration and completion

**A repair can wait.** A musically exceptional take with a defect may be worth repairing immediately. A promising alternative can wait while the artist tries other performances. A stronger intact take may remove the need for the repair entirely. Preserve that option separately from eligibility to audition as a finalist and from authorization to spend on the edit.

Distinguish vocal isolation for evidence or editing, local rendering and region regeneration. Each can have its own price, authority and producer preference. Investigate local stem separation in SoundCraft before paying a provider. Check whether the separated tracks preserve the full mix at the joins. A render or regenerated region creates a child audio revision of the same take. Review the whole new mix, repaired phrase and both joins where applicable before ranking. Keep the parent available. New runs started by [GenerateTakes](../src/bible_music/app/generation/generation.py) currently allow zero region repairs per take. [Surgical repair workflow](production-opportunities.md#recording-quality-and-surgical-repair)

**5.9 · Exploration.** The producer sometimes tried 5–20 performances in a genre, tweaking prompts before pivoting, and sometimes explored several genres concurrently. Leave the number flexible. With six attempts authorized and four used, changing genre leaves two. After six, even a free new treatment grants zero additional performances.

**Lyric sequence.** Sometimes changing the sequence made a song work in a few attempts after the previous form repeatedly failed. In 5.9 test a producer who delegates a new chorus placement alongside one who fixes the sequence and delegates only musical treatment. Both require Scripture as written. A genre pivot alone gives no permission to change the sequence.

**Worked example for both approval choices.** Preserve the approved lyrics, section placements and voices. Delegate genre and prompt. After four electro-swing attempts the artist proposes dark folk. With individual review, wait for the producer. With exploration authorized, the artist can pivot within the brief, subject to separate authority for the purchase. In both cases record the exact arrangement performed and the authority for using it. Fixing a form such as “single terminal chorus” alone may leave open which words form that chorus. Test that distinction before automating changes to the lyric sequence.

**Offline example.** Interrupt a run after submission, reopen it and reconcile the outstanding operation. Replay recorded listener observations. When a limit stops production, explain why and return the strongest eligible finalists so far, even if the list is short or empty. Pool arrangements and genres for the same song passage under one rubric revision. Return the requested number, default three, with at most one revision per take. All three may share a genre.

### 6. Production workspace and monitoring

Expose progress in the desktop as each cycle lands. Finish by showing the current step and song passage, calculated expenditure, settled spend, outstanding reservations, remaining attempts, recording capacity, active QA model and any pending reconciliation or stop reason together. Keep credentials in Settings through secret references.

**End-to-end example.** Reopen a run that stopped at its budget, inspect the remaining finalists by song passage, play the recordings and choose a keeper. After a later repair changes the rankings, reopen the saved shortlist and export the original keeper’s exact WAV.

## Targeted listening

**Between 5.3.1 and 5.3.2.** Ask the producer for Resh and a known defective recording if available. Compare what the same reviewer can establish with different context, from a phrase to the full song with the arrangement, brief and rubric. Keep answers out of the inputs and reserve separate examples for evaluation. Before any paid experiment, identify the contract decision it could resolve, estimate the cost and obtain authorization. Keep the desktop demonstrations offline.

**5.3.2 design question.** Explore [directing attention](listening-rubric.md#directing-attention) through a separate targeted listener port. A cheap blind comparison can suggest where to listen without dictating a verdict. A targeted finding may need several audition cues. Try the examples before generalizing the blind finding or introducing an attention type. Split the slice if specifying the question and evidence scope proves independently useful before recording results.

Begin with one audio-capable model behind the targeted listener port. Compare alternatives on the same recordings before adding model selection. Include cost per assessed recording, false rejections and producer audition time. Also measure how often the shortlist contains **at least one** performance the producer would happily keep. A different good take can satisfy the objective even when a previous favorite was missed.

Start this parallel track with a producer-labeled keeper and reject, or a pair of near-misses. A useful first case is a missing consonant that the transcript spells correctly. Other cases include difficult names, an intentional echo mistaken for an omission, an indistinct overlapping part and an abrupt ending.

Keep blind listening limited to audio and a neutral identifier. Give the targeted listener the exact audio revision, arrangement, brief and active rubric revision. Attribute evidence to the full mix or isolated vocals and report precise, approximate, inferred or unknown timing. Leave uncalibrated criteria unscored. The producer supplies judgments, weights and eligibility cutoffs.

Use recorded observations to verify software behavior. Judge listening quality on held-out passages with answers withheld from both listeners. Compare missed defects, false alarms, keeper recall and producer audition time on the same recordings. [Producer’s rubric](listening-rubric.md) · [Evaluation procedure](workflows/listener-evaluation.md) · [Replay and live evaluation](decisions/0003-replay-and-live-evaluation.md)

## Architectural boundaries to revisit

The [current architecture](architecture.drawio) keeps policy in the domain and use cases in the application. Introduce each port when its first caller needs it. The following are design checkpoints for the planned cycles. [Modular monolith](decisions/0001-python-modular-monolith.md) · [Dedicated business contracts](decisions/0020-dedicated-business-contracts.md)

| Boundary | Responsibility and decision point |
| --- | --- |
| Artist proposals · 1–2 | [Use replaceable artist strategies](decisions/0021-replaceable-artist-strategies.md). `artist_adapter` supplies the offline song boundary artist. Arrangement has its own contract. Keep those roles separate even if a provider can handle both. |
| Billable work · 3 | The [run ledger](#3-production-runs-and-limits) owns caps and atomic reservations. `storage_adapter` persists them in SQLite. Provider adapters translate price and job evidence. Add a separate billing adapter if an independent pricing or reconciliation service becomes necessary. |
| Generation · 4 | `app/generation` coordinates approved performances, admission, recovery and registration through application-owned ports. `generation_adapter` supplies offline speech independently of the artist. WaveSpeed, direct Mureka and fal use the same application coordinator to submit quoted jobs. Keep submission syntax, job lookup, result retrieval and provider errors there. If provider-specific state needs persistence, isolate it behind a narrow internal contract and keep workspace schema ownership in `storage_adapter`. |
| [Settings and credentials](decisions/0022-provider-settings-and-credentials.md) · 4.6.2 | `app/settings` owns workspace preferences and access to one global credential per provider for the current OS user. Give the desktop management actions and the generator a narrow credential lookup. The domain preserves generator identity on the original request and spending authority in the run. |
| Durable orchestration · 5 | Start with ordinary Python calls. Evaluate a LangGraph adapter once a real paid or paused run has crash, restart and replay examples. The application chooses the next action. Checkpoints can resume progress, and the run ledger remains authoritative for spending. |
| Repair · 5 | Keep local rendering behind a SoundCraft adapter. Give region regeneration a dedicated operation even if it shares the Mureka client. Both return work for an existing take. |
| Targeted listening · parallel | Define a dedicated targeted listener port so blind requests stay blind. Start in `listener_adapter` if dependencies fit. Split the implementation if it needs independent SDKs or runtime isolation. |

When a boundary lands, wire the implementation in `main`, check inward imports and adapter independence, and update the architecture diagram. Use the same consumer examples for replay and live implementations. [Paid work and recovery](decisions/0002-replaceable-workflow-steps.md) · [Port contracts](decisions/0011-port-contracts.md)
