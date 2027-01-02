# Producing a song passage

The producer can enter at planning with a source passage or at review with a take and its arrangement already registered in the workspace. Each generated performance has its own take identity. A repair changes the audio revision that needs review.

The desktop browses registered takes by song passage or opens a take by ID. It shows the arrangement and saved reviews for the selected audio revision. A producer can import a completed repair under any existing revision of that take, audition the supplied joins, and review the full repaired mix. Each assessment stays with the exact recording the listener heard. [Review a registered take](../decisions/0013-offline-desktop-take-review.md#review-a-registered-take) · [Record a repair](../decisions/0013-offline-desktop-take-review.md#record-a-repair)

If an action is unavailable, check [Conditional authority](../domain/conditional-authority.md) for its prerequisites and recovery options.

## Supply and plan the source passage

In **New passage**, the producer types a translation label such as `NASB 1995`, enters a Scripture reference, and pastes the numbered text through the end of the final verse. The producer obtains any permissions needed for their intended use. Include verse numbers and remove footnotes and headings before pasting. [Paste formats](../scripture-editions.md#paste-format)

The workbench validates the reference offline using one shared index of book, chapter, and verse numbering. It scans forward to the first match for each expected verse number, including when the numbers restart at a new chapter. If it cannot find an expected marker, it shows the verse to correct. For `Titus`, the preview shows **Titus 1:1–3:15 · 46 verses** and the text matched to each verse. The producer can edit the paste and preview it again, then pin the song cuts they want.

To end inside a verse, enter a reference such as `Titus 1:1–3a` and choose the last word in **Source endpoint** after previewing. If the endpoint conflicts with the permitted endings, select an available alternative from the paste or revise the range, ending policy, or pinned cuts. [Partial verses](../scripture-editions.md#end-inside-a-verse) · [Endpoint advice](../decisions/0019-actionable-source-endpoints.md)

**Preview plan** checks the cuts you have chosen. With a legal source endpoint and no internal cuts, the plan has one song. Check any available boundary to pin it. Each pin fixes just that cut. The artist can suggest additional cuts on either side.

**Ask artist to propose cuts** delegates the remaining choices to the [offline artist](../roadmap.md#how-the-offline-artist-chooses). You can ask before pinning anything. If the endpoint needs a selection or a pin conflicts with the rules, resolve it and ask again. The artist can leave a passage together. Its punctuation and length preferences are clues to cohesion. Read the songs in context to decide where the thought belongs.

**Inspect and revise.** Each song shows its exact words and why it ends there. Check an artist proposal to pin it, or select a cut and choose **Remove selected cut**. Choose **Preview plan** to check those edits. Asking the artist again replaces all unpinned suggestions. A changed paste or reference clears all positions. A failed request leaves saving disabled until you have a fresh valid preview.

**Save passage** checks the displayed division again without asking the artist. The workspace saves the translation label, original paste and mapped words of the selected source with the approved passage plan revision. Reopening a saved plan shows the words of each approved song passage. The arrangement workflow uses those words and spans to identify the origin of each lyric placement. [Passage planning decision](../decisions/0004-song-passages-and-creative-authority.md) · [Desktop acceptance example](../../tests/acceptance/main/test_passages_home.py)

## Direct the artist

Select a song passage in a saved plan and choose **Arrange song passage**. Each song has its own brief. A new brief delegates the three decisions. Choose **Fixed** to supply a finished value or **Guided** to give the artist room to interpret a suggestion.

For example, fix **Structure** to **Single terminal chorus**, fix **Genre** to **Acoustic folk** and leave **Prompt** delegated. Choose **Preview arrangement**. Read the prompt and follow each section and voice back to the numbered words of the saved source passage. **Approve arrangement** saves exactly this proposal.

Editing a direction or switching songs clears the preview. If previewing or saving fails, choose **Preview arrangement** again and check the new proposal before approving it. Reopening the song restores the last successful approval, including the original brief.

The offline artist uses repeatable rules. With all choices delegated, **Narrow** gives a verse-only acoustic folk treatment, **Balanced** gives chamber folk with a terminal chorus and **Wide** gives gospel soul with a repeated chorus. Latitude can also change phrasing suggestions in an open prompt. Guidance such as “repeat the chorus” or “let EDM lead and experiment with brass” steers the form or style. The artist carries the guidance into the proposed prompt. Inspect the result because the local rules recognize a limited vocabulary.

- **Verse only** places the complete song passage in a verse.
- **Single terminal chorus** uses the final third of the words, rounded up, as the chorus. **Repeated Scripture chorus** opens with the first third rounded up and repeats that span after the remaining words. A one-word song has no empty verse.
- **Shared custom refrain** needs the exact additional words in **Shared refrain**. This authorizes them once at the end of that song. To share the refrain, authorize the same words on each participating song. The preview labels the refrain separately from Scripture.

A fixed prompt stays verbatim. A separate line such as `Genre: Jazz` or `Structure: Verse only` in a fixed prompt also fixes that decision. If the genre field fixes acoustic folk, the former line raises a conflict before preview. Resolve it by correcting the field or the prompt. Only explicitly labeled lines participate in these checks. The producer judges compatibility with other prose.

Approval records an expected performance. Editing the directions removes the generation controls until you approve a proposal or reopen the saved approval. [Desktop examples](../../tests/acceptance/main/test_passages_home.py)

## Choose a generator

Open **Settings…** on Passages. **Save preference** chooses the generator for new work in this workspace. **Close** leaves the previous choice in effect. Speech is the default. **Mureka · O2** offers direct inspection only. **WaveSpeed · Mureka O2** offers one paid performance. Choosing speech again leaves the original attempt limit and usage intact.

With **Mureka · O2** selected, approve or reopen an arrangement and select **Request preview**. Check the revision, model, two proposed performances, vocal preference, prompt and rendered lyrics. Repeated choruses appear in full. The [offline renderer](../mureka-api-contract.md#preparing-the-approved-arrangement) explains unsupported voices, overlaps, echoes and excessive length. Edit and approve a new arrangement to change the input. Inspection works with the key store locked and even when attempts are exhausted. It leaves existing operations and reservations alone.

Each provider has its own global key controls. Saving, replacing or removing a key applies immediately across all the current OS user’s workspaces. Cancel the password prompt or decline removal to leave the key alone. A missing key and an inaccessible store have separate messages. Neither prevents selecting speech or playing a saved take. No provider call, connection check or spending authorization follows a settings change. [Settings authority](../domain/conditional-authority.md#settings-and-generation-history)

## Save a production objective

After approval, open **Production objective**. Check the arrangement ID, revision and generator. Set **Performances** to the number you want commissioned. Select **Automatic blind review** if you want each original reviewed when the batch is eventually authorized. The first draft proposes one performance with manual review. Choose **Save objective**. The summary shows **No work authorized**.

For example, plan five WaveSpeed performances even when you have only one attempt available. Saving needs no price, key, run or spare capacity. It reserves nothing, starts no work and cannot change the manual review checkbox. To generate manually, return to **Arrangement** or **Request preview** and follow the usual authorization steps. Manual purchases remain separate.

Reopen the song and select **Production objective** to see the saved batch. A new approval or generator preference changes the proposed terms below the summary. **Save new objective** makes the changed intention current and preserves the earlier record. Leaving the tab discards unsaved edits. Deleting the passage plan removes all of its saved objectives after [confirmation](../domain/conditional-authority.md#delete-and-clean-up).

## Delegate a batch

1. On **Arrangement**, set the proposed run cap and attempts per song before the first request. Later requests share that run. For example, allow three attempts and a $1 cap, then save a two-performance WaveSpeed objective.
2. On **Production objective**, check the saved count, approval, generator and review choice. Read the prepared input for a quoted generator. The displayed ceiling covers **one whole request**, even when it commissions several performances. With an estimate the eventual debit may be higher.
3. Choose **Delegate batch and start first request**. For WaveSpeed this sends the lyrics and prompt for a price check and can purchase a performance. The first successful admission records authority for the batch and holds resources for just that request. A $0.035 checked estimate against a $0.07 ceiling only reserves $0.035.
4. Check **commissioned**, **held** and **remaining**. Choose **Next request** to commission one more request within the original terms. No purchase follows automatically, even after reopening. Use the generation history on **Arrangement** to recover a request or inspect delivery and spending.

If a reply is lost, the choices remain held. A proven rejection releases them. An accepted performance counts even if the provider loses its recording. **Batch complete** means every requested performance was commissioned. Check recording and review progress separately.

Changing the draft disables commissioning. Restore the saved choices or explicitly save a successor. A successor ends the previous delegation for new purchases. Its own count starts fresh and needs fresh delegation. Existing work keeps its original review choice and continues against the same run. Changing the workspace generator or approving a different arrangement cannot silently redirect a batch.

## Pause, resume or stop a batch

On **Production objective**, use the controls for the saved batch even while editing a replacement. Check **Delegated input** for the exact request the batch uses. A new generator preference affects the draft. It cannot redirect a delegated request.

| Control | Effect |
| --- | --- |
| **Pause batch** | Prevent further admissions. Keep the original ceiling, remaining choices and outstanding work. The pause survives closing the workspace. |
| **Resume batch** | Lift the pause. Check the remaining choices and any restrictions, then use **Next request** when you want another purchase. |
| **Stop batch permanently** | End this delegation, including while paused. No later result can reopen it. |

All three leave manual generation available under its own rules. A request admitted just before a pause or stop can still be sent and charged. Delivery, recovery and requested automatic reviews continue. **Resume** on a generation history entry recovers that particular purchase. It leaves the batch controls alone.

For example, stop after one of two performances has been commissioned. With no other requests in flight, the summary still shows one commissioned and one remaining. The last choice is unused. To try again after a stop or completion, choose **Save new objective** even if you want identical terms. Check the approval and generator first. The new objective needs its own delegation and shares the existing run’s remaining funds and attempts.

[Offline single and lost reply](../../tests/acceptance/main/test_wavespeed_generation.py) · [Pair and manual purchase](../../tests/acceptance/main/test_settings.py) · [Authority rules](../domain/conditional-authority.md#save-a-production-objective)

## Two songs sharing a run

In the [offline WaveSpeed example](../../tests/acceptance/main/test_wavespeed_generation.py), set a $0.21 cap and three attempts per song. Each request estimates $0.07 for one performance. Ask for automatic blind review on both songs.

1. Delegate three performances of **The dawn lights the valley**. WaveSpeed accepts the first request. The reply to **Next request** never arrives. Pause the batch and reopen the workspace.
2. Select the first request in generation history. **Resume generation** finds an expired download link. The recording still needs retrieval. After the wait, WaveSpeed confirms deletion. The first request finishes with no recording. The second still shows **Acceptance unknown**. The run has $0.07 calculated, $0.07 reserved and $0.07 available.
3. Delegate two performances of **The hills sing**. This song has all three of its attempts, but the remaining funds cover just one request. Reopen before delivery. The workspace retrieves and reviews that recording once.
4. Open the second song's only take and select the saved review. The recorded listener reports “The hills sing” in the full mix. [Built-in screening](#inspect-a-blind-review) shows transcript agreement before the first producer judgment.

| After the second restart | Target | Commissioned | Held | Attempts left | Why another request is unavailable |
| --- | ---: | ---: | ---: | ---: | --- |
| The dawn lights the valley | 3 | 1 | 1 | 1 | The producer paused the batch. The shared funds are also fully committed. |
| The hills sing | 2 | 1 | 0 | 2 | Insufficient run budget. |

Both songs show the same $0.14 calculated, $0.00 settled, $0.07 reserved and $0.00 available. The lost recording still counts toward its batch. The missing reply still holds one choice. Neither restart submits another request.

## Authorize a quoted request

For **WaveSpeed · Mureka O2**, save the key under **WaveSpeed API key** in Settings. A direct Mureka key and an exploration credential are separate entries. **Request preview** needs no key. **Authorize** sends the full lyrics and prompt to WaveSpeed for pricing. If the estimate matches and admission succeeds, the same action authorizes a single purchase. A missing key can produce **Price check unavailable. Nothing submitted.** Check the WaveSpeed key in Settings before trying again.

Anyone with a working media link may retrieve the audio. The workbench keeps that link out of the workspace and preserves the delivered WAV. [Known limits](../wavespeed-o2-research.md#open-questions-before-installation)

The [controlled desktop example](../../tests/acceptance/main/test_settings.py) supplies a maximum for a pair. The installed desktop shows **Maximum unknown** for Mureka. A saved key or a provider balance cannot authorize spending.

In [scripted Mureka generation](../roadmap.md#465-submission-and-recovery), **Resume generation** checks the saved task with the current Mureka key even after switching the workspace preference to speech. If access fails or the task cannot be found, restore access and resume the same operation. A lost submission reply with no task ID leaves the operation unresolved. Resume never buys another pair. Retry a failed download for the missing original while the first recording remains available. Audition the saved WAVs locally without a key.

Set **Run cap (US cents)** and **Attempts per song in this plan** before the first admission. The defaults are zero cents and three attempts. The cap covers all songs in the saved plan revision. Each song passage gets its own attempt allowance. The first admission fixes both limits, including when the first request is free speech. Changing the generator or approving another arrangement preserves the limits.

Open **Request preview**. With both slots available and enough budget, the controlled example offers **Authorize 2 performances · up to $0.09**. Confirming applies to that request alone. Changed input, count, price or pricing basis requires fresh inspection. The display separates the cap, calculated expenditure, settled spend, outstanding reservations and remaining funds. A $0.14 cap less a $0.045 settlement and a $0.09 hold leaves $0.005. The example uses a synthetic key and controlled settlement evidence.

In the [scripted WaveSpeed example](../../tests/acceptance/main/test_wavespeed_generation.py) select **WaveSpeed · Mureka O2**. Inspect one WAV with the approved lyrics and prompt and no separate vocal preference. The desktop offers **Authorize 1 performance · $0.07 estimate**. The actual charge may differ. Preview stays local. Only authorization permits a free price check using those inputs. An incomplete price stops the request. The first discount to $0.035 requires opening **Request preview** and authorizing again. A further drop to $0.034999999 needs the same review, even though it differs by only one billionth. Until the price matches, no attempt or funds are held. With a $1 cap the accepted request leaves $0.034999999 calculated, $0.00 settled, $0.00 reserved and $0.965000001 available. The workspace retrieves the WAV automatically when eligible. **Resume generation** also checks the existing purchase. Audition the saved recording after restart without a receipt or key.

If the [download ends partway through a sample frame](../decisions/0023-generation-authority-and-evidence.md#recording-integrity), the desktop still shows one recording to retrieve. Choose **Resume generation** again, even after a restart or with no attempts left. This retrieves the existing result. The original expenditure and attempt count stay in place.

In the [interruption examples](../roadmap.md#466d5-wavespeed-in-the-offline-desktop), a lost submission reply leaves the attempt and estimated cost reserved. Without a usable request ID, Resume explains why it cannot check the job. If the download breaks after acceptance, reopen the workspace to recover the pending recording, even after switching to speech. Closing waits for the current operation to finish.

## Generate a spoken take

On macOS, approve an arrangement. The offer shows one spoken performance, a maximum charge of $0.00, the available budget and the attempts remaining for this song. Set **Attempts per song in this plan** before choosing **Start run and generate take**. The control starts at three and accepts 1–99 attempts. Each song passage gets its own allowance of that size. The desktop starts one run for this plan revision at first admission. A run started here has zero region repairs. Speech uses no budget. Reopening the workspace, approving a new arrangement and deleting a take all preserve the count.

**Generate take** requests another performance. The desktop waits for the result before allowing navigation or close. An admission refusal explains the reason and leaves the allowance unchanged. A missing speech executable releases the slot. Once synthesis runs, the attempt counts even if the voice returns no usable audio or registration fails. A successful result names the new take. The original recording and the exact approved arrangement remain available through **Open song passage** after restart.

The [speech adapter](../../src/bible_music/generation_adapter/speech.py) sends one line per lyric placement to macOS `say` through standard input. It uses the local default voice, reads simultaneous parts sequentially and ignores genre and musical prompts. The temporary WAV is removed after reading. SQLite holds the verified lossless recording. [Run admission](../decisions/0010-local-sqlite-persistence.md#offline-generation)

**When a generator offers two performances**, the desktop shows both even if only one attempt remains. You can still inspect the lyrics and price. Starting the request requires room for both attempts and the full price. The workbench checks the current allowance before contacting the provider for a price check and checks again when reserving the work. An accepted pair uses both even if only one recording is usable. The desktop lists each saved take and reports any missing recordings. In the [controlled example](../../tests/acceptance/main/test_passages_home.py), two performances have identical audio and remain independently selectable after reopening the workspace. The installed speech generator offers one.

**Inspect the original performance.** Open the take and scroll down in **Arrangement**. The request shows the approved prompt, the lyrics sent in performance order, generator settings, run and operation. **Prompt not sent** means the voice received lyrics alone. The system default voice is a setting. It can resolve to a different voice on another machine. Play the saved recording to hear this performance.

For example, approve a repeated Scripture chorus and start speech. If another window approves a single terminal chorus while speech is in progress, opening the editor shows the terminal chorus. Opening the take still shows the repeated chorus. **Review selected take** compares against that earlier arrangement. On a repaired revision the request still describes the original generation. The listener receives only the selected audio and a neutral identifier.

**Listening check outside the test suite.** Try the synthetic line “Sing together! We remember these words.” with **Repeated Scripture chorus**. Generate and play the take. You should hear “Sing together!” at both ends. In a second example change just those first two words to “Listen closely!” and check both occurrences again. This checks the words reaching a real voice. Musical quality remains a separate judgment.

### Resume generation

Open **Arrange song passage** for the original song. The request selector distinguishes [outstanding and finished work](../domain/conditional-authority.md#history-and-recovery). Check the arrangement ID and revision shown beside the charge and recording count. The editor above may already show a newer approval. Each request keeps its own approved lyrics, prompt and settings.

A failed generator preference can block a new offer while leaving the request selector and run totals available. **Outstanding** means the workbench still needs evidence or recordings. If the original generator’s recovery implementation is missing, the editor explains what to restore and hides **Resume generation**. Changing the preferred generator cannot install a missing implementation. The [offline restart examples](../../tests/acceptance/main/test_wavespeed_generation.py) exercise both situations.

Choose **Resume generation** on an outstanding request when the original recovery implementation is available, even if no attempts remain. Recovery uses the saved generator, including after switching preferences or restarting. [Avoid switching provider accounts during a passage](../production-opportunities.md#recovery-after-a-credential-change). A new key can change which wallet pays or which jobs you can reach. An unavailable or mismatched generator leaves progress intact. When a check is due, Resume checks the existing job or tries to resolve the original submission and retrieves any missing recordings it can. An unknown outcome keeps the reservation. If the workbench cannot access a key before anyone begins submission, it releases the reservation. After submission begins, only confirmation of no work and no charge can release both holds. Acceptance counts the full price as calculated expenditure. A confirmed debit can replace that calculation while a recording is still missing. Once every result is accounted for, a missing receipt alone requires no further action. Leave a temporary failure pending and resume again later. A permanent loss shows the reason. Deleting a registered take also prevents it from returning.

**WaveSpeed recovery.** You can leave an accepted request and arrange a second song. The [workspace](../decisions/0024-workspace-generation-recovery.md) checks identified purchases with free reads in the background. Recording totals update on arrival. If you have the song’s take browser open, you can select the new take there. A newer approval and unsaved directions stay in place. Closing waits for running checks. Reopening finds unfinished purchases with the original generator and current key, even from the Passages screen.

**When to intervene.** An overlapping manual check can say **Already recovering this request**. A quick second click may say **Wait before checking again**. If access fails, a WAV is invalid or registration fails, correct the problem and try **Resume generation**. Reopening preserves the [wait](../decisions/0024-workspace-generation-recovery.md#timing-and-intervention). A missing prediction or expired download link leaves the purchase open. If WaveSpeed confirms deletion, the request finishes and shows the reason. The attempt and cost remain, even if no recording could be saved.

**Conflicting receipt.** In the [controlled desktop example](../../tests/acceptance/main/test_settings.py), a pair costs at most $0.09. The same job returns both recordings and reports $0.090000001. Both takes are saved. The workbench keeps $0.09 calculated and shows the conflicting amount beside the request, including after restart. You can audition the takes and delete a finished plan. The warning alone never calls the provider again. A higher charge against an estimate counts in full.

**Generate take** starts another performance. Use it only when you intend to spend another attempt. Opening an editor or listening to a saved take never submits or polls a request. A recording is ready to audition and review as soon as it is saved, even if its charge remains unconfirmed.

**Local speech limitation.** macOS speech supplies its WAV immediately and has no job lookup. If the process stops before recording the outcome, the workbench cannot prove whether the voice started. The attempt stays held. If the result was identified but its temporary audio was lost, resuming explains the loss. The workbench never speaks the words again automatically.

The [desktop examples](../../tests/acceptance/main/test_passages_home.py) use controlled generators. One request settles with only the first of two recordings saved. Resuming retrieves the second. Another request loses its first reply, acquires a job ID and delivers audio without a receipt. The producer can review the recording and reopen the same review.

### Automatic blind review

Before authorizing generation, check **Review generated recordings automatically** to request one local blind review per original in this request. The checkbox starts clear and resets when you submit. An unchecked request leaves review entirely manual. Resuming generation preserves the choice made at admission.

You can leave the song. Each saved original becomes available to the local listener independently, even if another download is still running or a charge remains unconfirmed. The workspace reports listening, success or a pause. Open the take’s history to read the findings and audition the phrase. **Review selected take** requests another opinion.

Closing the workspace lets the active local listen finish. Opening it again discovers the remaining originals. If the listener is unavailable, [set up Whisper](../../README.md#listen-to-one-original-wav) and reopen. An interrupted listen can run again. A saved automatic review survives restart. Deleting a take cancels its pending review. Only the original is covered, so review a repair separately.

### Inspect a blind review

Open a review from the recording's history. The workbench applies the [current screening rubric](../listening-rubric.md#built-in-screening) to the saved comparison. Check the listener, recording and arrangement revisions alongside the reported words. **Review selected take** would request a new opinion.

| What the report shows | What to check |
| --- | --- |
| [“We sing joy”](../../tests/acceptance/main/test_take_review.py) for “We sing with joy” | Select “with” and play the inferred 220–1100 ms window. Did the singer or the listener skip it? |
| [One “hold fast”](../../tests/acceptance/main/test_overlapping_vocals.py) where the lead and backing overlap | Both parts could account for the words. Audition the phrase before attributing them to either voice. |
| [A repair matches](../../tests/acceptance/main/test_repair_take.py) where the original had an apparent omission | Switch between the two revisions after restart. Each has its own report. Check the new mix and joins before scoring it. |

### Review a recovered pair

In the [offline example](../roadmap.md#47-from-scripture-to-two-reviewable-takes), the producer changes direction while one recording is missing. **Resume generation** retrieves the second performance of the earlier arrangement. Open the song passage and select each take in turn. Check **Arrangement** for the original prompt and operation, then choose **Review selected take**. The first observation omits “with” from “We sing with joy give thanks.” The second matches the verse. Neither performance owes the repeated chorus approved later.

Reopen the workspace with provider access unavailable. Select each take, open its saved review from history and choose **Play take**. Both recordings remain available even if the provider never confirmed the charge.

## Produce, review, and choose

```mermaid
flowchart TD
    S[Producer selects edition and reference] --> V[Workbench validates reference]
    V --> T[Producer pastes the source passage]
    T --> M[Map text to verses and check coverage]
    M --> P[Validate boundaries and approve passage plan]
    P --> C[Artist creates arrangement]
    C --> A[Producer approves arrangement]
    A --> B{Spend, attempts, and storage available?}
    B -->|Yes| G[Generate take]
    B -->|No| F[Rank eligible recordings]
    I[Open registered take] --> L[Listen blind]
    G -->|Automatic review requested| L
    G -->|Manual review| I
    L --> R[Compare with the performed arrangement]
    R --> S1[Screen the saved review]
    S1 --> J[Judge the exact revision under the producer rubric]
    J --> D{Production decision}
    D -->|Eligible| F
    D -->|Repair allowed| E[Render new revision]
    E --> L
    D -->|Try another performance| B
    D -->|Change delegated treatment| A
    D -->|Stop| F
    F --> K[Audition and choose keeper]
```

| Decision | What the producer sees |
| --- | --- |
| The reference is outside the shared index | The invalid book, chapter, verse, or range to correct. |
| The parser cannot find an expected verse or its text | The verse that needs a marker or wording. The producer can fix the paste and preview again. |
| A pinned cut or the source endpoint conflicts with the policy | The offending position and available edits. The producer can revise the source endpoint, pinned cuts, or policy before saving. |
| The provider may have accepted a timed-out operation | A pending operation with its reservation. The workbench polls the known job, reconciles the request, or leaves it for human reconciliation. |
| A targeted check finds a questionable word | The actual mix or vocal evidence, revision, uncertainty and a playable phrase when timing is available. Approximate and inferred locations are identified. |
| A local cut or regenerated phrase is rendered | A new revision of the same take. Listen to the phrase, both joins where applicable, and the complete mix before scoring it under the producer rubric. |
| A repair, attempt, spend or storage limit prevents more work | The current eligible shortlist and the reason work stopped. A shortage of eligible recordings yields a shorter list. |
| The producer chooses a keeper | Save the ordered finalist list and chosen revision. Export the selected WAV and retain its arrangement, review and rubric revision. A new comparison can show different finalists while the saved keeper still identifies the producer’s choice. |

Reserve before **every billable step** in this flow, including artist proposals and listening. Stored observations drive this same workflow during offline acceptance. [Operation and recovery decision](../decisions/0002-replaceable-workflow-steps.md)

## Reserve work and reconcile charges

The [accounting interface](../../src/bible_music/main/production.py) takes a budget in [exact USD](../decisions/0002-replaceable-workflow-steps.md#offline-accounting-contract), an attempt limit for each song passage and a repair limit for each take. Zero is a valid limit. The accounting commands reserve artist work, listening and region repair at a known maximum. Every full performance goes through [generation admission](../decisions/0023-generation-authority-and-evidence.md) with an exact prepared request. [Quoted generation](#authorize-a-quoted-request) also accepts a whole-request estimate. The offline artist, local Whisper and importing an existing repair remain free and independent of this interface.

An application caller that started a run for planning supplies its ID as `run_id` to both `GenerationOfferQuery` and `GenerateTakesCommand`. Inspection shows the existing funds and holds. The first successful admission links that run to the plan. If the caller omits the ID, generation uses the plan’s run and starts one when needed. The desktop uses this latter option. Reopening the plan always uses its saved run.

In the [worked examples](../../tests/acceptance/main/test_production_runs.py), the producer allows $10 and six attempts per song passage. Reserving a pair at a maximum total price of $3 leaves $7 available and four attempts open for this song. A different song still has all six attempts. Changing the arrangement for the first song gives it no extra slots.

| Evidence for this pair | Money held | Calculated | Settled | Attempts held | Attempts used |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reservation saved before submission | $3 | $0 | $0 | 2 | 0 |
| Timed out with acceptance unknown | $3 | $0 | $0 | 2 | 0 |
| Provider confirms acceptance | $0 | $3 | $0 | 0 | 2 |
| Final charge is $1.30, even if neither take is usable | $0 | $0 | $1.30 | 0 | 2 |
| Instead, provider confirms rejection with no work or charge | $0 | $0 | $0 | 0 | 0 |

The rejection row is an alternative outcome before acceptance. An accepted job with a zero charge still costs two attempts. A region regeneration uses one repair allowance on the take, even if it starts from a later audio revision. Artist proposals and listening use only the shared budget.

Reopen the run with its run ID. Every operation retains its original identity, price, price basis, status and any known provider job ID. An interrupted reservation might already have been submitted. Check the original operation, or poll its known job, before considering new work. Recording the same settlement again has no additional effect. For example, [settle a pair for $1.30](../../tests/acceptance/main/test_production_runs.py) and learn the job ID after restart. The run still counts $1.30 and two attempts. Resume can now use the saved job ID. A different receipt cannot replace this debit. [Evidence transitions](../decisions/0023-generation-authority-and-evidence.md#evidence-transitions) The offline examples supply the evidence directly. Live job lookup and submission belong to [generation](../roadmap.md#4-generate-and-register-takes).

### Inspect a reservation offline

Run this in the [development environment](../../README.md#offline-verification). A producer starts a $10 run before any song exists. After spending $6 on planning and holding $1 for a second artist request, exactly $3 remains. The example creates a temporary workspace and makes no external calls.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from bible_music.app.production_runs.commands import (
    ReserveArtistCommand,
    SettleOperationCommand,
    StartProductionRunCommand,
)
from bible_music.app.production_runs.queries import GetProductionRunQuery
from bible_music.domain.usd import USD
from bible_music.main.production import production_runs

with TemporaryDirectory() as directory:
    workspace = Path(directory) / "production.sqlite"
    runs = production_runs(workspace)
    run = runs.start(StartProductionRunCommand(
        budget=USD(10_000_000_000), attempts_per_song=6, repairs_per_take=1
    ))
    runs.reserve_artist(ReserveArtistCommand(run.run_id, "planning", USD(6_000_000_000)))
    runs.settle(SettleOperationCommand(run.run_id, "planning", USD(6_000_000_000)))
    runs.reserve_artist(ReserveArtistCommand(run.run_id, "arranging", USD(1_000_000_000)))

    reopened = production_runs(workspace).get(GetProductionRunQuery(run.run_id))
    assert reopened.settled_billionths == 6_000_000_000
    assert reopened.reserved_billionths == 1_000_000_000
    assert reopened.available_billionths == 3_000_000_000
    assert reopened.attempts == ()
```

Continue with the [offline generation examples](../../tests/acceptance/main/test_production_runs.py). Two workers inspect the same approved arrangement and each requests a pair for the remaining $3. One receives both attempts. The other leaves the run untouched. The [controlled generator](../../tests/acceptance/main/quoted_pair.py) loses the submission reply, so the holds survive reopening. Run these examples with `python -m pytest -q tests/acceptance/main/test_production_runs.py`.

## Storage-aware production

Set the optional **Recording limit** in Passages. The workspace measures the encoded bytes of every saved audio revision, including repairs and takes that have no saved passage plan. It shows usage, remaining capacity or overage, and free space on the workspace disk. Open a saved source passage to see its plan revision's share of recording usage. [SQLite persistence](../decisions/0010-local-sqlite-persistence.md)

The run checks recording usage in the same transaction that admits a full-performance request. Usage must be strictly below a configured limit. An admitted take can push the workspace over the limit and still be saved. Any concurrent takes admitted while below the limit can finish. Repairs add to usage as audio revisions of an existing take and can be imported at the limit. [Record a repair](../decisions/0013-offline-desktop-take-review.md#record-a-repair)

At or above the limit, reduce usage or raise the limit before starting another performance. **Resume generation** can still retrieve admitted results, even after a restart with no attempts remaining. If the workspace disk fills while saving a recording, free physical space and resume the original request while that result is available. Raising the recording limit alone cannot fix a full disk. Local speech cannot retrieve a lost temporary WAV.

The offline acceptance example sets the limit one byte below current usage, reopens the workspace, and verifies the saved limit and overage. The producer can still audition an existing take. [Storage acceptance example](../../tests/acceptance/main/test_passages_home.py)

## Deletion and passage cleanup

Open a take and choose **Delete take…**, or open a saved source passage and choose **Delete passage plan…**. The preview shows the affected takes, audio revisions, reviews, arrangements and saved finalist lists. It uses the encoded recordings' size to estimate reusable workspace storage. Confirm to remove the selected data in one transaction. A retained take keeps its arrangement and complete audio revision history. [Offline deletion examples](../../tests/acceptance/main/test_passages_home.py)

Deletion removes any saved finalist list that includes a deleted take. A keeper's take can be deleted through the same action. The workbench shows the most recent surviving saved choice. Take review keeps the passage-plan action unavailable while a repair is being saved.

**Passage plans.** An uncertain submission, outstanding report or pending recording blocks both preview and confirmation. Open **Arrange song passage** for the indicated song and choose **Resume generation**. If other songs still have outstanding work, resolve those too. Rejection or a final set with every result saved or permanently unavailable releases that protection, even without a receipt.

When confirming a plan deletion, the workbench checks the exact records again. For example, if the preview showed three takes and a fourth arrived before confirmation, all four remain. Choose **Delete passage plan…** again to review the new impact. Changes to unrelated plans leave the preview valid. If the plan was already deleted, an open arrangement cannot start generation for it.

Open **Keeper selection** for a take from the song passage and choose **Clean up song passage…**. Choose **Keep the keeper’s take** or **Keep the saved finalists’ takes**. The saved selection determines the retained takes even when a newer comparison ranks other recordings higher. The preview lists the takes, audio revisions, arrangements, reviews and saved finalist lists affected and estimates the recording space SQLite can reuse. Confirm to remove those takes from the exact song passage. Each retained take keeps all its audio revisions and reviews.

When keeper-only cleanup affects the current saved shortlist, the preview says it will be replaced with a one-entry shortlist. The replacement and the deletions commit together. The replacement carries forward the exact keeper revision and its rubric review. Keeping the saved finalists preserves the shortlist the producer auditioned.

The offline acceptance examples keep the saved finalists and switch keepers after reopening, and keep only the keeper’s take while preserving the exact chosen repair and its original recording. [Cleanup acceptance examples](../../tests/acceptance/main/test_passages_home.py) · [SQLite persistence](../decisions/0010-local-sqlite-persistence.md)
