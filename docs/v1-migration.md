# 1.0 migration — upstream 2026.12.1

**Development only. Not a release or install candidate. No production deployment.**

## Provenance

- Previous fork baseline: `544f10c16c21badb03a9970e0e13c17a47758b4d` (deploy-rc2-dev1).
- Upstream stable tag: [2026.12.1](https://github.com/andreadegiovine/homeassistant-stellantis-vehicles/releases/tag/2026.12.1), released 15 December 2026; inspected tree `3c218321913e7d01d4dd484f36b98d57ee0ce62c`.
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

Status: initial source port; no local tests, live authentication, deployment, or release acceptance asserted here. Previous RC2 branches remain unchanged.
