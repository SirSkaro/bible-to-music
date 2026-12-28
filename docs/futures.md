# Bible Music futures roadmap

**F10–F19 implemented.** [4.6.6e.3](roadmap.md#466e-enable-the-selected-provider) installs WaveSpeed. Next is [4.7 · Two reviewable takes](roadmap.md#47-from-scripture-to-two-reviewable-takes) · High. Use a fresh development workspace for [the recovery fields](decisions/0010-local-sqlite-persistence.md#offline-generation). The optional live desktop purchase requires separate authorization.

## Generation and production runs

| Cycle | Design question | Priority | Effort | Reasoning | Status |
| --- | --- | --- | --- | --- | --- |
| [F10](#f10-admit-generation-through-one-application-contract) | Can a generation operation outlive the information needed to finish it? | High | Moderate | Extra High | Implemented |
| [F11](#f11-check-recording-integrity-at-the-right-boundary) | How do we know we received a complete recording? | High | Small–moderate | High | Implemented |
| [F12](#f12-separate-financial-and-generation-evidence) | Which facts can arrive independently or conflict? | High | Moderate–large | Extra High | Implemented |
| [F13](#f13-distinguish-offers-history-and-recovery) | What may the producer start, inspect or resume? | High | Moderate | Extra High | Implemented |
| [F14](#f14-consolidate-quoted-submission-policy) | Who consumes permission to submit at most once? | High | Moderate | Extra High | Implemented |
| [F15](#f15-distill-production-accounting) | Which calculations belong together in a run balance? | Medium | Small–moderate | High | Implemented |
| [F16](#f16-separate-arrangement-and-generation-presentation) | Can generation presentation change independently of creative direction? | High | Moderate | High | Implemented |
| [F17](#f17-check-generator-composition) | Which combinations of capabilities are valid at startup? | Medium | Small–moderate | High | Implemented |
| [F18](#f18-improve-test-vocabulary-isolation-and-cost) | What is the least expensive convincing example of each promise? | High | Moderate | High | Implemented |
| [F19](#f19-identify-and-test-domain-laws) | Which domain rules have useful formal properties, and where do those properties stop holding? | Medium | Moderate | Extra High | Implemented |

Start with the [working agreement](#working-agreement), [ADR 0023](decisions/0023-generation-authority-and-evidence.md) and [verification and handoff](#verification-and-handoff). F10 defines the unit of work for F12. F12 informs F14 and F15. Settle F13 before splitting the presenter in F16 and F14 before simplifying wiring in F17. Apply F18 to each touched example while its intent is clear. The [tooling sidequest](#tooling-sidequest-change-by-component) is independent.

## Offline arrangement

The [first round](roadmap.md#1-creative-direction-and-arrangement) is complete. Its evidence and decisions follow.

| Cycle | Design question | Priority | Status |
| --- | --- | --- | --- |
| [F1](#f1-audit-domain-invariants) | Which states exist only to accommodate SQLite or test fixtures? | High | Complete |
| [F2](#f2-unify-lyric-tokenization) | What counts as one word on both sides of a review? | High | Complete |
| [F3](#f3-clarify-arrangement-responsibilities) | Who validates the lyric sequence and the musical form? | High | Complete |
| [F4](#f4-own-the-preview-lifecycle) | When can the producer still approve a preview? | High | Complete |
| [F5](#f5-resolve-fixed-choices-once) | Which decisions has the producer already made? | Medium | Complete |
| [F6](#f6-strengthen-approval-contracts) | What does every arrangement at the approval boundary guarantee? | Medium | Covered by F1 |
| [F7](#f7-extract-arrangement-presentation) | Which display decisions need Qt? | Medium | Complete |
| [F8](#f8-improve-test-vocabulary-and-cost) | Where is the cheapest convincing evidence for each rule? | Medium | Complete |
| [F9](#f9-simplify-workspace-initialization) | How do we create and reopen the current workspace safely? | Medium | Complete |

## Working agreement

> There is currently no production data requiring backward compatibility. Design the domain around valid business states. Allow breaking persistence changes where they materially improve the design.

The [SQLite policy](decisions/0010-local-sqlite-persistence.md#development-schema-policy) replaces the requirement for progressive migrations. A fresh development database is acceptable. Keep the ability to save, close and reopen a compatible workspace with its recordings intact. Use temporary databases for verification. No automatic deletion or conversion of existing files is needed.

When a domain change affects storage, update the mapping, [current schema](../src/bible_music/storage_adapter/schema.sql) and fixtures in the same change. Keep business rules independent of how SQLite represents them.

Preserve the boundaries that held up in review. The application owns the [artist port](../src/bible_music/app/arranging/ports/outbound.py). The composition root selects the offline artist. Preview, approval and retrieval have distinct contracts. Take lookup and approval retrieval share the same SQLite arrangement loader. Keep Scripture origin, permission for extra lyrics and musical placement separate.

Use the [futures skill](../.agents/skills/futures/SKILL.md) and [observed module dependencies](ground-truth/module-map.html) to trace each problem to its owner. Follow the [TDD skill](../.agents/skills/tdd/SKILL.md) for changed behavior. Preserve passing examples during refactoring. Check the [glossary](domain/ubiquitous-language.md), [domain model](domain/domain-model.drawio) and [architecture](architecture.drawio) against the resulting responsibilities. Update affected examples, diagrams and preview image when their meaning changes.

## F1. Audit domain invariants

The audit followed each optional field from a producer action or observation through creation, reconstitution, views and a fresh SQLite workspace. It found two incomplete aggregate states and two groups of related facts that belong together. See the [glossary](domain/ubiquitous-language.md), [aggregate lifecycle](decisions/0016-explicit-aggregate-lifecycle.md) and [SQLite decision](decisions/0010-local-sqlite-persistence.md).

| Decision | Evidence |
| --- | --- |
| Every [arrangement](../src/bible_music/domain/arrangement.py) has a treatment. | Creation and reconstitution always validate musical form. The [store](../src/bible_music/storage_adapter/arrangements.py) reads the brief and choices from the exact revision. The mapper and writer can rely on that guarantee. [F6](#f6-strengthen-approval-contracts) records how approval works. |
| Every [passage plan](../src/bible_music/domain/passage_plan.py) has an approval. | [Preview examples](../tests/unit/domain/test_passage_plan.py) call `preview_source_passage` directly, like the application. A conflicting pin can appear in a preview. A restored plan must have a valid, approved partition. [Round trip](../tests/component/storage_adapter/test_passages.py) |
| A [repair](../src/bible_music/domain/take.py) binds the parent, measured duration and joins. | Original registration supplies a recording reference and checksum. Playback reads the verified WAV. The [repair reader](../src/bible_music/storage_adapter/wav_import.py) measures the edited mix. A positive duration is required even with no joins. A cue at zero is valid and a cue at the duration is outside the mix. [Lineage examples](../tests/unit/domain/test_take.py) |
| [Word timing](../src/bible_music/domain/take_review.py) binds bounds and precision. | Untimed words used to carry a value such as `PRECISE`. Now both the [application view](../tests/unit/app/take_review/test_take_review_mapping.py) and [saved observation](../tests/component/storage_adapter/test_take_reviews.py) leave start, end and precision absent together. Whisper reports approximate timing only when it has usable bounds for a single word. |

### Absences that carry meaning

| Field or choice | Example |
| --- | --- |
| `SongBoundary.after`, `BoundaryConflict.boundary` | The final word in the edition has no following word. A proposed cut beyond the edition has a position but no matching boundary. A producer may leave pins and cuts empty for a single song. |
| `LyricPlacement.overlaps_with`, `ExpectedWord.source_word_index` | A lead verse sung alone has no overlap. Words of an authorized custom refrain retain their placement without a Scripture offset. |
| Fixed choices, direction text and refrain permission | A delegated genre has no direction text. Guidance leaves the choice open unless the fixed prompt settles it. An empty refrain authorizes no extra words. |
| `AudioRevision.repair` | The original has no parent or repair timeline. A producer can repair that recording without marking any joins. [Recording round trip](../tests/component/storage_adapter/test_takes.py) |
| `ObservedWord.timing`, `Finding.audition_window` | A model may return one interval covering several words. An omission at the very end has no later word to bound it. Both remain reviewable. A missing word has no observed index, an extra word has no expected word and a single-voice difference may need no voice labels. |
| `RubricReview.blind_review_id`, `RubricReview.score` | The producer can judge the complete mix without citing blind evidence. An ineligible revision has no score. An eligible revision can score zero. [Judgments](../tests/unit/domain/test_keeper_selection.py) |
| `RecordingLimit.bytes` | A producer can leave storage unlimited. A zero-byte limit blocks new takes. [Limits](../tests/unit/domain/test_recording_storage.py) |

**Development workspaces.** Before F1, workspaces could report the same schema version while lacking treatment columns. [F9](#f9-simplify-workspace-initialization) generalized that check to the whole schema. Choose a fresh path if the workbench reports an incompatible file.

### Verification

All 936 tests passed, along with lint, the portfolio check and all nine architecture contracts. The 825 behavioral examples comprise 621 unit, 178 component and 26 functional tests. The [desktop scenarios](../tests/acceptance/main/test_passages_home.py) still cover planning, approval, restart and review.

All four affected packages met their per-file mutation floors. History was enabled. Changed SQL and shared fixtures invalidated earlier kills. The timings below include overlapping runs and are useful for estimating cost only.

| Package | Mutation evidence |
| --- | --- |
| Domain | 2,245 fresh verdicts in 444 seconds on the passing run. The first run caught missing checks for immutable plan pins and long passages. The added examples took `passage_plan.py` from 241/246 to 243/246. `arrangement.py` passed at 213/217, `take.py` at 65/65 and `take_review.py` at 799/858. |
| Application | 744 fresh verdicts in 133 seconds. All four changed mappers reached 100%. |
| Storage | 832 fresh verdicts in 245 seconds. A second swapped recording exercised the opposite checksum ordering. The 69-second rerun reused 514 kills, ran 318 fresh verdicts and confirmed 62/62 in `takes.py` and 140/140 in `take_reviews.py`. |
| Listener | 165 fresh verdicts in 33 seconds. `whisper.py` passed at 142/148. |

## F2. Unify lyric tokenization

The [domain](../src/bible_music/domain/lyric_words.py) owns word boundaries and comparable spelling. Previously, Whisper folded case before extracting words. That split `İsa` into two untimed words and made the review inconclusive. Now both sides identify whole words first and keep combining marks with the preceding letter. [Review](../src/bible_music/domain/take_review.py) applies the same spelling rules to recorded evidence, including overlapping voices. [Comparison rules](decisions/0013-offline-desktop-take-review.md#lyric-comparison)

| Decision | Evidence |
| --- | --- |
| The [arrangement](../src/bible_music/domain/arrangement.py) keeps display text separate from lyric words. | [Domain examples](../tests/unit/domain/test_creative_direction.py) preserve placement and Scripture position through punctuation, apostrophes, hyphens and accents. A custom refrain keeps its placement without a Scripture position. |
| The [Whisper adapter](../src/bible_music/listener_adapter/whisper.py) interprets model timestamps. | With the [canned model](../tests/unit/listener_adapter/test_whisper.py), `İsa` matches one word timed at approximately 1000–2000 ms. A single interval for `give—thanks` or `give thanks` leaves both words untimed. |

**Verification.** All 949 tests passed, including [omissions, substitutions and unresolved differences](../tests/unit/domain/test_take_review.py). The portfolio contained 634 unit, 178 component and 26 functional examples. Lint and all nine architecture contracts passed.

Both affected packages met their mutation floors with history enabled. The domain run reused 934 kills and ran 1,340 fresh verdicts in 279 seconds. It confirmed 18/18 in `lyric_words.py`, 213/217 in `arrangement.py` and 810/869 in `take_review.py`. The listener run reused 17 kills and ran 148 fresh verdicts in 34 seconds, confirming 142/148 in `whisper.py`.

A one-off comparison of the bundled [World English Bible Classic](scripture-editions.md) found the same expected words at all 920,890 mapped positions as before F2. Supplying each verse’s text as the transcription yielded a match for all 38,029 verses with text. The file also contains 29 empty entries. This check exercised text handling only.

## F3. Clarify arrangement responsibilities

The [arrangement](../src/bible_music/domain/arrangement.py) binds one immutable lyric sequence to a treatment. Creation and reconstitution validate the same performance. The named factories still accept the song passage, words, placements and treatment. Test fixtures now use those factories too. The application, artist and SQLite adapter keep their existing contracts. [Creative authority](decisions/0004-song-passages-and-creative-authority.md) · [Aggregate lifecycle](decisions/0016-explicit-aggregate-lifecycle.md)

| Decision | Evidence |
| --- | --- |
| The lyric sequence owns coverage and origins. | [Arrangement examples](../tests/unit/domain/test_arrangement.py) locate the first missing word, distinguish exact repeats from subspan echoes and preserve the performance when a caller later edits its input list. |
| The sequence separates a single closing refrain from Scripture. The root checks permission against the treatment. | The [refrain examples](../tests/unit/domain/test_creative_direction.py) reject a second refrain, a changed word or even an extra space. Singing “sing” in the refrain cannot fill a gap at Scripture word 7. Coverage and chorus discovery now receive only Scripture placements. |
| The musical form rule uses the existing `Structure` choices. | An echo can continue the terminal chorus. Quoting the entire chorus as an echo still leaves the repeated chorus structure one occurrence short. A verse echo cannot stand in for a chorus. |
| The sequence identifies which two voices sing together. Review decides what the listener evidence supports. | A choir can echo one line while the lead sings another. [Vocal alignment](../src/bible_music/domain/overlapping_lyrics.py) now keeps the original placement numbers even when a line has no lyric words. The [review example](../tests/unit/domain/test_vocal_alignment.py) previously reported an inconclusive result for a valid interleaving after such a line. |

**Verification.** All 967 tests passed, including the [approval and restart scenarios](../tests/acceptance/main/test_passages_home.py). The portfolio contained 652 unit, 178 component and 26 functional examples. Lint and all nine architecture contracts passed.

A one-off comparison with the pre-F3 implementation exercised 9,408 combinations of structure, section order, reuse, overlap and refrain placement. Both versions accepted the same 65 combinations and returned identical display words, expected words, Scripture positions and placement numbers for them.

A separate offline review combined an overlapping echo with the custom refrain “Let us sing!” Omitting “us” identified the choir and refrain placement with no Scripture position. Omitting “to” from “hold fast to hope” identified the lead and Scripture position 12 in the zero-based source.

The domain met every per-file mutation floor. A shared fixture change invalidated earlier history, so the first run took 300 seconds for 2,259 fresh verdicts. The final run reused 1,611 kills and ran 648 fresh verdicts in 77 seconds. It confirmed 250/251 in `arrangement.py`, 312/340 in `overlapping_lyrics.py` and 790/848 in `take_review.py`. The new examples cover a custom refrain mislabeled as a chorus, a final solo placement in a long song and immutability of the sequence itself. The remaining arrangement mutation replaces `<` with `!=` for the next placement index. After reading a valid placement, that index can reach the sequence length but cannot exceed it.

## F4. Own the preview lifecycle

The [application session](../src/bible_music/app/arranging/arranging.py) owns which proposal can be saved. The [editor](../src/bible_music/desktop_adapter/arranging.py) owns what the producer sees and can select. The [fail-once writer example](../tests/unit/app/arranging/test_arranging.py) reproduced the original mismatch. After a save failed, the desktop disabled approval but the application accepted the same command again.

Each preview now authorizes **one matching save attempt**. The session holds the arrangement privately once its application view is ready. It checks the producer’s selection and consumes the matching preview before calling the writer. The [command and query decision](decisions/0007-command-query-separation.md) explains why a preview changes the session even though it writes nothing to the workspace.

| Event | Observable result |
| --- | --- |
| Successful preview | Approval must match the proposal ID, plan ID and revision, edition and word range. |
| A replacement preview fails | The previous proposal cannot be approved. |
| Producer edits directions or switches songs | The editor discards the displayed proposal and disables approval. |
| Missing preview, stale ID or mismatched song | Reject the request before writing. A stale request leaves a newer preview available. |
| Save succeeds | Store exactly what was previewed once. A second approval fails. |
| Save fails or the plan disappears | Leave no partial approval. A fresh preview is required before trying again. |

The [desktop example](../tests/component/desktop_adapter/test_arranging.py) checks the error, disabled approval and the new proposal ID sent after recovery. The [SQLite example](../tests/component/storage_adapter/test_arrangements.py) rejects an approval after the performance has been written, preserves the previous approval and successfully retries the rolled-back revision. That retry proves rollback at the store boundary. The producer still needs a [fresh preview](workflows/production.md#direct-the-artist).

**Verification.** All 971 tests passed, including 655 unit, 179 component and 26 functional examples. The portfolio, lint and all nine architecture contracts passed. The application met every file’s mutation floor with 728/736 confirmed kills, including 14/14 in `arranging.py` against a 97% floor. History was enabled. The shared fixture change in F3 left no reusable application kills. The 736 fresh verdicts took 116 seconds.

In a separate offscreen desktop check, a temporary SQLite trigger rejected a Bluegrass approval. The editor disabled approval and a restart restored the earlier Acoustic folk arrangement. Previewing Bluegrass again produced a new ID. After approval, the next restart restored that exact proposal.

## F5. Resolve fixed choices once

The [producer brief](../src/bible_music/domain/creative_direction.py) retains the original directions and resolves one immutable `FixedChoices` value at construction. The [offline artist](../src/bible_music/domain/offline_artist.py) and treatment validator use that same value. A missing choice leaves that decision open. Reopening a saved brief derives its choices again from the original directions. The schema and artist port stay unchanged. [Creative authority](decisions/0004-song-passages-and-creative-authority.md)

| Producer decision | Evidence |
| --- | --- |
| Fix a prompt that names a genre or structure. | Only explicit `Genre:` and `Structure:` lines in a fixed prompt settle those choices. The [brief examples](../tests/unit/domain/test_creative_direction.py) cover conflicting fields, contradictory lines, verbatim text and an artist who changes a choice fixed only by the prompt. The [desktop](../tests/component/desktop_adapter/test_arranging.py) reports conflicts before requesting a proposal. |
| Guide one choice and leave another open. | The [artist examples](../tests/unit/domain/test_offline_artist.py) vary guidance and latitude independently of the fixed choices. Neither grants permission for extra lyrics. |
| Reopen the approval and edit the brief. | The [SQLite example](../tests/component/storage_adapter/test_arrangements.py) restores guided EDM, delegated structure and the exact prompt alongside the approved Jazz treatment with a single terminal chorus. In a separate desktop restart check, removing the two prompt directives brought back EDM and the repeated chorus suggested by wide latitude. |

A one-off comparison with F4 exercised 5,130 briefs. The two implementations produced identical treatments, placements and expected words for 1,938 arrangements and identical errors for the remaining 3,192. A fixed prompt went from six scans to one across construction, proposal and treatment validation.

**Verification.** All 980 tests passed, including 664 unit, 179 component and 26 functional examples. The portfolio, lint and all nine architecture contracts passed. The first mutation run exposed gaps around immutable choices and duplicated directions in a generated prompt. After strengthening those examples, every domain file met its floor. The final run confirmed 2,161/2,252 kills, including 62/62 in `creative_direction.py` and 46/46 in `offline_artist.py`. It reused 1,769 kills and ran 483 fresh verdicts in 50 seconds.

## F6. Strengthen approval contracts

**Covered by F1.** The [artist proposal](../src/bible_music/domain/artist_proposal.py) supplies choices and placements. The [preview use case](../src/bible_music/app/arranging/arranging.py) combines them with the producer’s saved words and brief. The complete arrangement satisfies the [writer contract](../src/bible_music/app/arranging/ports/outbound.py) and [preview mapping](../src/bible_music/app/arranging/mapping/arrangement.py). A separate domain wrapper would add no guarantee. Approval is a separate action with its own transaction and order. [Dedicated business contracts](decisions/0020-dedicated-business-contracts.md)

[Use-case examples](../tests/unit/app/arranging/test_arranging.py) establish that preview writes nothing and approval saves the displayed revision. [Storage examples](../tests/component/storage_adapter/test_arrangements.py) check the exact saved song and words, rollback on failure and the latest approval for that song. Approving a second revision under the same arrangement ID leaves the take bound to the first. [Cleanup](../tests/component/storage_adapter/test_production_deletion.py) preserves approvals when deleting takes and removes them with the plan. [Desktop examples](../tests/acceptance/main/test_passages_home.py) reopen approvals after restart. [F4](#f4-own-the-preview-lifecycle) covers retry after a failed save.

## F7. Extract arrangement presentation

The [arrangement presenter](../src/bible_music/desktop_adapter/arrangement_presenter.py) owns the editable directions, the description of the expected performance and action availability. A change to how an echo identifies its source can now be tested without opening a window. The [Qt editor](../src/bible_music/desktop_adapter/arranging.py) binds controls and reads the exact text. A [gateway](../src/bible_music/desktop_adapter/arrangement_gateway.py) translates application requests and results. The application still owns [approval validity](#f4-own-the-preview-lifecycle). [Desktop presenter decision](decisions/0018-reactive-desktop-presenters.md)

| Producer action | Evidence |
| --- | --- |
| Inspect the expected performance. | [Headless examples](../tests/unit/desktop_adapter/test_arrangement_presenter.py) cover one-based source words and placements, repeats, echoes, simultaneous voices and a custom refrain with no Scripture range. |
| Edit a direction or reopen a song. | The presenter separates saved guidance from the chosen treatment and clears obsolete proposals. [Qt examples](../tests/component/desktop_adapter/test_arranging.py) cover edits, undo, cursor position, song changes, spaces, nonbreaking spaces and blank lines. A view that subscribes after the editor restores the brief receives the same approved performance shown on screen. |
| Recover from an error or close during a save. | [Gateway checks](../tests/component/desktop_adapter/test_arrangement_gateway.py) cover thread delivery, conflicts and storage errors. The [workspace](../tests/component/desktop_adapter/test_passages.py) waits for a pending lookup even if it fails. [Acceptance examples](../tests/acceptance/main/test_passages_home.py) cover approvals and restart. |

In an offscreen check with temporary SQLite storage, a rejected Bluegrass approval left the earlier Acoustic folk approval intact after restart. A second connection then held a write lock during a fresh approval. Closing the workspace waited for the lock to clear. The next restart showed the exact new approval. A separate restart preserved guided EDM and a verbatim prompt alongside the approved Jazz treatment. Removing the prompt directives restored EDM and the repeated chorus.

**Verification.** All 992 tests passed, including 675 unit, 180 component and 26 functional examples. The portfolio, lint and all nine architecture contracts passed. The full mutation run exposed one gap in the editor examples. With signal blocking removed, restoring the brief counted as a producer edit. The editor still displayed the approval even though the presenter had cleared it. The reopening example now checks both sides of the [view-model contract](decisions/0018-reactive-desktop-presenters.md).

The focused desktop rerun confirmed 929/961 kills in 395 seconds, all fresh. Every file met its floor. The editor caught 18/18 mutations in 24 seconds and the presenter caught 77/78 in 53 seconds. The remaining comparison is equivalent for every nonempty [Scripture range](../src/bible_music/domain/scripture.py). The other six packages had passed in the full run, including 5/5 in the desktop composition root.

## F8. Improve test vocabulary and cost

The [presenter examples](../tests/unit/desktop_adapter/test_arrangement_presenter.py) check which directions reach the artist without opening a window. The [editor examples](../tests/component/desktop_adapter/test_arranging.py) check which Qt signals withdraw a preview. Both use the same [Jazz chorus and shared refrain](../tests/fixtures/arrangement_presentations.py). The [approval examples](../tests/unit/app/arranging/test_arranging.py) use an independently selected song passage and two real preview IDs. The [producer scenarios](../tests/acceptance/main/test_passages_home.py) keep approval, restart and reopening together.

| Decision | Evidence |
| --- | --- |
| Distinguish a producer’s fixed choices from the artist’s response. | The [artist examples](../tests/unit/domain/test_offline_artist.py) vary latitude separately for fixed and delegated choices. One generated prompt shows each instruction exactly once. The [arrangement examples](../tests/unit/domain/test_creative_direction.py) name the offending chorus order, echo or gap in Scripture. |
| Keep a preview only while it describes the current brief. | Each edit has its own Qt example with a controlled reply. The [gateway](../tests/component/desktop_adapter/test_arrangement_gateway.py) still exercises worker delivery. A real edit to latitude after reopening checks that the next command preserves the guidance, refrain, nonbreaking space and blank lines. |
| Keep revision selection tied to the open take. | A surviving mutation let the presenter open a revision of take one after the producer entered take two. The [audition examples](../tests/unit/desktop_adapter/test_take_review_presenter.py) catch that request and check repair failures and playback at each end of the recording independently. |
| Name a singer only when the evidence supports it. | In the [overlapping voices examples](../tests/unit/domain/test_vocal_alignment.py), the extra word “now” falls between two backing lyrics. If the lead’s end time is unknown, the finding retains its audition window and leaves the voice open. A clear solo word also separates two uncertain echoes into distinct findings. |

**Verification.** All 1,036 tests passed along with lint, the portfolio and all nine architecture contracts. No production code, verification thresholds or test selectors changed.

| Behavioral scope | Before F8 | After F8 |
| --- | ---: | ---: |
| Unit | 675 | 710 |
| Component | 180 | 189 |
| Functional | 26 | 26 |

**Cost.** The desktop arrangement examples grew from 22 to 38 cases. Median pytest time fell from 0.72 to 0.43 seconds in six alternating runs per version on the same machine. Each run used a fresh Python process for the presenter, gateway and editor files. The editor can now check a single edit without waiting for a background lookup and preview.

The [mutation history](../README.md#offline-verification) tied 979 confirmed kills to a single review test file. Now 331 belong to the [general review examples](../tests/unit/domain/test_take_review.py) and 659 to [vocal alignment](../tests/unit/domain/test_vocal_alignment.py). An edit confined to one file lets the runner reuse the other file’s kills when the source and shared inputs still match. Both exercise the review through the [same full-mix observation setup](../tests/fixtures/take_reviews.py).

**Mutation evidence.** The domain confirmed 2,172/2,252 kills. Its final run reused 873 kills and ran 1,379 fresh verdicts in 277 seconds. The timing and echo examples caught 11 additional mutations in `take_review.py`, taking it from 790 to 801 of 848. The remaining arrangement comparison described in [F3](#f3-clarify-arrangement-responsibilities) still has no effect on a valid performance.

The desktop confirmed 930/961 kills, including 18/18 in the editor. Its final run reused 765 kills and ran 196 fresh verdicts in 88 seconds. Every file in both packages met its floor.

For a comparison with the same cache conditions, the arrangement presenter ran all 78 mutations fresh in both cycles. It took 53 seconds in F7 and 43 seconds in F8. All 77 confirmed kills now occur in the headless suite. One example catches an editor that would immediately close before Qt even builds the screen. The remaining word-range comparison is equivalent as described in [F7](#f7-extract-arrangement-presentation).

## F9. Simplify workspace initialization

The [storage adapter](../pyproject.toml) ships one [schema](../src/bible_music/storage_adapter/schema.sql). The desktop still calls [`initialize_schema(connection)`](../src/bible_music/storage_adapter/sqlite.py). Git retains the eighteen scripts at `23814fb`. The next storage change can edit the relevant definition directly. No version counter, upgrade path or duplicate catalog needs updating.

**Creation and reopening.** The [initializer examples](../tests/component/storage_adapter/test_sqlite.py) interrupt trigger creation. F8 left 21 catalog entries. F9 leaves zero and the same connection can retry. A write transaction covers inspection, creation and the initial recording-limit row. On reopen, SQLite supplies the expected definitions from an in-memory copy of the packaged schema. The adapter compares the full set and checks the required limit row. Files with missing, changed or additional objects stay untouched. [Compatibility policy](decisions/0010-local-sqlite-persistence.md#development-schema-policy)

| Guarantee | Evidence |
| --- | --- |
| A take and its original WAV must both exist at commit. A keeper must belong to its finalist list. | The consolidated schema preserves all three deferred foreign keys. The [take examples](../tests/component/storage_adapter/test_takes.py) cover repair lineage. [Finalist examples](../tests/component/storage_adapter/test_finalists.py) keep registration order when equally scored takes are judged in reverse. |
| A restart preserves the producer’s work. | [Passage activity](../tests/component/storage_adapter/test_passages.py), [approvals](../tests/component/storage_adapter/test_arrangements.py), [saved evidence](../tests/component/storage_adapter/test_take_reviews.py), [limits](../tests/component/storage_adapter/test_recording_storage.py) and [deletion](../tests/component/storage_adapter/test_production_deletion.py) use the current schema. A [fresh desktop composition](../tests/acceptance/main/test_passages_home.py) reopens a keeper and exports its exact repaired WAV. |
| A workspace with additional behavior can be unsafe. | A surviving mutation accepted any superset of the current schema. The new example adds a trigger that would clear the recording limit whenever a take is registered. Opening that file now fails before the trigger can run. |

**Packaging check.** A wheel installed into a clean Python 3.13 environment contained one SQL resource. It created and reopened a workspace with a saved limit. Six simultaneous opens of a new path produced one limit row. A null limit means unrestricted storage. A missing row means the workspace is incomplete.

**Compatibility check.** The 20 tables, four explicit indexes, two views and eight triggers matched the F8 catalog. Running the installed initializer against temporary databases from Git rejected layouts 1 through 17 unchanged. A populated F8 database reopened byte for byte unchanged, including a saved omission, its arrangement and the 91,244-byte WAV. Repeating the check with the extra trigger rejected the file and preserved every byte.

**Verification.** All 1,042 tests passed, including 710 unit, 195 component and 26 functional examples. Lint, the portfolio and all nine architecture contracts passed. The refreshed module map was unchanged. Storage confirmed 803/810 kills in 139 seconds. Every file met its floor. History was enabled, but changing packaged SQL and build metadata invalidated earlier results. All 810 verdicts were fresh.

The initializer went from 23/25 to 24/25 with the extra trigger example. The remaining mutation removes the cache of reference definitions. That makes SQLite rebuild the reference on each reopen and leaves behavior unchanged.

## F10. Admit generation through one application contract

**Why two paths existed.** The history supports an explanation in terms of the features available at each step. It gives no evidence that the producer wanted to set aside attempts for an unspecified future performance.

| Revision | What changed |
| --- | --- |
| `c557cbe` · 3 | The headless interface proved limits, contention and restart before a generator existed. `ReserveGeneration` named a run, operation, exact song passage, choice count and maximum. The original example used a synthetic song. Those inputs sufficed for the arithmetic. |
| `b26e97a` · 4.1 | Speech needed the latest approval and a run associated with the saved plan. The new `admit` transaction checked both and reused the same reservation logic. The original command remained callable with any run ID. |
| `f4f131f` · 4.2 through `2eb142e` · 4.4 | Admission began saving the prepared request. Multiple results and Resume came to depend on that record. The older command could still write a generation operation without one. |
| `7262697` · 4.6.6b | An accepted job can finish without a receipt. [Deletion](../src/bible_music/storage_adapter/production_deletion.py) rightly checks whether results are known. A missing request also looks like unknown results, even after settlement. |

**Failure reproduced at `872644d`.** In a file-backed workspace, an approved generation with a known empty result set allowed deletion. A second generation on the same run went through `reserve_generation` and settled at $0.07. After reopening, the ledger showed both operations and no holds. History showed only the first. Resume reported “Generation request unavailable.” Deletion raised `OutstandingGeneration` indefinitely. Only tests and the worked example used the older path. Desktop generation already used admission.

**One way to start generation.** [GenerateTakes](../src/bible_music/app/generation/generation.py) admits both local and quoted requests. The [writer](../src/bible_music/storage_adapter/production_runs.py) rechecks approval, links the plan revision to its run and saves the prepared request together with the money and attempt holds. Failure rolls back the whole admission. The [production run](../src/bible_music/domain/production_run.py) still decides capacity without needing lyrics, credentials or a generator. The [headless interface](../src/bible_music/main/production.py) retains artist, listening and region repair reservations through [dedicated ports](../src/bible_music/app/production_runs/ports/outbound.py). New runs start empty. No public reservation writer accepts arbitrary work.

**One budget from planning onward.** The [offline example](workflows/production.md#inspect-a-reservation-offline) spends $6 and holds $1 for artist work before any generation. A caller can name that run when inspecting and submitting. Quoted consent binds the choice. Inspection creates no link. First admission commits it and preserves existing limits, including the repair cap. Without an explicit choice a plan starts its own run at first admission. An unknown run or a conflicting link fails, even when two budgets have identical limits. The association survives changes of arrangement and generator. [Authority](domain/conditional-authority.md#reserve-work) · [Contracts](decisions/0011-port-contracts.md) · [Recovery](decisions/0023-generation-authority-and-evidence.md)

| What could regress | Evidence |
| --- | --- |
| Settlement hides unfinished delivery or deletion discards the ledger. | The [restart example](../tests/acceptance/main/test_production_runs.py) finds both generations. The first finished without a receipt. The second settled without finishing. Deletion waits for Resume, then reopening still shows $3 calculated, $1.30 settled and four attempts used. |
| Simultaneous offers spend the last $3 or last two attempts twice. | Two workers inspect before either admits the [controlled pair](../tests/acceptance/main/quoted_pair.py). Only one can acquire the remaining capacity. Both races passed ten consecutive repetitions. The [domain example](../tests/unit/domain/test_production_run.py) shows why a discount on five performances leaves money for a pair but only one attempt. |
| A failed request leaves a partial link or lost holds. | [Storage examples](../tests/component/storage_adapter/test_generation_admission.py) force failure during request insertion against both a new and a pre-existing run. Retrying the same operation succeeds. Other examples reject stale approval and changed limits. |
| A changed contract silently accepts a different budget. | [Offer and submission tests](../tests/unit/app/generation/test_generation.py) bind separate doubles to the reader and ledger protocols. Omitting the named run after confirmation fails before a price check. |

**Workspace compatibility.** The [schema](decisions/0010-local-sqlite-persistence.md#offline-generation) now names the association `plan_runs`. Start a fresh development workspace. Opening a temporary database created with the previous schema rejected it and preserved all 270,336 bytes.

**Verification.** All 1,793 tests passed. The portfolio met its bounds with 1,175 unit, 408 component and 52 functional examples. Lint and all ten architecture contracts passed. The offline reservation example ran successfully and the module map is current.

Focused mutation passed every file floor with 1,089/1,099 confirmed kills in the application, 11/11 in main and 1,073/1,083 in storage. History was enabled. The last storage run reused 493 kills. The full PyCharm mutation result is pending.

**What mutation testing taught us.** The original offer and submission doubles accepted calls even when the port signatures changed. Separate signature-checked doubles now exercise the named plan, operation and run arguments (22/22 on the generation ports). Two random run IDs could let an ordering comparison pass by chance. The [storage example](../tests/component/storage_adapter/test_generation_admission.py) now chooses the middle of three IDs and refuses both alternatives. The writer reached 196/198. Both survivors concern detecting changes to existing evidence and recordings. Revisit repeated evidence in F12.

## F11. Check recording integrity at the right boundary

**Implemented offline.** The [WaveSpeed desktop example](../tests/acceptance/main/test_wavespeed_generation.py) reproduced a saved take from 91,199 bytes of 16-bit mono PCM followed by one RIFF pad byte. The HTTP length, container size and WavPack round trip all passed. Reading the last whole frame hid the remaining half frame. The desktop now shows one recording to retrieve. After restart a valid reply registers one take and auditions the original bytes. The single attempt and $0.07 calculated expenditure stand.

**Two independent failures.** [Direct Mureka](../tests/unit/generation_adapter/test_mureka_http.py) accepted an error body with HTTP 200. [Local speech](../tests/unit/generation_adapter/test_speech.py) accepted a truncated render with a nonzero declared frame count. All four generation paths now check the [complete PCM original](../src/bible_music/generation_adapter/pcm.py). Rejected downloads are recoverable. Failed speech has no provider copy. [Format examples](../tests/unit/generation_adapter/test_pcm.py) cover odd-sized chunks, metadata, extensible PCM, sample and byte rates, frame alignment and truncation.

**Repair has a different job.** In the [repair example](../tests/acceptance/main/test_repair_take.py) a three-second mono 16-bit mix declared four bytes per frame. The old reader measured 1.5 seconds and the desktop accepted it. The [reader](../src/bible_music/storage_adapter/wav_import.py) now refuses the ambiguous timeline before registering a revision. The original stays selected. RF64, floating point and trailing wrapper bytes remain supported.

**Ownership.** [ADR 0023](decisions/0023-generation-authority-and-evidence.md#recording-integrity) records why the two frame equations remain local to the readers. No new component, domain invariant, storage format or change to [lossless verification](decisions/0017-lossless-wavpack-storage.md). Revisit sharing if both readers repeatedly change for the same reason.

**Verification.** All 1,830 tests passed. The portfolio has 1,210 unit, 408 component and 54 functional examples. Lint and all ten architecture contracts passed. Offline probes checked 1,584 payload and frame combinations, plus exact WavPack restoration of the previously purchased 14,632,424-byte WaveSpeed WAV and a new 77,948-byte local speech sample. The test suite uses portable fixtures and requires neither file.

**What mutation testing taught us.** Changing the block alignment alone also broke the byte rate. Test both changes together to isolate the relationship between sample width, channels and frame size. Test the rate separately. Several mutations of absolute offsets caused the reader to revisit a chunk forever. Reading headers sequentially makes progress independent of payload size, including for empty metadata.

Focused mutation passed every file floor with 1,338/1,366 confirmed kills in generation and 1,136/1,147 in storage. The PCM reader reached 238/243 and the repair reader 367/372. History was enabled for both runs. Storage reused 366 kills. The producer reported a clean full mutation run.

## F12. Separate financial and generation evidence

[ADR 0023](decisions/0023-generation-authority-and-evidence.md#evidence-transitions) records the transition table. The old final-status check prevented learning a provider job ID after settlement. It also let one contradictory charge block three valid recordings. The [paid operation](../src/bible_music/domain/production_run.py) now checks each fact against what the run already knows. Settlement fixes the debit. Rejection ends the work. Neither decision requires a second aggregate or another identity.

| Question | Evidence |
| --- | --- |
| Can a receipt arrive first? | [Settle a pair for $1.30](../tests/acceptance/main/test_production_runs.py), restart, identify the job and finish delivery. Keep two attempts and one debit. [Zero and nonzero charges](../tests/unit/domain/test_production_run.py) work in either order. |
| Can a disputed charge block downloads? | The [controlled adapter](../tests/component/generation_adapter/test_mureka_generation.py) identifies three results for the saved job. Its $0.135000001 receipt exceeds the $0.135 maximum. Keep the calculation and retrieve the originals. The reverse check settles on a failed task read, then recovers without another billing lookup. |
| What does the producer see? | The [desktop pair](../tests/acceptance/main/test_settings.py) shows two saved takes, $0.09 calculated and a conflicting $0.090000001 receipt after restart. Both [accounting](../src/bible_music/app/production_runs/views.py) and [progress](../src/bible_music/app/generation/views.py) expose the first disputed amount separately. A receipt above an estimate still counts in full. |
| What happens under contention? | The [writer examples](../tests/component/storage_adapter/test_generation_progress.py) record a debit while another check is in flight. The late report preserves that debit and adds the verified results. A different final set blocks the combined report. Interrupting the second result write rolls back the whole transaction, including a new dispute. |
| Can a replay change delivery? | [Progress](../tests/unit/domain/test_generation_progress.py) distinguishes unknown results from a known empty set. Repeated IDs in a report collapse. A saved set must have distinct results and distinct registered takes. A blank loss reason cannot finish a recording. |

**Design choice.** A disputed receipt requires the report to name the already identified job. Store the first disputed amount with the paid operation, even if the amount is zero. A later compatible receipt can settle the calculation. Keep the original warning with the ledger. [Producer-directed reconciliation](production-opportunities.md#reconcile-a-production-run) can revisit history and resolution. No new lookup, retry or submission capability is needed. Start a fresh development workspace for the [current schema](decisions/0010-local-sqlite-persistence.md#offline-generation).

**Verification.** The full suite passed 1,860 tests. The behavioral portfolio had 1,231 unit, 415 component and 56 functional examples. Lint and all ten architecture contracts passed. A separate offline check permuted five compatible reports across maximum and estimated prices, different debits and empty, partial or full result sets. All 2,520 sequences converged, including a replay at each step. The focused examples above keep those rules in the regular suite.

**Contention check.** Two workers reported the same two results in opposite orders on separate connections to a temporary SQLite workspace. One reported a zero debit and the other $0.07 for the same known job. In 50 races both write orders occurred. Each preserved the first debit, flagged the second amount, kept two results and consumed two attempts. The regular [storage example](../tests/component/storage_adapter/test_generation_progress.py) interleaves the reads and writes deterministically.

**What mutation testing taught us.** The first run exposed a comparison that could use Python object identity for a provider job ID. Two equal string literals in the test could be the same object. Decode the reported ID independently, as happens when a provider reply arrives after the workspace reader has restored the job. Check duplicate results and takes directly in one pass. The earlier comparisons between collection lengths also allowed equivalent mutations.

The focused domain mutation run confirmed 2,771/2,859 kills. History was enabled. The schema change invalidated earlier entries, so all verdicts were fresh. Generation progress improved from 126/132 to 119/120 (99.2%). Its one remaining mutation compares enum values by equality instead of identity. The production run reached 388/395 (98.2%). Both files cleared the 98% floor. The full PyCharm mutation result is pending.

**For F13.** Show a dispute in history even when delivery is finished. Neither a disputed receipt nor missing billing evidence alone makes an operation resumable. A confirmed debit alone cannot close delivery. Keep the original generator and the current offer independent.

## F13. Distinguish offers, history and recovery

**Implemented · 26 December 2026.** [ADR 0023](decisions/0023-generation-authority-and-evidence.md#offers-history-and-recovery) separates a proposal, its eligibility and the possibility of recovering earlier work. The production run already knew how to check the whole price and all attempts. The same rule now applies to proposed limits before a run exists. No new aggregate, schema or provider behavior was needed.

| Question | [Application contract](../src/bible_music/app/generation/ports/inbound.py) | What the caller can rely on |
| --- | --- | --- |
| What can I start? | `GetGenerationOffer` | One proposed count. Free, inspection only, quoted and unavailable are explicit. Refusal preserves prepared terms. A quoted zero still needs confirmation. A named planning run keeps its limits. |
| What happened? | `GetGenerationHistory` | A song alone is enough. Show earlier approvals, finished results, disputes and outstanding requests without preparing new work or opening a recovery session. |
| What should the editor show together? | `InspectGeneration` | Prepare locally, then assess that offer and describe history against [one short read snapshot](decisions/0010-local-sqlite-persistence.md#offline-generation). The desktop handles unsaved limit edits, inspection and wording. |
| Can I try to recover this request? | History entry and `ResumeGeneration` | Progress decides whether work remains. The application checks membership in the original generator’s recovery registry. Only Resume opens a session. An installed generator can still lack a usable job ID or access. |

**The defect that justified the combined query.** The old offer read the run before preparing a request and read history afterward. In the [interleaving example](../tests/unit/app/generation/test_generation.py), a first admission during preparation used the last attempt and $0.07. The old reader displayed the new hold alongside an absent allowance and a confirmation. The editor now shows the hold, zero attempts and the refusal together. Calling the two independent queries in sequence would reintroduce the race.

**Where the snapshot ends.** In a separate experiment using two connections to a temporary SQLite workspace in WAL mode, a rejection committed between reading the run and reading the requests. The first read returned the reserved request, zero attempts left and $0.07 held. The next returned the rejection, one attempt left and no hold. The [in-memory example](../tests/component/storage_adapter/test_generation_progress.py) checks that the reads share a transaction and that it ends before returning. The experiment required no change to the workspace journal mode in production.

**[History and recovery at a glance](domain/conditional-authority.md#history-and-recovery).** In the [WaveSpeed scenarios](../tests/acceptance/main/test_wavespeed_generation.py) a broken preference blocks new work but leaves the earlier operation recoverable. Without its generator the same outstanding work stays visible with a restoration instruction. Reopening with that generator permits recovery. The existing lost-reply example still permits a check even when the adapter has to explain that the job ID is missing. None of these paths buys a second song. The [pair examples](../tests/acceptance/main/test_settings.py) preserve both choices and the price with one attempt remaining, and keep a disputed receipt visible after delivery ends.

**Verification.** 1,878 tests passed. The behavioral portfolio had 1,241 unit, 417 component and 58 functional examples. Lint and all ten architecture contracts passed. The focused domain mutation run passed with 2,771/2,859 confirmed kills, including 388/395 (98.2%) in the production run. History was enabled and all verdicts were fresh. The producer reported a green full mutation run.

**For F14.** Keep the [application preflight](../src/bible_music/app/generation/generation.py) separate from permission to send. The application compares the inspected terms and checks available capacity before an external price check. A competing hold can still arrive during that check. Admission must recheck inside its own transaction. Only the later, one-use submission guard permits a quoted send. Keep all provider calls outside both read and write transactions. In F16 keep history and eligibility independent when splitting the presenter. In F17 preserve the distinction between installed recovery and availability for new work.

## F14. Consolidate quoted submission policy

**Implemented offline · 26 December 2026.** [QuotedJobSubmission](../src/bible_music/app/generation/submission.py) owns the order of local preparation, committing uncertainty and sending once. The [port](decisions/0011-port-contracts.md) still accepts a run, operation and exact quote. There is no new public send step. One caller can win the [submission transition](decisions/0010-local-sqlite-persistence.md#offline-generation). A crash immediately after commit can mean zero sends. Resume can never buy the missing performance.

**Which changes belong together?** If the producer changes when it is safe to send or release a hold, that decision belongs in the application and domain. If a provider changes how it establishes acceptance, only its adapter needs the details. Each adapter supplies a private preparation method. Its result captures the validated payload and local session for this call only.

| Generator | Before the guard | Evidence the adapter can establish |
| --- | --- | --- |
| [WaveSpeed](../src/bible_music/generation_adapter/wavespeed_generation.py) | One supported request at an estimate, with the current key | Matching model, echoed input, state and valid prediction ID |
| [fal](../src/bible_music/generation_adapter/fal_generation.py) | One supported request at an estimate, including vocal preference, with the current key | Valid request ID and matching queue routes |
| [Direct Mureka](../src/bible_music/generation_adapter/mureka_generation.py) | Recheck the scripted maximum for all choices and obtain access | Nonblank task ID |
| [Speech](../src/bible_music/generation_adapter/speech.py) | Shares approval, admission, slots, recording capacity and registration. No remote guard. | Local startup failure releases the attempt. Started synthesis counts even if the WAV fails validation. |

**What stayed separate.** A zero quote goes through consent and the guard. Missing pricing leaves only inspection. Keep the fal and WaveSpeed input checks local even though their control flow looks alike. A new provider that delivers recordings immediately can still satisfy the broader quoted port. Revisit the template if another provider needs a materially different sequence. Avoid adding switches for hypothetical providers.

**The race that changed the design.** In a temporary SQLite workspace a caller paused while obtaining a key after admission. A second connection used the same quoted contract, sent a $0.09 pair and received a controlled acceptance. Before the reply was saved, the first caller lost access. Previously [GenerateTakes](../src/bible_music/app/generation/generation.py) reported rejection and released $0.09 and two attempts. Now a [local refusal](decisions/0023-generation-authority-and-evidence.md#local-refusal-and-provider-rejection) can release only the exact fresh reservation. Replaying that sequence left the operation uncertain with $0.09 and two attempts held. If refusal commits first the later send fails. A confirmed provider rejection can still resolve uncertainty.

**Repeatable coverage.** [Generation progress](../tests/unit/domain/test_generation_progress.py) distinguishes the two kinds of refusal. [SQLite examples](../tests/component/storage_adapter/test_generation_progress.py) cover both commit orders. [Application examples](../tests/unit/app/generation/test_submission.py) exercise a zero quote, unavailable access, confirmed rejection, lost reply and interruption after commit. The [WaveSpeed exchange](../tests/component/generation_adapter/test_wavespeed_generation.py) calls the same public contract again before the first reply. The [accounting scenarios](../tests/acceptance/main/quoted_pair.py) now lose the reply through the shared coordinator too.

**Contention experiment.** For each quoted adapter a changed prompt after admission was refused. Four callers then raced on separate SQLite connections with the original quote. One caller reached the controlled POST and the other three were refused. An independent writer obtained the write lock during the POST and could observe committed uncertainty. After discarding the successful reply before saving it, we reopened the workspace and tried submitting and recovering again. Each operation remained uncertain with its full hold and no additional exchange. The experiment used temporary workspaces, synthetic keys and test transports. It cost $0.

**Verification.** 1,890 tests passed. The behavioral portfolio had 1,250 unit, 420 component and 58 functional examples. Lint and all ten architecture contracts passed. The focused domain mutation run passed with 2,771/2,859 confirmed kills. Generation progress had 119/120. Its survivor substitutes equality for identity on a status enum. The focused generation adapter run passed with 1,355/1,383 confirmed kills. The three submission and recovery modules scored 25/25 for WaveSpeed, 46/46 for fal and 94/95 for direct Mureka. The Mureka survivor substitutes identity for equality in the result count check during recovery. Both runs used history with all verdicts fresh. The producer reported a green full mutation run.

**For F15.** A local refusal releases the matching fresh reservation. A failed local refusal after a competing send leaves the operation uncertain. Reserved and uncertain both contribute the full hold once. Include both states when proving the balance laws. No new financial status, amount or schema change was needed for F14. In F17 preserve the narrow submission authority and keep recovery free of that capability.

## F15. Distill production accounting

**Implemented 26 December 2026.** The [production run](../src/bible_music/domain/production_run.py) decides which evidence counts once per operation. It retains admission, identity, attempt and repair policy. Its [run balance](../src/bible_music/domain/run_balance.py) is an immutable value derived in one pass. Name the cap, reserved, calculated and settled amounts explicitly when constructing one. It derives spending, commitments, available funds and overrun. There is no cache or second persisted total.

**Accounting laws.** [ADR 0002](decisions/0002-replaceable-workflow-steps.md#run-balance) explains why the three monetary columns add across disjoint sets of operations. Apply the cap once. Replaying a receipt for one operation preserves its contribution. Adding it as a second operation would double count. [Balance examples](../tests/unit/domain/test_run_balance.py) check conservation and complementarity at the cap and one billionth to either side. [Run examples](../tests/unit/domain/test_production_run.py) check attribution across kinds of work, replacement on settlement and the protection of another hold. An overrun can never exceed the sum of debits above estimates. Releasing an unrelated hold can clear an overrun while the original debit still exceeds its estimate.

**Storage boundary.** The [SQLite store](decisions/0010-local-sqlite-persistence.md#persisted-state) supplies its largest recordable amount through [composition](../src/bible_music/main/desktop.py). [Generation](../src/bible_music/app/generation/generation.py) checks the preview and the price returned by the final free check against that limit. An oversized price cannot reach admission or submission. [Application tests](../tests/unit/app/generation/test_generation.py) use a one-dollar limit independent of SQLite. [Storage tests](../tests/component/storage_adapter/test_production_runs.py) show that an oversized receipt rolls back and that two maximum receipts can reopen with an exact total larger than a column. [Provider pricing](../src/bible_music/generation_adapter/pricing.py) retains exact conversion. No schema or port change was needed.

**Offline experiments.** Reserve estimates of 0, 2 and 3 billionths under caps of 5, 6 and 7. For each operation choose reserved, uncertain, rejected, accepted or a settled debit from 0 through 6. All 3,993 states satisfied the balance and authority laws, including 448 exactly at the cap. Repeating each report had no effect. Reopening all six row orders produced the same balance in 23,958 reconstructions. Repeating the same state grid with generation, repair and listening gave identical F14 and F15 results for all 7,986 views, one run and one offer per state. Keep this bounded exploration separate from the small permanent examples.

With 100 accepted artist requests, counting iterations of the operations tuple gave these results. Both projected views were identical before and after. Counts include the other work the mappers do, such as counting slots. They exclude run construction and say nothing about elapsed time.

| Mapper | F14 `808427c` | F15 `ba4c0e1` |
| --- | ---: | ---: |
| [Production run](../src/bible_music/app/production_runs/mapping/run.py) | 14 | 4 |
| [Generation offer](../src/bible_music/app/generation/mapping/generation.py) | 10 | 2 |

**Verification.** 1,903 tests passed. The behavioral portfolio had 1,261 unit, 422 component and 58 functional examples. Lint and all ten architecture contracts passed. The initial domain mutation run exposed a missing example. A caller could pass four positional USD amounts after the keyword requirement was removed. The new example failed against that mutation and passed with the named arguments required. The focused domain rerun passed with 2,766/2,854 confirmed kills. Run balance scored 31/31 and production run scored 352/359. History was enabled. All 2,854 verdicts were fresh. The [runner](../scripts/_verification/mutation.py) saves new kills only when the gate passes. The full PyCharm mutation result is pending.

**For F16 and F17.** Format the exact billionths already in `AllowanceView` and `ProductionRunView`. Keep budget arithmetic out of Qt. Start with generation presentation values and preserve one editor lifecycle. Keep the availability of new offers independent of the history of existing work. At composition time the store supplies one `max_ledger_amount` for every generator using that ledger. Preserve that distinction when grouping generator capabilities in F17.

## F16. Separate arrangement and generation presentation

**Implemented 26 December 2026.** The [arrangement presenter](../src/bible_music/desktop_adapter/arrangement_presenter.py) owns the song, creative brief, approval, gateway calls and one busy and close lifecycle. Its immutable snapshot includes a [generation view](../src/bible_music/desktop_adapter/generation_presenter.py). Consent, exact amounts, history selection, progress and availability of Resume can now change without constructing a brief, starting RxPY or loading Qt. The [gateway](../src/bible_music/desktop_adapter/arrangement_gateway.py) maps each amount and operation field by name. A response to Generate or Resume carries a result. Only a refreshed history entry pairs that result with the current ability to resume. [ADR 0018](decisions/0018-reactive-desktop-presenters.md) explains why a second independent subscription would make approval changes harder to keep coherent.

| When the producer… | What stays together |
| --- | --- |
| Reopens a song | Show the last outstanding request, otherwise the last request. Display its progress even if the original generator is unavailable. Use the selected entry’s recovery capability independently of eligibility for a new offer. |
| Selects another request | The [controls](../src/bible_music/desktop_adapter/generation_controls.py) forward the index. The presenter supplies the label, progress and recovery target. The [editor](../src/bible_music/desktop_adapter/arranging.py) leaves unchanged preview text alone so the producer keeps their place. |
| Resumes a request | Keep the selected row when the ordered history refreshes in place. A new entry at the end of an existing history becomes the selection. Resume sends the run and operation IDs. |
| Changes directions or songs | Clear the old approval, preview, unsaved limits, history and consent together. Closing during work waits for the follow-up inspection, even on error. |

**Evidence.** [Headless examples](../tests/unit/desktop_adapter/test_generation_presenter.py) cover refusal, unavailable recovery, exact estimates, disputed receipts and zero-price consent. [Editor examples](../tests/unit/desktop_adapter/test_arrangement_presenter.py) cover the busy and approval boundaries. A [Qt regression example](../tests/component/desktop_adapter/test_arranging.py) caught a selection change rewriting both read-only documents. The editor now replaces only changed text.

**Offline comparison.** Against F15 (`ae7e47f`), cross ten offers with six histories, three attempt limits, six caps and both preview choices. Open the song, set the limits, choose the preview, try Generate twice and request close. Across 2,160 cases the compared display fields matched in all 14,736 snapshots and the fake gateway received the same 888 consents. This exercise covers presentation through dispatch. The existing desktop examples cover completion and restart.

**Verification.** 1,918 tests passed. The behavioral portfolio included 1,275 unit, 423 component and 58 functional examples. Lint and all ten architecture contracts passed.

**Mutation findings.** The full run exposed four gaps. Clearing a history selection must clear progress and the recovery target and leave the controls with no row selected. The [inspection](../tests/unit/app/generation/test_generation.py) and [history](../tests/unit/app/generation/test_recovery.py) contracts must stay immutable, including recovery permission. The [quoted submission contract](../tests/unit/app/generation/test_submission.py) requires providers to implement preparation and declares the guarded submission method final for type checkers. Python still permits overrides at runtime.

All four files passed focused reruns with 310 fresh verdicts. The generation presenter went from 264/279 to 270/279. The application queries, views and submission template reached 6/6, 20/20 and 5/5 respectively. The full mutation suite has yet to run again with these examples.

**For F17.** Keep recovery available for an earlier generator independently of the current preference. Preserve the distinction between an installed generator that can only prepare a preview and one that can submit. The desktop consumes the application's decisions about both actions. Keep generator registration checks at composition and use the ledger’s one storage limit for every generator. The [tooling sidequest](#tooling-sidequest-change-by-component) remains independent.

## F17. Check generator composition

**Implemented 26 December 2026.** An [installed generator](../src/bible_music/main/desktop.py) groups the display label, one option for new work and its recovery factory. The [selection](../src/bible_music/app/generation/generation.py) indexes each identity once. It rejects duplicates across free, preview-only and quoted configurations. A quoted option pairs its own preparation and submission. A missing price still permits inspection. The [installation rules](decisions/0022-provider-settings-and-credentials.md#installing-generators) belong to composition. The domain continues to preserve provenance.

**What failed before.** Two registrations of the same kind silently kept the last one. A submitter from another provider could leave an intended paid route looking like a deliberate preview. A recovery client for the wrong provider could survive startup until the first Resume. The [application examples](../tests/unit/app/generation/test_generation.py) cover all six pairings of duplicate options and distinguish providers of the same model. The [desktop tests](../tests/unit/main/test_desktop_entrypoint.py) exercise speech, inspection-only Mureka, and all three injected services together without opening the keychain or contacting a provider.

**Limits.** Startup checks the identity of a locally constructed recovery client. It cannot establish access to a remote job. Resume still checks each fresh client against the saved operation, independently of the workspace preference. The [WaveSpeed restart examples](../tests/acceptance/main/test_wavespeed_generation.py) cover changing preferences and reopening without the original generator. Keep submission authority out of recovery. No change to the ledger limit, domain, persistence, ports or live enablement.

**Offline experiment.** Exercise the desktop composition with all eight subsets of direct Mureka, fal and WaveSpeed services. For each, inspect speech and all three O2 identities as saved preferences under two simulated ledger ceilings. All 64 offers matched expectations. With zero read costs and example prices of $0.10, $0.045 and $0.07, a $1 ceiling allowed each injected service to quote. A $0.044999999 ceiling left each at inspection only. Absent fal and WaveSpeed remained unavailable. Direct Mureka without a service still supported inspection. Speech stayed free. No credential read, session or admission was needed. [F18](#f18-improve-test-vocabulary-isolation-and-cost) turned this experiment into an executable specification.

**Verification.** 1,935 tests, lint, portfolio, 130 architecture tests and ten import contracts passed. The 1,773 behavioral examples comprise 1,292 unit, 423 component and 58 functional tests. Focused mutation runs used history with 246 fresh verdicts and zero reused kills on the final run. Desktop composition went from 24/26 to 26/26. Generation went from 204/220 to 215/220. Full mutation verification awaits the producer’s log.

**Mutation findings.** Two distinct but equal identities must work even when preparation and recovery use different objects. Freeze a checked installation to preserve the pairing. Follow the existing `BillableWork` convention for the generator option union. A lazy type alias left eleven invalid operator substitutions unevaluated. The five remaining application survivors touch the keyword-only separator, two private frozen records and two comparisons of offer kinds. Only free and quoted proposals can carry a quote into that comparison today. Revisit it if another kind gains a quote.

## F18. Improve test vocabulary, isolation and cost

**Implemented 26 December 2026.** The [installation matrix](../tests/functional/main/test_generator_installations.py) exercises the real desktop wiring, Settings and generation inspection. Eight subsets of three optional services × two ledger ceilings give 16 functional Q1 cases. Each inspects four saved preferences in named subtests. The 64 checks took 0.63 seconds in one focused run including collection. Suppressing fal when WaveSpeed was installed in a temporary copy broke exactly the four affected configurations.

| Saved preference | Service absent | Installed, price fits | Installed, price too large |
| --- | --- | --- | --- |
| macOS speech | Always installed | Free | Free |
| Direct Mureka O2 | Inspect | Quote two performances at a maximum | Inspect |
| fal O2 | Unavailable | Quote one performance at an estimate | Inspect |
| WaveSpeed O2 | Unavailable | Quote one performance at an estimate | Inspect |

The [nine recovery examples](../tests/unit/main/test_desktop_entrypoint.py) cross free, preview-only and quoted options with absent, matching and mismatched recovery. Only preview may omit recovery. Keep [duplicate identities and mismatched submission](../tests/unit/app/generation/test_generation.py) at unit scope. The matrix checks Settings choices, installed recovery, preview identity and offer terms without credentials, sessions or admission. It adds no work to each mutant’s owning unit and component suite. Keep [WaveSpeed](decisions/0014-acceptance-test-driven-development.md#choosing-a-representative-adapter) for the representative desktop journey, the [quoted pair](../tests/acceptance/main/quoted_pair.py) for distinct multi-result behavior and the individual HTTP contracts for provider details. Revisit permutations before enabling a second paid route.

**Storage examples.** Each example owns a fresh in-memory database. The [shared song](../tests/fixtures/approved_song.py) can stop at a plan, save an approval or render its request. [Approvals](../tests/component/storage_adapter/test_arrangements.py), [admission](../tests/component/storage_adapter/test_generation_admission.py), [progress](../tests/component/storage_adapter/test_generation_progress.py), [registration](../tests/component/storage_adapter/test_generation_registration.py) and [deletion](../tests/component/storage_adapter/test_generation_deletion.py) can now change separately. Keep one sequence when reopening, rollback or replay is the promise. Deleting one saved take prevents its replay while its sibling still resolves to the original. A separate example checks that a plan stays protected until the last pending recording is resolved.

Use [exact dollar strings](../tests/fixtures/money.py) for ordinary worked amounts. The $3 hold settled at $1.75 now exercises those actual amounts. The old example used 3,000 and 1,750 billionths. Keep raw billionths for one-unit differences, mapping and limits. The [helper tests](../tests/quality/test_money_examples.py) reject fractional billionths instead of rounding.

**Cost of a local edit.** In isolated copies, start with empty history for `production_runs.py` and `takes.py`. Rename only the test for the run that paid for planning and rerun the same mutations against the owning storage suite with that copy’s history.

| Layout | Fresh baseline | Reused after rename | Fresh after rename | Confirmed kills |
| --- | ---: | ---: | ---: | ---: |
| Combined | 368 | 73 | 295 | 366/368 |
| Split | 368 | 108 | 260 | 366/368 |

The edit saved 35 executions, about 12% of the original rerun. [History](../scripts/_verification/mutation_cache.py) can reuse an attributed kill across a changed snapshot when the shared inputs, mutated source and killing test file still match. In the split baseline 76 kills belonged to the edited file, 182 had no recorded killing test and two mutants survived. All 260 needed fresh verdicts. Attribution depends on which test fails first. These counts describe one edit. Imported Python helpers can change without changing the killing file, so use fresh verdicts when a shared fixture changes behavior.

**Mutation review.** Both layouts reached 243/244 for production runs and 123/124 for takes. The two identity substitutions still survive. [Progress](../src/bible_music/domain/generation_progress.py) reuses the immutable recording tuple on repeated reports, and SQLite’s disk-full error code is a small integer on the tested CPython build. Keep value comparisons. The [F13 revised-price example](../tests/unit/app/generation/test_generation.py) killed both identity substitutions for request and work. Fresh runs confirmed 215/220 for generation and 26/26 for desktop composition. The five application survivors are described in [F17](#f17-check-generator-composition).

**Verification.** 1,967 tests, lint, portfolio, 130 architecture tests and ten import contracts passed. The 1,801 behavioral examples comprise 1,298 unit, 429 component and 74 functional tests. The full mutation run awaits the producer’s log.

**Scope of the result.** The matrix illustrates *non-interference* at the composition boundary. Hold the approved song, ledger ceiling, prices and preference fixed. Toggling an unrelated service preserves the selected offer’s kind, price, basis, performance count and confirmation availability wherever applicable. Settings choices and the set of recovery routes can change. This is a bounded observation about wiring, outside the domain. The [domain review](#f19-identify-and-test-domain-laws) uses the same technique of fixing the inputs and naming the observations that must stay invariant.

## F19. Identify and test domain laws

**Implemented 26 December 2026.** The existing decisions held. The review changed explanations and executable examples. Producer authority, persistence, dependencies and algorithms remain unchanged.

### Finding a rule when changing it

Start at the type or method that makes the decision. Its docstring gives the local guarantee, assumptions and a small example. Use the linked tests below to challenge it. Keep longer arguments that depend on several owners with the decision that brought them together. The [glossary](domain/ubiquitous-language.md) supplies the producer’s vocabulary and the [conditional authority reference](domain/conditional-authority.md) explains which actions remain available. Neither needs a parallel collection of proofs.

[RunBalance](../src/bible_music/domain/run_balance.py) is the worked example. A caller can see both equations in Python help. At the cap a cent of available funds and a cent of overrun would balance the books while inventing spending authority. [The test](../tests/unit/domain/test_run_balance.py) checks both equations at the cap and one billionth to either side. Explaining *why an overrun requires an underestimated debit* also needs the ledger, pricing basis and admission rules. Follow the docstring to [ADR 0002](decisions/0002-replaceable-workflow-steps.md#run-balance) for that derivation.

### Domain laws and examples

| Owner and examples | What follows | Where the claim stops |
| --- | --- | --- |
| [Passage preview](../src/bible_music/domain/passage_plan.py) · [Cuts and pins](../tests/unit/domain/test_passage_plan.py) | Requiring verse ends intersects the allowed positions with the verse ends. For a fixed source, policy and valid pins, a legal endpoint leaves a bijection between subsets of free legal cuts and ordered partitions. In the [worked passage](decisions/0004-song-passages-and-creative-authority.md#where-could-a-song-end), end at 17, allow semicolons and pin 12. Optional cuts 8 and 15 give four partitions. | Every pin and the endpoint must qualify. With verse ends required, pin 8 is legal but stopping at 12 leaves zero partitions. Count distinct partitions, even if the artist also suggests a pinned cut. |
| [Lyric sequence](../src/bible_music/domain/arrangement.py) · [First uses](../tests/unit/domain/test_arrangement.py) | Removing each first-use span from the remaining positions exactly once establishes disjointness. An empty remainder establishes coverage. A chorus can come first in the performance even if its words come last in the source. | Singing the first “sing” twice can reproduce “sing sing” verbatim while omitting the second position. Neither a repeat nor an echo fills the gap. One position can also produce several lyric words. |
| [Generation progress](../src/bible_music/domain/generation_progress.py) · [Report order](../tests/unit/domain/test_generation_progress.py) | Immediate replay of a successful report is idempotent. After acceptance, independently valid results and a separate receipt commute. They give the same progress as the combined report, even for a [same-job dispute](decisions/0023-generation-authority-and-evidence.md#evidence-transitions). | Results alone need prior acceptance. The first final list fixes order even if a replay reverses the same IDs. The first admissible debit stands when the same job later reports another amount. Replaying an old uncertainty after acceptance fails. |
| [Take](../src/bible_music/domain/take.py) · [Repair lineage](../tests/unit/domain/test_take.py) | The original and its repairs form a rooted tree. Registration gives a topological order. A repair’s parent can be any earlier revision of the same take. | Reopening a child before its parent fails even if both are present. Sibling repairs admit either order, but their [recorded order](decisions/0010-local-sqlite-persistence.md#persisted-state) can decide a tie. |
| [Vocal alignment](../src/bible_music/domain/overlapping_lyrics.py) · [Overlapping parts](../tests/unit/domain/test_vocal_alignment.py) | Each voice is an ordered chain. Two overlapping two-word lines admit six interleavings. The existing examples exercise every interleaving for four pairs of lengths. | Occurrences can sound identical. Two possible matches for a heard word may belong to different optimal alignments. A single observation cannot confirm both voices. |
| [Finalist list](../src/bible_music/domain/finalist_list.py) · [Limits and ties](../tests/unit/domain/test_keeper_selection.py) | For fixed ordered reviews, song passage and rubric, the limit selects a prefix after ranking and taking the best revision per take. Increasing the limit preserves every earlier entry. Once all eligible takes appear, the list stops growing. | Compare entries across distinct list identities. Reversing tied reviews can change the winning revision. [Ranking a shortlist again](decisions/0004-song-passages-and-creative-authority.md) reproduces its entries but cannot reveal a missing competitor. |

### Bounded offline checks

These were one-time searches for counterexamples. The general arguments depend on the rules above. Keep the small distinguishing cases in the regular suite.

- **Planning.** Use each of the six combinations of ending and verse flag once inside the source. Vary the final word across the same six combinations, apply all six policies and vary pins and proposals independently over all subsets. Of 147,456 previews, 25,860 were valid. Each of the 2,304 combinations of source, policy and pins gave the predicted number of distinct partitions.
- **Coverage.** For three identical words, try one to three first uses drawn from all six nonempty spans, allowing duplicates. Exactly 11 of 258 sequences covered each position once. There is one way to use the whole span, four ways to order two pieces across either cut and six permutations of the three single words.
- **Evidence.** Start from the [two-choice reservation](../tests/unit/domain/test_generation_progress.py) with a maximum of 300 billionths. Combine 19 evidence variants with seven result lists. Start with four variants (no evidence, reserved, uncertain, rejected). For each of three job identities (absent, job A, job B), try acceptance and settlements of 0, 175, 300 and 301 billionths. Vary results across unknown, empty, either single result, both orders and one list with a duplicate. Explore every reachable progress value under these reports, without registration or loss. Across 195 states, immediate replay preserved all 5,762 successful transitions. From already accepted states, 3,510 valid reports contained both results and acceptance or settlement evidence. Splitting each report and applying its parts in either order reproduced the combined result.
- **Order.** For two branches of two repairs each, six of 24 registration orders preserved parent precedence. Separately, permute six reviews including an original, its repair and a second take all scoring 92, two other takes scoring 36 and zero, and an ineligible recording. Limits one through six gave 4,320 checks of prefix preservation and re-ranking the selected reviews.

**Test feedback.** Isolated changes that discarded a cut before a pin, relied on sung word count, sorted results, dropped a late receipt, replaced a debit, truncated before grouping takes or accepted a future parent each failed the relevant example. The ranking test now specifies the full order once and checks the smaller limits against it. The existing vocal and balance examples already distinguished the important cases.

**Verification.** All 1,982 tests passed, including 483 domain tests. The behavioral portfolio had 1,313 unit, 429 component and 74 functional cases. Lint, 130 architecture tests and ten import contracts passed. The producer’s full mutation run confirmed 8,190 of 8,380 kills across 124 files, including 2,766 of 2,854 in the domain. All verdicts were fresh and every file cleared its configured floor.

**Handoff.** Use the replay examples when testing [workspace recovery](decisions/0024-workspace-generation-recovery.md), particularly when a provider reports deletion after identifying a result. The [F18 installation matrix](#f18-improve-test-vocabulary-isolation-and-cost) remains a separate observation about composition.

## Tooling sidequest. Change by component

**Optional · Small–moderate · High.** Complement [ADR 0015](decisions/0015-observed-module-dependencies-for-futures-reviews.md) with a local Git report. The module map shows which files import each other. A change history shows which components actually changed together. Begin with a table of commits and counts by top-level component under `src/bible_music`. Include commit subject, a range summary and a way to inspect paths. Separate tests, schema, documentation and generated output. Count distinct paths in a range separately from the sum of per-commit touches. State the merge and rename conventions.

| Baseline range | Distinct production Python paths | Observation |
| --- | --- | --- |
| `9ca7601..ec2e3cc` · fal | 5 | Four generation adapter files and desktop composition |
| `ac7cc70..31ccf71` · WaveSpeed | 11 | Ten generation adapter files including shared O2, HTTPS and PCM work, plus desktop composition |
| `31ccf71..9a95a80` · exact USD | 20 | Domain 2, application 8, desktop 2, generation 7, storage 1. The SQL schema and 24 test files changed too. |

Reproduce these endpoint comparisons with `git diff --name-only START END -- src/bible_music` and count Python files. Both provider changes left domain, application, desktop adapter and storage untouched. The monetary change crossed those boundaries for a business reason. Use the distinction to investigate coupling. Consider a heat map or advisory report for frequently changed presenters, collaborator counts and size trends. Check concrete findings against known cases before proposing any lint gate. A line count cannot establish a violation of single responsibility.

## Verification and handoff

Use the [Python 3.13 setup and verification guide](../README.md#offline-verification). Run focused checks for each changed owner and affected consumers. A typical domain change starts with the first command. Substitute the relevant package for focused mutation runs. Finish with the full behavioral, portfolio, lint and architecture gate and check mutation evidence for the completed changes.

```sh
bash scripts/verify.sh --package domain --scope unit,component
bash scripts/verify.sh --package domain --nfr mutation
bash scripts/verify.sh --scope unit,component,functional,nfr --nfr portfolio,lint,architecture
```

Keep mutation history enabled. A changed input can invalidate earlier kills. Read the log for per-file scores, incomplete results and fresh versus cached verdicts. Follow [AGENTS.md](../AGENTS.md#modules-and-verification) for the verification workflow. Refresh the [module map](decisions/0015-observed-module-dependencies-for-futures-reviews.md) after source changes.

**Baseline before F1.** At the end of feature cycle 1 (`d38e1c5`), 923 tests passed and all nine architecture contracts held. The preceding full mutation run had one file below threshold. A focused domain rerun after the fix passed with 213 of 217 confirmed kills for `arrangement.py` against a 98% floor.

As each cycle closes, update its status and record the decision, supporting examples, verification result and any remaining work here. Keep durable domain decisions in the glossary and relevant ADRs. Leave the next open item easy to find after a context reset.
