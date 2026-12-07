# ADR 0007 · Name commands and queries by their effects

**Decision.** Use command–query separation at the application boundary. A query reads or computes a result while leaving observable production state intact. A command can modify production state or initiate external work, such as rendering audio or submitting a billable request. The distinction applies to the effects the caller authorizes, including work that may ultimately fail.

Each `app` capability defines immutable request dataclasses in its `queries` and `commands` modules with `Query` and `Command` suffixes, respectively. Both follow the application request value rules. Both may return an immutable application view. A command result can give the caller the exact identity or status of what the operation accomplished. Use the request type and the capability's inbound port to communicate effects. [ADR 0001](0001-python-modular-monolith.md) · [ADR 0011](0011-port-contracts.md)

**Reason.** Martin Fowler credits Bertrand Meyer with command–query separation. In its classical form, a query returns information without changing observable state and a command changes state with no return value. Knowing which operations change state lets callers repeat or reorder read-only calls with more confidence. We keep that behavioral distinction and allow commands to return a view, so a caller can use the result of a write without a separate lookup. [Martin Fowler, Command Query Separation](https://martinfowler.com/bliki/CommandQuerySeparation.html)

**Examples.** `PreviewPassageQuery` computes song boundaries and conflicts. `GetTakeQuery` opens a registered take by ID. `ListenToTakeCommand` invokes the listener for an exact audio revision, records the review, and returns its view. `GetSavedTakeReviewQuery` returns the stored assessment by review ID. Choosing a keeper and submitting generation are also commands. [ADR 0010](0010-local-sqlite-persistence.md)

**Verification.** Architecture tests check the request name, fields, and inbound signature for both kinds. Use-case tests exercise the observable behavior. Keep query dependencies read-only and verify writes or external work through the relevant command contract.
