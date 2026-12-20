# Conditional authority

**What can the producer do now, what would prevent it, and what would let them continue?** This reference covers the offline workbench through [cycle 4.6.2](../roadmap.md#462-settings-and-credentials), including the production run contracts available through the application. Use the [glossary](ubiquitous-language.md) for identities and the [production workflow](../workflows/production.md) for the steps on screen.

[Plan](#plan-a-passage) · [Arrange](#direct-and-approve-an-arrangement) · [Settings](#settings-and-generation-history) · [Reserve](#reserve-work) · [Generate and recover](#generate-and-recover) · [Listen and repair](#open-listen-and-repair) · [Choose](#judge-compare-and-choose) · [Export](#export-a-wav) · [Delete](#delete-and-clean-up) · [Storage](#workspace-and-recordings) · [Desktop](#desktop-availability-and-scope)

| When this happens | What changes | What remains possible |
| --- | --- | --- |
| The producer edits a brief or approves another arrangement | [New generation](#generate-and-recover) requires the latest saved approval. | Resume a previous request and review its takes against the arrangement they performed. |
| A workspace changes generators | [New generation](#settings-and-generation-history) uses the saved preference. | Resume with the original generator, inspect its request and play saved audio. |
| A run has no money or attempts left | [Reservations](#reserve-work) must still fit every applicable limit. | Resume admitted work, audition, register a local repair, compare and export. Free generation still needs attempts. |
| A reply, charge or recording is missing | [Outstanding generation](#generate-and-recover) protects the whole plan revision from deletion. | Save another approval, use available recordings and request distinct work within the remaining limits. |
| Stored recordings reach the workspace limit | [New full performances](#workspace-and-recordings) must wait. | Save admitted results and repairs if the disk permits. Audition, export and deletion remain available. |
| A blind listener is unavailable or inconclusive | [Blind review](#open-listen-and-repair) may be unavailable or give limited evidence. | Open saved evidence, listen personally and make a rubric judgment. |
| A repair or a new judgment changes the rankings | The next [comparison](#judge-compare-and-choose) uses current judgments. | The saved keeper and its shortlist persist until another choice or a relevant deletion. |
| Production changes during a confirmation | [Deletion and cleanup](#delete-and-clean-up) have different checks for stale decisions. | Cancel and inspect the current impact before deciding again. |

## How to read the decisions

Each row assumes that its inputs exist and the workspace can perform the required reads or writes. Conditions accumulate. A free request for two performances still needs two attempts, a current approval and room to start generation.

- **Domain** rules govern the decision for every caller. The application selects the exact inputs and controls which operations a caller can perform.
- **Storage** checks shared state again where a competing change matters. The write transaction decides whether admission or deletion succeeds. A previously enabled button grants no lasting authority.
- **Desktop** rules concern a particular selection, preview, confirmation or task in progress. **Environment** conditions concern available audio, tools, disk and playback. The tables identify these separately where they affect the same action.

## Plan a passage

| Action | Required | If blocked | Enforced by |
| --- | --- | --- | --- |
| Preview the source passage | Supply a translation label, an existing reference and numbered text that maps to the expected verses through the full final verse. | Correct the reference, missing marker or missing text. The producer checks the supplied edition and wording. | [Source resolution](../../src/bible_music/app/passage_planning/_scripture.py) and [Scripture mapping](../../src/bible_music/domain/scripture_parsing.py) |
| Choose a source endpoint | Select a whole word in the mapped text. A partial reference such as `Titus 1:1–3a` requires an explicit word inside the final verse, before its end. | Choose a legal endpoint after every internal cut. If none fits, revise the reference, policy or cuts. A partial verse cannot satisfy a mandatory verse ending. | [Endpoint advice](../decisions/0019-actionable-source-endpoints.md) and passage plan |
| Pin, accept or remove a cut | Choose one policy for every cut and the final endpoint. Allow sentence ends only, allow semicolons too, or allow any whole word. An optional verse-end requirement further restricts that choice. | Use a legal alternative or change the policy. Each pin fixes one internal boundary and leaves cuts on either side open. Remove a pin to reopen that choice. | [Passage plan](../../src/bible_music/domain/passage_plan.py) |
| Ask the artist to propose cuts | Resolve the endpoint and pin conflicts first. The artist receives the selected words, pins and remaining legal positions. | With no open position the workbench returns the pinned plan directly. Asking again replaces unpinned suggestions. Inspect or pin those worth keeping. | [ProposeSongBoundaries](../../src/bible_music/app/passage_planning/preview_passage.py) |
| Save the passage | The songs must cover the source once, contiguously and in order, include every pin and have legal endings. One song is sufficient. | Resolve every conflict and preview again. Saving revalidates the supplied division without asking the artist again. | [SavePassage](../../src/bible_music/app/passage_planning/save_passage.py) and passage plan |
| Reopen a plan | Select a saved plan revision, then a song passage to read its saved words, arrange it or browse its takes. | Refresh the list if the selected revision disappeared. A song can be opened before its first take exists. | [Passages](../../src/bible_music/desktop_adapter/passages.py) and [saved plan catalog](../../src/bible_music/app/passage_planning/list_passages.py) |

**Desktop.** The [planner](../../src/bible_music/desktop_adapter/passage_presenter.py) waits for a required endpoint selection before enabling cuts. Changing the reference or paste clears word positions. Edits or a failed preview disable saving until a valid preview of the current choices succeeds.

## Direct and approve an arrangement

| Action | Required | If blocked | Enforced by |
| --- | --- | --- | --- |
| Direct the artist | Select a saved song passage. For each of structure, genre and prompt, supply a fixed value, give guidance or delegate with no text. | Reopen the saved song or correct its brief. Latitude varies only open choices. | [Producer brief](../../src/bible_music/domain/creative_direction.py) and [PreviewArrangement](../../src/bible_music/app/arranging/arranging.py) |
| Fix choices in the prompt | Explicit `Genre:` and `Structure:` lines in a fixed prompt also bind the artist. Values must be present, consistent with other fixed choices and use a supported form. | Reconcile conflicting directions before preview. The producer judges other prose. The treatment must supply a genre and prompt and preserve fixed values verbatim. | Producer brief and treatment |
| Place Scripture | Name each voice and section. First uses must cover every word of this song exactly once. Repeats reuse an earlier first-use span. Echoes name an earlier placement containing the echoed words. | Correct the missing, extra or reused span. An overlap pairs adjacent placements in different voices. Mark the overlap separately from an echo. | [Lyric sequence](../../src/bible_music/domain/arrangement.py) |
| Use a chorus or add words | A terminal chorus occurs once at the end. A repeated Scripture chorus repeats the same span. Verse-only and custom-refrain forms exclude Scripture choruses. | Choose a compatible form. A chorus echo continues a chorus. Only an explicitly authorized custom refrain may add words, exactly once at the end of each participating song. | Arrangement and producer brief |
| Approve a proposal | The song and proposal ID must match the latest successful preview. The saved song must still exist with the same words. | Preview again after a failed preview or save. A matching approval consumes the preview before writing. Reopen the song to recover its last saved approval. | [ArrangementPreview](../../src/bible_music/app/arranging/arranging.py) and [arrangement writer](../../src/bible_music/storage_adapter/arrangements.py) |

**Desktop.** Editing directions or switching songs clears the displayed proposal. The [editor](../../src/bible_music/desktop_adapter/arrangement_presenter.py) shows generation controls after loading an offer for a saved approval. Approve the new proposal or reopen the saved song to restore those controls. A pending generation request leaves the producer free to approve a different arrangement.

## Settings and generation history

Open [Settings](../../src/bible_music/desktop_adapter/settings.py) from Passages. Changing preferences and managing keys make no provider calls and grant no spending authority.

| Action | Required | If blocked or changed | Enforced by |
| --- | --- | --- | --- |
| Choose a preferred generator | Select a listed generator and save the preference. No key is needed. | Close discards an unsaved choice. Saving changes future work in this workspace alone. | [Generator preferences](../../src/bible_music/app/settings/preferences.py) and [SQLite](../../src/bible_music/storage_adapter/preferences.py) |
| Check credential status | Read the current OS user’s local store. | A missing key and a locked or unavailable store have distinct messages. A configured key establishes no account identity. | [InspectKey](../../src/bible_music/app/settings/credentials.py) |
| Save, replace or remove a key | Confirm the password prompt or the removal question. A key must be nonblank and printable. Removal requires a configured key. | Cancellation changes nothing. Key changes apply immediately across all workspaces, including closed ones. If a write fails, restore store access and reopen Settings to check what remains. | [Settings dialog](../../src/bible_music/desktop_adapter/settings.py) and [SystemCredentials](../../src/bible_music/credential_adapter/credentials.py) |
| Inspect a Mureka request | Select Mureka · O2 and open the latest approved revision. No key, funds or available slots required. | Explain stale approval, unsupported parts or excess length. Keep history and Resume. Editing withdraws the preview. Inspection grants no spending authority. | [Offer](../../src/bible_music/app/generation/generation.py) and [renderer](../../src/bible_music/generation_adapter/mureka.py) |
| Generate after switching | Resolve the current workspace choice again. Apply the usual approval and [reservation rules](#reserve-work). | The installed desktop blocks Mureka submission before reservation, even with a key. Select speech explicitly to generate offline. | [GeneratorSelection and GenerateTakes](../../src/bible_music/app/generation/generation.py) |
| Resume after switching | Match the original provider, engine and model before checking an operation or retrieving audio. | A missing or mismatched generator preserves the hold. Local speech cannot resolve a lost reply. | [ResumeGeneration](../../src/bible_music/app/generation/generation.py) and [GenerationRequest](../../src/bible_music/domain/generation_request.py) |
| Inspect or audition an existing take | Use the saved request and local recording. | The current preference, missing credentials and provider availability cannot change the take’s origin or prevent local playback. | [Take projection](../../src/bible_music/app/take_review/mapping/take_view.py) and [recording store](../../src/bible_music/storage_adapter/takes.py) |

**Authenticated generation in [scripted examples](../roadmap.md#465-submission-and-recovery).** A fresh admission is required before checking the account. If access fails before the POST, no generation began and both holds can be released. Bind the [original account](../decisions/0022-provider-settings-and-credentials.md#provider-account-identity) once before sending. After sending, an error or lost reply leaves the hold intact. Resume with a known job requires proof of the original account, even with a configured replacement key. Without a job ID there is no safe lookup. Neither case permits another submission. Local audition needs no credential.

## Reserve work

The [production run](../../src/bible_music/domain/production_run.py) grants funds and applicable slots together. The [application commands](../../src/bible_music/app/production_runs/runs.py) support all four kinds of work below. A reservation records authority to spend within the limits. Actual generation additionally requires [approval and a prepared request](#generate-and-recover). The installed desktop uses free speech and local review.

| Action | Required | If blocked | Enforced by |
| --- | --- | --- | --- |
| Start a run | Start with an empty ledger. Specify nonnegative whole numbers for the budget in US mills ($0.001 each), attempts per song passage and region repairs per take. | Supply all limits. Zero is a valid limit. Reopen an existing run by its identity to retain its limits and usage. | Run limits and production run |
| Reserve any operation | Use a fresh operation ID within the run and a known maximum for the entire request, at most the budget less settled spend and outstanding holds. | Obtain a bound or wait for holds to resolve. Reconcile an existing ID even after a crash. A rejected ID cannot grant a second submission. | Production run and [reservation writer](../../src/bible_music/storage_adapter/production_runs.py) |
| Reserve artist work | An artist can propose boundaries before a plan exists. Only the common funding and identity conditions apply. | Resolve the price or budget issue. Artist work consumes no generation or repair slots. | Production run |
| Reserve listening | Identify the exact take and audio revision and meet the common funding conditions. | Supply the revision reference or resolve the funding issue. Listening consumes no generation or repair slots. | Production run |
| Reserve full performances | Name an exact song passage on the same plan revision as other generation in this run. Reserve one attempt per choice, at least one, with [recording capacity](#workspace-and-recordings). | If the full count cannot fit after used and held attempts, wait for a release or work with the available takes. No partial grant. | Production run |
| Reserve a region repair | Identify the parent audio revision. One repair slot must remain for its take across all its revisions in this run. | Reconcile unresolved repairs. Changing the parent revision preserves the same allowance. A [local repair import](#open-listen-and-repair) has a separate contract. | Production run |

### What releases a reservation

The [paid operation](../../src/bible_music/domain/production_run.py) applies evidence to the original run and operation. A job ID, once known, must stay consistent. Conflicting evidence leaves the previous decision in force.

| Evidence | Funds | Attempts or repair slots | Permitted next step |
| --- | --- | --- | --- |
| Reserved, interrupted or uncertain | Hold the maximum. | Hold every requested slot. | Reconcile the original request. Silence cannot release a hold. |
| Confirmed rejection before any work or charge | Release the hold. | Release the slots. | A fresh operation may seek admission. |
| Accepted, charge unknown | Hold the maximum. | Consume every slot even if no usable audio arrives. | Check the job and retrieve known results. A timeout or rejection cannot undo acceptance. |
| Settled, including immediate or zero-cost settlement | Spend the confirmed amount and release the excess. | Keep every slot consumed. | Resolve missing results. A charge above the maximum requires investigation and cannot be recorded. |

A final accounting outcome can be repeated unchanged. Deleting a take, saving another approval and restarting the workbench never restore spent attempts. [Worked accounting example](../workflows/production.md#reserve-work-and-reconcile-charges)

## Generate and recover

| Action | Required | If blocked | Enforced by |
| --- | --- | --- | --- |
| Prepare a new performance | The selected approval must still be latest for the exact song. The generator must supply lyrics, settings and its identity for that revision. Any prompt sent must match the approved prompt verbatim. | Reopen the latest approval or resolve an unsupported request. Preparation failure leaves the run untouched. Speech sends lyrics alone. | [GenerateTakes](../../src/bible_music/app/generation/generation.py) and [generation request](../../src/bible_music/domain/generation_request.py) |
| Start or continue offline generation | The first admission fixes the run cap and one allowance per song for this plan revision. The desktop accepts whole US cents, initially zero, and 1–99 attempts, initially three. Later requests must match the saved limits. | Reopen stale settings. The run has zero region repairs. Each free spoken performance uses one attempt. | [Arrangement editor](../../src/bible_music/desktop_adapter/arranging.py) and [offline run writer](../../src/bible_music/storage_adapter/production_runs.py) |
| Authorize a quoted request | Inspect **Request preview** and authorize its exact terms. The whole maximum must fit the remaining budget and every performance must fit the remaining attempts. | A missing bound, changed generator, different prepared input, changed count or changed price requires a fresh offer. Preserve inspection and recovery when funds or slots are insufficient. Only the [controlled example](../../tests/acceptance/main/test_settings.py) installs quoted submission. | [Generation offer and execution](../../src/bible_music/app/generation/generation.py) and [run](../../src/bible_music/domain/production_run.py) |
| Submit | Recheck the saved preference, latest approval and all reservation conditions in the write transaction. Commit the prepared request and reservation before calling the generator. | A deleted plan, changed approval or failed admission prevents submission. For an interrupted admitted operation use **Resume generation**. | [Admission transaction](../decisions/0010-local-sqlite-persistence.md#offline-generation) and GenerateTakes |
| Resume generation | Select the original run and operation. The desktop offers resume while accounting, the final result set or any retrieval remains outstanding. | Reopen with the original generator. Check the known job or reconcile the submission when possible. Recovery still works after a new approval, with zero attempts left or above the recording limit. Completed requests return saved progress. | [ResumeGeneration](../../src/bible_music/app/generation/generation.py) and [recovery ports](../decisions/0002-replaceable-workflow-steps.md#generation-recovery) |
| Record final results | Work must be accepted. Save stable result identities before download, at most one per requested choice. Repeated or reordered IDs represent the same set. | An absent set needs further evidence. An empty set confirms no usable results. Investigate a changed final set. Settlement and results can arrive in either order. | [Generation progress](../../src/bible_music/domain/generation_progress.py) |
| Register a take | A pending result must match the run, operation and original approval. Save the take, verified original WAV and result link together. | Retry a temporary failure. A repeated delivery preserves the existing take and repairs. Different results with identical audio earn distinct takes. | [Take writer](../../src/bible_music/storage_adapter/takes.py) |
| Finish recovery | A rejection ends work. Otherwise settle the charge, establish the final set and save or permanently account for every result. | Retrieve pending results even if billing lookup fails. Record a reason for permanent loss. Deleted takes stay retired. Saved takes can be heard before settlement. | Generation progress and offline run writer |

**Local speech.** The [speech adapter](../../src/bible_music/generation_adapter/speech.py) needs temporary storage and a local macOS voice. A failure to create the temporary directory or launch speech releases the reservation. Once synthesis starts, the attempt counts even if the process fails or the WAV is unusable.

**Recovery cannot submit another performance.** Speech has no job history to resolve a lost reply. Such a hold can keep a plan protected indefinitely. For a known result whose temporary WAV is gone, speech can report permanent loss.

## Open, listen and repair

| Action | Required | If blocked | Enforced by |
| --- | --- | --- | --- |
| Browse and open a take | Select the exact song passage, including its plan revision and word range. **Existing takes** lists registrations outside the saved songs. A take ID opens its original recording and arrangement. | Check the ID or browse the appropriate song. Select any registered revision of the open take to inspect that recording and its history. | [Browse takes](../../src/bible_music/app/take_review/browse_takes.py) and [revision lookup](../../src/bible_music/app/take_review/get_audio_revision.py) |
| Open a saved blind review | Supply a saved review ID or select a history entry for the revision. No listener is required. | If its audio or arrangement differs from the open take, the desktop clears that take selection. Reopen the matching take to act on it. Evidence remains readable if audio loading fails. | [Saved review lookup](../../src/bible_music/app/take_review/get_saved_take_review.py) and [review presenter](../../src/bible_music/desktop_adapter/take_review_presenter.py) |
| Play a recording | Load verified audio for the exact revision. Playback works without a review or keeper. | Restore access to the recording and playback device. A different revision cannot substitute for the requested audio. | [Audition audio](../../src/bible_music/app/take_review/get_audition_audio.py) and desktop player |
| Request a blind review | A listener must be available. The revision must belong to the take and match its performed arrangement. Supply only verified audio and a neutral ID to the listener. | Reopen the correct revision or restore the listener. A new full-mix observation belongs only to that recording. The producer can still review personally. | [ListenToTake](../../src/bible_music/app/take_review/listen_to_take.py) and [take review](../../src/bible_music/domain/take_review.py) |
| Play an audition window | Select a finding with usable timing. An omission can use timed neighboring words. The player needs loaded, seekable audio of known duration containing the window. | Play the whole recording when timing is unknown or the window is outside the WAV. A finding alone cannot determine eligibility. | [Comparison rules](../decisions/0013-offline-desktop-take-review.md#lyric-comparison) and [player](../../src/bible_music/desktop_adapter/playback.py) |
| Import a repaired WAV | Select an existing parent revision of this take. Supply a readable complete mix of positive duration. Optional join cues in milliseconds must fall from zero up to, but excluding, the new duration. | Correct the WAV or cues and verify the parent still exists. A repair can branch from any revision. It keeps the take and arrangement, creates a child and consumes no generation attempt or region reservation. | [RegisterRepair](../../src/bible_music/app/take_review/register_repair.py), [take](../../src/bible_music/domain/take.py) and take writer |
| Play a repair join | Load the repaired recording and select a supplied cue on its timeline. | With no cues, audition the full repair. Each revision needs its own judgment to enter a comparison. | [Review presenter](../../src/bible_music/desktop_adapter/take_review_presenter.py) and player |

The workbench has no producer action for importing a recording as a new take. A repair keeps earlier revisions, reviews and any keeper choice intact. [Repair example](../../tests/acceptance/main/test_repair_take.py)

## Judge, compare and choose

| Action | Required | If blocked | Enforced by |
| --- | --- | --- | --- |
| Use a producer rubric | Supply a name, revision and criteria. One name and revision identify fixed criteria throughout the workspace. | Reuse the saved criteria or provide a different revision for changed criteria. | [Producer rubric](../../src/bible_music/domain/rubric_review.py) and [rubric store](../../src/bible_music/storage_adapter/rubric_reviews.py) |
| Save a rubric judgment | Confirm hearing the entire selected mix and, for a repair with marked joins, those joins. Give a reason. Eligible revisions need a whole-number score from 0 to 100. Ineligible revisions have no score. | Audition the missing material and complete the judgment. These confirmations are the producer’s testimony. The desktop requires loaded audio. | Rubric review and [keeper presenter](../../src/bible_music/desktop_adapter/keeper_presenter.py) |
| Cite a blind review | Optional. The cited review must exist and match both the audio and arrangement revisions. | Open the matching evidence or omit the citation. A previous revision’s evidence cannot satisfy this condition. | [RecordRubricReview](../../src/bible_music/app/take_review/record_rubric_review.py) and rubric review |
| Compare finalists | Choose a rubric reviewed for this exact song passage and request at least one slot, default three. The latest judgment per audio revision under that rubric determines eligibility. | Save reviews if the rubric is absent. A reviewed pool may yield a short or empty list. An ineligible judgment supersedes a previous eligible one for that revision. | [GetFinalists](../../src/bible_music/app/take_review/keeper_selection.py) and rubric store |
| Rank eligible revisions | Pool all arrangements and genres for the same song and rubric. Rank by descending score and retain the strongest revision per distinct take. | A second revision of one take cannot fill another slot. Look to other eligible takes. All finalists can share a genre. | [Finalist list](../../src/bible_music/domain/finalist_list.py) |
| Audition a finalist or keeper | Select a displayed finalist or open a saved keeper. Retrieve its exact audio revision. | Restore access to that recording. An unsaved comparison leaves the existing keeper available. | Keeper presenter and audition audio |
| Choose a keeper | Supply the nonempty displayed list of review IDs in ranked order. They must still resolve to comparable eligible entries from distinct takes. Choose any exact finalist revision. | If entries disappeared or the list is invalid, compare again. Saving preserves that shortlist and choice. A later comparison never promotes a new winner automatically. | [ChooseKeeper](../../src/bible_music/app/take_review/keeper_selection.py) and finalist list |

**Which decision is current?** A producer chooses the original of take two. Its repair later ranks first. The next comparison shows the repair. **Audition keeper**, **Export keeper** and keeper-only cleanup still follow the saved choice. Choosing from a displayed shortlist checks its supplied reviews and order. It does not rerun the latest comparison. [Keeper example](../../tests/acceptance/main/test_choose_keeper.py)

## Export a WAV

| Action | Required | If blocked | Enforced by |
| --- | --- | --- | --- |
| Export the reviewed WAV | The desktop requires an open blind review and loaded audio. The application reads the exact requested revision again and verifies the WAV. | Open the review or restore the recording. This export requires no ranking or keeper. | Review presenter and [ExportWav](../../src/bible_music/app/take_review/export_wav.py) |
| Export the keeper | The current saved keeper for the song must match the expected take and audio revision. The same verified WAV export applies. | Choose a keeper if none exists. If it changed, reopen keeper selection and inspect the saved choice before exporting. | [ExportKeeper](../../src/bible_music/app/take_review/keeper_selection.py) |
| Write either copy | Choose a writable destination outside the workspace database, journal, WAL and shared-memory files, including aliases to those files. | Choose another path or free space at the destination. Exported copies are outside workspace recording usage. | [Local WAV exporter](../../src/bible_music/storage_adapter/wav_export.py) |

## Delete and clean up

The desktop previews the impact and asks the producer to confirm. Cancelling preserves the data. The [deletion writer](../../src/bible_music/storage_adapter/production_deletion.py) recomputes the affected records in the write transaction. **What the writer checks against the preview differs by action.**

| Action | Required | If blocked or stale | Enforced by |
| --- | --- | --- | --- |
| Delete a take | The take must still exist. Its ID selects every revision, even if it is the keeper’s take or only one revision was displayed. | Refresh a missing take. The command checks the ID, with no comparison to the earlier impact. Outstanding generation protects the plan, while individual take deletion remains available. | [DeleteTake](../../src/bible_music/app/take_review/delete_take.py) and deletion writer |
| Preview song passage cleanup | For the exact song, choose to retain the keeper’s take or all takes on the saved shortlist. Retain every revision of each kept take. | Choose a keeper first. A new comparison alone cannot change retention. If nothing would be removed, the desktop skips confirmation. | [Retention policy](../../src/bible_music/domain/production_deletion.py) and [desktop gateway](../../src/bible_music/desktop_adapter/take_review_gateway.py) |
| Confirm cleanup | The current saved shortlist ID must match the preview. Cleanup applies the retention choice to the takes present at execution. | Preview again if the selection changed. With the same shortlist, cleanup can remove a take that arrived after preview. | [Cleanup command](../../src/bible_music/app/take_review/clean_up_song_passage.py) and deletion writer |
| Preview or delete a passage plan | The exact revision must exist. Every song must be clear of reservations awaiting evidence, uncertain submissions, unsettled charges, unknown final results and pending recordings. | Open the indicated song and resume its outstanding requests. Resolve any remaining songs too. A settled charge alone cannot release a missing recording. | [Plan deletion](../../src/bible_music/app/passage_planning/delete_passage_plan.py) and deletion writer |
| Confirm plan deletion | Recheck outstanding work and match the confirmation to this plan revision, the exact affected identities and encoded byte total. | Review a fresh preview if the impact changed, even with equal counts. Unrelated plans can change without invalidating this confirmation. | [Deletion impact](../../src/bible_music/app/deletion_impact.py) and deletion writer |

**Competing actions.** If admission commits first, outstanding generation protects the plan. If deletion commits first, the stale editor cannot admit work against the missing approval. If a fourth take arrives after the producer confirms seeing three, plan deletion refuses the stale confirmation even after generation finishes. [Transaction rules](../decisions/0010-local-sqlite-persistence.md#offline-generation)

**Consequences.** Removing takes removes their recordings, reviews and affected saved finalist lists. The most recent surviving choice becomes visible. When keeper-only cleanup removes a member of the saved shortlist, the same transaction creates a one-entry list preserving the keeper’s exact review and revision. Take deletion and cleanup retain arrangements still approved or needed by surviving takes. Plan deletion removes the plan’s approvals, generation requests, results and offline run link while preserving the accounting ledger.

## Workspace and recordings

| Action | Required | If blocked | Enforced by |
| --- | --- | --- | --- |
| Open a workspace | Select an empty database for initialization or a compatible existing workspace. | Use a fresh development workspace for an incompatible schema. | [Workspace initialization](../../src/bible_music/storage_adapter/sqlite.py) |
| Set the recording limit | Supply a nonnegative whole number of bytes or leave it blank for unlimited storage. A limit below current usage is allowed. | Correct an invalid value. Lowering the limit preserves existing recordings. Zero blocks all new full performances. | [Recording limit](../../src/bible_music/domain/recording_storage.py) and [Passages](../../src/bible_music/desktop_adapter/passages.py) |
| Admit new full performances | Stored encoded bytes across all original and repaired revisions must be strictly below any configured limit. Decoded audio and exports are excluded. | Reduce usage or raise or remove the limit. This check reserves no predicted bytes. Several admitted results can finish above the limit. | Production run and [recording usage](../../src/bible_music/storage_adapter/recording_storage.py) |
| Save an admitted result or local repair | The workspace must be writable with enough physical space. The WAV must match its checksum and survive lossless encoding and decoding. | Resolve the write or encoding failure. A failed registration leaves no partial take. Resume a pending retrieval while available or retry the local repair. | [Take writer](../../src/bible_music/storage_adapter/takes.py) and [lossless storage](../decisions/0017-lossless-wavpack-storage.md) |

**Environment.** Free disk space is reported separately. Raising the recording limit cannot create physical space. Deletion estimates space SQLite can reuse internally. A full disk can prevent other writes too, including saving reviews or recording recovery evidence.

## Desktop availability and scope

- The [planner](../../src/bible_music/desktop_adapter/passage_presenter.py), arrangement editor and [take review screen](../decisions/0013-offline-desktop-take-review.md#reopen-and-audition-a-review) suspend conflicting controls during background work. Closing waits for the active task. These restrictions apply to the current screen.
- Take actions require an idle screen with the open take matching the entered ID. Open the intended take again after changing that ID. Keeper controls also require the keeper use cases to be available. The [Passages window](../../src/bible_music/desktop_adapter/passages.py) disables plan deletion while its take review window is open. Close review to restore the control. The plan must still pass the transaction checks.
- The [desktop examples](../../tests/acceptance/main/test_passages_home.py) exercise competing changes through separate connections. A future [conversational interface](../production-opportunities.md#conversational-production-and-reactive-updates) would use the same application decisions. An update notification can refresh a view. Only the relevant command can authorize the action.

[Live generation](../roadmap.md#46-mureka), [targeted listening](../roadmap.md#targeted-listening) and [automated production](../roadmap.md#5-automated-production-and-review) remain planned. Extend the relevant action rows when their prerequisites and recovery paths are implemented. Keep provider-specific limits in the responsible adapter.
