# 1.0 migration — upstream 2026.12.1

**Development only. Not a release or install candidate. No production deployment.**

## Provenance

- Previous fork baseline: `544f10c16c21badb03a9970e0e13c17a47758b4d` (deploy-rc2-dev1).
- Upstream stable tag: [2026.12.1](https://github.com/andreadegiovine/homeassistant-stellantis-vehicles/releases/tag/2026.12.1), released 15 December 2026; pinned commit `3c218321913e7d01d4dd484f36b98d57ee0ce62c`, Git tree `e22f5558045251500129f59b87e29d7ebc205aaa`.
- Product milestone: 1.0-alpha.1. HA package version: `2026.12.1-beta.1001`. The upstream config-entry schema derives its integer from the calendar version, so a literal 1.0.0 manifest would decrease it. Keep domain `stellantis_vehicles` and schema 20261201. Do not silently downgrade existing entries.

## Ownership and scope

- Upstream PSA client is the sole owner of token exchange, refresh, MQTT and vehicle data. Own Worker remains the authorization-code adapter only. No second controller, no direct EVSE writes.
- Replace obsolete monolith with the upstream client/psa, client/leapmotor, client/uconnect, registry and shared base. Preserve upstream PSA authorization-code form POST, OTP-before-reauth, pending command and timestamp improvements. Non-PSA authentication remains upstream; not accepted as a fork feature yet.
- Port existing two-step Worker preflight, explicit owner consent, no shared service fallback, saved-key same-origin reuse, manual flow, session cleanup, endpoint-only HTTP logs and diagnostic redaction. Preserve original Worker and its tests unchanged. Port translations only for fork-owned OAuth steps/errors; retain upstream additions.
- The tree inventory contains every upstream integration file; fork extras are the two license files and existing Worker client. The old monolith and relocated root modules are removed from this branch only.
- Do not delete the live HA config entry or duplicate the integration. No production account login during offline work.

### Manual OAuth encoding boundary

The new upstream form POST encodes its data itself, while the old manual callback parser returned percent-encoded codes. A callback containing e.g. `%2B` would be double-encoded to `%252B`. Decode a callback or query fragment once at the existing `extract_oauth_code` owner; bare values are explicitly treated as raw. Worker codes are already decoded via URLSearchParams and must not be decoded again. A synthetic round-trip regression test covers this contract; live provider acceptance remains pending.

## Acceptance gates — pending on this candidate

1. Inspect upstream/fork diff and relocated imports, including code encoding at the form POST boundary, config migrations, Uconnect/Leapmotor behavior, and diagnostic/log secret handling. Run upstream tests plus all existing local tests with supported HA/Python versions; review failures, never suppress them.
2. Test authentication with synthetic data: explicit trusted Worker only, wrong key, untrusted host, no redirects, manual OAuth, cancellation/session closure, encoded code, token rotation, OTP recovery, and reauth preserving account identity/settings. Review Worker protocol compatibility and current staging deployment provenance.
3. Source-locked ZIP, HACS/hassfest, isolated lab upgrade and rollback; compare existing entities/unique IDs, recorder history, integration config, remote commands, freshness, MQTT and HA restart. Prove scheduled refresh under continuous operation.
4. After vacation: production backup (including .storage and integration files), controlled in-place update with no entry deletion, preflight, observe normal polling/MQTT, compare SOC and Energy Regisseur inputs, rollback from full backup if needed. Rollback of files alone may be insufficient after migration. No production release without approval and evidence.
5. Seven days production observation including actual refresh; then GA decision. Track upstream releases with pinned source and a reviewed minimal patchset; no automatic production merge/deploy. Free plan/public onboarding separate from personal production acceptance.

## Recorded validation — 16 December 2026

- Candidate `011fb6f451a2f86b6c0107aa11f8b08db67a7219`: 79/79 Python tests, 51/51 Worker tests, HACS and Hassfest PASS. Runs 49878557743 and 49878548954. ZIP SHA-256 `1b36a7dc93306274af47e3ded632aa44205e076659822cef3ed374fb31676da5`.
- The previous Hassfest failure was a literal documentation URL in the Worker setup translations. Corrected all 15 locales to a shared description placeholder and reran all checks.
- The existing opt-in `validation/rc2` workflow now also compares the untouched upstream pytest suite against the pinned original and candidate on Python 3.14 with the upstream HA test harness. Both exit statuses and JUnit results are retained. Intentional login/privacy contract differences may initially fail; classify them explicitly, never suppress failures to obtain a green gate.
- No live authentication, deployment, or release acceptance asserted. Previous RC2 development branches remain unchanged; validation refs are movable test pointers.

### Upstream compatibility evidence (run 49878897427)

Original 82/82 pass; candidate 75/82 pass on the unmodified suite. The seven failures are exactly one PSA entry creation (mandatory owned Worker setup), three remote login logging cases (owned Worker API and exception contract), three OTP logging cases (endpoint/status only, not request payload). No other failures. Preserve the raw red result and exact JUnit inventory. `scripts/upstream_test_contract.py` adapts only those seven contracts in a disposable upstream checkout, verifies preflight, consent, API key, credential non-persistence, request isolation and stronger log privacy, then requires all 82 tests to pass. Unexpected errors, skips, inventory changes or failure IDs fail the gate. No production code change; adapted run pending.

### Compatibility accepted (run 49879921818)

Exact candidate `af27cf07f9a371c31b2212c42581f807bdf80c27`: original 82/82, raw candidate 75/82 with precisely seven reviewed contract differences, adapted candidate 82/82, own Python 79/79 and Worker 51/51. No skipped tests. ZIP SHA-256 unchanged from the preceding runtime candidate.

## Reproducible upstream maintenance

The new local-first `scripts/replay_upstream.py` owns only development-time replay, not runtime behaviour. Inputs are exact Git commits from two local checkouts: the previous upstream base, the reviewed fork and the target upstream. It derives a binary-capable Git patch only for the integration subtree and applies it with three-way merge in a disposable repository. Same-base replay must reproduce every byte and file mode; a different target is always REVIEW_REQUIRED, even when clean. Conflicts produce evidence but no candidate tree. No source checkout writes, network, automatic PR, publishing or deployment. The existing CI gate runs real same-base replay plus synthetic tests. New upstream versions require explicit manifest/schema, translation, test-contract and dependency review, then all acceptance gates. Do not copy the candidate over HA directly. Worker source and repository tooling are not part of this patch.

### Replay accepted (run 49895427783)

Candidate `7fdc1d37701e5637f16eff7933a613ddd7897eb5`: same-base integration tree reproduced exactly (`c4ccf5a28ca1b0cb31f1abe22d49ef36ae1ad793`), patch SHA-256 `03eff662e801c66881d40ff12da90d47c07e3fcee43635559e9d72ea8dd4017d`; 84 Python, 51 Worker, 82 adapted compatibility tests pass. Installation ZIP unchanged.

### Draft PR preparation

`scripts/prepare_upstream_pr.py` consumes pinned local source commits via the existing replay owner. It builds a candidate commit with the reviewed fork as its parent, verifies that only the component changed and its tree equals replay, and produces a Git bundle plus a PR plan and body. It does not publish by default. With explicit `--publish-draft` (authenticated Git/gh), it checks the remote base still matches the reviewed SHA and creates a new review branch using an empty lease; then opens a draft PR only. If PR creation fails after branch push, the plan records the partial state; inspect and complete manually. No force overwrite, automatic merge, tag, release, or deployment. Same-base input, conflicts and empty changes block preparation. The draft always requires review of manifest/schema, dependencies and test baselines. Synthetic tests validate offline behavior; real network publication is not exercised by CI. No new upstream version is assumed.

### Draft preparation accepted (run 49900236192)

Candidate `f0c833f50f3944aa34ac06d05d465f83c2d0e8ec`: 87 Python tests, 51 Worker tests, 82 adapted compatibility tests, exact same-base replay and deterministic ZIP PASS. Actual draft publication on a new upstream version remains untested.

## Existing installation migration gate

The upstream `__init__.py` owns config entry migration, `base.py` owns VIN/key entity identity, and `config_flow.py` owns reauth. All three are inspected; no new runtime migration/controller is introduced. Modern entries have the same calendar schema as 2026.12.1; beta does not advance older stored calendar versions. Older flat VIN configuration is migrated by upstream and merged with existing nested values. CI now runs four additional HA harness tests after the original compatibility inventory: current entry no-op, older calendar migration/idempotence, actual registry reload with renamed synthetic SOC, manual reauth of existing entry preserving MQTT tokens and options. No actual provider calls or recorder database migration/backup restore are proven by these tests. Real rollback and recorder continuity require isolated HA lab and backup, not merely replacing files. Test results pending.

### Migration acceptance (run 49979411150)

Exact candidate `fb945d25eadf67ab2468fb0996beedeb5d698dc5`: all four HA migration tests PASS; 87 Python + 51 Worker + 82 adapted compatibility + 4 migration tests = 224 candidate tests. ZIP SHA-256 unchanged.

### Package and recorder rehearsal

The existing opt-in runner now installs the actual built ZIP into an empty component directory, verifies its bytes against the candidate, runs all candidate compatibility and migration tests, and restores the original component directory and original upstream tests before repeating the upstream suite. The added recorder test records synthetic PSA telemetry at 64%, 61%, then 64% across an actual HA entry reload and queries real recorder history. Source restore uses fresh HA pytest fixtures and is not a full HA backup restore; recorder continuity is within the candidate, not yet across a real in-place production upgrade/downgrade. No user credentials or production files are used. Results pending.

### Isolated HA Lab rollback gate (operator approval required)

1. Record actual installed integration version, HA version, config entry ID, renamed SOC entity/unique ID, device ID, representative recorder history and statistics, and current OAuth/MQTT availability locally. Never publish raw IDs, token values, OTP files or backups. Identify whether the recorder is SQLite or external. Keep live production untouched.
2. Create and verify a restorable full lab backup/snapshot including the config directory, hidden .storage, integration files, OTP material, and recorder database (external recorder needs its own consistent backup). Keep backup separate from the active config tree; ensure it can be restored. Do not copy a running SQLite database as a substitute for consistent backup.
3. Install only the exact accepted package in the isolated lab, replacing the whole integration directory, without deleting/recreating its entry. Verify package SHA-256, preflight/check, then restart only on success. Confirm no obsolete module files. Do not use concurrent copies of a real account's refresh tokens without assessing rotation/revocation risk.
4. Compare identity and history across upgrade, live SOC freshness, scheduled refresh, MQTT and safe authorized commands. Test native reauth only in a dedicated lab session with operator consent. No synthetic runner result substitutes for this.
5. Rehearse recovery of the original version AND matching config/database from the verified backup in the lab. Confirm entity IDs/history and reauthenticate if restored tokens are stale. A file-only rollback is insufficient if stored configuration or tokens have changed. Restoring a database can discard newer measurements; define the cutover/rollback window before production. Stop if preflight fails, never restart an invalid configuration.
6. Record PASS/FAIL for each stage with sanitized evidence. Production deployment remains separately gated after vacation; no automatic installation or GA publication.

### Recorder fixture correction (run 49980089836)

Installed ZIP SHA-256 matched; 87 Python, 51 Worker, 82 adapted compatibility and four migration tests passed. Recorder test errored before execution: pytest-homeassistant-custom-component requires `recorder_db_url` to initialize before `hass` (`assert not hass_fixture_setup`). The upstream autouse custom integration fixture initializes HA first. Use the plugin's documented `mock_recorder_before_hass` dependency hook, as in HA Core recorder tests, scoped to the recorder test class. No runtime change or relaxed assertion. Original source restore was skipped by the failed gate; both remain pending revalidation.

### Recorder telemetry correction (run 49980558339)

Recorder initialization fixed; test now runs but the synthetic 61% sample retained the exact original `updatedAt`, so the unchanged upstream coordinator `_is_stale` correctly rejects it (`new_dt <= current_dt`). No runtime change warranted. The test now explicitly asserts stale SOC is ignored, then advances provider timestamps for fresh 61% and 64% samples across reload. History assertions unchanged. Revalidation pending; source restoration still not executed.
