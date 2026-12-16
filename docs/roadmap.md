# Bible Music feature roadmap

The [offline workbench futures round](futures.md) is complete. The [creative principles](creative-principles.md) guide the six cycles below. See [longer-term production opportunities](production-opportunities.md) for ideas still open for exploration.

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

**Next · offline.** Extend **New passage** so the producer can choose every cut, pin some and ask the artist to propose the rest, or delegate the entire division. Inspect the words of each proposed song passage, revise the cuts and save the exact plan. After restart, open one of those song passages and [direct its arrangement](#1-creative-direction-and-arrangement).

The [creative goal](creative-principles.md#let-the-thought-shape-the-song) is to keep a thought together so someone can learn it in context. Let the amount of Scripture inform the arrangement. Two to three minutes is a preference. A cohesive passage can justify a shorter or longer song.

#### Starting point

| Capability | Status at the start of cycle 2 |
| --- | --- |
| Map the paste, select the last word and offer actionable endpoint edits | Available in [passage preview](../src/bible_music/app/passage_planning/preview_passage.py). |
| Compute legal cuts and check pins, proposed cuts and the final endpoint | Available in the [passage plan](../src/bible_music/domain/passage_plan.py). One policy covers all three. |
| Preview and save a specified combination of pins and additional cuts | Both [preview](../src/bible_music/app/passage_planning/queries.py) and [save](../src/bible_music/app/passage_planning/commands.py) already accept separate `pins` and `cuts`. |
| Reopen approved ranges with their pins | The [SQLite store](../src/bible_music/storage_adapter/passages.py) records each song’s ending and whether it was pinned. Expect to reuse the current schema. |
| Request additional boundaries from an artist | Build a dedicated use case, application port and offline strategy in `artist_adapter`. [ADR 0021](decisions/0021-replaceable-artist-strategies.md) |
| Inspect and revise the artist’s choices | Extend the [desktop planner](../src/bible_music/desktop_adapter/passage_planner.py). It currently treats every checked cut as pinned and labels every internal conflict as a pin. |
| Approve a delegated plan and arrange a song after restart | Prove the complete path in the [desktop examples](../tests/acceptance/main/test_passages_home.py). |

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

The [existing application example](../tests/unit/app/passage_planning/test_preview_passage.py) supplies cut 12 directly. Exercise the new artist call with that recorded answer. Use a longer, independently specified passage for the desktop example so the real heuristic has a reason to add a cut. A 21-word passage can reasonably stay together wherever the producer leaves it open.

#### Implementation slices

Start with a [failing desktop acceptance example](decisions/0014-acceptance-test-driven-development.md). Drive each behavior through the smallest public contract that can prove it.

1. **Request an offline proposal.** Give `app.passage_planning` a dedicated use case such as `ProposeSongBoundaries`. Reuse source resolution, preview mapping and endpoint advice. Give the artist the whole selected text, pins and eligible positions. It returns additional word positions. The passage plan constructs the song passages. Wire the heuristic in [main](../src/bible_music/main/desktop.py).
2. **Preserve producer authority.** Exercise manual, partially pinned and fully delegated plans. Apply the same ending policy and optional verse-end requirement everywhere. Check the terminal word even with zero internal cuts. Each valid preview covers the source exactly once, contiguously and in order.
3. **Expose conflicts before approval.** Distinguish an invalid pin, a proposed cut and the source endpoint. Show the offending position, verse and neighboring words where available, plus legal alternatives or guidance when none fit. Keep a conflicting pin visible for the producer to revise.
4. **Revise the preview.** Show the actual words of each song, including cuts within a verse. Remove an artist cut, turn one into a pin, add a pin or request another proposal. Preserve pins across proposals for the same text. Disable saving when inputs change or a replacement fails until the producer sees a valid preview. Never carry offsets into a different paste. Follow the [desktop presenter decision](decisions/0018-reactive-desktop-presenters.md) for presentation state.
5. **Save and reopen.** Revalidate the inspected choices without asking the artist again. Prove pin preservation in a [storage round trip](../tests/component/storage_adapter/test_passages.py). Reopen the exact song texts in the desktop, then approve an arrangement against the saved plan revision.

#### Cases that should drive the design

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

**First strategy.** Prefer natural sentence endings, use approximate length to avoid tiny fragments and balance lengths only when other considerations are equal. Document the heuristic with examples. Punctuation is an imperfect clue to meaning. Keep its preferences out of the validator. [Alternative strategies, album direction and runtime artist skills](production-opportunities.md) remain future work. Cycle 2 requires no live calls, paid work, generation or editing of previously approved plans.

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
| Artist proposals · 1–2 | [Use replaceable artist strategies](decisions/0021-replaceable-artist-strategies.md). Introduce `artist_adapter` for the first offline boundary artist in cycle 2. Keep the existing arrangement contract separate. |
| Billable work · 3 | The production run owns the ledger, caps and atomic reservations. `storage_adapter` persists them in SQLite. Provider adapters translate price and job evidence. Add a separate billing adapter if an independent pricing or reconciliation service becomes necessary. |
| Live generation · 4 | Isolate Mureka submission, job lookup, result retrieval and provider errors in a generation adapter. Establish what the provider can prove about acceptance and idempotency before enabling retries. |
| Credentials · first live integration | Resolve secret references through a credential adapter backed by the OS store or environment. Keep secret values out of saved briefs, run history and checkpoints. |
| Durable orchestration · 5 | Start with ordinary Python calls. Evaluate a LangGraph adapter once a real paid or paused run has crash, restart and replay examples. The application chooses the next action. Checkpoints can resume progress, and the run ledger remains authoritative for spending. |
| Repair · 5 | Keep local rendering behind a SoundCraft adapter. Give region regeneration a dedicated operation even if it shares the Mureka client. Both return work for an existing take. |
| Targeted listening · parallel | Define a dedicated targeted listener port so blind requests stay blind. Start in `listener_adapter` if dependencies fit. Split the implementation if it needs independent SDKs or runtime isolation. |

When a boundary lands, wire the implementation in `main`, check inward imports and adapter independence, and update the architecture diagram. Use the same consumer examples for replay and live implementations. [Paid work and recovery](decisions/0002-replaceable-workflow-steps.md) · [Port contracts](decisions/0011-port-contracts.md)
