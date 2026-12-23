# ADR 0022 · Separate workspace settings, global credentials and spending authority

**Status.** Implemented for offline [cycle 4.6.2](../roadmap.md#462-settings-and-credentials). The [architecture diagram](../architecture.drawio) shows the source dependencies and **Settings and provenance**. Cycle [4.6.5](../roadmap.md#465-submission-and-recovery) adds scripted authentication and recovery. Live access remains disabled.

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

[GeneratorIdentity](../../src/bible_music/domain/generation_request.py) compares the provider, engine and optional requested model. The [desktop composition](../../src/bible_music/main/desktop.py) offers `apple` / `macOS speech` and `mureka` / `song` / `mureka-o2`. A label is independent of that tuple. Only speech can submit in the installed desktop. The [desktop examples](../roadmap.md#466c2-desktop-responsiveness-and-recovery) inject `fal` / `song` / `mureka-o2` with a synthetic fal key bound through `SupplyKey`. The key controls still manage direct Mureka alone. Direct Mureka keys confer no access to fal. [GenerateTakes](../../src/bible_music/app/generation/generation.py) resolves the preference again at execution and checks the prepared identity before admission. Resume looks up the recovery port by saved identity and checks the implementation against the request before reconciliation or retrieval.

[Offline inspection](../roadmap.md#463-prepare-a-mureka-request) uses the same workspace preference through a narrower [RequestPreparation](../../src/bible_music/app/generation/ports/outbound.py) contract. The offer can show two proposed performances while offering zero for submission. The Mureka renderer receives the [vocal artist](0021-replaceable-artist-strategies.md#vocal-preference-during-request-preparation) and has no credential, ledger or transport. A conflict with the latest approval leaves the saved recovery route intact.

[Paid authority](../roadmap.md#464-paid-generation-authority) uses a separate quoted submission port. Registration as both free and quoted is an error. The normal desktop has no O2 quote or submission port. The scripted desktop examples supply one at composition. Inspection leaves the credential store untouched. A prepared request carries the lead vocal choice separately from its display text.

At admission, save the exact prepared request with the reservation. Use the existing [result and request relationship](0010-local-sqlite-persistence.md#offline-generation) to answer who generated a take. A duplicate copy on the take could disagree. Distinguish requested settings from confirmed execution details. “System default voice” records the choice made at preparation. It cannot establish which voice the system resolved or guarantee the same sound on another machine.

## Who calls Settings

Settings brings several decisions together on one screen. Keep management of preferences in the application and reuse domain values where their meaning matters. A default budget could seed a new production run. Only the run can grant a reservation. Give each caller a [dedicated contract](0020-dedicated-business-contracts.md) for its own responsibility.

- **Desktop.** Call inbound Settings use cases to inspect configuration, select a generator and manage the global credential. Show whether a key is configured and whether the store is accessible. Never return the saved key for display. Explain the effect on all workspaces before replacement or removal.
- **Provider adapter.** An adapter performing generation can itself call an inbound application port. Give it only the ability to resolve its own credential when authenticating. Keep this contract separate from desktop inspection and credential management. A generator has no reason to change Settings or enumerate other providers’ keys.
- **Application.** `app/settings` owns those inbound contracts and the outbound capabilities for workspace configuration and credential access. Keep reading a credential independent of generation so resolving one cannot recursively start generation. `app/generation` retains the [generation and recovery ports](../../src/bible_music/app/generation/ports/outbound.py).
- **Composition.** `main` wires the implementations. Keep direct imports between adapters out of the dependency graph. A local generator can run without a credential store. Artist and generator choices remain independent.

This applies dependency inversion in both directions. Replacing the system key store should leave the Mureka client untouched. Adding another generator should leave the producer’s artist and the run’s admission rules intact. [Port contracts](0011-port-contracts.md) · [Artist strategies](0021-replaceable-artist-strategies.md)

## Credential handling

[SystemCredentials](../../src/bible_music/credential_adapter/credentials.py) loads [Python keyring](https://keyring.readthedocs.io/en/stable/) 25.7.0 lazily. It selects macOS Keychain, Windows Credential Manager or Linux Secret Service directly. The service is `Bible Music` and the username is the stable provider ID. There is no backend discovery or plaintext fallback. Native stores, user prompts and platform packaging remain outside automated verification. Defer headless sources, multiple accounts and workspace-specific keys.

The pinned [macOS backend](https://github.com/jaraco/keyring/blob/v25.7.0/keyring/backends/macOS/api.py) deletes an existing entry before adding its replacement. Cancellation before writing leaves the entry alone. If a write fails, [Settings](../../src/bible_music/desktop_adapter/settings.py) clears the previous status and directs the producer to restore access and inspect again. It cannot promise that the old key survived. Backend exceptions are discarded before raising a safe application error.

[SupplyKey](../../src/bible_music/app/settings/credentials.py) binds one provider and an authentication receiver at composition. The caller cannot request a different provider. The receiver gets a freshly read key directly and the returned view contains only local status. The [Mureka client](../../src/bible_music/generation_adapter/mureka_http.py) binds a receiver for each authenticated action. The same short-lived session checks the account and sends the request, even if Settings changes in between. Never reuse a previous credential after a failed or missing lookup.

Keep secrets out of workspace data, command representations, saved generation inputs, run history, checkpoints, diagnostics and fixtures. Send the API credential only to the intended provider API. Do not forward authorization headers to recording hosts or log signed download URLs.

Opening a workspace, selecting a generator and saving a key make no provider calls. A stored key proves only local configuration. Offer an explicit connection check only once a free, read-only request is confirmed. Neither saving nor checking a key authorizes generation.

## Recovering work after a settings change

For new work, use the workspace preference. Explain an unavailable choice before admission and never silently substitute another generator. For **Resume**, load the original operation and its saved request even when the producer now prefers another generator. If the original generator is unavailable, keep the operation and reservation intact. Removing a credential preserves every saved recording. The producer can still audition them locally. [Recovery decision](0002-replaceable-workflow-steps.md#generation-recovery)

### Provider account identity

**Decision for [4.6.6d.3](../roadmap.md#466d-bounded-live-exploration) · 23 December 2026 · Pending implementation.** Retire the account binding described below. We introduced it to distinguish key rotation from switching accounts before querying a saved job. The workbench serves individuals and families who manage their own provider access. They need to recover a particular purchase. They have no requirement to assign work to wallets, administer accounts or guarantee recovery after switching accounts.

Keep one current credential per provider for the OS user. Let the adapter use it when authenticating. An adapter can naturally reuse an open connection or key, but the application will neither pin a credential from price check through submission nor detect key changes. Avoid account lookups, credential history and locks on Settings for this purpose. A producer changing keys during paid work risks a different wallet being charged or losing access. [Advice for the producer](../production-opportunities.md#recovery-after-a-credential-change)

Preserve the exact inspected request, count, price and basis, atomic admission and one submission per operation. Recover the saved purchase through the original generator using current access. Check the returned evidence against known identities. An access failure or ambiguous absence proves neither rejection nor permanent loss. Keep the current progress and accounting intact. If a provider has ambiguous job identifiers, address that concrete limitation in its adapter before relying on those identifiers.

**Current offline implementation.** The following describes the behavior to replace.

The [provider account](../../src/bible_music/domain/generation_progress.py) is a domain value because it determines access to an operation. It pairs the provider with its account identifier. A credential reference alone cannot distinguish key rotation on account A from replacement with a key for account B while a workspace is closed. Speech needs no account. An admitted operation awaiting authentication has none yet.

The [submission adapter](../../src/bible_music/generation_adapter/mureka_generation.py) checks the account after admission and commits it once against the exact reservation and prepared request before the POST. An interrupted submission cannot bind again. On Resume, open fresh access for the saved generator. A missing task ID precludes even an account lookup for Mureka. A different or uncertain account precludes the job query and download. A replacement key confirmed on A can access the original job. Preserve the hold and all prior evidence if access fails.

This exercises a **controlled assumption** about [Mureka account evidence](../mureka-api-contract.md#settings-and-account-identity). Verify lookup cost, stability across key rotation and access to prior tasks before live use. [Revisit these decisions](../production-opportunities.md#provider-identity-and-production-history) as evidence changes.

The [offline fal adapter](../roadmap.md#466c1-fal-http-communication) requires an explicit mapping from a billing username to a trusted identity. The [examples](../../tests/component/generation_adapter/test_fal_generation.py) supply a synthetic mapping. Unknown identity stops submission or recovery. Establish what actually identifies the same account across key changes before installing this adapter. The key stays on fal API hosts. Retrieve a private recording with a separate, temporary CDN token. Neither credential nor the media URL belongs in saved progress.

## Verification

The [desktop scenarios](../../tests/acceptance/main/test_settings.py) use two independent SQLite workspaces and a shared credential double. They exercise replacement, removal, cancellation, unavailable storage, local playback and interrupted speech after a preference change. [Adapter tests](../../tests/unit/credential_adapter/test_keyring.py) check backend selection, provider scoping and error redaction. No real OS store or provider participates.

[Scripted generation](../roadmap.md#465-submission-and-recovery) covers account rotation, replacement and uncertainty. The [adapter cases](../../tests/component/generation_adapter/test_mureka_generation.py) verify the exact traffic and the absence of authorization on recording downloads.
