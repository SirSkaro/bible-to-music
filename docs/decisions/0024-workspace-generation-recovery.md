# ADR 0024 · Schedule generation recovery across the workspace

**Status.** Accepted for [4.6.6e](../roadmap.md#466e-enable-the-selected-provider). Installed for WaveSpeed in 4.6.6e.3 and exercised with controlled HTTP. Opening a workspace can start authenticated recovery before the producer opens a song.

## What does completion mean?

The producer usually commissions one or two songs at a time because each requires listening and judgment. A song should keep progressing while the producer arranges another one. Reopening a workspace should pick up eligible purchases without requiring the producer to visit every song.

The [generation commands](../../src/bible_music/app/generation/ports/inbound.py) already return useful results before the music arrives. Generate can report acceptance and the attempt used. Resume can report that the provider is still working. A later Resume can save the original, even in a different process. Each command returns a snapshot. The purchase survives in the [ledger](0002-replaceable-workflow-steps.md#generation-recovery).

**Decision.** Use synchronous application calls for individual steps. Give the application the policy for continuing recovery across a workspace. Let the driving adapter arrange execution and deliver updates. Keep provider timing constraints in the generation adapter. No worker needs to wait between observations.

## Who decides what runs next?

| Responsibility | Decision |
| --- | --- |
| Application | Identify outstanding operations across the workspace through a focused storage read. Decide which can advance automatically, which need attention and when to check again. Recheck saved progress before acting. Reuse the [recovery-only capabilities](0023-generation-authority-and-evidence.md#offers-history-and-recovery). |
| Generation adapter | Translate provider responses into evidence and timing guidance. Enforce provider limits on every route to a status read, including manual Resume and reacquiring a media link. |
| Desktop | Start observation when the workspace opens. Wake it after submission and when a check is due. Run blocking work off the GUI thread. Refresh affected views after commit and stop scheduling on workspace close. |
| Storage adapter | Find outstanding operations without loading the entire production history into the desktop. Preserve committed evidence and any timing constraints that must survive reopening. |

**4.6.6e.2 · Implemented offline.** The [workspace driver](../../src/bible_music/desktop_adapter/workspace_recovery.py) sets one single-shot timer on opening, on submission and after manual Resume. The [application query](../../src/bible_music/app/generation/recovery.py) returns due requests in deadline order and the earliest future deadline in Unix milliseconds. Qt accounts for time spent delivering the result, bounds the delay to the timer’s range and checks again on wake-up. No eligible work leaves the timer idle. A wake-up during discovery invalidates that snapshot. A completed check triggers fresh discovery.

For a request to be due at time `t`, it must be outstanding, have a job ID, have an installed automatic recovery route and have a saved check time `d ≤ t`. The next wake-up is the minimum of the strictly future deadlines, rounded up. A missing deadline means paused. The [composition root](../../src/bible_music/main/desktop.py) enables observation for WaveSpeed only when the service specifies zero read cost. The [installed assumption](../wavespeed-o2-research.md#installed-desktop) draws on pricing documentation and the observed wallet after one purchase. A positive or unknown cost disables automatic observation. A price for a finite number of reads cannot authorize unlimited polling. Manual recovery remains a separate capability.

**Two different guards.** The application reloads progress and rechecks eligibility before a scheduled step. The provider’s durable claim enforces frequency across restarts. The desktop holds the pair `(run_id, operation_id)` through registration, even if a download outlasts the claim. An overlapping Resume reports that recovery is already in progress. A manual check occupies its key too. This exclusion belongs to one open workspace window. Independent processes share the durable claim and idempotent registration, but can overlap on a long transfer.

**Two automatic workers.** One slow song leaves room for another. A third due job waits for a slot. A [controlled two-song example](../../tests/acceptance/main/test_wavespeed_generation.py) stalls the first download past its deadline, finishes the second and closes during the first. Reopening retrieves only the first and updates its open take browser. [Component examples](../../tests/component/desktop_adapter/test_workspace_recovery.py) cover saturation, the same operation ID in different runs, stale snapshots and closing during discovery. Manual Resume still uses the editor’s foreground worker.

**Outstanding, manually recoverable and due for automatic recovery are different questions.** For example, an accepted job under backoff remains outstanding. A missing credential can require the producer’s attention. A lost reply without a usable job ID can leave a hold while offering no safe automatic lookup. Never submit, spend beyond admitted authority or poll solely for settlement during recovery.

Keep workspace observation independent of the editor’s busy state and selection. A producer can leave a song while its recording is being retrieved. Deliver committed changes through the [desktop’s reactive presentation](0018-reactive-desktop-presenters.md) and reissue affected queries. A late update must preserve edits and the current approval. Closing a window disposes its subscriptions. Closing the workspace stops future checks and safely finishes or releases in-flight work. Neither action cancels a purchase. Rebuild the schedule from saved state on reopening.

## Timing and intervention

**4.6.6e.1 · Implemented offline.** A [WaveSpeed recovery](../../src/bible_music/generation_adapter/wavespeed_generation.py) opens current access and claims a two-second interval for the saved operation before checking the prediction. A fresh client renewing a media link must claim the same interval. An early Resume returns immediately with a wait message. A completed prediction can supply its link to the current retrieval immediately. The link stays in memory for this attempt.

| Observation | What a later caller can do |
| --- | --- |
| Still processing | Check again two seconds after the response. A successful processing observation resets the consecutive failure count. |
| Dropped connection, HTTP 429, 500, 502, 503 or 504 | Wait 2, 4, 8, 16, then 30 seconds for successive failures. Honor a later `Retry-After` in seconds or HTTP date form. |
| Interrupted download or media HTTP 403 or 404 | Keep the identified result. Back off before asking for a fresh link. Receiving a link alone cannot reset repeated download failures. |
| Missing access, status HTTP 401 or 404, conflicting identity or invalid audio | Pause automatic checks. The producer can still try Resume after addressing the problem. |
| Matching prediction explicitly deleted | End delivery under [ADR 0023](0023-generation-authority-and-evidence.md#evidence-transitions). Preserve saved takes and spending. |

The [application ports](../../src/bible_music/app/generation/ports/outbound.py) separate updating timing from reading it. Given outstanding work with a safe recovery route, `next_automatic_check` returns the earliest Unix timestamp, zero for no delay, or `None` for attention. The [ledger](0010-local-sqlite-persistence.md#offline-generation) commits a claim before I/O and never shortens its deadline. Wall time survives restart and assumes a correctly set system clock. No sleep, timer or HTTP interpretation belongs in the domain.

**Local failures.** A registration failure pauses automatic checks in SQLite without changing the deadline, failure count or pending result. Free disk space and use Resume. If the storage failure prevents writing even the pause, the driver skips the failed operation for this session until manual intervention. Other jobs can continue. A failed schedule read reports the error and waits for another wake-up. A workspace close stops the timer and drains running calls before the window closes. There is no remote cancellation.

**Presentation.** The [editor](../../src/bible_music/desktop_adapter/arrangement_presenter.py) refreshes a changed request from the current approval’s local inspection. An update during inspection requires another read. Preserve an inspected preview only while the offer stays identical. A draft has no active approval to refresh. Recording usage and the open take catalog can still update. [Review refresh](../../src/bible_music/desktop_adapter/take_review_presenter.py) leaves playback and selection alone and coalesces arrivals while the review worker is occupied.

## When to reconsider synchronous ports

An awaitable still yields one result per call. An application promise to keep reporting changes over time would introduce a separate contract for observation, including initial state, ordering, failure, cancellation and resubscription. RxPY can deliver updates within the desktop. A subscription alone cannot discover a purchase made in a previous process.

Revisit the choice if a second driver duplicates recovery policy, consumers need progress during a single step, a slow transfer starves another song, or tests require real waits, fragile callback ordering or extensive thread coordination. If only refresh is duplicated, first consider [notifications after commit](../production-opportunities.md#conversational-production-and-reactive-updates).

### Design checkpoint · 4.6.6e.2

**Keep synchronous steps and desktop observation.** In a disposable copy, an application-owned stream gave the driver a subscription for progress, errors and completion. The subscription owned scheduling and exclusion. The driver provided timer, worker and delivery callbacks, retaining RxPY at the desktop boundary. The same 15 [desktop scenarios](../../tests/acceptance/main/test_wavespeed_generation.py) and 11 [driver examples](../../tests/component/desktop_adapter/test_workspace_recovery.py) passed with both designs. These are controlled observations, with virtual provider time and bounded waits for Qt events.

| Question | Desktop observation | Application-owned subscription experiment |
| --- | --- | --- |
| Who chooses due work and checks authority? | Application | Same application policy |
| What happens during a slow transfer? | Another worker can finish another song. | Same. A subscription needs an execution mechanism. |
| What does close require? | Stop the timer, finish running steps, discard late presentation updates. | Same, plus a contract for draining the subscription. |
| What could a second driver reuse? | Discovery, deadlines, eligibility and recovery. | Also the coordination of concurrent checks and wake-ups. |
| What changed in the tests? | Virtual clock, controlled exchanges and a Qt event loop for desktop behavior. | Same scenarios and fixtures. The scheduling state could also be exercised with a headless callback driver. |

A single driver currently owns the coordination. Moving it into the application added a callback interface and subscription lifetime without removing a desktop responsibility or simplifying the examples. Both designs required durable discovery after restart. Retain one path and revisit the experiment when a second driver actually needs continuous observation. A new subscriber must also define initial state, event ordering, resubscription and ownership of in-flight work.
