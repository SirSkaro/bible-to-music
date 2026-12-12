# ADR 0011 · Design ports for the inner layer

**Decision.** The inner layer owns each port and defines the interface it can use directly. The application owns its inbound and outbound protocols. Drivers translate outside requests to inbound commands or queries and consume immutable application views. Views let the domain model evolve independently of its consumers. [ADR 0001](0001-python-modular-monolith.md) · [ADR 0007](0007-command-query-separation.md) · [ADR 0008](0008-application-view-mapping.md)

**Inbound contracts.** Reuse approved immutable domain values in requests. `BrowseTakesQuery` uses `SongPassage` to constrain browsing by both the passage plan revision and the edition-bound Scripture range. This identity determines which takes open through a saved song passage and which appear under **Existing takes**.

**Outbound contracts.** Express the external capability in the language the application uses to coordinate domain decisions. Use primitives and domain types for arguments and results. The review store accepts a `TakeReview` in `save_if_absent` and returns the review recorded under its identity. A lookup can express absence explicitly. The Scripture lookup returns a `BibleEdition` and a `ScriptureRange`, which supply passage planning's input. Choose the result shape for the capability and its callers. For example, `GetAuditionAudio` returns immutable WAV bytes in a dedicated view. Browse and history queries return metadata. The general policy about requiring aggregate-root results remains open.

**Reason.** App use cases coordinate domain operations and should be able to receive the inputs they need from a real provider or a test double through the same contract. An adapter translates technical representations at the boundary. The producer-facing view follows what the caller needs to see.

**Verification.** Match inbound signatures to their use cases and inspect request and view fields recursively. Check outbound protocol method arguments and results, including inherited methods and nested annotations, for domain and primitive types. Reject app commands, queries, views, use-case types, and technical adapter types in those signatures.
