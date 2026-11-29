# 2026.10.3-rc.1 — draft release notes

**Unpublished candidate.** Based on beta.5 source fcd9169a38c60185f3501dc722e98c5f010cc003. No runtime behavior change beyond the HA manifest version in the RC1 preparation commit.

## Highlights

- Account-owned Cloudflare Worker for obtaining OAuth authorization codes; HA owns exchange, refresh and vehicle telemetry.
- Exact host policy, authenticated requests and bounded login quota; beta.5 matches callback scheme/host/path and captures only after submission on main-frame navigation.
- Fixed diagnostic exception categories instead of raw exception messages. Both license notices included in ZIP.
- Observed MyPeugeot NL login, token recovery after downtime, beta.5 upgrade and OAuth reconfiguration with new persisted expiry.

## Known limitations

Not independently security-audited, no production support. Uninterrupted scheduled refresh, native automatic reauth, MQTT commands, other brands/regions, exact beta.5 deployment evidence, formal validators, Marketplace installation and rollback remain open as applicable. Observed coexistence does not guarantee future provider behavior. Cloudflare Free and one-click onboarding are unverified RC2 work. See [acceptance checklist](rc1-acceptance.md).

## Release asset

Filename: stellantis_vehicles.zip. Release tag must equal the manifest version exactly. Exact accepted source SHA and asset SHA-256 must be recorded after the source-locked RC1 build, before publishing. Do not reuse the beta.5 digest.
