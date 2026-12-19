# ADR 0022 · Separate workspace settings, global credentials and spending authority

**Status.** Accepted for [cycle 4.6](../roadmap.md#46-mureka). Implementation starts in 4.6.2. The [architecture diagram](../architecture.drawio) separates current source dependencies from the planned **Settings and provenance** page.

## Decision

The domain preserves who performed the work. The application manages the producer’s current preferences and access to available capabilities. Adapters implement those capabilities and authenticate with providers. Changing a preference or credential cannot rewrite production history or alter a run’s authority.

A producer can use speech in one workspace and Mureka in another. If both workspaces use Mureka, the producer supplies the key once. Each production run still has its own limits.

| Concern | Scope | Who decides and what survives a restart |
| --- | --- | --- |
| Generator preference | Workspace | `app/settings` manages the producer’s selection for future work. Persist the selection and any nonsecret reference in workspace SQLite through `storage_adapter`. |
| Generation provenance | Original operation and its results | The domain binds the generator identity and approved input to the request. Recover that operation with the original generator. Trace each generated take back through its result. |
| Provider credential | Current OS user, shared across workspaces | Use one credential per provider. A dedicated `credential_adapter` stores the secret in the OS credential store. Authenticated work on another machine requires credentials there. Local playback remains available. |
| Production authority | Production run | The [production run](../../src/bible_music/domain/production_run.py) owns the dollar cap, reservations, per-song attempt limits and repair allowances. A settings change cannot revise them. |

A provider balance describes funds available to the account. Only the producer grants spending authority to a run. With $100 at Mureka and a $5 cap, Bible Music can reserve at most $5 for the entire run. A $20 cap with $3 at Mureka cannot guarantee the provider will accept a request. An account balance change alone cannot settle an individual operation.

## Identity and provenance

The [glossary](../domain/ubiquitous-language.md#who-made-a-performance) distinguishes provider, generator and model. A provider supplies a capability. A generator performs an arrangement. O2 identifies a model requested through Mureka. The same model offered elsewhere would have a different provider. Local speech needs an engine identity even when it has no model designation or account.

Give generator identity value semantics in the domain. Compare stable identifiers independently of display labels, credentials and adapter classes. Keep the set of installed generators and their capabilities in application wiring. Adding a provider under the same rules should require no new domain branch. Keep the artist, generator and listener contracts independent even if one service supplies all three.

Today [GenerationRequest](../../src/bible_music/domain/generation_request.py) stores a string and [speech](../../src/bible_music/generation_adapter/speech.py) checks its own name on recovery. In 4.6.2 make the original generator requirement a domain rule. The application finds a matching implementation and checks the match before invoking recovery. An adapter can still reject incompatible input. Keep the concrete value shape open until the speech and Mureka examples exercise equality.

At admission, save the exact prepared request with the reservation. Use the existing [result and request relationship](0010-local-sqlite-persistence.md#offline-generation) to answer who generated a take. A duplicate copy on the take could disagree. Distinguish requested settings from confirmed execution details. “System default voice” records the choice made at preparation. It cannot establish which voice the system resolved or guarantee the same sound on another machine.

## Who calls Settings

Settings brings several decisions together on one screen. Keep management of preferences in the application and reuse domain values where their meaning matters. A default budget could seed a new production run. Only the run can grant a reservation. Give each caller a [dedicated contract](0020-dedicated-business-contracts.md) for its own responsibility.

- **Desktop.** Call inbound Settings use cases to inspect configuration, select a generator and manage the global credential. Show whether a key is configured and whether the store is accessible. Never return the saved key for display. Explain the effect on all workspaces before replacement or removal.
- **Provider adapter.** An adapter performing generation can itself call an inbound application port. Give it only the ability to resolve its own credential when authenticating. Keep this contract separate from desktop inspection and credential management. A generator has no reason to change Settings or enumerate other providers’ keys.
- **Application.** `app/settings` owns those inbound contracts and the outbound capabilities for workspace configuration and credential access. Keep reading a credential independent of generation so resolving one cannot recursively start generation. `app/generation` retains the [generation and recovery ports](../../src/bible_music/app/generation/ports/outbound.py).
- **Composition.** `main` wires the implementations. Keep direct imports between adapters out of the dependency graph. A local generator can run without a credential store. Artist and generator choices remain independent.

This applies dependency inversion in both directions. Replacing the system key store should leave the Mureka client untouched. Adding another generator should leave the producer’s artist and the run’s admission rules intact. [Port contracts](0011-port-contracts.md) · [Artist strategies](0021-replaceable-artist-strategies.md)

## Credential handling

Start with the OS store for desktop use. Evaluate [Python keyring](https://keyring.readthedocs.io/en/stable/) against the supported systems and packaging constraints. If a secure backend is missing or locked, explain how to restore access. Never fall back to plaintext. An explicitly selected environment source remains an option for headless use. Defer multiple accounts and workspace-specific keys.

Keep secrets out of workspace data, command representations, saved generation inputs, run history, checkpoints, diagnostics and fixtures. Send the API credential only to the intended provider API. Do not forward authorization headers to recording hosts or log signed download URLs.

Opening a workspace, selecting a generator and saving a key make no provider calls. A stored key proves only local configuration. Offer an explicit connection check only once a free, read-only request is confirmed. Neither saving nor checking a key authorizes generation.

## Recovering work after a settings change

For new work, use the workspace preference. Explain an unavailable choice before admission and never silently substitute another generator. For **Resume**, load the original operation and its saved request even when the producer now prefers another generator. If the original generator is unavailable, keep the operation and reservation intact. Removing a credential preserves every saved recording. The producer can still audition them locally. [Recovery decision](0002-replaceable-workflow-steps.md#generation-recovery)

### Provider account identity

Account identity may belong in the domain if it determines which operation can be recovered or which party incurred a charge. A shared credential reference cannot distinguish key rotation on account A from replacement with a key for account B while a workspace is closed. Leave account identity unresolved in 4.6.2. A locally configured key establishes neither identity nor authority.

Before authenticated recovery, verify the [account ID evidence](../mureka-api-contract.md#settings-and-account-identity), lookup cost, stability across rotation and access to prior tasks. If the evidence supports it, bind the original provider and account to the operation and ensure the credential used for the action is the one checked. A proven rotation within A can preserve access. A different or uncertain account must leave the hold intact. Never probe another account for the job or resubmit. [Revisit these decisions](../production-opportunities.md#provider-identity-and-production-history) as evidence changes.

## Verification

Exercise Settings with two independent SQLite workspaces and one shared credential double. Select different generators, configure a key once, reopen both, replace and remove the key, then simulate a locked store. Verify the scope of each change, continued offline use and the absence of secrets in workspace data and diagnostics. Keep the real OS store outside automated verification.

Prove [preference changes preserve provenance and recovery](../roadmap.md#462-settings-and-credentials) with speech in 4.6.2. Add controlled account rotation and replacement cases in [4.6.5](../roadmap.md#465-submission-and-recovery).
