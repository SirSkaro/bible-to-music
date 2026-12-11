# Producing a song passage

The producer can enter at planning with a source passage or at review with a take and its arrangement already registered in the workspace. Each generated performance has its own take identity. A repair changes the audio revision that needs review.

The desktop browses registered takes by song passage or opens a take by ID. It shows the arrangement and saved reviews for the selected audio revision. A producer can import a completed repair under any existing revision of that take, audition the supplied joins, and review the full repaired mix. Each assessment stays with the exact recording the listener heard. [Review a registered take](../decisions/0013-offline-desktop-take-review.md#review-a-registered-take) · [Record a repair](../decisions/0013-offline-desktop-take-review.md#record-a-repair)

```mermaid
flowchart TD
    P[Validate passage plan] --> A[Approve arrangement]
    A --> B{Budget and attempts available?}
    B -->|Yes| G[Generate take]
    B -->|No| F[Rank eligible recordings]
    I[Open registered take] --> L[Listen blind]
    G --> L
    L --> R[Compare and review full revision]
    R --> D{Review outcome}
    D -->|Eligible| F
    D -->|Repair within allowance| E[Render new revision]
    E --> L
    D -->|Try another performance| B
    D -->|Change delegated treatment| A
    D -->|Stop| F
    F --> K[Audition and choose keeper]
```

| Decision | What the producer sees |
| --- | --- |
| A pinned or terminal cut conflicts with the policy | The edition, offending position and constraints, with legal neighboring choices where available. The producer can revise the range, break or policy before generation. |
| The provider may have accepted a timed-out operation | A pending operation with its reservation. The workbench polls the known job, reconciles the request, or leaves it for human reconciliation. |
| A targeted check finds a questionable word | The actual mix or vocal evidence, revision, uncertainty and a playable phrase when timing is available. Approximate and inferred locations are identified. |
| A local cut or regenerated phrase is rendered | A new revision of the same take. Listen to the phrase, both joins where applicable, and the complete mix before scoring it under the producer rubric. |
| A repair, attempt or spend limit is reached | The current eligible shortlist and the reason work stopped. A shortage of eligible recordings yields a shorter list. |
| The producer chooses a keeper | Save the ordered finalist list and chosen revision. Export the selected WAV and retain its arrangement, review and rubric revision. A new comparison can show different finalists while the saved keeper still identifies the producer’s choice. |

Reserve before **every billable step** in this flow, including artist proposals and listening. Stored observations drive this same workflow during offline acceptance. [Operation and recovery decision](../decisions/0002-replaceable-workflow-steps.md)
