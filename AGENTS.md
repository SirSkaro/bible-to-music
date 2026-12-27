# Engineering Bible Music

Bible Music is a local Scripture music production workbench. Its producer directs an artist, auditions recordings and chooses the performance people will use to memorize the passage. Build an offline, inspectable path through each use case. The offline review examples seed registered takes or saved reviews in SQLite and supply recorded observations through the listener port.

## Workflow and product rules

**Stay within the requested workflow.** Add producer-facing actions, controls, and alternate entry points only when the user explicitly asks for them. Never add a workflow that imports a local recording as a new take, including as a demo, fallback, or workaround for missing generation. Seed registered takes in test fixtures for offline examples. A repaired WAV belongs to an existing take as a new audio revision.

1. **Plan the passages.** Resolve the producer’s source passage in the chosen translation and edition. Reject nonexistent ranges such as Titus 4. Validate fixed, partially pinned and artist-proposed cuts identically. Song passages must cover the source once, contiguously and in order. Choose sentence ends, sentence ends or semicolons, or any whole word. Intersect this with an optional verse-end requirement. Validate the final source endpoint too. Expose the offending position and legal alternatives when there is a conflict.
2. **Arrange the expected performance.** For each song passage the producer independently fixes, guides or delegates structure, genre and prompt. Latitude varies choices still open to the artist. A fixed prompt passes verbatim. Surface conflicts between fixed directions before submission. Preserve source-span provenance, section placement and voice. Support repeated Scripture choruses, a single terminal chorus, and an explicitly authorized shared custom refrain. Mark intentional repeats, echoes and simultaneous lines. Account for source coverage before generation.
3. **Generate takes.** Each new full performance is a distinct take with the arrangement it performed. Atomically reserve the full request price against the run and the requested generation slots against the song passage. Preserve whether the price was a maximum or an estimate. Acceptance counts the entire price as calculated expenditure and every full-song choice as an attempt. A confirmed debit replaces the calculation. Reconcile uncertain submissions under the original operation identity. Preserve caps and producer-fixed inputs across retries.
4. **Hear, compare and repair.** Give the blind listener only a neutral identifier and the audio. Compare its observation to the arranged performance. Give a targeted listener the exact revision, arrangement, brief and active producer rubric. Distinguish full-mix and isolated-vocal evidence. A finding identifies what the producer should audition and may have precise, approximate, inferred or unknown timing. A local edit or region regeneration creates another audio revision of that take. Review the whole new mix and the joins before ranking.
5. **Rank and audition.** Pool eligible revisions for the same song passage across arrangements and genres under the same rubric version. Return the strongest N, default three, at most one revision per distinct take. The producer may hear three takes from one genre. Preserve the chosen keeper’s exact audio revision for WAV export. In the main desktop workspace show progress, spend/reservations, attempts, QA model, playback and selection. Keep credentials in Settings via secret references.

## Domain-driven design

Use Eric Evans’s ubiquitous language in use cases, examples, tests and producer-facing controls. Use *source passage* for the full selection and *song passage* for one song’s portion. A *take* survives a repair. An *audio revision* is the particular performance file under review. A *keeper* is the revision the producer actually chose. “A producer repairs a take and auditions its new audio revision” is a useful acceptance test name in prose.

An aggregate root owns the invariants that must hold in a single change. The **passage plan** validates the partition. The **arrangement** validates lyric origins and permitted placements. The **production run** grants budget and attempt reservations together. The **take** preserves its revision lineage. A **take review** binds evidence to an exact version. The **finalist list** enforces common passage, comparable rubric and distinct takes. Refer across these boundaries by root identity and immutable version or range values. Use a value object when equality is determined by its contents. Keep storage rows, SDK objects and Qt types outside the model. Update the glossary, single-canvas drawing, preview and affected acceptance examples when a term, boundary or invariant changes. [Domain model](docs/domain/domain-model.drawio) · [Glossary](docs/domain/ubiquitous-language.md) · [Eric Evans, DDD Reference, mirrored copy](https://studylib.net/doc/26315235/ddd-reference-2015-03)

## Architecture and design standards

Use a Python modular monolith. The domain makes decisions. Group use cases in `app` subpackages such as `take_review` and `passage_planning`. Name top-level adapter packages for their responsibility, as in `storage_adapter`. Application use cases orchestrate the domain and own the ports they call. PySide6 is a driving adapter. Mureka, the listener, local SoundCraft editing, storage and credentials are driven adapters. Keep managed workspace data, including recordings, in the workspace's SQLite database. The producer chooses the database location and can export copies of recordings. Source dependencies point inward even when runtime control flows out to an injected provider.

> There is currently no production data requiring backward compatibility. Design the domain around valid business states. Allow breaking persistence changes where they materially improve the design.

Maintain the current workspace schema in `storage_adapter`. A breaking change can require a fresh development workspace. Skip numbered upgrades and compatibility branches for earlier schemas. Preserve transactions, foreign keys and the ability to reopen a compatible workspace. [SQLite policy](docs/decisions/0010-local-sqlite-persistence.md#development-schema-policy)

Declare inbound and outbound ports as application-owned protocols shaped for the inner layer. Inbound use cases accept one immutable command or query and return an immutable application view. Requests can name aggregates by reference and reuse approved domain value objects. Outbound methods use primitives and domain types. Use typed mapping functions to project domain results. Validate required view fields for presence and leave business invariants in the domain. Exercise the contracts through use-case, mapping, and architecture tests. [ADR 0001](docs/decisions/0001-python-modular-monolith.md) · [ADR 0007](docs/decisions/0007-command-query-separation.md) · [ADR 0008](docs/decisions/0008-application-view-mapping.md) · [ADR 0011](docs/decisions/0011-port-contracts.md)

Annotate parameters, return types, and contract fields across source, tests, and scripts. The containing class supplies the types of `self` and `cls`. [ADR 0006](docs/decisions/0006-python-type-hints.md)

Use the [local futures skill](.agents/skills/futures/SKILL.md) once a feature passes its relevant behavioral checks and either the user requests a futures round or the team is reviewing the implementation or tests in preparation for a concrete follow-on change, such as adding a second listener. For a futures round, start with a concrete design problem in the [futures roadmap](docs/futures.md) or the requested change. Trace which modules and tests it affects. Use the [local TDD skill](.agents/skills/tdd/SKILL.md) while implementing the current behavior or fixing a failing example. [Kent Beck, Features Versus Futures, 13:45](https://www.youtube.com/watch?v=AZn7JZiNetA&t=825s) · [Why Does Development Slow?](https://newsletter.kentbeck.com/p/why-does-development-slow)

| SOLID principle | Apply it in a change |
| --- | --- |
| **Single Responsibility Principle (SRP)** | Separate the publisher’s text parser from the producer’s cut-eligibility policy. Ask whose decision would cause each to change. |
| **Open/Closed Principle (OCP)** | Add a new listener behind the current review port. The same comparison examples should pass without a new provider branch in the use case. |
| **Liskov Substitution Principle (LSP)** | Run the same consumer contract against replay and live adapters. Both accept the same valid input and honor revision identity, timing precision and failure semantics. |
| **Interface Segregation Principle (ISP)** | Define the smallest useful contract for each caller. Playback needs seek/play. A repair client needs render. Split a broad audio interface when callers use different capabilities. |
| **Dependency Inversion Principle (DIP)** | Define the listener protocol and its observation at the application boundary. Inject the implementation. Keep SDK imports and response translation inside the adapter. |

| Component Cohesion + Coupling Principles | Apply it in a change |
| --- | --- |
| **Reuse/Release Equivalence Principle (REP)** · cohesion | If consumers reuse an extracted review contract, version its mutually required types as one release. Keep the monolith’s release unit until extraction has a consumer. |
| **Common Closure Principle (CCP)** · cohesion | Put rules that change for one producer decision together. A new permitted ending should be implemented once and used by both manual and artist planning. |
| **Common Reuse Principle (CRP)** · cohesion | Keep the review contract usable by a headless replay. An import of that contract should never require installing desktop or editing tools. |
| **Acyclic Dependencies Principle (ADP)** · coupling | Break a GUI ↔ review import cycle by returning a finding or using an application-owned port. Verify the direction through Import Linter. |
| **Stable Dependencies Principle (SDP)** · coupling | Make replaceable providers depend on the policy and contracts relied on by many callers. Aim dependency arrows toward components with greater responsibility to dependents. |
| **Stable Abstractions Principle (SAP)** · coupling | At stable extension seams, let consumers depend on an abstraction that admits the needed variation. Keep ordinary immutable values concrete. |

Use these principles to explain a consequential design choice in terms of the behavior and the likely next change. [Robert C. Martin, Clean Architecture, chapters 7–11, 13–14](https://www.pearson.com/en-us/subject-catalog/p/clean-architecture/P200000009528/9780134494326) · [The Dependency Rule](https://blog.cleancoder.com/uncle-bob/2012/08/13/the-clean-architecture.html)

## Modules and verification

Skip tests and verification gates for documentation-only changes. Review the diff and check affected links or examples as appropriate.

For code changes, use the Python 3.13 environment described in the [README](README.md#offline-verification). Focused gates are sufficient during development and for code changes that do not complete a feature. Select checks that cover the changed components and affected downstream behavior or contracts. When building a feature from the domain up, run focused domain checks after changing the domain, then run focused application and affected downstream checks as you wire in each layer.

For final feature verification, run the full pytest suite and the portfolio, lint and architecture checks.

```sh
bash scripts/verify.sh --scope unit,component,functional,nfr --nfr portfolio,lint,architecture
```

Ask the producer to run [Mutation Tests](.run/Mutation%20Tests.run.xml) in PyCharm and share the `Log:` path printed in the Run window. Read the mutation result from that log before declaring the feature verified. While waiting for the log, report mutation verification as pending. The no-argument gate includes mutation testing, so use the explicit selectors above for the agent's final check.

The default output is one line with the result and the path to the full console log in the system temporary directory. The command preserves the failing exit code. Read only the relevant section of the log when you need test failures, per-file mutation scores or timings. Put `--verbose` first to stream the full output, as in `bash scripts/verify.sh --verbose --nfr mutation`.

Mutation runs reuse confirmed kills from `.pytest_cache/bible-music-mutation.json` by default. Set `BIBLE_MUSIC_MUTATION_HISTORY` to another path to use a separate history file or set it to `off` to execute every mutant. Set `BIBLE_MUSIC_MUTATION_REPORT` to a local file path when you need individual Cosmic Ray results in JSONL. [Mutation history usage and limits](README.md#offline-verification)

Prefer the lowest test scope that can prove the behavior. Mark pytest cases by execution group and Marick quadrant. App unit tests can exercise one use case with real domain policy and outbound doubles. Set up prerequisites through fixtures or port doubles. Storage component tests that need SQL use a fresh in-memory SQLite database. [ADR 0012](docs/decisions/0012-test-scope-and-quadrants.md)

Use these commands for focused verification.

```sh
bash scripts/verify.sh --package storage_adapter
bash scripts/verify.sh --package app --scope unit,component --quadrant q1,q2
bash scripts/verify.sh --package main --scope functional
bash scripts/verify.sh --acceptance
bash scripts/verify.sh --scope nfr
bash scripts/verify.sh --nfr portfolio,architecture
bash scripts/verify.sh --package storage_adapter --nfr lint,mutation
```

Scope and quadrant select pytest cases. Use `--nfr` to select standalone checks explicitly. The runners in `scripts/_verification/` are internal to `verify.sh`.

The defaults are a 95% confirmed mutation kill floor per covered file and a McCabe complexity cap of 10 per function. Up to four mutation workers run in separate temporary copies. Each worker mutates one file at a time and uses the owning package's unit and component tests. A file threshold takes precedence over a package threshold, then the default. Configure overrides and record their reasons in `pyproject.toml`. [Mutation policy](docs/decisions/0003-replay-and-live-evaluation.md) · [Lint policy](docs/decisions/0009-python-lint-rules.md)

The full gate and `--nfr portfolio` check the full behavioral portfolio. The default bounds are at least 70% unit, at most 25% component, and at most 5% functional. The denominator includes only these three groups. Configure each bound in `pyproject.toml` under `tool.bible-music.verification.test-portfolio`. Missing or conflicting scope and quadrant markers fail collection. [Portfolio policy](docs/decisions/0012-test-scope-and-quadrants.md)

## When to open another file

Consult the [architecture diagram](docs/architecture.drawio) when planning or reviewing a package boundary, cross-package import, port ownership change, or composition root wiring change. Update **Source dependencies** when a package, layer, direct dependency, or illustrated port relationship changes. Check arrows against source imports and the Import Linter contracts. Update **Offline take review (runtime)** when a change alters the collaboration shown there, including how the screen opens a take, saves or reopens a review, or retrieves an audio revision.

| If the change involves… | Open this file for… |
| --- | --- |
| Naming, identity, versioning or transaction ownership | [Glossary](docs/domain/ubiquitous-language.md) and [editable domain model](docs/domain/domain-model.drawio) for meanings, root boundaries and invariants. |
| Changing a rule with a known mathematical property | Start with the owning type or method’s docstring and its [executable examples](docs/futures.md#f19-identify-and-test-domain-laws). Follow the relevant ADR for reasoning that spans several types. |
| Aggregate root creation, ID assignment or reconstitution | [ADR 0016](docs/decisions/0016-explicit-aggregate-lifecycle.md) for factory contracts, invariant validation and storage-only reconstitution. |
| A module, port, adapter, cross-layer import or new dependency | [ADR 0001](docs/decisions/0001-python-modular-monolith.md) for dependency direction and the cost of introducing a boundary. |
| Billable work, retry, repair, resumption, persistence or a new workflow branch | [ADR 0002](docs/decisions/0002-replaceable-workflow-steps.md) and [production workflow](docs/workflows/production.md) for operation identity, limits and routing. |
| A change in a test gate, listener inputs, rubric or evaluation method | [ADR 0003](docs/decisions/0003-replay-and-live-evaluation.md) for the boundary between software evidence and listening evidence. |
| Dependency pins or verification platforms | [ADR 0005](docs/decisions/0005-reproducible-development-builds.md) for the dependency policy and update procedure. |
| Python annotations or type-checking policy | [ADR 0006](docs/decisions/0006-python-type-hints.md) for coverage and verification. |
| A use case's effects or request type | [ADR 0007](docs/decisions/0007-command-query-separation.md) for command and query conventions. |
| Mapping a domain result to an application view | [ADR 0008](docs/decisions/0008-application-view-mapping.md) for projection ownership and tests. |
| Ruff rules, lint exceptions, formatting or complexity | [ADR 0009](docs/decisions/0009-python-lint-rules.md) for rule selection and verification scope. |
| SQLite, a persistence adapter or a schema change | [ADR 0010](docs/decisions/0010-local-sqlite-persistence.md) for schema ownership, workspace initialization and transactions. |
| The desktop take-review screen, recorded listener evidence or playback | [ADR 0013](docs/decisions/0013-offline-desktop-take-review.md) for the offline entry point, revision binding and verification. |
| Inbound or outbound method signatures | [ADR 0011](docs/decisions/0011-port-contracts.md) for interface ownership and contract types. |
| Adding or reviewing a contract that accepts a new entity kind, or infers a business role or action from an ID, input shape, flag, or lookup | [ADR 0020](docs/decisions/0020-dedicated-business-contracts.md). Name each entity’s role. Check whether every accepted input supports the same action and guarantees. Give distinct actions dedicated contracts. |
| Choosing a test boundary, double, or marker | [ADR 0012](docs/decisions/0012-test-scope-and-quadrants.md) for the pyramid, scope, and purpose. |
| Cut positions, creative authority, authorized lyrics or finalist eligibility | [ADR 0004](docs/decisions/0004-song-passages-and-creative-authority.md) for conflicts, fixed choices and selection. |
| Specifying new or changed producer-facing behavior, or adding or changing an acceptance scenario, its protocol, driver, or setup fixture | [ADR 0014](docs/decisions/0014-acceptance-test-driven-development.md) for writing the executable example first and keeping setup independent of the production action. |
| Implementing or repairing an observable behavior | [Local TDD skill](.agents/skills/tdd/SKILL.md). Use a public use case, aggregate or adapter contract. Take one failing example through green and refactor. |
| Implementing a durable LangGraph adapter | [Local LangChain skill](.agents/skills/langchain-build-agent/SKILL.md). Verify APIs against the installed, locked package. The application owns business transitions. |
| Changing what a runtime reviewer listens for or comparing actual listeners | [Producer’s rubric](docs/listening-rubric.md) and [evaluation procedure](docs/workflows/listener-evaluation.md). Pass the chosen rubric explicitly to targeted review. Keep held-out answers out of model inputs. The producer supplies judgments, weights and eligibility cutoffs. |

**First product change.** Implement the smallest offline take review. Use synthetic lyrics, one genuinely omitted word with evidence from its neighboring words, and one authorized chorus repeat. Return the audition window through the use case and accept the repeat. Follow it with a passage-boundary preview using the [worked examples in ADR 0004](docs/decisions/0004-song-passages-and-creative-authority.md#worked-examples-of-song-boundaries), including conflicting pins and an invalid terminal endpoint.
