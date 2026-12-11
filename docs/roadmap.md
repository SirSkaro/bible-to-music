# Bible Music feature roadmap

## Available today

The desktop workbench opens a registered take by ID from SQLite. A deliberate review uses local Whisper large-v2 on CPU. The blind listener receives the verified WAV and a neutral ID, and the app compares the observed words with the arranged placements. It reports uniquely located omissions, substitutions, and unplanned lyrics. An inconclusive review can still show clear findings and the arranged and heard lyrics for each unresolved difference that can be located. [Try the offline review screen](../README.md#try-the-offline-take-review-screen)

Passage-boundary preview is also available through the application layer. It validates proposed and pinned cuts, including the final endpoint. [Passage planning decision and examples](decisions/0004-song-passages-and-creative-authority.md)

The workspace database holds recordings with their takes and reviews. New recordings use lossless WavPack in SQLite. The workbench can reopen and audition an exact WAV after the closed database moves and export it from a saved review. [Workspace audio](decisions/0013-offline-desktop-take-review.md#workspace-audio) · [Lossless storage](decisions/0017-lossless-wavpack-storage.md)

The workbench browses registered takes by song passage and shows the arrangement and review history for the selected take's audio revision. Every review has a UTC creation date, and the newest reviews appear first. Opening a review restores its findings in performance order. The producer can select a finding and play its audition window on the exact WAV when the evidence supports a time interval. Findings with unavailable timing remain visible. [Desktop review](decisions/0013-offline-desktop-take-review.md#review-a-registered-take)

Take review accounts for intentional echoes and two arranged parts that overlap. It preserves each part’s word order, identifies the vocal part when supported, and shows possible parts when the full mix leaves attribution unclear.[^overlap-review] [Desktop review](decisions/0013-offline-desktop-take-review.md#review-a-registered-take)

The producer can import a repaired WAV as a new audio revision of the same take. Any existing revision of that take can be the parent. The workbench stores the complete recording, lets the producer audition supplied edit joins, and reviews the full mix under its own revision. The producer can switch back to any earlier revision and reopen its review. [Record a repair](decisions/0013-offline-desktop-take-review.md#record-a-repair)

The producer can review recordings under a versioned rubric, compare and audition the strongest eligible revisions for a song passage, and choose a keeper. The workspace preserves the chosen audio revision and the list the producer auditioned. The workbench can reopen and export that exact WAV after a repair changes the current rankings. [Choose and export a keeper](decisions/0013-offline-desktop-take-review.md#choose-and-export-a-keeper)

[^overlap-review]: If ambiguous overlaps become a recurring problem, consider a producer-requested second opinion. An LLM could reassess the finding against the arrangement and available evidence. A separate vocal isolation pass could supply new evidence for reviewing each part individually.

## Follow-on slices

| Stage | Producer outcome |
| --- | --- |
| Track and limit storage | Show workspace storage used, remaining capacity under the producer’s limit, and usage by passage plan. Estimate the space needed for generation and repairs, including temporary files. Check the workspace limit and available disk space before starting work, and explain when storage prevents it. |
| Delete production data | Preview the arrangements, takes, audio revisions, reviews, and keeper selections affected by deleting a passage plan or selected take. Show how much space the deletion would reclaim, preserve audio revisions still needed by other retained records, and require the producer to confirm the deletion. |

Add targeted listening when there are labeled pronunciation or other rubric examples to judge it against. Passage planning, arrangement, and generation are a parallel track for producing new songs. [Production workflow](workflows/production.md)

## Produce songs from a brief

The user can ask for a source passage in a specific translation with a single chorus at the end or a repeated chorus. The automated producer preserves those choices and handles the decisions the user delegates, such as song boundaries, genre, and the generation prompt. It validates the passage plan and arrangements, generates takes, and reviews each candidate on its exact audio revision. It can repair a take or try another performance within the run's spend and attempt limits and the workspace storage limit.

The completed run presents eligible finalists for each song passage. The user can audition them, choose a keeper, and export the exact WAV. If a limit is reached, the run returns the eligible finalists it has and explains why it stopped. [Creative authority](decisions/0004-song-passages-and-creative-authority.md) · [Production workflow](workflows/production.md)
