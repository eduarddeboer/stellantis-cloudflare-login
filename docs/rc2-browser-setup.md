# RC2 — browser-only onboarding prototype

Status: development branch, not a released or accepted installation method. RC1 remains frozen at cc79ec24f36c62da1389b4437fe501781044df5c; its Marketplace and rollback gates remain open. No deployment to the existing staging or production service.

## First work package: self-contained Worker template

The default Wrangler environment now has the exact observed MyPeugeot NL host allowlist and existing Browser Run and rate-limit bindings. Cloudflare deploy metadata describes the secret and bindings; the empty example is not a usable key. The worker subdirectory has its own ignore rules, Node version and license notices because the deploy wizard copies that subdirectory as the new repository root.

Cloudflare documents a deploy URL of the form https://deploy.workers.cloudflare.com/?url=REPOSITORY_URL and supports a subdirectory. An experimental URL can be generated with the exact reviewed GitHub revision and /worker path; acceptance must prove the wizard resolves that revision, not main, and copies only worker/. If it does not support immutable commit or release tag URLs, do not publish the button until a reviewed immutable release source strategy is validated. The official list of automatic resource provisioning does not explicitly include Browser Run or Rate Limiting; verify both bindings actually deploy, never remove the limiter.

## Intended browser-only quickstart (draft)

1. Use your own Cloudflare account and a GitHub/GitLab account. Open the reviewed Deploy to Cloudflare link; sign in and authorize only the required repository access. The wizard creates a repository you own, not a shared login service.
2. Choose a distinct Worker name, preferably stellantis-login-rc2-test during acceptance, and a private repository where available. Create a unique random API key of at least 32 characters in your password manager. Enter it as the API_KEY secret, not a plain variable. Do not enter Peugeot credentials in Cloudflare. Stay on Free if testing Free; stop if asked to upgrade.
3. Confirm build/deployment success, the exact source, both required bindings, two provider hosts, and your own workers.dev URL in the dashboard. If bindings or secret are missing, stop and record the error without sensitive values. No workaround that weakens access control.
4. Install a published, checksum-verified RC2 prerelease in an isolated HA lab when available. Select your app/country and Cloudflare method. The intended HA preflight validates ownership confirmation, API key, allowed hosts and public login form before asking for vehicle credentials. This UI is implemented in RC2 dev1, but not yet live accepted.
5. Check vehicle data and session persistence. Manual OAuth remains a fallback. Your cloned Worker is not silently updated from upstream; upgrades require review.

## Free acceptance

Use a genuinely Free Cloudflare account, not an existing Paid account with unused quota. Record plan, build output, bindings, Worker CPU time, browser duration, login outcome and any quota errors without private values. Cloudflare documents 10 minutes/day Browser Run and 10 ms Worker CPU per invocation on Free; browser wait time is not CPU time. Do not promise no-cost operation until tested. No automatic upgrade. Repeat only as necessary and avoid consuming real-account login quota.

## Next gates

- [ ] Local default and staging dry-runs, test suite, secret-ignore and self-contained source checks.
- [ ] Verify immutable URL handling in actual deploy wizard, with isolated Worker name and no real account credentials.
- [ ] Verify private secret and both required bindings; confirm no accidental existing service change.
- [x] Implement HA two-step setup and authenticated preflight using existing endpoints, without a new token owner.
- [ ] Run offline regressions and verify the actual HA UI, including manual fallback and old saved-key reuse.
- [ ] Real Free plan end-to-end acceptance, novice usability and Marketplace/rollback acceptance.
- [ ] Close RC1 release gates separately before publishing RC2.

References: https://developers.cloudflare.com/workers/platform/deploy-buttons/ ; https://developers.cloudflare.com/browser-run/limits/ ; https://developers.cloudflare.com/workers/platform/limits/ .

## RC2 dev1 — implementation status

Two separate HA forms: own Worker setup (URL, key, consent), then credentials only after authenticated `/validate` (strict authorize policy and binding presence) and `/login-page-check` (host checkpoints and input readiness). No vehicle credentials in preflight, no redirects, no secret defaults, no auto-retry, no new token owner. Old RC1 Workers must be updated before RC2 remote setup; manual OAuth remains available in both forms. A conservative 20-second per-flow cooldown after each browser attempt handles the Free launch interval, not account-wide concurrency or CPU limits. Dutch and English setup text; other locales use English for new text with preserved localized labels where present. The actual wizard, HA UI, Free plan and end-to-end login are not accepted yet. RC1 source and existing live deployments remain unchanged. Local suite must pass before this dev build is deployed.

## Combined acceptance batch

Run `bash scripts/check_rc2.sh <exact SHA>` from a clean checkout. It includes the complete local suite, both Wrangler environments, secret ignore checks and source-locked ZIP. The opt-in `validation/rc2` workflow performs the same suite on a runner without requiring local disk space; regular development branches do not run it. The strict developer diagnostic is `python3 scripts/check_staging_readonly.py --rc2`: legacy diagnostic behavior is retained without the flag. Protocol 1 proves only compatible setup response, not source SHA. See [browser quickstart](rc2-quickstart.md). Actual commit URL handling, binding provisioning and Free runtime must be checked in a real browser/account before release.
