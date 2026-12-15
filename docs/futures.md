# Bible Music futures roadmap

**Start with [F1](#f1-audit-domain-invariants).** The [offline arrangement feature](roadmap.md#1-creative-direction-and-arrangement) is working. This round improves the design of the workbench people can use today. Resume [artist-proposed song boundaries](roadmap.md#2-artist-proposed-song-boundaries) after this round. No new producer actions, provider integrations or paid calls are needed.

| Cycle | Design question | Priority | Status |
| --- | --- | --- | --- |
| [F1](#f1-audit-domain-invariants) | Which states exist only to accommodate SQLite or test fixtures? | High | Next |
| [F2](#f2-unify-lyric-tokenization) | What counts as one word on both sides of a review? | High | Defect reproduced |
| [F3](#f3-clarify-arrangement-responsibilities) | Who validates the lyric sequence and the musical form? | High | Planned |
| [F4](#f4-own-the-preview-lifecycle) | When can the producer still approve a preview? | High | Inconsistency reproduced |
| [F5](#f5-resolve-fixed-choices-once) | Which decisions has the producer already made? | Medium | Planned |
| [F6](#f6-strengthen-approval-contracts) | What does every arrangement at the approval boundary guarantee? | Medium | Depends on F1 |
| [F7](#f7-extract-arrangement-presentation) | Which display decisions need Qt? | Medium | Follows F4 |
| [F8](#f8-improve-test-vocabulary-and-cost) | Where is the cheapest convincing evidence for each rule? | Medium | Throughout |
| [F9](#f9-simplify-workspace-initialization) | How do we create and reopen the current workspace safely? | Medium | After model decisions |

## Working agreement

> There is currently no production data requiring backward compatibility. Design the domain around valid business states. Allow breaking persistence changes where they materially improve the design.

The [SQLite policy](decisions/0010-local-sqlite-persistence.md#development-schema-policy) replaces the requirement for progressive migrations. A fresh development database is acceptable. Keep the ability to save, close and reopen a compatible workspace with its recordings intact. Use temporary databases for verification. No automatic deletion or conversion of existing files is needed.

Work in table order. When a domain change affects storage, update the mapping, constraints and fixtures in the same change. F9 covers the remaining initialization and packaging work. If F1 already settles F6, record the evidence and close it. Treat proposed types below as design options. A simpler model that enforces the rule is a good outcome.

Preserve the boundaries that held up in review. The application owns the [artist port](../src/bible_music/app/arranging/ports/outbound.py). The composition root selects the offline artist. Preview, approval and retrieval have distinct contracts. Take lookup and approval retrieval share the same SQLite arrangement loader. Keep Scripture origin, permission for extra lyrics and musical placement separate.

Use the [futures skill](../.agents/skills/futures/SKILL.md) and [observed module dependencies](ground-truth/module-map.html) to trace each problem to its owner. Follow the [TDD skill](../.agents/skills/tdd/SKILL.md) for changed behavior. Preserve passing examples during refactoring. Check the [glossary](domain/ubiquitous-language.md), [domain model](domain/domain-model.drawio) and [architecture](architecture.drawio) against the resulting responsibilities. Update affected examples, diagrams and preview image when their meaning changes.

## F1. Audit domain invariants

Start with a blank database and ask of each optional field, **what real producer action or observation can leave this value absent?** Trace creation, reconstitution, callers, views, SQL and fixtures. Also look for sentinel values, permissive defaults, conditional validation, historical joins and fallback branches. Record a concrete example for each absence retained.

| Starting point | Evidence and decision to make |
| --- | --- |
| [Arrangement.treatment](../src/bible_music/domain/arrangement.py) | Earlier registrations had no producer brief. The [store](../src/bible_music/storage_adapter/arrangements.py) left joins approvals and can restore a treatmentless arrangement. Both the writer and preview mapper reject it. Try requiring a treatment for every arrangement, including seeded takes. A treatment describes the proposed performance. Approval is a separate decision. |
| [PassagePlan.approval](../src/bible_music/domain/passage_plan.py) | Both factories supply approval. The [preview use case](../src/bible_music/app/passage_planning/preview_passage.py) already calls `preview_source_passage`. [Domain tests](../tests/unit/domain/test_passage_plan.py) build incomplete plans to preview cuts. Check whether a preview value and a complete plan cover all real uses. |
| [AudioRevision.duration_ms](../src/bible_music/domain/take.py) | A repair requires positive duration. The [take store](../src/bible_music/storage_adapter/takes.py) reads duration from repair metadata. Trace original recording registration, playback and join validation. Decide whether duration is genuinely unknown for an original. Never fabricate a duration to satisfy a constructor. |
| Genuine absence | An original recording has no parent. A custom lyric has no Scripture position. A listener can lack timing. A finding can lack an audition window. A workspace can have no recording limit. An ineligible rubric judgment has no ranking score. Preserve these distinctions and check the other optional fields on their own merits. |

**Completion evidence.** [Creation and reconstitution](decisions/0016-explicit-aggregate-lifecycle.md) enforce the same invariants. Fixtures supply valid examples without special constructors, dummy business values or weakened validation. Demonstrate rejection of invalid states, round trips for valid ones and unchanged offline behavior from passage planning through review. Keep original takes seeded through fixtures and repairs attached to their existing take.

## F2. Unify lyric tokenization

The [arrangement](../src/bible_music/domain/arrangement.py) extracts words before case folding. The [Whisper adapter](../src/bible_music/listener_adapter/whisper.py) normalizes spelling first and uses its own regular expression. [Take review](../src/bible_music/domain/take_review.py) normalizes again for comparison. A canned model returning `İsa` from 1 to 2 seconds produced `i` and `sa` with no timings. The arrangement expected one word and the review was inconclusive.

Give the domain one definition of word boundaries and comparable spelling. Preserve original display text, placement, Scripture offsets and the lack of an offset for custom words. Leave interpretation of model timestamps with the adapter.

**Completion evidence.** Identical `İsa` matches as one word with approximate timing from 1000 to 2000 ms. Test curly and straight apostrophes, hyphens, an em dash, composed and decomposed accents, punctuation and multiple words from one model token. A single timestamp covering several words cannot establish individual times. Use [domain examples](../tests/unit/domain/test_creative_direction.py) and the [canned Whisper model](../tests/unit/listener_adapter/test_whisper.py). Preserve genuine omissions, substitutions and unresolved findings.

## F3. Clarify arrangement responsibilities

[Arrangement](../src/bible_music/domain/arrangement.py) validates coverage, repeats, echoes, vocal overlap, refrain permission and musical structure, then extracts expected words. Coverage and chorus discovery both stop at a custom refrain. The two equivalent loop mutations exposed repeated knowledge of the terminal placement rule.

Keep the aggregate root responsible for the validity of the whole performance. Explore an immutable **lyric sequence** for placements, coverage, origins and vocal relationships, and a **musical form** rule for the producer's chosen structure. Keep permission for extra words explicit. Localize the terminal refrain rule and avoid duplicating the existing [Structure](../src/bible_music/domain/creative_direction.py) vocabulary.

**Completion evidence.** The [arrangement](../tests/unit/domain/test_arrangement.py) and [creative direction](../tests/unit/domain/test_creative_direction.py) examples still locate the first missing word, distinguish exact repeats from subspan echoes, reject a verse echo presented as a chorus, preserve simultaneous voices and allow only the authorized refrain once at the end. Review still identifies each word's placement and origin.

## F4. Own the preview lifecycle

[ArrangementPreview](../src/bible_music/app/arranging/arranging.py) exposes a mutable pending arrangement. The [editor](../src/bible_music/desktop_adapter/arranging.py) clears its selection before saving. When a writer failed once, the application accepted the identical approval command a second time without another preview. The desktop had disabled approval.

Encapsulate the session transitions. Preserve the desktop's fresh-preview rule on save failure. Keep application authority over which exact proposal may be saved and presentation authority over what the producer can see and select.

| Event | Observable result |
| --- | --- |
| Successful preview | Only this proposal for this song passage and plan revision can be approved. |
| A replacement preview fails | The previous proposal cannot be approved. |
| Producer edits directions or switches songs | The editor discards the displayed proposal and disables approval. |
| Missing preview, stale ID or mismatched song | Reject the request before writing. |
| Save succeeds | Store exactly what was previewed once. A second approval fails. |
| Save fails or the plan disappears | Leave no partial approval. A fresh preview is required before trying again. |

**Completion evidence.** Add the fail-once writer example to the [use-case tests](../tests/unit/app/arranging/test_arranging.py). Verify the [desktop failure state](../tests/component/desktop_adapter/test_arranging.py) and [SQLite rollback](../tests/component/storage_adapter/test_arrangements.py) independently. A store can retry a rolled-back transaction without granting permission to reuse a stale producer command.

## F5. Resolve fixed choices once

[ProducerBrief](../src/bible_music/domain/creative_direction.py) parses fixed prompt directives during construction and again through the properties used by the [offline artist](../src/bible_music/domain/offline_artist.py) and treatment validation. Retain the original directions and derive the effective fixed choices once. Both consumers should use the same result. Consider an immutable value if it makes the distinction clearer.

**Completion evidence.** Test independent authority for structure, genre and prompt. Preserve every character of a fixed prompt. Only explicit `Genre:` and `Structure:` lines in a fixed prompt constrain those choices. Report conflicting fixed values before calling the artist. Check that guidance and latitude affect open choices and never grant permission for extra lyrics. Reopening an approval restores the original brief and chosen treatment.

## F6. Strengthen approval contracts

Follow the [artist proposal](../src/bible_music/domain/artist_proposal.py) through the [use cases](../src/bible_music/app/arranging/arranging.py), [ports](../src/bible_music/app/arranging/ports/outbound.py), [view mapper](../src/bible_music/app/arranging/mapping/arrangement.py) and [store](../src/bible_music/storage_adapter/arrangements.py). Today the mapper and writer both guard against missing treatment. Apply [dedicated business contracts](decisions/0020-dedicated-business-contracts.md) after F1. Introduce a separate approval value only if it expresses a guarantee the complete arrangement cannot supply.

**Completion evidence.** The artist supplies choices and placements. The producer's saved words and permissions remain authoritative. Preview writes nothing. Approval checks the saved passage and words atomically. Reopening an editor shows the latest approval for that exact song. A registered take still refers to the precise revision it performed after a later approval. Deleting takes preserves approvals and deleting the plan removes them.

## F7. Extract arrangement presentation

The [Qt editor](../src/bible_music/desktop_adapter/arranging.py) formats source ranges, repeats, echoes, overlaps and preview descriptions, restores directions and manages action availability. Follow the [desktop presenter decision](decisions/0018-reactive-desktop-presenters.md) and [take review example](../src/bible_music/desktop_adapter/take_review_presenter.py). Keep widget access and exact text extraction in Qt. Keep approval rules in F4's application session.

**Completion evidence.** Headless presenter tests cover one-based word and placement numbers, simultaneous voices, proposal and approval display, invalidation and recoverable errors. Qt tests cover binding, edits, switching songs and preservation of spaces, nonbreaking spaces and newlines. Verify import direction and keep the [desktop approval and restart scenarios](../tests/acceptance/main/test_passages_home.py) passing.

## F8. Improve test vocabulary and cost

Review tests alongside each change. Start with the [approval examples](../tests/unit/app/arranging/test_arranging.py) that copy IDs through encoding and decoding and the [Qt examples](../tests/component/desktop_adapter/test_arranging.py) that assert formatted text. Make equality across independently loaded values obvious. Name representative fixtures in producer language. Parameterize variations of one rule and separate unrelated reasons for failure.

**Completion evidence.** Exercise rules at the [lowest useful scope](decisions/0012-test-scope-and-quadrants.md). Keep saving and reopening together when the sequence proves durability. Review meaningful survivors against real regressions. Avoid assertions aimed solely at equivalent mutations. Compare test distribution and focused mutation timings with comparable cache conditions. For reference, the original editor run took about 52 seconds for 55 fresh mutants.

## F9. Simplify workspace initialization

The [initializer](../src/bible_music/storage_adapter/sqlite.py) reads eighteen numbered scripts, applies each pending script and advances `PRAGMA user_version`. Replace the upgrade sequence with one authoritative current schema packaged by [the storage adapter](../pyproject.toml). Preserve the `initialize_schema(connection)` entry point. Decide how to recognize a compatible workspace without replaying historical upgrades.

Inventory constraints, deferred foreign keys, indexes, triggers and write ordering before consolidation. Check the [initializer tests](../tests/component/storage_adapter/test_sqlite.py) and fixtures that assemble partial schemas in [take reviews](../tests/component/storage_adapter/test_take_reviews.py), [finalists](../tests/component/storage_adapter/test_finalists.py) and [recording storage](../tests/component/storage_adapter/test_recording_storage.py). Preserve the business behavior each historical test protects. Retire upgrade-only examples and stale packaging references.

**Completion evidence.** Verify fresh initialization, rollback on failure, safe repeated initialization, rejection of incompatible files without destructive writes and reopening through a new desktop composition. Exercise activity ordering, take and repair lineage, saved evidence, keeper selection, recording limits, deletion and exact WAV recovery. Confirm the packaged installation can create a workspace. Remove transition notes in the [README](../README.md#development-workspaces) and [persistence decision](decisions/0010-local-sqlite-persistence.md#development-schema-policy).

## Verification and handoff

Use the [Python 3.13 setup and verification guide](../README.md#offline-verification). Run focused checks for each changed owner and affected consumers. A typical domain change starts with the first command. Substitute the relevant package for focused mutation runs. Finish with the full behavioral, portfolio, lint and architecture gate and check mutation evidence for the completed changes.

```sh
bash scripts/verify.sh --package domain --scope unit,component
bash scripts/verify.sh --package domain --nfr mutation
bash scripts/verify.sh --scope unit,component,functional,nfr --nfr portfolio,lint,architecture
```

Keep mutation history enabled. A changed input can invalidate earlier kills. Read the log for per-file scores, incomplete results and fresh versus cached verdicts. Follow [AGENTS.md](../AGENTS.md#modules-and-verification) for the verification workflow. Refresh the [module map](decisions/0015-observed-module-dependencies-for-futures-reviews.md) after source changes.

**Starting evidence.** At the end of feature cycle 1 (`d38e1c5`), 923 tests passed and all nine architecture contracts held. The preceding full mutation run had one file below threshold. A focused domain rerun after the fix passed with 213 of 217 confirmed kills for `arrangement.py` against a 98% floor.

As each cycle closes, update its status and record the decision, supporting examples, verification result and any remaining work here. Keep durable domain decisions in the glossary and relevant ADRs. Leave the next open item easy to find after a context reset.
