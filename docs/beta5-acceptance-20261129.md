# Beta.5 acceptance (development candidate)

Baseline: 9443bef351175a8b004c5c451eca628ef34d43c5, beta.4. Live evidence in PR #1 includes initial authentication, correct telemetry, restart and expired-token recovery, plus observed production coexistence. Do not interrupt the beta.4 observation before its expected scheduled refresh at 23:08 CET on 29 November.

Scope: fixed-category exception diagnostics, exact requested callback + main-frame navigation after submission, explicit trusted host checks for login/consent and fallback form action, license notice in ZIP, version bump and tests. No architecture changes or new functionality. No claim of complete diagnostic anonymization or independent audit. No state/PKCE added because provider compatibility is unverified.

Gates: full offline local suite and tagged ZIP with SHA-256; preserve current lab observation; test Worker in staging only after baseline observation; verify credential-free host checkpoints; test one controlled reauthentication after assessing production risk; verify telemetry, no new OAuth/session errors, and subsequent refresh; official validators and isolated Marketplace install/removal/rollback. RC2 one-click deployment and Free plan testing remain issue #2. No automatic production deploy, merge or release.
