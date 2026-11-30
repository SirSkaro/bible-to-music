# ADR 0012 · Classify tests by scope and purpose

**Decision.** Use the test pyramid. Choose the smallest scope that can establish the behavior, and keep broad tests for behavior that needs the broader wiring. Classify test scope independently of why the test exists.

| Scope | Boundary |
| --- | --- |
| Unit | One module. Use values as test data and replace behavioral dependencies outside the unit. App unit tests can use real domain policy and pure result projections to exercise one use case through its contract. |
| Component | One top-level component, including its subpackages. Test collaboration within that component and replace behavior across its boundaries. The domain supplies real policy to app tests at this scope too. Driving adapter component tests replace the app. Storage component tests use SQLite when the behavior depends on SQL or transaction semantics. |
| Functional | Exercise a complete use case through a real application entry point and its production composition. Acceptance examples can live here. The `functional` selector is reserved until a module owns that composition. |

The domain is the foundation of the app. Any module can use dependencies from domain and still be considered a unit test.

Use a fake for stateful behavior such as remembering a review by ID. Use the standard-library `unittest.mock` for a targeted response or interaction. A storage unit test can check error translation with a failing connection double. A storage component test can establish rollback on a real in-memory database. A functional test can establish behavior that requires production wiring and persistence across process lifetimes. [Python `unittest.mock`](https://docs.python.org/3.13/library/unittest.mock.html) · [ADR 0010](0010-local-sqlite-persistence.md)

| Purpose | Marick quadrant |
| --- | --- |
| Technology-facing support for development | `q1`, such as testing migration order |
| Business-facing support for development | `q2`, such as checking what the producer sees when evidence conflicts |
| Business-facing product critique | `q3`, such as exploratory producer audition |
| Technology-facing product critique | `q4`, including the project's test portfolio, mutation, architecture, and lint checks |

The quadrant describes the test's purpose. An acceptance example that guides development belongs to Q2 even when run through a functional test. [Brian Marick, Agile Testing Directions](https://exampler.com/old-blog/2003/08/21.1.html)

**Selection.** Each pytest case has one execution group (`unit`, `component`, `functional`, or cross-cutting `nfr`) and one quadrant marker (`q1`–`q4`). Missing or conflicting classifications fail collection. Use pytest marker expressions to combine groups and quadrants. `scripts/check-domain.sh` runs the full offline gate by default and accepts group names for selected verification. The full gate and runs that explicitly select `nfr` include the portfolio check, Ruff, Import Linter, and Cosmic Ray. Mutation testing reuses behavioral tests and the architecture assertions that inspect mutated source. The verification-script tests run outside the per-mutant loop. [pytest markers](https://docs.pytest.org/en/stable/how-to/mark.html) · [ADR 0003](0003-replay-and-live-evaluation.md)

**Portfolio check.** Run `python scripts/check_test_portfolio.py` to collect the entire suite and report each behavioral scope's case count and share. Each parametrized case counts once. The denominator is the combined unit, component, and functional count. Configure the unit floor and the component and functional ceilings independently in `pyproject.toml` under `tool.bible-music.verification.test-portfolio`. Start at a 70% unit floor, a 25% component ceiling, and a 5% functional ceiling. Collection errors, an empty behavioral suite, invalid thresholds, and shares outside the bounds fail the gate. Review the boundary exercised by each test and use the counts to spot drift.
