# Bible Music feature roadmap

Before the next feature, work through the [futures roadmap](futures.md) for the offline workbench.

**Next feature — [Artist-proposed song boundaries](#2-artist-proposed-song-boundaries).** Let the artist propose the cuts the producer leaves open. The producer can already [direct an arrangement](workflows/production.md#direct-the-artist) for each saved song passage.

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
| Delegate some or all song boundaries | [Next · 2](#2-artist-proposed-song-boundaries) |
| Enforce production budgets, attempts and recording limits | [Planned · 3](#3-production-runs-and-limits) |
| Generate and register new takes | [Planned · 4](#4-generate-and-register-takes) |
| Coordinate generation, review, repair and ranking across restarts | [Planned · 5](#5-automated-production-and-review) |
| Monitor a production run in the desktop workspace | [Planned · 6](#6-production-workspace-and-monitoring) |
| Evaluate pronunciation and other rubric criteria with a targeted listener | [Needs labeled examples](#targeted-listening) |

## Available today

The desktop workbench opens a registered take by ID from SQLite. A deliberate review uses local Whisper large-v2 on CPU. The blind listener receives the verified WAV and a neutral ID, and the app compares the observed words with the arranged placements. It reports uniquely located omissions, substitutions, and unplanned lyrics. An inconclusive review can still show clear findings and the arranged and heard lyrics for each unresolved difference that can be located. [Try the offline review screen](../README.md#try-the-offline-take-review-screen)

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

The six cycles below describe a suggested build order. At runtime, plan the song passages before arranging them. We can build arrangement first because the producer can already save a plan by hand. [Targeted listening](#targeted-listening) can proceed in parallel once the producer has labeled examples.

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

Let the producer fix all cuts, pin some and delegate the rest, or delegate the entire partition. Compute legal positions before asking the artist. The passage plan applies the same ending policy and optional verse-end requirement to every proposal, including the final source endpoint. Cover the selected source once, contiguously and in order.

**Offline example.** In the [worked passage](decisions/0004-song-passages-and-creative-authority.md#worked-examples-of-song-boundaries), pin the cut after “river;” and delegate the remaining cuts. With semicolons allowed, preserve the pin. Switching to sentence endings only must expose the conflict and legal alternatives. If the source ends after “rang.” and verse endings are required, flag that endpoint even with no internal cuts. The producer can inspect and revise the plan before approval.

### 3. Production runs and limits

Before **every billable operation**, including artist proposals, listening and region repairs, persist its identity and reserve its maximum cost against the run. If a cap applies and the maximum is unknown, block submission. For full performances, reserve the requested attempt slots against the song passage in the same transaction. Concurrent requests must respect both limits.

**Offline example.** Give a run a $10 budget and six attempts per song passage. A request for two full performances reserves two attempts. With five attempts already committed, decline the whole request and leave the budget unchanged. Exercise the other outcomes independently.

| Provider evidence | Effect on the run |
| --- | --- |
| Accepted, then failed | Count the accepted choices as attempts. Settle the confirmed charge and release the excess. |
| Confirmed rejection with no work or charge | Release the reserved funds and slots. |
| Timeout with uncertain acceptance | Keep the reservations across restart. Poll a known job or reconcile the original operation before risking another charge. |

Check [recording usage](workflows/production.md#storage-aware-production) before starting a new take. One byte remaining is enough to start. Save admitted recordings if disk space allows, show any overage and block further starts while at or above the limit. Repairs can still add revisions to existing takes, subject to repair and spending limits.

### 4. Generate and register takes

Submit the approved arrangement and prompt through a generation port. Give each full performance a distinct take linked to the exact song passage, arrangement revision, operation and original audio revision. Store the recordings in the workspace and protect the affected passage plan from deletion during generation.

**First complete path from Scripture to audio.** Replay a two-choice response offline. Reopen the workspace, find two distinct takes and review each original recording against its arrangement. Recover the same provider result after an interruption without duplicating takes or charges. Exercise the same contract with the live Mureka adapter, including verbatim prompt delivery.

### 5. Automated production and review

Coordinate the preceding steps with the existing review and selection use cases. Review each exact audio revision using the active rubric and the producer’s eligibility rules. Decide whether to keep a candidate in contention, repair it, request another performance, revisit a delegated choice or stop. Preserve fixed directions and caps across retries.

A local SoundCraft edit or a regenerated region creates a child audio revision of the same take. Review the whole new mix and audition the repaired phrase and both joins where applicable before ranking. Keep the parent available.

**Offline example.** Interrupt a run after submission, reopen it and reconcile the outstanding operation. Replay recorded listener observations. When a limit stops production, explain why and return the strongest eligible finalists so far, even if the list is short or empty. Pool arrangements and genres for the same song passage under one rubric revision. Return the requested number, default three, with at most one revision per take. All three may share a genre.

### 6. Production workspace and monitoring

Expose progress in the desktop as each cycle lands. Finish by showing the current step and song passage, settled spend, outstanding reservations, remaining attempts, recording capacity, active QA model and any pending reconciliation or stop reason together. Keep credentials in Settings through secret references.

**End-to-end example.** Reopen a run that stopped at its budget, inspect the remaining finalists by song passage, play the recordings and choose a keeper. After a later repair changes the rankings, reopen the saved shortlist and export the original keeper’s exact WAV.

## Targeted listening

Start this parallel track with a producer-labeled keeper and reject, or a pair of near-misses. A useful first case is a missing consonant that the transcript spells correctly. Other cases include difficult names, an intentional echo mistaken for an omission, an indistinct overlapping part and an abrupt ending.

Keep blind listening limited to audio and a neutral identifier. Give the targeted listener the exact audio revision, arrangement, brief and active rubric revision. Attribute evidence to the full mix or isolated vocals and report precise, approximate, inferred or unknown timing. Leave uncalibrated criteria unscored. The producer supplies judgments, weights and eligibility cutoffs.

Use recorded observations to verify software behavior. Judge listening quality on held-out passages with answers withheld from both listeners. Compare missed defects, false alarms, keeper recall and producer audition time on the same recordings. [Producer’s rubric](listening-rubric.md) · [Evaluation procedure](workflows/listener-evaluation.md) · [Replay and live evaluation](decisions/0003-replay-and-live-evaluation.md)

## Architectural boundaries to revisit

The [current architecture](architecture.drawio) keeps policy in the domain and use cases in the application. Introduce each port when its first caller needs it. The following are design checkpoints for the planned cycles. [Modular monolith](decisions/0001-python-modular-monolith.md) · [Dedicated business contracts](decisions/0020-dedicated-business-contracts.md)

| Boundary | Responsibility and decision point |
| --- | --- |
| Artist proposals · 1–2 | Give arrangement and passage planning distinct proposal contracts. Replay proposals offline. A future artist adapter can supply both while the arrangement and passage plan enforce their own rules. |
| Billable work · 3 | The production run owns the ledger, caps and atomic reservations. `storage_adapter` persists them in SQLite. Provider adapters translate price and job evidence. Add a separate billing adapter if an independent pricing or reconciliation service becomes necessary. |
| Live generation · 4 | Isolate Mureka submission, job lookup, result retrieval and provider errors in a generation adapter. Establish what the provider can prove about acceptance and idempotency before enabling retries. |
| Credentials · first live integration | Resolve secret references through a credential adapter backed by the OS store or environment. Keep secret values out of saved briefs, run history and checkpoints. |
| Durable orchestration · 5 | Start with ordinary Python calls. Evaluate a LangGraph adapter once a real paid or paused run has crash, restart and replay examples. The application chooses the next action. Checkpoints can resume progress, and the run ledger remains authoritative for spending. |
| Repair · 5 | Keep local rendering behind a SoundCraft adapter. Give region regeneration a dedicated operation even if it shares the Mureka client. Both return work for an existing take. |
| Targeted listening · parallel | Define a dedicated targeted listener port so blind requests stay blind. Start in `listener_adapter` if dependencies fit. Split the implementation if it needs independent SDKs or runtime isolation. |

When a boundary lands, wire the implementation in `main`, check inward imports and adapter independence, and update the architecture diagram. Use the same consumer examples for replay and live implementations. [Paid work and recovery](decisions/0002-replaceable-workflow-steps.md) · [Port contracts](decisions/0011-port-contracts.md)
