# ADR 0023 · Separate generation authority from evidence of its outcome

**Status.** [F10](../futures.md#f10-admit-generation-through-one-application-contract) implements a single generation admission path. [F11](../futures.md#f11-check-recording-integrity-at-the-right-boundary) implements the recording checks below. [F12](../futures.md#f12-separate-financial-and-generation-evidence) implements the [evidence transitions](#evidence-transitions) below. [F13](../futures.md#f13-distinguish-offers-history-and-recovery) separates [offers, history and recovery](#offers-history-and-recovery). [F14](../futures.md#f14-consolidate-quoted-submission-policy) distinguishes [local refusal and provider rejection](#local-refusal-and-provider-rejection). [F15](../futures.md#f15-distill-production-accounting) makes the distinction between authority and commitments explicit in the [run balance](0002-replaceable-workflow-steps.md#run-balance).

## Context

The first offline ledger could answer “Can I afford two more performances?” with a song passage, count and price. Recovery must also answer “Which approved performance did I ask this generator to produce?” A reservation alone cannot answer that question. [Combining the two application paths](../futures.md#f10-admit-generation-through-one-application-contract) could leave a settled operation protecting a passage plan forever.

The reverse problem also occurs. An accepted job may deliver all its recordings without a receipt. A confirmed debit can arrive while a recording is still missing. A single terminal status for the entire operation would make one answer stand in for several independent facts.

## Decision

Keep **one operation identity within the production run**. The [run](../../src/bible_music/domain/production_run.py) owns the decisions that must hold together when committing money and attempts. The application owns the sequence by which authority is obtained and exercised. Provider adapters translate the facts available from a specific generator. Storage makes each decision durable under contention.

| Question | Evidence or authority required |
| --- | --- |
| May I start this generation? | Admit the exact request for the current approval, song passage, generator, choice count and whole price. Persist that request and grant all required capacity together. A preview grants nothing. |
| May I send this quoted request now? | Consume the permission once for the matching admitted quote before sending. Keep the holds if the outcome is unknown. A restart cannot renew permission. |
| Was the work accepted? | Acceptance consumes the requested attempts. Only confirmed rejection before work or charge releases both holds. Silence proves neither. |
| What has it cost? | Count the admitted price on acceptance until a valid final receipt establishes the debit. Preserve the original terms. Derive spending from current evidence once per operation. [Maximum and estimate rules](0002-replaceable-workflow-steps.md#offline-accounting-contract) |
| Is delivery finished? | Rejection ends delivery. For accepted work, require a known final set, possibly empty, and a saved take or permanent loss for every result. Confirmed loss can also finish delivery before identification. Settlement alone leaves delivery open. |
| Can I recover it? | Check outstanding work against the original generator and the evidence available to it. Resume may check an existing operation and retrieve missing results. It has no submission authority. |

**Scope of admission.** Keep capacity calculations usable independently in the domain. At the application boundary, admitting a new generation must leave enough information for recovery to identify it even when the provider's reply is lost. This applies to free speech as well as paid generation. Speech still needs attempts and recording capacity. A free local renderer need not implement remote price checks or polling. The producer has no current use case for holding attempts before deciding what to generate.

**One run per plan revision.** The first [admission](0010-local-sqlite-persistence.md#offline-generation) can use a named run that paid for artist work before a song existed. The [offer and command](0011-port-contracts.md) must agree about that choice. The run keeps its existing limits, charges and holds. Without a named run the plan acquires its own at first admission. Future requests use that association across changes of generator, arrangement and desktop session.

**Scope of history.** A completed operation remains in history. An outstanding operation may lack a provider job ID or a working recovery adapter. Neither condition grants another purchase. Listing history must work without checking credentials or pricing a new request. After deliberate [deletion of a finished plan](0010-local-sqlite-persistence.md#offline-generation), the ledger retains its financial history even though requests and recordings have been removed.

## Batch delegation

**5.2.2.** The producer authorizes a class of requests for one saved objective. [The application](../../src/bible_music/app/generation/delegation.py) inspects a concrete proposal for the exact song, approval and generator. The first admission binds that proposal and grants one operation. Each subsequent admission requires the same current objective. Superseding it never transfers permission or past commissions. A failed price check starts nothing. Rejection after admission releases holds and preserves the delegated terms.

| Question | Manual request | Delegated request |
| --- | --- | --- |
| Which consent applies? | The exact inspected quote and any named run. | The displayed objective and authorized whole-request ceiling, including basis, count and prepared input. |
| What if the price falls? | Reinspect and confirm. | Admit and submit the lower checked quote. Preserve the original ceiling for later checks. |
| What limits the choices? | Remaining attempts for this song in the run. | Also require room in the named batch for every choice. |
| Which review instruction travels with the operation? | The producer’s choice for this request. | The saved objective’s choice, copied at admission. |

**Local preview and checked price.** Before an online check the run must have capacity for the authorized request. For a delegated request use its saved ceiling. A local catalog preview may lose the producer’s discount after restart. A higher catalog amount alone cannot raise that ceiling or decide the current checked price. Missing pricing, a changed basis or a checked price above the ceiling blocks the request. A ceiling on an estimate leaves [settlement policy](0002-replaceable-workflow-steps.md#offline-accounting-contract) unchanged.

**One source of progress.** For a fixed target, accepting held choices conserves the number remaining. Rejection increases the remainder by the released choices. With three of five commissioned and two held, a sixth cannot fit. Acceptance completes the batch even if both WAVs are subsequently lost. [Executable law](../../tests/unit/domain/test_batch_authority.py) · [Atomic admission](0010-local-sqlite-persistence.md#production-objectives)

**Dependency direction.** The application distinguishes manual and delegated consent before admission. The generator receives only the exact admitted request. The existing one-use send guard, recovery and registration serve both routes. A future scheduler can drive the next request without acquiring a way to change the delegation. Opening a workspace never commissions new work.

## Batch intervention

**5.2.3.** A producer can change permission for future admissions independently of the result of any operation. Apply a [batch intervention](../../src/bible_music/domain/production_objective.py) to the current objective’s delegation. The grant has exactly one objective ID. The producer can still pause or stop while every remaining choice is held, prices are unavailable or the preferred generator has changed.

| Current facts | Producer controls | Further admission |
| --- | --- | --- |
| Saved without delegation | Delegate the inspected terms | First request only, if admitted with the grant |
| Active, incomplete | Pause or stop | Subject to both the batch and run |
| Paused, incomplete | Resume or stop | Blocked until resumed |
| Stopped | None for this delegation | Permanently blocked |
| Commission target reached | None for this delegation | No choices left |

**Independent facts.** Let `A` be accepted choices, `H` held choices and `N` the target. Completion means `A = N`. Since counts are nonnegative and `A + H ≤ N`, that is equivalent to zero remaining and zero held. Closure means stopped or complete. For example, with four accepted and one held out of five, the producer stops. Rejection frees one choice and leaves the objective unmet. Acceptance completes the objective. Both outcomes leave the delegation stopped. Stop is an absorbing state for permission under subsequent reports. [Executable examples](../../tests/unit/domain/test_batch_authority.py)

**The race.** The [local write](0010-local-sqlite-persistence.md#production-objectives) serializes with admission. A price check begun before a pause can finish, but cannot grant a purchase through the pause. If admission commits first, the one-use send permission, recovery and requested reviews survive. Holding a database lock during the provider exchange would prevent timely intervention. A stale request against an earlier objective cannot target its successor, even with identical terms.

**Resumption.** A batch resume only lifts the pause. Separate commands [commission the next request](../../src/bible_music/app/generation/delegation.py) or [recover an admitted request](../../src/bible_music/app/generation/generation.py). A future scheduler must honor the same distinction. [Desktop examples](../../tests/acceptance/main/test_wavespeed_generation.py)

## Offers, history and recovery

| Question | Who answers | Limits of the answer |
| --- | --- | --- |
| What is proposed? | The application identifies free generation, inspection only, a quoted request or an unavailable generator. | A quoted pair still proposes two performances when only one attempt remains. The preview has no second count. An unknown price never permits free generation. |
| Does it fit? | The production run checks the whole price and all slots. Before the first admission, the proposed run limits can answer the same question. | A refusal preserves the preview and known terms. A valid quote for zero still requires inspection and confirmation. The producer can edit proposed limits. Admission rechecks current authority. |
| What happened? | The [history query](../../src/bible_music/app/generation/generation.py) lists operations for the exact song across approvals and generators. | It needs no current approval, preference, price, credential or provider contact. |
| Can I try to resume? | Generation progress identifies outstanding work. The application checks for a recovery implementation for the saved generator. | An installed implementation may lack a usable job ID or access. Manual Resume and [eligible automatic checks](0024-workspace-generation-recovery.md) open it. A missing implementation leaves work outstanding and the plan protected. |

**One coherent read.** Suppose another session admits the first request during preparation and takes the last attempt and $0.07. The [editor query](0011-port-contracts.md) reads the run and history together after preparation. It must show the hold, zero remaining attempts and a refusal together. An independent history reader can skip preparation entirely. The snapshot ends before price checks, recovery or admission. A later competing hold can invalidate an offer. Check again before a provider price lookup and at admission.

## Local refusal and provider rejection

A caller can establish that **it** could not submit a request. Only the saved operation can establish whether **anyone else** already began submission. The [same fresh reservation check](../../src/bible_music/domain/generation_progress.py) protects both decisions. Under the [write lock](0010-local-sqlite-persistence.md#offline-generation), exactly one of the competing changes can succeed.

| First fact established | Effect on a $0.09 pair | What a later caller can do |
| --- | --- | --- |
| No local access while the exact reservation is fresh | Reject the unsubmitted operation. Release $0.09 and both attempts. | A late send fails. Another performance requires a new operation. |
| Another caller committed permission to send | Keep $0.09 and both attempts held until acceptance is known. | A local key failure cannot release the holds. A second send fails even after restart. |
| Provider confirms no work and no charge | Resolve uncertainty as rejection. Release both holds. | Rejection is final. A new operation needs its own admission. |
| Provider identifies an accepted job | Count both attempts and $0.09 calculated until settlement. | Recover the saved job. A missing recording or inaccessible key cannot undo acceptance. |

[GenerateTakes](../../src/bible_music/app/generation/generation.py) uses the conditional local refusal path for an unavailable voice too. A failure after speech synthesis starts counts the attempt. Only quoted jobs use the [one-use send guard](0011-port-contracts.md). Recovery can report evidence but cannot claim permission.

## Evidence transitions

Read each row against the latest saved operation. Check origin before deciding what a receipt can change. One report can establish several facts. Repeating a fact leaves it unchanged.

| Fact | What can change | What must survive |
| --- | --- | --- |
| Permission to send | A fresh reservation for this exact quote can become uncertain once. | Keep both holds. No report or restart restores permission. |
| Acceptance | Reserved or uncertain work can be rejected, accepted or settled directly. A debit including zero establishes acceptance. | Rejection releases both holds permanently. Accepted work keeps every attempt. Neither verdict can reverse or become uncertain. |
| Job identity | Acceptance or settlement can supply the first job ID, including after a debit. | An omitted ID preserves a known one. Reject a different ID before using any part of the report. |
| Spending | Acceptance counts the whole price. The first compatible debit replaces that calculation, even above an estimate. | An acceptance replay cannot erase a debit. Preserve other reservations. A different debit or one above a maximum conflicts. |
| Receipt conflict | For a report explicitly matching an already known job, retain the first disputed amount as a warning. Apply independently valid results. | Keep the previous calculation or debit. Without that match, refuse the conflicting report. A standalone accounting command cannot override a receipt. |
| Permanent delivery loss | Require accepted work and an explicit reason. With no final set, close delivery while leaving the count unknown. | With a known set, retire only pending recordings. Replays preserve saved takes, existing losses, attempts and spending. A receipt can arrive in either order. |
| Final results | Accepted work can establish one set. Omission means no new information. An empty set ends delivery. | Deduplicate by result ID and retain first-seen order. Reject blank IDs, excess choices and changed sets. |
| Each recording | A pending result can become a saved take or a confirmed loss with a reason. | Replays preserve each outcome. A temporary failure leaves the result pending. Deliberately deleting a take retires the result. |

A failed task read may leave only an independently verified debit for the original job. A conflicting final set or job makes a combined report inadmissible. A storage failure rolls back all writes. None of these cases grants permission to submit.

**When does arrival order matter?** [GenerationProgress.advance](../../src/bible_music/domain/generation_progress.py) states the replay rule. Once acceptance is known, a results-only report changes the recording facts and a receipt without results changes operation evidence. Neither can invalidate the other's preconditions when both are valid on that starting state. Combining them gives the same progress as either order, including a dispute for the same identified job. Before acceptance a receipt can supply the very fact needed to accept a results-only report. Preserve that dependency when separating retrieval and reconciliation. [Order and replay examples](../../tests/unit/domain/test_generation_progress.py)

## Conflicting evidence

**F12 decision.** For an already accepted, identified job, a report can contain both a contradictory receipt and a valid final result set. Preserve the previous financial position and surface the discrepancy. Allow independently verified results for that same job to advance. A receipt above an **estimate** remains a real debit under ADR 0002. The conflicting case is a receipt above a **promised maximum** or one that contradicts a confirmed settlement.

For example, the [controlled Mureka recovery](../../tests/component/generation_adapter/test_mureka_generation.py) can return three expected result IDs and a $0.135000001 charge against a $0.135 maximum. Keep $0.135 calculated, flag the receipt and permit retrieval of those results if their origin is established. A mismatched job or conflicting final set fails that test of origin or consistency. Never attach another job's audio to this operation.

[Evidence](../../src/bible_music/domain/production_run.py) allows a first job ID after settlement and a first debit after acceptance. The paid operation tests the amount against the admitted terms and any established debit. Only [generation progress](../../src/bible_music/domain/generation_progress.py) can accept a mixed report under the same-job rule. A missing job ID can supplement compatible facts, but cannot establish the independent origin required to separate a disputed charge from a delivery. Keep ordinary accounting commands strict.

Retain the first disputed amount on the paid operation, including a disputed zero. The warning survives restart, later valid settlement and deletion of the finished plan. Neither displaying it nor receiving it again changes spending or reopens delivery. Recording every discrepancy, investigating refunds and resolving disputes belong to [producer-directed reconciliation](../production-opportunities.md#reconcile-a-production-run).

The [writer](0010-local-sqlite-persistence.md#offline-generation) applies these decisions under the write lock. A second check may already have established a debit or final set while the first was polling. Reevaluate against those saved facts. Commit all admissible changes together. A failed write rolls back the transaction. Never catch a general validation or storage error and retry with part of a report.

## Recording integrity

Delivery includes verifying the original before marking a result saved. A complete PCM download, a measurable edited mix and a byte-exact copy are different guarantees. Generation owns the provider's media contract and retries. The repair reader owns accepted local formats and duration. [Storage](0017-lossless-wavpack-storage.md) owns lossless restoration and checksum verification. The domain owns result identity and take lineage.

**F11 decision.** Share the [complete PCM check](../../src/bible_music/generation_adapter/pcm.py) within generation. WaveSpeed, fal and direct Mureka require one complete RIFF/WAVE original. A malformed reply leaves its identified result pending. Local speech requires the same audio integrity, but a failed render consumes the free attempt and has no remote copy to retrieve. Each path retains its own failure handling.

The byte count declared by the data chunk excludes its RIFF pad. A final whole frame can be followed by half a sample. Check the declared size against the frame size and walk the whole container, including metadata after the audio. Preserve the original bytes. This establishes structural completeness. It cannot establish whether the provider used a lossy source or returned the intended performance.

The [local repair reader](../../src/bible_music/storage_adapter/wav_import.py) also checks the frame size against the channels and sample width, and the byte rate against the sample rate and frame size. A false duration can invalidate a good join or admit one past the end. Repair also supports floating point, RF64 size overrides and trailing wrapper bytes. It measures the mix and explains errors to the producer. Generation requires the entire declared wrapper to match the response.

Keep the two frame equations local. Sharing them today would introduce a dependency between independent adapters or a new component for two arithmetic checks. Sharing the walkers would also couple different end conditions and RF64 handling. Reconsider a small independent format reader if a third consumer needs those facts or a format correction repeatedly changes both readers. Keep format decisions, recovery, duration and codec verification with their current owners.

## Consequences and verification

- One admission path removes the risk of creating work with no saved request. It costs more setup in examples that exercise actual generation. Keep pure budget arithmetic cheap to test.
- Keep [recovery ports](0011-port-contracts.md) narrow. A crash between consuming permission and sending can leave a hold for work the provider never received. Accept this risk to avoid a duplicate purchase.
- Test late compatible facts, conflicting identities, rejection, unknown acceptance, completion without settlement, settlement before delivery and deletion after completion. Replay controlled exchanges across restart. Verify that no recovery path can submit, even when the current generator preference changes.
- Revisit the boundary if the producer needs to reserve future capacity independently of an approved performance. That workflow would need explicit rules for who can consume the hold, when it expires and how to cancel it.
