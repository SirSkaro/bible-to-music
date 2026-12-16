# Bible Music futures roadmap

**The futures round for [offline arrangement](roadmap.md#1-creative-direction-and-arrangement) is complete.** Resume the feature roadmap with [artist-proposed song boundaries](roadmap.md#2-artist-proposed-song-boundaries). The producer’s pins and ending policy still apply to every proposed cut, including the final endpoint.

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
