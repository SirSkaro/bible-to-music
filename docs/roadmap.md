# Bible Music feature roadmap

## Available today

The desktop workbench opens a registered take by ID from SQLite. A deliberate review uses local Whisper large-v2 on CPU. The blind listener receives the verified WAV and a neutral ID, and the app compares the observed words with the arranged placements. It reports uniquely located omissions, substitutions, and unplanned lyrics. An inconclusive review can still show clear findings and the arranged and heard lyrics for each unresolved difference that can be located. [Try the offline review screen](../README.md#try-the-offline-take-review-screen)

### Passages home

The desktop opens to saved source passages ordered by production activity. Each entry shows the Scripture reference, translation and edition, and progress such as **Keepers selected · 1 of 2**. Open a source passage to see its song passages, then browse takes and reopen reviews or the saved keeper. **Existing takes** provides access to takes without a matching saved plan.

**New passage** resolves a Scripture range against the bundled offline World English Bible Classic edition. The producer can preview and pin cuts, see conflicts at the pinned cuts or final source endpoint, and save a valid plan to the workspace. [Passage planning decision and examples](decisions/0004-song-passages-and-creative-authority.md)

### Offline take review

The workspace database holds recordings with their takes and reviews. New recordings use lossless WavPack in SQLite. The workbench can reopen and audition an exact WAV after the closed database moves and export it from a saved review. [Workspace audio](decisions/0013-offline-desktop-take-review.md#workspace-audio) · [Lossless storage](decisions/0017-lossless-wavpack-storage.md)

The workbench browses registered takes by song passage and shows the arrangement and review history for the selected take's audio revision. Every review has a UTC creation date, and the newest reviews appear first. Opening a review restores its findings in performance order. The producer can select a finding and play its audition window on the exact WAV when the evidence supports a time interval. Findings with unavailable timing remain visible. [Desktop review](decisions/0013-offline-desktop-take-review.md#review-a-registered-take)

Take review accounts for intentional echoes and two arranged parts that overlap. It preserves each part’s word order, identifies the vocal part when supported, and shows possible parts when the full mix leaves attribution unclear.[^overlap-review] [Desktop review](decisions/0013-offline-desktop-take-review.md#review-a-registered-take)

The producer can import a repaired WAV as a new audio revision of the same take. Any existing revision of that take can be the parent. The workbench stores the complete recording, lets the producer audition supplied edit joins, and reviews the full mix under its own revision. The producer can switch back to any earlier revision and reopen its review. [Record a repair](decisions/0013-offline-desktop-take-review.md#record-a-repair)

The producer can review recordings under a versioned rubric, compare and audition the strongest eligible revisions for a song passage, and choose a keeper. The workspace preserves the chosen audio revision and the list the producer auditioned. The workbench can reopen and export that exact WAV after a repair changes the current rankings. [Choose and export a keeper](decisions/0013-offline-desktop-take-review.md#choose-and-export-a-keeper)

[^overlap-review]: If ambiguous overlaps become a recurring problem, consider a producer-requested second opinion. An LLM could reassess the finding against the arrangement and available evidence. A separate vocal isolation pass could supply new evidence for reviewing each part individually.

## Follow-on slices

| Stage | Producer outcome |
| --- | --- |
| Producer-supplied Scripture | Choose NASB 1995, ESV 2016, or LSB and enter a reference. The workbench validates the reference offline using one shared index of standard book, chapter, and verse numbering. The producer supplies the selected passage verse by verse, and the artist creates an arrangement for each approved song passage. This replaces the bundled Bible text. [Production workflow](workflows/production.md#supply-and-plan-the-source-passage) |
| Storage-aware production | Show managed recording usage and reservations by workspace and passage plan, remaining capacity under the producer’s workspace limit, and available disk space. Check estimated capacity before generation or repair and retain completed work that exceeds its estimate. |
| Delete production data | Let the producer explicitly delete data they made, including a selected take or a passage plan. Preview dependent arrangements, takes, audio revisions, reviews and saved finalist lists. Show the space the operation would make reusable and require confirmation. |
| Clean up a song passage | After choosing a keeper, preview removing the other takes for that song passage. The producer can retain the keeper’s take alone or every take in the saved finalist list. Keep the retained takes’ complete revision histories so the producer can revisit the choice. |

### Storage-aware production

The workspace limit governs admission to new work. Estimated storage includes the recordings an operation may return and the temporary files it needs. Reserve estimated capacity across outstanding operations so two requests cannot both assume the same headroom. Show the producer how much capacity is in use, reserved, or available before they start work. Disk headroom is a separate measure because the filesystem must accommodate database writes and scratch files while the operation runs.

An admitted operation can produce a larger recording than estimated. Save the completed recording when disk space allows, account for its actual encoded size, release its reservation, and show any overage. Pause new work that needs storage until the producer frees space or raises the limit. If the recording cannot be saved, keep the operation and any known provider result reference visible for recovery. Resume retrieval under the original operation where the provider supports it. Retrying a save must not submit another paid request. [Production and recovery workflow](workflows/production.md#storage-aware-production)

### Deletion and passage cleanup

Explicit deletion starts with data the producer selects. Audio belongs to its audio revision. Deleting a take includes its recordings and revision history, and the preview explains the effects on reviews and saved selections. The producer can deliberately delete a keeper through this workflow. A take shared by a retained selection, or an arrangement shared by a retained take, must be accounted for before deletion proceeds.

Passage cleanup starts with a retention choice for one song passage. **Keep the keeper’s take** retains that take and all of its audio revisions. **Keep the saved finalists’ takes** also retains the other takes in the saved finalist list, even if the live ranking has since changed. Preview which takes, reviews and saved selections would be affected and how much recording storage would be freed. After reopening the workspace, the producer can audition a retained finalist, switch keepers, and export the exact chosen WAV. [Production workflow](workflows/production.md#deletion-and-passage-cleanup)

Add targeted listening when there are labeled pronunciation or other rubric examples to judge it against. Passage planning, arrangement, and generation are a parallel track for producing new songs. [Production workflow](workflows/production.md)

## Produce songs from a brief

The user can ask for a source passage in a specific translation with a single chorus at the end or a repeated chorus. The automated producer preserves those choices and handles the decisions the user delegates, such as song boundaries, genre, and the generation prompt. It validates the passage plan and arrangements, generates takes, and reviews each candidate on its exact audio revision. Before starting another performance or repair, it checks the applicable spend, attempt, and storage limits.

The completed run presents eligible finalists for each song passage. The user can audition them, choose a keeper, and export the exact WAV. If a limit is reached, the run returns the eligible finalists it has and explains why it stopped. [Creative authority](decisions/0004-song-passages-and-creative-authority.md) · [Production workflow](workflows/production.md)
