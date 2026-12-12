# Producing a song passage

The producer can enter at planning with a source passage or at review with a take and its arrangement already registered in the workspace. Each generated performance has its own take identity. A repair changes the audio revision that needs review.

The desktop browses registered takes by song passage or opens a take by ID. It shows the arrangement and saved reviews for the selected audio revision. A producer can import a completed repair under any existing revision of that take, audition the supplied joins, and review the full repaired mix. Each assessment stays with the exact recording the listener heard. [Review a registered take](../decisions/0013-offline-desktop-take-review.md#review-a-registered-take) · [Record a repair](../decisions/0013-offline-desktop-take-review.md#record-a-repair)

## Supply and plan the source passage

In the planned workflow, the producer selects NASB 1995, ESV 2016, or LSB and enters a Scripture reference. The workbench validates the reference using one shared index of standard book, chapter, and verse numbering. The producer supplies the exact text for each verse in the selected range. The workbench checks that every expected verse is supplied once before using its wording and punctuation to preview and validate song boundaries.

Once the producer approves the passage plan, the artist uses each approved song passage to create its arrangement under the producer’s creative direction. The arrangement links its lyric placements to the supplied text, so planning, arrangement, and review can trace the same words. [Passage planning decision](../decisions/0004-song-passages-and-creative-authority.md)

## Produce, review, and choose

```mermaid
flowchart TD
    S[Producer selects edition and reference] --> V[Workbench validates reference]
    V --> T[Producer supplies verse text]
    T --> P[Validate boundaries and approve passage plan]
    P --> C[Artist creates arrangement]
    C --> A[Producer approves arrangement]
    A --> B{Spend, attempts, and storage available?}
    B -->|Yes| G[Generate take]
    B -->|No| F[Rank eligible recordings]
    I[Open registered take] --> L[Listen blind]
    G --> L
    L --> R[Compare and review full revision]
    R --> D{Review outcome}
    D -->|Eligible| F
    D -->|Repair allowed and storage available| E[Render new revision]
    E --> L
    D -->|Try another performance| B
    D -->|Change delegated treatment| A
    D -->|Stop| F
    F --> K[Audition and choose keeper]
```

| Decision | What the producer sees |
| --- | --- |
| The reference is outside the shared index | The invalid book, chapter, verse, or range to correct. |
| The supplied verses fail the coverage check | The missing, repeated, or out-of-range verse references to correct before previewing boundaries. |
| A pinned or terminal cut conflicts with the policy | The edition, offending position and constraints, with legal neighboring choices where available. The producer can revise the range, break or policy before generation. |
| The provider may have accepted a timed-out operation | A pending operation with its reservation. The workbench polls the known job, reconciles the request, or leaves it for human reconciliation. |
| A targeted check finds a questionable word | The actual mix or vocal evidence, revision, uncertainty and a playable phrase when timing is available. Approximate and inferred locations are identified. |
| A local cut or regenerated phrase is rendered | A new revision of the same take. Listen to the phrase, both joins where applicable, and the complete mix before scoring it under the producer rubric. |
| A repair, attempt, spend or storage limit prevents more work | The current eligible shortlist and the reason work stopped. A shortage of eligible recordings yields a shorter list. |
| The producer chooses a keeper | Save the ordered finalist list and chosen revision. Export the selected WAV and retain its arrangement, review and rubric revision. A new comparison can show different finalists while the saved keeper still identifies the producer’s choice. |

Reserve before **every billable step** in this flow, including artist proposals and listening. Stored observations drive this same workflow during offline acceptance. [Operation and recovery decision](../decisions/0002-replaceable-workflow-steps.md)

## Storage-aware production

This follow-on feature adds storage checks to generation and repair, including retry decisions. Track managed recording usage and reserved capacity by workspace and passage plan. Measure available space where the workspace database and temporary files will be written. SQLite may reuse storage from deleted recordings while the database file remains the same size. Report recording usage, reusable database space and filesystem headroom according to what each number measures. [Roadmap](../roadmap.md#storage-aware-production) · [SQLite persistence](../decisions/0010-local-sqlite-persistence.md)

1. Before starting work, estimate the complete results and temporary storage, check the shared remaining capacity and reserve the estimate. Coordinate admission across concurrent operations. A new billable request needs its own admission and the applicable spend and attempt reservations.
2. If the admitted work finishes above its estimate, save it when disk space allows. Settle storage against the encoded result, show the overage and pause new work that needs storage until capacity is available. Settle provider charges from the confirmed work even if saving the recording is pending.
3. If saving fails, retain the original operation identity and record the provider job or result reference as soon as it is known. Report what was paid for, which recording is awaiting recovery and what the producer can do. Local write retries and any supported result retrieval reuse the existing operation. When the provider cannot recover the result, surface that outcome explicitly. A deliberately requested new generation goes through admission again.

Persist the operation before submitting paid work and save any known provider reference before downloading the audio where the provider allows that sequence. If the connection fails before the reference can be recorded, reconcile the original request. For a local repair, keep the source WAV or completed render available for another save attempt when possible. [Operation and recovery decision](../decisions/0002-replaceable-workflow-steps.md)

An offline acceptance example can admit a paid generation whose estimate fits, return a recording just over the available quota, save that recording, and block another generation until the producer makes room. A separate recovery example can simulate an unsuccessful local write and show that restarting and retrying the save does not submit the generation again.

## Deletion and passage cleanup

These are planned workflows. In explicit deletion, the producer selects the production data to remove. The preview identifies dependent data, shared arrangements and affected saved selections. Confirm against the current workspace state before deletion. Remove audio with its audio revision. A retained take keeps the recordings and parent references that make up its revision history.

In passage cleanup, the producer starts from a saved keeper and chooses to keep either the keeper’s take or all takes in the saved finalist list. The saved selection supplies the retention set even when a newer comparison ranks other takes. The preview identifies the takes and any saved selections that removal affects, including the effect on the current saved shortlist when the producer keeps only the keeper’s take. Show the amount of recording data removed and the capacity made reusable. Request confirmation before committing.

Keeper-only cleanup must leave the exact keeper available for audition and export. A saved shortlist currently references each finalist’s rubric review, so removing one of those takes affects the saved list, even when the keeper’s recording survives. Define how a keeper-only selection replaces the affected shortlist when specifying the acceptance example. That change should be explicit in the preview and must not silently promote an older choice.

An offline acceptance example can keep the saved finalists while cleaning up a song passage, reopen the workspace, audition a retained finalist, choose it as keeper and export its exact WAV. It can verify that takes outside the saved list are removed even if one ranks higher in a newer comparison. [Roadmap](../roadmap.md#deletion-and-passage-cleanup) · [Saved finalist lists](../decisions/0010-local-sqlite-persistence.md)
