# ADR 0003 · Verify software and evaluate listeners

**Decision.** Deterministic tests drive public use cases using synthetic text and listener doubles that return recorded words and timing. Each live adapter runs the same behavioral contract where applicable. The default software gate, `bash scripts/verify.sh`, runs all offline tests and checks test portfolio balance, lint and formatting, architecture, and mutation scores. A failed check fails the gate. Production listening quality is assessed separately on producer-labeled audio. [Lint policy](0009-python-lint-rules.md) · [Test scope and portfolio policy](0012-test-scope-and-quadrants.md)

**Reason.** A replay can prove that a timestamp selects the intended phrase, that a declared repeat is accepted, or that a paid retry is idempotent. Establishing whether a listener can hear a missing consonant requires audio and an independent human judgment. The listener, evaluator and answer key must remain identifiable.

**Calibration.** The blind listener receives audio and a neutral ID only. A targeted review sees the brief, arrangement and active rubric. Withhold the adjudicated answers from both. Use held-out passages, keep the model/prompt/audio revisions and report misses, false alarms, keeper recall and producer audition time with denominators. The producer defines eligibility and weights. A rubric change requires comparable re-scoring before ranking. [Listening procedure](../workflows/listener-evaluation.md) · [Producer worksheet](../listening-rubric.md)

**Mutation evidence.** Cosmic Ray mutates one file per session, using a private temporary copy of the source and tests for each session. Run up to four sessions concurrently, bounded by the CPUs available to the verification process. Each session first checks the unmodified copy and then runs the owning package's unit and component tests for each mutant. The full gate uses the same test boundary as `--package NAME --nfr mutation`. This requires each package to demonstrate coverage of its own policies. Require 95% confirmed kills per covered file by default. Survivors and untested mutants earn zero, and incomplete results fail at every threshold. Report declaration-only files with zero generated mutants separately. Scoring per file keeps a small policy visible even inside a large package.

Set justified thresholds under `tool.bible-music.verification` in `pyproject.toml`. The most specific setting wins. Use `mutation-overrides` keyed by repository-relative Python file path, then `mutation-package-overrides` keyed by top-level package name, then `minimum-kill-percent`. Record the reason with each override. Keep the README and AGENTS.md in sync when changing the default.

Local killing-test history is opt-in. It records a test node ID by source path and mutated source fingerprint. A historical test must pass alone on the current clean source before it can serve as a probe. Only a fresh assertion failure in that test's call phase can confirm a kill on the fast path. Other outcomes run the owning package tests in a fresh process with the usual timeout. The package still passes its clean baseline, and history leaves the mutant inventory, scoring, and floors intact. The default gate preserves normal suite order for every mutant because isolated execution can change test behavior.

## Acceptance examples to implement

| Given and when | Expected producer-visible outcome |
| --- | --- |
| A producer reviews an exact audio revision and the observation omits a lead word between two observed words with timings | Report the omission and the inferred phrase window for that revision. Keep the inference explicit. |
| A producer reviews a take whose observation uniquely locates a dropped phrase and a separate dropped word while retaining the authorized chorus repeat | List the two findings in arrangement order. Audition the selected finding's inferred window on the exact audio revision. Reopen the saved review and audition the same windows. |
| A producer reviews a take whose observation has a substitution and an unplanned line while retaining the authorized chorus repeat | Show the expected and heard lyrics for the two differences. Audition the heard words when the evidence supplies usable timing. Reopening the saved review restores the same findings and windows. |
| A producer reviews a take with a clear omission and an unresolved difference around a repeated word | Mark the review inconclusive, list both findings in performance order, and let the producer audition the clear omission. The unresolved finding shows the expected and heard words for whole-take audition. |
| Review evidence refers to a different audio revision | Reject the mismatched evidence. |
| The arrangement calls for a repeated Scripture chorus and the take sings it twice | Accept both placements. A duplicate finding would be a false alarm. |
| The arrangement calls for a backing echo over the lead and the listener reports both lines | Accept either order between parts while preserving the word order within each part. |
| The listener reports the echo after a located lead omission, or a complete lead without the separately located echo | Name the intended part whose words are unheard, and make the available phrase window playable. |
| A word in the full mix could belong to either of two overlapping parts | Mark the review inconclusive and preserve the possible parts, observed word, and available audition window when reopening. |
| A producer reviews a clear solo substitution beside an overlapping chorus with unclear vocal attribution | Show the substitution and the unclear attribution as separate findings with their own windows. Reopening the inconclusive review restores both windows on the exact WAV. |
| An unplanned word occurs between two words in the backing line after the lead has finished | Surface the extra word in its backing context and let the producer audition it. |
| The arrangement places a single chorus at the end after a verse and pre-chorus | Accept the terminal chorus when the take performs the placements in order. |
| A producer reviews a take with a recorded omission and opens the saved review after restarting | Show the original audio and arrangement revisions, evidence, finding, and inferred audition window. |
| A producer saves two new reviews of an audio revision with an older review | Show every review with its UTC creation date, newest first. Keep the same order after restart and let the producer audition the selected review. |
| A producer moves the closed workspace database and opens a saved review | Audition its finding and export a byte-for-byte copy of that audio revision. |
| A producer fixes the prompt but delegates genre and receives a conflicting proposal | Preserve the prompt verbatim and surface the conflict before dispatch. |
| Three distinct takes in genre A outrank every take in genre B for this song | All three places go to A. Another song passage has its own list. |
| $6 is settled and $1 reserved under a $10 cap, then two workers each reserve $3 | Only one succeeds. Available budget becomes $0. |
| A paid submission times out, or the app restarts after it saved a provider job ID | Reconcile an uncertain submission or poll the existing job. A restart alone consumes no additional funds or attempts. |
| A producer repairs a suspect phrase in a finalist | The original review stays bound to the original. The new render needs its own completed review to qualify. |
