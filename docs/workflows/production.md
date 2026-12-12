# Producing a song passage

The producer can enter at planning with a source passage or at review with a take and its arrangement already registered in the workspace. Each generated performance has its own take identity. A repair changes the audio revision that needs review.

The desktop browses registered takes by song passage or opens a take by ID. It shows the arrangement and saved reviews for the selected audio revision. A producer can import a completed repair under any existing revision of that take, audition the supplied joins, and review the full repaired mix. Each assessment stays with the exact recording the listener heard. [Review a registered take](../decisions/0013-offline-desktop-take-review.md#review-a-registered-take) · [Record a repair](../decisions/0013-offline-desktop-take-review.md#record-a-repair)

## Supply and plan the source passage

In the planned workflow, the producer selects NASB 1995, ESV 2016, or LSB, enters a Scripture reference, and pastes the whole source passage into one field. The producer obtains any permissions needed for their intended use. The selected edition records which text the producer supplied.

The workbench validates the reference offline using one shared index of standard book, chapter, and verse numbering. It reads chapter and verse markers in the paste, preserves the wording and punctuation, and checks that each expected verse appears exactly once in order. For `Titus`, the producer sees **Titus 1:1–3:15 · 46 verses** when the whole book is present. If a marker is missing or ambiguous, the preview points to the part that needs correction before planning can continue.

The workspace saves the supplied text with the approved passage plan revision. The workbench gives the artist the exact text and source spans of each approved song passage, along with the producer’s creative direction. The arrangement links its lyric placements to those spans, so planning, arrangement, and review can trace the same words. [Passage planning decision](../decisions/0004-song-passages-and-creative-authority.md)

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
    G --> L
    L --> R[Compare and review full revision]
    R --> D{Review outcome}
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
| The pasted text cannot be mapped to the selected range | The missing or ambiguous markers, or missing, repeated, out-of-order, or out-of-range verse references to correct before previewing boundaries. |
| A pinned or terminal cut conflicts with the policy | The edition, offending position and constraints, with legal neighboring choices where available. The producer can revise the range, break or policy before generation. |
| The provider may have accepted a timed-out operation | A pending operation with its reservation. The workbench polls the known job, reconciles the request, or leaves it for human reconciliation. |
| A targeted check finds a questionable word | The actual mix or vocal evidence, revision, uncertainty and a playable phrase when timing is available. Approximate and inferred locations are identified. |
| A local cut or regenerated phrase is rendered | A new revision of the same take. Listen to the phrase, both joins where applicable, and the complete mix before scoring it under the producer rubric. |
| A repair, attempt, spend or storage limit prevents more work | The current eligible shortlist and the reason work stopped. A shortage of eligible recordings yields a shorter list. |
| The producer chooses a keeper | Save the ordered finalist list and chosen revision. Export the selected WAV and retain its arrangement, review and rubric revision. A new comparison can show different finalists while the saved keeper still identifies the producer’s choice. |

Reserve before **every billable step** in this flow, including artist proposals and listening. Stored observations drive this same workflow during offline acceptance. [Operation and recovery decision](../decisions/0002-replaceable-workflow-steps.md)

## Storage-aware production

Set the optional **Recording limit** in Passages. The workspace measures the encoded bytes of every saved audio revision, including repairs and takes that have no saved passage plan. It shows usage, remaining capacity or overage, and free space on the workspace disk. Open a saved source passage to see its plan revision's share of recording usage. [SQLite persistence](../decisions/0010-local-sqlite-persistence.md)

Open a take and choose **Import new take WAV…** to record another performance of its arrangement. The workspace checks the limit before reading the WAV. Usage must be strictly below a configured limit. An admitted take can push the workspace over the limit and still be saved. Any concurrent takes admitted while below the limit can finish. Repairs add to usage as audio revisions of an existing take and can be imported at the limit. The same admission decision belongs before submission when generation is wired. [Desktop import](../decisions/0013-offline-desktop-take-review.md#record-a-new-take)

The offline acceptance example sets the limit one byte above current usage, imports a performance, and sees the next request blocked. After reopening, the take, the limit, and the overage are visible. [Storage acceptance example](../../tests/acceptance/main/test_passages_home.py)

## Deletion and passage cleanup

These are planned workflows. In explicit deletion, the producer selects the production data to remove. The preview identifies dependent data, shared arrangements and affected saved selections. Confirm against the current workspace state before deletion. Remove audio with its audio revision. A retained take keeps the recordings and parent references that make up its revision history.

In passage cleanup, the producer starts from a saved keeper and chooses to keep either the keeper’s take or all takes in the saved finalist list. The saved selection supplies the retention set even when a newer comparison ranks other takes. The preview identifies the takes and any saved selections that removal affects, including the effect on the current saved shortlist when the producer keeps only the keeper’s take. Show the amount of recording data removed and the capacity made reusable. Request confirmation before committing.

Keeper-only cleanup must leave the exact keeper available for audition and export. A saved shortlist currently references each finalist’s rubric review, so removing one of those takes affects the saved list, even when the keeper’s recording survives. Define how a keeper-only selection replaces the affected shortlist when specifying the acceptance example. That change should be explicit in the preview and must not silently promote an older choice.

An offline acceptance example can keep the saved finalists while cleaning up a song passage, reopen the workspace, audition a retained finalist, choose it as keeper and export its exact WAV. It can verify that takes outside the saved list are removed even if one ranks higher in a newer comparison. [Roadmap](../roadmap.md#deletion-and-passage-cleanup) · [Saved finalist lists](../decisions/0010-local-sqlite-persistence.md)
