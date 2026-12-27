# ADR 0024 · Schedule generation recovery across the workspace

**Status.** Accepted for [4.6.6e](../roadmap.md#466e-enable-the-selected-provider). Automatic recovery is planned. The current desktop examples use manual Resume.

## What does completion mean?

The producer usually commissions one or two songs at a time because each requires listening and judgment. A song should keep progressing while the producer arranges another one. Reopening a workspace should pick up eligible purchases without requiring the producer to visit every song.

The [generation commands](../../src/bible_music/app/generation/ports/inbound.py) already return useful results before the music arrives. Generate can report acceptance and the attempt used. Resume can report that the provider is still working. A later Resume can save the original, even in a different process. Each command returns a snapshot. The purchase survives in the [ledger](0002-replaceable-workflow-steps.md#generation-recovery).

**Decision.** Start with synchronous application calls for individual steps. Give the application the policy for continuing recovery across a workspace. Let the driving adapter arrange execution and deliver updates. Keep provider timing constraints in the generation adapter. No worker needs to wait between observations.

## Who decides what runs next?

| Responsibility | Decision |
| --- | --- |
| Application | Identify outstanding operations across the workspace through a focused storage read. Decide which can advance automatically, which need attention and when to check again. Recheck saved progress before acting. Reuse the [recovery-only capabilities](0023-generation-authority-and-evidence.md#offers-history-and-recovery). |
| Generation adapter | Translate provider responses into evidence and timing guidance. Enforce provider limits on every route to a status read, including manual Resume and reacquiring a media link. |
| Desktop | Start observation when the workspace opens. Wake it after submission and when a check is due. Run blocking work off the GUI thread. Refresh affected views after commit and stop scheduling on workspace close. |
| Storage adapter | Find outstanding operations without loading the entire production history into the desktop. Preserve committed evidence and any timing constraints that must survive reopening. |

Try one workspace timer for the earliest eligible check. Let the application select a due operation and report the next wake-up. A new purchase can move that time earlier. No eligible work means the timer can be idle. A wake-up can be stale, so route manual and automatic recovery through the same checks and avoid overlapping reads for the same operation. Test fairness with two songs and a slow download before choosing a concurrency limit.

**Outstanding, manually recoverable and due for automatic recovery are different questions.** For example, an accepted job under backoff remains outstanding. A missing credential can require the producer’s attention. A lost reply without a usable job ID can leave a hold while offering no safe automatic lookup. Never submit, spend beyond admitted authority or poll solely for settlement during recovery.

Keep workspace observation independent of the editor’s busy state and selection. A producer can leave a song while its recording is being retrieved. Deliver committed changes through the [desktop’s reactive presentation](0018-reactive-desktop-presenters.md) and reissue affected queries. A late update must preserve edits and the current approval. Closing a window disposes its subscriptions. Closing the workspace stops future checks and safely finishes or releases in-flight work. Neither action cancels a purchase. Rebuild the schedule from saved state on reopening.

## When to reconsider synchronous ports

An awaitable still yields one result per call. An application promise to keep reporting changes over time would introduce a separate contract for observation, including initial state, ordering, failure, cancellation and resubscription. RxPY can deliver updates within the desktop. A subscription alone cannot discover a purchase made in a previous process.

Revisit the choice if a second driver duplicates recovery policy, consumers need progress during a single step, a slow transfer starves another song, or tests require real waits, fragile callback ordering or extensive thread coordination. If only refresh is duplicated, first consider [notifications after commit](../production-opportunities.md#conversational-production-and-reactive-updates).

**Comparison experiment.** After the synchronous example works, keep the same application policy, controlled provider exchanges and virtual clock. Prototype the smallest async alternative that addresses the observed difficulty. Try an awaitable for concurrent I/O or an application-owned stream for ongoing observations. Exercise two songs, navigation, manual Resume during backoff, close during retrieval and reopening with one saved take. Compare policy duplicated in drivers, responsiveness, cancellation behavior, test setup and determinism. Record the trade-off and keep one production path. Neither design may lose evidence or repeat a purchase.
