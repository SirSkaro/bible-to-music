# ADR 0021 · Supply artist strategies through dedicated application ports

**Status.** Accepted for [cycle 2](../roadmap.md#2-artist-proposed-song-boundaries). The [offline boundary artist](../../src/bible_music/artist_adapter/boundaries.py) implements the first strategy. [Source dependencies](../architecture.drawio)

## Context

The passage plan can establish where a song may end. Choosing which of those places best preserves a train of thought is a different decision. A heuristic, a semantic model and a human-authored example can choose different cuts under exactly the same rules. Changing that choice should leave Scripture mapping, producer authority, approval and persistence intact.

The [arrangement artist](../../src/bible_music/app/arranging/ports/outbound.py) works on one approved song passage. The song boundary artist works on the whole selected source before an approved partition exists. A provider may perform both roles. The inputs, results and guarantees belong to different callers. [Dedicated business contracts](0020-dedicated-business-contracts.md)

## Decision

Put the first boundary artist in a top-level `bible_music.artist_adapter` package. Use Strategy through an application-owned protocol and constructor injection. The composition root in `main` supplies the implementation. Keep the deterministic offline strategy available when other artists arrive. It works without credentials or charges and provides a repeatable baseline.

| Owner | Responsibility |
| --- | --- |
| `domain` | Map the source and apply one song boundary policy. The passage plan combines pins and cuts, reports conflicts, constructs contiguous ranges and validates the approved partition. |
| `app.passage_planning` | Own the `SongBoundaryArtist` outbound port. Resolve the producer’s selection, establish legal choices, request a proposal only on explicit delegation and return an immutable preview. |
| `app.arranging` | Keep the separate `ArrangementArtist` port for treatment and placements under a producer brief. The arrangement validates the result against the approved song and directions. |
| `artist_adapter` | Choose among open positions. Keep heuristics, model instructions, SDKs and response translation with the strategies that use them. |
| `desktop_adapter` | Let the producer distinguish, inspect and revise pinned and proposed cuts. Call the application through inbound ports. |
| `main` | Wire the chosen artist into the use case. The application and domain have no dependency on a concrete artist package. |

The two ports provide interface segregation. A new boundary strategy can use discourse structure without taking a dependency on arrangement briefs. A change to permitted endings belongs in the domain and reaches manual planning and every artist through the same list of legal choices. The protocol itself is sufficient for substitution. Introduce a strategy registry or selection UI only if a producer need emerges.

### Vocal preference during request preparation

[Cycle 4.6.3](../roadmap.md#463-prepare-a-mureka-request) uses a separate [VocalArtist](../../src/bible_music/app/generation/ports/outbound.py) port for a request-level lead preference. The [offline vocal artist](../../src/bible_music/artist_adapter/vocals.py) reads the approved song. It has no authority to change its words, prompt or voice assignments. Direct Mureka and fal receive the artist through that port. Neither adapter imports the other.

[WaveSpeed O2](../../src/bible_music/generation_adapter/wavespeed.py) uses the same [section renderer](../../src/bible_music/generation_adapter/o2.py) but offers no independent vocal preference. Leave that field absent. Preserve a singer described in the approved prompt and reject unsupported line assignments. Speech also needs no vocal artist. The generator determines which controls it can honor.

Automatic inspection requires a local, repeatable, side-effect-free strategy. A future paid or nondeterministic choice needs its own authority and a saved decision before reuse. Reopening a song must never silently commission new artist work.

## Proposal contract

1. Resolve the numbered paste through the final verse. Preserve the true verse-ending facts when selecting a partial source. A missing endpoint selection, invalid source, conflicting pin or illegal final endpoint stops the request before artist work. Return the [available edits](0019-actionable-source-endpoints.md).
2. Give the artist the **whole selected source** in order, with mapped words, verse references, word positions, fixed pins and eligible internal positions still open. The artist can see the flow across a pin. Exclude words beyond the selected endpoint, even when mapping required the full final verse.
3. The artist returns additional cut positions in the same coordinate system. An empty proposal is meaningful. A position already pinned remains a single pinned cut. The artist has no operation to change the source, relax policy, remove a pin, rewrite words or save a plan.
4. Run the combined positions through the same [passage plan preview](../../src/bible_music/domain/passage_plan.py) used for manual choices. Surface an illegal proposal with its position, context where available and legal alternatives. Never silently discard or move an offending cut. Distinguish a failed request from a successful proposal of zero additional cuts.
5. The producer can revise and preview the result. Save revalidates the exact inspected selection, policy, pins and cuts. Saving never calls the artist. The approved ranges and pins already have a [storage representation](../../src/bible_music/storage_adapter/passages.py).

Use primitives and domain values at the outbound port. Keep the provider’s transport types and the application’s views out of its signature. [Port contracts](0011-port-contracts.md)

## Effects and consequences

Keep manual preview, asking for a proposal and saving the plan distinct at the inbound boundary. Zero pins can mean either “keep one song” or “choose all the cuts.” Choose the request type by its [observable effects](0007-command-query-separation.md). A repeatable offline computation that leaves state untouched qualifies as a query. Replacing an approvable session proposal or initiating external work requires a command. A paid strategy must never turn an ordinary preview into a charge. Introduce [operation identity, reservation and reconciliation](0002-replaceable-workflow-steps.md) before enabling any billable artist.

The extra adapter costs a package, wiring and verification. It lets the producer keep using a local artist while more expensive strategies are evaluated against the same choices. Keep the existing [offline arrangement artist](../../src/bible_music/domain/offline_artist.py) in place for this feature. Revisit its location separately when changing that implementation, keeping fixed choices and arrangement validity in the domain.

## Offline implementation

[ProposeSongBoundariesQuery](../../src/bible_music/app/passage_planning/queries.py) requests a pure computation. Only the [desktop presenter](../../src/bible_music/desktop_adapter/passage_presenter.py) retains the editable result. The [use case](../../src/bible_music/app/passage_planning/preview_passage.py) skips the artist when every legal position is already pinned. Otherwise it supplies mapped words in order. Position `n` follows the nth word. The [first strategy](../roadmap.md#how-the-offline-artist-chooses) uses those words’ ending facts and has no dependencies on the parser, Qt, storage or the arrangement artist.

## Verification

- Use recorded proposals to exercise the application with real passage plan rules. Check exactly what the artist receives, when it is never called and how an invalid response differs from a failed call.
- Run shared consumer examples against each strategy. Check the same position semantics, preservation of fixed choices and failure behavior. Different artists can legitimately choose different cuts. Evaluate [creative quality](../creative-principles.md) separately.
- Exercise the offline heuristic on representative passages and verify approval, restart and arrangement through the desktop. Keep deterministic tests independent of a live model.
- Add the package to the layer and adapter independence checks in [Import Linter](../../pyproject.toml), cover its own behavior in its package tests and update **Source dependencies** in the [architecture diagram](../architecture.drawio) against actual imports. [Modular monolith](0001-python-modular-monolith.md)
