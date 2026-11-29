# RC2 browser-only quickstart — test candidate

**Not yet a released or validated installer.** MyPeugeot NL only; Free compatibility not established. Use your own Cloudflare account and an isolated Home Assistant lab. RC1 and existing production installs are unaffected.

## A. Deploy your own Worker

Use the experimental Deploy to Cloudflare link supplied for the exact offline-accepted commit. Cloudflare must import the `worker/` subdirectory as the new repository root. Verify that the generated repository contains the expected source and both license notices, `package-lock.json`, `src/index.ts`, and `wrangler.toml`; if it contains a Hello World stub, stop. Compare the source with the reviewed revision. A successful build or setup protocol alone cannot establish the exact commit.

In the wizard choose an unused Worker name (e.g. stellantis-login-rc2-test) and a repository you control; do not replace an existing Worker. Generate a unique random API key of at least 32 characters in your password manager; enter it as `API_KEY` **secret**, not a plain variable. Never enter vehicle credentials in Cloudflare or the repository. Do not accept a paid upgrade during Free testing. Check the completed deployment in the dashboard: Browser Run binding BROWSER, Rate Limiting LOGIN_RATE_LIMITER (3/60 seconds, distinct namespace where needed), exact Peugeot host allowlist, and your own HTTPS workers.dev address. If the wizard cannot provision required bindings, stop rather than remove them.

## B. Add the integration

When the RC2 prerelease and verified ZIP have been published, install its exact tag in the isolated HA Marketplace. Select MyPeugeot / Netherlands and Cloudflare setup. Enter your own Worker URL and API key, and confirm ownership. HA checks key, protocol, bindings, allowed hosts and the public form before asking for your vehicle credentials.

Only after that succeeds, enter your Stellantis login in HA. Manual OAuth remains available. Leave remote commands disabled unless needed. Verify vehicle data and that your existing HA remains authenticated. Tokens and vehicle updates are managed by HA, not Cloudflare. Your cloned Worker does not automatically track this project's upstream changes.

## C. Record the test

On a genuinely Free account record plan, browser time, CPU time, build and binding status, and any quota errors. Never share secrets, raw logs or credentials. Verify Marketplace install/removal and restore from a safe lab backup. The 5–10 minute target excludes account registration and delays; actual timings remain to be tested.

Optional technical diagnostic: `python3 scripts/check_staging_readonly.py --rc2` (on developer checkout, not required for end users). It checks the same public form without vehicle credentials and fails if the protocol, required bindings or readiness are missing. It does not prove source provenance or real login.

See [detailed acceptance notes](rc2-browser-setup.md) and [security policy](../SECURITY.md).
