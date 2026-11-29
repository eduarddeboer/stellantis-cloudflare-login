# RC1 release gate

Baseline beta.5: fcd9169a38c60185f3501dc722e98c5f010cc003. Offline PASS, ZIP 45 files / 136815 bytes, SHA-256 4cef66a2d30007b60d7b64c284550b8befd0b7cf02219d9da0b90855730e1ca2. HA Lab upgrade and OAuth reconfiguration PASS; new expiry 2026-11-29 23:38:47 CET. Beta.4 downtime recovery and production coexistence PASS. Evidence in PR #1.

- [ ] Confirm beta.5 staging deployment record and read-only preflight; post-reconfiguration telemetry and production session health.
- [ ] RC1 clean exact source build, full offline suite, new ZIP digest and both licenses.
- [ ] Explicit official HACS and hassfest run; examine failures rather than suppressing checks. The HACS action may require a release/default branch metadata; report this dependency honestly.
- [ ] Review final source and prerelease notes, then publish an explicitly experimental test prerelease with the verified ZIP (no GA or catalog claim).
- [ ] Isolated Marketplace install from exact tag, compare downloaded asset digest and check loaded version. Test removal and recovery using a separate lab/safe backup. Do not deliberately invalidate production tokens.
- [ ] Record all results and classify remaining observational gaps before closing RC1. A first prerelease does not establish downgrade to an earlier published release.

Scheduled refresh during uninterrupted operation is deferred, not PASS. Native HA automatic reauth and actual MQTT command execution remain separately unproven. No automatic deployment or merge to main. RC2 one-click onboarding and Free-plan checks: issue #2.

## Opt-in official validation

The dedicated workflow runs only on a branch push to `validation/rc1`. A developer may explicitly push the exact RC1 commit to that branch to run the official actions once. This does not merge main, publish a release, or deploy a Worker. Do not send credentials to CI.
