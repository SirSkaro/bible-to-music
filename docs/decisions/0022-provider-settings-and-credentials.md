# ADR 0022 · Separate workspace settings, global credentials and spending authority

**Status.** Accepted for [cycle 4.6](../roadmap.md#46-mureka). Implementation starts with Settings in 4.6.2. The [source diagram](../architecture.drawio) describes the packages in production today.

## Decision

A producer can use speech in one workspace and Mureka in another. If both workspaces use Mureka, the producer supplies the key once. Each production run still has its own limits.

| Concern | Scope | Who decides and what survives a restart |
| --- | --- | --- |
| Provider configuration | Workspace | `app/settings` manages the producer’s selection for future work. Persist the selection and any nonsecret reference in workspace SQLite through `storage_adapter`. |
| Provider credential | Current OS user, shared across workspaces | Use one credential per provider. A dedicated `credential_adapter` stores the secret in the OS credential store. Opening a copied database on another machine requires credentials there. |
| Production authority | Production run | The [production run](../../src/bible_music/domain/production_run.py) owns the dollar cap, reservations, per-song attempt limits and repair allowances. A settings change cannot revise them. |

A provider balance describes funds available to the account. Only the producer grants spending authority to a run. With $100 at Mureka and a $5 cap, Bible Music can reserve at most $5 for the entire run. A $20 cap with $3 at Mureka cannot guarantee the provider will accept a request. An account balance change alone cannot settle an individual operation.

## Who calls Settings

Settings is application policy. Keep provider preferences out of the domain. Let each caller use a [dedicated contract](0020-dedicated-business-contracts.md) for its own responsibility.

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

Resume the original provider operation with its original request even when the producer now prefers another generator. Removing a credential preserves the operation, its reservation and every saved recording. The producer can still audition local recordings.

A producer might rotate a key for account A or replace it with a key for account B while a workspace is closed. A global credential reference alone cannot distinguish the two. The [billing schema](../mureka-api-contract.md#settings-and-account-identity) supplies an account ID. Verify lookup cost, stability across key rotation and access to prior tasks before relying on it for recovery. If the original account cannot be established safely after a change, explain the uncertainty and preserve outstanding work. Never try a different account speculatively or resubmit. [Recovery decision](0002-replaceable-workflow-steps.md#generation-recovery)

## Verification

Exercise Settings with two independent SQLite workspaces and one shared credential double. Select different generators, configure a key once, reopen both, replace and remove the key, then simulate a locked store. Verify the scope of each change, continued offline use and the absence of secrets in persisted data and diagnostics. Keep the real OS store outside automated verification. Exercise recovery after a provider or credential change when paid generation lands.
