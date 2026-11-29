# Staging host allowlist correction, 2026-11-28

Credential-free diagnosis on commit c6eaafa800b5b7e3920512c677be56bdcf8c38e5 detected the login form and observed navigation: peugeot_entry allowed=true; email, password and submit: peugeot_identity allowed=false. All four input enabled/editable indicators were true. The fixed category maps to the exact hostname id-dcr.peugeot.com. This reproduces the prior host-policy failure before credential entry without using an account.

Staging configuration now adds exactly id-dcr.peugeot.com alongside idpcvs.peugeot.com. The existing HTTPS, exact-host, port, userinfo, authorize-path, redirect scheme and rate-limit checks remain unchanged; no wildcard, no default/production configuration changes. Regression coverage reads the actual staging config and rejects lookalikes, subdomains, insecure schemes, alternate ports and other Peugeot hosts.

Acceptance still required: local full test suite; staging deploy; credential-free checkpoints all allowed with input readiness true; one controlled HA Lab authentication with beta.4 already installed; production account health check; token and vehicle acceptance. No live account authentication or deployment was performed by this commit. RC1 remains blocked until end-to-end evidence is recorded.
