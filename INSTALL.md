> **Development branch: 1.0-alpha.1 / upstream 2026.12.1. Not for installation or production.** See [migration and acceptance](docs/v1-migration.md). The RC1/RC2 information below is historical; previous validation does not qualify this branch.

# Installation — 2026.10.3-rc.1 candidate

**Experimental, not production-supported.** RC1 is not yet published. These instructions describe the technical test installation, not a verified one-click installation. Browser-only onboarding and Cloudflare Free acceptance are RC2 work.

## Requirements

- Your own Cloudflare account with Browser Run access and suitable quotas (verify costs and limits).
- Node.js 24+, npm, Python 3, Git, and a separate Home Assistant test VM. Tested lab: HA 2026.11.2; the metadata minimum is not a claim of testing every earlier version.
- A MyPeugeot account you own. The only live provider journey tested so far is MyPeugeot NL. Other brands and countries are unverified.

## 1. Own Worker

Check out the exact accepted release commit (see the release notes when published). Do not use someone else's Worker. From the repository:

```sh
cd worker
npm ci --no-audit --no-fund
npm run check
npm test
npx wrangler login
npx wrangler secret put API_KEY --env staging
npx wrangler deploy --env staging
```

Generate a strong random API key with your password manager and retain it privately. The secret command prompts for it; never commit it. The staging configuration contains the exact tested Peugeot hosts and separate Browser Run and rate-limit bindings. Verify the resulting workers.dev URL in your own Cloudflare account. See [Worker documentation](worker/README.md).

From the repository root run `python3 scripts/check_staging_readonly.py` with your own URL and API key. The diagnostic submits no vehicle credentials; require allowed host and input readiness results before attempting a real login. A health response alone cannot identify the deployed source version.

## 2. Install the Home Assistant candidate

Only after a tagged GitHub prerelease and matching ZIP are published, use a separate, restorable HA lab. The fork has the same domain as upstream; do not install both in the same instance. Back up your VM and configuration securely. Do not restore an old snapshot over a live account's current tokens without considering reauthentication.

On HA 2026.11+, use Settings → Marketplace → Add from link with https://github.com/eduarddeboer/stellantis-cloudflare-login and enable prereleases if necessary. Select the exact candidate tag. Verify the downloaded ZIP SHA-256 against the release notes. The Marketplace installation path itself remains to be accepted. Do not select default-branch code as the candidate. Earlier HA/HACS installation paths are not verified here.

## 3. Configure

Add Stellantis Vehicles under Settings → Devices & services. Select your supported app/country and remote OAuth method. Enter only your verified own Worker URL, its API key, and your own vehicle account details; confirm Worker ownership. Follow the prompts. Manual OAuth is an alternative. Leave remote commands disabled unless needed; OTP may be required. The Worker only obtains an authorization code, while HA owns token exchange, refresh and vehicle access.

## 4. Verify and recover

Check vehicle data and logs, restart persistence and token recovery. Do not share raw diagnostics, secrets or OAuth URLs. Reconfigure the existing integration to authenticate again if required. If the candidate fails, use the verified lab backup or uninstall from the isolated lab; restoring stale tokens may require a fresh login. Production use is not supported by this candidate.

See [security policy](SECURITY.md) and [release checklist](docs/rc1-acceptance.md).
